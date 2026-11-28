import re
from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient

from app.agents.router_node import classify_query_intent
from app.embeddings.embedder import BGEEmbedder
from app.embeddings.qdrant_store import QdrantVectorStore
from app.rag.gemini_client import GeminiClient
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


def _make_pdf(title: str, authors: str, year: int, sections: list[tuple[str, str]]) -> bytes:
    doc = pymupdf.open()
    doc.set_metadata({"title": title, "author": authors, "creationDate": f"D:{year}0601000000Z"})
    for idx, (heading, body) in enumerate(sections):
        page = doc.new_page()
        y = 55
        if idx == 0:
            page.insert_text((50, y), title, fontsize=14)
            y += 22
            page.insert_text((50, y), f"{authors} ({year})", fontsize=9)
            y += 24
        page.insert_text((50, y), heading, fontsize=12)
        rect = pymupdf.Rect(50, y + 20, 545, 760)
        page.insert_textbox(rect, body, fontsize=10)
    return doc.tobytes()


class _StructuredAgentTestLLM:
    """Test double implementing both text and Pydantic structured output using retrieved [S#]."""

    model_name = "gemini-test-agents"
    is_configured = True

    def generate_text(self, system_instruction: str, user_prompt: str) -> str:
        return (
            "### Evidence\n"
            "Uploaded papers document hybrid BM25+vector retrieval and chunking [S1].\n\n"
            "### Interpretation & Synthesis\n"
            "These designs directly support grounded multi-paper synthesis [S1]."
        )

    def generate_structured(self, system_instruction: str, user_prompt: str, response_schema):
        paper_ids = [int(pid) for pid in re.findall(r"Paper ID (\d+):", user_prompt)]
        source_nums = [int(s) for s in re.findall(r"\[S(\d+)\]", user_prompt)]
        s_tags = [f"S{n}" for n in source_nums[:3]] or ["S1"]

        if response_schema is _LLMComparisonPayload:
            return _LLMComparisonPayload(
                papers=[
                    _LLMPaperComparisonItem(
                        paper_id=pid,
                        objectives=f"Evaluate retrieval and chunking for paper {pid}.",
                        objectives_source_tags=[s_tags[idx % len(s_tags)]],
                        methodology="Dense BGE embeddings fused with BM25 and reranking.",
                        methodology_source_tags=[s_tags[idx % len(s_tags)]],
                        algorithms=["BM25", "BGE-base", "RRF"],
                        algorithms_source_tags=[s_tags[idx % len(s_tags)]],
                        datasets=["BEIR", "WikiEval"],
                        evaluation_metrics=["MRR@10", "Recall@5"],
                        results="Improved citation recall and ranking precision.",
                        limitations="CPU reranker latency and static index refresh.",
                        limitations_source_tags=[s_tags[idx % len(s_tags)]],
                        source_tags=[s_tags[idx % len(s_tags)], "S999"],
                    )
                    for idx, pid in enumerate(paper_ids)
                ],
                cross_paper_synthesis=(
                    "All papers combine lexical and semantic signals while acknowledging "
                    "latency or evaluation dataset limits."
                ),
            )

        if response_schema is _LLMLiteratureReviewPayload:
            mid = max(1, len(paper_ids) // 2)
            return _LLMLiteratureReviewPayload(
                topic="Hybrid Retrieval and Evaluation in Academic RAG",
                executive_summary=(
                    "Uploaded studies trace progression from pure dense search to hybrid RRF "
                    "and reference-free RAGAS evaluation."
                ),
                topic_groups=[
                    _LLMTopicTheme(
                        theme_name="Hybrid Retrieval & Reranking",
                        description="Combining BM25 lexical matching with BGE embeddings.",
                        paper_ids=paper_ids[:mid],
                        key_findings="RRF with cross-encoder reranking lifts MRR@10.",
                        source_tags=[s_tags[0]],
                    ),
                    _LLMTopicTheme(
                        theme_name="Provenance & Automated Evaluation",
                        description="Section-aware chunking and RAGAS faithfulness scoring.",
                        paper_ids=paper_ids[mid:],
                        key_findings="Section provenance cuts attribution errors.",
                        source_tags=[s_tags[-1]],
                    ),
                ],
                approach_comparison="Dense-sparse hybrids outperform single-stage pipelines.",
                research_evolution="Fixed-chunk RAG evolved toward section-aware reranked QA.",
                full_review_markdown=(
                    "## Literature Review\n\n### Hybrid Retrieval\n"
                    "Studies report gains from BM25+vector fusion [S1].\n\n"
                    "### Provenance & Evaluation\nSection metadata improves grounding [S2]."
                ),
            )

        if response_schema is _LLMResearchGapPayload:
            return _LLMResearchGapPayload(
                explicit_limitations=[
                    _LLMExplicitLimitation(
                        cluster_theme="Reranker Inference Latency",
                        description="Cross-encoder scoring increases p95 latency on CPU hardware.",
                        supporting_paper_ids=paper_ids[:1],
                        source_tags=[s_tags[0]],
                    ),
                    _LLMExplicitLimitation(
                        cluster_theme="Table & Layout Extraction Sensitivity",
                        description="Complex multi-column tables degrade plain chunk recall.",
                        supporting_paper_ids=paper_ids[1:2] or paper_ids,
                        source_tags=[s_tags[-1]],
                    ),
                ],
                observed_cross_paper_patterns=[
                    _LLMObservedPattern(
                        pattern_title="Limited Multilingual Evaluation Across Uploaded Papers",
                        pattern_type="underexplored_combination",
                        description=(
                            "None of the uploaded benchmarks evaluate cross-encoder latency "
                            "combined with multilingual scholarly PDFs."
                        ),
                        supporting_paper_ids=paper_ids,
                        source_tags=s_tags[:2],
                    )
                ],
                hypothetical_opportunities=[
                    _LLMHypotheticalOpportunity(
                        opportunity_title="Adaptive Threshold Reranking for Table-Rich PDFs",
                        rationale=(
                            "Addresses both CPU latency and table fidelity constraints observed "
                            "in the uploaded corpus."
                        ),
                        grounded_in_limitation_themes=[
                            "Reranker Inference Latency",
                            "Table & Layout Extraction Sensitivity",
                        ],
                        proposed_direction=(
                            "Gate cross-encoder reranking by RRF score margin and evaluate on "
                            "table-heavy academic benchmarks."
                        ),
                        source_tags=s_tags[:2],
                    )
                ],
            )

        raise AssertionError(f"Unexpected schema {response_schema}")


def test_query_router_intent_classification() -> None:
    assert classify_query_intent("Compare Paper A and Paper B methodologies")[0] == "compare"
    assert classify_query_intent("What research gaps and limitations exist?")[0] == "research_gaps"
    assert (
        classify_query_intent("Write a literature review on hybrid RAG")[0]
        == "literature_review"
    )
    assert classify_query_intent("What MRR@10 score was reported?")[0] == "qa"


def test_all_four_langgraph_agents_and_router(
    client: TestClient,
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    from app.core.config import get_settings

    get_settings.cache_clear()

    qdrant_client = QdrantClient(path=str(tmp_path / "qdrant_agents"))
    vector_store = QdrantVectorStore(
        client=qdrant_client,
        collection_name="test_agents_collection",
        enable_payload_indexes=False,
    )
    embedder = BGEEmbedder(model_name="BAAI/bge-base-en-v1.5", device="cpu", batch_size=8)
    reranker = BGEReranker(model_name="BAAI/bge-reranker-base", device="cpu")

    monkeypatch.setattr("app.embeddings.service.get_embedder", lambda: embedder)
    monkeypatch.setattr("app.embeddings.service.get_qdrant_store", lambda: vector_store)
    monkeypatch.setattr("app.retrieval.service.get_embedder", lambda: embedder)
    monkeypatch.setattr("app.retrieval.service.get_qdrant_store", lambda: vector_store)
    monkeypatch.setattr("app.retrieval.service.get_reranker", lambda: reranker)
    monkeypatch.setattr("app.agents.workflow.get_gemini_client", lambda: _StructuredAgentTestLLM())

    specs = [
        (
            "Hybrid Search with BM25 and BGE Reranking",
            "Alice Zhang",
            2023,
            [
                ("Abstract", "Combines BM25 and BGE embeddings using Reciprocal Rank Fusion."),
                ("2. Methodology", "Uses BEIR benchmarks and MRR@10 metric."),
                ("4. Limitations", "Cross-encoder reranking adds CPU latency."),
            ],
        ),
        (
            "Section-Aware Chunking for Academic PDFs",
            "Carlos Mendez",
            2024,
            [
                ("Abstract", "Preserves section headers and page boundaries."),
                ("2. Methodology", "PyMuPDF and Docling process multi-column tables."),
                ("4. Limitations", "Complex nested tables can still lose formatting."),
            ],
        ),
        (
            "Automated RAG Evaluation Metrics",
            "Elena Novak",
            2024,
            [
                ("Abstract", "Reference-free Faithfulness and Context Precision evaluation."),
                ("3. Results", "Evaluated on WikiEval with 0.84 Spearman correlation."),
                ("4. Future Work", "Extend evaluation to multilingual and multi-hop corpora."),
            ],
        ),
    ]

    paper_ids: list[int] = []
    for idx, spec in enumerate(specs, start=1):
        resp = client.post(
            "/api/v1/papers/upload",
            files={"file": (f"agent_paper_{idx}.pdf", _make_pdf(*spec), "application/pdf")},
            data={"auto_index": "true"},
        )
        assert resp.status_code == 201, resp.text
        paper_ids.append(resp.json()["id"])

    # 1. Agent 1 (Q&A) via auto-routed workflow
    qa_run = client.post(
        "/api/v1/agents/run",
        json={
            "query": "What benchmarks and metrics does Hybrid Search report?",
            "task_type": "auto",
        },
    )
    assert qa_run.status_code == 200, qa_run.text
    qa_data = qa_run.json()
    assert qa_data["routed_agent"] == "qa"
    assert qa_data["qa_result"] is not None
    assert len(qa_data["citations"]) >= 1

    # 2. Agent 2 (Paper Comparison) independently + via auto router
    cmp_direct = client.post(
        "/api/v1/agents/compare",
        json={"paper_ids": paper_ids, "focus_question": "Compare methods and limitations"},
    )
    assert cmp_direct.status_code == 200, cmp_direct.text
    cmp_data = cmp_direct.json()
    assert cmp_data["routed_agent"] == "compare"
    comp = cmp_data["comparison_result"]
    assert len(comp["papers"]) == 3
    assert len(comp["comparison_matrix"]) == 7
    assert "Objectives" in comp["papers"][0]["dimension_citations"]
    assert len(cmp_data["citations"]) >= 1
    # Verify fabricated S999 tag was ignored during resolution
    assert all(c["source_label"] != "S999" for c in cmp_data["citations"])

    # Literature Review Matrix CSV & PDF Export
    csv_export = client.get(f"/api/v1/agents/compare/{cmp_data['run_id']}/export?format=csv")
    assert csv_export.status_code == 200
    assert "text/csv" in csv_export.headers["content-type"]
    csv_text = csv_export.content.decode("utf-8-sig")
    assert "Paper ID,Title,Authors,Year,Objectives,Methodology" in csv_text
    assert "Hybrid Search with BM25 and BGE Reranking" in csv_text

    pdf_export = client.get(f"/api/v1/agents/compare/{cmp_data['run_id']}/export?format=pdf")
    assert pdf_export.status_code == 200
    assert "application/pdf" in pdf_export.headers["content-type"]
    assert pdf_export.content.startswith(b"%PDF")

    missing_export = client.get("/api/v1/agents/compare/99999/export?format=csv")
    assert missing_export.status_code == 404

    cmp_routed = client.post(
        "/api/v1/agents/run",
        json={
            "query": "Compare the methodologies and datasets of these papers",
            "task_type": "auto",
            "paper_ids": paper_ids[:2],
        },
    )
    assert cmp_routed.status_code == 200
    assert cmp_routed.json()["routed_agent"] == "compare"

    # Reject comparing fewer than 2 papers
    bad_cmp = client.post("/api/v1/agents/compare", json={"paper_ids": [paper_ids[0]]})
    assert bad_cmp.status_code == 422

    # 3. Agent 3 (Literature Review) independently + via auto router
    rev_direct = client.post(
        "/api/v1/agents/literature-review",
        json={"topic": "Hybrid Retrieval and Evaluation", "paper_ids": paper_ids},
    )
    assert rev_direct.status_code == 200, rev_direct.text
    rev_data = rev_direct.json()
    assert rev_data["routed_agent"] == "literature_review"
    review = rev_data["literature_review_result"]
    assert len(review["topic_groups"]) == 2
    assert "## Literature Review" in review["full_review_markdown"]
    assert len(rev_data["citations"]) >= 1

    rev_routed = client.post(
        "/api/v1/agents/run",
        json={"query": "Write a structured literature review of retrieval pipelines"},
    )
    assert rev_routed.status_code == 200
    assert rev_routed.json()["routed_agent"] == "literature_review"

    # 4. Agent 4 (Research Gap Analysis) independently + via auto router
    gap_direct = client.post(
        "/api/v1/agents/research-gaps",
        json={"paper_ids": paper_ids, "focus_topic": "Latency and table extraction"},
    )
    assert gap_direct.status_code == 200, gap_direct.text
    gap_data = gap_direct.json()
    assert gap_data["routed_agent"] == "research_gaps"
    gaps = gap_data["research_gap_result"]
    assert "do not establish global novelty" in gaps["scope_disclaimer"]
    assert len(gaps["explicit_limitations"]) == 2
    assert len(gaps["observed_cross_paper_patterns"]) == 1
    assert len(gaps["hypothetical_opportunities"]) == 1
    assert len(gap_data["citations"]) >= 1

    gap_routed = client.post(
        "/api/v1/agents/run",
        json={"query": "Identify research gaps and limitations across the corpus"},
    )
    assert gap_routed.status_code == 200
    assert gap_routed.json()["routed_agent"] == "research_gaps"

    # 5. Persisted run history
    runs_resp = client.get("/api/v1/agents/runs")
    assert runs_resp.status_code == 200
    assert len(runs_resp.json()) >= 7

    # 6. Missing GEMINI_API_KEY error handling
    monkeypatch.setattr(
        "app.agents.workflow.get_gemini_client",
        lambda: GeminiClient(api_key="", model_name="gemini-3.8-flash"),
    )
    no_key = client.post("/api/v1/agents/compare", json={"paper_ids": paper_ids[:2]})
    assert no_key.status_code == 503
    assert no_key.json()["error"]["code"] == "llm_not_configured"
