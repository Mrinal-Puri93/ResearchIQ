# ResearchIQ — AI Research Paper Intelligence Platform

**Current version:** `0.1.0`  
**Repository:** [Mrinal-Puri93/ResearchIQ](https://github.com/Mrinal-Puri93/ResearchIQ)

**ResearchIQ** is a production-oriented academic research intelligence platform for uploading, indexing, searching, comparing, and synthesizing scholarly PDFs with verified page-level citations, multi-agent LangGraph workflows, a Neo4j/NetworkX Knowledge Graph, and RAGAS benchmarking.

---

## Key Features

- **Academic PDF Ingestion**: Drag-and-drop PDF upload with size streaming guardrails, `%PDF-` magic-header & PyMuPDF validation, SHA-256 & metadata/DOI deduplication, PyMuPDF + optional Docling layout extraction, metadata parsing (title, authors, year, DOI, abstract, keywords), and section-aware chunking preserving page numbers.
- **Dense Vector Indexing (Qdrant + BGE)**: Batch embedding generation with `BAAI/bge-base-en-v1.5`, chunk content hashing to avoid redundant re-embedding, Qdrant payload indexing, and atomic deletion/reprocessing.
- **Hybrid RAG with Citation Verification**: Query preprocessing & rewriting, parallel Qdrant semantic search + `rank_bm25` lexical search, Reciprocal Rank Fusion (`k=60`), `BAAI/bge-reranker-base` cross-encoder reranking, relevance-threshold evidence gate, SSE streaming responses via Gemini API, and post-generation citation verification with clickable `[S#]` page links.
- **LangGraph Multi-Agent Research Intelligence**: Coordinated intent router + 4 specialized agents:
  - **Research Q&A Agent** (`qa`)
  - **Paper Comparison Agent** (`compare`, 2–10 papers structured matrix)
  - **Literature Review Agent** (`literature_review`, topic-grouped synthesis + Markdown export)
  - **Research Gap Analysis Agent** (`research_gaps`, strict separation of explicit limitations, observed cross-paper patterns, and hypothetical opportunities)
- **Research Knowledge Graph & Graph RAG**: LLM entity & relationship extraction (`Paper`, `Author`, `Algorithm`, `Dataset`, `ResearchTopic`, `Methodology`, `Limitation`), Neo4j Bolt store with embedded NetworkX JSON fallback, interactive SVG canvas explorer, shared-entity discovery, and Graph RAG combining graph paths with hybrid vector retrieval.
- **RAG Evaluation & Analytics**: Real `Recall@K`, `Precision@K`, `MRR`, latency (`avg`/`p95`), `Citation Correctness`, `Evidence Coverage`, `Page Reference Accuracy`, and official `ragas` metrics (`Faithfulness`, `Answer Relevancy`, `Context Precision`, `Context Recall`) comparing `vector_only`, `hybrid`, and `hybrid_reranked` modes.
- **Production Security Controls**: Streaming upload size caps (`413`), sanitized filenames, bcrypt password hashing, JWT authentication with optional strict enforcement (`REQUIRE_AUTH=true`), strict per-user ownership isolation across all papers/conversations/graph/evaluation endpoints, explicit CORS allowlist, security response headers, and sliding-window rate limiting (`429`).

---

## Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, Shadcn/UI (Radix primitives), TanStack Query, React Router, Recharts, Lucide Icons, Vitest + React Testing Library |
| **Backend** | Python 3.12, FastAPI, Pydantic v2, pydantic-settings, SQLAlchemy 2, Alembic, structlog, python-jose (JWT), passlib (bcrypt), Pytest |
| **AI & Retrieval** | Gemini API (`google-genai` / `langchain-google-genai`), LangChain Core, LangGraph, Hugging Face `BAAI/bge-base-en-v1.5`, `BAAI/bge-reranker-base`, `rank-bm25`, `ragas`, PyMuPDF, optional Docling |
| **Databases** | PostgreSQL 16 (relational metadata & history), Qdrant (vector store), Neo4j 5.25 / NetworkX fallback (knowledge graph) |
| **Deployment** | Multi-stage Dockerfiles, Nginx reverse proxy + SPA server, Docker Compose, Render & Vercel blueprints |

---

## System Architecture

```mermaid
flowchart LR
    UI["React + TypeScript SPA<br/>(10 Modules + Recharts + SVG Graph)"] -->|HTTPS / Bearer JWT| API["FastAPI Backend<br/>(Rate Limit + Auth + CORS)"]
    API --> ING["PDF Ingestion<br/>(PyMuPDF / Docling + Chunker)"]
    API --> RET["Hybrid Retrieval<br/>(Qdrant Dense + BM25 + RRF + BGE Reranker)"]
    API --> LG["LangGraph Agents<br/>(Q&A / Compare / Gaps / Review)"]
    API --> KG["Knowledge Graph + Graph RAG"]
    API --> EVAL["Evaluation + RAGAS Runner"]

    ING --> PG[(PostgreSQL 16)]
    ING --> EMB["BGE Embedder"] --> QD[(Qdrant)]
    RET --> QD
    RET --> PG
    RET --> GEM["Gemini API (Backend-Only)"]
    LG --> RET
    LG --> GEM
    KG --> NEO[(Neo4j / NetworkX)]
    EVAL --> RET
    EVAL --> GEM
```

---

## RAG Pipeline Workflow

```text
User Query
  ├──▶ Query Preprocessing & Optional Gemini Rewriting (query_processor.py)
  ├──▶ Parallel Retrieval ThreadPool (retrieval/service.py)
  │      ├── Dense Vector Search (Qdrant cosine + BAAI/bge-base-en-v1.5)
  │      └── BM25 Keyword Search (rank_bm25 over user-scoped DocumentChunks)
  ├──▶ Reciprocal Rank Fusion (retrieval/fusion.py, k=60)
  ├──▶ Cross-Encoder Reranking (BAAI/bge-reranker-base)
  ├──▶ Evidence Gate (RERANK_MIN_SCORE -> Insufficient Evidence protection)
  ├──▶ Grounded Prompt Construction (rag/prompt_builder.py)
  ├──▶ Gemini Synthesis & SSE Token Streaming (rag/gemini_client.py)
  └──▶ Post-Generation Citation Verification (rag/citation_verifier.py -> clickable [S#] page links)
```

---

## Database Architecture

PostgreSQL (via SQLAlchemy ORM in `backend/app/models/`) persists 10 relational tables:

| Table | Purpose |
| :--- | :--- |
| `users` | Registered researchers (`email`, `full_name`, `hashed_password`, `is_active`) |
| `papers` | Paper metadata, SHA-256 `file_hash`, `metadata_fingerprint`, ingestion/embedding/graph status |
| `paper_sections` | Parsed academic sections (`Abstract`, `Introduction`, `Methodology`, `Results`, `Limitations`, etc.) with page ranges |
| `document_chunks` | Section-aware chunks carrying `page_number`, `section_name`, `content_hash`, and `qdrant_point_id` |
| `paper_processing_status` | Stage-by-stage ingestion and embedding audit events |
| `research_conversations` | Saved multi-turn research assistant threads scoped by `user_id` |
| `research_messages` | User/assistant messages with serialized verified `citations_json`, `evidence_json`, and `pipeline_trace_json` |
| `query_logs` | Query latency and citation telemetry powering dashboard analytics |
| `agent_workflow_runs` | Persisted LangGraph routing and structured outputs (`compare`, `literature_review`, `research_gaps`, `qa`) |
| `evaluation_runs` | Persisted 3-architecture retrieval, citation, and RAGAS benchmark runs |

Qdrant stores 768-dim normalized `BAAI/bge-base-en-v1.5` vectors with `{user_id, paper_id, chunk_id, page_number, section_name, paper_title, content}` payloads. Neo4j (or embedded NetworkX JSON) stores `Paper`, `Author`, `Algorithm`, `Dataset`, `ResearchTopic`, `Methodology`, and `Limitation` nodes linked by `AUTHORED_BY`, `USES_ALGORITHM`, `USES_DATASET`, `BELONGS_TO_TOPIC`, `USES_METHODOLOGY`, `IDENTIFIES_LIMITATION`, `CITES`, and `EXTENDS`.

---

## Installation & Quick Start

### Option A: Full Stack with Docker Compose + Caddy HTTPS (Recommended)

1. Configure environment variables:
   ```bash
   cp .env.example .env
   # Set CADDY_SITE_ADDRESS, CORS_ORIGINS, SECRET_KEY, POSTGRES_PASSWORD, NEO4J_PASSWORD, and GEMINI_API_KEY in .env
   # For local Docker testing without public DNS: CADDY_SITE_ADDRESS=http://localhost and CORS_ORIGINS=["http://localhost"]
   ```
2. Build and start Caddy, Nginx Frontend, FastAPI Backend, PostgreSQL, Qdrant, and Neo4j (only ports `80`/`443` exposed via Caddy):
   ```bash
   docker compose up -d --build
   ```
3. Open the application:
   - **Web UI**: `https://<your-domain>` (or `http://localhost` for local Docker)
   - **Backend Health**: `https://<your-domain>/api/v1/health/db` (or `http://localhost/api/v1/health/db`)

### Option B: Local Development Setup

#### 1. Start Databases (or use Local Embedded Modes)
```bash
docker compose up -d postgres qdrant neo4j
```
*(Without Docker, set `QDRANT_MODE=local`, `NEO4J_MODE=local`, and a local `DATABASE_URL` in `.env`.)*

#### 2. Backend (Python 3.11 / 3.12 + `uv`)
```bash
cd backend
uv sync --python 3.12 --link-mode=copy
# Optional Docling layout extraction extra:
# uv sync --python 3.12 --link-mode=copy --extra advanced-pdf
uv run python -m app.db.init_db
# Or apply versioned schema migrations:
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --port 8000
```

#### 3. Frontend (Node.js 20+ required)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

#### Windows PowerShell (existing virtual environment)

Backend:

```powershell
cd "C:\Users\hp\OneDrive\Desktop\Research rag\backend"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Frontend, in a second terminal:

```powershell
cd "C:\Users\hp\OneDrive\Desktop\Research rag\frontend"
npm run dev -- --host 127.0.0.1
```

Open `http://127.0.0.1:5173/`. The backend health endpoint is
`http://127.0.0.1:8000/api/v1/health`.

---

## Environment Variables Reference

See [.env.example](./.env.example) for defaults:

| Variable | Description | Default / Example |
| :--- | :--- | :--- |
| `APP_ENV`, `DEBUG`, `LOG_LEVEL` | Environment mode (`development` / `production`), structured JSON logging in prod | `development`, `true`, `INFO` |
| `SECRET_KEY`, `ACCESS_TOKEN_EXPIRE_MINUTES` | JWT signing secret (must be non-default in production) & token TTL | 32+ char random string, `60` |
| `REQUIRE_AUTH` | Require Bearer JWT on all workspace endpoints (`true` recommended in prod) | `false` |
| `CORS_ORIGINS` | Allowed browser origins JSON list (wildcard `*` rejected by validator) | `["http://localhost:5173"]` |
| `RATE_LIMIT_ENABLED`, `RATE_LIMIT_*_PER_MINUTE` | Sliding-window IP rate limits (`auth`, `ai`, `api` buckets) | `true`, `180` / `40` / `30` |
| `DATABASE_URL` | SQLAlchemy PostgreSQL connection string (`postgresql+psycopg://...`) | Docker Compose Postgres URL |
| `QDRANT_MODE`, `QDRANT_URL`, `QDRANT_API_KEY`, `QDRANT_HOST`, `QDRANT_PORT` | Qdrant Cloud or self-hosted server vs `local` disk mode | `server` / `localhost:6333` |
| `NEO4J_MODE`, `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD` | Neo4j Bolt server vs `local` NetworkX JSON fallback | `server` / `bolt://localhost:7687` |
| `GEMINI_API_KEY`, `GEMINI_MODEL`, `ENABLE_LLM_QUERY_REWRITE` | Backend-only Gemini API credentials & model config | `gemini-3.8-flash` |
| `EMBEDDING_MODEL`, `RERANKER_MODEL` | Hugging Face Sentence-Transformer models | `BAAI/bge-base-en-v1.5`, `BAAI/bge-reranker-base` |
| `MAX_UPLOAD_SIZE_MB`, `UPLOAD_DIR` | Streaming upload cap & local PDF storage path | `50`, `./storage/uploads` |
| `VITE_API_BASE_URL` | Frontend API base URL built into Vite bundle | `http://localhost:8000/api/v1` |

---

## API Documentation

Interactive Swagger UI is served at `/docs` and ReDoc at `/redoc`. Core `/api/v1` endpoints:

| Domain | Endpoints |
| :--- | :--- |
| **Health & Dashboard** | `GET /health`, `GET /dashboard/summary` |
| **Auth** | `POST /auth/register`, `POST /auth/login`, `GET /auth/me` |
| **Papers** | `POST /papers/upload`, `GET /papers`, `GET /papers/{id}`, `GET /papers/{id}/chunks`, `GET /papers/{id}/pdf`, `POST /papers/{id}/reprocess`, `DELETE /papers/{id}` |
| **Embeddings** | `GET /embeddings/status`, `POST /embeddings/papers/{id}/index`, `DELETE /embeddings/papers/{id}`, `POST /embeddings/search` |
| **RAG Assistant** | `POST /rag/retrieve`, `POST /rag/query`, `POST /rag/query/stream`, `GET /rag/conversations`, `GET /rag/conversations/{id}`, `DELETE /rag/conversations/{id}` |
| **Multi-Agent (LangGraph)** | `POST /agents/run`, `POST /agents/compare`, `POST /agents/literature-review`, `POST /agents/research-gaps`, `GET /agents/runs` |
| **Knowledge Graph** | `GET /graph/status`, `POST /graph/extract/{id}`, `POST /graph/extract-all`, `GET /graph/explore`, `GET /graph/node/{node_id}`, `GET /graph/shared`, `POST /graph/rag` |
| **Evaluation** | `GET /evaluation/default-dataset`, `POST /evaluation/run`, `GET /evaluation/runs`, `GET /evaluation/runs/{id}`, `DELETE /evaluation/runs/{id}` |

---

## UI Overview & Screenshots

The frontend ([frontend/src/features/](./frontend/src/features/)) implements 10 responsive views with dark/light themes, skeleton loaders, toast notifications, and clickable citation links:

1. **Dashboard**: Real-time corpus & vector KPIs, 7-day Recharts activity chart, recent uploads, recent queries, and quick actions.
2. **My Papers**: Drag-and-drop upload modal, sortable paper library, ingestion/embedding status badges, and semantic search.
3. **Paper Details**: Full metadata, interactive PDF `#page=N` preview frame, section breakdown, and chunk-level page jump controls.
4. **AI Research Assistant**: Multi-paper scope selector, SSE stage streaming, Markdown synthesis with clickable `[S#]` links, and expandable evidence/reranker trace.
5. **Paper Comparison**: 2–10 paper comparison matrix across objectives, methodology, algorithms, datasets, metrics, results, limitations, plus saved comparison history.
6. **Research Gap Analysis**: Three-tier corpus-scoped analysis (Explicit Author Limitations, Cross-Paper Patterns, Hypothetical Opportunities) + saved runs.
7. **Literature Review**: Topic-grouped synthesis, approach evolution, Rendered/Raw Markdown toggle, `.md` export, and saved review history.
8. **Knowledge Graph**: Interactive SVG force/cluster explorer, label filters, shared-entity discovery, and Graph RAG Q&A.
9. **RAG Evaluation**: 3-architecture comparison charts (`vector_only`, `hybrid`, `hybrid_reranked`), retrieval/citation/RAGAS scorecards, and evaluation history.
10. **Settings**: Researcher JWT sign-in/registration, theme toggle, and live system readiness cards.

> **Portfolio Screenshots Note**: Static screenshot captures are omitted from git until rendered in a browser with Node.js (`npm run dev` or Docker Compose `http://localhost:3000`); add screenshots under `docs/screenshots/` once captured.

---

## Testing & Verification

### Backend (`ruff` + `pytest`)
```bash
cd backend
uv run ruff check .
uv run pytest -v
```
Covered test suites in `backend/tests/`:
- `test_health.py` — root, `/api/v1/health` readiness, and 7-day `/api/v1/dashboard/summary`
- `test_auth_and_db.py` — user registration, bcrypt verification, JWT issuance, duplicate email `409`, unauthorized `401`
- `test_papers_ingestion.py` — multi-PDF ingestion, section-aware chunking, metadata & hash deduplication
- `test_embeddings_and_qdrant.py` — real `BAAI/bge-base-en-v1.5` embedding, unchanged-chunk skip, Qdrant search & deletion
- `test_rag_pipeline.py` — 20+ query retrieval, RRF fusion, `BAAI/bge-reranker-base`, insufficient-evidence gate, citation verifier
- `test_agents_workflow.py` — LangGraph intent router + Q&A, Comparison, Literature Review, Research Gaps
- `test_knowledge_graph.py` — entity validation, dedup, Neo4j fallback handling, Graph RAG
- `test_evaluation.py` — Recall@K, Precision@K, MRR, citation metrics, 3-architecture comparison & RAGAS runner
- `test_security_and_errors.py` — invalid/oversized PDF `413`, filename sanitization, cross-user tenant isolation (`404`), `REQUIRE_AUTH`, production config validators, security headers, CORS, `422` validation errors, `429` rate limits
- `test_end_to_end_pipeline.py` — clean-environment end-to-end flow: register → upload 2 PDFs → extract → BGE embed → Qdrant store → hybrid RAG query → verified citations → compare papers → research gaps → dashboard telemetry

### Frontend (`vitest` — requires Node.js 20+)
```bash
cd frontend
npm install
npm run lint
npm run build
npm test
```
Vitest suites in `frontend/src/__tests__/`: `components.test.tsx`, `apiClient.test.ts`, `navigation.test.tsx`, `upload.test.tsx`, `assistant.test.tsx`.

---

## Deployment

Production blueprints and step-by-step cloud guides for **Vercel** (frontend), **Render** (backend + managed PostgreSQL), **Qdrant Cloud**, and **Neo4j AuraDB** live in [deploy/DEPLOYMENT.md](./deploy/DEPLOYMENT.md), [deploy/render.yaml](./deploy/render.yaml), and [deploy/vercel.json](./deploy/vercel.json).

---

## Evaluation Methodology & Limitations

- **Benchmarking**: Evaluates identical query sets across `vector_only`, `hybrid` (BM25 + Dense + RRF), and `hybrid_reranked` (RRF + `BAAI/bge-reranker-base`), recording `Recall@K`, `Precision@K`, `MRR`, latency, citation metrics, and `ragas.evaluate` (`Faithfulness`, `Answer Relevancy`, `Context Precision`, `Context Recall`).
- **Known Limitations**:
  - `RAGAS` LLM-judge scores and live generative synthesis require a valid `GEMINI_API_KEY`; without one, RAGAS reports `skipped_no_gemini_key` (`null`) rather than synthetic metrics.
  - Default rate limiting uses an in-memory per-process sliding window; horizontally scaled multi-worker deployments should back rate limiting with Redis.
  - CPU inference for `BAAI/bge-base-en-v1.5` and `BAAI/bge-reranker-base` adds latency on large PDFs without GPU acceleration.
  - Document text extraction accuracy on complex scanned/multi-column tables depends on installing the optional `docling` extra (`--extra advanced-pdf`).

## Future Improvements

- Redis-backed distributed rate limiting and Celery/ARQ async background queues for large batch PDF ingestion.
- Highlighted exact bounding-box PDF region overlays via `pdf.js` instead of iframe `#page=N` fragments.
- Role-based team workspaces and shared collaborative reading collections.
- Hybrid GPU/ONNX quantized reranker inference for sub-100ms ranking latency.
