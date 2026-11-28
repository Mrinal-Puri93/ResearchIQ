from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient


def _build_academic_pdf(
    title: str,
    authors: str,
    doi: str,
    keywords: str,
    year: int,
    sections: list[tuple[str, str]],
) -> bytes:
    """Create a realistic multi-page academic PDF using PyMuPDF for ingestion tests."""
    doc = pymupdf.open()
    doc.set_metadata(
        {
            "title": title,
            "author": authors,
            "keywords": keywords,
            "creationDate": f"D:{year}0515120000Z",
        }
    )

    page1 = doc.new_page()
    y = 60
    page1.insert_text((50, y), title, fontsize=15)
    y += 28
    page1.insert_text((50, y), authors, fontsize=11)
    y += 20
    page1.insert_text((50, y), f"Published {year} | DOI: {doi}", fontsize=9)
    y += 20
    page1.insert_text((50, y), f"Keywords: {keywords}", fontsize=9)
    y += 28

    for heading, body in sections[:2]:
        page1.insert_text((50, y), heading, fontsize=12)
        y += 18
        rect = pymupdf.Rect(50, y, 545, y + 180)
        page1.insert_textbox(rect, body, fontsize=10)
        y += 190

    # Additional pages for remaining sections
    for heading, body in sections[2:]:
        page = doc.new_page()
        page.insert_text((50, 60), heading, fontsize=12)
        rect = pymupdf.Rect(50, 84, 545, 740)
        page.insert_textbox(rect, body, fontsize=10)

    return doc.tobytes()


def test_ingest_three_distinct_papers_and_verify_provenance(
    client: TestClient,
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    from app.core.config import get_settings

    get_settings.cache_clear()

    paper_specs = [
        (
            "Hybrid Retrieval for Scholarly Question Answering",
            "Alice Zhang, Bob Patel",
            "10.1145/3539618.3591001",
            "Hybrid Search, BM25, BGE Embeddings",
            2023,
            [
                (
                    "Abstract",
                    "We study hybrid dense and sparse retrieval for academic literature QA.",
                ),
                (
                    "1. Introduction",
                    "Scientific PDFs need exact term matching alongside semantic search.",
                ),
                (
                    "2. Methodology",
                    "We combine BM25 lexical scoring with BGE dense embeddings using RRF.",
                ),
                (
                    "3. Results",
                    "Hybrid retrieval improves MRR@10 by 14.2 percent across multi-hop queries.",
                ),
                (
                    "4. Limitations",
                    "Cross-encoder reranking increases p95 latency on long tables.",
                ),
                (
                    "References",
                    "[1] Lewis et al., Retrieval-Augmented Generation for NLP, 2020.\n"
                    "[2] Xiao et al., C-Pack General Chinese Embeddings, 2023.",
                ),
            ],
        ),
        (
            "Section-Aware Chunking in Multi-Column Academic Manuscripts",
            "Carlos Mendez, Dana Kim",
            "10.18653/v1/2024.acl-long.412",
            "PDF Chunking, Layout Analysis, Provenance",
            2024,
            [
                (
                    "Abstract",
                    "Fixed-window chunking mixes unrelated sections and breaks provenance.",
                ),
                (
                    "1. Introduction",
                    "Preserving section headers and page bounds reduces hallucinations.",
                ),
                (
                    "2. Related Work",
                    "Prior pipelines used naive splits without tracking page numbers.",
                ),
                (
                    "3. Experiments",
                    "We evaluate section-aware chunking on 500 peer-reviewed CS papers.",
                ),
                (
                    "4. Conclusion",
                    "Section-aware chunking improves precision and simplifies comparison.",
                ),
                (
                    "References",
                    "[1] Es et al., RAGAS Automated RAG Evaluation, 2023.",
                ),
            ],
        ),
        (
            "Automated Research Gap Discovery via Knowledge Graphs",
            "Elena Novak, Farhan Ali",
            "10.1038/s41586-024-00987-2",
            "Knowledge Graphs, Neo4j, Gap Analysis",
            2024,
            [
                (
                    "Abstract",
                    "We construct entity graphs linking datasets, methods, and limitations.",
                ),
                (
                    "1. Introduction",
                    "Finding untested method-dataset pairs accelerates hypothesis design.",
                ),
                (
                    "2. Methodology",
                    "Entities are extracted per section and stored in Neo4j.",
                ),
                (
                    "3. Results",
                    "Domain experts rated 78 percent of surfaced gaps as actionable.",
                ),
                (
                    "4. Future Work",
                    "Future work will integrate temporal citation graphs and codebases.",
                ),
                (
                    "References",
                    "[1] Edge et al., From Local to Global: Graph RAG, 2024.",
                ),
            ],
        ),
    ]

    uploaded_ids: list[int] = []
    for idx, spec in enumerate(paper_specs, start=1):
        pdf_bytes = _build_academic_pdf(*spec)
        resp = client.post(
            "/api/v1/papers/upload",
            files={"file": (f"paper_{idx}.pdf", pdf_bytes, "application/pdf")},
            data={"auto_index": "false"},
        )
        assert resp.status_code == 201, resp.text
        data = resp.json()
        uploaded_ids.append(data["id"])

        assert data["title"] == spec[0]
        assert data["authors"] == spec[1]
        assert data["doi"] == spec[2]
        assert data["publication_year"] == spec[4]
        assert len(data["keywords"]) >= 2
        assert len(data["references"]) >= 1
        assert data["status"] == "processed"
        assert data["page_count"] == 5
        assert len(data["sections"]) >= 4
        assert len(data["chunks"]) >= 4
        assert len(data["processing_events"]) == 4

        for chunk in data["chunks"]:
            assert chunk["paper_id"] == data["id"]
            assert chunk["chunk_id"].startswith(f"paper_{data['id']}_p")
            assert isinstance(chunk["page_number"], int) and chunk["page_number"] >= 1
            assert chunk["section_name"]
            assert chunk["content"].strip()

    # List & search persistence
    list_resp = client.get("/api/v1/papers")
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 3

    title_search_resp = client.get("/api/v1/papers", params={"search": "Knowledge Graphs"})
    assert title_search_resp.status_code == 200
    assert len(title_search_resp.json()) == 1

    # PDF streaming preview endpoint
    pdf_resp = client.get(f"/api/v1/papers/{uploaded_ids[0]}/pdf")
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"].startswith("application/pdf")
    assert pdf_resp.content.startswith(b"%PDF-")

    # Chunks filter endpoint
    chunks_resp = client.get(
        f"/api/v1/papers/{uploaded_ids[0]}/chunks",
        params={"section_name": "Methodology"},
    )
    assert chunks_resp.status_code == 200
    assert chunks_resp.json()["total_chunks"] >= 1
    assert all(item["section_name"] == "Methodology" for item in chunks_resp.json()["items"])

    # Duplicate detection by exact file hash
    dup_resp = client.post(
        "/api/v1/papers/upload",
        files={"file": ("paper_1_copy.pdf", pdf_resp.content, "application/pdf")},
    )
    assert dup_resp.status_code == 409
    assert dup_resp.json()["error"]["details"]["duplicate_reason"] == "file_hash"

    # Duplicate detection by metadata/DOI when PDF bytes differ
    modified_pdf_bytes = _build_academic_pdf(
        paper_specs[0][0],
        paper_specs[0][1],
        paper_specs[0][2],
        paper_specs[0][3],
        paper_specs[0][4],
        paper_specs[0][5] + [("Appendix", "Extra appendix note so bytes differ.")],
    )
    dup_meta_resp = client.post(
        "/api/v1/papers/upload",
        files={"file": ("paper_1_reprint.pdf", modified_pdf_bytes, "application/pdf")},
    )
    assert dup_meta_resp.status_code == 409
    assert dup_meta_resp.json()["error"]["details"]["duplicate_reason"] == "doi"

    # Invalid file rejection
    bad_resp = client.post(
        "/api/v1/papers/upload",
        files={"file": ("notes.txt", b"not a pdf", "text/plain")},
    )
    assert bad_resp.status_code == 400
    assert bad_resp.json()["error"]["code"] == "invalid_file_type"

    bad_pdf_header = client.post(
        "/api/v1/papers/upload",
        files={"file": ("fake.pdf", b"not actually pdf bytes", "application/pdf")},
    )
    assert bad_pdf_header.status_code == 400
    assert bad_pdf_header.json()["error"]["code"] == "invalid_pdf"

    # Dashboard summary reflects 3 real processed papers
    dash_resp = client.get("/api/v1/dashboard/summary")
    assert dash_resp.status_code == 200
    dash = dash_resp.json()
    assert dash["total_papers"] == 3
    assert dash["processed_papers"] == 3
    assert len(dash["recent_uploads"]) == 3

    # Delete endpoint removes paper cleanly
    del_resp = client.delete(f"/api/v1/papers/{uploaded_ids[2]}")
    assert del_resp.status_code == 204
    assert client.get(f"/api/v1/papers/{uploaded_ids[2]}").status_code == 404
