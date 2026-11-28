import os
from collections import OrderedDict
from collections.abc import Sequence
from functools import lru_cache
from threading import Lock

from fastapi import status

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.logging import get_logger

logger = get_logger(__name__)

BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


class EmbeddingServiceError(AppError):
    """Raised when embedding model loading or vector generation fails."""

    def __init__(self, message: str) -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="embedding_error",
        )


class BGEEmbedder:
    """Configurable Hugging Face SentenceTransformer embedder for BGE models."""

    def __init__(
        self,
        model_name: str = "BAAI/bge-base-en-v1.5",
        device: str = "cpu",
        batch_size: int = 32,
        normalize: bool = True,
    ) -> None:
        self.model_name = model_name
        self.device = device
        self.batch_size = max(1, batch_size)
        self.normalize = normalize
        self._model = None
        self._lock = Lock()
        self._query_cache: OrderedDict[str, list[float]] = OrderedDict()
        self._query_cache_limit = 128

    def _load_model(self):
        if self._model is not None:
            return self._model
        with self._lock:
            if self._model is not None:
                return self._model
            try:
                os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
                from sentence_transformers import SentenceTransformer

                logger.info(
                    "loading_embedding_model",
                    model_name=self.model_name,
                    device=self.device,
                )
                self._model = SentenceTransformer(self.model_name, device=self.device)
                return self._model
            except Exception as exc:
                logger.exception(
                    "embedding_model_load_failed",
                    model_name=self.model_name,
                    error=str(exc),
                )
                raise EmbeddingServiceError(
                    f"Failed to load embedding model '{self.model_name}': {exc}"
                ) from exc

    @property
    def dimension(self) -> int:
        model = self._load_model()
        get_dim = getattr(model, "get_embedding_dimension", None) or getattr(
            model, "get_sentence_embedding_dimension", None
        )
        dim = get_dim() if callable(get_dim) else None
        if dim is None:
            raise EmbeddingServiceError(
                f"Could not determine embedding dimension for '{self.model_name}'."
            )
        return int(dim)

    def _prepare_texts(self, texts: Sequence[str], is_query: bool) -> list[str]:
        cleaned = [t.strip() for t in texts]
        if is_query and "bge" in self.model_name.lower() and "m3" not in self.model_name.lower():
            return [f"{BGE_QUERY_PREFIX}{t}" for t in cleaned]
        return cleaned

    def embed_texts(self, texts: Sequence[str], is_query: bool = False) -> list[list[float]]:
        """Generate dense float vectors for a sequence of texts in batches."""
        if not texts:
            return []

        if is_query and len(texts) == 1:
            cache_key = texts[0].strip()
            with self._lock:
                cached = self._query_cache.get(cache_key)
                if cached is not None:
                    self._query_cache.move_to_end(cache_key)
                    return [list(cached)]

        model = self._load_model()
        prepared = self._prepare_texts(texts, is_query=is_query)
        try:
            vectors = model.encode(
                prepared,
                batch_size=self.batch_size,
                normalize_embeddings=self.normalize,
                show_progress_bar=False,
                convert_to_numpy=True,
            )
            result = [vec.tolist() for vec in vectors]
            if is_query and len(texts) == 1 and result:
                cache_key = texts[0].strip()
                with self._lock:
                    self._query_cache[cache_key] = list(result[0])
                    if len(self._query_cache) > self._query_cache_limit:
                        self._query_cache.popitem(last=False)
            return result
        except Exception as exc:
            logger.exception(
                "embedding_inference_failed",
                model_name=self.model_name,
                count=len(texts),
                error=str(exc),
            )
            raise EmbeddingServiceError(f"Embedding generation failed: {exc}") from exc


@lru_cache
def get_embedder() -> BGEEmbedder:
    """Return singleton BGEEmbedder configured from application settings."""
    settings = get_settings()
    return BGEEmbedder(
        model_name=settings.EMBEDDING_MODEL,
        device=settings.EMBEDDING_DEVICE,
        batch_size=settings.EMBEDDING_BATCH_SIZE,
        normalize=True,
    )
