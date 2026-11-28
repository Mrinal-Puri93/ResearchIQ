import re
from dataclasses import dataclass

from rank_bm25 import BM25Okapi
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.paper import DocumentChunk, Paper

TOKEN_PATTERN = re.compile(r"[a-z0-9]+(?:[-_.][a-z0-9]+)*")


@dataclass(frozen=True)
class BM25CorpusRow:
    """In-memory chunk row loaded for BM25 lexical scoring."""

    chunk_id: str
    paper_id: int
    paper_title: str
    authors: str | None
    page_number: int
    section_name: str
    content: str


@dataclass(frozen=True)
class BM25Hit:
    """Ranked BM25 lexical match."""

    score: float
    paper_id: int
    chunk_id: str
    page_number: int
    section_name: str
    paper_title: str
    authors: str | None
    content: str


def tokenize_academic_text(text: str) -> list[str]:
    """Tokenize academic text preserving model names, metrics, and hyphenated terms."""
    return TOKEN_PATTERN.findall(text.lower())


class BM25Retriever:
    """Lexical keyword retriever powered by BM25Okapi over persisted chunks."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def load_corpus(
        self,
        user_id: int,
        paper_ids: list[int] | None = None,
        section_name: str | None = None,
    ) -> list[BM25CorpusRow]:
        """Load scoped chunk rows from the database before concurrent scoring."""
        stmt = (
            select(
                DocumentChunk.chunk_id,
                DocumentChunk.paper_id,
                Paper.title,
                Paper.authors,
                DocumentChunk.page_number,
                DocumentChunk.section_name,
                DocumentChunk.content,
            )
            .join(Paper, DocumentChunk.paper_id == Paper.id)
            .where(Paper.user_id == user_id)
        )
        if paper_ids:
            stmt = stmt.where(DocumentChunk.paper_id.in_(paper_ids))
        if section_name and section_name.strip():
            stmt = stmt.where(DocumentChunk.section_name == section_name.strip())

        rows = self.db.execute(stmt).all()
        return [
            BM25CorpusRow(
                chunk_id=row.chunk_id,
                paper_id=row.paper_id,
                paper_title=row.title,
                authors=row.authors,
                page_number=row.page_number,
                section_name=row.section_name,
                content=row.content,
            )
            for row in rows
        ]

    @staticmethod
    def score_corpus(
        query: str,
        corpus_rows: list[BM25CorpusRow],
        top_k: int = 12,
    ) -> list[BM25Hit]:
        """Rank loaded corpus rows against query tokens using BM25Okapi."""
        if not corpus_rows or not query.strip():
            return []

        query_tokens = tokenize_academic_text(query)
        if not query_tokens:
            return []

        tokenized_docs = [
            tokenize_academic_text(f"{row.paper_title} {row.section_name} {row.content}")
            for row in corpus_rows
        ]
        bm25 = BM25Okapi(tokenized_docs)
        scores = bm25.get_scores(query_tokens)

        ranked_indices = sorted(
            range(len(corpus_rows)),
            key=lambda idx: float(scores[idx]),
            reverse=True,
        )

        hits: list[BM25Hit] = []
        for idx in ranked_indices:
            score = float(scores[idx])
            if score <= 0.0:
                break
            row = corpus_rows[idx]
            hits.append(
                BM25Hit(
                    score=score,
                    paper_id=row.paper_id,
                    chunk_id=row.chunk_id,
                    page_number=row.page_number,
                    section_name=row.section_name,
                    paper_title=row.paper_title,
                    authors=row.authors,
                    content=row.content,
                )
            )
            if len(hits) >= top_k:
                break
        return hits

    def search(
        self,
        query: str,
        user_id: int,
        paper_ids: list[int] | None = None,
        section_name: str | None = None,
        top_k: int = 12,
    ) -> list[BM25Hit]:
        corpus = self.load_corpus(
            user_id=user_id,
            paper_ids=paper_ids,
            section_name=section_name,
        )
        return self.score_corpus(query=query, corpus_rows=corpus, top_k=top_k)
