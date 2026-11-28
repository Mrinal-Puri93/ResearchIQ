import os
from functools import lru_cache
from threading import Lock

from fastapi import status

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.retrieval.fusion import FusedCandidate

logger = get_logger(__name__)


class RerankerError(AppError):
    """Raised when the cross-encoder reranker fails to load or score."""

    def __init__(self, message: str) -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="reranker_error",
        )


class BGEReranker:
    """Cross-encoder relevance reranker using Hugging Face BAAI/bge-reranker-base."""

    def __init__(
        self,
        model_name: str = "BAAI/bge-reranker-base",
        device: str = "cpu",
    ) -> None:
        self.model_name = model_name
        self.device = device
        self._model = None
        self._lock = Lock()

    def _load_model(self):
        if self._model is not None:
            return self._model
        with self._lock:
            if self._model is not None:
                return self._model
            try:
                os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
                from sentence_transformers import CrossEncoder

                logger.info(
                    "loading_reranker_model",
                    model_name=self.model_name,
                    device=self.device,
                )
                self._model = CrossEncoder(self.model_name, device=self.device)
                return self._model
            except Exception as exc:
                logger.exception(
                    "reranker_load_failed",
                    model_name=self.model_name,
                    error=str(exc),
                )
                raise RerankerError(
                    f"Failed to load reranker model '{self.model_name}': {exc}"
                ) from exc

    def rerank(
        self,
        query: str,
        candidates: list[FusedCandidate],
        top_k: int = 6,
    ) -> list[FusedCandidate]:
        """Score (query, passage) pairs via cross-encoder and return top_k sorted candidates."""
        if not candidates:
            return []

        model = self._load_model()
        pairs = [(query, f"{c.paper_title} | {c.section_name}\n{c.content}") for c in candidates]
        try:
            raw_scores = model.predict(pairs, show_progress_bar=False)
            scored: list[FusedCandidate] = []
            for candidate, raw_score in zip(candidates, raw_scores, strict=True):
                candidate.rerank_score = float(raw_score)
                scored.append(candidate)
            scored.sort(
                key=lambda item: (
                    item.rerank_score if item.rerank_score is not None else float("-inf")
                ),
                reverse=True,
            )
            return scored[:top_k]
        except Exception as exc:
            logger.exception("reranker_inference_failed", error=str(exc))
            raise RerankerError(f"Cross-encoder reranking failed: {exc}") from exc


@lru_cache
def get_reranker() -> BGEReranker:
    """Return singleton BGEReranker configured from application settings."""
    settings = get_settings()
    return BGEReranker(
        model_name=settings.RERANKER_MODEL,
        device=settings.EMBEDDING_DEVICE,
    )
