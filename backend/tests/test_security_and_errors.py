from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.core.rate_limit import rate_limiter
from app.ingestion.validator import sanitize_filename, validate_pdf_upload


def _minimal_pdf_bytes(text: str = "Minimal academic PDF content for security test.") -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 72), text, fontsize=11)
    return doc.tobytes()


def test_file_validation_size_and_filename_sanitization() -> None:
    assert sanitize_filename("../../etc/passwd") == "passwd.pdf"
    assert sanitize_filename('bad"\r\nname.pdf') == "bad_name.pdf"

    with pytest.raises(Exception) as non_pdf:
        validate_pdf_upload("notes.txt", b"hello", max_size_mb=5)
    assert getattr(non_pdf.value, "error_code", None) == "invalid_file_type"

    with pytest.raises(Exception) as empty_err:
        validate_pdf_upload("empty.pdf", b"", max_size_mb=5)
    assert getattr(empty_err.value, "error_code", None) == "empty_file"

    with pytest.raises(Exception) as magic_err:
        validate_pdf_upload("fake.pdf", b"NOT_A_PDF_HEADER", max_size_mb=5)
    assert getattr(magic_err.value, "error_code", None) == "invalid_pdf"

    with pytest.raises(Exception) as corrupt_err:
        validate_pdf_upload("corrupt.pdf", b"%PDF-1.7\n%%corrupt-payload", max_size_mb=5)
    assert getattr(corrupt_err.value, "error_code", None) == "corrupt_pdf"

    oversized = b"%PDF-1.7\n" + (b"0" * (2 * 1024 * 1024))
    with pytest.raises(Exception) as size_err:
        validate_pdf_upload("huge.pdf", oversized, max_size_mb=1)
    assert getattr(size_err.value, "error_code", None) == "payload_too_large"


def test_production_security_config_validators() -> None:
    valid_prod_kwargs = {
        "_env_file": None,
        "APP_ENV": "production",
        "DEBUG": False,
        "REQUIRE_AUTH": True,
        "CORS_ORIGINS": '["https://researchiq.example.com"]',
        "SECRET_KEY": "super-strong-random-production-secret-key-998877",
        "POSTGRES_PASSWORD": "StrongPostgresPassword!2026",
        "NEO4J_MODE": "server",
        "NEO4J_PASSWORD": "StrongNeo4jPassword!2026",
        "GEMINI_API_KEY": "AIzaSyValidProductionExampleKeyValue",
    }

    with pytest.raises(ValueError, match="CORS_ORIGINS"):
        Settings(
            _env_file=None,
            APP_ENV="development",
            CORS_ORIGINS='["*"]',
            SECRET_KEY="a-valid-secret-key-at-least-16-chars",
        )

    with pytest.raises(ValueError, match="DEBUG"):
        Settings(**{**valid_prod_kwargs, "DEBUG": True})

    with pytest.raises(ValueError, match="REQUIRE_AUTH"):
        Settings(**{**valid_prod_kwargs, "REQUIRE_AUTH": False})

    with pytest.raises(ValueError, match="SECRET_KEY"):
        Settings(
            **{
                **valid_prod_kwargs,
                "SECRET_KEY": "dev-insecure-secret-key-change-before-production",
            }
        )

    with pytest.raises(ValueError, match="PostgreSQL password"):
        Settings(**{**valid_prod_kwargs, "POSTGRES_PASSWORD": "researchiq_dev_password"})

    with pytest.raises(ValueError, match="PostgreSQL password"):
        Settings(
            **{
                **valid_prod_kwargs,
                "DATABASE_URL": "postgresql+psycopg://researchiq:postgres@postgres:5432/researchiq",
            }
        )

    with pytest.raises(ValueError, match="NEO4J_PASSWORD"):
        Settings(**{**valid_prod_kwargs, "NEO4J_PASSWORD": "researchiq_neo4j_password"})

    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        Settings(**{**valid_prod_kwargs, "GEMINI_API_KEY": ""})

    prod_settings = Settings(**valid_prod_kwargs)
    assert prod_settings.APP_ENV == "production"
    assert prod_settings.DEBUG is False
    assert prod_settings.REQUIRE_AUTH is True


def test_unauthorized_document_access_and_require_auth_isolation(
    client: TestClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    get_settings.cache_clear()

    user_a = client.post(
        "/api/v1/auth/register",
        json={
            "email": "alice@research.org",
            "full_name": "Alice Researcher",
            "password": "alice-password-123",
        },
    )
    assert user_a.status_code == 201
    token_a = user_a.json()["access_token"]

    user_b = client.post(
        "/api/v1/auth/register",
        json={
            "email": "bob@research.org",
            "full_name": "Bob Researcher",
            "password": "bob-password-123",
        },
    )
    assert user_b.status_code == 201
    token_b = user_b.json()["access_token"]

    upload_resp = client.post(
        "/api/v1/papers/upload",
        headers={"Authorization": f"Bearer {token_a}"},
        files={
            "file": (
                "alice_paper.pdf",
                _minimal_pdf_bytes("Alice private paper"),
                "application/pdf",
            )
        },
        data={"auto_index": "false"},
    )
    assert upload_resp.status_code == 201
    paper_id = upload_resp.json()["id"]

    # User B must not see, read, preview, index, extract, or delete User A's paper
    bob_headers = {"Authorization": f"Bearer {token_b}"}
    assert client.get("/api/v1/papers", headers=bob_headers).json() == []
    assert client.get(f"/api/v1/papers/{paper_id}", headers=bob_headers).status_code == 404
    assert client.get(f"/api/v1/papers/{paper_id}/chunks", headers=bob_headers).status_code == 404
    assert client.get(f"/api/v1/papers/{paper_id}/pdf", headers=bob_headers).status_code == 404
    assert client.delete(f"/api/v1/papers/{paper_id}", headers=bob_headers).status_code == 404

    # Strictly enforce authentication when REQUIRE_AUTH=true
    monkeypatch.setenv("REQUIRE_AUTH", "true")
    get_settings.cache_clear()
    anon_resp = client.get("/api/v1/papers")
    assert anon_resp.status_code == 401
    assert anon_resp.json()["error"]["code"] == "unauthorized"


def test_security_headers_cors_validation_errors_and_rate_limiting(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    health_resp = client.get("/api/v1/health")
    assert health_resp.status_code == 200
    assert health_resp.headers["X-Content-Type-Options"] == "nosniff"
    assert health_resp.headers["X-Frame-Options"] == "SAMEORIGIN"
    assert health_resp.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"

    # CORS allows configured local and Vercel frontend origins
    for origin in ("http://localhost:5173", "https://researchiq-six.vercel.app"):
        preflight = client.options(
            "/api/v1/papers",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        assert preflight.status_code == 200
        assert preflight.headers.get("access-control-allow-origin") == origin

    # Structured 422 validation error response
    bad_rag = client.post("/api/v1/rag/query", json={"query": "x"})
    assert bad_rag.status_code == 422
    assert bad_rag.json()["error"]["code"] == "validation_error"

    # Upload 413 limit check at streaming layer
    monkeypatch.setenv("MAX_UPLOAD_SIZE_MB", "1")
    get_settings.cache_clear()
    huge_payload = b"%PDF-1.7\n" + (b"x" * (1024 * 1024 + 50))
    too_large = client.post(
        "/api/v1/papers/upload",
        files={"file": ("oversized.pdf", huge_payload, "application/pdf")},
    )
    assert too_large.status_code == 413
    assert too_large.json()["error"]["code"] == "payload_too_large"

    # Rate limiting enforces 429 + Retry-After header after threshold
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("RATE_LIMIT_REQUESTS_PER_MINUTE", "2")
    get_settings.cache_clear()
    rate_limiter.reset()

    first = client.get("/api/v1/papers")
    assert first.status_code == 200
    assert first.headers["X-RateLimit-Limit"] == "2"
    assert first.headers["X-RateLimit-Remaining"] == "1"

    second = client.get("/api/v1/papers")
    assert second.status_code == 200
    assert second.headers["X-RateLimit-Remaining"] == "0"

    limited = client.get("/api/v1/papers")
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "rate_limit_exceeded"
    assert "Retry-After" in limited.headers
    assert limited.headers["X-RateLimit-Remaining"] == "0"
