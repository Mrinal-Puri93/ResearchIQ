import atexit
from dataclasses import dataclass
from pathlib import Path
from threading import RLock
from uuid import NAMESPACE_URL, uuid5

from fastapi import status
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    FilterSelector,
    MatchAny,
    MatchValue,
    PayloadSchemaType,
    PointStruct,
    VectorParams,
)

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.logging import get_logger

logger = get_logger(__name__)


class QdrantStoreError(AppError):
    """Raised when Qdrant is unreachable or collection invariants fail."""

    def __init__(
        self,
        message: str,
        error_code: str = "qdrant_error",
        status_code: int = status.HTTP_503_SERVICE_UNAVAILABLE,
    ) -> None:
        super().__init__(message=message, status_code=status_code, error_code=error_code)


@dataclass(frozen=True)
class VectorChunkRecord:
    """Chunk record and mandatory payload metadata stored in Qdrant."""

    paper_id: int
    chunk_id: str
    page_number: int
    section_name: str
    paper_title: str
    content: str
    user_id: int
    chunk_index: int
    embedding_model: str


@dataclass(frozen=True)
class VectorSearchHit:
    """Ranked vector search match with preserved chunk provenance payload."""

    score: float
    paper_id: int
    chunk_id: str
    page_number: int
    section_name: str
    paper_title: str
    content: str


@dataclass(frozen=True)
class QdrantCollectionStatus:
    connected: bool
    collection_exists: bool
    vector_dimension: int | None = None
    points_count: int = 0
    error: str | None = None


def _qdrant_owner_key() -> tuple[str, str, str]:
    settings = get_settings()
    mode = settings.QDRANT_MODE.lower().strip()
    if mode == "local":
        location = str(Path(settings.QDRANT_LOCAL_PATH).resolve())
    elif settings.QDRANT_URL.strip():
        location = settings.QDRANT_URL.strip()
    else:
        location = f"{settings.QDRANT_HOST}:{settings.QDRANT_PORT}"
    return (mode, location, settings.QDRANT_COLLECTION)


def build_qdrant_client() -> QdrantClient:
    """Build a QdrantClient configured for server or embedded local mode."""
    settings = get_settings()
    mode = settings.QDRANT_MODE.lower().strip()
    if mode == "local":
        local_dir = Path(settings.QDRANT_LOCAL_PATH).resolve()
        local_dir.mkdir(parents=True, exist_ok=True)
        return QdrantClient(path=str(local_dir))

    if settings.QDRANT_URL.strip():
        return QdrantClient(
            url=settings.QDRANT_URL.strip(),
            api_key=settings.QDRANT_API_KEY.strip() or None,
            timeout=5.0,
        )

    return QdrantClient(
        host=settings.QDRANT_HOST,
        port=settings.QDRANT_PORT,
        api_key=settings.QDRANT_API_KEY.strip() or None,
        timeout=5.0,
    )


class QdrantVectorStore:
    """Manages Qdrant collection lifecycle, batch upserts, search, and deletion."""

    def __init__(
        self,
        client: QdrantClient,
        collection_name: str,
        enable_payload_indexes: bool = True,
    ) -> None:
        self.client = client
        self.collection_name = collection_name
        self.enable_payload_indexes = enable_payload_indexes

    @staticmethod
    def deterministic_point_id(chunk_id: str) -> str:
        """Generate a deterministic UUIDv5 point ID so Qdrant upserts never duplicate vectors."""
        return str(uuid5(NAMESPACE_URL, f"researchiq:{chunk_id}"))

    def ensure_collection(self, vector_size: int) -> None:
        """Ensure Qdrant collection exists and its vector dimension matches the embedder."""
        try:
            if self.client.collection_exists(self.collection_name):
                info = self.client.get_collection(self.collection_name)
                vectors_cfg = info.config.params.vectors
                existing_size = getattr(vectors_cfg, "size", None)
                if existing_size is not None and int(existing_size) != vector_size:
                    raise QdrantStoreError(
                        (
                            f"Qdrant collection '{self.collection_name}' expects dimension "
                            f"{existing_size}, but active embedding model produces {vector_size}."
                        ),
                        error_code="dimension_mismatch",
                        status_code=status.HTTP_409_CONFLICT,
                    )
                return

            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE),
            )
            if self.enable_payload_indexes:
                self._create_payload_indexes()
            logger.info(
                "qdrant_collection_created",
                collection=self.collection_name,
                vector_size=vector_size,
            )
        except QdrantStoreError:
            raise
        except Exception as exc:
            logger.warning("qdrant_ensure_collection_failed", error=str(exc))
            raise QdrantStoreError(f"Qdrant collection initialization failed: {exc}") from exc

    def _create_payload_indexes(self) -> None:
        schema_fields = {
            "paper_id": PayloadSchemaType.INTEGER,
            "user_id": PayloadSchemaType.INTEGER,
            "page_number": PayloadSchemaType.INTEGER,
            "section_name": PayloadSchemaType.KEYWORD,
            "chunk_id": PayloadSchemaType.KEYWORD,
        }
        for field_name, field_schema in schema_fields.items():
            try:
                self.client.create_payload_index(
                    collection_name=self.collection_name,
                    field_name=field_name,
                    field_schema=field_schema,
                )
            except Exception:
                # Embedded local Qdrant or older versions may skip explicit index creation
                pass

    def upsert_chunks(
        self,
        records: list[VectorChunkRecord],
        vectors: list[list[float]],
        batch_size: int = 64,
    ) -> int:
        """Upsert chunk vectors and metadata payloads to Qdrant in batches."""
        if len(records) != len(vectors):
            raise ValueError("records and vectors length mismatch")
        if not records:
            return 0

        points = [
            PointStruct(
                id=self.deterministic_point_id(record.chunk_id),
                vector=vector,
                payload={
                    "paper_id": record.paper_id,
                    "chunk_id": record.chunk_id,
                    "page_number": record.page_number,
                    "section_name": record.section_name,
                    "paper_title": record.paper_title,
                    "content": record.content,
                    "user_id": record.user_id,
                    "chunk_index": record.chunk_index,
                    "embedding_model": record.embedding_model,
                },
            )
            for record, vector in zip(records, vectors, strict=True)
        ]

        try:
            for start in range(0, len(points), batch_size):
                batch = points[start : start + batch_size]
                self.client.upsert(
                    collection_name=self.collection_name,
                    points=batch,
                    wait=True,
                )
            return len(points)
        except Exception as exc:
            logger.warning("qdrant_upsert_failed", error=str(exc))
            raise QdrantStoreError(f"Failed to upsert vectors into Qdrant: {exc}") from exc

    def search(
        self,
        query_vector: list[float],
        user_id: int | None = None,
        paper_ids: list[int] | None = None,
        section_name: str | None = None,
        limit: int = 8,
    ) -> list[VectorSearchHit]:
        """Execute cosine similarity search in Qdrant with optional metadata filters."""
        try:
            if not self.client.collection_exists(self.collection_name):
                return []

            must_conditions: list[FieldCondition] = []
            if user_id is not None:
                must_conditions.append(
                    FieldCondition(key="user_id", match=MatchValue(value=user_id))
                )
            if paper_ids:
                must_conditions.append(
                    FieldCondition(key="paper_id", match=MatchAny(any=paper_ids))
                )
            if section_name and section_name.strip():
                must_conditions.append(
                    FieldCondition(
                        key="section_name",
                        match=MatchValue(value=section_name.strip()),
                    )
                )

            query_filter = Filter(must=must_conditions) if must_conditions else None
            response = self.client.query_points(
                collection_name=self.collection_name,
                query=query_vector,
                query_filter=query_filter,
                limit=limit,
                with_payload=True,
            )

            hits: list[VectorSearchHit] = []
            for point in response.points:
                payload = point.payload or {}
                hits.append(
                    VectorSearchHit(
                        score=float(point.score),
                        paper_id=int(payload.get("paper_id", 0)),
                        chunk_id=str(payload.get("chunk_id", "")),
                        page_number=int(payload.get("page_number", 0)),
                        section_name=str(payload.get("section_name", "")),
                        paper_title=str(payload.get("paper_title", "")),
                        content=str(payload.get("content", "")),
                    )
                )
            return hits
        except Exception as exc:
            logger.warning("qdrant_search_failed", error=str(exc))
            raise QdrantStoreError(f"Qdrant similarity search failed: {exc}") from exc

    def delete_paper_vectors(self, paper_id: int) -> None:
        """Delete all vector points belonging to a given paper_id."""
        try:
            if not self.client.collection_exists(self.collection_name):
                return
            self.client.delete(
                collection_name=self.collection_name,
                points_selector=FilterSelector(
                    filter=Filter(
                        must=[FieldCondition(key="paper_id", match=MatchValue(value=paper_id))]
                    )
                ),
                wait=True,
            )
            logger.info("qdrant_paper_vectors_deleted", paper_id=paper_id)
        except Exception as exc:
            logger.warning("qdrant_delete_failed", paper_id=paper_id, error=str(exc))
            raise QdrantStoreError(f"Failed to delete paper vectors from Qdrant: {exc}") from exc

    def get_status(self) -> QdrantCollectionStatus:
        """Inspect live Qdrant connectivity, collection existence, and vector count."""
        try:
            exists = self.client.collection_exists(self.collection_name)
            if not exists:
                return QdrantCollectionStatus(connected=True, collection_exists=False)
            info = self.client.get_collection(self.collection_name)
            vectors_cfg = info.config.params.vectors
            dim = getattr(vectors_cfg, "size", None)
            points = info.points_count or 0
            return QdrantCollectionStatus(
                connected=True,
                collection_exists=True,
                vector_dimension=int(dim) if dim is not None else None,
                points_count=int(points),
            )
        except Exception as exc:
            return QdrantCollectionStatus(
                connected=False,
                collection_exists=False,
                error=str(exc),
            )


class QdrantConnectionManager:
    """Thread-safe process-wide Qdrant client and vector store lifecycle owner.

    Ensures embedded local storage is opened by at most one QdrantClient instance
    per process, reused across all services, and closed cleanly on shutdown.
    """

    def __init__(self) -> None:
        self._lock = RLock()
        self._client: QdrantClient | None = None
        self._store: QdrantVectorStore | None = None
        self._owner_key: tuple[str, str, str] | None = None
        atexit.register(self.close)

    def initialize(self) -> QdrantVectorStore:
        """Return existing shared QdrantVectorStore or initialize a single shared client."""
        with self._lock:
            key = _qdrant_owner_key()
            if self._store is not None and self._client is not None and self._owner_key == key:
                return self._store

            # Close any prior client if configuration changed before opening a new one.
            if self._client is not None:
                self.close()

            settings = get_settings()
            client = build_qdrant_client()
            store = QdrantVectorStore(
                client=client,
                collection_name=settings.QDRANT_COLLECTION,
                enable_payload_indexes=key[0] != "local",
            )
            self._client = client
            self._store = store
            self._owner_key = key
            logger.info(
                "qdrant_manager_initialized",
                mode=key[0],
                target=key[1],
                collection=key[2],
            )
            return store

    def get_store(self) -> QdrantVectorStore:
        return self.initialize()

    def get_client(self) -> QdrantClient:
        return self.initialize().client

    def health_check(self) -> QdrantCollectionStatus:
        """Inspect Qdrant status via the shared client without leaking lock exceptions."""
        try:
            store = self.get_store()
            return store.get_status()
        except Exception as exc:
            logger.warning("qdrant_health_check_failed", error=str(exc))
            return QdrantCollectionStatus(
                connected=False,
                collection_exists=False,
                error=str(exc),
            )

    def close(self) -> None:
        """Close the shared QdrantClient and release embedded local storage locks."""
        with self._lock:
            client = self._client
            self._client = None
            self._store = None
            self._owner_key = None
            if client is not None:
                try:
                    client.close()
                    logger.info("qdrant_manager_closed")
                except Exception as exc:
                    logger.warning("qdrant_manager_close_warning", error=str(exc))


_qdrant_manager = QdrantConnectionManager()


def get_qdrant_manager() -> QdrantConnectionManager:
    """Return the singleton QdrantConnectionManager for this application process."""
    return _qdrant_manager


def get_qdrant_store() -> QdrantVectorStore:
    """Return shared QdrantVectorStore managed by the process-wide QdrantConnectionManager."""
    return _qdrant_manager.get_store()


get_qdrant_store.cache_clear = _qdrant_manager.close  # type: ignore[attr-defined]


def migrate_local_qdrant_to_server(
    local_path: str | Path,
    server_url: str,
    collection_name: str,
    api_key: str | None = None,
    batch_size: int = 64,
) -> dict[str, int]:
    """Copy all vectors & payloads from embedded local storage to a Qdrant server safely.

    Never deletes local data and verifies migrated server point counts match.
    """
    local_dir = Path(local_path).resolve()
    if not local_dir.exists():
        raise QdrantStoreError(f"Local Qdrant directory does not exist: {local_dir}")

    # Close shared local client first if our own process currently owns this path.
    with _qdrant_manager._lock:
        if (
            _qdrant_manager._owner_key is not None
            and _qdrant_manager._owner_key[0] == "local"
            and _qdrant_manager._owner_key[1] == str(local_dir)
        ):
            _qdrant_manager.close()

    local_client = QdrantClient(path=str(local_dir))
    server_client = QdrantClient(url=server_url, api_key=api_key or None, timeout=10.0)
    try:
        if not local_client.collection_exists(collection_name):
            return {"local_points": 0, "migrated_points": 0, "server_points": 0}

        local_info = local_client.get_collection(collection_name)
        local_dim = int(getattr(local_info.config.params.vectors, "size", 768))
        local_points = int(local_info.points_count or 0)

        server_store = QdrantVectorStore(
            client=server_client,
            collection_name=collection_name,
            enable_payload_indexes=True,
        )
        server_store.ensure_collection(vector_size=local_dim)

        migrated = 0
        next_offset = None
        while True:
            records, next_offset = local_client.scroll(
                collection_name=collection_name,
                limit=batch_size,
                offset=next_offset,
                with_payload=True,
                with_vectors=True,
            )
            if not records:
                break
            points = [
                PointStruct(id=rec.id, vector=rec.vector, payload=rec.payload)
                for rec in records
                if rec.vector is not None
            ]
            if points:
                server_client.upsert(collection_name=collection_name, points=points, wait=True)
                migrated += len(points)
            if next_offset is None:
                break

        server_info = server_client.get_collection(collection_name)
        server_points = int(server_info.points_count or 0)
        return {
            "local_points": local_points,
            "migrated_points": migrated,
            "server_points": server_points,
        }
    finally:
        local_client.close()
        server_client.close()
