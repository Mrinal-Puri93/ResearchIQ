from dataclasses import dataclass

from app.embeddings.qdrant_store import VectorSearchHit
from app.retrieval.bm25_retriever import BM25Hit


@dataclass
class FusedCandidate:
    """Candidate chunk merged from dense vector search and BM25 lexical search."""

    chunk_id: str
    paper_id: int
    paper_title: str
    authors: str | None
    page_number: int
    section_name: str
    content: str
    vector_score: float | None = None
    bm25_score: float | None = None
    rrf_score: float = 0.0
    rerank_score: float | None = None


def reciprocal_rank_fusion(
    vector_hits: list[VectorSearchHit],
    bm25_hits: list[BM25Hit],
    authors_by_paper_id: dict[int, str | None] | None = None,
    rrf_k: int = 60,
    top_k: int = 15,
) -> list[FusedCandidate]:
    """Merge ranked vector and BM25 results using Reciprocal Rank Fusion (RRF)."""
    authors_map = authors_by_paper_id or {}
    merged: dict[str, FusedCandidate] = {}

    for rank, hit in enumerate(vector_hits, start=1):
        rrf_contrib = 1.0 / (rrf_k + rank)
        existing = merged.get(hit.chunk_id)
        if existing is None:
            merged[hit.chunk_id] = FusedCandidate(
                chunk_id=hit.chunk_id,
                paper_id=hit.paper_id,
                paper_title=hit.paper_title,
                authors=authors_map.get(hit.paper_id),
                page_number=hit.page_number,
                section_name=hit.section_name,
                content=hit.content,
                vector_score=hit.score,
                rrf_score=rrf_contrib,
            )
        else:
            existing.vector_score = hit.score
            existing.rrf_score += rrf_contrib

    for rank, hit in enumerate(bm25_hits, start=1):
        rrf_contrib = 1.0 / (rrf_k + rank)
        existing = merged.get(hit.chunk_id)
        if existing is None:
            merged[hit.chunk_id] = FusedCandidate(
                chunk_id=hit.chunk_id,
                paper_id=hit.paper_id,
                paper_title=hit.paper_title,
                authors=hit.authors or authors_map.get(hit.paper_id),
                page_number=hit.page_number,
                section_name=hit.section_name,
                content=hit.content,
                bm25_score=hit.score,
                rrf_score=rrf_contrib,
            )
        else:
            existing.bm25_score = hit.score
            existing.rrf_score += rrf_contrib
            if existing.authors is None and hit.authors:
                existing.authors = hit.authors

    ranked = sorted(merged.values(), key=lambda item: item.rrf_score, reverse=True)
    return ranked[:top_k]
