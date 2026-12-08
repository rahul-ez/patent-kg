# Intelligent Patent Feasibility and Improvement Platform

This is a full-stack AI platform that evaluates innovation ideas, analyzes patent citation relationships, and provides actionable design improvement guidance.

## Accounts and private research

Sign up at `/signup`, then sign in at `/login` to manage your own cases and runs.
For an existing database, first run
`python backend/scripts/database/migrate_auth.py` with the project environment
active. The migration preserves older cases without assigning them automatically.
See [authentication and ownership](docs/authentication.md) for session setup,
HTTPS configuration, and explicit legacy-case assignment.

Public patent vectors are shared across retrieval and GNN construction, with
batched encoding, a bounded local cache, and per-stage timings. See
[performance](docs/performance.md) for cache invalidation, benchmarks, and next steps.

## Repository layout

- `backend/` — FastAPI API, production services, and operational scripts.
- `frontend/` — React/Vite user interface.
- `data/` — local raw, processed, vector, and export data; ignored by Git.
- `docs/` — architecture, technical guides, planning, and reference material.
- `database/` — MySQL DDL, views, security roles, and reporting-query portfolio.
- `tests/` — automated and opt-in integration tests.

See [docs/README.md](docs/README.md) for supporting documentation and
[`backend/scripts/README.md`](backend/scripts/README.md) for offline commands.

## Database setup

The application uses **MySQL as the normalized source of truth**, **Neo4j as a
derived graph traversal layer**, and **FAISS as a semantic retrieval index**.
After configuring `.env`, start MySQL and Neo4j with `docker compose up -d`,
then run `python backend/scripts/database/bootstrap_mysql.py` and
`python backend/scripts/database/sync_mysql_to_neo4j.py`. The complete schema,
normalization proof, SQL portfolio, and demo sequence are in
[docs/database/README.md](docs/database/README.md).

## Pipeline Architecture

The end-to-end intelligence pipeline executes in the following order:

```
User Idea Input
       ↓
NLP Processing Layer (Gemini + spaCy keywords & entities)
       ↓
FAISS Semantic Search (PatentSBERTa embeddings similarity)
       ↓
Knowledge Graph Expansion (Neo4j subgraph family + CPC traversal)
       ↓
GNN Re-ranking (live GraphSAGE scoring)
       ↓
FastAPI Response
       ↓
React UI Dashboard
```

---

## Technical Features & Refactors

During the final backend cleanup pass, the following integration refactors were implemented:

1. **Provenance Tracking**: Added the `source` field to all returned patents (`"faiss" | "kg_family" | "kg_cpc"`) alongside `expansion_type` to track each document's origin.
2. **Global CPC Expansion Cap**: Sibling patent expansion is capped at **100 patents maximum globally**. The Cypher query in `expander.py` has been optimized to sort and slice the top candidates *directly inside Neo4j*, reducing runtime query and network latency by **over 13x**.
3. **Structured Scoring Schema**: The legacy `score` field has been completely removed across the backend search, integration, GNN, and React components. Every patent now conforms to:
   - `semantic_score`: Float cosine similarity for FAISS and KG results.
   - `graph_score`: Structural score from live GNN inference, `null` when unavailable.
   - `combined_score`: The blended similarity value when GNN is active, `null` otherwise.

---

## Getting Started & Running the App

After completing the dependency and database setup below, Windows users can
start the backend and frontend together from the repository root:

```powershell
.\start.ps1
```

The launcher checks account storage first. For the local Compose MySQL on port
3307, it starts Docker Desktop/MySQL if needed and waits until MySQL is healthy.
It verifies the account tables, reuses running application services, starts
missing services in the background, waits for API/model startup, and checks the
frontend API proxy before reporting `Ready: http://localhost:5173`. Logs are
saved under `output/logs/` (ignored by Git). Custom database servers and the
configured Neo4j instance must be started separately. Run the launcher again
after restarting the computer or if a server has stopped.
The backend started by this launcher does not auto-reload Python changes;
the separate-terminal commands below remain available for development.
If PowerShell blocks the script under its execution policy, run
`powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start.ps1` instead;
this applies only to that launcher process.

### Prerequisites

1. **Neo4j Graph Database**: Ensure your Neo4j DBMS is running locally (Bolt port `7687`).
2. **Virtual Environment**: Set up the Python virtual environment in the project root:
   ```bash
   python -m venv venv
   ```

### 1. Run the FastAPI Backend

1. Navigate to the backend directory:
   ```bash
   cd backend
   ```
2. Activate your virtual environment and install dependencies:
   ```bash
   # Windows:
   ..\venv\Scripts\activate
   # Mac/Linux:
   source ../venv/bin/activate

   pip install -r requirements.txt
   ```
3. Copy `.env.example` to `.env` and fill in credentials:
   ```env
   GOOGLE_API_KEY=your_gemini_api_key
   NEO4J_URI=bolt://localhost:7687
   NEO4J_USER=neo4j
   NEO4J_PASSWORD=your_neo4j_password
   ```
4. Start the backend developer API server:
   ```bash
   python run_api.py
   ```
   The backend API will start on [http://127.0.0.1:8000](http://127.0.0.1:8000).

### 2. Run the React Frontend

1. Navigate to the frontend directory:
   ```bash
   cd ../frontend
   ```
2. Install npm dependencies:
   ```bash
   npm install
   ```
3. Start the Vite development server:
   ```bash
   npm run dev
   ```
   The Vite app starts on [http://localhost:5173/](http://localhost:5173/) by default (or the next available port) and proxies `/api` requests automatically to port 8000.

### If signing in returns 502

First run `.\start.ps1` from the repository root to restore any stopped service
and verify the proxy. A 502 usually means the frontend cannot reach the API;
changing Wi-Fi does not change the loopback address `127.0.0.1`.

For manual startup instead, start the API with the project environment explicitly:

```powershell
cd backend
..\venv\Scripts\python.exe run_api.py
```

Keep this terminal open. Wait for `Application startup complete` while the API
loads its models, then check [API health](http://127.0.0.1:8000/api/health).
It should return `"status":"ok"`. Leave the frontend's `npm run dev` terminal
open too, then reload the sign-in page. The development proxy targets
`127.0.0.1:8000`, matching the backend's bind address.

For an existing populated database, apply the additive update described in
[database setup](docs/database/README.md#updating-an-already-populated-database)
before starting the API. No full reimport is needed.

Current integration work and verification:
[checklist](docs/planning/integration-checklist.md),
[results](docs/reports/integration-verification.md).
The frontend build includes TypeScript checking; `npm test` runs isolated store
tests using Node 24 or newer.
