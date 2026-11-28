from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient

from app.embeddings.embedder import BGEEmbedder
from app.embeddings.qdrant_store import QdrantVectorStore
from app.evaluation.metrics import (
    compute_citation_case_metrics,
    compute_retrieval_case_metrics,
)
from app.evaluation.ragas_runner import RAGASBenchmarkRunner
from app.rag.gemini_client import GeminiClient
from app.retrieval.fusion import FusedCandidate
from app.retrieval.reranker import BGEReranker
from app.schemas.evaluation import BenchmarkCaseInput, RAGASMetrics
from app.schemas.rag import CitationItem


def _make_pdf(title: str, authors: str, pages: list[tuple[str, str]]) -> bytes:
    doc = pymupdf.open()
    doc.set_metadata({"title": title, "author": authors})
    for idx, (heading, body) in enumerate(pages):
        page = doc.new_page()
        y = 55
        if idx == 0:
            page.insert_text((50, y), title, fontsize=14)
            y += 22
            page.insert_text((50, y), authors, fontsize=9)
            y += 24
        page.insert_text((50, y), heading, fontsize=12)
        rect = pymupdf.Rect(50, y + 20, 545, 760)
        page.insert_textbox(rect, body, fontsize=10)
    return doc.tobytes()


class _EvalGroundedLLM:
    model_name = "gemini-test-eval"
    api_key = "test-key"
    is_configured = True

    def generate_text(self, system_instruction: str, user_prompt: str) -> str:
        return (
            "### Evidence\n"
            "The uploaded paper reports exact empirical metrics and methodology [S1].\n\n"
            "### Interpretation & Synthesis\n"
            "Retrieved passage [S1] supports the benchmark answer."
        )


def test_retrieval_and_citation_metrics_unit() -> None:
    case = BenchmarkCaseInput(
        case_id="c1",
        question="What MRR gain did RRF achieve?",
        ground_truth_answer="RRF achieved 14.2 percent MRR@10 gain.",
        expected_paper_id=1,
        expected_pages=[2],
        expected_section="Results",
        expected_keywords=["14.2", "MRR@10"],
    )
    candidates = [
        FusedCandidate(
            chunk_id="paper_1_p1_c0",
            paper_id=1,
            paper_title="Paper 1",
            authors="Alice",
            page_number=1,
            section_name="Abstract",
            content="General overview.",
            rrf_score=0.02,
        ),
        FusedCandidate(
            chunk_id="paper_1_p2_c1",
            paper_id=1,
            paper_title="Paper 1",
            authors="Alice",
            page_number=2,
            section_name="Results",
            content="RRF achieved 14.2 percent MRR@10 gain.",
            rrf_score=0.03,
        ),
    ]
    recall, precision, rr, first_rank, rel_count = compute_retrieval_case_metrics(
        candidates, case, top_k=5
    )
    assert recall == 1.0
    assert precision == 0.5
    assert rr == 0.5
    assert first_rank == 2
    assert rel_count == 1

    citations = [
        CitationItem(
            source_label="S2",
            paper_id=1,
            paper_title="Paper 1",
            authors="Alice",
            page_number=2,
            section_name="Results",
            chunk_id="paper_1_p2_c1",
            snippet="RRF achieved 14.2 percent MRR@10 gain.",
            verified=True,
        )
    ]
    cit_corr, ev_cov, page_acc = compute_citation_case_metrics(citations, candidates, case)
    assert cit_corr == 1.0
    assert ev_cov == 1.0
    assert page_acc == 1.0


def test_three_architecture_benchmark_and_ragas_integration(
    client: TestClient,
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    from app.core.config import get_settings

    get_settings.cache_clear()

    qdrant_client = QdrantClient(path=str(tmp_path / "qdrant_eval"))
    vector_store = QdrantVectorStore(
        client=qdrant_client,
        collection_name="test_eval_collection",
        enable_payload_indexes=False,
    )
    embedder = BGEEmbedder(model_name="BAAI/bge-base-en-v1.5", device="cpu", batch_size=8)
    reranker = BGEReranker(model_name="BAAI/bge-reranker-base", device="cpu")

    monkeypatch.setattr("app.embeddings.service.get_embedder", lambda: embedder)
    monkeypatch.setattr("app.embeddings.service.get_qdrant_store", lambda: vector_store)
    monkeypatch.setattr("app.retrieval.service.get_embedder", lambda: embedder)
    monkeypatch.setattr("app.retrieval.service.get_qdrant_store", lambda: vector_store)
    monkeypatch.setattr("app.retrieval.service.get_reranker", lambda: reranker)

    p1_pdf = _make_pdf(
        "Hybrid BM25 and Vector Fusion",
        "Alice Zhang",
        [
            ("Abstract", "We study lexical BM25 and dense vector fusion."),
            ("2. Methodology", "Reciprocal Rank Fusion uses parameter k=60 across 12 candidates."),
            ("3. Results", "Hybrid retrieval improves MRR@10 by 14.2 percent on BEIR."),
        ],
    )
    p2_pdf = _make_pdf(
        "Section-Aware PDF Chunking",
        "Carlos Mendez",
        [
            ("Abstract", "We preserve academic section boundaries and page references."),
            ("2. Methodology", "Chunks use a 1000 character cap with 150 character overlap."),
            ("3. Results", "Section-aware chunking cuts attribution errors by 31 percent."),
        ],
    )

    u1 = client.post(
        "/api/v1/papers/upload",
        files={"file": ("eval_1.pdf", p1_pdf, "application/pdf")},
        data={"auto_index": "true"},
    )
    u2 = client.post(
        "/api/v1/papers/upload",
        files={"file": ("eval_2.pdf", p2_pdf, "application/pdf")},
        data={"auto_index": "true"},
    )
    assert u1.status_code == 201 and u2.status_code == 201
    p1_id = u1.json()["id"]
    p2_id = u2.json()["id"]

    # Default benchmark dataset generator works from real DB chunks
    ds_resp = client.get("/api/v1/evaluation/default-dataset")
    assert ds_resp.status_code == 200
    assert len(ds_resp.json()) >= 2

    cases = [
        {
            "case_id": "q1",
            "question": "What RRF k parameter value is used across candidates?",
            "ground_truth_answer": (
                "Reciprocal Rank Fusion uses parameter k=60 across 12 candidates."
            ),
            "expected_paper_id": p1_id,
            "expected_pages": [2],
            "expected_section": "Methodology",
            "expected_keywords": ["k=60", "12 candidates"],
        },
        {
            "case_id": "q2",
            "question": "By what percentage does section-aware chunking cut attribution errors?",
            "ground_truth_answer": "Section-aware chunking cuts attribution errors by 31 percent.",
            "expected_paper_id": p2_id,
            "expected_pages": [3],
            "expected_section": "Results",
            "expected_keywords": ["31 percent", "attribution"],
        },
    ]

    # 1. Run with unconfigured Gemini key -> real retrieval & citation metrics, RAGAS skipped
    monkeypatch.setattr(
        "app.evaluation.service.get_gemini_client",
        lambda: GeminiClient(api_key="", model_name="gemini-3.8-flash"),
    )
    run_no_key = client.post(
        "/api/v1/evaluation/run",
        json={
            "name": "3-Architecture Offline Benchmark",
            "architectures": ["vector_only", "hybrid", "hybrid_reranked"],
            "top_k": 3,
            "run_ragas": True,
            "cases": cases,
        },
    )
    assert run_no_key.status_code == 201, run_no_key.text
    d1 = run_no_key.json()
    assert len(d1["results"]) == 3
    assert d1["ragas_status"] == "skipped_no_gemini_key"
    for res in d1["results"]:
        assert 0.0 <= res["retrieval"]["recall_at_k"] <= 1.0
        assert 0.0 <= res["retrieval"]["mrr"] <= 1.0
        assert res["retrieval"]["avg_retrieval_latency_ms"] > 0
        assert res["ragas"]["faithfulness"] is None

    # 2. Run with grounded LLM + mocked RAGAS runner returning real schema metrics
    monkeypatch.setattr("app.evaluation.service.get_gemini_client", lambda: _EvalGroundedLLM())
    monkeypatch.setattr(
        RAGASBenchmarkRunner,
        "evaluate_records",
        lambda self, records, enabled=True: RAGASMetrics(
            faithfulness=0.92,
            answer_relevancy=0.89,
            context_precision=0.87,
            context_recall=0.90,
            status="completed",
        ),
    )
    run_full = client.post(
        "/api/v1/evaluation/run",
        json={
            "name": "3-Architecture Full RAGAS Benchmark",
            "architectures": ["vector_only", "hybrid", "hybrid_reranked"],
            "top_k": 3,
            "run_ragas": True,
            "cases": cases,
        },
    )
    assert run_full.status_code == 201, run_full.text
    d2 = run_full.json()
    assert d2["ragas_status"] == "completed"
    reranked_res = d2["results"][2]
    assert reranked_res["architecture"] == "hybrid_reranked"
    assert reranked_res["retrieval"]["recall_at_k"] == 1.0
    assert reranked_res["citation"]["evaluation_mode"] == "llm_grounded"
    assert reranked_res["ragas"]["faithfulness"] == 0.92

    # 3. Verify Evaluation History & Delete endpoints
    hist = client.get("/api/v1/evaluation/runs")
    assert hist.status_code == 200
    assert len(hist.json()) == 2

    detail = client.get(f"/api/v1/evaluation/runs/{d2['id']}")
    assert detail.status_code == 200
    assert detail.json()["name"] == "3-Architecture Full RAGAS Benchmark"

    del_resp = client.delete(f"/api/v1/evaluation/runs/{d1['id']}")
    assert del_resp.status_code == 204
    assert len(client.get("/api/v1/evaluation/runs").json()) == 1
