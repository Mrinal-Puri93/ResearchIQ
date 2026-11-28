from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams

from app.embeddings.embedder import BGEEmbedder
from app.embeddings.qdrant_store import QdrantVectorStore


def _make_pdf(
    title: str,
    authors: str,
    doi: str,
    sections: list[tuple[str, str]],
) -> bytes:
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


def test_real_bge_embeddings_and_qdrant_lifecycle(
    client: TestClient,
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Verify real BAAI/bge-base-en-v1.5 embeddings, Qdrant storage, search, dedup, and delete."""
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    from app.core.config import get_settings

    get_settings.cache_clear()

    qdrant_dir = tmp_path / "qdrant_db"
    qdrant_client = QdrantClient(path=str(qdrant_dir))
    vector_store = QdrantVectorStore(
        client=qdrant_client,
        collection_name="test_researchiq",
        enable_payload_indexes=False,
    )
    embedder = BGEEmbedder(model_name="BAAI/bge-base-en-v1.5", device="cpu", batch_size=8)

    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    monkeypatch.setattr("app.embeddings.service.get_embedder", lambda: embedder)
    monkeypatch.setattr("app.embeddings.service.get_qdrant_store", lambda: vector_store)

    pdf_rag = _make_pdf(
        title="Dense and Sparse Hybrid Retrieval in Scientific QA",
        authors="Jane Doe, John Smith",
        doi="10.1000/test-rag-001",
        sections=[
            (
                "Abstract",
                "We evaluate BGE dense embeddings combined with BM25 lexical matching.",
            ),
            (
                "2. Methodology",
                "Chunks preserve section headers and page numbers via Reciprocal Rank Fusion.",
            ),
            (
                "3. Results",
                "Hybrid retrieval boosts citation recall by 18 percent on biomedical papers.",
            ),
        ],
    )
    pdf_graph = _make_pdf(
        title="Knowledge Graphs for Climate Science Literature",
        authors="Maria Silva",
        doi="10.1000/test-kg-002",
        sections=[
            (
                "Abstract",
                "We map climate models, datasets, and regional projections into Neo4j.",
            ),
            (
                "2. Methodology",
                "Graph entities connect ocean temperature datasets with atmospheric simulations.",
            ),
        ],
    )

    # 1. Upload & auto-index Paper 1
    up1 = client.post(
        "/api/v1/papers/upload",
        files={"file": ("rag_paper.pdf", pdf_rag, "application/pdf")},
        data={"auto_index": "true"},
    )
    assert up1.status_code == 201, up1.text
    p1 = up1.json()
    assert p1["embedding_status"] == "indexed"
    assert p1["embedding_model"] == "BAAI/bge-base-en-v1.5"
    assert p1["indexed_chunks_count"] == len(p1["chunks"])
    assert all(c["is_indexed"] is True and c["qdrant_point_id"] for c in p1["chunks"])

    # 2. Upload & auto-index Paper 2
    up2 = client.post(
        "/api/v1/papers/upload",
        files={"file": ("climate_kg.pdf", pdf_graph, "application/pdf")},
        data={"auto_index": "true"},
    )
    assert up2.status_code == 201, up2.text
    p2 = up2.json()
    assert p2["embedding_status"] == "indexed"

    # 3. Verify collection dimension (768 for bge-base-en-v1.5) and total vector count
    status_resp = client.get("/api/v1/embeddings/status")
    assert status_resp.status_code == 200
    overview = status_resp.json()
    assert overview["qdrant_connected"] is True
    assert overview["collection_exists"] is True
    assert overview["vector_dimension"] == 768
    expected_total_points = len(p1["chunks"]) + len(p2["chunks"])
    assert overview["points_count"] == expected_total_points
    assert overview["indexed_papers"] == 2

    # 4. Verify no unnecessary regeneration when force=false
    skip_resp = client.post(f"/api/v1/embeddings/papers/{p1['id']}/index?force=false")
    assert skip_resp.status_code == 200
    skip_data = skip_resp.json()
    assert skip_data["newly_embedded"] == 0
    assert skip_data["skipped_unchanged"] == len(p1["chunks"])

    # 5. Verify force reprocess updates without creating duplicate Qdrant points
    reproc_resp = client.post(f"/api/v1/papers/{p1['id']}/reprocess?force=true")
    assert reproc_resp.status_code == 200
    assert reproc_resp.json()["newly_embedded"] == len(p1["chunks"])
    assert client.get("/api/v1/embeddings/status").json()["points_count"] == expected_total_points

    # 6. Verify similarity search & metadata retrieval
    search_resp = client.post(
        "/api/v1/embeddings/search",
        json={
            "query": "Chunks preserve section headers and page numbers via Reciprocal Rank Fusion",
            "limit": 3,
        },
    )
    assert search_resp.status_code == 200
    hits = search_resp.json()["hits"]
    assert len(hits) >= 1
    top_hit = hits[0]
    assert top_hit["paper_id"] == p1["id"]
    assert top_hit["paper_title"] == "Dense and Sparse Hybrid Retrieval in Scientific QA"
    assert top_hit["section_name"] == "Methodology"
    assert top_hit["page_number"] == 2
    assert "Reciprocal Rank Fusion" in top_hit["content"]
    assert top_hit["score"] > 0.3

    # Filtered search by section_name
    filtered_search = client.post(
        "/api/v1/embeddings/search",
        json={
            "query": "ocean temperature datasets and simulations",
            "section_name": "Methodology",
            "limit": 3,
        },
    )
    assert filtered_search.status_code == 200
    assert all(h["section_name"] == "Methodology" for h in filtered_search.json()["hits"])

    # 7. Verify vector deletion removes points from Qdrant
    del_vec_resp = client.delete(f"/api/v1/embeddings/papers/{p1['id']}")
    assert del_vec_resp.status_code == 204
    after_del = client.get("/api/v1/embeddings/status").json()
    assert after_del["points_count"] == len(p2["chunks"])
    assert after_del["indexed_papers"] == 1

    # 8. Verify dimension mismatch detection and failure status handling
    bad_store = QdrantVectorStore(
        client=qdrant_client,
        collection_name="wrong_dim_collection",
        enable_payload_indexes=False,
    )
    qdrant_client.create_collection(
        collection_name="wrong_dim_collection",
        vectors_config=VectorParams(size=128, distance=Distance.COSINE),
    )
    monkeypatch.setattr("app.embeddings.service.get_qdrant_store", lambda: bad_store)
    mismatch_resp = client.post(f"/api/v1/embeddings/papers/{p1['id']}/index?force=true")
    assert mismatch_resp.status_code == 409
    assert mismatch_resp.json()["error"]["code"] == "dimension_mismatch"

    detail_after_fail = client.get(f"/api/v1/papers/{p1['id']}").json()
    assert detail_after_fail["embedding_status"] == "failed"
    assert "128" in detail_after_fail["embedding_error"]
