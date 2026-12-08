"""Compare lexical, dense, and hybrid retrieval on a reproducible DAPFAM sample."""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
import random
from time import perf_counter

import numpy as np

from benchmark_retrieval import BM25, rank_metrics, reciprocal_rank_fusion, summarize

REVISION = "a59a74ce31384165065af1823a83c6f94ccafd48"
BASE = f"https://huggingface.co/datasets/datalyes/DAPFAM_patent/resolve/{REVISION}"
CORPUS_BYTES = 1_149_928_014
ENCODER = "AI-Growth-Lab/PatentSBERTa"
CUTOFFS = (5, 10, 100)
METHODS = ("bm25", "faiss", "rrf")
DOMAIN_BUCKETS = ("IN", "OUT")


def load_columns(name, columns, directory):
    import pyarrow.parquet as parquet

    cached = directory / f"{REVISION}-{name}"
    if cached.is_file() and set(columns) <= set(parquet.read_schema(cached).names):
        return parquet.read_table(cached, columns=columns).to_pylist()

    import fsspec

    # Read only the required Parquet columns. The full corpus also contains
    # claims and descriptions, which this title-and-abstract experiment omits.
    size = CORPUS_BYTES if name == "corpus.parquet" else None
    with fsspec.filesystem("https").open(f"{BASE}/{name}", size=size) as source:
        table = parquet.ParquetFile(source).read(columns=columns, use_threads=False)
    directory.mkdir(parents=True, exist_ok=True)
    temporary = cached.with_suffix(".partial")
    parquet.write_table(table, temporary)
    temporary.replace(cached)
    return table.to_pylist()


def document_text(row):
    return ". ".join(value.strip() for value in (row["title_en"], row["abstract_en"]) if value and value.strip())


def paired_recall_differences(queries, seed):
    rng = np.random.default_rng(seed)
    samples = rng.integers(0, len(queries), size=(10_000, len(queries)))
    comparisons = {}
    for method, baseline in (("faiss", "bm25"), ("rrf", "bm25"), ("rrf", "faiss")):
        diffs = np.array([query["methods"][method]["metrics"]["10"]["recall"]
                          - query["methods"][baseline]["metrics"]["10"]["recall"] for query in queries])
        comparisons[f"{method}_minus_{baseline}"] = {
            "mean_difference": float(diffs.mean()),
            "percentile_interval_95": np.quantile(diffs[samples].mean(axis=1), [0.025, 0.975]).tolist(),
        }
    return comparisons


def benchmark(args):
    rng = random.Random(args.seed)
    columns = ["title_en", "abstract_en"]
    queries = {row["query_id"]: document_text(row) for row in load_columns(
        "queries.parquet", ["query_id", *columns], args.cache)}
    corpus = {row["relevant_id"]: document_text(row) for row in load_columns(
        "corpus.parquet", ["relevant_id", *columns], args.cache)}
    corpus = {pid: text for pid, text in corpus.items() if text}
    relevant = defaultdict(set)
    by_domain = {bucket: defaultdict(set) for bucket in DOMAIN_BUCKETS}
    for row in load_columns("qrels_all.parquet", ["query_id", "relevant_id", "relevance_score", "domain_rel"], args.cache):
        qid, pid = row["query_id"], row["relevant_id"]
        if row["relevance_score"] > 0 and queries.get(qid) and pid in corpus and pid != qid:
            relevant[qid].add(pid)
            if row["domain_rel"] in by_domain:
                by_domain[row["domain_rel"]][qid].add(pid)
    excluded = set()
    if args.exclude_queries_from:
        pilot = json.loads(args.exclude_queries_from.read_text(encoding="utf-8"))
        excluded = {row["query_id"] for row in pilot["queries"]}
    query_ids = sorted(rng.sample(sorted(relevant.keys() - excluded), args.query_count))
    positives = set.union(*(relevant[qid] for qid in query_ids))
    background = rng.sample(sorted(corpus.keys() - positives - set(query_ids)), args.background_count)
    ids = sorted(positives | set(background))
    texts = [corpus[pid] for pid in ids]
    print(f"DAPFAM sample: {len(query_ids)} query families, {len(ids)} target families", flush=True)
    bm25 = BM25(texts, [queries[qid] for qid in query_ids])

    import faiss
    from sentence_transformers import SentenceTransformer

    encoder = SentenceTransformer(ENCODER, device="cpu", local_files_only=True)
    started = perf_counter()
    vectors = np.ascontiguousarray(encoder.encode(texts, batch_size=16, normalize_embeddings=True,
                                                  show_progress_bar=True), dtype=np.float32)
    index = faiss.IndexFlatIP(vectors.shape[1])
    index.add(vectors)
    index_build_seconds = perf_counter() - started

    results = []
    k = max(CUTOFFS)
    for qid in query_ids:
        query = queries[qid]
        # DAPFAM represents one family per ID. Exclude a query family even if
        # it is included in the target set for another selected query.
        eligible = np.array([pid != qid for pid in ids])
        started = perf_counter()
        lexical = [ids[pos] for pos in bm25.search(query, k, eligible)]
        lexical_seconds = perf_counter() - started
        started = perf_counter()
        query_vector = np.ascontiguousarray(encoder.encode([query], normalize_embeddings=True,
                                                          show_progress_bar=False), dtype=np.float32)
        _, positions = index.search(query_vector, k + 1)
        semantic = [ids[pos] for pos in positions[0] if pos >= 0 and eligible[pos]][:k]
        dense_seconds = perf_counter() - started
        started = perf_counter()
        fused = reciprocal_rank_fusion(lexical, semantic)[:k]
        fusion_seconds = perf_counter() - started
        methods = {}
        for name, ranked, seconds in [
            ("bm25", lexical, lexical_seconds), ("faiss", semantic, dense_seconds),
            ("rrf", fused, lexical_seconds + dense_seconds + fusion_seconds),
        ]:
            methods[name] = {"ranked_ids": ranked, "seconds": seconds,
                             "metrics": {str(c): rank_metrics(ranked, relevant[qid], c) for c in CUTOFFS},
                             "domain_metrics": {
                                 bucket: {str(c): rank_metrics(ranked, labels[qid], c) for c in CUTOFFS}
                                 for bucket, labels in by_domain.items() if labels[qid]
                             }}
        results.append({"query_id": qid, "reference_ids": sorted(relevant[qid]), "methods": methods,
                        "domain_reference_ids": {bucket: sorted(labels[qid]) for bucket, labels in by_domain.items()}})
    domain_summary = {}
    for bucket in DOMAIN_BUCKETS:
        rows = [{"methods": {name: {**method, "metrics": method["domain_metrics"][bucket]}
                             for name, method in row["methods"].items()}}
                for row in results if row["domain_reference_ids"][bucket]]
        domain_summary[bucket] = summarize(rows, METHODS, CUTOFFS)
    return {"dataset": "datalyes/DAPFAM_patent", "revision": REVISION, "encoder": ENCODER,
            "seed": args.seed, "query_count": len(query_ids), "target_count": len(ids),
            "positive_target_count": len(positives), "background_target_count": len(background),
            "index_build_seconds": index_build_seconds, "target_ids": ids, "fusion_input_depth": k,
            "excluded_query_ids": sorted(excluded),
            "methodology": "Sampled family-level citation retrieval with binary, incomplete judgments. "
                           "Targets contain the union of known positives and seeded background families. "
                           "Title and abstract only. Results apply to this sample.",
            "summary": summarize(results, METHODS, CUTOFFS), "domain_summary": domain_summary,
            "paired_recall_at_10": paired_recall_differences(results, args.seed), "queries": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--query-count", type=int, default=40)
    parser.add_argument("--background-count", type=int, default=1000)
    parser.add_argument("--exclude-queries-from", type=Path, help="Prior DAPFAM output whose query families are held out.")
    args = parser.parse_args()
    if args.query_count < 1 or args.background_count < max(CUTOFFS):
        parser.error("Use at least one query and 100 background families.")
    report = benchmark(args)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()
