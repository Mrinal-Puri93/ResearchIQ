import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel
from qdrant_client.models import Distance, PointStruct, VectorParams

from app.embeddings.qdrant_store import QdrantConnectionManager, get_qdrant_manager
from app.embeddings.service import EmbeddingIndexingService
from app.rag.gemini_client import (
    TEMPORARY_UNAVAILABLE_MESSAGE,
    GeminiClient,
    LLMAuthenticationError,
    LLMInvalidModelError,
    LLMUnavailableError,
)
from app.rag.query_processor import preprocess_query, rewrite_query
from app.rag.service import RAGPipelineService
from app.retrieval.fusion import FusedCandidate
from app.retrieval.service import HybridRetrievalResult, HybridRetrievalService


class _FakeAPIError(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


class _StubModels:
    def __init__(self, handler, stream_handler=None) -> None:
        self._handler = handler
        self._stream_handler = stream_handler
        self.calls: list[str] = []

    def generate_content(self, model: str, contents: str, config=None):
        self.calls.append(model)
        return self._handler(model, contents, config)

    def generate_content_stream(self, model: str, contents: str, config=None):
        self.calls.append(model)
        return self._stream_handler(model, contents, config)


def _patch_sdk_client(monkeypatch, fake_client: GeminiClient, models_obj: _StubModels) -> None:
    monkeypatch.setattr(
        fake_client,
        "_get_client",
        lambda: SimpleNamespace(models=models_obj),
    )


def test_qdrant_connection_manager_single_owner_reuse_and_shutdown(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    test_db_session,
) -> None:
    qdrant_dir = tmp_path / "shared_qdrant"
    monkeypatch.setenv("QDRANT_MODE", "local")
    monkeypatch.setenv("QDRANT_LOCAL_PATH", str(qdrant_dir))
    monkeypatch.setenv("QDRANT_COLLECTION", "researchiq_chunks")
    from app.core.config import get_settings

    get_settings.cache_clear()

    manager = QdrantConnectionManager()
    try:
        store1 = manager.initialize()
        store2 = manager.get_store()
        assert store1.client is store2.client

        # Ensure existing collection and vectors persist and can be searched through shared client
        store1.ensure_collection(vector_size=4)
        store1.client.upsert(
            collection_name="researchiq_chunks",
            points=[
                PointStruct(
                    id="11111111-1111-1111-1111-111111111111",
                    vector=[1.0, 0.0, 0.0, 0.0],
                    payload={
                        "paper_id": 1,
                        "chunk_id": "1:0",
                        "page_number": 1,
                        "section_name": "Abstract",
                        "paper_title": "Preserved Vector Paper",
                        "content": "Vector retrieval test.",
                        "user_id": 1,
                        "chunk_index": 0,
                        "embedding_model": "BAAI/bge-base-en-v1.5",
                    },
                )
            ],
            wait=True,
        )

        # Share manager store across services via get_qdrant_store without reopening local dir
        monkeypatch.setattr("app.embeddings.service.get_qdrant_store", manager.get_store)
        monkeypatch.setattr("app.retrieval.service.get_qdrant_store", manager.get_store)

        emb_svc = EmbeddingIndexingService(db=test_db_session)
        ret_svc = HybridRetrievalService(db=test_db_session)
        rag_svc = RAGPipelineService(
            db=test_db_session,
            retrieval_service=ret_svc,
            llm_client=GeminiClient(api_key="test", model_name="gemini-3.8-flash"),
        )
        assert emb_svc.vector_store.client is store1.client
        assert ret_svc.vector_store.client is store1.client
        assert rag_svc.retrieval_service.vector_store.client is store1.client

        hits = store2.search(query_vector=[1.0, 0.0, 0.0, 0.0], user_id=1, limit=5)
        assert len(hits) == 1
        assert hits[0].paper_title == "Preserved Vector Paper"

        status = manager.health_check()
        assert status.connected is True
        assert status.collection_exists is True
        assert status.points_count == 1
        assert status.vector_dimension == 4
    finally:
        manager.close()

    # After manager.close(), local storage lock is released and another manager can reopen it safely.
    reopened = QdrantConnectionManager()
    try:
        status_after = reopened.health_check()
        assert status_after.connected is True
        assert status_after.points_count == 1
    finally:
        reopened.close()


def test_gemini_primary_retry_fallback_auth_and_streaming(monkeypatch: pytest.MonkeyPatch) -> None:
    sleeps: list[float] = []
    client = GeminiClient(
        api_key="super-secret-do-not-leak-123",
        model_name="gemini-3.8-flash",
        fallback_model="gemini-3.5-flash-lite",
        max_retries=3,
        base_delay_seconds=0.1,
        max_delay_seconds=0.5,
        sleep_fn=sleeps.append,
    )

    # 1. Primary succeeds after 1 transient 503 retry
    attempts = {"count": 0}

    def _retry_primary_then_ok(model: str, contents: str, config=None):
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise _FakeAPIError(503, "503 SERVICE UNAVAILABLE: high demand")
        return SimpleNamespace(text="Grounded answer [S1].")

    _patch_sdk_client(monkeypatch, client, _StubModels(_retry_primary_then_ok))
    out = client.generate_text("sys", "question")
    assert out == "Grounded answer [S1]."
    assert client.last_model_used == "gemini-3.8-flash"
    assert attempts["count"] == 2
    assert len(sleeps) == 1

    # 2. Exhausted 503 retries on primary -> switches to verified fallback model cleanly
    sleeps.clear()

    def _primary_503_fallback_ok(model: str, contents: str, config=None):
        if model == "gemini-3.8-flash":
            raise _FakeAPIError(503, "503 SERVICE UNAVAILABLE")
        return SimpleNamespace(text="Fallback answer [S1].")

    models_fb = _StubModels(_primary_503_fallback_ok)
    _patch_sdk_client(monkeypatch, client, models_fb)
    fb_out = client.generate_text("sys", "question")
    assert fb_out == "Fallback answer [S1]."
    assert client.last_model_used == "gemini-3.5-flash-lite"
    assert models_fb.calls == [
        "gemini-3.8-flash",
        "gemini-3.8-flash",
        "gemini-3.8-flash",
        "gemini-3.5-flash-lite",
    ]
    assert len(sleeps) == 2

    # 3. Structured JSON generation still works through fallback
    class _StructSchema(BaseModel):
        topic: str
        ok: bool

    def _struct_handler(model: str, contents: str, config=None):
        if model == "gemini-3.8-flash":
            raise _FakeAPIError(503, "503 UNAVAILABLE")
        return SimpleNamespace(text='{"topic": "RAG", "ok": true}')

    _patch_sdk_client(monkeypatch, client, _StubModels(_struct_handler))
    parsed = client.generate_structured("sys", "prompt", _StructSchema)
    assert parsed.topic == "RAG" and parsed.ok is True

    # 4. Pre-token streaming 503 retries + activates fallback without duplicate chunks
    def _stream_handler(model: str, contents: str, config=None):
        if model == "gemini-3.8-flash":
            raise _FakeAPIError(503, "503 UNAVAILABLE")
        return iter([SimpleNamespace(text="Hello "), SimpleNamespace(text="world [S1].")])

    _patch_sdk_client(monkeypatch, client, _StubModels(lambda *a: None, _stream_handler))
    streamed = "".join(client.stream_text("sys", "prompt"))
    assert streamed == "Hello world [S1]."
    assert client.last_model_used == "gemini-3.5-flash-lite"

    # 5. Permanent 401 auth error does NOT retry and never exposes API key
    sleeps.clear()
    auth_models = _StubModels(
        lambda *a: (_ for _ in ()).throw(_FakeAPIError(401, "API_KEY_INVALID"))
    )
    _patch_sdk_client(monkeypatch, client, auth_models)
    with pytest.raises(LLMAuthenticationError) as exc_info:
        client.generate_text("sys", "prompt")
    assert len(auth_models.calls) == 1
    assert sleeps == []
    assert "super-secret-do-not-leak-123" not in exc_info.value.message

    # 6. Retired/invalid 404 model when no fallback succeeds raises LLMInvalidModelError
    no_fb_client = GeminiClient(
        api_key="test-key",
        model_name="gemini-invalid-model",
        fallback_model=None,
        max_retries=3,
        sleep_fn=sleeps.append,
    )
    _patch_sdk_client(
        monkeypatch,
        no_fb_client,
        _StubModels(lambda *a: (_ for _ in ()).throw(_FakeAPIError(404, "404 NOT_FOUND"))),
    )
    with pytest.raises(LLMInvalidModelError):
        no_fb_client.generate_text("sys", "prompt")


def test_query_rewrite_fallback_and_sse_error_event(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 1. Query rewriting falls back deterministically if Gemini returns 503
    failing_llm = GeminiClient(
        api_key="test-key",
        model_name="gemini-3.8-flash",
        fallback_model="gemini-3.5-flash-lite",
        max_retries=1,
        sleep_fn=lambda _: None,
    )
    _patch_sdk_client(
        monkeypatch,
        failing_llm,
        _StubModels(
            lambda *a: (_ for _ in ()).throw(_FakeAPIError(503, "503 UNAVAILABLE")),
            lambda *a: (_ for _ in ()).throw(_FakeAPIError(503, "503 UNAVAILABLE")),
        ),
    )

    pre = preprocess_query("How does RAG improve QA?")
    rewritten = rewrite_query(pre, llm_client=failing_llm)
    assert "retrieval augmented generation" in rewritten.lower()

    # 2. SSE stream emits structured error event (never raw traceback/key) on persistent 503
    monkeypatch.setattr("app.rag.service.get_gemini_client", lambda: failing_llm)
    fake_candidate = FusedCandidate(
        chunk_id="1:0",
        paper_id=1,
        paper_title="Test Paper",
        authors="Author",
        page_number=1,
        section_name="Results",
        content="Hybrid RAG improved MRR@10.",
        vector_score=0.9,
        bm25_score=3.5,
        rrf_score=0.03,
        rerank_score=0.85,
    )

    class _FakeRetrieval:
        def __init__(self, db=None):
            pass

        def retrieve(self, **kwargs):
            return HybridRetrievalResult(
                items=[fake_candidate],
                vector_hits_count=1,
                bm25_hits_count=1,
                fused_candidates_count=1,
            )

    monkeypatch.setattr("app.rag.service.HybridRetrievalService", _FakeRetrieval)

    resp = client.post("/api/v1/rag/query/stream", json={"query": "How does RAG perform?"})
    assert resp.status_code == 200
    body = resp.text
    assert "event: evidence" in body
    assert "event: error" in body
    assert TEMPORARY_UNAVAILABLE_MESSAGE in body
    assert "llm_temporarily_unavailable" in body
