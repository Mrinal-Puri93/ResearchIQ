from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient


def _make_pdf(title: str, authors: str, pages: int = 4) -> bytes:
    doc = pymupdf.open()
    doc.set_metadata({"title": title, "author": authors, "creationDate": "D:20240601000000Z"})
    for idx in range(pages):
        page = doc.new_page()
        y = 55
        if idx == 0:
            page.insert_text((50, y), title, fontsize=14)
            y += 24
        page.insert_text((50, y), f"Section {idx + 1}", fontsize=12)
        page.insert_textbox(
            pymupdf.Rect(50, y + 20, 545, 760),
            f"Detailed research methodology and findings on page {idx + 1}.",
            fontsize=10,
        )
    return doc.tobytes()


def test_personal_research_workspace_crud(
    client: TestClient,
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads_ws"))
    from app.core.config import get_settings

    get_settings.cache_clear()

    upload_resp = client.post(
        "/api/v1/papers/upload",
        files={
            "file": (
                "ws_paper.pdf",
                _make_pdf("Workspace Study Paper", "Alice Zhang", pages=4),
                "application/pdf",
            )
        },
        data={"auto_index": "false"},
    )
    assert upload_resp.status_code == 201, upload_resp.text
    paper_id = upload_resp.json()["id"]

    # 1. Collections create + add paper + list + remove paper + delete collection
    col_resp = client.post(
        "/api/v1/workspace/collections",
        json={"name": "RAG Core", "description": "Foundational RAG papers", "color": "violet"},
    )
    assert col_resp.status_code == 201, col_resp.text
    col_id = col_resp.json()["id"]

    add_resp = client.post(
        f"/api/v1/workspace/collections/{col_id}/papers",
        json={"paper_id": paper_id},
    )
    assert add_resp.status_code == 200
    assert paper_id in add_resp.json()["paper_ids"]

    # 2. Bookmarks (whole paper + passage + dedup)
    bm_paper = client.post(
        "/api/v1/workspace/bookmarks",
        json={"paper_id": paper_id, "bookmark_type": "paper", "label": "Must cite"},
    )
    assert bm_paper.status_code == 201
    bm_paper_dup = client.post(
        "/api/v1/workspace/bookmarks",
        json={"paper_id": paper_id, "bookmark_type": "paper", "label": "Must cite"},
    )
    assert bm_paper_dup.json()["id"] == bm_paper.json()["id"]

    bm_passage = client.post(
        "/api/v1/workspace/bookmarks",
        json={
            "paper_id": paper_id,
            "bookmark_type": "passage",
            "page_number": 2,
            "section_name": "Section 2",
            "passage_text": "Detailed research methodology on page 2.",
        },
    )
    assert bm_passage.status_code == 201
    assert bm_passage.json()["page_number"] == 2

    # 3. Notes create + patch + delete
    note_resp = client.post(
        "/api/v1/workspace/notes",
        json={
            "paper_id": paper_id,
            "page_number": 2,
            "title": "Section 2 critique",
            "content": "Check sample size assumptions.",
        },
    )
    assert note_resp.status_code == 201
    note_id = note_resp.json()["id"]

    patch_resp = client.patch(
        f"/api/v1/workspace/notes/{note_id}",
        json={"content": "Updated critique: verified sample size."},
    )
    assert patch_resp.status_code == 200
    assert "Updated critique" in patch_resp.json()["content"]

    # 4. Reading progress upsert (reading -> completed)
    prog_resp = client.put(
        f"/api/v1/workspace/reading-progress/{paper_id}",
        json={"status": "reading", "current_page": 2},
    )
    assert prog_resp.status_code == 200
    assert prog_resp.json()["progress_percent"] == 50

    done_resp = client.put(
        f"/api/v1/workspace/reading-progress/{paper_id}",
        json={"status": "completed", "current_page": 2},
    )
    assert done_resp.status_code == 200
    assert done_resp.json()["progress_percent"] == 100
    assert done_resp.json()["current_page"] == 4

    # 5. Overview endpoint
    overview = client.get("/api/v1/workspace/overview")
    assert overview.status_code == 200
    ov = overview.json()
    assert len(ov["collections"]) == 1
    assert len(ov["bookmarks"]) == 2
    assert len(ov["notes"]) == 1
    assert len(ov["reading_progress"]) == 1

    # 6. Cleanup mutations
    assert client.delete(f"/api/v1/workspace/bookmarks/{bm_passage.json()['id']}").status_code == 204
    assert client.delete(f"/api/v1/workspace/notes/{note_id}").status_code == 204
    assert client.delete(f"/api/v1/workspace/collections/{col_id}/papers/{paper_id}").status_code == 200
    assert client.delete(f"/api/v1/workspace/collections/{col_id}").status_code == 204
