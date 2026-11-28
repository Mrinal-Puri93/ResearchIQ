from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient

from app.embeddings.embedder import BGEEmbedder
from app.embeddings.qdrant_store import QdrantVectorStore
from app.rag.citation_verifier import verify_and_build_citations
from app.rag.gemini_client import GeminiClient
from app.retrieval.fusion import FusedCandidate
from app.retrieval.reranker import BGEReranker


def _build_pdf(title: str, authors: str, doi: str, sections: list[tuple[str, str]]) -> bytes:
    doc = pymupdf.open()
    doc.set_metadata({"title": title, "author": authors})
    for idx, (heading, body) in enumerate(sections):
        page = doc.new_page()
        y = 55
        if idx == 0:
            page.insert_text((50, y), title, fontsize=14)
            y += 22
            page.insert_text((50, y), f"{authors} | DOI: {doi}", fontsize=9)
            y += 24
        page.insert_text((50, y), heading, fontsize=12)
        rect = pymupdf.Rect(50, y + 20, 545, 760)
        page.insert_textbox(rect, body, fontsize=10)
    return doc.tobytes()


class _DeterministicGroundedLLM:
    """Test-only LLM double verifying prompt context, streaming, and citation verification."""

    model_name = "gemini-test-grounded"
    is_configured = True

    def generate_text(self, system_instruction: str, user_prompt: str) -> str:
        assert "Retrieved Research Evidence:" in user_prompt
        return (
            "### Evidence\n"
            "The uploaded papers report concrete empirical findings [S1] and complementary "
            "architectural evidence [S2]. However, an ungrounded claim [S99] must be stripped.\n\n"
            "### Interpretation & Synthesis\n"
            "Combining these findings demonstrates multi-document grounding [S1, S2]."
        )

    def stream_text(self, system_instruction: str, user_prompt: str):
        text = self.generate_text(system_instruction, user_prompt)
        for token in text.split(" "):
            yield token + " "


def test_rag_pipeline_twenty_plus_queries_and_verification(
    client: TestClient,
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Test 22 research queries (factual, methodology, multi-paper, insufficient evidence)."""
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    from app.core.config import get_settings

    get_settings.cache_clear()

    qdrant_client = QdrantClient(path=str(tmp_path / "qdrant_rag"))
    vector_store = QdrantVectorStore(
        client=qdrant_client,
        collection_name="test_rag_collection",
        enable_payload_indexes=False,
    )
    embedder = BGEEmbedder(model_name="BAAI/bge-base-en-v1.5", device="cpu", batch_size=8)
    reranker = BGEReranker(model_name="BAAI/bge-reranker-base", device="cpu")

    monkeypatch.setattr("app.embeddings.service.get_embedder", lambda: embedder)
    monkeypatch.setattr("app.embeddings.service.get_qdrant_store", lambda: vector_store)
    monkeypatch.setattr("app.retrieval.service.get_embedder", lambda: embedder)
    monkeypatch.setattr("app.retrieval.service.get_qdrant_store", lambda: vector_store)
    monkeypatch.setattr("app.retrieval.service.get_reranker", lambda: reranker)

    corpus_specs = [
        (
            "Hybrid Dense and Sparse Retrieval for Scientific Question Answering",
            "Alice Zhang, Bob Patel",
            "10.1145/rag-001",
            [
                (
                    "Abstract",
                    "We study hybrid search combining BM25 lexical scores with BGE dense vectors.",
                ),
                (
                    "2. Methodology",
                    "Parallel BM25 and Qdrant cosine results are fused with Reciprocal Rank Fusion "
                    "using parameter k=60 before cross-encoder reranking.",
                ),
                (
                    "3. Results",
                    "Hybrid retrieval achieves a 14.2 percent MRR@10 improvement over dense-only.",
                ),
                (
                    "4. Limitations",
                    "Cross-encoder reranking adds 180 milliseconds of p95 latency on CPU hosts.",
                ),
            ],
        ),
        (
            "Section-Aware Chunking and Provenance Preservation in Academic PDFs",
            "Carlos Mendez, Dana Kim",
            "10.18653/chunk-002",
            [
                (
                    "Abstract",
                    "Section-aware chunking prevents mixing unrelated headings across page breaks.",
                ),
                (
                    "2. Methodology",
                    "PyMuPDF sorts two-column reading blocks while Docling parses complex tables. "
                    "Chunks are capped at 1000 characters with 150 character overlap.",
                ),
                (
                    "3. Results",
                    "Preserving paper_id, page_number, and section_name reduces attribution errors "
                    "by 31 percent in citation audits.",
                ),
            ],
        ),
        (
            "RAGAS: Automated Reference-Free Evaluation of Retrieval Pipelines",
            "Elena Novak",
            "10.48550/ragas-003",
            [
                (
                    "Abstract",
                    "RAGAS evaluates retrieval augmented generation without ground-truth labels.",
                ),
                (
                    "2. Methodology",
                    "Faithfulness extracts atomic claims and checks entailment against retrieved "
                    "context; Context Precision measures signal-to-noise rank quality.",
                ),
                (
                    "3. Results",
                    "RAGAS achieves 0.84 Spearman correlation with human judges on WikiEval.",
                ),
            ],
        ),
        (
            "Scholarly Knowledge Graphs for Multi-Document Gap Analysis",
            "Farhan Ali, Mei Chen",
            "10.1038/kg-004",
            [
                (
                    "Abstract",
                    "Knowledge graphs connect academic papers, authors, algorithms, and datasets.",
                ),
                (
                    "2. Methodology",
                    "Entities are stored in Neo4j as Paper, Author, Algorithm, and Dataset nodes, "
                    "and Cypher multi-hop queries detect untested algorithm-dataset pairs.",
                ),
                (
                    "3. Results",
                    "Domain experts rated 78 percent of surfaced research gaps as novel.",
                ),
            ],
        ),
    ]

    paper_ids: dict[str, int] = {}
    for idx, spec in enumerate(corpus_specs, start=1):
        pdf_bytes = _build_pdf(*spec)
        resp = client.post(
            "/api/v1/papers/upload",
            files={"file": (f"corpus_{idx}.pdf", pdf_bytes, "application/pdf")},
            data={"auto_index": "true"},
        )
        assert resp.status_code == 201, resp.text
        paper_ids[spec[0]] = resp.json()["id"]

    # 1. Factual queries (6)
    factual_cases = [
        (
            "What MRR@10 improvement does hybrid retrieval achieve over dense-only search?",
            "Hybrid Dense and Sparse Retrieval for Scientific Question Answering",
            "14.2 percent",
        ),
        (
            "What value of parameter k is used for Reciprocal Rank Fusion?",
            "Hybrid Dense and Sparse Retrieval for Scientific Question Answering",
            "k=60",
        ),
        (
            "What is the maximum character limit and overlap for section-aware chunks?",
            "Section-Aware Chunking and Provenance Preservation in Academic PDFs",
            "1000 characters",
        ),
        (
            "What Spearman correlation does RAGAS achieve on WikiEval?",
            "RAGAS: Automated Reference-Free Evaluation of Retrieval Pipelines",
            "0.84",
        ),
        (
            "What percentage of surfaced research gaps did domain experts rate as novel?",
            "Scholarly Knowledge Graphs for Multi-Document Gap Analysis",
            "78 percent",
        ),
        (
            "How much p95 latency does cross-encoder reranking add on CPU hosts?",
            "Hybrid Dense and Sparse Retrieval for Scientific Question Answering",
            "180 milliseconds",
        ),
    ]

    for query, expected_title, expected_phrase in factual_cases:
        resp = client.post(
            "/api/v1/rag/retrieve",
            json={"query": query, "rerank_top_k": 4},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["vector_hits_count"] >= 1
        assert body["bm25_hits_count"] >= 1
        top_items = body["items"]
        assert any(
            item["paper_title"] == expected_title
            and expected_phrase in " ".join(item["content"].split())
            for item in top_items[:2]
        ), f"Missing expected passage for factual query: {query}"

    # 2. Methodology queries (6)
    methodology_cases = [
        (
            "How are BM25 and Qdrant cosine results combined before reranking?",
            "Hybrid Dense and Sparse Retrieval for Scientific Question Answering",
            "Methodology",
        ),
        (
            "How does PyMuPDF handle two-column layouts and complex tables?",
            "Section-Aware Chunking and Provenance Preservation in Academic PDFs",
            "Methodology",
        ),
        (
            "How does RAGAS compute Faithfulness and Context Precision?",
            "RAGAS: Automated Reference-Free Evaluation of Retrieval Pipelines",
            "Methodology",
        ),
        (
            "What node types are stored in Neo4j for scholarly gap analysis?",
            "Scholarly Knowledge Graphs for Multi-Document Gap Analysis",
            "Methodology",
        ),
        (
            "How does Cypher detect untested algorithm-dataset combinations?",
            "Scholarly Knowledge Graphs for Multi-Document Gap Analysis",
            "Methodology",
        ),
        (
            "How much does provenance metadata reduce citation attribution errors?",
            "Section-Aware Chunking and Provenance Preservation in Academic PDFs",
            "Results",
        ),
    ]

    for query, expected_title, expected_section in methodology_cases:
        resp = client.post(
            "/api/v1/rag/retrieve",
            json={"query": query, "rerank_top_k": 4},
        )
        assert resp.status_code == 200
        items = resp.json()["items"]
        assert any(
            item["paper_title"] == expected_title and item["section_name"] == expected_section
            for item in items[:2]
        ), f"Missing expected section for methodology query: {query}"

    # 3. Multi-paper synthesis queries (5)
    multi_paper_queries = [
        "Compare Reciprocal Rank Fusion in hybrid search with section-aware PDF chunking.",
        "How do citation provenance in chunking and RAGAS faithfulness work together?",
        "Relate Neo4j knowledge graph gap detection to BM25 and vector retrieval.",
        "What trade-offs exist between cross-encoder CPU latency and attribution accuracy?",
        "Summarize how PyMuPDF, Qdrant, RAGAS, and Neo4j contribute to research intelligence.",
    ]

    for query in multi_paper_queries:
        resp = client.post(
            "/api/v1/rag/retrieve",
            json={"query": query, "rerank_top_k": 6},
        )
        assert resp.status_code == 200
        items = resp.json()["items"]
        distinct_papers = {item["paper_id"] for item in items}
        assert len(distinct_papers) >= 2, f"Expected multi-paper retrieval for: {query}"

    # 4. Insufficient-evidence queries (5) tested through full /api/v1/rag/query
    insufficient_queries = [
        "What was the closing stock price of NVIDIA in November 2025?",
        "Explain the fermentation temperature curve for artisan sourdough bread.",
        "Which chemotherapy dosage protocol was used in Phase III oncology trials?",
        "What is the peak torque of the Mars Perseverance rover suspension motors?",
        "Who scored the winning goal in the 2024 UEFA Champions League final?",
    ]

    monkeypatch.setattr("app.rag.service.get_gemini_client", lambda: _DeterministicGroundedLLM())
    for query in insufficient_queries:
        resp = client.post("/api/v1/rag/query", json={"query": query})
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["insufficient_evidence"] is True, f"Expected insufficient_evidence for: {query}"
        assert data["citations"] == []
        assert "Insufficient evidence" in data["answer"]

    # 5. Grounded multi-paper Q&A + fabricated citation stripping + conversation persistence
    qa_resp = client.post(
        "/api/v1/rag/query",
        json={
            "query": "How do hybrid retrieval and section-aware chunking improve scholarly QA?",
            "paper_ids": [
                paper_ids["Hybrid Dense and Sparse Retrieval for Scientific Question Answering"],
                paper_ids["Section-Aware Chunking and Provenance Preservation in Academic PDFs"],
            ],
        },
    )
    assert qa_resp.status_code == 200, qa_resp.text
    qa_data = qa_resp.json()
    assert qa_data["insufficient_evidence"] is False
    assert "S99" in qa_data["trace"]["unverified_citations_stripped"]
    assert "[S99]" not in qa_data["answer"]
    assert len(qa_data["citations"]) == 2
    for citation in qa_data["citations"]:
        assert citation["paper_title"]
        assert citation["authors"]
        assert citation["page_number"] >= 1
        assert citation["section_name"]
        assert citation["snippet"]
        assert citation["verified"] is True

    # 6. Verify SSE streaming endpoint & conversation history
    with client.stream(
        "POST",
        "/api/v1/rag/query/stream",
        json={
            "query": "What Spearman correlation does RAGAS achieve on WikiEval?",
            "conversation_id": qa_data["conversation_id"],
        },
    ) as stream_resp:
        assert stream_resp.status_code == 200
        raw_sse = "".join(stream_resp.iter_text())
        assert "event: stage" in raw_sse
        assert "event: evidence" in raw_sse
        assert "event: token" in raw_sse
        assert "event: done" in raw_sse

    convo_list = client.get("/api/v1/rag/conversations")
    assert convo_list.status_code == 200
    assert len(convo_list.json()) >= 1

    convo_detail = client.get(f"/api/v1/rag/conversations/{qa_data['conversation_id']}")
    assert convo_detail.status_code == 200
    assert len(convo_detail.json()["messages"]) == 4  # 2 user + 2 assistant turns

    # 7. Verify missing GEMINI_API_KEY fails cleanly with 503 llm_not_configured
    unconfigured_llm = GeminiClient(api_key="", model_name="gemini-3.8-flash")
    monkeypatch.setattr("app.rag.service.get_gemini_client", lambda: unconfigured_llm)
    no_key_resp = client.post(
        "/api/v1/rag/query",
        json={"query": "What MRR@10 improvement does hybrid retrieval achieve?"},
    )
    assert no_key_resp.status_code == 503
    assert no_key_resp.json()["error"]["code"] == "llm_not_configured"


def test_citation_verifier_unit() -> None:
    candidates = [
        FusedCandidate(
            chunk_id="paper_1_p2_c1",
            paper_id=1,
            paper_title="Sample Paper",
            authors="A. Author",
            page_number=2,
            section_name="Methodology",
            content="We fuse BM25 and dense cosine scores using Reciprocal Rank Fusion.",
            rrf_score=0.032,
            rerank_score=0.91,
        )
    ]
    res = verify_and_build_citations(
        "Evidence shows RRF fusion [S1] while [S4] does not exist.",
        candidates,
    )
    assert "[S1]" in res.cleaned_answer
    assert "[S4]" not in res.cleaned_answer
    assert res.unverified_citations_stripped == ["S4"]
    assert len(res.citations) == 1
    assert res.citations[0].paper_id == 1
    assert res.citations[0].page_number == 2

    all_hallucinated = verify_and_build_citations(
        "Unfounded claim [S99].",
        candidates,
    )
    assert all_hallucinated.citations == []
    assert all_hallucinated.unverified_citations_stripped == ["S99"]
    assert all_hallucinated.insufficient_evidence is True
