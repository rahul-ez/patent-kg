# Intelligent Patent Feasibility and Improvement Platform

**Project report**

> **Print format.** Use A4 paper and Times New Roman throughout. Set body text to 12 pt, chapter headings to 16 pt bold, and subsection headings to 14 pt bold. Place each figure caption below its image and keep the caption and image together. Aim for approximately 20 pages and use pink spiral binding for the printed copy. Markdown records the content and heading hierarchy. Apply the fonts, point sizes, and page breaks when laying out the print copy.

**Suggested pagination.** Allocate 2 pages to Chapter 1, 3 pages to Chapter 2, 2 pages to Chapter 3, 2 pages to Chapter 4, 4 pages to Chapter 5, 2 pages to Chapter 6, about half a page to Chapter 7, 1 page to Chapter 8, and 3 pages to Chapter 9. Give each DFD level one page. Figure 5 is already sized for A4 portrait. Keep it on a dedicated page at the largest size that fits the margins and place its discussion on the neighboring page. Page counts vary with the export template and figure sizing.

## 1. Introduction

This chapter introduces the patent research problem, the platform's database architecture, and the combination of retrieval and graph analysis that supports its objectives.

Researchers and product teams often need to find earlier publications that describe a mechanism similar to an invention idea. A keyword query can surface documents with matching vocabulary, but technical synonyms and differences in drafting can hide useful publications. Search results can also contain several publications related to the same invention or documents linked by a classification code. A researcher needs enough context to distinguish a close textual match, a family relationship, and a result that shares only a broad technical classification.

The Intelligent Patent Feasibility and Improvement Platform accepts a technical idea, retrieves related patent publications, and presents supporting evidence. It provides several views of the same research run, including text processing, similar publications, the knowledge graph, graph-based ranking, patentability indicators, and possible design improvements. The workspace lets an authenticated researcher organize related attempts into cases and reopen the recorded output of a specific run. A researcher can thus compare successive descriptions of the same idea with the evidence used for each attempt.

MySQL is the authoritative database for structured patent facts, accounts, and saved research. Neo4j holds a derived property graph built from the public patent catalog. FAISS provides a searchable vector index, and a mapping translates vector positions to publication identifiers. These components handle different questions. MySQL answers questions about identity, ownership, recorded data, and joins. FAISS finds publications by similarity in an embedding space. Neo4j finds connections such as shared Cooperative Patent Classification (CPC) codes [1] and patent family relationships. A shared publication identifier ties their results together.

The benchmarked corpus contained 58,428 canonical publication records and 36,353 distinct indexed text inputs. The counts represent different things. Multiple publications can share a title and abstract while having different identifiers, jurisdictions, or graph relationships. The platform can reuse the text embedding and group equivalent result text while preserving the related publication IDs. Likewise, sharing a CPC code or belonging to the same family supplies evidence of a relationship rather than a reason to delete a publication.

### 1.1 Objectives

- Build a structured catalog that preserves publication identifiers, classifications, contributors, families, and references.
- Accept an invention idea as text and find relevant patent evidence through semantic similarity and graph relationships.
- Present candidate sources, score components, and related publications so users can trace a result to its evidence.
- Support an on-demand preliminary assessment and improvement guidance against the retrieved evidence.
- Let authenticated users maintain and reopen their own cases, runs, and saved results.
- Demonstrate the complementary use of normalized relational tables, transactional persistence, a property graph, and a derived vector index.

### 1.2 Scope

The platform supports English-language descriptions of technical ideas, research over the imported corpus, discovery of related publications, and private case management. Its database includes patent metadata and selected relationships supplied by source exports. Analysis uses the available text, graph, and metadata to guide investigation. Official filing, legal opinions, full claim construction, exhaustive prior-art coverage, and real-time updates from patent offices fall outside the project scope.

### 1.3 Innovative component

The central innovation is the combination of semantic retrieval with graph evidence. PatentSBERTa [2] maps the cleaned idea and patent text into vectors. FAISS [3] searches the indexed vectors for an initial set of similar publications. Neo4j then finds family members and CPC neighbors of those seeds, subject to expansion limits. With the trained checkpoint and graph context available, GraphSAGE [4] uses neighborhood information to produce structural scores for reranking. The response retains each candidate's source, such as semantic retrieval, family expansion, or CPC expansion. The user can see why a candidate entered the result set and compare that origin with its scores.

The same public text embeddings are reused across search expansion and graph preparation. A private query vector is computed for the request, while reusable public patent vectors can come from the existing FAISS index, an in-memory cache, or a local SQLite cache. Saved analyses retain the result used at the time of the run, including related publications, score fields, and stage timings. This supports reproducibility within the workspace while avoiding repeated encoding of unchanged public text.

## 2. Software Requirement Specification

This chapter identifies the environment needed to run the application, the responsibilities of its modules, and the requirements that govern data integrity, access, performance, and failure handling.

### 2.1 Software requirements

| Component | Software and purpose |
| --- | --- |
| Client | A modern browser for React, TypeScript, React Router, and the interactive graph and chart views. |
| Frontend development | Node.js with npm and Vite. The repository's frontend test commands target Node 24 or newer. |
| API | Python with the packages in `backend/requirements.txt`. FastAPI and Uvicorn serve requests. Pydantic validates payloads. |
| Relational persistence | MySQL 8.4 in the supplied Compose configuration, using InnoDB, SQLAlchemy, and PyMySQL. |
| Graph traversal | Neo4j Community with Bolt connectivity and the Neo4j Python driver. |
| Analysis | spaCy for local text processing, Google's Gemini client for configured AI features, Sentence Transformers with PatentSBERTa, FAISS CPU, and PyTorch/PyTorch Geometric for GraphSAGE. |
| Runtime configuration | A local `.env` derived from `.env.example`, populated database services, a matching FAISS index and metadata map, and a model checkpoint for live graph reranking. Docker Compose provides the database services. |

For local operation, prepare or connect the database services, install the backend and frontend dependencies, and configure the environment. Use the database setup and migration instructions appropriate to a fresh or an existing installation. On Windows, `start.ps1` starts or reuses the frontend and API after the database prerequisites are available. It checks readiness through the frontend proxy. The app defaults to port 5173 and the local API to 8000. [Project setup](README.md) · [Database setup](docs/database/README.md)

### 2.2 Hardware requirements

The application runs on a 64-bit development workstation. A practical starting configuration is a four-core processor, 16 GB of RAM, and SSD storage. This is a sizing recommendation for concurrent local use of the application, databases, and CPU model inference. The project has no certified minimum configuration. Plan disk space for the raw and processed patent exports, MySQL and Neo4j data directories, FAISS artifacts, model files, and any backups. Local CPU execution is supported and was used in the documented performance comparison. A GPU is optional for a compatible training or inference setup. Internet access is needed for initial dependencies and optional Gemini calls, while a prepared local setup can use local fallbacks for supported stages.

### 2.3 Functional requirements

| Module | Required behavior and observable output |
| --- | --- |
| FR-01 Account and session management | Register an account, verify sign-in credentials, establish a revocable session, and let the user sign out. Require a valid session for protected pages and API operations. |
| FR-02 Case management | Create and list cases under the signed-in account. Save and access multiple distinct runs within a case. Restore the idea text and stored results of the selected run. |
| FR-03 Idea intake and NLP | Accept a technical description and search settings. Prepare a cleaned query and extract keywords and entities. Report the source used for processing. |
| FR-04 Semantic retrieval | Embed the prepared query and select the nearest indexed patent texts. Resolve index positions to publication IDs and enrich them with available catalog facts. Allow the user to inspect rank, source, similarity, and metadata. |
| FR-05 Knowledge graph expansion | Follow family links and shared CPC codes from initial candidates. Limit expansion, exclude already selected publications from duplicate insertion, and mark the source of each added candidate. |
| FR-06 Graph ranking and grouping | Build a per-query subgraph and run GraphSAGE when resources are available. Expose semantic, graph, combined, and novelty fields where computed. Group results with identical text and retain their related publication IDs. |
| FR-07 Preliminary evaluation | Assess the selected idea against retrieved evidence, optionally using a saved run. Return five dimensions, their weighted contributions, confidence, risk, and an overall screening verdict. |
| FR-08 Improvement guidance | Identify overlaps and weaknesses, then return proposed strategies and alternatives. Let the user examine the supporting evidence and keep guidance with its originating run when persisted. |
| FR-09 Graph visualization and reporting | Render selected graph slices with labeled nodes and edges. Support catalog reports and apply account ownership to private case reports. |
| FR-10 Corpus preparation | Normalize imported publication data, load MySQL, synchronize the graph projection, and build a consistent FAISS index and metadata mapping through offline scripts. |

The normal workflow starts with sign-in, followed by opening or starting a case and submitting an idea. The response supplies ranked publications, provenance and the available graph scores. The researcher can inspect that evidence and separately request evaluation or improvements. The backend records whether each response was saved, and the user can reopen a persisted run through Saved Cases.

The evaluation implementation weights novelty at 30%, non-obviousness at 35%, landscape at 15%, claim breadth at 10%, and timing at 10%. It pulls the weighted result toward 50 as confidence decreases, so low technical detail leads to a less decisive screening score. The rule-based eligibility indicator is displayed as a separate flag. Scores and flags are preliminary research aids. The source weights and confidence adjustment are implemented in the [evaluation engine](backend/src/evaluation/patentability_engine.py).

### 2.4 Non-functional requirements

| Requirement | Implementation or verification criterion |
| --- | --- |
| Data integrity | Enforce keys and reference constraints in MySQL. Save related run facts and snapshots through transactional operations. Allow repeated analyses of the same normalized query through distinct run IDs. |
| Access control | Store Argon2id password hashes and session-token digests. Use expiring HttpOnly cookies, origin checks, a session-bound CSRF token, and login throttling. Apply owner filtering before private results are read or changed. |
| Performance | Bound graph expansion, reuse public vectors, batch encoder misses, and record stage timings. Evaluate latency using known workloads and documented measurement boundaries. |
| Fault handling | Report when graph expansion or GraphSAGE is unavailable and display the results that were computed. Report saved or unsaved status separately from successful computation. Use local NLP or guidance where a supported fallback is available. |
| Traceability | Retain publication IDs and provenance, disclose grouped publications, and keep historical run payloads tied to their originating inputs. |
| Maintainability | Separate the UI, API, persistence, graph traversal, embedding, and offline preparation modules. Keep graph and index rebuilds independent of routine user requests. |
| Privacy | Scope ideas, cases, and saved outputs to the owning account. Share public catalog vectors across requests. Configured Gemini calls may receive the idea and relevant evidence as prompt input. |
| Usability | Make patent IDs, available metadata, and score definitions inspectable. Present saving and fallback states in the UI so users can tell which results they can reopen. |

## 3. Entity-Relationship Diagram

The conceptual model describes the entities, attributes, and relationships that the application needs to represent. The diagrams use Chen notation [5]. Rectangles represent entities, diamonds represent relationships, and ovals represent attributes. Underlined attributes identify keys. The numbers and ranges alongside connections express relationship cardinality. The figures show core conceptual attributes. Figure 5 gives the full table-level mapping.

### 3.1 Patent catalog

Figure 1 places Patent at the center of the catalog model. A publication has an identifier, text, year, status, and citation count. It can be associated with several assignees, inventors, CPC codes, and non-patent literature references. A publication can have multiple dated citation snapshots. The recursive family relationship connects one publication to another and records a relation type.

![Chen ER model for the public patent catalog](output/report-diagrams/03-er-sheet-1.png)

*Figure 1. Chen ER diagram for patent publications, contributors, classification, citations, and family relationships.*

The 1:N domain link in Figure 1 represents the preferred display domain carried by the publication record. This foreign key can be null. The physical model also includes `patent_domains` so each publication can preserve all memberships inherited from the source collections. Associative tables store the many-to-many links with contributors, codes, references, and related publications. As a result, correcting an assignee name or classification description updates its own record and leaves the linked publication IDs intact.

### 3.2 Accounts and saved research

Figure 2 connects accounts and roles to cases, analysis runs, and generated outputs. An account may own multiple cases. The schema allows a case to lack an owner for legacy records, while newly created private cases receive the signed-in account as their owner. Each run belongs to one case. An individual case can have several independent runs that use different descriptions or settings.

![Chen ER model for accounts and analysis](output/report-diagrams/03-er-sheet-2.png)

*Figure 2. Chen ER diagram for user roles, case ownership, analysis runs, retrieved publications, and analysis outputs.*

The retrieval relationship in Figure 2 joins Analysis Run and Patent. A run may retrieve many publications and a publication may be retrieved in different runs. Attributes of this relationship include the rank, source, and scores recorded for that pairing. An analysis run can have zero or one evaluation metric record and zero or more improvement recommendations. Session and throttle records are internal authentication relations shown in Figure 5.

## 4. Data Flow Diagram

The DFD describes how information enters the platform, moves between processes, reaches storage, and returns to the actors. Both levels use the Yourdon-DeMarco convention. A numbered circle is a process, a rectangle is an external entity, an arrow is a labeled flow, and two horizontal lines with open ends represent a data store. Repeating a store identifier refers to the same logical store [6].

### 4.1 Level 0. System context

Figure 3 treats the entire platform as process 0. The researcher supplies credentials, an idea, settings, or case and graph requests. The platform returns session status, ranked patents, assessments, guidance, and history. The data maintainer supplies patent exports and processing settings and receives preparation status and counts. Gemini receives configured analysis prompts and returns structured text processing, assessment, or explanation output. The external actors are shown around the single application boundary.

![Level 0 data flow diagram](output/report-diagrams/04-dfd-level-0.png)

*Figure 3. Yourdon-DeMarco Level 0 DFD showing the platform and its external actors.*

### 4.2 Level 1. Application processes and stores

Figure 4 decomposes the platform into four processes. Authentication handles account and session information through D1. Research request handling receives the authenticated principal, manages cases in D2, and sends authorized input to the analysis process. Analysis reads the public catalog in D3, semantic index in D4, graph projection in D5, and public vector cache in D6. Public vector cache updates result from encoding public patent texts. Offline preparation exchanges canonical records with D3 and produces the derived index and graph for D4 and D5.

![Level 1 data flow diagram](output/report-diagrams/04-dfd-level-1.png)

*Figure 4. Yourdon-DeMarco Level 1 DFD showing four processes and six logical stores.*

D1, D2, and D3 are logical groups within one MySQL database. Repeated D3, D4, and D5 symbols show where the same stores participate in offline preparation and search. Ranked results, evaluation, and recommendations return through the request process. Evaluation and improvement are separate requests, and a researcher can view a retrieval result without running either one. When reopened through Saved Cases, the application retrieves the stored snapshot instead of repeating the analysis.

## 5. Relational Schema and Normalization

The relational model implements the conceptual entities and association rules using MySQL tables. It separates stable facts from repeating associations and persisted analysis snapshots. Primary keys identify rows, foreign keys enforce references, and unique constraints enforce alternate identifiers and ordering rules [7]–[9].

### 5.1 Schema diagram and mapping

Figure 5 shows the implemented schema on one A4 portrait sheet. Each table appears once as a horizontal row of columns. Underlines indicate primary-key columns. Each arrow starts at a foreign-key column and ends at the referenced primary-key column. A matching number marks both ends of the same arrow. The figure contains 23 tables, 101 columns, and 23 foreign keys.

![A4 relational schema with numbered foreign-key arrows](output/report-diagrams/05-relational-schema-mapping.png)

*Figure 5. MySQL relational schema with primary keys and numbered foreign-key references.*

Independent conceptual entities map to tables such as `patents`, `assignees`, `inventors`, and `analysis_cases`. A 1:N relationship maps to a foreign key on the many side, such as `analysis_runs.case_id`. A many-to-many relationship maps to a junction table containing both entity references. In `run_patent_results`, the composite key keeps one result per run and publication, while relationship attributes preserve the rank and individual scores. The recursive family relation refers to `patents` through both `patent_id` and `related_patent_id`. The optional run-to-evaluation relationship uses a unique run foreign key, enforced even though the evaluation has its own primary key.

### 5.2 Normalized catalog relations

| Table | Primary key | Main data and relationships |
| --- | --- | --- |
| `domains` | `domain_id` | Unique display name for a source collection or domain. |
| `patents` | `patent_id` | Publication title, abstract, year, status, jurisdiction, counts, URL, timestamps, and optional preferred `domain_id`. |
| `patent_domains` | `patent_id, domain_id` | Full membership in the catalog domains. Both columns are foreign keys. |
| `assignees` | `assignee_id` | Unique normalized assignee name stored once. |
| `inventors` | `inventor_id` | Unique normalized inventor name stored once. |
| `cpc_codes` | `cpc_code` | Classification section and optional description. |
| `npl_references` | `npl_id` | Citation text and unique normalized reference key. |
| `patent_assignees` | `patent_id, assignee_id` | Publication-to-assignee links. |
| `patent_inventors` | `patent_id, inventor_id` | Publication-to-inventor links. |
| `patent_cpc_codes` | `patent_id, cpc_code` | Publication-to-classification links. |
| `patent_npl_references` | `patent_id, npl_id` | Publication-to-literature-reference links. |
| `patent_families` | `patent_id, related_patent_id, relation_type` | Typed links between two distinct publications. |
| `citation_snapshots` | `snapshot_id` | Citation observations with a unique `(patent_id, observed_on)` pair. |

### 5.3 Normalized account and analysis relations

| Table | Primary key | Main data and relationships |
| --- | --- | --- |
| `app_users` | `user_id` | Unique email, display name, password hash, account status, and timestamps. |
| `roles` | `role_id` | Unique role name. |
| `user_roles` | `user_id, role_id` | Account-role membership. |
| `analysis_cases` | `case_id` | Optional owner for legacy records, title, idea text, state, and timestamps. |
| `analysis_runs` | `run_id` | Parent case, query reference, per-run idea, model settings, status, timing, and JSON result snapshots. |
| `run_patent_results` | `run_id, patent_id` | Result provenance, expansion type, rank, and scores for a publication in a run. Rank is unique within each run. |
| `evaluation_metrics` | `metric_id` | One optional evaluation per run, including score, risk, verdict, and structured detail. `run_id` is unique. |
| `improvement_recommendations` | `recommendation_id` | Recommendation text, category, position, and rationale. `(run_id, position)` is unique. |
| `auth_sessions` | `token_hash` | Session-token digest, account, creation time, and expiry. |
| `auth_rate_limits` | `bucket_key` | Counter and start time for an authentication throttle window. |

### 5.4 Functional dependencies and normalization

The following worked example uses fictional publications and assignee names. It shows only the attributes needed to follow the normalization steps. The final relation and column names match the MySQL schema in Figure 5. The domain in this example is the single preferred display domain. Full domain membership is recorded separately in `patent_domains`.

#### Unnormalized form (UNF)

A source-style record lists a patent's assignees in a repeating group. `PX-001` has two assignee ID/name pairs in one field.

| patent_id | title | domain_id | domain_name | assignees (ID, name) |
| --- | --- | ---: | --- | --- |
| PX-001 | Adaptive vibration monitor | 10 | Sensor systems | (21, Acme Instruments), (22, Northstar Labs) |
| PX-002 | Wireless calibration unit | 10 | Sensor systems | (21, Acme Instruments) |

*Table 5.1. Unnormalized patent extract with a repeating assignee group.*

#### First normal form (1NF)

Expanding the assignee group creates one row per patent-assignee pair. Each field holds one value, and `(patent_id, assignee_id)` uniquely identifies an association. Patent and assignee descriptions still repeat across rows.

| **patent_id** | **assignee_id** | title | domain_id | domain_name | assignee_name |
| --- | ---: | --- | ---: | --- | --- |
| PX-001 | 21 | Adaptive vibration monitor | 10 | Sensor systems | Acme Instruments |
| PX-001 | 22 | Adaptive vibration monitor | 10 | Sensor systems | Northstar Labs |
| PX-002 | 21 | Wireless calibration unit | 10 | Sensor systems | Acme Instruments |

*Table 5.2. First normal form with a composite primary key in bold.*

#### Second normal form (2NF)

In Table 5.2, `title`, `domain_id`, and `domain_name` depend on `patent_id` alone, while `assignee_name` depends on `assignee_id` alone. These are partial dependencies on the composite key. Move patent facts and assignee facts to separate relations. Keep the pair of IDs in the junction table so all three associations survive.

**Patent details (intermediate)**

| **patent_id** | title | domain_id | domain_name |
| --- | --- | ---: | --- |
| PX-001 | Adaptive vibration monitor | 10 | Sensor systems |
| PX-002 | Wireless calibration unit | 10 | Sensor systems |

**Assignees**

| **assignee_id** | name |
| ---: | --- |
| 21 | Acme Instruments |
| 22 | Northstar Labs |

**Patent-assignee junction**

| **patent_id** | **assignee_id** |
| --- | ---: |
| PX-001 | 21 |
| PX-001 | 22 |
| PX-002 | 21 |

*Table 5.3. Second normal form after separating patent details, assignee details, and their junction.*

#### Third normal form (3NF)

The intermediate patent table still has a transitive dependency. `patent_id` determines `domain_id`, which in turn determines `domain_name`. Store the domain name once in `domains` and retain `domain_id` as a foreign key in `patents`. The two assignee tables from Table 5.3 already have the required structure for 3NF.

**`patents`**

| **patent_id** (PK) | title | domain_id (FK to `domains`) |
| --- | --- | ---: |
| PX-001 | Adaptive vibration monitor | 10 |
| PX-002 | Wireless calibration unit | 10 |

**`domains`**

| **domain_id** (PK) | name (unique) |
| ---: | --- |
| 10 | Sensor systems |

**`assignees`**

| **assignee_id** (PK) | name (unique) |
| ---: | --- |
| 21 | Acme Instruments |
| 22 | Northstar Labs |

**`patent_assignees`**

| **patent_id** (PK part, FK to `patents`) | **assignee_id** (PK part, FK to `assignees`) |
| --- | ---: |
| PX-001 | 21 |
| PX-001 | 22 |
| PX-002 | 21 |

*Table 5.4. Third normal form, shown as sample rows from the four implemented catalog relations.*

Joining the four tables through their keys reconstructs all three rows of Table 5.2. Renaming Sensor systems requires changing one row in `domains`, and removing an assignment changes only the corresponding junction row. The same design separates inventor details, CPC descriptions, and cited references from their respective publication links.

#### Dependencies elsewhere in the schema

A ranked result's scores depend on both the run and the publication, since the same publication can score differently in different runs. The separate uniqueness rule for `(run_id, rank_position)` also identifies the result by its position within a run. In the case model, `run_id` identifies the parent case, and `case_id` identifies the owner. This lets the database store ownership on the case and apply it across all of its runs.

| Determinant | Examples of dependent facts |
| --- | --- |
| `patent_id` | Title, abstract, publication year, legal status, and preferred domain |
| `cpc_code` | Section and description |
| `case_id` | Owner, case title, draft idea, and state |
| `run_id` | Case, captured idea, settings, run state, and snapshot |
| `(run_id, patent_id)` | Rank, provenance, expansion type, and scores |
| `(patent_id, observed_on)` | Citation count at the observation |
| `token_hash` | Session account, creation time, and expiry |

The normalization discussion concerns the structured relational facts. The system deliberately stores JSON payloads for complete report reconstruction and a per-run copy of the idea to preserve history when a case changes. Detailed fields in these snapshots can overlap with the structured metrics and result rows. The snapshot is treated as a record of a response at a specific point in time, while normalized rows support joins, constraints, and reporting.

### 5.5 Integrity, transactions, and reporting

A nullable owner foreign key and its delete behavior preserve legacy cases. Dependent records such as results, evaluation metrics, and recommendations follow their parent run according to the declared foreign keys. Checks bound the supported `top_k` range, prohibit a publication from referencing itself in the family table, and require positive positions in ranked output. A unique evaluation run reference prevents multiple evaluation rows for one run. Query IDs intentionally allow repeat values so users can compare reruns without replacing their history.

The relational query portfolio demonstrates domain/year selection, assignee aggregation, a correlated comparison against a domain citation average, inventor-to-CPC joins, and a division-style classification report. The division-style example filters CPC sections A, G, and H, groups by assignee, and retains groups covering all three sections. The reporting views expose fields appropriate for the catalog and case reports. Access to private case reports uses the authenticated account's ownership filter. [Schema](database/sql/01_schema.sql) · [Authentication tables](database/sql/05_auth.sql) · [Reporting views](database/sql/02_reporting_views.sql) · [SQL query portfolio](database/sql/04_query_portfolio.sql)

## 6. NoSQL Data Model

The project uses Neo4j to answer relationship questions over the patent catalog. This chapter describes the property graph, the MySQL-to-Neo4j projection, and how graph reads contribute candidate publications and structural context.

### 6.1 Graph nodes and properties

Neo4j stores labeled nodes, directed relationships, and their properties [10]. Figure 6 shows the principal labels and lookup keys in the projection. The Patent node holds the canonical publication ID and copies of the catalog fields used during graph operations, including title, abstract, year, legal status, domain, jurisdiction, and available counts. Related Patent nodes use the same label and identity rule.

![Neo4j property graph from the patent catalog](output/report-diagrams/06-nosql-neo4j-property-graph.png)

*Figure 6. Neo4j property graph showing node labels, projection keys, and the stored relationship directions.*

| Node label | Projection key | Meaning |
| --- | --- | --- |
| `Patent` | `patent_id` | Canonical publication identity and copied search metadata. |
| `Domain` | `name` | A source collection or technical domain. |
| `Company` | `company_name` | Normalized assignee represented in the graph. |
| `Inventor` | `inventor_name` | Normalized inventor represented in the graph. |
| `CPCCode` | `code` | Standard classification used to find neighbors. |
| `Paper` | `npl_id` | Non-patent literature record, whose displayed title comes from the citation field. |

### 6.2 Relationships and traversal

| Stored relationship | Direction | Data used for traversal |
| --- | --- | --- |
| `IN_DOMAIN` | Patent → Domain | Full domain membership from `patent_domains`. |
| `OWNS` | Company → Patent | Assignee links. |
| `INVENTED` | Inventor → Patent | Inventor links. |
| `HAS_CPC` | Patent → CPCCode | CPC assignments. |
| `CITES_PAPER` | Patent → Paper | References to non-patent literature. |
| `SIMPLE_FAMILY_MEMBER` | Patent → Patent | Typed simple-family links. |
| `EXTENDED_FAMILY_MEMBER` | Patent → Patent | Typed extended-family links. |

A family traversal can find publications connected to an initial seed even when their text varies. A shared-CPC traversal can follow a seed through its code to publications in related technical classes. For example, the following read-only pattern illustrates how shared codes identify potential neighbors. The production process also deduplicates candidates, applies limits, and blends the evidence with semantic ranking.

```cypher
MATCH (seed:Patent {patent_id: $patent_id})-[:HAS_CPC]->(c:CPCCode)
      <-[:HAS_CPC]-(neighbor:Patent)
WHERE neighbor.patent_id <> seed.patent_id
RETURN neighbor.patent_id AS publication,
       count(DISTINCT c) AS shared_codes
ORDER BY shared_codes DESC, publication
LIMIT 20
```

A shared code describes a classification relation. A family connection represents a different type of evidence. The system preserves these source categories so the researcher can interpret an added publication in context. GraphSAGE also uses local neighborhoods to build features that supplement text similarity. The projected graph supports the browser view of selected connections, together with the cases that rely on it for expansion.

### 6.3 Projection, consistency, and usage

The offline synchronization script reads MySQL relations and creates or updates graph records in batches with `MERGE`. It uses a uniqueness constraint on `Patent.patent_id` and indexes the other lookup keys used by the projection. The canonical catalog contains publication identities, attributes, and associations. The graph materializes those relationships for traversal. Accounts, private cases, and saved results remain in MySQL. Citation snapshots remain in MySQL for historical queries.

After a catalog import, the graph and vector index must be updated from the corresponding version of the data. Changes to titles or abstracts can require rebuilding FAISS as well as refreshing the catalog and graph. The database verification recorded 58,428 Patent nodes, 749,202 CPC assignment edges, and 277,934 non-patent literature citation edges after synchronization. This is the recorded local snapshot, and deployment counts depend on the loaded corpus. [Projection implementation](backend/scripts/database/sync_mysql_to_neo4j.py) · [Migration verification](docs/reports/database-migration-status.md)

FAISS serves as the vector search index. SQLite supports a disposable disk cache of public embeddings, keyed by content and model/index revision. Neither the vector index nor the cache is the source for saved case history. The division of responsibility lets the application rebuild search artifacts from the catalog and preserve the research records independently.

## 7. Conclusion

This chapter summarizes the implemented platform and the boundaries of the verification evidence.

The platform connects a normalized patent catalog to a semantic index and a queryable graph. A researcher can submit a technical idea, review ranked candidates with their publication IDs and provenance, and use the results for a preliminary assessment or improvement analysis. MySQL preserves the input and output of a run under the account that owns its case. Neo4j supplies classification and family context, while FAISS supplies candidates whose indexed text is similar to the idea.

Recorded checks covered import and projection parity, account ownership, independent saved runs, and the retrieval pipeline with live databases and a trained GraphSAGE model. In a controlled CPU comparison, the warm repeat decreased from 100.22 seconds to 9.47 seconds while preserving ordering in the measured workload. Remaining issues include the cost of graph edge fetching, corpus coverage, and evaluating ranking quality on a wider set of technical ideas. The project demonstrates a research workflow and its data design. Patentability decisions require a separate review of claims and evidence. [Performance verification](docs/reports/performance-verification.md)

## 8. References

These references document the academic methods, modeling conventions, and database technologies used in the report. Citation numbers follow first appearance.

[1] U.S. Patent and Trademark Office, “CPC scheme - sections,” *Cooperative Patent Classification*. Accessed: Nov. 20, 2026. [Online]. Available: [USPTO CPC Scheme](https://www.uspto.gov/web/patents/classification/cpc/html/cpc.html)

[2] H. Bekamiri, D. S. Hain, and R. Jurowetzki, “PatentSBERTa: A deep NLP based hybrid model for patent distance and classification using augmented SBERT,” arXiv:2103.11933, 2021. [Online]. Available: [arXiv](https://arxiv.org/abs/2103.11933)

[3] M. Douze *et al.*, “The Faiss library,” arXiv:2401.08281, 2024. [Online]. Available: [arXiv](https://arxiv.org/abs/2401.08281)

[4] W. L. Hamilton, R. Ying, and J. Leskovec, “Inductive representation learning on large graphs,” in *Advances in Neural Information Processing Systems*, vol. 30, 2017. [Online]. Available: [NeurIPS proceedings](https://proceedings.neurips.cc/paper_files/paper/2017/hash/5dd9db5e033da9c6fb5ba83c7a7ebea9-Abstract.html)

[5] P. P.-S. Chen, “The entity-relationship model—toward a unified view of data,” *ACM Trans. Database Syst.*, vol. 1, no. 1, pp. 9–36, Mar. 1976, doi: 10.1145/320434.320440. [Online]. Available: [ACM](https://doi.org/10.1145/320434.320440)

[6] draw.io, “Data flow diagrams (DFDs),” *draw.io Documentation*. Accessed: Nov. 20, 2026. [Online]. Available: [draw.io DFD guide](https://www.drawio.com/docs/diagram-types/data-flow-diagrams/)

[7] E. F. Codd, “A relational model of data for large shared data banks,” *Commun. ACM*, vol. 13, no. 6, pp. 377–387, Jun. 1970, doi: 10.1145/362384.362685. [Online]. Available: [ACM](https://doi.org/10.1145/362384.362685)

[8] Oracle, “Introduction to InnoDB,” *MySQL 8.4 Reference Manual*. Accessed: Nov. 20, 2026. [Online]. Available: [MySQL InnoDB documentation](https://dev.mysql.com/doc/refman/8.4/en/innodb-introduction.html)

[9] Oracle, “FOREIGN KEY constraints,” *MySQL 8.4 Reference Manual*. Accessed: Nov. 20, 2026. [Online]. Available: [MySQL foreign key documentation](https://dev.mysql.com/doc/refman/8.4/en/create-table-foreign-keys.html)

[10] Neo4j, “Graph database concepts,” *Neo4j Getting Started*. Accessed: Nov. 20, 2026. [Online]. Available: [Neo4j graph database concepts](https://neo4j.com/docs/getting-started/appendix/graphdb-concepts/)

## 9. Appendix. Verification Snapshots

The appendix records evidence for the catalog, the authenticated workflow, and retrieval performance. The tables below summarize dated verification records. The screenshot checklist identifies views to capture for the printed appendix. Live UI screenshots are pending independently of the recorded results.

### 9.1 Catalog and graph synchronization

The migration verification counted the corresponding records in both databases after projection on October 5, 2026. Selected values are given in Snapshot A. The verification also compared the complete publication-ID and CPC-code sets. [Database migration record](docs/reports/database-migration-status.md)

| MySQL record or association | Neo4j node or relationship | Matched count |
| --- | --- | ---: |
| Publication | Patent | 58,428 |
| Domain | Domain | 6 |
| Assignee | Company | 17,503 |
| Inventor | Inventor | 65,740 |
| CPC code | CPCCode | 44,399 |
| Literature reference | Paper | 181,955 |
| CPC assignment | HAS_CPC | 749,202 |
| Literature citation | CITES_PAPER | 277,934 |
| Simple family | SIMPLE_FAMILY_MEMBER | 136,444 |
| Extended family | EXTENDED_FAMILY_MEMBER | 215,520 |

*Snapshot A. Selected record counts after MySQL-to-Neo4j synchronization.*

### 9.2 Authenticated workspace and saved results

Snapshot B describes the browser and database checks recorded on October 18, 2026. The live verification used a temporary account and ran the configured NLP, embeddings, FAISS, Neo4j, and GraphSAGE. The evaluation check used fast mode. An earlier integration check separately covered restoring more than one run under a case. [Authentication verification](docs/reports/auth-verification.md) · [Integration verification](docs/reports/integration-verification.md)

| Check | Recorded observation |
| --- | --- |
| Registration and entry | A newly created local account reached protected idea intake after signup. |
| Ownership | The account could save and reopen its own case without exposing legacy cases. Two-account tests checked access to another user's cases and runs. |
| Retrieval and ranking | The authenticated run completed and saved 94 grouped results for the verification workload. |
| Evaluation and improvements | Both were saved under the selected run. |
| Restore | The case was visible after re-login and the run reopened from its saved snapshot. |

*Snapshot B. Recorded authenticated browser journey and case ownership checks.*

### 9.3 Retrieval performance

Snapshot C shows the October 30, 2026 controlled CPU comparison using `top_k=10`, real MySQL and Neo4j data, PatentSBERTa, FAISS, and the trained GraphSAGE checkpoint. It uses fixed NLP output and excludes Gemini latency, resource preload, HTTP transport, and saving. Each condition returned 103 grouped results with matching IDs and ordering. [Benchmark setup and results](docs/reports/performance-verification.md)

| Condition | Pipeline time | Encoder calls | Texts encoded |
| --- | ---: | ---: | ---: |
| Baseline, first run | 98.90 s | 347 | 347 |
| Baseline, repeat | 100.22 s | 347 | 347 |
| Optimized, empty cache | 34.76 s | 5 | 98 |
| Optimized, warm repeat | 9.47 s | 1 | 1 |
| Optimized, new process with disk cache | 10.96 s | 1 | 1 |

*Snapshot C. Controlled retrieval comparison before and after public embedding reuse and batched encoding.*

### 9.4 Screenshot checklist for the print copy

Capture this sequence using a disposable demo case with a sample technical idea. Include the status and result context visible on each page. Omit credentials, account identifiers, and unrelated cases. Place the screenshots in the print appendix alongside the corresponding verification snapshot or group related screens on one page.

| Figure | Screen | Suggested caption |
| --- | --- | --- |
| A.1 | Idea intake, `/analyze` | Idea intake showing a sample technical description and search options. |
| A.2 | Ranked patents, `/results/patents` | Retrieved publications with source, rank, and similarity evidence. |
| A.3 | Knowledge graph, `/results/graph` | Graph slice illustrating links between publications and catalog entities. |
| A.4 | Evaluation and improvements, `/results/evaluation` and `/results/improvements` | Preliminary assessment and design guidance for the demonstration run. |
| A.5 | Saved cases, `/results/cases` | Case history displaying the selected saved analysis and its run information. |
