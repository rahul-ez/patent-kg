# Patent retrieval validation

This evaluation measures how well the retrieval stages recover known relevant
patents. The local experiment isolates the contribution of graph expansion
and GraphSAGE. The external experiment tests the two text rankers against
independently supplied citation judgments. The earlier [performance report](performance-verification.md)
measures runtime improvements on a different workload.

## Local comparison

The four methods search the same 36,353 indexed title-and-abstract groups.
The benchmark uses the 16 existing queries from four domains and gives each
method the original query text. It uses the app's FAISS index, MySQL metadata,
Neo4j expansion, and GraphSAGE checkpoint. BM25 uses lowercase word tokens
with `k1=1.2` and `b=0.75`. Query preprocessing is held fixed and Gemini is
omitted from this run.

| Method | Ranking and candidates |
| --- | --- |
| BM25 | Lexical BM25 scores over the indexed titles and abstracts. |
| FAISS | PatentSBERTa cosine similarity over the same text groups. |
| FAISS + graph expansion | Ten semantic seeds and their eligible family/CPC neighbors, ranked by semantic similarity. |
| FAISS + graph expansion + GraphSAGE | The same expanded candidates, ranked by the app's default 70% semantic and 30% GNN novelty blend. |

### Local results

The November 21, 2026 run completed graph expansion and GraphSAGE inference
for all 16 queries. The expanded rankers shared a median of 125.5 candidate
publications per query before grouping.

| Method | Recall@10 | Queries with a hit | MRR@10 | nDCG@10 | Median seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| BM25 | 14.06% | 9/16 | 0.2522 | 0.1272 | 0.008 |
| FAISS | 15.63% | 10/16 | 0.1962 | 0.1168 | 0.109 |
| FAISS + graph expansion | 15.63% | 10/16 | 0.1962 | 0.1168 | 5.080 |
| FAISS + graph expansion + GraphSAGE | 14.06% | 9/16 | 0.1856 | 0.1067 | 22.765 |

FAISS recovered one more labeled query–reference pair than BM25 across the
64 query–reference pairs. BM25 ranked the first labeled hit higher on average.
Semantic ranking of the expanded pool returned the same top ten in the same
order on all 16 queries.
This is expected when the graph adds candidates from the same corpus that an
exhaustive similarity search already ranked. GraphSAGE raised recall for one
query and lowered it for two. Its default scoring blend adds a learned novelty
signal, which optimizes a different property from query relevance.

For the *Hybrid lithium-ion energy storage architecture* query, GraphSAGE
promoted a labeled result to rank 6 from outside the first ten. For the
*Autonomous vehicle stopping and route planning system* query, GraphSAGE moved
the rank-3 semantic match outside the first ten. These are examples of both
effects observed across the full fixture.

Seven of the fixture's 16 labeled publication IDs appear directly in the
index. The other nine have indexed publications with identical normalized
titles and abstracts. The evaluator maps those IDs and graph-returned aliases
to the indexed representative and counts each text group once. This preserves
the experiment's definition of relevance when either ranker returns a different
publication of the same text. Publication identities remain separate in MySQL.

The local fixture reuses four sets of reference publications across 16 query
phrasings. The result is a pilot. Use query-specific labels for a stronger
claim about new invention descriptions. Pool results from all four methods,
hide their source and rank, and ask reviewers whether each candidate describes
the mechanism in the query. Resolve disagreements before scoring. For a query
derived from a known filing, fix a publication-date cutoff and exclude the
query's own family before generating candidates. Keep the same rules for each
method and reserve the final queries for scoring after choosing settings.

## External comparison

The [DAPFAM dataset](https://huggingface.co/datasets/datalyes/DAPFAM_patent)
provides patent families and citation-derived judgments. In the local catalog,
29 of DAPFAM's 24,929 positive query–reference pairs had a direct publication-ID
match. None of those matched local publications predates the corresponding
query's earliest claim date. The external comparison uses DAPFAM's own texts.

The script draws 40 query families with a fixed seed, includes their known
relevant targets, and adds 1,000 randomly sampled background families. It uses
the same target set for both methods and excludes each query's own family ID.
Both rankers use only titles and abstracts. DAPFAM positive labels are treated
as binary. A missing label means there is no known positive citation for that
pair in the benchmark. The sampled corpus is smaller and more concentrated in
known positives than the full DAPFAM collection, so compare results only within
this sample. No graph scores are reported for this collection.

### External results

The November 21, 2026 sample contained 40 query families and 1,792 target
families, including 792 distinct known positive families. Sampling used seed
2026 and the revision recorded by the script and in its JSON output.

| Method | Recall@10 | Queries with a hit | MRR@10 | nDCG@10 | Recall@100 | nDCG@100 | Median seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 | 23.55% | 35/40 | 0.7498 | 0.5170 | 53.35% | 0.5067 | 0.001 |
| PatentSBERTa + FAISS | 26.57% | 38/40 | 0.8417 | 0.5813 | 64.03% | 0.5998 | 0.319 |

PatentSBERTa + FAISS improved Recall@10 by 3.01 percentage points. It won 21
queries on Recall@10, tied 11, and lost 8. This provides separate evidence
for the text retrieval stage on the sampled collection. The local comparison
provides the evidence for the graph stages.

## Reproduce the experiments

From the repository root, using the existing Python environment and model
cache, start MySQL and the configured Neo4j instance for the four-way run.
The `--text-only` option runs the first two methods without Neo4j or GraphSAGE.
`--queries` accepts a JSON list of objects with `query`, `relevant_patents`,
and optional `domain`, in the same format as the existing fixture.

```powershell
python backend/scripts/evaluation/benchmark_retrieval.py --output artifacts/benchmarks/local-retrieval.json
```

The external script also needs `pyarrow` and `fsspec[http]`. It reads the
required columns from the pinned DAPFAM revision, caches them locally, and
builds a separate FAISS index in memory. The first run needs internet access
for the dataset. Both benchmark outputs include ranked IDs and per-query
metrics. The dataset and the JSON outputs are stored under the ignored
`artifacts/` directory in these commands.

```powershell
python backend/scripts/evaluation/benchmark_dapfam.py --cache artifacts/benchmarks/dapfam --output artifacts/benchmarks/dapfam-retrieval.json
```

Recall@K measures the share of labeled references in the first K results.
Hit rate measures the share of queries with at least one known hit. MRR rewards
an early first hit, and binary nDCG rewards placing all known hits higher.
Median query times exclude index/model loading and include query encoding for
the dense methods. The local graph timings include graph access and reranking
as applicable and reflect the embedding cache state at the time of the run.
The external encoding job overlapped the local run, so the timings describe
this workload and machine state.
These retrieval checks leave evaluation of the patentability score and the
quality of generated recommendations to separate studies.
