from pathlib import Path

from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import sessionmaker

from alembic import command
from app.core.config import Settings, get_settings, normalize_database_url
from app.models.paper import DocumentChunk, Paper, PaperSection
from app.models.user import User


def test_register_login_and_me_flow(client: TestClient) -> None:
    register_resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": "researcher@university.edu",
            "full_name": "Dr. Ada Lovelace",
            "password": "strong-password-123",
        },
    )
    assert register_resp.status_code == 201
    reg_data = register_resp.json()
    assert reg_data["token_type"] == "bearer"
    assert reg_data["user"]["email"] == "researcher@university.edu"

    # Duplicate email should fail with 409
    dup_resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": "researcher@university.edu",
            "full_name": "Duplicate User",
            "password": "strong-password-123",
        },
    )
    assert dup_resp.status_code == 409

    # Login should issue valid token
    login_resp = client.post(
        "/api/v1/auth/login",
        json={
            "email": "researcher@university.edu",
            "password": "strong-password-123",
        },
    )
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]

    me_resp = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["full_name"] == "Dr. Ada Lovelace"


def test_me_requires_valid_token(client: TestClient) -> None:
    resp = client.get("/api/v1/auth/me")
    assert resp.status_code == 401


def test_alembic_migration_and_orm_cascades(
    tmp_path: Path,
    monkeypatch,
) -> None:
    db_file = tmp_path / "alembic_check.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    get_settings.cache_clear()

    alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"
    cfg = Config(str(alembic_ini))
    cfg.set_main_option("script_location", str(alembic_ini.parent / "alembic"))
    command.upgrade(cfg, "head")

    engine = create_engine(db_url, connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    try:
        tables = set(inspect(engine).get_table_names())
        expected_tables = {
            "users",
            "papers",
            "paper_sections",
            "document_chunks",
            "paper_processing_status",
            "research_conversations",
            "research_messages",
            "query_logs",
            "agent_workflow_runs",
            "evaluation_runs",
        }
        assert expected_tables <= tables

        with SessionLocal() as db:
            user = User(email="dbtest@researchiq.ai", full_name="DB Test", hashed_password="x")
            db.add(user)
            db.flush()

            paper = Paper(
                user_id=user.id,
                title="Cascade Verification Paper",
                file_name="cascade.pdf",
                file_path=str(tmp_path / "cascade.pdf"),
                file_hash="c" * 64,
                file_size_bytes=256,
            )
            db.add(paper)
            db.flush()
            db.add(PaperSection(paper_id=paper.id, section_name="Abstract", section_order=1))
            db.add(
                DocumentChunk(
                    paper_id=paper.id,
                    chunk_id="cascade_c1",
                    chunk_index=0,
                    page_number=1,
                    section_name="Abstract",
                    content="Sample content",
                    char_count=14,
                    token_count=2,
                )
            )
            db.commit()

            db.delete(paper)
            db.commit()
            assert db.scalar(select(PaperSection)) is None
            assert db.scalar(select(DocumentChunk)) is None
    finally:
        engine.dispose()


def test_database_url_normalization_to_psycopg() -> None:
    raw_url = (
        "postgresql://postgres.fbdvsjadseomqxadxlwx:secret@aws-0-ap-northeast-2.pooler.supabase.com:5432/postgres"
    )
    expected = (
        "postgresql+psycopg://postgres.fbdvsjadseomqxadxlwx:secret@aws-0-ap-northeast-2.pooler.supabase.com:5432/postgres"
    )
    assert normalize_database_url(raw_url) == expected
    assert normalize_database_url("postgres://u:p@host:5432/db") == "postgresql+psycopg://u:p@host:5432/db"
    assert normalize_database_url(expected) == expected
    settings = Settings(_env_file=None, DATABASE_URL=raw_url)
    assert settings.sqlalchemy_database_url == expected
