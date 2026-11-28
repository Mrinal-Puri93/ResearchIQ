import re

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError, NotFoundError
from app.models.paper import DocumentChunk, Paper, PaperStatus
from app.rag.citation_verifier import _make_snippet
from app.retrieval.service import HybridRetrievalService
from app.schemas.rag import CitationItem, RetrievedEvidenceItem

SOURCE_NUM_PATTERN = re.compile(r"S(\d+)", re.IGNORECASE)


class ResearchToolkit:
    """Reusable retrieval and citation-grounding tools shared across all LangGraph agents."""

    def __init__(
        self,
        db: Session,
        retrieval_service: HybridRetrievalService | None = None,
    ) -> None:
        self.db = db
        self.retrieval_service = retrieval_service or HybridRetrievalService(db=db)

    def resolve_papers(
        self,
        user_id: int,
        paper_ids: list[int] | None,
        min_papers: int = 2,
        max_papers: int = 10,
    ) -> list[Paper]:
        """Load and validate user-owned processed papers within the required range."""
        if paper_ids:
            unique_ids = list(dict.fromkeys(paper_ids))
            rows = self.db.scalars(
                select(Paper).where(Paper.user_id == user_id, Paper.id.in_(unique_ids))
            ).all()
            found_map = {p.id: p for p in rows}
            missing = [pid for pid in unique_ids if pid not in found_map]
            if missing:
                raise NotFoundError(f"Papers not found: {missing}")
            papers = [found_map[pid] for pid in unique_ids]
        else:
            papers = self.db.scalars(
                select(Paper)
                .where(Paper.user_id == user_id, Paper.status == PaperStatus.PROCESSED.value)
                .order_by(desc(Paper.created_at))
                .limit(max_papers)
            ).all()

        if len(papers) < min_papers:
            raise AppError(
                f"At least {min_papers} processed research papers are required for this workflow "
                f"(found {len(papers)}).",
                error_code="insufficient_papers",
            )
        if len(papers) > max_papers:
            raise AppError(
                f"At most {max_papers} papers can be analyzed in a single run "
                f"(received {len(papers)}).",
                error_code="too_many_papers",
            )
        return papers

    def retrieve_per_paper_evidence(
        self,
        papers: list[Paper],
        user_id: int,
        query: str,
        preferred_sections: tuple[str, ...] = (),
        top_k_per_paper: int = 4,
    ) -> list[RetrievedEvidenceItem]:
        """Gather hybrid-retrieved evidence per paper, backed up by section chunks in DB."""
        collected: list[RetrievedEvidenceItem] = []
        seen_chunk_ids: set[str] = set()

        for paper in papers:
            result = self.retrieval_service.retrieve(
                retrieval_query=query,
                rerank_query=query,
                user_id=user_id,
                paper_ids=[paper.id],
                rerank_top_k=top_k_per_paper,
                use_reranker=True,
            )
            paper_items: list[RetrievedEvidenceItem] = []
            for item in result.items:
                if item.chunk_id not in seen_chunk_ids:
                    seen_chunk_ids.add(item.chunk_id)
                    paper_items.append(
                        RetrievedEvidenceItem(
                            chunk_id=item.chunk_id,
                            paper_id=item.paper_id,
                            paper_title=item.paper_title,
                            authors=item.authors or paper.authors,
                            page_number=item.page_number,
                            section_name=item.section_name,
                            content=item.content,
                            vector_score=item.vector_score,
                            bm25_score=item.bm25_score,
                            rrf_score=item.rrf_score,
                            rerank_score=item.rerank_score,
                        )
                    )

            # Ensure target sections (e.g. Limitations, Methodology) are represented if present
            if preferred_sections:
                section_rows = self.db.scalars(
                    select(DocumentChunk)
                    .where(
                        DocumentChunk.paper_id == paper.id,
                        DocumentChunk.section_name.in_(preferred_sections),
                    )
                    .order_by(DocumentChunk.chunk_index)
                    .limit(top_k_per_paper)
                ).all()
                for row in section_rows:
                    if row.chunk_id in seen_chunk_ids:
                        continue
                    seen_chunk_ids.add(row.chunk_id)
                    paper_items.append(
                        RetrievedEvidenceItem(
                            chunk_id=row.chunk_id,
                            paper_id=paper.id,
                            paper_title=paper.title,
                            authors=paper.authors,
                            page_number=row.page_number,
                            section_name=row.section_name,
                            content=row.content,
                            vector_score=None,
                            bm25_score=None,
                            rrf_score=0.0,
                            rerank_score=None,
                        )
                    )

            collected.extend(paper_items[: max(top_k_per_paper, 5)])

        return collected

    @staticmethod
    def build_numbered_context(
        papers: list[Paper],
        evidence: list[RetrievedEvidenceItem],
    ) -> tuple[str, dict[int, RetrievedEvidenceItem]]:
        """Format paper metadata and numbered [S#] passages for structured agent synthesis."""
        paper_lines = [
            f"- Paper ID {p.id}: '{p.title}' | Authors: {p.authors or 'Unknown'} | "
            f"Year: {p.publication_year or 'N/A'}"
            for p in papers
        ]
        source_map: dict[int, RetrievedEvidenceItem] = {}
        passage_blocks: list[str] = []

        for idx, item in enumerate(evidence, start=1):
            source_map[idx] = item
            passage_blocks.append(
                f"[S{idx}] Paper ID: {item.paper_id} | Title: {item.paper_title} | "
                f"Page: {item.page_number} | Section: {item.section_name} | "
                f"Chunk: {item.chunk_id}\n{item.content}"
            )

        context = (
            "Selected Research Papers:\n"
            + "\n".join(paper_lines)
            + "\n\nRetrieved Evidence Passages:\n"
            + "\n\n---\n\n".join(passage_blocks)
        )
        return context, source_map

    @staticmethod
    def resolve_source_tags(
        source_tags: list[str],
        source_map: dict[int, RetrievedEvidenceItem],
    ) -> list[CitationItem]:
        """Resolve [S#] tags emitted by structured LLM output into verified CitationItems."""
        citations: list[CitationItem] = []
        seen_keys: set[tuple[int, str]] = set()
        for tag in source_tags:
            for num_str in SOURCE_NUM_PATTERN.findall(str(tag)):
                num = int(num_str)
                item = source_map.get(num)
                if item is None:
                    continue
                key = (num, item.chunk_id)
                if key in seen_keys:
                    continue
                seen_keys.add(key)
                citations.append(
                    CitationItem(
                        source_label=f"S{num}",
                        paper_id=item.paper_id,
                        paper_title=item.paper_title,
                        authors=item.authors,
                        page_number=item.page_number,
                        section_name=item.section_name,
                        chunk_id=item.chunk_id,
                        snippet=_make_snippet(item.content),
                        rerank_score=item.rerank_score,
                        verified=True,
                    )
                )
        return citations

    @staticmethod
    def deduplicate_citations(citations: list[CitationItem]) -> list[CitationItem]:
        seen: set[tuple[str, str]] = set()
        unique: list[CitationItem] = []
        for cit in citations:
            key = (cit.source_label, cit.chunk_id)
            if key not in seen:
                seen.add(key)
                unique.append(cit)
        return unique
