import re

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.paper import DocumentChunk, Paper, PaperStatus
from app.schemas.evaluation import BenchmarkCaseInput


def _extract_anchor_keywords(text: str, limit: int = 4) -> list[str]:
    stopwords = {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "using",
        "into",
        "across",
        "which",
        "their",
        "where",
        "these",
        "those",
        "have",
        "been",
        "also",
    }
    words = re.findall(r"[A-Za-z0-9\-]{4,}", text)
    unique: list[str] = []
    for word in words:
        lw = word.lower()
        if lw in stopwords or lw in [u.lower() for u in unique]:
            continue
        unique.append(word)
        if len(unique) >= limit:
            break
    return unique


def build_corpus_benchmark_cases(
    db: Session,
    user_id: int,
    max_cases: int = 8,
) -> list[BenchmarkCaseInput]:
    """Generate real benchmark cases directly from ingested corpus sections and chunks."""
    papers = db.scalars(
        select(Paper)
        .where(Paper.user_id == user_id, Paper.status == PaperStatus.PROCESSED.value)
        .order_by(desc(Paper.created_at))
        .limit(10)
    ).all()
    if not papers:
        raise AppError(
            "No processed papers available to generate an evaluation benchmark dataset. "
            "Upload and process at least one PDF first.",
            error_code="no_processed_papers",
        )

    cases: list[BenchmarkCaseInput] = []
    preferred_order = ("Methodology", "Results", "Limitations", "Abstract", "Experiments")

    for paper in papers:
        chunks = db.scalars(
            select(DocumentChunk)
            .where(DocumentChunk.paper_id == paper.id)
            .order_by(DocumentChunk.chunk_index)
        ).all()
        if not chunks:
            continue

        selected_chunks: list[DocumentChunk] = []
        for sec in preferred_order:
            match = next((c for c in chunks if c.section_name == sec), None)
            if match is not None:
                selected_chunks.append(match)
            if len(selected_chunks) >= 2:
                break
        if not selected_chunks:
            selected_chunks = chunks[:1]

        for chunk in selected_chunks:
            keywords = _extract_anchor_keywords(chunk.content, limit=4)
            snippet = " ".join(chunk.content.split())[:260]
            question = (
                f"In '{paper.title}', what does the {chunk.section_name} section state "
                f"regarding {', '.join(keywords[:3]) or 'its core approach'}?"
            )
            cases.append(
                BenchmarkCaseInput(
                    case_id=f"auto_{paper.id}_{chunk.page_number}_{len(cases) + 1}",
                    question=question,
                    ground_truth_answer=snippet,
                    expected_paper_id=paper.id,
                    expected_paper_title=paper.title,
                    expected_pages=[chunk.page_number],
                    expected_section=chunk.section_name,
                    expected_keywords=keywords,
                )
            )
            if len(cases) >= max_cases:
                return cases

    return cases
