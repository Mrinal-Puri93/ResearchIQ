import re
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient

from app.core.config import get_settings
from app.embeddings.embedder import BGEEmbedder
from app.embeddings.qdrant_store import QdrantVectorStore
from app.knowledge_graph.store import LocalNetworkXGraphStore
from app.retrieval.reranker import BGEReranker
from app.schemas.agents import (
    _LLMComparisonPayload,
    _LLMExplicitLimitation,
    _LLMHypotheticalOpportunity,
    _LLMLiteratureReviewPayload,
    _LLMObservedPattern,
    _LLMPaperComparisonItem,
    _LLMResearchGapPayload,
    _LLMTopicTheme,
)


def _create_pdf_bytes(
    title: str, authors: str, doi: str, year: int, sections: list[tuple[str, str]]
) -> bytes:
    doc = pymupdf.open()
    doc.set_metadata(
        {"title": title, "author": authors, "creationDate": f"D:{year}0410000000Z"}
    )
    for idx, (heading, body) in enumerate(sections):
        page = doc.new_page()
        y = 55
        if idx == 0:
            page.insert_text((50, y), title, fontsize=14)
            y += 22
            page.insert_text((50, y), f"{authors} ({year}) | DOI: {doi}", fontsize=9)
            y += 22
        page.insert_text((50, y), heading, fontsize=12)
        rect = pymupdf.Rect(50, y + 18, 545, 760)
        page.insert_textbox(rect, body, fontsize=10)
    return doc.tobytes()


class _DeterministicE2ELLM:
    """Deterministic LLM double citing retrieved [S#] blocks for offline CI E2E testing."""

    model_name = "gemini-e2e-deterministic"
    is_configured = True

    def generate_text(self, system_instruction: str, user_prompt: str) -> str:
        return (
            "### Evidence\n"
            "Paper 1 uses Reciprocal Rank Fusion over BM25 and BGE dense vectors [S1], "
            "while Paper 2 evaluates citation verification precision on academic PDFs [S2].\n\n"
            "### Interpretation & Synthesis\n"
            "Combining hybrid fusion with cross-encoder reranking improves citation accuracy."
        )

    def generate_structured(self, system_instruction: str, user_prompt: str, response_schema):
        paper_ids = [int(pid) for pid in re.findall(r"Paper ID (\d+):", user_prompt)]
        s_tags = [f"S{n}" for n in re.findall(r"\[S(\d+)\]", user_prompt)][:2] or ["S1"]

        if response_schema is _LLMComparisonPayload:
            return _LLMComparisonPayload(
                papers=[
                    _LLMPaperComparisonItem(
                        paper_id=pid,
                        objectives=f"Benchmark hybrid RAG and citation grounding for paper {pid}.",
                        methodology="Section-aware PDF chunking with hybrid retrieval.",
                        algorithms=["BM25", "BGE-base", "RRF", "BGE-reranker"],
                        datasets=["ScholarEval", "PubMedQA-Sample"],
                        evaluation_metrics=["Recall@5", "Citation Correctness"],
                        results="Hybrid + reranking outperformed dense-only retrieval.",
                        limitations="Evaluated on small English scholarly benchmarks.",
                        source_tags=[s_tags[idx % len(s_tags)]],
                    )
                    for idx, pid in enumerate(paper_ids)
                ],
                cross_paper_synthesis=(
                    "Both papers demonstrate stronger recall with hybrid retrieval."
                ),
            )

        if response_schema is _LLMResearchGapPayload:
            return _LLMResearchGapPayload(
                explicit_limitations=[
                    _LLMExplicitLimitation(
                        cluster_theme="Corpus & Language Scope",
                        description="Evaluations cover small English academic datasets.",
                        supporting_paper_ids=paper_ids[:2],
                        source_tags=[s_tags[0]],
                    )
                ],
                observed_cross_paper_patterns=[
                    _LLMObservedPattern(
                        pattern_title="CPU Reranking Latency Trade-off",
                        pattern_type="underexplored_combination",
                        description=(
                            "No uploaded paper benchmarks quantized cross-encoders on edge CPUs."
                        ),
                        supporting_paper_ids=paper_ids[:2],
                        source_tags=s_tags[:2],
                    )
                ],
                hypothetical_opportunities=[
                    _LLMHypotheticalOpportunity(
                        opportunity_title="Multilingual Quantized Reranking",
                        rationale=(
                            "Addresses both English corpus narrowing and CPU inference latency."
                        ),
                        grounded_in_limitation_themes=["Corpus & Language Scope"],
                        proposed_direction=(
                            "Distill multilingual rerankers and benchmark latency vs Recall@5."
                        ),
                        source_tags=[s_tags[0]],
                    )
                ],
            )

        if response_schema is _LLMLiteratureReviewPayload:
            return _LLMLiteratureReviewPayload(
                topic="Hybrid Scholarly RAG",
                executive_summary="Structured overview across uploaded papers [S1].",
                topic_groups=[
                    _LLMTopicTheme(
                        theme_name="Hybrid Fusion",
                        description="Dense + BM25 retrieval merged with RRF.",
                        paper_ids=paper_ids,
                        key_findings="RRF with reranking yields higher evidence precision [S1].",
                        source_tags=s_tags,
                    )
                ],
                approach_comparison="Dense-only vs hybrid RRF + reranking.",
                research_evolution=(
                    "Progression from single-vector RAG to verified citation synthesis."
                ),
                full_review_markdown="# Hybrid Scholarly RAG\n\nSummary grounded in [S1].",
            )

        raise AssertionError(f"Unexpected schema: {response_schema}")


def test_complete_clean_environment_research_workflow(
    client: TestClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify full E2E: Upload -> Extract -> Embed -> Store -> Query -> Cite -> Compare -> Gaps."""
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("QDRANT_MODE", "local")
    monkeypatch.setenv("QDRANT_LOCAL_PATH", str(tmp_path / "qdrant"))
    monkeypatch.setenv("NEO4J_MODE", "local")
    monkeypatch.setenv("NEO4J_LOCAL_PATH", str(tmp_path / "kg.json"))
    get_settings.cache_clear()

    embedder = BGEEmbedder(model_name="BAAI/bge-base-en-v1.5", device="cpu")
    reranker = BGEReranker(model_name="BAAI/bge-reranker-base")
    store = QdrantVectorStore(
        client=QdrantClient(location=":memory:"),
        collection_name="e2e_chunks",
    )
    kg_store = LocalNetworkXGraphStore(storage_path=tmp_path / "kg.json")
    llm = _DeterministicE2ELLM()

    monkeypatch.setattr("app.embeddings.service.get_embedder", lambda: embedder)
    monkeypatch.setattr("app.embeddings.service.get_qdrant_store", lambda: store)
    monkeypatch.setattr("app.retrieval.service.get_embedder", lambda: embedder)
    monkeypatch.setattr("app.retrieval.service.get_qdrant_store", lambda: store)
    monkeypatch.setattr("app.retrieval.service.get_reranker", lambda: reranker)
    monkeypatch.setattr("app.rag.service.get_gemini_client", lambda: llm)
    monkeypatch.setattr("app.agents.workflow.get_gemini_client", lambda: llm)
    monkeypatch.setattr("app.knowledge_graph.service.get_graph_store", lambda: kg_store)
    monkeypatch.setattr("app.knowledge_graph.service.get_gemini_client", lambda: llm)

    # 1. Register user & obtain JWT
    auth_resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": "e2e@researchiq.ai",
            "full_name": "E2E Researcher",
            "password": "secure-e2e-password",
        },
    )
    assert auth_resp.status_code == 201
    headers = {"Authorization": f"Bearer {auth_resp.json()['access_token']}"}

    # 2. Upload 2 academic PDFs -> Extract -> Embed -> Store in Qdrant
    pdf1 = _create_pdf_bytes(
        title="Hybrid Retrieval with Reciprocal Rank Fusion",
        authors="A. Sharma, B. Chen",
        doi="10.1000/e2e.001",
        year=2024,
        sections=[
            ("Abstract", "We combine BGE embeddings with BM25 via Reciprocal Rank Fusion."),
            ("Methodology", "Reciprocal Rank Fusion merges dense and sparse rankings with k=60."),
            ("Limitations", "Evaluated solely on English benchmarks using CPU rerankers."),
        ],
    )
    pdf2 = _create_pdf_bytes(
        title="Citation Verification in Scientific RAG",
        authors="C. Patel, D. Miller",
        doi="10.1000/e2e.002",
        year=2025,
        sections=[
            (
                "Abstract",
                "We verify every generated citation against retrieved chunk page numbers.",
            ),
            ("Results", "Cross-encoder reranking improves citation correctness to 94 percent."),
            ("Limitations", "Small evaluation set and sensitivity to noisy OCR layouts."),
        ],
    )

    up1 = client.post(
        "/api/v1/papers/upload",
        headers=headers,
        files={"file": ("hybrid_fusion.pdf", pdf1, "application/pdf")},
    )
    up2 = client.post(
        "/api/v1/papers/upload",
        headers=headers,
        files={"file": ("citation_verif.pdf", pdf2, "application/pdf")},
    )
    assert up1.status_code == 201
    assert up2.status_code == 201
    p1, p2 = up1.json(), up2.json()
    assert p1["status"] == "processed" and p1["embedding_status"] == "indexed"
    assert p2["status"] == "processed" and p2["embedding_status"] == "indexed"
    assert p1["indexed_chunks_count"] > 0 and p2["indexed_chunks_count"] > 0

    # 3. Verify vectors stored in Qdrant & Dashboard counters reflect real DB state
    emb_status = client.get("/api/v1/embeddings/status", headers=headers).json()
    assert emb_status["indexed_papers"] == 2
    assert emb_status["indexed_chunks"] == p1["indexed_chunks_count"] + p2["indexed_chunks_count"]

    # 4. Ask Question -> Hybrid Retrieval -> Generate Grounded Answer -> Verify Citations
    rag_resp = client.post(
        "/api/v1/rag/query",
        headers=headers,
        json={"query": "How do Reciprocal Rank Fusion and citation verification work together?"},
    )
    assert rag_resp.status_code == 200
    rag_data = rag_resp.json()
    assert rag_data["insufficient_evidence"] is False
    assert len(rag_data["evidence"]) >= 2
    assert len(rag_data["citations"]) >= 1
    assert all(cit["verified"] is True and cit["page_number"] >= 1 for cit in rag_data["citations"])

    # 5. Compare Papers via LangGraph Agent
    cmp_resp = client.post(
        "/api/v1/agents/compare",
        headers=headers,
        json={"paper_ids": [p1["id"], p2["id"]]},
    )
    assert cmp_resp.status_code == 200
    cmp_data = cmp_resp.json()
    assert cmp_data["routed_agent"] == "compare"
    assert len(cmp_data["comparison_result"]["papers"]) == 2
    assert len(cmp_data["citations"]) >= 1

    # 6. Analyze Research Gaps via LangGraph Agent
    gaps_resp = client.post(
        "/api/v1/agents/research-gaps",
        headers=headers,
        json={"paper_ids": [p1["id"], p2["id"]]},
    )
    assert gaps_resp.status_code == 200
    gaps_data = gaps_resp.json()
    assert gaps_data["routed_agent"] == "research_gaps"
    assert len(gaps_data["research_gap_result"]["explicit_limitations"]) >= 1
    assert len(gaps_data["research_gap_result"]["hypothetical_opportunities"]) >= 1

    # 7. Dashboard summary reflects uploaded papers, queries, and persisted agent runs
    dash_resp = client.get("/api/v1/dashboard/summary", headers=headers)
    assert dash_resp.status_code == 200
    dash = dash_resp.json()
    assert dash["total_papers"] == 2
    assert dash["processed_papers"] == 2
    assert dash["indexed_papers"] == 2
    assert dash["total_agent_runs"] == 2
    assert len(dash["activity_series"]) == 7
