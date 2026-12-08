"""Prepare a blinded relevance review for short public patent descriptions."""
from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import date
import json
from pathlib import Path
import random

import numpy as np

from benchmark_retrieval import BM25, ROOT, csv_rows, reciprocal_rank_fusion
from retrieval.result_grouping import _content_key

SEED_COUNT = 10
INPUT_DEPTH = 100
POOL_DEPTH = 10
DOMAIN_NAMES = ("AI", "Automotive", "Energy", "IoT", "Mechanical", "Medical")


def connected_patents(start, graph):
    found = {start}
    pending = [start]
    while pending:
        for patent_id in graph.get(pending.pop(), ()):
            if patent_id not in found:
                found.add(patent_id)
                pending.append(patent_id)
    return found


def valid_date(raw):
    try:
        return date.fromisoformat(raw[:10])
    except (TypeError, ValueError):
        return None


def family_links(directory):
    all_links, simple_links, outgoing = defaultdict(set), defaultdict(set), defaultdict(set)
    for row in csv_rows(directory / "patent_families.csv"):
        source, target = row["patent_id"], row["family_member"]
        if source and target and row["family_type"] in {"SIMPLE", "EXTENDED"}:
            all_links[source].add(target)
            all_links[target].add(source)
            outgoing[source].add(target)
            if row["family_type"] == "SIMPLE":
                simple_links[source].add(target)
                simple_links[target].add(source)
    families = {}
    for source in simple_links:
        if source not in families:
            members = connected_patents(source, simple_links)
            key = min(members)
            families.update(dict.fromkeys(members, key))
    return all_links, families, outgoing


def cpc_links(directory, indexed):
    codes, members = defaultdict(set), defaultdict(set)
    for row in csv_rows(directory / "classifications.csv"):
        patent_id, code = row["patent_id"], row["classification_code"]
        if row["classification_type"] == "CPC" and patent_id in indexed and code:
            codes[patent_id].add(code)
            members[code].add(patent_id)
    return codes, members


def count(value):
    try:
        return int(float(value))
    except (TypeError, ValueError, OverflowError):
        return 0


def expand(seeds, eligible, family, cpc_codes, cpc_members, citation_counts):
    seed_set = set(seeds)
    relatives = set().union(*(family.get(seed, set()) for seed in seeds)) & eligible - seed_set
    codes = set().union(*(cpc_codes.get(seed, set()) for seed in seeds))
    order = lambda pid: (-citation_counts[pid], pid)
    by_code = [sorted(cpc_members[code] & eligible - seed_set, key=order)[:10] for code in sorted(codes)]
    neighbors = sorted(set().union(*by_code) - relatives, key=order)[:100]
    return relatives, neighbors


def prepare(args):
    import faiss
    from sentence_transformers import SentenceTransformer

    processed = ROOT / "data/processed"
    vector_store = ROOT / "data/vector_store"
    manifest = json.loads(args.queries.read_text(encoding="utf-8"))
    if not manifest or len({row["id"] for row in manifest}) != len(manifest):
        raise ValueError("Supply a nonempty query manifest with unique IDs.")
    rows = {row["patent_id"]: row for row in csv_rows(processed / "patents.csv")}
    all_families, simple_families, outgoing = family_links(processed)
    mapped = json.loads((vector_store / "metadata_mapping.json").read_text(encoding="utf-8"))
    index = faiss.read_index(str(vector_store / "patents.index"))
    ids = [mapped[str(i)] for i in range(index.ntotal)]
    if len(set(ids)) != len(ids) or not set(ids) <= rows.keys():
        raise ValueError("The FAISS index, metadata map, and catalogue do not agree.")
    indexed = set(ids)
    position = {pid: i for i, pid in enumerate(ids)}
    publication_dates = {pid: valid_date(row["publication_date"]) for pid, row in rows.items()}
    text_keys = {pid: _content_key(row) for pid, row in rows.items()}
    citation_counts = {pid: count(rows[pid]["cited_by_patent_count"]) for pid in ids}
    codes, members = cpc_links(processed, indexed)

    exclusions, cutoffs = {}, {}
    used_sources = set()
    for item in manifest:
        source_id = item["source_patent_id"]
        if source_id not in rows or item["domain"] not in DOMAIN_NAMES:
            raise ValueError(f"Unknown source or domain for {item['id']}.")
        family = connected_patents(source_id, all_families)
        if used_sources & family:
            raise ValueError(f"Source family reused in {item['id']}.")
        used_sources |= family
        exclusion = {text_keys[pid] for pid in family & rows.keys() if text_keys[pid]}
        exclusions[item["id"]] = exclusion
        cutoffs[item["id"]] = min(
            (publication_dates[pid] for pid in family & rows.keys() if publication_dates[pid]),
            default=None,
        )
        if not cutoffs[item["id"]]:
            raise ValueError(f"No usable source date for {item['id']}.")

    texts = [f"{rows[pid]['title']} {rows[pid]['abstract']}" for pid in ids]
    queries = [row["query"] for row in manifest]
    bm25 = BM25(texts, queries)
    model = SentenceTransformer("AI-Growth-Lab/PatentSBERTa", device="cpu", local_files_only=True)
    encoded = model.encode(queries, normalize_embeddings=True, batch_size=16, show_progress_bar=False)
    # Keep aliases out of seed selection and apply the study cutoff before every ranker.
    vectors = index.reconstruct_n(0, index.ntotal)

    rankings, review = [], []
    rng = random.Random(args.seed)
    for item, query_vector in zip(manifest, encoded):
        query_id, query = item["id"], item["query"]
        cutoff = cutoffs[query_id]
        eligible = {pid for pid in ids if publication_dates[pid] and publication_dates[pid] < cutoff
                    and text_keys[pid] not in exclusions[query_id]}
        mask = np.array([pid in eligible for pid in ids])
        if not eligible:
            raise ValueError(f"No eligible indexed publications for {query_id}.")
        scores = vectors @ query_vector
        lexical = [ids[i] for i in bm25.search(query, INPUT_DEPTH, mask)]
        ranked_positions = [i for i in np.argsort(-scores, kind="stable") if mask[i]]
        dense = [ids[i] for i in ranked_positions[:INPUT_DEPTH]]
        seeds = dense[:SEED_COUNT]
        relatives, siblings = expand(seeds, eligible, outgoing, codes, members, citation_counts)
        order = lambda pid: (-float(scores[position[pid]]), pid)
        seed_families = {simple_families.get(pid, pid) for pid in seeds}

        raw = {
            "bm25": lexical, "dense": dense, "rrf": reciprocal_rank_fusion(lexical, dense),
            "family_cosine": sorted(set(seeds) | relatives, key=order),
            "cpc_cosine": sorted(set(seeds) | set(siblings), key=order),
            "expanded_cosine": sorted(set(seeds) | relatives | set(siblings), key=order),
        }
        # Use a shared review representative per simple family within each query.
        # Pick the best cosine-ranked eligible publication among that family's members.
        representative = {}
        for i in ranked_positions:
            pid = ids[i]
            representative.setdefault(simple_families.get(pid, pid), pid)

        methods = {}
        for name, results in raw.items():
            families = dict.fromkeys(simple_families.get(pid, pid) for pid in results)
            methods[name] = [representative[family] for family in families][:POOL_DEPTH]

        discovery = {}
        for name, extra_ids in (("family", relatives), ("cpc", siblings)):
            families = dict.fromkeys(simple_families.get(pid, pid) for pid in sorted(extra_ids, key=order))
            discovery[name] = [representative[family] for family in families if family not in seed_families][:POOL_DEPTH]
        pool = sorted(set().union(*methods.values(), *discovery.values()))
        rng.shuffle(pool)
        for number, pid in enumerate(pool, 1):
            row = rows[pid]
            review.append({
                "review_id": f"{query_id}-{number:03}", "query": query,
                "publication": row["display_key"], "publication_date": row["publication_date"],
                "title": row["title"], "abstract": row["abstract"], "url": row["url"],
                "grade": None, "evidence_or_reason": "",
            })
        rankings.append({
            **item, "cutoff": cutoff.isoformat(), "eligible_count": len(eligible),
            "methods": methods, "graph_discovery": discovery, "review_publication_ids": pool,
            "seed_ids": seeds, "family_additions": sorted(relatives), "cpc_additions": siblings,
        })

    args.output.mkdir(parents=True, exist_ok=True)
    for name, data in (("blinded-judgments", review), ("ranking-key", rankings)):
        (args.output / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Prepared {len(review)} review pairs for {len(rankings)} independent source families.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queries", type=Path, default=ROOT / "backend/fixtures/retrieval_evaluation/short_descriptions.json")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=20261124)
    prepare(parser.parse_args())


if __name__ == "__main__":
    main()
