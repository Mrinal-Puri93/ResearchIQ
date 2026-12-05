# ResearchIQ Production Deployment Guide

This guide documents how to deploy **ResearchIQ** safely in production with **Docker Compose + Caddy (HTTPS) + internal Nginx + FastAPI + PostgreSQL + Qdrant + Neo4j**, as well as Windows local Docker validation, Ubuntu VPS hardening, backup/restore procedures, and optional managed cloud blueprints.

---

## 1. Production Docker Architecture

```text
Internet (Ports 80 / 443 ONLY)
   └──▶ Caddy (deploy/Caddyfile) — Automatic Let's Encrypt TLS, HTTP->HTTPS redirect, HSTS
           └──▶ [Docker network: researchiq_internal]
                   └──▶ Frontend Nginx (frontend/nginx.conf, internal :80)
                           ├── /*       -> React SPA static files + try_files fallback to /index.html
                           └── /api/*   -> FastAPI Backend (internal :8000, unbuffered SSE streaming)
                                   ├── PostgreSQL 16      (postgres_data volume)
                                   ├── Qdrant v1.12.5     (qdrant_data volume)
                                   ├── Neo4j 5.25         (neo4j_data volume)
                                   ├── PDF Uploads        (backend_storage -> /app/storage)
                                   └── HF BGE Model Cache (hf_cache -> /app/.cache/huggingface)
```

Key security properties:
- Only **Caddy** (`80`, `443`) publishes ports on the host.
- `postgres`, `qdrant`, `neo4j`, `backend`, and `frontend` bind **only** to `researchiq_internal` via `expose:` and are unreachable directly from the public internet.
- `APP_ENV=production`, `DEBUG=false`, and `REQUIRE_AUTH=true` are enforced by both Compose defaults and backend startup validation ([backend/app/core/config.py](../backend/app/core/config.py)).
- Swagger/OpenAPI UI (`/docs`, `/redoc`, `/openapi.json`) is automatically disabled when `APP_ENV=production`.
- `VITE_API_BASE_URL` defaults to `/api/v1` in Docker builds so the frontend always talks same-origin through Caddy → Nginx → FastAPI without baking internal hosts or API keys into client JS.

---

## 2. Production Environment Variables Reference

Create `.env` from `.env.example` (never commit `.env`; `.gitignore` excludes `.env`, `.env.*`, and `*.env`):

| Variable | Required | Production Value / Example | Purpose |
| :--- | :---: | :--- | :--- |
| `CADDY_SITE_ADDRESS` | Yes | `researchiq.yourdomain.com` (VPS) or `http://localhost` (local Docker) | Public hostname for Caddy TLS (`443`) or local HTTP (`80`) |
| `APP_ENV` | Yes | `production` | Enables strict startup secret validation, JSON logs, disables `/docs` |
| `DEBUG` | Yes | `false` | Must be `false` in `production` (startup rejects `true`) |
| `REQUIRE_AUTH` | Yes | `true` | Mandates Bearer JWT authentication on workspace routes (`production` rejects `false`) |
| `SECRET_KEY` | Yes | 32+ char URL-safe random string | JWT signing secret (`python -c "import secrets; print(secrets.token_urlsafe(32))"`) |
| `CORS_ORIGINS` | Yes | `["https://researchiq.yourdomain.com"]` | Explicit JSON origin allowlist (wildcard `*` blocked) |
| `POSTGRES_USER` | Yes | `researchiq` | PostgreSQL role |
| `POSTGRES_PASSWORD` | Yes | 12+ char strong random password | PostgreSQL password (dev defaults rejected in `production`) |
| `POSTGRES_DB` | Yes | `researchiq` | PostgreSQL database name |
| `NEO4J_MODE` | Yes | `server` | Uses internal `neo4j:5.25-community` container (`bolt://neo4j:7687`) |
| `NEO4J_USER` | Yes | `neo4j` | Neo4j username |
| `NEO4J_PASSWORD` | Yes | 12+ char strong random password | Neo4j password (dev defaults rejected in `production`) |
| `GEMINI_API_KEY` | Yes | Your Google AI Studio / Gemini key | Backend-only Gemini API key (non-empty in `production`) |
| `GEMINI_MODEL` | No | `gemini-3.8-flash` | Primary Gemini model |
| `GEMINI_FALLBACK_MODEL` | No | `gemini-3.5-flash-lite` | Automatic fallback model on upstream `503`/`404` |
| `GEMINI_TIMEOUT_SECONDS` | No | `20.0` | Per-request Gemini timeout (seconds) |
| `GEMINI_MAX_RETRIES` | No | `2` | Bounded retry attempts before fallback |
| `EMBEDDING_MODEL` | No | `BAAI/bge-base-en-v1.5` | Hugging Face embedding model cached in `hf_cache` |
| `RERANKER_MODEL` | No | `BAAI/bge-reranker-base` | Hugging Face cross-encoder reranker cached in `hf_cache` |
| `QDRANT_COLLECTION` | No | `researchiq_chunks` | Qdrant vector collection name |
| `DOCKER_FRONTEND_API_URL` | No | `/api/v1` | Build-time `VITE_API_BASE_URL` for Dockerized Nginx SPA |
| `MAX_UPLOAD_SIZE_MB` | No | `50` | Maximum PDF size enforced by FastAPI, Nginx (`55m`), and Caddy (`60MB`) |

Generate three independent strong secrets (Python 3):
```bash
python3 -c "import secrets; print('SECRET_KEY=' + secrets.token_urlsafe(48)); print('POSTGRES_PASSWORD=' + secrets.token_urlsafe(24)); print('NEO4J_PASSWORD=' + secrets.token_urlsafe(24))"
```

---

## 3. Domain and HTTPS Setup (Caddy)

1. Point your DNS records to your VPS public IPv4/IPv6 addresses:
   - `A` record: `researchiq.yourdomain.com` → `<VPS_PUBLIC_IP>` (or `@` / `www` as desired)
2. Ensure inbound ports **`80/tcp`**, **`443/tcp`**, and **`443/udp`** (HTTP/3) are reachable from the internet so Let's Encrypt HTTP-01 / TLS-ALPN-01 challenges succeed.
3. Set in `.env`:
   ```env
   CADDY_SITE_ADDRESS=researchiq.yourdomain.com
   CORS_ORIGINS=["https://researchiq.yourdomain.com"]
   ```
4. Caddy ([deploy/Caddyfile](./Caddyfile)) automatically:
   - Obtains and renews Let's Encrypt TLS certificates stored in the persistent `caddy_data` volume.
   - Redirects HTTP (`:80`) to HTTPS (`:443`) and attaches HSTS + security headers.
   - Streams SSE (`POST /api/v1/rag/query/stream`) without buffering (`flush_interval -1` in Caddy + `proxy_buffering off` in [frontend/nginx.conf](../frontend/nginx.conf)).

---

## 4. Windows Local Docker Deployment Guide

Use this flow on Windows 10/11 (with **Docker Desktop** running in Linux containers / WSL 2 mode):

1. Start **Docker Desktop** and wait until `docker info` succeeds in PowerShell:
   ```powershell
   docker info
   ```
2. Navigate to the repository root:
   ```powershell
   cd "C:\Users\hp\OneDrive\Desktop\Research rag"
   ```
3. Copy `.env.example` to `.env` (or keep a separate `.env.docker` passed with `--env-file`):
   ```powershell
   Copy-Item .env.example .env.docker
   ```
4. Edit `.env.docker` with strong local Docker credentials:
   ```env
   CADDY_SITE_ADDRESS=http://localhost
   APP_ENV=production
   DEBUG=false
   REQUIRE_AUTH=true
   CORS_ORIGINS=["http://localhost","http://127.0.0.1"]
   SECRET_KEY=<paste-32+-char-random-secret>
   POSTGRES_PASSWORD=<paste-12+-char-strong-password>
   NEO4J_PASSWORD=<paste-12+-char-strong-password>
   GEMINI_API_KEY=<paste-your-gemini-api-key>
   DOCKER_FRONTEND_API_URL=/api/v1
   ```
   *(If you want local HTTPS with Caddy's internal CA instead of `http://localhost`, set `CADDY_SITE_ADDRESS=localhost` and `CORS_ORIGINS=["https://localhost"]`.)*
5. Validate the rendered Compose manifest (never logs secrets unless requested):
   ```powershell
   docker compose --env-file .env.docker config --quiet
   ```
6. Build all images and start the stack:
   ```powershell
   docker compose --env-file .env.docker up -d --build
   ```
7. Check container health and verify no DB/backend ports are exposed publicly:
   ```powershell
   docker compose --env-file .env.docker ps
   Invoke-RestMethod -Uri "http://localhost/api/v1/health/db"
   ```
8. Open **`http://localhost`** in your browser:
   - Go to **Settings** → **Register** an account (required because `REQUIRE_AUTH=true`).
   - Upload a PDF in **My Papers**, confirm status becomes `processed` + `indexed`, test **Ask Mode** streaming in **AI Research Assistant** with `[S#]` citations, and test refreshing nested SPA routes (`/papers`, `/assistant`, `/graph`) to confirm Nginx SPA fallback works.
9. Verify persistence across container rebuild/restart:
   ```powershell
   docker compose --env-file .env.docker down
   docker compose --env-file .env.docker up -d --build
   ```
   Sign back in via **Settings** and confirm previously uploaded PDFs, chunks, and Qdrant vectors are still present.

---

## 5. Ubuntu VPS Production Deployment Guide (22.04 / 24.04 LTS)

Recommended sizing: **4 vCPU, 8 GB RAM** (minimum 4 GB RAM + swap for `BAAI/bge-base-en-v1.5`, `BAAI/bge-reranker-base`, PostgreSQL, Qdrant, and Neo4j), **40+ GB SSD**.

1. **Harden OS & install Docker Engine + Compose plugin:**
   ```bash
   sudo apt-get update && sudo apt-get upgrade -y
   sudo apt-get install -y ca-certificates curl git ufw
   curl -fsSL https://get.docker.com | sudo sh
   sudo usermod -aG docker "$USER"
   newgrp docker
   docker compose version
   ```
2. **Configure UFW firewall (only SSH `22`, HTTP `80`, HTTPS `443`):**
   ```bash
   sudo ufw default deny incoming
   sudo ufw default allow outgoing
   sudo ufw allow OpenSSH
   sudo ufw allow 80/tcp
   sudo ufw allow 443/tcp
   sudo ufw allow 443/udp
   sudo ufw enable
   sudo ufw status verbose
   ```
3. **Clone the repository and configure `.env`:**
   ```bash
   git clone https://github.com/Mrinal-Puri93/ResearchIQ.git /opt/researchiq
   cd /opt/researchiq
   cp .env.example .env
   chmod 600 .env
   ```
   Fill `.env` with strong secrets (`SECRET_KEY`, `POSTGRES_PASSWORD`, `NEO4J_PASSWORD`, `GEMINI_API_KEY`) and set your real domain:
   ```env
   CADDY_SITE_ADDRESS=researchiq.yourdomain.com
   APP_ENV=production
   DEBUG=false
   REQUIRE_AUTH=true
   CORS_ORIGINS=["https://researchiq.yourdomain.com"]
   DOCKER_FRONTEND_API_URL=/api/v1
   ```
4. **Validate config, build, and launch in detached mode:**
   ```bash
   docker compose config --quiet
   docker compose up -d --build
   ```
5. **Verify startup, TLS certificate issuance, and health:**
   ```bash
   docker compose ps
   docker compose logs -f caddy backend --tail=100
   curl -fsS https://researchiq.yourdomain.com/api/v1/health/db
   ```
6. **Confirm internal services are NOT listening on public host ports:**
   ```bash
   ss -tulpn | grep -E '5432|6333|7474|7687|8000' || echo "Only 80/443 exposed publicly (OK)"
   ```

---

## 6. Persistent Storage & Backup / Restore Procedures

All stateful data lives in Docker named volumes (safe across `docker compose down`, image rebuilds, and upgrades; **never** run `docker compose down -v` in production):

| Volume | Container Mount | Contents |
| :--- | :--- | :--- |
| `postgres_data` | `/var/lib/postgresql/data` | Relational metadata, users, chunks, conversations, evaluation runs |
| `qdrant_data` | `/qdrant/storage` | 768-dim dense vectors (`researchiq_chunks`) |
| `neo4j_data` | `/data` | Knowledge Graph nodes and relationships |
| `backend_storage` | `/app/storage` | Uploaded raw PDF files (`/app/storage/uploads`) |
| `hf_cache` | `/app/.cache/huggingface` | Cached Hugging Face BGE embedding & reranker weights |
| `caddy_data` | `/data` | Let's Encrypt TLS certificates and keys |
| `caddy_config` | `/config` | Caddy runtime configuration state |

### Backup Procedure (Online / Safe Snapshot)

Create a timestamped backup directory on the host:
```bash
BACKUP_DIR="/opt/backups/researchiq-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$BACKUP_DIR"

# 1. Hot PostgreSQL logical dump
docker compose exec -T postgres pg_dump -U researchiq -Fc researchiq > "$BACKUP_DIR/postgres.dump"

# 2. Consistent file backups for Qdrant, Neo4j, PDFs, and TLS certs
docker compose stop backend qdrant neo4j
docker run --rm -v researchiq_qdrant_data:/src:ro -v "$BACKUP_DIR":/dst alpine \
  tar -czf /dst/qdrant_data.tar.gz -C /src .
docker run --rm -v researchiq_neo4j_data:/src:ro -v "$BACKUP_DIR":/dst alpine \
  tar -czf /dst/neo4j_data.tar.gz -C /src .
docker run --rm -v researchiq_backend_storage:/src:ro -v "$BACKUP_DIR":/dst alpine \
  tar -czf /dst/backend_storage.tar.gz -C /src .
docker run --rm -v researchiq_caddy_data:/src:ro -v "$BACKUP_DIR":/dst alpine \
  tar -czf /dst/caddy_data.tar.gz -C /src .
docker compose start qdrant neo4j backend
```
*(Verify actual Docker Compose volume prefix with `docker volume ls`; Compose names volumes `<project>_<volume_name>`.)*

### Restore Procedure

```bash
BACKUP_DIR="/opt/backups/researchiq-<TIMESTAMP>"

# Ensure volumes exist by creating containers once if clean server:
docker compose up -d postgres
sleep 5
docker compose stop backend frontend caddy qdrant neo4j

# 1. Restore PostgreSQL
docker compose exec -T postgres pg_restore -U researchiq -d researchiq --clean --if-exists < "$BACKUP_DIR/postgres.dump"

# 2. Restore Qdrant, Neo4j, PDFs, and TLS state
docker run --rm -v researchiq_qdrant_data:/dst -v "$BACKUP_DIR":/src:ro alpine \
  sh -c "rm -rf /dst/* && tar -xzf /src/qdrant_data.tar.gz -C /dst"
docker run --rm -v researchiq_neo4j_data:/dst -v "$BACKUP_DIR":/src:ro alpine \
  sh -c "rm -rf /dst/* && tar -xzf /src/neo4j_data.tar.gz -C /dst"
docker run --rm -v researchiq_backend_storage:/dst -v "$BACKUP_DIR":/src:ro alpine \
  sh -c "rm -rf /dst/* && tar -xzf /src/backend_storage.tar.gz -C /dst"
docker run --rm -v researchiq_caddy_data:/dst -v "$BACKUP_DIR":/src:ro alpine \
  sh -c "rm -rf /dst/* && tar -xzf /src/caddy_data.tar.gz -C /dst"

# 3. Bring full stack back up
docker compose up -d
```

---

## 7. Optional Managed Cloud Architecture (Vercel + Render)

For split managed hosting instead of a single VPS:
- **Frontend (Vercel / Cloudflare Pages):** Root directory `frontend`, `npm run build`, output `dist`, SPA rewrites via [vercel.json](./vercel.json). For this deployment, set `VITE_API_BASE_URL=https://researchiq-05md.onrender.com/api/v1`; the frontend also uses this Render API as its production fallback.
- **Backend (Render):** Blueprint in [render.yaml](./render.yaml) using [backend/Dockerfile](../backend/Dockerfile), health check `/api/v1/health/db`, persistent disk mounted to `/app/storage`, at least **2–4 GB RAM** for `BAAI/bge-base-en-v1.5` & `BAAI/bge-reranker-base`.
- **Managed Databases:** PostgreSQL 16 (`?sslmode=require`), Qdrant Cloud (`QDRANT_MODE=server`, `QDRANT_URL`, `QDRANT_API_KEY`), Neo4j AuraDB (`NEO4J_MODE=server`, `NEO4J_URI=neo4j+s://...`).
