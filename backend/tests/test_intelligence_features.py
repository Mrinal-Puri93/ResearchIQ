import re
from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient

from app.embeddings.embedder import BGEEmbedder
from app.embeddings.qdrant_store import QdrantVectorStore
from app.rag.gemini_client import GeminiClient
from app.retrieval.reranker import BGEReranker
from app.schemas.intelligence import (
    _LLMClaimsExtractionPayload,
    _LLMContradictionFinding,
    _LLMContradictionPayload,
    _LLMExtractedClaimItem,
    _LLMReproducibilityItem,
    _LLMReproducibilityPayload,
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


class _IntelligenceTestLLM:
    model_name = "gemini-test-intelligence"
    is_configured = True

    def generate_structured(self, system_instruction: str, user_prompt: str, response_schema):
        paper_ids = [int(pid) for pid in re.findall(r"Paper ID (\d+):", user_prompt)]
        source_nums = [int(s) for s in re.findall(r"\[S(\d+)\]", user_prompt)]
        first_tag = f"S{source_nums[0]}" if source_nums else "S1"

        if response_schema is _LLMClaimsExtractionPayload:
            p1 = paper_ids[0]
            p2 = paper_ids[-1]
            return _LLMClaimsExtractionPayload(
                claims=[
                    _LLMExtractedClaimItem(
                        paper_id=p1,
                        claim_text="Hybrid BM25 and BGE fusion yields MRR@10 of 0.89 on BEIR.",
                        claim_type="empirical",
                        support_status="supported",
                        confidence_score=0.92,
                        rationale="Reported directly in methodology/results passage.",
                        source_tags=[first_tag],
                    ),
                    _LLMExtractedClaimItem(
                        paper_id=p2,
                        claim_text="Cross-encoder reranking generalizes to low-resource languages without tuning.",
                        claim_type="theoretical",
                        support_status="uncertain",
                        confidence_score=0.45,
                        rationale="Only mentioned qualitatively as future exploration.",
                        source_tags=[f"S{source_nums[-1]}" if source_nums else first_tag],
                    ),
                    _LLMExtractedClaimItem(
                        paper_id=p1,
                        claim_text="Quantum speedups eliminate all GPU memory bottlenecks.",
                        claim_type="empirical",
                        support_status="supported",
                        confidence_score=0.99,
                        rationale="LLM hallucinated non-existent source tag S999.",
                        source_tags=["S999"],
                    ),
                ]
            )

        if response_schema is _LLMContradictionPayload:
            p1 = paper_ids[0]
            p2 = paper_ids[-1]
            return _LLMContradictionPayload(
                summary="One genuine methodological conflict and one dataset-explained difference detected.",
                findings=[
                    _LLMContradictionFinding(
                        topic="Reranker Latency on CPU",
                        finding_type="true_contradiction",
                        paper_a_id=p1,
                        paper_a_claim="Cross-encoder adds minimal <20ms latency per query.",
                        paper_a_conditions="BEIR dataset, top-10, CPU inference",
                        paper_b_id=p2,
                        paper_b_claim="Cross-encoder causes severe >250ms bottleneck per query.",
                        paper_b_conditions="BEIR dataset, top-10, CPU inference",
                        experimental_conditions_match=True,
                        explanation="Both evaluate identical top-10 CPU BEIR conditions with opposing timings.",
                        source_tags=[first_tag],
                    ),
                    _LLMContradictionFinding(
                        topic="Multilingual Retrieval Drop",
                        finding_type="true_contradiction",
                        paper_a_id=p1,
                        paper_a_claim="MRR@10 stays above 0.88.",
                        paper_a_conditions="English-only BEIR corpus",
                        paper_b_id=p2,
                        paper_b_claim="MRR@10 drops to 0.54.",
                        paper_b_conditions="Multilingual non-English corpus",
                        experimental_conditions_match=False,
                        explanation="Paper A tested English while Paper B tested multilingual queries.",
                        source_tags=[f"S{source_nums[-1]}" if source_nums else first_tag],
                    ),
                ],
            )

        if response_schema is _LLMReproducibilityPayload:
            p1 = paper_ids[0]
            p2 = paper_ids[-1]
            return _LLMReproducibilityPayload(
                reports=[
                    _LLMReproducibilityItem(
                        paper_id=p1,
                        datasets=["BEIR", "WikiEval"],
                        model_configs=["BAAI/bge-base-en-v1.5", "BGE-Reranker"],
                        hyperparameters=["top_k=5", "batch_size=16", "temperature=0.1"],
                        metrics=["MRR@10", "Recall@5"],
                        experimental_settings=["CPU inference", "80/20 split"],
                        missing_details=["Random seed not fixed"],
                        code_available=True,
                        code_reference="https://github.com/example/hybrid-rag",
                        dataset_links_referenced=True,
                        dataset_reference="https://huggingface.co/datasets/beir",
                        summary="High reproducibility with repository and benchmark configuration.",
                        source_tags=[first_tag],
                    ),
                    _LLMReproducibilityItem(
                        paper_id=p2,
                        datasets=["Custom Corpus"],
                        model_configs=[],
                        hyperparameters=[],
                        metrics=["Accuracy"],
                        experimental_settings=[],
                        missing_details=[],
                        code_available=False,
                        code_reference=None,
                        dataset_links_referenced=False,
                        dataset_reference=None,
                        summary="Limited reproducibility details provided.",
                        source_tags=[f"S{source_nums[-1]}" if source_nums else first_tag],
                    ),
                ]
            )

        raise AssertionError(f"Unexpected schema {response_schema}")


def test_claim_and_evidence_explorer_workflow(
    client: TestClient,
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    from app.core.config import get_settings

    get_settings.cache_clear()

    qdrant_client = QdrantClient(path=str(tmp_path / "qdrant_intelligence"))
    vector_store = QdrantVectorStore(
        client=qdrant_client,
        collection_name="test_intelligence_collection",
        enable_payload_indexes=False,
    )
    embedder = BGEEmbedder(model_name="BAAI/bge-base-en-v1.5", device="cpu", batch_size=8)
    reranker = BGEReranker(model_name="BAAI/bge-reranker-base", device="cpu")

    monkeypatch.setattr("app.embeddings.service.get_embedder", lambda: embedder)
    monkeypatch.setattr("app.embeddings.service.get_qdrant_store", lambda: vector_store)
    monkeypatch.setattr("app.retrieval.service.get_embedder", lambda: embedder)
    monkeypatch.setattr("app.retrieval.service.get_qdrant_store", lambda: vector_store)
    monkeypatch.setattr("app.retrieval.service.get_reranker", lambda: reranker)
    monkeypatch.setattr(
        "app.services.intelligence_service.get_gemini_client",
        lambda: _IntelligenceTestLLM(),
    )

    specs = [
        (
            "Hybrid Retrieval for Scholarly QA",
            "Alice Zhang",
            2023,
            [
                ("Abstract", "We propose hybrid BM25 and BGE dense vector retrieval."),
                ("3. Results", "Evaluated on BEIR achieving MRR@10 of 0.89 with batch size 16."),
            ],
        ),
        (
            "Multilingual RAG Challenges",
            "Elena Novak",
            2024,
            [
                ("Abstract", "Studies multilingual retrieval drift in scientific corpora."),
                ("4. Limitations", "Low-resource generalization remains an untested hypothesis."),
            ],
        ),
    ]

    paper_ids: list[int] = []
    for idx, spec in enumerate(specs, start=1):
        resp = client.post(
            "/api/v1/papers/upload",
            files={"file": (f"claim_paper_{idx}.pdf", _make_pdf(*spec), "application/pdf")},
            data={"auto_index": "true"},
        )
        assert resp.status_code == 201, resp.text
        paper_ids.append(resp.json()["id"])

    # Force empty fallback retrieval ONLY for quantum hallucination check
    from app.retrieval.service import HybridRetrievalService

    orig_retrieve = HybridRetrievalService.retrieve

    def _filtered_retrieve(self, **kwargs):
        if "Quantum speedups" in str(kwargs.get("retrieval_query", "")):
            res = orig_retrieve(self, **kwargs)
            res.items = []
            return res
        return orig_retrieve(self, **kwargs)

    monkeypatch.setattr(HybridRetrievalService, "retrieve", _filtered_retrieve)

    extract_resp = client.post(
        "/api/v1/intelligence/claims/extract",
        json={"paper_ids": paper_ids, "focus_query": "retrieval benchmarks and generalization"},
    )
    assert extract_resp.status_code == 200, extract_resp.text
    payload = extract_resp.json()
    assert payload["summary"]["total"] == 3
    assert payload["summary"]["supported"] == 1
    assert payload["summary"]["uncertain"] == 1
    assert payload["summary"]["unsupported"] == 1

    # Verify supported claim links cleanly to paper & page with evidence
    supported_claim = next(c for c in payload["claims"] if c["support_status"] == "supported")
    assert supported_claim["paper_id"] == paper_ids[0]
    assert supported_claim["page_number"] >= 1
    assert len(supported_claim["evidence_passages"]) >= 1

    # Verify ungrounded claim was strictly downgraded to unsupported
    unsupported_claim = next(c for c in payload["claims"] if c["support_status"] == "unsupported")
    assert unsupported_claim["confidence_score"] <= 0.25
    assert unsupported_claim["evidence_passages"] == []

    # Verify GET filter endpoints
    list_supported = client.get("/api/v1/intelligence/claims?support_status=supported")
    assert list_supported.status_code == 200
    assert len(list_supported.json()["claims"]) == 1

    # Missing GEMINI_API_KEY check
    monkeypatch.setattr(
        "app.services.intelligence_service.get_gemini_client",
        lambda: GeminiClient(api_key="", model_name="gemini-3.8-flash"),
    )
    no_key = client.post("/api/v1/intelligence/claims/extract", json={"paper_ids": paper_ids})
    assert no_key.status_code == 503


def test_contradiction_detection_condition_guardrail(
    client: TestClient,
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads_c"))
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    from app.core.config import get_settings

    get_settings.cache_clear()

    qdrant_client = QdrantClient(path=str(tmp_path / "qdrant_contradictions"))
    vector_store = QdrantVectorStore(
        client=qdrant_client,
        collection_name="test_contradictions_collection",
        enable_payload_indexes=False,
    )
    embedder = BGEEmbedder(model_name="BAAI/bge-base-en-v1.5", device="cpu", batch_size=8)
    reranker = BGEReranker(model_name="BAAI/bge-reranker-base", device="cpu")

    monkeypatch.setattr("app.embeddings.service.get_embedder", lambda: embedder)
    monkeypatch.setattr("app.embeddings.service.get_qdrant_store", lambda: vector_store)
    monkeypatch.setattr("app.retrieval.service.get_embedder", lambda: embedder)
    monkeypatch.setattr("app.retrieval.service.get_qdrant_store", lambda: vector_store)
    monkeypatch.setattr("app.retrieval.service.get_reranker", lambda: reranker)
    monkeypatch.setattr(
        "app.services.intelligence_service.get_gemini_client",
        lambda: _IntelligenceTestLLM(),
    )

    specs = [
        (
            "CPU Reranking Benchmark A",
            "Alice Zhang",
            2024,
            [("3. Results", "BEIR top-10 CPU latency was measured at 18ms.")],
        ),
        (
            "CPU Reranking Benchmark B",
            "Carlos Mendez",
            2024,
            [("3. Results", "BEIR top-10 CPU latency reached 260ms; multilingual recall 0.54.")],
        ),
    ]
    paper_ids: list[int] = []
    for idx, spec in enumerate(specs, start=1):
        resp = client.post(
            "/api/v1/papers/upload",
            files={"file": (f"contra_{idx}.pdf", _make_pdf(*spec), "application/pdf")},
            data={"auto_index": "true"},
        )
        assert resp.status_code == 201
        paper_ids.append(resp.json()["id"])

    analyze_resp = client.post(
        "/api/v1/intelligence/contradictions/analyze",
        json={"paper_ids": paper_ids, "focus_topic": "CPU latency vs multilingual recall"},
    )
    assert analyze_resp.status_code == 200, analyze_resp.text
    data = analyze_resp.json()
    assert data["true_contradictions_count"] == 1
    assert data["conditional_differences_count"] == 1
    assert len(data["findings"]) == 2

    # Second finding had experimental_conditions_match=False so guardrail must downgrade true_contradiction
    guarded = next(f for f in data["findings"] if f["topic"] == "Multilingual Retrieval Drop")
    assert guarded["is_true_contradiction"] is False
    assert guarded["finding_type"] == "dataset_or_setting_variance"
    assert len(guarded["citations"]) >= 1

    history_resp = client.get("/api/v1/intelligence/contradictions")
    assert history_resp.status_code == 200
    assert len(history_resp.json()) >= 1


def test_research_timeline_with_knowledge_graph(
    client: TestClient,
    tmp_path: Path,
    monkeypatch,
) -> None:
    from app.knowledge_graph.store import LocalNetworkXGraphStore
    from app.schemas.graph import (
        _LLMEntityLink,
        _LLMGraphExtractionPayload,
        _LLMPaperRelation,
    )

    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads_tl"))
    from app.core.config import get_settings

    get_settings.cache_clear()

    local_graph_store = LocalNetworkXGraphStore(storage_path=tmp_path / "timeline_graph.json")
    monkeypatch.setattr("app.knowledge_graph.service.get_graph_store", lambda: local_graph_store)

    class _GraphTimelineLLM:
        model_name = "gemini-test-graph"
        is_configured = True

        def generate_structured(self, system_instruction, user_prompt, response_schema):
            assert response_schema is _LLMGraphExtractionPayload
            if "Title: Dense Passage Foundation" in user_prompt:
                return _LLMGraphExtractionPayload(
                    authors=["Alice Zhang"],
                    algorithms=[_LLMEntityLink(name="DPR")],
                    datasets=[_LLMEntityLink(name="Natural Questions")],
                    topics=[_LLMEntityLink(name="Dense Retrieval")],
                    methodologies=[_LLMEntityLink(name="Bi-Encoder")],
                    limitations=[_LLMEntityLink(name="Weak exact match")],
                    related_papers=[],
                )
            return _LLMGraphExtractionPayload(
                authors=["Elena Novak"],
                algorithms=[_LLMEntityLink(name="BM25"), _LLMEntityLink(name="BGE-Reranker")],
                datasets=[_LLMEntityLink(name="BEIR")],
                topics=[_LLMEntityLink(name="Hybrid RAG"), _LLMEntityLink(name="Dense Retrieval")],
                methodologies=[_LLMEntityLink(name="Cross-Encoder Reranking")],
                limitations=[_LLMEntityLink(name="CPU latency")],
                related_papers=[
                    _LLMPaperRelation(
                        target_title="Dense Passage Foundation",
                        relation_type="EXTENDS",
                        reason="Adds BM25 fusion and BGE reranking.",
                    )
                ],
            )

    monkeypatch.setattr(
        "app.knowledge_graph.service.get_gemini_client",
        lambda: _GraphTimelineLLM(),
    )

    p1 = client.post(
        "/api/v1/papers/upload",
        files={
            "file": (
                "tl_2022.pdf",
                _make_pdf(
                    "Dense Passage Foundation",
                    "Alice Zhang",
                    2022,
                    [("Abstract", "Foundational bi-encoder retrieval baseline from 2022.")],
                ),
                "application/pdf",
            )
        },
        data={"auto_index": "false"},
    )
    assert p1.status_code == 201
    p1_id = p1.json()["id"]

    p2 = client.post(
        "/api/v1/papers/upload",
        files={
            "file": (
                "tl_2025.pdf",
                _make_pdf(
                    "Hybrid RAG Reranking 2025",
                    "Elena Novak",
                    2025,
                    [("Abstract", "Builds on Dense Passage Foundation using BEIR benchmarks.")],
                ),
                "application/pdf",
            )
        },
        data={"auto_index": "false"},
    )
    assert p2.status_code == 201
    p2_id = p2.json()["id"]

    assert client.post(f"/api/v1/graph/extract/{p1_id}").status_code == 200
    assert client.post(f"/api/v1/graph/extract/{p2_id}").status_code == 200

    tl_resp = client.get("/api/v1/intelligence/timeline")
    assert tl_resp.status_code == 200, tl_resp.text
    tl = tl_resp.json()
    assert tl["total_papers"] == 2
    assert tl["min_year"] == 2022
    assert tl["max_year"] == 2025
    assert len(tl["year_groups"]) == 2
    assert [g["label"] for g in tl["year_groups"]] == ["2022", "2025"]
    assert any(t["topic"] == "Hybrid RAG" and t["trend"] == "emerging" for t in tl["emerging_topics"])
    assert any(p["is_landmark"] and p["graph_degree"] > 0 for p in tl["key_papers"])

    filtered_resp = client.get("/api/v1/intelligence/timeline?topic=Hybrid%20RAG")
    assert filtered_resp.status_code == 200
    assert filtered_resp.json()["total_papers"] == 1


def test_reproducibility_analyzer_workflow(
    client: TestClient,
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads_repro"))
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    from app.core.config import get_settings

    get_settings.cache_clear()

    qdrant_client = QdrantClient(path=str(tmp_path / "qdrant_repro"))
    vector_store = QdrantVectorStore(
        client=qdrant_client,
        collection_name="test_repro_collection",
        enable_payload_indexes=False,
    )
    embedder = BGEEmbedder(model_name="BAAI/bge-base-en-v1.5", device="cpu", batch_size=8)
    reranker = BGEReranker(model_name="BAAI/bge-reranker-base", device="cpu")

    monkeypatch.setattr("app.embeddings.service.get_embedder", lambda: embedder)
    monkeypatch.setattr("app.embeddings.service.get_qdrant_store", lambda: vector_store)
    monkeypatch.setattr("app.retrieval.service.get_embedder", lambda: embedder)
    monkeypatch.setattr("app.retrieval.service.get_qdrant_store", lambda: vector_store)
    monkeypatch.setattr("app.retrieval.service.get_reranker", lambda: reranker)
    monkeypatch.setattr(
        "app.services.intelligence_service.get_gemini_client",
        lambda: _IntelligenceTestLLM(),
    )

    specs = [
        (
            "Reproducible Hybrid RAG Setup",
            "Alice Zhang",
            2024,
            [
                (
                    "3. Experiments",
                    "Uses BGE-base, top_k=5, batch_size=16, MRR@10 on BEIR. Code: https://github.com/example/hybrid-rag",
                )
            ],
        ),
        (
            "Minimal Experimental Report",
            "Bob Patel",
            2024,
            [("3. Experiments", "Evaluated accuracy on custom corpus.")],
        ),
    ]
    paper_ids: list[int] = []
    for idx, spec in enumerate(specs, start=1):
        resp = client.post(
            "/api/v1/papers/upload",
            files={"file": (f"repro_{idx}.pdf", _make_pdf(*spec), "application/pdf")},
            data={"auto_index": "true"},
        )
        assert resp.status_code == 201
        paper_ids.append(resp.json()["id"])

    analyze_resp = client.post(
        "/api/v1/intelligence/reproducibility/analyze",
        json={"paper_ids": paper_ids},
    )
    assert analyze_resp.status_code == 200, analyze_resp.text
    reports = analyze_resp.json()
    assert len(reports) == 2

    high_rep = next(r for r in reports if r["paper_id"] == paper_ids[0])
    assert high_rep["reproducibility_score"] == 100.0
    assert high_rep["reproducibility_level"] == "high"
    assert high_rep["code_available"] is True
    assert high_rep["dataset_links_referenced"] is True
    assert len(high_rep["citations"]) >= 1

    low_rep = next(r for r in reports if r["paper_id"] == paper_ids[1])
    assert low_rep["reproducibility_score"] == 35.0
    assert low_rep["reproducibility_level"] == "low"
    assert any("Hyperparameters" in m for m in low_rep["missing_details"])
    assert any("Source code" in m for m in low_rep["missing_details"])

    list_resp = client.get(f"/api/v1/intelligence/reproducibility?paper_id={paper_ids[0]}")
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1
