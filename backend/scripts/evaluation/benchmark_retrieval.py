"""Compare lexical, semantic, and graph retrieval on labeled public queries."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import json
import math
import re
from pathlib import Path
from statistics import mean, median
import sys
from time import perf_counter
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "backend/src"))

METHODS = ("bm25", "faiss", "expanded_semantic", "graphsage")
_TOKEN = re.compile(r"[^\W_]+")


def tokens(value):
    return _TOKEN.findall(value.lower())


def csv_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        yield from csv.DictReader(file)


class BM25:
    def __init__(self, texts, queries, *, k1=1.2, b=0.75):
        vocabulary = {word for query in queries for word in tokens(query)}
        lengths, postings = [], defaultdict(list)
        for row, value in enumerate(texts):
            words = tokens(value)
            lengths.append(len(words))
            for word, count in Counter(word for word in words if word in vocabulary).items():
                postings[word].append((row, count))
        self.size = len(lengths)
        self.norms = k1 * (1 - b + b * np.array(lengths) / max(mean(lengths), 1))
        self.weights = {}
        for word, entries in postings.items():
            rows, counts = np.array(entries).T
            idf = math.log1p((self.size - len(rows) + 0.5) / (len(rows) + 0.5))
            self.weights[word] = rows, idf * counts * (k1 + 1) / (counts + self.norms[rows])

    def search(self, query, k, eligible=None):
        scores = np.zeros(self.size)
        for word in sorted(set(tokens(query)) & self.weights.keys()):
            rows, weights = self.weights[word]
            scores[rows] += weights
        if eligible is not None:
            scores[~eligible] = 0
        return [int(row) for row in np.argsort(-scores, kind="stable")[:k] if scores[row] > 0]


def rank_metrics(ranked, relevant, k):
    top = ranked[:k]
    positions = [rank for rank, pid in enumerate(top, 1) if pid in relevant]
    dcg = sum(1 / math.log2(rank + 1) for rank in positions)
    ideal = sum(1 / math.log2(rank + 1) for rank in range(1, min(k, len(relevant)) + 1))
    return {
        "precision": len(positions) / k,
        "recall": len(positions) / len(relevant),
        "hit_rate": float(bool(positions)),
        "mrr": 1 / positions[0] if positions else 0.0,
        "ndcg_binary": dcg / ideal,
    }


def reciprocal_rank_fusion(*rankings):
    scores = Counter()
    for ranking in rankings:
        for rank, patent_id in enumerate(dict.fromkeys(ranking), 1):
            scores[patent_id] += 1 / (60 + rank)
    return sorted(scores, key=lambda patent_id: (-scores[patent_id], patent_id))


def summarize(queries, methods, cutoffs):
    summary = {}
    for method in methods:
        scored = [q["methods"][method] for q in queries if method in q["methods"]]
        if not scored:
            continue
        summary[method] = {
            "queries_scored": len(scored),
            "median_seconds": median(row["seconds"] for row in scored),
            "metrics": {str(k): {
                name: mean(row["metrics"][str(k)][name] for row in scored)
                for name in scored[0]["metrics"][str(k)]
            } for k in cutoffs},
        }
    return summary


def evaluate_local(args):
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    import integration.pipeline as pipeline
    from retrieval.result_grouping import _content_key, group_identical_publications

    fixture = json.loads(args.queries.read_text(encoding="utf-8"))
    if not fixture:
        raise ValueError("Supply at least one labeled query.")
    index, mapping, frame = pipeline._load_resources()
    ids = [mapping[str(row)] for row in range(index.ntotal)]
    vector_rows = {row["patent_id"]: row for row in csv_rows(ROOT / "data/vector_store/patents_deduped.csv")}
    if len(ids) != len(set(ids)) or set(ids) != vector_rows.keys():
        raise ValueError("The FAISS ID map and vector-store CSV must describe the same corpus.")
    rows = {row["patent_id"]: row for row in csv_rows(ROOT / "data/processed/patents.csv")}
    groups = {_content_key(row): pid for pid, row in vector_rows.items() if _content_key(row)}
    equivalents = {pid: groups.get(_content_key(row), pid) for pid, row in rows.items()}
    equivalents.update({pid: pid for pid in ids})
    corpus = set(ids)
    if not corpus <= pipeline.patent_rows_for(frame).keys():
        raise ValueError("Runtime patent metadata is incomplete.")
    started = perf_counter()
    bm25 = BM25((f"{vector_rows[pid]['title']} {vector_rows[pid]['abstract']}" for pid in ids),
                [q["query"] for q in fixture])
    bm25_build_seconds = perf_counter() - started
    pipeline._get_model()
    if not args.text_only:
        from gnn.inference import get_model
        get_model()

    cutoffs = (5, 10)
    methods = METHODS[:2] if args.text_only else METHODS
    queries = []
    for number, item in enumerate(fixture, 1):
        query = item["query"]
        refs = set(item["relevant_patents"])
        relevant = {equivalents.get(pid, pid) for pid in refs} & corpus
        missing = sorted(pid for pid in refs if equivalents.get(pid, pid) not in corpus)
        if missing and not relevant:
            raise ValueError(f"Query {number} has no reference in the indexed corpus: {missing}")
        if not relevant:
            raise ValueError(f"Query {number} has no relevance labels.")

        def record(ranked, seconds):
            ranked = list(dict.fromkeys(equivalents.get(pid, pid) for pid in ranked))[:max(cutoffs)]
            return {"ranked_ids": ranked, "seconds": seconds,
                    "metrics": {str(k): rank_metrics(ranked, relevant, k) for k in cutoffs}}

        def ranked_ids(hits):
            return [hit["patent_id"] for hit in hits]

        started = perf_counter()
        results = {"bm25": record([ids[row] for row in bm25.search(query, 10)], perf_counter() - started)}
        stage_timings = {}
        expanded_count = None
        if args.text_only:
            started = perf_counter()
            seeds = pipeline.faiss_search(query, top_k=10)
            results["faiss"] = record(ranked_ids(seeds), perf_counter() - started)
        else:
            # Observe the production stages and give both expanded rankers the
            # same candidates. Aliases outside FAISS count as their indexed text.
            capture = {}
            production_ranker = pipeline.run_live_gnn_rerank
            production_search = pipeline.faiss_search

            def capture_seeds(*args, **kwargs):
                hits = production_search(*args, **kwargs)
                capture["seeds"] = ranked_ids(hits)
                return hits

            def compare_rankers(hits, **kwargs):
                eligible = [hit for hit in hits if equivalents.get(hit["patent_id"], hit["patent_id"]) in corpus]
                capture["expanded_count"] = len(eligible)
                started = perf_counter()
                capture["expanded"] = ranked_ids(group_identical_publications(sorted(
                    eligible, key=lambda hit: hit["semantic_score"], reverse=True)))
                capture["semantic_order_seconds"] = perf_counter() - started
                return production_ranker(eligible, **kwargs)

            with (
                patch.object(pipeline, "process_user_query", return_value={"clean_text": query}),
                patch.object(pipeline, "faiss_search", side_effect=capture_seeds),
                patch.object(pipeline, "run_live_gnn_rerank", side_effect=compare_rankers),
            ):
                response = pipeline.run_end_to_end(query, top_k=10, gnn_mode=args.gnn_mode)
            if response["kg_status"] != "success" or response["gnn_status"] != "success":
                raise RuntimeError(f"Query {number} could not run graph stages: "
                                   f"KG={response['kg_status']}, GNN={response['gnn_status']}.")
            stage_timings = response["stage_timings"]
            dense = stage_timings["query_embedding"] + stage_timings["faiss_search"]
            expanded = dense + stage_timings["kg_lookup"] + stage_timings["expanded_embeddings"]
            results["faiss"] = record(capture["seeds"], dense)
            results["expanded_semantic"] = record(capture["expanded"], expanded + capture["semantic_order_seconds"])
            results["graphsage"] = record(ranked_ids(response["results"]),
                                           expanded + stage_timings["gnn_total"] - capture["semantic_order_seconds"]
                                           + stage_timings["grouping"])
            expanded_count = capture["expanded_count"]

        queries.append({"query": query, "domain": item.get("domain"), "original_reference_ids": sorted(refs),
                        "reference_ids": sorted(relevant), "out_of_corpus_reference_ids": missing,
                        "expanded_candidates": expanded_count, "methods": results, "stage_timings": stage_timings})
        print(f"Scored {number}/{len(fixture)} queries", flush=True)
    return {
        "methodology": "Same indexed text groups, raw query input, binary relevance. Graph variants use the same expanded candidates.",
        "fixture": args.queries.name, "corpus_size": len(ids), "canonical_publications": len(rows),
        "gnn_mode": None if args.text_only else args.gnn_mode,
        "bm25_build_seconds": bm25_build_seconds, "summary": summarize(queries, methods, cutoffs),
        "queries": queries,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queries", type=Path, default=ROOT / "backend/fixtures/retrieval_evaluation/dataset.json")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--text-only", action="store_true", help="Run BM25 and FAISS without Neo4j/GNN.")
    parser.add_argument("--gnn-mode", choices=("novelty", "graph_sim"), default="novelty")
    args = parser.parse_args()
    report = evaluate_local(args)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()
