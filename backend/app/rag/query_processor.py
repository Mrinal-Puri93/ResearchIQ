import re
from dataclasses import dataclass

from app.core.config import get_settings
from app.core.logging import get_logger
from app.rag.gemini_client import GeminiClient

logger = get_logger(__name__)

ACRONYM_EXPANSIONS: dict[str, str] = {
    "rag": "retrieval augmented generation",
    "llm": "large language model",
    "llms": "large language models",
    "kg": "knowledge graph",
    "kgs": "knowledge graphs",
    "rrf": "reciprocal rank fusion",
    "qa": "question answering",
    "nlp": "natural language processing",
}


@dataclass(frozen=True)
class PreprocessedQuery:
    original_query: str
    normalized_query: str


def preprocess_query(raw_query: str) -> PreprocessedQuery:
    """Normalize whitespace and punctuation while preserving technical symbols."""
    cleaned = " ".join(raw_query.strip().split())
    return PreprocessedQuery(
        original_query=raw_query,
        normalized_query=cleaned,
    )


def _deterministic_expand(query: str) -> str:
    tokens = re.findall(r"[A-Za-z0-9]+", query.lower())
    expansions = [
        ACRONYM_EXPANSIONS[tok]
        for tok in tokens
        if tok in ACRONYM_EXPANSIONS and ACRONYM_EXPANSIONS[tok] not in query.lower()
    ]
    if not expansions:
        return query
    return f"{query} ({'; '.join(dict.fromkeys(expansions))})"


def rewrite_query(
    preprocessed: PreprocessedQuery,
    llm_client: GeminiClient | None = None,
) -> str:
    """Rewrite a user question into a concise academic search query.

    Uses Gemini when configured and enabled, otherwise falls back cleanly to
    deterministic academic acronym expansion.
    """
    settings = get_settings()
    base = preprocessed.normalized_query

    if settings.ENABLE_LLM_QUERY_REWRITE and llm_client is not None and llm_client.is_configured:
        try:
            try:
                rewritten = llm_client.generate_text(
                    system_instruction=(
                        "Rewrite the user's research question into a single concise academic search "
                        "query preserving all technical terms, dataset names, and model names. "
                        "Return only the rewritten query text with no quotes or preamble."
                    ),
                    user_prompt=base,
                    max_attempts=1,
                    allow_fallback=True,
                )
            except TypeError:
                # Preserve compatibility with minimal test doubles accepting 2 arguments
                rewritten = llm_client.generate_text(
                    system_instruction=(
                        "Rewrite the user's research question into a single concise academic search "
                        "query preserving all technical terms, dataset names, and model names. "
                        "Return only the rewritten query text with no quotes or preamble."
                    ),
                    user_prompt=base,
                )
            cleaned = " ".join(rewritten.strip().splitlines()).strip(' "\'')
            if 4 <= len(cleaned) <= 350:
                return cleaned
        except Exception as exc:
            logger.warning("llm_query_rewrite_fallback", error_type=type(exc).__name__)

    return _deterministic_expand(base)
