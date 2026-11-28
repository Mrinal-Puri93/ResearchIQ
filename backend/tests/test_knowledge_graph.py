from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient

from app.embeddings.embedder import BGEEmbedder
from app.embeddings.qdrant_store import QdrantVectorStore
from app.knowledge_graph.extractor import canonicalize_entity_key, validate_extracted_graph
from app.knowledge_graph.store import LocalNetworkXGraphStore, Neo4jGraphStore
from app.models.paper import Paper
from app.retrieval.reranker import BGEReranker
from app.schemas.graph import (
    _LLMEntityLink,
    _LLMGraphExtractionPayload,
    _LLMPaperRelation,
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


class _GraphTestLLM:
    model_name = "gemini-test-graph"
    is_configured = True

    def generate_structured(self, system_instruction: str, user_prompt: str, response_schema):
        if "Title: Graph Hybrid Retrieval" in user_prompt:
            return _LLMGraphExtractionPayload(
                authors=["Alice Zhang"],
                algorithms=[
                    _LLMEntityLink(name="BM25"),
                    _LLMEntityLink(name="bm25"),  # duplicate variant to test dedup
                    _LLMEntityLink(name="Reciprocal Rank Fusion"),
                ],
                datasets=[
                    _LLMEntityLink(name="BEIR"),
                    _LLMEntityLink(name="N/A"),  # generic stopword filtered out
                ],
                topics=[_LLMEntityLink(name="Hybrid Retrieval")],
                methodologies=[_LLMEntityLink(name="Dense-Sparse Fusion")],
                limitations=[_LLMEntityLink(name="CPU reranker latency")],
                related_papers=[],
            )

        return _LLMGraphExtractionPayload(
            authors=["Bob Patel"],
            algorithms=[
                _LLMEntityLink(name="BM25"),  # shared with paper 1
                _LLMEntityLink(name="BGE Reranker"),
            ],
            datasets=[_LLMEntityLink(name="BEIR")],  # shared with paper 1
            topics=[_LLMEntityLink(name="Hybrid Retrieval")],
            methodologies=[_LLMEntityLink(name="Cross-Encoder Reranking")],
            limitations=[_LLMEntityLink(name="Table formatting loss")],
            related_papers=[
                _LLMPaperRelation(
                    target_title="Graph Hybrid Retrieval with BM25",
                    relation_type="EXTENDS",
                    reason="Adds cross-encoder reranking over BM25+dense fusion.",
                )
            ],
        )

    def generate_text(self, system_instruction: str, user_prompt: str) -> str:
        assert "Knowledge Graph Relationship Context:" in user_prompt
        return (
            "### Evidence\n"
            "Both papers use BM25 and evaluate on the BEIR benchmark [S1]. "
            "Paper 2 extends Paper 1 with cross-encoder reranking [S2].\n\n"
            "### Interpretation & Synthesis\n"
            "Graph links and retrieved passages confirm shared algorithm and dataset usage [S1]."
        )


def test_entity_validation_and_dedup_unit() -> None:
    p1 = Paper(
        id=1,
        user_id=1,
        title="Graph Hybrid Retrieval with BM25",
        authors="Alice Zhang",
        file_name="p1.pdf",
        file_path="/tmp/p1.pdf",
        file_hash="a" * 64,
        file_size_bytes=100,
    )
    p2 = Paper(
        id=2,
        user_id=1,
        title="Cross-Encoder Reranking Over BEIR",
        authors="Bob Patel",
        file_name="p2.pdf",
        file_path="/tmp/p2.pdf",
        file_hash="b" * 64,
        file_size_bytes=100,
        references=["[1] Alice Zhang, Graph Hybrid Retrieval with BM25, 2023."],
    )
    payload = _LLMGraphExtractionPayload(
        authors=["Bob Patel"],
        algorithms=[_LLMEntityLink(name="BM25"), _LLMEntityLink(name="bm25")],
        datasets=[_LLMEntityLink(name="unknown"), _LLMEntityLink(name="BEIR")],
        related_papers=[
            _LLMPaperRelation(target_title="Nonexistent Hallucinated Paper", relation_type="CITES")
        ],
    )
    validated = validate_extracted_graph(p2, payload, [p1, p2])
    alg_names = [n.name for n in validated.entity_nodes if n.label == "Algorithm"]
    ds_names = [n.name for n in validated.entity_nodes if n.label == "Dataset"]
    assert len(alg_names) == 1
    assert ds_names == ["BEIR"]
    assert validated.linked_paper_ids == [1]
    assert canonicalize_entity_key("Algorithm", "BGE-Base") == "algorithm:bge base"


def test_knowledge_graph_creation_dedup_explore_and_graph_rag(
    client: TestClient,
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    from app.core.config import get_settings

    get_settings.cache_clear()

    qdrant_client = QdrantClient(path=str(tmp_path / "qdrant_kg"))
    vector_store = QdrantVectorStore(
        client=qdrant_client,
        collection_name="test_kg_collection",
        enable_payload_indexes=False,
    )
    embedder = BGEEmbedder(model_name="BAAI/bge-base-en-v1.5", device="cpu", batch_size=8)
    reranker = BGEReranker(model_name="BAAI/bge-reranker-base", device="cpu")
    graph_store = LocalNetworkXGraphStore(storage_path=tmp_path / "knowledge_graph.json")

    monkeypatch.setattr("app.embeddings.service.get_embedder", lambda: embedder)
    monkeypatch.setattr("app.embeddings.service.get_qdrant_store", lambda: vector_store)
    monkeypatch.setattr("app.retrieval.service.get_embedder", lambda: embedder)
    monkeypatch.setattr("app.retrieval.service.get_qdrant_store", lambda: vector_store)
    monkeypatch.setattr("app.retrieval.service.get_reranker", lambda: reranker)
    monkeypatch.setattr("app.knowledge_graph.service.get_graph_store", lambda: graph_store)
    monkeypatch.setattr("app.knowledge_graph.service.get_gemini_client", lambda: _GraphTestLLM())
    monkeypatch.setattr("app.knowledge_graph.graph_rag.get_gemini_client", lambda: _GraphTestLLM())

    pdf1 = _make_pdf(
        "Graph Hybrid Retrieval with BM25",
        "Alice Zhang",
        2023,
        [
            ("Abstract", "Combines BM25 lexical search with dense vectors on BEIR."),
            ("2. Methodology", "Uses Reciprocal Rank Fusion over BEIR benchmark queries."),
        ],
    )
    pdf2 = _make_pdf(
        "Cross-Encoder Reranking Over BEIR",
        "Bob Patel",
        2024,
        [
            ("Abstract", "Extends BM25 hybrid retrieval using BGE Reranker on BEIR."),
            ("2. Methodology", "Applies cross-encoder reranking to top BEIR candidates."),
        ],
    )

    r1 = client.post(
        "/api/v1/papers/upload",
        files={"file": ("kg_1.pdf", pdf1, "application/pdf")},
        data={"auto_index": "true"},
    )
    r2 = client.post(
        "/api/v1/papers/upload",
        files={"file": ("kg_2.pdf", pdf2, "application/pdf")},
        data={"auto_index": "true"},
    )
    assert r1.status_code == 201 and r2.status_code == 201
    p1_id = r1.json()["id"]
    p2_id = r2.json()["id"]

    # Extract all papers into Knowledge Graph
    ext_resp = client.post("/api/v1/graph/extract-all")
    assert ext_resp.status_code == 200, ext_resp.text
    assert len(ext_resp.json()) == 2
    assert p1_id in ext_resp.json()[1]["linked_paper_ids"]

    # Check status & deduplication (BM25 and BEIR should each exist as 1 shared node)
    status_resp = client.get("/api/v1/graph/status")
    assert status_resp.status_code == 200
    status_data = status_resp.json()
    assert status_data["connected"] is True
    assert status_data["node_counts_by_label"]["Paper"] == 2
    assert status_data["node_counts_by_label"]["Dataset"] == 1  # single deduplicated BEIR node

    # Explore graph & filter by Algorithm
    view_resp = client.get("/api/v1/graph/explore", params={"label": "Algorithm"})
    assert view_resp.status_code == 200
    view_data = view_resp.json()
    bm25_nodes = [n for n in view_data["nodes"] if n["name"] == "BM25"]
    assert len(bm25_nodes) == 1

    # Click Algorithm node -> discover both connected papers
    node_detail = client.get(f"/api/v1/graph/node/{bm25_nodes[0]['node_id']}")
    assert node_detail.status_code == 200
    connected_pids = {cp["paper_id"] for cp in node_detail.json()["connected_papers"]}
    assert connected_pids == {p1_id, p2_id}

    # Shared Datasets discovery
    shared_ds = client.get("/api/v1/graph/shared", params={"label": "Dataset"})
    assert shared_ds.status_code == 200
    assert len(shared_ds.json()) == 1
    assert shared_ds.json()[0]["name"] == "BEIR"
    assert set(shared_ds.json()[0]["paper_ids"]) == {p1_id, p2_id}

    # Graph RAG workflow combining graph paths + vector/BM25 retrieval
    rag_resp = client.post(
        "/api/v1/graph/rag",
        json={"query": "Which papers use BM25 on the BEIR dataset and extend prior work?"},
    )
    assert rag_resp.status_code == 200, rag_resp.text
    rag_data = rag_resp.json()
    assert rag_data["insufficient_evidence"] is False
    assert len(rag_data["matched_entities"]) >= 1
    assert len(rag_data["graph_paths"]) >= 1
    assert set(rag_data["graph_discovered_paper_ids"]) >= {p1_id, p2_id}
    assert len(rag_data["citations"]) >= 1

    # Paper deletion cleans up graph node & orphaned edges
    del_resp = client.delete(f"/api/v1/papers/{p2_id}")
    assert del_resp.status_code == 204
    after_del = client.get("/api/v1/graph/status").json()
    assert after_del["node_counts_by_label"]["Paper"] == 1


def test_neo4j_store_unreachable_reports_cleanly() -> None:
    store = Neo4jGraphStore(uri="bolt://127.0.0.1:7699", user="neo4j", password="invalid")
    status = store.get_status(user_id=1)
    assert status.connected is False
    assert status.error is not None


def test_multi_tenant_graph_isolation_and_relevance_gate(tmp_path: Path) -> None:
    store = LocalNetworkXGraphStore(storage_path=tmp_path / "tenant_kg.json")
    p_u1 = Paper(
        id=101,
        user_id=1,
        title="User 1 Paper",
        file_name="u1.pdf",
        file_path="/tmp/u1.pdf",
        file_hash="1" * 64,
        file_size_bytes=100,
    )
    p_u2 = Paper(
        id=102,
        user_id=2,
        title="User 2 Paper",
        file_name="u2.pdf",
        file_path="/tmp/u2.pdf",
        file_hash="2" * 64,
        file_size_bytes=100,
    )
    payload = _LLMGraphExtractionPayload(algorithms=[_LLMEntityLink(name="BM25")])
    g1 = validate_extracted_graph(p_u1, payload, [p_u1])
    g2 = validate_extracted_graph(p_u2, payload, [p_u2])

    assert g1.entity_nodes[0].node_id != g2.entity_nodes[0].node_id
    store.upsert_paper_graph(g1)
    store.upsert_paper_graph(g2)

    u1_view = store.get_graph_view(user_id=1)
    u2_view = store.get_graph_view(user_id=2)
    assert {n.node_id for n in u1_view.nodes}.isdisjoint({n.node_id for n in u2_view.nodes})
    assert store.get_node_detail(user_id=2, node_id=g1.entity_nodes[0].node_id) is None
    assert store.get_node_detail(user_id=2, node_id=g1.paper_node.node_id) is None

    # Verify GraphRAGService enforces RERANK_MIN_SCORE when no graph entities match
    from app.knowledge_graph.graph_rag import GraphRAGService
    from app.retrieval.fusion import FusedCandidate
    from app.retrieval.service import HybridRetrievalResult
    from app.schemas.graph import GraphRAGRequest

    class _WeakRetrieval:
        def retrieve(self, **_kwargs):
            return HybridRetrievalResult(
                items=[
                    FusedCandidate(
                        chunk_id="weak-1",
                        paper_id=101,
                        paper_title="User 1 Paper",
                        authors=None,
                        page_number=1,
                        section_name="Abstract",
                        content="Unrelated academic text.",
                        rrf_score=0.01,
                        rerank_score=0.001,
                    )
                ],
                vector_hits_count=1,
                bm25_hits_count=0,
                fused_candidates_count=1,
            )

    class _ForbidLLM:
        model_name = "forbid"
        is_configured = False

        def generate_text(self, *_args, **_kwargs):
            raise AssertionError("LLM must not be invoked when Graph RAG evidence is below gate")

    class _StubGraphService:
        def search_graph(self, **_kwargs):
            return [], [], []

    svc = GraphRAGService(
        db=None,  # type: ignore[arg-type]
        graph_service=_StubGraphService(),  # type: ignore[arg-type]
        retrieval_service=_WeakRetrieval(),  # type: ignore[arg-type]
        llm_client=_ForbidLLM(),  # type: ignore[arg-type]
    )
    gate_resp = svc.query(
        GraphRAGRequest(query="What was NVIDIA stock price in November 2025?"),
        user_id=1,
    )
    assert gate_resp.insufficient_evidence is True
    assert gate_resp.citations == []
