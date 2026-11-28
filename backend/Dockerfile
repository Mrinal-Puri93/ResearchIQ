# syntax=docker/dockerfile:1.7
FROM python:3.12-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:0.5.14 /uv /usr/local/bin/uv

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=0 \
    UV_LINK_MODE=copy \
    UV_CONCURRENT_DOWNLOADS=4 \
    UV_HTTP_TIMEOUT=120 \
    UV_HTTP_RETRIES=5

COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,id=riq-uv-v2,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project -v

COPY app ./app
COPY alembic ./alembic
COPY alembic.ini ./
RUN --mount=type=cache,id=riq-uv-v2,target=/root/.cache/uv \
    uv sync --frozen --no-dev


FROM python:3.12-slim AS runtime

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH" \
    HF_HOME="/app/.cache/huggingface"

RUN groupadd --system researchiq \
    && useradd --system --gid researchiq --create-home researchiq \
    && mkdir -p /app/storage/uploads /app/storage/qdrant /app/.cache/huggingface \
    && chown -R researchiq:researchiq /app

COPY --from=builder --chown=researchiq:researchiq /app/.venv /app/.venv
COPY --from=builder --chown=researchiq:researchiq /app/app /app/app
COPY --from=builder --chown=researchiq:researchiq /app/alembic /app/alembic
COPY --from=builder --chown=researchiq:researchiq /app/alembic.ini /app/alembic.ini

USER researchiq

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=3)"

CMD ["sh", "-c", "python -m app.db.init_db && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
