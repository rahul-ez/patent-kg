# Paper plan

**Working title**  
From Invention Descriptions to Prior-Art Evidence with Semantic Search and Patent Graphs

**Research question**  
Can a short description of an invention help a researcher find earlier work that describes the same mechanism, understand why each result appeared, and decide what to investigate next?

**Paper type**  
A systems and empirical evaluation paper for early-stage prior-art discovery. The contribution is the implemented idea-to-evidence workflow and the measurement of what each retrieval stage adds. The ranking models, document collections, and tools used in that workflow have their own prior work. Keep the main text focused on retrieval, evidence inspection, and the quality of the resulting research guidance. Use implementation details only where they explain the method or help someone reproduce it.

## Problem and what we contribute

Start with an inventor describing a mechanism in a few sentences. The inventor may call it a “cooling pack heat-pulse test,” while a relevant patent may use terms such as “transient thermal response” or “remaining thermal capacity.” Even after finding a text match, the researcher has to decide whether the publication describes the same mechanism, a related component, or a different solution to the same problem.

Use a public patent-derived example in the manuscript. Choose it before inspecting rankings. Write the short idea in the researcher's own words and identify its major technical elements. Show which elements the strongest sources actually describe using publication IDs, dates, and evidence from the documents. The cooler example is a possible illustration if review verifies suitable references.

The paper can report three contributions:

1. A working retrieval method that accepts a short description, uses semantic matches to find seed patents, then uses explicitly typed family and classification links to widen the candidate set.
2. An inspectable workflow that preserves each result's discovery route, matches individual concepts to evidence, and uses that evidence to guide further research.
3. A comparison with lexical, dense, and hybrid baselines that measures where the graph helps, where it hurts, and how much time it costs. Report the graph findings even if the simpler rankers win.

## Questions the results should answer

| Research question | Evidence needed |
| --- | --- |
| **RQ1. Do semantic or hybrid rankers find more relevant prior art from a short description?** | Same-corpus comparison of BM25, PatentSBERTa, and rank fusion, with family-level relevance and a vocabulary-mismatch slice. |
| **RQ2. Does patent graph structure improve candidate coverage or top-ranked relevance?** | Separate candidate coverage from ranking quality. Test family expansion, CPC expansion, and GraphSAGE individually under the same candidate and review budgets. |
| **RQ3. Does the evidence view help a researcher inspect results and identify a meaningful next step?** | Blinded review of the evidence and a task comparison between a ranked list and the same list with provenance and concept-level evidence. |
| **RQ4. What does the workflow cost to run?** | Retrieval and end-to-end timings with a fixed protocol, including time for graph access and inference. Plot quality against latency. |

RQ1 and RQ2 are the primary empirical questions. Treat RQ3 as an exploratory workflow study and RQ4 as supporting systems evidence.

## Manuscript outline

| Section | What it should contain |
| --- | --- |
| **1. Introduction** | Open with the public example. Define the short-description search task, the vocabulary problem, and why a useful result needs inspectable evidence. End with the research questions and contributions. |
| **2. Related work** | Cover lexical patent retrieval, patent-specific encoders, hybrid ranking, and graph-based prior-art search. Situate the workflow alongside existing tools that already search and compare inventions. Discuss distinctions supported by papers or product documentation. |
| **3. Task and data** | Define a query, eligible publication, patent family, and relevance label. Describe the six-domain data source, coverage and exclusions, the 58,428 publication records and 36,353 indexed title-and-abstract groups, and how evaluation counts families. Describe graph edges and corpus coverage because they determine what the method can find. |
| **4. Method** | Walk through input processing, embedding and cosine retrieval, seed selection, graph candidate expansion, GraphSAGE context and reranking, duplicate-text grouping, and discovery provenance. Describe concept-by-concept screening and guidance after the retrieval method. |
| **5. Experimental design** | Document reference construction, data partitions, temporal eligibility, baselines, candidate budgets, scoring metrics, human review and timing protocol. Make clear which experiments use short descriptions and which use existing patent-family text. |
| **6. Results** | Present ranking results first, then graph candidate coverage and ablations, win/loss cases, and latency. Give separate tables for the local and external datasets. Report evidence usefulness with its own data if reviewed. |
| **7. Case study and discussion** | Trace one public example from input through BM25, dense, and graph results to a grounded next step. Show a graph promotion and a useful match the graph pushed down. Discuss ranking objectives, limited coverage, reference bias, and what users can verify. |
| **8. Conclusion and reproducibility** | Answer each tested question, summarize the trade-off, and link the code, dataset revisions, query and judgment protocol, configuration, and anonymized per-query results where redistribution permits. |

Use one main pipeline diagram, one small patent graph around the case-study seed, one retrieval comparison table, and one graph ablation and latency figure. Retain the database diagrams and normalization material in the project technical report. The IEEE-style draft can provide layout, citations, and implementation notes. [Existing manuscript](../../output/paper/patent-retrieval.tex)

## What to specify in the method

1. **Input and text representation.** Show the actual raw, prepared, and embedded input for the case. Indicate whether Gemini or a local path performed preparation. PatentSBERTa encodes the query and patent title plus abstract into normalized 768-dimensional vectors. Explain that FAISS exact inner-product search ranks by cosine similarity. Hold the query input fixed in ranking ablations and measure input preparation separately. [PatentSBERTa paper](https://doi.org/10.1016/j.techfore.2024.123536)
2. **Candidate expansion.** Define the current candidate set as the union of ten semantic seeds, their eligible family publications, and their shared-CPC neighbors. Explain direction and filtering in the actual implementation, the CPC cap of ten per code and 100 unique CPC additions overall, and the citation-count preselection. Give added patents their own text similarity. Preserve the seed, family, or CPC origin in the result record. [Expansion implementation](../../backend/src/kg/expander.py)
3. **GraphSAGE.** Explain that the inference graph includes the candidates and context-only patents. Family, shared-CPC, and shared non-patent reference links connect publications. Show the mean-neighbor aggregation and explain text, citation counts, family size, jurisdiction, and domain features. Document checkpoint provenance and the prediction target from the available training evidence. The current default head provides a per-patent novelty proxy, min–max scales it within the candidate set, and ranks by `0.70 × semantic similarity + 0.30 × graph score`. Explain how the novelty proxy can promote a candidate even if that candidate has weaker text similarity. [GraphSAGE paper](https://proceedings.neurips.cc/paper/2017/hash/5dd9db5e-Abstract.html) · [Reranking implementation](../../backend/src/gnn/reranker.py)
4. **Evidence and follow-up.** Show how the UI exposes publication IDs, discovery route, related publications, and score components. Describe the per-concept searches and the five screening dimensions in a compact table. State the weights and technical-depth adjustment. Explain how the guidance selects overlaps and possible further comparisons. Treat these scores as research heuristics. Evaluate evidence grounding and actionability using document review. [Assessment implementation](../../backend/src/evaluation/patentability_engine.py)

## Results already available

The local pilot uses 16 prompts that share four reference sets on the same 36,353 indexed text groups. The external pilot uses 40 DAPFAM query families and a fixed sampled collection of 1,792 target families. DAPFAM provides citation-derived family-level judgments. The external pilot evaluates only the text rankers and fusion, with a higher concentration of labeled positives than the full target collection. [Retrieval validation report](../reports/retrieval-validation.md) · [DAPFAM study](https://arxiv.org/abs/2506.22141)

| Method | Local Recall@10 | Local nDCG@10 | DAPFAM sample Recall@10 | DAPFAM sample nDCG@10 |
| --- | ---: | ---: | ---: | ---: |
| BM25 | 14.06% | 0.1272 | 23.55% | 0.5170 |
| PatentSBERTa + FAISS | 15.63% | 0.1168 | 26.57% | 0.5813 |
| Dense + graph expansion, ranked by cosine | 15.63% | 0.1168 | — | — |
| Dense + graph expansion + default GraphSAGE | 14.06% | 0.1067 | — | — |
| BM25 + dense using reciprocal rank fusion | 14.06% | 0.1574 | 28.44% | 0.6169 |

The fusion row is a new exploratory calculation from the saved ranked lists in `artifacts/benchmarks/local-retrieval.json` and `artifacts/benchmarks/dapfam-retrieval.json`. Each candidate contributes `1/(60 + rank)` for each list in which it appears. Sum the two contributions, sort descending, break ties by canonical ID, and score the first ten against the original labels. The source rankings have depth ten locally and 100 on DAPFAM. Report those depths with the numbers and use a fixed depth for the confirmatory runs. [Original RRF method](https://cormack.uwaterloo.ca/cormack/cormacksigir09-rrf.pdf)

The local pilot shows a one-pair recall gain for dense over BM25, and BM25 places the first known hit earlier on average. Cosine-only expansion leaves the top ten unchanged on all 16 local queries. With exact cosine search over the same corpus, adding already-indexed patents to a pool seeded by its exact top ten cannot improve that ranking under the same eligibility and grouping rules. The default GraphSAGE blend changes the order, lowers local top-ten recall, and takes longer. The local median goes from **0.109 s** for dense retrieval to **5.080 s** with expansion and **22.765 s** with GraphSAGE. The external fusion result supports testing a stronger baseline on a larger collection. [Pilot method and timing conditions](../reports/retrieval-validation.md)

## Validation plan

### A. Primary comparison on short invention descriptions

1. **Build a new query set.** Start with roughly 60 independently chosen query families across the six local domains, aiming for a mix of easy vocabulary matches and descriptions that use different terminology. Make each query a short, public, human-written description of a mechanism. Avoid patent numbers, verbatim document titles, citation lists, and distinctive copied phrases. Freeze prompts and the split by query family before reviewing test rankings. Treat paraphrases of one invention as repeats within that family.
2. **Define eligible results consistently.** For retrospective searches, remove the query's own family and use candidate publication dates before the selected query cutoff. Apply eligibility before candidate selection for every method. Record unknown dates as an explicit exclusion or a separate sensitivity run. Keep method and graph settings fixed after development, and screen for later edges, citation counts, training data, and other information unavailable at the cutoff. If the available graph or checkpoint only supports the present-day snapshot, label that experiment retrospective and report the limits of temporal control.
3. **Create comparable judgments.** Pool equal depths from every method. Collapse publication variants to a predeclared family representative and shuffle results with method, score, and rank hidden. Ask two independent reviewers to give a grade of 0 for unrelated, 1 for a relevant component or adjacent technique, or 2 for material disclosure of the query's mechanism. Keep a short rationale and passage for grade 2. Report agreement before resolving disagreements. Record the count of unjudged results and interpret measured recall against the observed reference pool.
4. **Run the baselines on the same eligible texts.** Use BM25, PatentSBERTa with exact cosine, BM25 plus dense RRF, dense plus graph candidates with untouched cosine, and the current 70/30 GraphSAGE blend. Add an inexpensive graph baseline that favors candidates reached from multiple seeds or by stronger link types. Compare rerankers on the same pooled candidates. Compare generators at an equal candidate budget.
5. **Measure ranking and candidate generation separately.** Use graded nDCG@10 as the primary ranking measure. Report recall of grade-2 references at 10 and 50, MRR@10, candidate recall at a fixed review budget, and latency. For each of family-only, CPC-only, and combined expansion, count new judged relevant families, changes in rank, and which link led to each addition. Break down shared-reference edges in GraphSAGE separately if feasible. Show paired differences and 95% bootstrap intervals over independent query families, plus per-domain outcomes and failure examples. Specify the graph-vs-hybrid comparison before the held-out run.

### B. External replication on DAPFAM

Expand the current title-and-abstract experiment to the full fixed target collection, or choose a larger prespecified slice if resource limits require it. Run BM25, dense, and RRF at the same input depth. Report IN-domain and OUT-of-domain retrieval separately using DAPFAM's distinction. Document label coverage, time eligibility, family exclusions, and the distinction between citation recovery from patent text and searching from a short inventor description. Evaluate the graph on a public benchmark only when its relation data match the corpus and its construction avoids giving the model access to evaluation citation links. CLEF-IP is an optional second benchmark if time permits. [DAPFAM study](https://arxiv.org/abs/2506.22141) · [CLEF-IP 2011 collection](https://researchdata.tuwien.at/records/s7jbf-nzp35)

### C. Existing systems comparison

| Comparator | What to compare |
| --- | --- |
| **Google Patents** | Run a small, predeclared task set using a documented query budget. Record keyword/CPC reformulations, first useful family, time to evidence, and relevant results outside the local corpus. Google Patents offers CPC search and prior-art keyword extraction. [Google Patents search help](https://support.google.com/faqs/answer/7049475?hl=en) |
| **Espacenet** | Compare a guided classification and family workflow on the same public tasks. Record search steps and access to source evidence. Its worldwide index and classification tools make it a meaningful workflow comparator. [EPO Espacenet documentation](https://www.epo.org/en/searching-for-patents/technical/espacenet) |
| **Patsnap Eureka** | Compare documented novelty-search capabilities such as technical feature extraction, multi-strategy retrieval, and feature-by-reference review. Record actual task performance only if we can run equivalent tests with access. [Patsnap Novelty Search documentation](https://help.patsnap.com/hc/en-us/articles/38547096847645-Novelty-Search) |
| **Published research systems** | Include SEARCHFORMER for patent-specific relevance training and the SIGIR graph-based search engine for a citation-trained graph approach. Use the published evaluations to discuss inputs and objectives. Add a head-to-head model result only when runnable artifacts and matched inputs allow it. [SEARCHFORMER](https://www.sciencedirect.com/science/article/abs/pii/S0172219023000224) · [Graph-Based Patent Search Engine](https://doi.org/10.1145/3539618.3591842) |

For the product comparison, preserve exact queries, filters, timestamp, and result IDs. Count results inside and outside the local corpus separately. Report this as a comparison of real search workflows on those tasks. Use the same-corpus experiment to estimate the effects of ranking changes.

### D. Validate the evidence view and guidance

Use the same ranked lists in both conditions. Give reviewers either the ranked publications alone or the publications with provenance and concept-level evidence. Counterbalance the order across a small pilot with distinct tasks. Ask each reviewer to find a relevant document and explain which feature it discloses. Measure time to first useful evidence, correctness of the cited passage, and whether the participant identifies a defensible next step. For recommendations, have independent reviewers score support from cited documents, specificity, and actionability. Record unsupported claims and results with missing sources. Use descriptive results with a small sample. This checks research utility and supports a discussion of the five screening dimensions.

### E. Measure time with a repeatable protocol

Report cold and warm runs, hardware, corpus and model versions, number of runs, median and p95, and timing boundaries. Break out query preparation, encoding, retrieval, graph lookup, GraphSAGE, and guidance. Repeat the same queries under the same machine and cache conditions. Put controlled retrieval and full user-facing times in different rows. Report a basic quality–latency trade-off so the cost of reranking is visible. [Existing cache measurements](../reports/performance-verification.md)

## Order of work before drafting

1. **Freeze the question and scoring protocol.** Pick a public motivating case without selecting it for a particular ranking outcome. Freeze partitions, primary metric, eligibility policy, and experimental settings.
2. **Finish the retrieval evidence.** Add the fixed-depth RRF baseline to the reproducible runner, scale up DAPFAM, collect independent local judgments, and run matched-budget graph ablations.
3. **Check the research workflow.** Run the small product comparison and evidence review. Label any user study as exploratory according to its sample and design.
4. **Lock the paper's main claim to the results.** If graph structure adds useful context but offers no held-out ranking gain, report that result. Make the practical contribution the traceable workflow and the measured trade-offs. If graph ranking improves a defined slice, report the slice, effect size, and cost.
5. **Draft the paper after evidence review.** Write methods and results first, then introduction, discussion, and abstract. Include a query-manifest template, grading rubric, ranking settings, and scripts in the reproducibility materials.
