import hashlib

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import NotFoundError
from app.core.logging import get_logger
from app.embeddings.embedder import BGEEmbedder, get_embedder
from app.embeddings.qdrant_store import (
    QdrantVectorStore,
    VectorChunkRecord,
    VectorSearchHit,
    get_qdrant_store,
)
from app.models.paper import (
    DocumentChunk,
    EmbeddingStatus,
    Paper,
    PaperProcessingStatus,
)
from app.schemas.embeddings import (
    EmbeddingIndexResponse,
    EmbeddingStatusOverviewResponse,
)

logger = get_logger(__name__)


def compute_chunk_content_hash(content: str) -> str:
    """Compute SHA-256 hash of chunk text to avoid redundant re-embedding."""
    return hashlib.sha256(content.strip().encode("utf-8")).hexdigest()


class EmbeddingIndexingService:
    """Coordinates batch BGE embedding generation, Qdrant storage, and search."""

    def __init__(
        self,
        db: Session,
        embedder: BGEEmbedder | None = None,
        vector_store: QdrantVectorStore | None = None,
    ) -> None:
        self.db = db
        self.embedder = embedder or get_embedder()
        self.vector_store = vector_store or get_qdrant_store()

    def _record_stage(
        self,
        paper_id: int,
        status: str,
        progress_percent: int,
        message: str,
    ) -> None:
        self.db.add(
            PaperProcessingStatus(
                paper_id=paper_id,
                stage="embedding",
                status=status,
                progress_percent=progress_percent,
                message=message,
            )
        )

    def index_paper(
        self,
        paper_id: int,
        user_id: int | None = None,
        force_reprocess: bool = False,
    ) -> EmbeddingIndexResponse:
        """Generate and store Qdrant embeddings for unindexed or modified paper chunks."""
        stmt = select(Paper).where(Paper.id == paper_id)
        if user_id is not None:
            stmt = stmt.where(Paper.user_id == user_id)
        paper = self.db.scalar(stmt)
        if paper is None:
            raise NotFoundError(f"Paper {paper_id} not found")

        chunks = self.db.scalars(
            select(DocumentChunk)
            .where(DocumentChunk.paper_id == paper.id)
            .order_by(DocumentChunk.chunk_index)
        ).all()

        if not chunks:
            paper.embedding_status = EmbeddingStatus.INDEXED.value
            paper.embedding_model = self.embedder.model_name
            paper.indexed_chunks_count = 0
            paper.embedding_error = None
            self.db.commit()
            return EmbeddingIndexResponse(
                paper_id=paper.id,
                embedding_status=paper.embedding_status,
                embedding_model=self.embedder.model_name,
                total_chunks=0,
                newly_embedded=0,
                skipped_unchanged=0,
                indexed_chunks_count=0,
            )

        if force_reprocess:
            self.vector_store.delete_paper_vectors(paper.id)
            for chunk in chunks:
                chunk.is_indexed = False

        # Identify only chunks that genuinely need embedding
        pending_chunks: list[DocumentChunk] = []
        skipped_unchanged = 0
        for chunk in chunks:
            current_hash = compute_chunk_content_hash(chunk.content)
            if not chunk.content_hash:
                chunk.content_hash = current_hash

            already_indexed = (
                not force_reprocess
                and chunk.is_indexed
                and chunk.qdrant_point_id is not None
                and chunk.embedding_model == self.embedder.model_name
                and chunk.content_hash == current_hash
            )
            if already_indexed:
                skipped_unchanged += 1
            else:
                chunk.content_hash = current_hash
                pending_chunks.append(chunk)

        if not pending_chunks:
            paper.embedding_status = EmbeddingStatus.INDEXED.value
            paper.embedding_model = self.embedder.model_name
            paper.indexed_chunks_count = len(chunks)
            paper.embedding_error = None
            self.db.commit()
            return EmbeddingIndexResponse(
                paper_id=paper.id,
                embedding_status=paper.embedding_status,
                embedding_model=self.embedder.model_name,
                total_chunks=len(chunks),
                newly_embedded=0,
                skipped_unchanged=skipped_unchanged,
                indexed_chunks_count=len(chunks),
            )

        paper.embedding_status = EmbeddingStatus.INDEXING.value
        paper.embedding_error = None
        self.db.flush()

        try:
            vector_dim = self.embedder.dimension
            self.vector_store.ensure_collection(vector_size=vector_dim)

            batch_size = self.embedder.batch_size
            newly_embedded = 0
            for start in range(0, len(pending_chunks), batch_size):
                batch_chunks = pending_chunks[start : start + batch_size]
                texts = [c.content for c in batch_chunks]
                vectors = self.embedder.embed_texts(texts, is_query=False)
                records = [
                    VectorChunkRecord(
                        paper_id=paper.id,
                        chunk_id=c.chunk_id,
                        page_number=c.page_number,
                        section_name=c.section_name,
                        paper_title=paper.title,
                        content=c.content,
                        user_id=paper.user_id,
                        chunk_index=c.chunk_index,
                        embedding_model=self.embedder.model_name,
                    )
                    for c in batch_chunks
                ]
                self.vector_store.upsert_chunks(records, vectors, batch_size=batch_size)
                for chunk in batch_chunks:
                    chunk.qdrant_point_id = self.vector_store.deterministic_point_id(
                        chunk.chunk_id
                    )
                    chunk.embedding_model = self.embedder.model_name
                    chunk.is_indexed = True
                newly_embedded += len(batch_chunks)

            indexed_total = sum(1 for c in chunks if c.is_indexed)
            paper.embedding_status = EmbeddingStatus.INDEXED.value
            paper.embedding_model = self.embedder.model_name
            paper.indexed_chunks_count = indexed_total
            paper.embedding_error = None
            self._record_stage(
                paper.id,
                status="completed",
                progress_percent=100,
                message=(
                    f"Indexed {newly_embedded} chunks in Qdrant "
                    f"({skipped_unchanged} unchanged skipped) using {self.embedder.model_name}."
                ),
            )
            self.db.commit()
            logger.info(
                "paper_embeddings_indexed",
                paper_id=paper.id,
                newly_embedded=newly_embedded,
                skipped_unchanged=skipped_unchanged,
                model=self.embedder.model_name,
            )
            return EmbeddingIndexResponse(
                paper_id=paper.id,
                embedding_status=paper.embedding_status,
                embedding_model=self.embedder.model_name,
                total_chunks=len(chunks),
                newly_embedded=newly_embedded,
                skipped_unchanged=skipped_unchanged,
                indexed_chunks_count=indexed_total,
            )
        except Exception as exc:
            self.db.rollback()
            paper_row = self.db.scalar(select(Paper).where(Paper.id == paper_id))
            if paper_row is not None:
                paper_row.embedding_status = EmbeddingStatus.FAILED.value
                paper_row.embedding_error = str(exc)
                self._record_stage(
                    paper_row.id,
                    status="failed",
                    progress_percent=0,
                    message=f"Embedding indexing failed: {exc}",
                )
                self.db.commit()
            logger.warning("paper_embedding_failed", paper_id=paper_id, error=str(exc))
            raise

    def delete_paper_vectors(self, paper_id: int, user_id: int | None = None) -> None:
        """Delete Qdrant vectors for a paper and mark its DB chunks unindexed."""
        stmt = select(Paper).where(Paper.id == paper_id)
        if user_id is not None:
            stmt = stmt.where(Paper.user_id == user_id)
        paper = self.db.scalar(stmt)
        if paper is None:
            raise NotFoundError(f"Paper {paper_id} not found")

        self.vector_store.delete_paper_vectors(paper.id)
        chunks = self.db.scalars(
            select(DocumentChunk).where(DocumentChunk.paper_id == paper.id)
        ).all()
        for chunk in chunks:
            chunk.is_indexed = False
            chunk.qdrant_point_id = None
            chunk.embedding_model = None
        paper.embedding_status = EmbeddingStatus.PENDING.value
        paper.indexed_chunks_count = 0
        paper.embedding_error = None
        self.db.commit()

    def semantic_search(
        self,
        query: str,
        user_id: int | None = None,
        paper_ids: list[int] | None = None,
        section_name: str | None = None,
        limit: int = 8,
    ) -> list[VectorSearchHit]:
        """Embed query and retrieve top matching chunks from Qdrant."""
        query_vector = self.embedder.embed_texts([query], is_query=True)[0]
        return self.vector_store.search(
            query_vector=query_vector,
            user_id=user_id,
            paper_ids=paper_ids,
            section_name=section_name,
            limit=limit,
        )

    def get_overview(self, user_id: int) -> EmbeddingStatusOverviewResponse:
        """Return workspace embedding progress and live Qdrant collection status."""
        settings = get_settings()
        qdrant_status = self.vector_store.get_status()

        total_papers = (
            self.db.scalar(select(func.count(Paper.id)).where(Paper.user_id == user_id)) or 0
        )
        indexed_papers = (
            self.db.scalar(
                select(func.count(Paper.id)).where(
                    Paper.user_id == user_id,
                    Paper.embedding_status == EmbeddingStatus.INDEXED.value,
                )
            )
            or 0
        )
        total_chunks = (
            self.db.scalar(
                select(func.count(DocumentChunk.id))
                .join(Paper, DocumentChunk.paper_id == Paper.id)
                .where(Paper.user_id == user_id)
            )
            or 0
        )
        indexed_chunks = (
            self.db.scalar(
                select(func.count(DocumentChunk.id))
                .join(Paper, DocumentChunk.paper_id == Paper.id)
                .where(Paper.user_id == user_id, DocumentChunk.is_indexed.is_(True))
            )
            or 0
        )

        return EmbeddingStatusOverviewResponse(
            embedding_model=self.embedder.model_name,
            qdrant_mode=settings.QDRANT_MODE,
            qdrant_collection=self.vector_store.collection_name,
            qdrant_connected=qdrant_status.connected,
            collection_exists=qdrant_status.collection_exists,
            vector_dimension=qdrant_status.vector_dimension,
            points_count=qdrant_status.points_count,
            total_papers=total_papers,
            indexed_papers=indexed_papers,
            total_chunks=total_chunks,
            indexed_chunks=indexed_chunks,
            error=qdrant_status.error,
        )
