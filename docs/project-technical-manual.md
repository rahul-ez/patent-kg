# Graph-Enhanced Patent Intelligence Platform
## Project Technical Manual

This manual describes the database design, research workflow, and operating boundaries of the application. Use the repository README for current setup and startup instructions. [Setup](../README.md) · [Architecture](architecture.md) · [Data flow diagrams](diagrams/data-flow.md)

## Table of Contents

1. [Project Overview, Motivation & Industrial Scope](#1-project-overview-motivation--industrial-scope)
2. [End-to-End System Pipeline Architecture](#2-end-to-end-system-pipeline-architecture)
3. [Component Deep Dive](#3-component-deep-dive)
4. [Database Design and Implementation](#4-database-design-and-implementation)
5. [Conceptual Data Modeling (ER/EER Design)](#5-conceptual-data-modeling-ereer-design)
6. [Relational Model, Normalization & 3NF](#6-relational-model-normalization--3nf)
7. [Three-Schema Database Architecture](#7-three-schema-database-architecture)
8. [Relational Algebra Formulations](#8-relational-algebra-formulations)
9. [SQL Implementation Portfolio](#9-sql-implementation-portfolio)
10. [Database Security & Application Access Control](#10-database-security--application-access-control)
11. [Transaction Processing, ACID & Concurrency Control](#11-transaction-processing-acid--concurrency-control)
12. [AI Methods & Societal Considerations](#12-ai-methods--societal-considerations)
13. [Execution Runbook & Verification](#13-execution-runbook--verification)
14. [Technical Design Questions](#14-technical-design-questions)

## 1. Project Overview, Motivation & Industrial Scope

### 1.1. Problem statement

Patent descriptions often express related mechanisms using different terminology. Text similarity helps identify candidate publications across wording differences. Family and classification links provide a separate signal for exploring what those candidates are related to. A researcher needs the publication IDs, source of each match, and evidence behind the ranking to interpret those signals.

### 1.2. Platform scope

A signed-in researcher submits an invention idea, retrieves related publications, inspects their graph connections, and can request a preliminary evaluation or design improvement guidance. Saved cases retain the input, settings, and output of individual runs. The catalog covers the available source exports. Evaluation scores and eligibility flags support research and review of the underlying evidence.

## 2. End-to-End System Pipeline Architecture

1. The React application authenticates the researcher and submits the idea, semantic seed count, and graph ranking mode to FastAPI. References to private cases or runs are checked against the signed-in account.
2. NLP produces a cleaned query, keywords, and entities through configured Gemini processing or a local fallback.
3. The backend computes one private query vector and searches the FAISS index. It resolves candidate row positions to publication IDs and attaches canonical metadata.
4. Neo4j expands the seeds through patent family links and shared Cooperative Patent Classification (CPC) codes. Added candidates receive semantic scores and provenance.
5. When graph data and the compatible checkpoint are available, GraphSAGE scores the query subgraph. Retrieval groups identical publication texts while retaining the related legal publication IDs.
6. The pipeline returns ranked results and a saving status. If saved, the run and its results are committed together.
7. Evaluation and improvement are separate requests. They can use an owned saved run. Each has its own computation and saving status. Saved Cases reopens the stored responses without rerunning the models.

MySQL stores structured catalog and private research data. Neo4j and FAISS are derived from catalog data. The embedding cache is shared for public patent text only. [Data flow diagrams](diagrams/data-flow.md) · [Integration verification](reports/integration-verification.md)

## 3. Component Deep Dive

### 3.1. Data engineering and ETL lineage

The source exports cover AI, Automotive, Energy, IoT, Mechanical, and Medical. Offline processing normalizes patent metadata and separates assignees, inventors, classification codes, families, citation counts, and literature references into importable data. MySQL preserves canonical publication IDs and the many-to-many memberships in the source domains.

```text
Source exports → normalized import data → MySQL catalog
                                             ├─→ Neo4j projection
                                             └─→ retrieval export → FAISS + publication mapping
```

The October 2026 verification recorded **58,428 canonical publications**, **58,428 Neo4j Patent nodes**, and **zero stub Patent nodes**. The loaded index contained **36,353 distinct text inputs**. Several publications can share indexed text while retaining their individual IDs and graph links. The projection verification recorded 749,202 CPC assignment links and 277,934 literature citation links. These counts describe the verified dataset. [Migration verification](reports/database-migration-status.md#verified-source-and-projection-counts) · [Index and benchmark figures](reports/performance-verification.md#controlled-beforeafter-measurement)

### 3.2. Hybrid NLP processing

The production NLP path requests structured cleaned text, keywords, and entities from Gemini 2.5 Flash when configured. The local spaCy path supports processing when Gemini is unavailable or its response cannot be used. The response records which source was used. The cleaned idea is the query input. Catalog vectors use the indexed patent text preparation, based on the title and abstract. The query encoder must match the encoder and dimensions of the loaded index. [NLP code](../backend/src/nlp/) · [Retrieval pipeline](../backend/src/integration/pipeline.py)

### 3.3. Dense semantic retrieval

The verified index uses PatentSBERTa with 768-dimensional vectors. FAISS searches normalized vectors by inner product, which is equivalent to cosine similarity for unit vectors. `top_k` controls the number of semantic seeds and the later graph expansion can add more candidates. The response distinguishes `faiss`, `kg_family`, and `kg_cpc` origins.

A shared public-patent vector resolver reuses compatible FAISS vectors when the input text matches exactly. It batches missing text encodings in groups of up to 32 and can retain public vectors in a bounded memory cache and local SQLite cache. Cache validity depends on the input text and the encoder/index revision. Query embeddings and case results remain outside the shared vector cache. Stage timings measure pipeline work separately from HTTP handling and persistence. [Performance and invalidation](performance.md)

### 3.4. Knowledge graph expansion

The projection includes Patent, Domain, Company, Inventor, CPCCode, and Paper nodes. Relationships include `IN_DOMAIN`, `OWNS`, `INVENTED`, `HAS_CPC`, `CITES_PAPER`, `SIMPLE_FAMILY_MEMBER`, and `EXTENDED_FAMILY_MEMBER`. Family expansion and CPC sibling expansion are separate. The expander applies a per-code limit and caps the deduplicated CPC sibling list at 100 across the query. If the graph connection fails, the pipeline can still return the semantic matches with its graph status. Fetching graph slices for display is read-only. [Projection code](../backend/scripts/database/sync_mysql_to_neo4j.py) · [Expander](../backend/src/kg/expander.py) · [Graph API](../backend/api/routers/kg.py)

### 3.5. Query-time GraphSAGE and hybrid ranking

The pipeline builds a PyTorch Geometric subgraph from the candidates and selected neighbors. With the 768-dimensional index, a node has 780 features. The added features are three log-transformed counts for outgoing citations, incoming citations, and family size, three jurisdiction indicators, and six domain indicators. The default checkpoint architecture projects 780 inputs to 256 features, then uses three GraphSAGE layers with widths 128, 64, and 32. The model includes a residual connection and a novelty prediction head.

The `novelty` mode uses the model's structural novelty prediction. The `graph_sim` mode uses learned graph similarity. The default blend is `0.70 × semantic_score + 0.30 × graph_score` when graph scoring succeeds. The API can return semantic ordering when the graph scoring step is skipped or fails. Graph scores depend on the candidate subgraph. [Model](../backend/src/gnn/model.py) · [Graph features](../backend/src/gnn/graph_builder.py) · [Scoring](../backend/src/gnn/scorer.py)

### 3.6. Patentability evaluation engine

The evaluator measures five screening dimensions and publishes the scores and weights used to construct its verdict.

| Dimension | Weight | Signals used by the evaluator |
| --- | ---: | --- |
| Novelty | 30% | Semantic distance from retrieved prior art, with structural novelty when applicable. |
| Non-obviousness | 35% | Evidence such as classification distance, citation isolation, and concept-combination signals. |
| Landscape | 15% | Citation density, active status, and assignee concentration. |
| Claim breadth | 10% | CPC depth and the dispersion of classifications as proxies. |
| Timing | 10% | Publication years and recency signals. |

When numerical structural novelty scores are available, the novelty calculation blends semantic novelty at 60% with structural novelty at 40%. Otherwise it uses semantic novelty alone. The overall weighted score is pulled toward 50 as the technical-depth confidence falls. The rule-based India eligibility flags are returned separately from the numerical score. Fast mode skips selected Gemini-heavy sub-scorers. [Evaluation engine](../backend/src/evaluation/patentability_engine.py) · [Novelty scorer](../backend/src/evaluation/novelty_scorer.py)

### 3.7. Improvement agent

The improvement agent diagnoses weaknesses from the analysis and selects technical strategies from rules and a domain opportunity matrix. Gemini can explain these strategies in natural language. The application also has deterministic fallback guidance. Suggestions should be inspected alongside the overlaps, evidence, and practical engineering constraints. The frontend renders recommendation Markdown as formatted headings, paragraphs, and lists. [Agent](../backend/src/improvement/agent.py) · [Explanation generator](../backend/src/improvement/generator.py) · [Recommendations page](../frontend/src/pages/ImprovementAgentPage.tsx)

### 3.8. Frontend and visualizations

The frontend uses React 19, Vite 8, TypeScript, Tailwind CSS, React Flow, and Zustand, with the declared versions resolved through the lockfile. The application routes below are implemented in the React router.

| Route | Purpose |
| --- | --- |
| `/signup`, `/login` | Account registration and sign-in. |
| `/analyze`, `/pipeline` | Idea entry and progress while submitting analysis. |
| `/results/nlp`, `/results/patents` | Processed query and related publications, with provenance and available scores. |
| `/results/graph`, `/results/gnn` | Interactive graph slices and the effect of ranking weights. |
| `/results/evaluation`, `/results/improvements` | On-demand screening and design guidance. |
| `/results/cases` | Case list and restoration of owned runs. |

[Frontend package manifest](../frontend/package.json) · [Routes](../frontend/src/App.tsx)

## 4. Database Design and Implementation

| Storage | Responsibility |
| --- | --- |
| MySQL 8.4 and InnoDB | Authoritative patent catalog, application accounts, sessions, research cases, runs, and snapshots. Primary and foreign keys enforce relationships. |
| Neo4j | Derived public property graph for candidate expansion and graph exploration. The Compose file specifies a Community image. |
| FAISS | Derived semantic index and vector-position-to-publication mapping. |
| In-memory and SQLite embedding cache | Disposable optimization for reusable public patent vectors. |

The base schema and authentication migration define **23 tables, 101 columns, and 23 foreign keys**. The runtime uses SQLAlchemy sessions with parameterized SQL. Rebuilding the public graph or index is an offline operation independent of private case persistence. [Database guide](database/README.md) · [Base schema](../database/sql/01_schema.sql) · [Authentication schema](../database/sql/05_auth.sql) · [Compose configuration](../docker-compose.yml)

## 5. Conceptual Data Modeling (ER/EER Design)

### 5.1. Entities and associations

The patent catalog includes independently identified publications, domains, assignees, inventors, CPC codes, literature references, and dated citation snapshots. Junction relations hold the many-to-many associations. Patent families connect two publications through a typed relationship.

The research model includes accounts, roles, cases, analysis runs, evaluations, and recommendations. A run belongs to a case and has its own primary key. Evaluations and recommendations are existence-dependent on a run and have their own primary keys. Run-to-patent results use a composite key made up of the parent IDs. Sessions and throttle windows are operational authentication records.

### 5.2. Cardinality and participation

| Relationship | Implemented constraint |
| --- | --- |
| Patent to preferred domain | A patent references zero or one preferred domain. A domain can be preferred by many patents. |
| Patent to full domain memberships | Many-to-many through `patent_domains`. |
| Patent to assignee, inventor, CPC code, or literature reference | Many-to-many through the corresponding junction. |
| Patent to citation snapshot | Each snapshot references one patent. One patent may have multiple dated observations. |
| User to case | A case has at most one owner in the schema. New private cases receive the current user's ID. Ownerless legacy cases can exist. |
| Case to run | Each run belongs to one case. A case can contain zero or more runs. |
| Run to patent | Many-to-many through `run_patent_results`. Relationship attributes include rank, source, and scores. |
| Run to evaluation | Zero or one evaluation per run, enforced by a unique run foreign key. |
| Run to recommendation | Zero or more recommendations per run. Their positions are unique within the run. |
| User to role or session | Roles use a many-to-many junction. A session references exactly one account. |

### 5.3. ER diagrams and relational mapping

The Chen sheets show the catalog and analysis relationships. The full relational mapping includes the junction and authentication relations, the keys, and their references. [Diagram downloads and mapping](database/README.md) · [Full schema model](database/er-model.mmd)

## 6. Relational Model, Normalization & 3NF

### 6.1. Representative functional dependencies

| Determinant | Dependent data |
| --- | --- |
| `patent_id` | Title, abstract, publication metadata, and preferred domain ID. |
| `domain_id` | Domain name. |
| `assignee_id`, `inventor_id` | The name in the corresponding entity relation. |
| `cpc_code` | Classification section and description. |
| `case_id` | Owner reference, title, draft idea, status, and timestamps. |
| `run_id` | Parent case, query identifier, captured idea, settings, state, timestamps, and stored response. |
| `(run_id, patent_id)` | Rank, source, and scoring attributes for the returned publication. |
| `(patent_id, observed_on)` | Citation count for that observation. |
| `token_hash` | The session's user and timestamps. |

`(run_id, rank_position)` is an alternate key for ranked results. `query_id` can recur because distinct runs can evaluate the same query.

### 6.2. Normalization through 3NF

- **1NF.** Expand repeating assignees, inventors, CPC codes, and other associations into atomic values stored in separate rows. A patent with three assignees has a patent entity row and three patent-assignee junction rows.
- **2NF.** Move facts that depend on part of a composite key into the entity relation for that key. An assignee name depends on `assignee_id`, so it is held in `assignees`. Rank and scores in `run_patent_results` depend on the whole run/publication pair.
- **3NF.** Separate non-key determinants from the data they determine. A patent identifies a preferred domain ID and that domain identifies a name. The schema stores the name in `domains` and references the domain by ID. Similarly, a run refers to its case, and the case stores the owner reference.

The normalized catalog and case facts support joins and constraints. The system intentionally keeps JSON response snapshots and a record of the idea text at the time of a run so the UI can restore a prior analysis. These payloads can repeat facts from structured columns. The examples demonstrate normal forms for the structured facts under the stated dependencies. [Base schema](../database/sql/01_schema.sql)

## 7. Three-Schema Database Architecture

| Level | Implementation example |
| --- | --- |
| External | React screens, API response schemas, and views such as `vw_patent_retrieval`. |
| Conceptual | The entity and relationship definitions, implemented as catalog and research tables with keys and constraints. |
| Internal | InnoDB table organization, primary and secondary indexes, and storage and transaction settings. |

A secondary index can change query access paths while leaving the published data model intact. Neo4j and FAISS are separate derived representations fed by the same catalog. [Relational schema](../database/sql/01_schema.sql) · [Reporting views](../database/sql/02_reporting_views.sql)

## 8. Relational Algebra Formulations

Write σ for selection, π for projection, ⋈ for join, γ for grouping with aggregation, and ÷ for division.

- **Selection and projection (Q1).** Join Patents to Domains by preferred domain ID. Select preferred domain AI and publication year ≥ 2020, then project the publication ID, title, and year.
- **Join and aggregation (Q2).** Join Assignees with PatentAssignees, group by assignee, count linked publications, and select groups with a count of at least ten.
- **Division (Q5).** Build the distinct pairs AssigneeSections(assignee_id, section) by joining the assignee and CPC associations through publications. Divide by TargetSections(section), where the requested set is A, G, and H. The SQL equivalent filters to those sections and applies `HAVING COUNT(DISTINCT c.section) = 3` after grouping by assignee.

The corresponding algebra expressions use the joins and groupings described above.

```text
Q1  π[patent_id, title, publication_year](
        σ[name = 'AI' AND publication_year ≥ 2020](Patents ⋈[domain_id] Domains))

Q2  σ[patent_count ≥ 10](
        γ[assignee_id, name | COUNT(patent_id) → patent_count](
            Assignees ⋈[assignee_id] PatentAssignees))

Q5  AssigneeSections(assignee_id, section) ÷ TargetSections(section)
```

[Query portfolio](../database/sql/04_query_portfolio.sql)

## 9. SQL Implementation Portfolio

### 9.1. DDL and integrity

Primary keys and foreign keys enforce identity and references. Common constraints include positive result ranks and recommendation positions, a supported `top_k` range of 1–100, distinct endpoints for family links, and unique ranks per run. Foreign-key delete behavior depends on the relationship. For example, dependent results follow run deletion via a cascade, while deleting an account can set a case's owner reference to null. [Base schema](../database/sql/01_schema.sql)

### 9.2. Reporting views

| View | Contents |
| --- | --- |
| `vw_patent_retrieval` | Publication metadata and its preferred domain name. |
| `vw_domain_year_counts` | Counts by domain and year using full domain memberships. One publication may contribute to multiple domain totals. |
| `vw_case_risk_summary` | Cases and their runs with optional evaluation score, risk, and verdict. The application report adds an owner filter. |

[View definitions](../database/sql/02_reporting_views.sql) · [Application report query](../backend/src/persistence/analysis_store.py#L224)

### 9.3. Query portfolio

| Query | Operation |
| --- | --- |
| Q1 | Select and project preferred AI-domain publications from 2020 onwards. |
| Q2 | Join and group assignee links, retaining assignees with at least ten linked records. |
| Q3 | Use a correlated subquery to find publications cited above their preferred-domain average. |
| Q4 | Join inventors and CPC assignments and count distinct publications per inventor/CPC pair. |
| Q5 | Find assignees with publications covering each of the requested CPC sections A, G, and H. |
| Q6 | Count stored family links using a left join and aggregation, then return the leading publications with multiple links. |
| Q7 | Update draft cases untouched for more than 30 days to archived status. |
| Q8 | Delete failed runs started more than seven days ago. Foreign keys cascade to the dependent run records. |

Q7 and Q8 are modifying SQL examples in the portfolio. For read-only demonstrations, use the SELECT examples Q1–Q6. [Query portfolio](../database/sql/04_query_portfolio.sql)

## 10. Database Security & Application Access Control

**Database privileges.** The administrator-run grant script defines `patent_app` with schema-level SELECT, INSERT, UPDATE, and DELETE, and `patent_reporter` with SELECT on three designated views. These SQL accounts are separate from the application accounts and roles. The Compose setup and configured database credentials determine the runtime principal. A direct SQL reader of the case-risk view can see the rows exposed by that view. Account ownership filtering is applied by the application query. [Grant script](../database/sql/03_roles.sql) · [Application report filtering](../backend/src/persistence/analysis_store.py#L224)

**Application access.** The API stores Argon2id password hashes and only the digests of opaque session tokens. Sessions expire and can be revoked. The browser receives an HttpOnly cookie. Protected writes check a session-bound CSRF value, and authentication requests apply origin checks and shared database rate limits. Private case and run reads and writes use the authenticated owner ID. Saved-run evaluation and improvement load the server's owned snapshot. Ownerless legacy cases are hidden from ordinary accounts and require explicit operator assignment. [Authentication and ownership](authentication.md) · [Verification](reports/auth-verification.md)

## 11. Transaction Processing, ACID & Concurrency Control

### 11.1. Save boundaries

| Request | Atomic save unit |
| --- | --- |
| Retrieval pipeline | Create or lock the owned case, insert the run and ranked results, and update case state within one transaction. |
| Evaluation | Confirm ownership of the run and upsert its evaluation row within a separate transaction. |
| Improvement | Confirm ownership of the run and update its snapshot and recommendation rows within a separate transaction. |

The SQLAlchemy session wrapper commits on success and rolls back on error. The foreign keys, checks, and unique constraints guard relational consistency. InnoDB handles isolation and durability according to the server configuration. Each API response can report its own persistence outcome, so a returned computation can be distinguished from a saved run. [Session handling](../backend/src/persistence/database.py) · [Save operations](../backend/src/persistence/analysis_store.py#L136)

### 11.2. Concurrency behavior

The save operations use `SELECT ... FOR UPDATE` on existing owned records before changes that must be coordinated. The database connection code inherits the configured server isolation level. The guarantees of each save follow from its transaction boundaries, locking reads, and database settings. Computation, graph reads, and persistence span different components. Check constraints and transactions apply to the corresponding MySQL writes. [Persistence implementation](../backend/src/persistence/analysis_store.py#L136)

## 12. AI Methods & Societal Considerations

Patent language embeddings, property graphs, and query-time GraphSAGE offer complementary ways to discover prior art. The platform exposes the candidate source, relevant metadata, and available score components so a researcher can inspect why a result appeared. A narrower corpus or missing abstract can reduce coverage. A strong similarity score or graph connection is evidence for review rather than a legal conclusion.

The evaluation engine includes a rule-based screening component labeled India eligibility. It raises flags for human review, with the relevant code and evidence visible in the application. The weights and thresholds are project heuristics. Gemini calls can send idea and evidence text to the configured service. MySQL ownership checks and the public-only embedding cache address separate boundaries around saved research and reused public corpus data. [Eligibility checker](../backend/src/evaluation/india_eligibility.py) · [Authentication](authentication.md) · [Cache boundaries](performance.md)

## 13. Execution Runbook & Verification

1. Follow the root README for Python and frontend dependencies and environment configuration. Start or connect the configured MySQL and Neo4j services. The supplied Compose mapping exposes MySQL on host port 3307 and Neo4j Bolt on port 7687.
2. For a fresh setup, use the database guide to prepare normalized data, import MySQL, project the graph, and build the FAISS artifacts from the catalog. For an existing installation, follow the additive schema and authentication migration instructions.
3. Run `.\start.ps1` on Windows. It checks that the account schema is accessible first. For an unreachable locally configured Compose MySQL, it can start Docker Desktop and MySQL, wait for health, and retry the storage check. Incomplete schema or access problems are reported separately. Start the configured Neo4j instance separately.
4. Once account storage is ready, the launcher starts or reuses FastAPI on `127.0.0.1:8000` and Vite on `localhost:5173`, then checks the API through the frontend proxy. Logs are under `output/logs/`. The README includes manual server commands.
5. Register or sign in, submit an idea, inspect the returned candidates, and reopen an owned saved run. Evaluation and improvements can be checked separately. Use the documented test commands and opt-in live suites when reproducing verification.

[Setup and startup](../README.md) · [Database preparation and migration](database/README.md) · [Windows launcher](../start.ps1) · [Account readiness probe](../backend/scripts/database/check_account_storage.py)

The October 5 migration check verified publication and graph consistency. The October 18 authentication check tested the live login, analysis, ownership, and restoration flow. The October 30 controlled CPU benchmark recorded 100.22 seconds for the baseline repeat and 9.47 seconds for the optimized warm repeat, with matching result order in that workload. These dated records describe what was tested, including benchmark limits. [Migration](reports/database-migration-status.md) · [Authentication](reports/auth-verification.md) · [Performance](reports/performance-verification.md)

## 14. Technical Design Questions

**Why use both MySQL and Neo4j?** MySQL enforces structured catalog and research constraints. The derived Neo4j graph provides family and CPC traversals. FAISS finds semantic seeds in a vector index, and publication IDs connect the three representations.

**Where does normalization remove redundant data?** Assignee details belong in their own relation, and the junction records just the assignment keys. Domain names likewise live in the domain relation. This gives each editable description a single owner in the structured data model.

**How does Q5 express relational division?** It groups an assignee's publications over the selected CPC sections and compares the count of distinct matched sections to the size of the requested set.

**What protects a private run?** A valid session identifies the user. The API and repository check that the run belongs to a case owned by that user. Saved-run endpoints use the stored authorized evidence.

**What saves atomically?** A retrieval save commits its run and ranked results together. Evaluation and recommendation saves have independent transactions. Each request reports whether its output was persisted.
