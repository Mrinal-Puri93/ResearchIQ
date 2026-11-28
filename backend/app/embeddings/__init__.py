"""BGE embedding generation and Qdrant vector storage services (Phase 3)."""

from app.embeddings.embedder import BGEEmbedder, get_embedder
from app.embeddings.qdrant_store import (
    QdrantConnectionManager,
    QdrantVectorStore,
    get_qdrant_manager,
    get_qdrant_store,
)
from app.embeddings.service import EmbeddingIndexingService

__all__ = [
    "BGEEmbedder",
    "EmbeddingIndexingService",
    "QdrantConnectionManager",
    "QdrantVectorStore",
    "get_embedder",
    "get_qdrant_manager",
    "get_qdrant_store",
]
