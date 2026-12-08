# Retrieval evidence for the research manuscript

The paper studies prior-art discovery from a short description and how retrieved evidence supports the next research decision. The [local pilot](retrieval-validation.md) measures the graph stages and the [external benchmark](https://arxiv.org/abs/2506.22141) measures lexical, dense, and hybrid text ranking on independent citation labels.

## External replication

The replication drew 64 query families that do not occur in the original 40-query sample. The target set was shared across methods and contained 2,468 families, of which 1,268 were known positives for at least one sampled query and 1,200 were seeded background families. The two rankers used English titles and abstracts. Fusion combined the first 100 results from each ranker with reciprocal rank fusion and a constant of 60. DAPFAM's citation judgments are incomplete and the sampled pool is enriched in positive targets. The run excludes the query family itself and uses the collection as a present-day snapshot.

| Method | Recall@10 | MRR@10 | nDCG@10 | Recall@100 | Median query seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| BM25 | 19.98% | 0.7404 | 0.4589 | 48.93% | 0.002 |
| PatentSBERTa | 24.50% | 0.8432 | 0.5440 | 60.45% | 0.257 |
| BM25 + PatentSBERTa via RRF | 24.60% | 0.8112 | 0.5458 | 60.76% | 0.259 |

| Method | In-domain Recall@10 · 60 queries | Out-of-domain Recall@10 · 53 queries |
| --- | ---: | ---: |
| BM25 | 26.41% | 7.07% |
| PatentSBERTa | 33.97% | 5.79% |
| BM25 + PatentSBERTa via RRF | 32.30% | 7.83% |

Dense minus BM25 improved Recall@10 by 4.53 percentage points with a 95% paired percentile interval of [2.18, 6.95]. Fusion minus dense differed by 0.09 points with interval [−1.79, 1.99]. The intervals use 10,000 query-family resamples conditional on the selected target pool. Overall, fusion and dense retrieval were close. The out-of-domain slice is harder for all three rankers and the ordering differs from the overall result.

Runtime is a single CPU-machine observation with query encoding included and model and index loading excluded. The baseline's timing is reportable as approximate. Other work on the machine overlapped parts of the replication.

From the repository root:

```powershell
.\venv\Scripts\python.exe backend/scripts/evaluation/benchmark_dapfam.py --cache artifacts/benchmarks/dapfam --output artifacts/benchmarks/dapfam-paper-replication.json --seed 20261124 --query-count 64 --background-count 1200 --exclude-queries-from artifacts/benchmarks/dapfam-retrieval.json
```

The original sample report supplies the excluded query IDs. Reproduce it with the 40-query, seed-2026 command in the [local and external pilot report](retrieval-validation.md) if its JSON is unavailable. The report stores the DAPFAM revision, selected targets, labels, rankings, metrics and per-query times. The script also emits the paired Recall@10 comparisons. The November 24, 2026 replication used revision `a59a74ce31384165065af1823a83c6f94ccafd48`.

## Blinded review of short invention descriptions

A [60-query manifest](../../backend/fixtures/retrieval_evaluation/short_descriptions.json) contains ten descriptions per local domain. Each description was drafted from a different public source family and uses a short restatement of the mechanism. The packet is a review set whose relevance labels remain to be collected.

The runner keeps indexed publications dated before the earliest known publication of the source family. The local index starts in 2015 and several source filings predate that coverage. Use the stated cutoff as a reproducible publication-date restriction on this catalogue, distinct from a pre-filing or historical graph reconstruction. The runner excludes the source's connected simple/extended family and exact text aliases, then collapses review candidates to simple families. For each query and simple family, all methods use the same review representative, the eligible indexed member with the highest cosine similarity. The review packet reached 1,893 query–candidate pairs.

The pool includes the top ten family groups per ranking arm across BM25, dense search, RRF, and cosine ranking with family, CPC, or combined expansion. It also adds up to ten graph-discovered families per relation type beyond the seed families so that reviewers can see added material even when cosine expansion leaves the top ten unchanged. The graph candidates come from the current catalogue's family and CPC snapshot. The present-day citation counts used in CPC preselection can reflect later attention. The deployed graph neural ranking is evaluated separately in the local pilot.

```powershell
.\venv\Scripts\python.exe backend/scripts/evaluation/prepare_short_description_review.py --output artifacts/benchmarks/short-description-review
```

Give independent reviewers copies of `blinded-judgments.json`. Each item includes the query and one publication. It exposes neither method nor original rank. Keep `ranking-key.json` with the person who runs the evaluation.

| Grade | Guidance |
| --- | --- |
| **0** | Unrelated or a superficially similar term. Explain the difference briefly. |
| **1** | Relevant component, adjacent mechanism, or a different approach to the same problem. Say what overlaps. |
| **2** | Material disclosure of the mechanism described in the query. Identify a supporting claim, paragraph, figure, or passage. |

Keep uncertain items open for review and record the reason. Start with two queries per domain to check agreement and improve the rubric before completing the full set. Preserve initial independent grades and settle disagreements after both reviews. Then join by review ID, report graded nDCG@10 and grade-2 recall within the judged pool, and compare the number of useful additional graph families at a matched review budget. The packet deliberately contains blank grades. It provides no effectiveness claim before review.

## Public example

The recorded case used a short proposed design for estimating the cooling reserve of a vaccine carrier from heater pulses and temperature response. The live local run with spaCy preprocessing returned 105 grouped results and completed both graph stages. The result at rank three, [US10887735B2](https://patents.google.com/patent/US10887735B2/en), discloses a temperature-sensing portable container with notifications. The higher-ranked [WO2025129347A1](https://patents.google.com/patent/WO2025129347A1/en) and [US10746097B2](https://patents.google.com/patent/US10746097B2/en) share thermal and energy-storage concepts with different objectives. The last of these entered through a family link. These source checks illustrate relevance and provenance. A timed head-to-head study with public search tools and a human review of the evidence view are separate evaluations.
