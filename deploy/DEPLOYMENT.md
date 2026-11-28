# ResearchIQ Deployment Guide

This guide covers full-stack deployment using Docker Compose (self-hosted/VPS) as well as managed cloud services for production.

---

## 1. Docker Compose (Full Stack)

1. Copy `.env.example` to `.env` and set production secrets:
   ```bash
   cp .env.example .env
   ```
   Set:
   - `SECRET_KEY` (32+ random URL-safe characters)
   - `GEMINI_API_KEY`
   - `POSTGRES_PASSWORD` and `NEO4J_PASSWORD`
   - `CORS_ORIGINS=["http://localhost:3000"]`
   - `REQUIRE_AUTH=true` (recommended for multi-user environments)

2. Build and launch all 5 services (`postgres`, `qdrant`, `neo4j`, `backend`, `frontend`):
   ```bash
   docker compose up -d --build
   ```

3. Verify service health:
   - Frontend: `http://localhost:3000`
   - Backend API / Swagger: `http://localhost:8000/docs`
   - Backend Health: `http://localhost:8000/api/v1/health`
   - Qdrant Dashboard: `http://localhost:6333/dashboard`
   - Neo4j Browser: `http://localhost:7474`

---

## 2. Managed Cloud Architecture

### Frontend Hosting (Vercel / Cloudflare Pages)
- Root directory: `frontend`
- Build command: `npm run build`
- Output directory: `dist`
- SPA rewrite configuration: [vercel.json](./vercel.json)
- Environment variable:
  - `VITE_API_BASE_URL=https://api.your-domain.com/api/v1`

### Backend Hosting (Render / Railway / Fly.io)
- Use [backend/Dockerfile](../backend/Dockerfile) (or [render.yaml](./render.yaml) Blueprint).
- Expose port `8000`, set health check path to `/api/v1/health`.
- Allocate at least **2 GB–4 GB RAM** for Hugging Face `BAAI/bge-base-en-v1.5` and `BAAI/bge-reranker-base` CPU inference, and attach persistent disk storage mounted to `/app/storage` for uploaded PDFs.

### Managed PostgreSQL (Neon / Supabase / Render PostgreSQL)
- Provision PostgreSQL 16.
- Set `DATABASE_URL=postgresql+psycopg://<user>:<password>@<host>:5432/<db>?sslmode=require`.
- Note: On first deploy, [backend/Dockerfile](../backend/Dockerfile) runs `python -m app.db.init_db` automatically before launching `uvicorn`.

### Qdrant Cloud
- Create a free or dedicated cluster in Qdrant Cloud.
- Set:
  - `QDRANT_MODE=server`
  - `QDRANT_URL=https://<cluster-id>.cloud.qdrant.io:6333`
  - `QDRANT_API_KEY=<qdrant-api-key>`
  - `QDRANT_COLLECTION=researchiq_chunks`

### Neo4j AuraDB (Knowledge Graph)
- Provision a Neo4j AuraDB instance (or run `neo4j:5.25-community` via Docker).
- Set:
  - `NEO4J_MODE=server`
  - `NEO4J_URI=neo4j+s://<instance-id>.databases.neo4j.io`
  - `NEO4J_USER=neo4j`
  - `NEO4J_PASSWORD=<neo4j-password>`
- If Neo4j is temporarily omitted for lightweight deployments, set `NEO4J_MODE=local` to use the persisted NetworkX JSON store (`NEO4J_LOCAL_PATH`).

---

## 3. Production Security Checklist

- Set `APP_ENV=production` and `DEBUG=false`.
- Generate a unique `SECRET_KEY` (`python -c "import secrets; print(secrets.token_urlsafe(32))"`). Startup validation rejects the default development secret when `APP_ENV=production`.
- Set explicit `CORS_ORIGINS` origins (wildcard `*` is blocked by configuration validation).
- Set `REQUIRE_AUTH=true` in multi-user deployments to mandate JWT Bearer authentication on all workspace endpoints.
- Keep `RATE_LIMIT_ENABLED=true` and tune `RATE_LIMIT_*` env vars behind your reverse proxy (`X-Forwarded-For` aware).
