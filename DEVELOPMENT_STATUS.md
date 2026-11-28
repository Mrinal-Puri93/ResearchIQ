# ResearchIQ — Development Status

Last Updated: 2026-11-25

## Phase Overview

| Phase | Scope | Status |
| :--- | :--- | :--- |
| **Phase 1** | Project Initialization, FastAPI + SQLAlchemy Core, React/Vite/Tailwind/Shadcn Shell | **Code Complete (Backend Verified; Host Needs Node.js & PostgreSQL)** |
| **Phase 2** | PDF Upload, Validation, Deduplication, PyMuPDF/Docling & Section Chunking | **Code Complete (Backend & 3-PDF Pipeline Verified)** |
| **Phase 3** | BGE Embeddings (`BAAI/bge-base-en-v1.5`), Qdrant Storage & Vector Search | **Code Complete (Real BGE + Qdrant Backend Verified)** |
| **Phase 4** | Hybrid Retrieval (BM25 + Vector + RRF), BGE Reranker, Gemini RAG & Citations | **Code Complete (Backend & 22-Query Pipeline Verified)** |
| **Phase 5** | LangGraph Multi-Agent Workflows (Q&A, Comparison, Literature Review, Research Gaps) | **Code Complete (All 4 LangGraph Agents & Router Verified)** |
| **Phase 6** | Research Knowledge Graph (Neo4j + Graph RAG + Interactive Explorer) | **Code Complete (Graph Extraction, Dedup & Graph RAG Verified)** |
| **Phase 7** | RAG Evaluation & Research Analytics (RAGAS, Retrieval, Citations, 3-Mode Benchmark) | **Code Complete (Benchmarks, RAGAS & Analytics Verified)** |
| **Phase 8** | Production Frontend UI Polish, Auth Session, Markdown Citations & Live API Wiring | **Code Complete (Backend & Alias Resolution Verified; Host Needs Node.js for `tsc`/Vite)** |
| **Phase 9** | Production Security, E2E/Security Tests, Docker/Cloud Deploy Configs, Comprehensive README | **Backend & Configs Verified (`21/21` Pytest + Live HTTP Probe); Frontend/Docker Needs Host Node.js & Docker** |

---

## Phase 9 Details

### Implemented Modules & Hardening
- **Security & Rate Limiting (`backend/app/core/rate_limit.py`, `config.py`, `main.py`, `api/deps.py`, `api/v1/papers.py`, `ingestion/validator.py`)**:
  - Added streaming upload size guard (`_read_upload_with_limit` rejecting `> MAX_UPLOAD_SIZE_MB` with HTTP `413` before buffering) and filename sanitization (`sanitize_filename`).
  - Added production config validators rejecting wildcard `CORS_ORIGINS=["*"]` and default development `SECRET_KEY` when `APP_ENV=production`.
  - Restricted CORS methods/headers explicitly, attached security response headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy`, `Permissions-Policy`), added optional strict `REQUIRE_AUTH=true` enforcement, and implemented sliding-window `RateLimitMiddleware` (`429 rate_limit_exceeded` + `Retry-After`).
- **Testing**:
  - `backend/tests/test_security_and_errors.py`: File validation, `413` size guard, filename sanitization, production validators, cross-user paper isolation (`404`), `REQUIRE_AUTH` (`401`), CORS/security headers, `422` validation errors, and `429` rate limit enforcement.
  - `backend/tests/test_end_to_end_pipeline.py`: Full clean-environment workflow from auth registration -> 2 PDF uploads -> extraction/chunking -> real BGE embeddings & Qdrant storage -> hybrid RAG query & citation verification -> paper comparison -> research gap analysis -> dashboard telemetry.
  - `frontend/src/__tests__/`: Authored Vitest + React Testing Library suites covering components, `apiClient`, navigation/theme, upload modal, and AI Assistant chat (`components.test.tsx`, `apiClient.test.ts`, `navigation.test.tsx`, `upload.test.tsx`, `assistant.test.tsx`).
- **Docker, Deployment & Docs**:
  - Added `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf`, `.dockerignore` files, full 5-service `docker-compose.yml`, `deploy/render.yaml`, `deploy/vercel.json`, `deploy/DEPLOYMENT.md`, and portfolio-ready `README.md`.

### Verification Results
- **`pip check`**: Passed (`No broken requirements found.`).
- **`ruff check .`**: Passed (`All checks passed!`).
- **`pytest -v`**: **21/21 passed** (`336.02s`, `2` non-blocking Qdrant local-mode warnings; Starlette deprecation warnings resolved).
- **Live Clean-Environment HTTP Probe (`uvicorn` on `127.0.0.1:8020`)**: Verified `app.db.init_db` (10 tables), `GET /api/v1/health` (`200`, `X-Content-Type-Options=nosniff`, `X-Frame-Options=SAMEORIGIN`), `POST /api/v1/auth/register`, `POST /api/v1/papers/upload` (`status=processed`, `embedding_status=indexed`, `indexed_chunks_count=2`), and `POST /api/v1/rag/retrieve` (`200`, `RETRIEVED=2`, `TOP_PAGE=1`).
- **Deployment Config & Frontend Static Checks**: Validated `docker-compose.yml`, `deploy/render.yaml`, `deploy/vercel.json`, `frontend/package.json`; confirmed `UNUSED_IMPORTS: []`, every declared dependency in `package.json`, and all `@/` frontend imports resolve on disk.
- **Honest Host Limitations**: Node.js (`npm`/`tsc`/Vitest), Docker, and PostgreSQL are not installed on this Windows host, so `npm test` / `npm run build`, Docker image builds, live Postgres connections, and live `GEMINI_API_KEY` LLM calls were not executed here (deterministic LLM test doubles were used where Gemini is required in tests).

### Post-Phase 9 Debugging Pass (Root Causes & Fixes)
- **ASGI Streaming Rate Limiter (`backend/app/core/rate_limit.py`)**: Replaced `BaseHTTPMiddleware` with pure ASGI middleware so SSE `/api/v1/rag/query/stream` chunks stream unbuffered while injecting `X-RateLimit-Limit` / `X-RateLimit-Remaining` headers (`test_security_and_errors.py` & `test_rag_pipeline.py`).
- **Authenticated PDF Preview (`frontend/src/features/papers/PaperDetailPage.tsx`, `frontend/src/services/apiClient.ts`)**: Replaced unauthenticated `<iframe src="/api/v1/papers/{id}/pdf">` URLs (which failed under JWT auth / `REQUIRE_AUTH=true`) with `apiClient.fetchPaperPdfBlobUrl` fetching with `Authorization: Bearer` into a managed `Blob` URL with `URL.revokeObjectURL` cleanup.
- **React Component Anti-Pattern (`frontend/src/features/papers/PapersPage.tsx`)**: Extracted `SortIcon` out of `PapersPage` to module scope with explicit props so sorting icons do not remount on every render.
- **Frontend Test TypeScript Contracts (`frontend/src/__tests__/navigation.test.tsx`, `upload.test.tsx`, `assistant.test.tsx`)**: Fixed `HealthResponse` mock shape, `PaperDetail` mock shape, and `streamRagQuery` callbacks (`onStage({ stage, label })`, `onToken(text)`, `onDone(result)`).
- **Alembic/`init_db` Explicit Model Imports & HTTP Constants (`backend/app/db/init_db.py`, `backend/alembic/env.py`, `backend/app/core/exceptions.py`)**: Imported all 6 ORM model modules explicitly and updated deprecated `HTTP_413_REQUEST_ENTITY_TOO_LARGE` / `HTTP_422_UNPROCESSABLE_ENTITY` constants to `HTTP_413_CONTENT_TOO_LARGE` / `HTTP_422_UNPROCESSABLE_CONTENT`.

---

## Senior Code Review & Remediation Summary

### Critical & High-Priority Fixes Implemented
1. **Multi-Tenant Knowledge Graph Isolation (`backend/app/knowledge_graph/extractor.py`, `store.py`)**:
   - Namespaced entity `node_id`s by `user_id` (`u{user_id}__...`) so concurrent users never collide or overwrite shared entity `user_id` metadata.
   - Enforced `user_id` scoping in `Neo4jGraphStore.get_node_detail`, `Neo4jGraphStore.get_graph_view`, and `LocalNetworkXGraphStore.get_node_detail`, and cleaned up orphaned entity nodes in `Neo4jGraphStore.delete_paper`.
2. **Graph RAG Relevance Threshold Guard (`backend/app/knowledge_graph/graph_rag.py`)**:
   - Applied `RERANK_MIN_SCORE` gating to `GraphRAGService.query` when no graph entities match and reranker scores fall below threshold, preventing ungrounded Gemini synthesis on off-topic prompts.
3. **PDF Preview Path Traversal Check (`backend/app/api/v1/papers.py`)**:
   - Added `pdf_path.resolve().is_relative_to(upload_root)` and `is_file()` verification in `preview_paper_pdf`.
4. **Ungrounded Citation Protection (`backend/app/rag/citation_verifier.py`)**:
   - Marked responses where all LLM-cited `[S#]` tags are stripped as unverified (`unverified` non-empty and `citations` empty) with `insufficient_evidence=True` and an explicit verification notice.
5. **RAG Prompt History Cap & Query Embedding Cache (`backend/app/rag/service.py`, `backend/app/embeddings/embedder.py`, `backend/app/core/rate_limit.py`)**:
   - Bounded `_load_history_turns` to the most recent `8` messages to prevent unbounded context growth.
   - Added a thread-safe bounded `OrderedDict` LRU cache (`maxsize=128`) in `BGEEmbedder.embed_texts` for single-query embeddings (`is_query=True`).
   - Added periodic expired-bucket eviction in `InMemoryRateLimiter` when bucket count exceeds `1024`.
6. **Database Indexes, Projection & Pagination (`backend/app/models/paper.py`, `backend/app/api/v1/papers.py`, `backend/tests/conftest.py`)**:
   - Added composite indexes `(user_id, created_at)`, `(user_id, status)` on `papers` and `(paper_id, chunk_index)` on `document_chunks`.
   - Added `load_only(...)` column projection (excluding `abstract` and `references` JSON blobs) and bounded `limit`/`offset` pagination on `GET /api/v1/papers`.
   - Fixed `conftest.py` `client` fixture to patch `app.db.session.get_engine` alongside `health.get_engine` so FastAPI lifespan never attempts live Postgres connections during SQLite tests.
7. **Frontend Error Handling & UX (`ComparePage.tsx`, `GapsPage.tsx`, `ReviewPage.tsx`, `AssistantPage.tsx`, `AppLayout.tsx`)**:
   - Surfaced `<ErrorState>` with retry when `listPapers` fails (e.g., `401 Unauthorized` or offline API) instead of silently showing empty states; added dynamic `document.title` updates per route and auto-scroll in `AssistantPage`.

### Remaining Medium & Low Backlog
- **Medium**: In-process `BM25Retriever` loads chunk text per query (move to PostgreSQL `tsvector` GIN or cached corpus index at >10k chunks/user); `InMemoryRateLimiter` should move to Redis for multi-worker/horizontal scaling; add initial Alembic migration revision under `alembic/versions/` for schema upgrades; add Markdown table/blockquote support to `MarkdownRenderer`; consider `Canvas`/`WebWorker` layout for >150 graph nodes.
- **Low**: Add `Neo4jGraphStore.close()` on FastAPI shutdown.

### Latest Verification Results
- **`ruff check .`**: Passed (`All checks passed!`).
- **Alembic & DB Migration Test (`pytest --noconftest tests/test_auth_and_db.py -k test_alembic_migration_and_orm_cascades`)**: Passed (`1 passed in 4.38s`) after fixing missing `qualname` entries and `path_separator = os` in `backend/alembic.ini` and creating `backend/alembic/versions/0001_initial_schema.py`.
- **Previously Observed Full Suite (`pytest -v` at 13:49 before Windows App Control blocked `cygrpc`)**: **22/22 passed** (`172.48s`).
- **Current Host Blocker on `qdrant_client` (`cygrpc.pyd`)**: Starting at 15:38, Windows Application Control on this host began blocking `.venv\Lib\site-packages\grpc\_cython\cygrpc.cp312-win_amd64.pyd`, causing `qdrant_client` (and therefore `app.main` / full `pytest` collection) to fail with `ImportError: DLL load failed while importing cygrpc`.
- **Frontend Static Audit**: `UNUSED_IMPORTS: []` and `ALL_FRONTEND_ALIAS_IMPORTS_RESOLVED`. (`npm test`, `tsc`, and `vite build` require installing Node.js 20+ on this host.)

## Phase 9 Completion Audit

| Requirement Area | Implementation Status | Verification Status | Notes |
| :--- | :--- | :--- | :--- |
| **Backend Tests** | Implemented (10 pytest files, 23 tests incl. Alembic & DB cascades) | Partially Tested (Alembic + security unit tests verified latest; full 22/22 passed prior to host `cygrpc` block; currently blocked on `cygrpc.pyd`) | Added explicit `GraphRAGService` relevance gate test and Alembic migration test during audit. |
| **Frontend Tests** | Implemented (5 Vitest + RTL suites) | Not Executed (Host lacks Node.js / `npm`) | Static import and type-contract audits passed; runtime execution requires Node.js 20+. |
| **Security** | Implemented (upload cap, magic header, filename sanitization, JWT, `REQUIRE_AUTH`, tenant isolation, CORS allowlist, headers, rate limit) | Tested earlier (22/22 run) + unit checks; currently blocked for API tests via `cygrpc` | All 8 security controls implemented cleanly without extra dependencies. |
| **Docker** | Implemented (`backend/Dockerfile`, `frontend/Dockerfile`, `nginx.conf`, 5-service `docker-compose.yml`, `.env.example`) | Syntax Validated Only (Docker CLI not installed on host) | `docker compose up -d --build` not executed on this host. |
| **Deployment** | Implemented (`deploy/render.yaml`, `deploy/vercel.json`, `deploy/DEPLOYMENT.md`) | Syntax Validated Only | Blueprints cover Vercel, Render, Managed PostgreSQL, Qdrant Cloud, and Neo4j AuraDB. |
| **Documentation** | Implemented (`README.md`, `DEVELOPMENT_STATUS.md`) | Inspected | Covers architecture, RAG, DB schema, env vars, API, security, limitations, future work; live browser screenshots & live Gemini-key RAGAS numbers omitted honestly until run with Node/API key. |
| **Final Clean E2E Verification** | Implemented (`test_end_to_end_pipeline.py`, `alembic upgrade head`) | Passed earlier (`test_end_to_end_pipeline` passed in 22/22 run + live HTTP probe + Alembic latest pass); full re-run blocked on host `cygrpc` DLL policy | Gemini synthesis used deterministic test double because `GEMINI_API_KEY` is unset. |

---

## Phase 8 Details

### Implemented Modules
- **Backend Dashboard & Health Upgrades (`backend/app/api/v1/dashboard.py`, `health.py`, `schemas/dashboard.py`, `schemas/health.py`)**:
  - User-scoped live metrics (`indexed_papers`, `indexed_chunks`, `total_agent_runs`) and 7-day `activity_series` (`date`, `uploads`, `queries`).
  - Expanded `ConfigReadiness` reporting `gemini_model`, `embedding_model`, `reranker_model`, `qdrant_mode`, and `neo4j_mode`.
- **Frontend Production Polish (`frontend/src/`)**:
  - Added JWT session management (`lib/auth.tsx`, Bearer token injection in `services/apiClient.ts`, and Sign-In / Sign-Up UI in `features/settings/SettingsPage.tsx` + live user display in `components/layout/Sidebar.tsx`).
  - Replaced all Phase 1 placeholder data (`SAMPLE_*`) and removed `PhasePreviewBanner`; wired `DashboardPage.tsx` to live `/api/v1/dashboard/summary` KPIs, 7-day Recharts `AreaChart`, recent uploads, and recent queries.
  - Added sortable columns and status filters in `PapersPage.tsx`, interactive `#page=N` PDF navigation and chunk/section page jumps in `PaperDetailPage.tsx`.
  - Built `MarkdownRenderer` (`components/ui/markdown-renderer.tsx`) with clickable `[S#]` citation links and wired it into `AssistantPage.tsx`, `GraphPage.tsx`, and `ReviewPage.tsx` (with raw Markdown toggle).
  - Added persisted workflow run history (`GET /api/v1/agents/runs`) to `ComparePage.tsx`, `GapsPage.tsx`, and `ReviewPage.tsx`.

### Verification Results
- **`ruff check .`**: Passed (`All checks passed!`).
- **`pytest -v`**: **16/16 passed** (`178.72s`), including expanded Phase 8 assertions in `tests/test_health.py` (`test_health_endpoint_connected`, `test_dashboard_summary_endpoint`).
- **Live FastAPI `uvicorn` Probe**: Initialized all 10 tables via `app.db.init_db`, verified `GET /api/v1/health` (`200`, `status=ok`, `embedding_model=BAAI/bge-base-en-v1.5`, `reranker_model=BAAI/bge-reranker-base`), `GET /api/v1/dashboard/summary` (`200`, 7-day `activity_series`), and `GET /openapi.json` (`38` API paths).
- **Frontend Alias Audit**: Verified zero leftover `SAMPLE_*` / `PhasePreviewBanner` references in `frontend/src/` and confirmed all `@/` TypeScript/TSX path-alias imports resolve on disk.
- **Remaining Host Prerequisites**: Node.js (`npm`/`tsc`/Vite) is not installed on this machine, so `npm install` / TypeScript compilation / Vite build & browser tests were not run here; PostgreSQL/Docker and `GEMINI_API_KEY` in `.env` are needed for full Postgres + live Gemini/RAGAS runs.

---

## Phase 7 Details

### Implemented Modules
- **Metrics & Dataset (`backend/app/evaluation/metrics.py`, `dataset.py`)**:
  - Real `Recall@K`, `Precision@K`, `MRR`, average/p95 retrieval latency, `Citation Correctness`, `Evidence Coverage`, and `Page Reference Accuracy`.
  - Dynamic corpus benchmark dataset builder + custom JSON benchmark cases.
- **RAGAS & 3-Architecture Benchmark Service (`backend/app/evaluation/ragas_runner.py`, `service.py`, `backend/app/models/evaluation.py`)**:
  - Integrates official `ragas.evaluate` (`Faithfulness`, `Answer Relevancy`, `Context Precision`, `Context Recall`) with Gemini LLM-as-a-judge and BGE embeddings, cleanly skipping when `GEMINI_API_KEY` is absent without fabricating scores.
  - Compares `vector_only`, `hybrid`, and `hybrid_reranked` architectures and persists `EvaluationRun` history in PostgreSQL.
- **API & Frontend**:
  - `backend/app/api/v1/evaluation.py`: `/evaluation/default-dataset`, `/evaluation/run`, `/evaluation/runs`, `/evaluation/runs/{run_id}`.
  - `frontend/src/features/evaluation/EvaluationPage.tsx`: Live benchmark runner, real KPI cards, Recharts architecture quality & latency comparison charts, evaluation history table, and Methodology & Limitations card.

### Verification Results
- **`ruff check .`**: Passed (`All checks passed!`).
- **`ragas` Import Check**: Verified `EvaluationDataset`, `evaluate`, `Faithfulness`, `AnswerRelevancy`, `ContextPrecision`, and `ContextRecall` import cleanly (`pyarrow==18.1.0`, `ragas==0.4.4`).
- **`pytest -v`**: **16/16 passed**, including `test_retrieval_and_citation_metrics_unit` and `test_three_architecture_benchmark_and_ragas_integration`:
  - Verified Recall@K, Precision@K, MRR, Citation Correctness, Evidence Coverage, Page Reference Accuracy, and real latency measurement across `vector_only`, `hybrid`, and `hybrid_reranked` architectures.
  - Verified honest `skipped_no_gemini_key` (`null` RAGAS metrics) when `GEMINI_API_KEY` is unset, plus full `EvaluationRun` persistence, listing, inspection, and deletion.
- **Live FastAPI OpenAPI Probe**: Confirmed `/api/v1/evaluation/default-dataset`, `/api/v1/evaluation/run`, `/api/v1/evaluation/runs`, and `/api/v1/evaluation/runs/{run_id}` active on `uvicorn`.
- **Remaining Host Prerequisites**: `GEMINI_API_KEY` in `.env` (for live Gemini & RAGAS LLM-judge runs), Node.js (`npm`/`tsc`/Vite) for frontend compilation, and PostgreSQL/Docker (plus Neo4j if using `NEO4J_MODE=server`).
