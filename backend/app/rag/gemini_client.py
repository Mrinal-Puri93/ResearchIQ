import random
import re
import time
from collections.abc import Callable, Iterator
from functools import lru_cache
from typing import TypeVar

from fastapi import status
from pydantic import BaseModel

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.logging import get_logger

logger = get_logger(__name__)
SchemaT = TypeVar("SchemaT", bound=BaseModel)

TRANSIENT_HTTP_CODES = frozenset({429, 500, 502, 503, 504})
AUTH_HTTP_CODES = frozenset({401, 403})
INVALID_MODEL_HTTP_CODES = frozenset({404})

TEMPORARY_UNAVAILABLE_MESSAGE = (
    "The AI model is temporarily unavailable. Your paper data and indexed documents are safe. "
    "Please retry in a moment."
)


class LLMNotConfiguredError(AppError):
    """Raised when GEMINI_API_KEY is missing from environment configuration."""

    def __init__(self) -> None:
        super().__init__(
            message=(
                "GEMINI_API_KEY is not configured. Add GEMINI_API_KEY=<your-key> to .env "
                "and restart the backend to enable Gemini synthesis."
            ),
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="llm_not_configured",
        )


class LLMAuthenticationError(AppError):
    """Raised when the configured Gemini API key is rejected or unauthorized."""

    def __init__(self) -> None:
        super().__init__(
            message=(
                "Gemini API authentication failed. Please verify the configured GEMINI_API_KEY "
                "and account permissions in the backend environment."
            ),
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="llm_auth_error",
        )


class LLMInvalidModelError(AppError):
    """Raised when no configured Gemini model is accessible or supported."""

    def __init__(self, model_name: str) -> None:
        super().__init__(
            message=(
                f"Configured AI model '{model_name}' is unavailable or unsupported for your "
                "API key. Update GEMINI_MODEL or GEMINI_FALLBACK_MODEL in backend settings."
            ),
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="llm_invalid_model",
        )


class LLMUnavailableError(AppError):
    """Raised when Gemini models remain temporarily unavailable after retries and fallback."""

    def __init__(self, message: str = TEMPORARY_UNAVAILABLE_MESSAGE) -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="llm_temporarily_unavailable",
        )


class LLMServiceError(AppError):
    """Raised when a non-transient Gemini generation error occurs."""

    def __init__(self, message: str, error_code: str = "llm_error") -> None:
        super().__init__(
            message=message,
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code=error_code,
        )


def _extract_status_code(exc: Exception) -> int | None:
    for attr in ("code", "status_code"):
        val = getattr(exc, attr, None)
        if isinstance(val, int):
            return val
    resp = getattr(exc, "response", None)
    if resp is not None:
        sc = getattr(resp, "status_code", None)
        if isinstance(sc, int):
            return sc
    match = re.search(r"\b(400|401|403|404|429|500|502|503|504)\b", str(exc))
    if match:
        return int(match.group(1))
    return None


def _classify_error(exc: Exception) -> str:
    """Classify provider errors into auth, invalid_model, transient, or permanent."""
    code = _extract_status_code(exc)
    text = str(exc).lower()

    if (
        code in AUTH_HTTP_CODES
        or "api_key_invalid" in text
        or "api key not valid" in text
        or "permission_denied" in text
        or "unauthorized" in text
    ):
        return "auth"

    if code in INVALID_MODEL_HTTP_CODES or "is not found" in text or "no longer available" in text:
        return "invalid_model"

    if (
        code in TRANSIENT_HTTP_CODES
        or isinstance(exc, TimeoutError | ConnectionError)
        or "unavailable" in text
        or "high demand" in text
        or "resource_exhausted" in text
        or "rate limit" in text
        or "timed out" in text
        or "timeout" in text
    ):
        return "transient"

    return "permanent"


class GeminiClient:
    """Backend-only wrapper around the Google GenAI SDK with bounded retries & model fallback."""

    def __init__(
        self,
        api_key: str,
        model_name: str = "gemini-3.8-flash",
        temperature: float = 0.1,
        fallback_model: str | None = None,
        max_retries: int = 3,
        timeout_seconds: float = 45.0,
        base_delay_seconds: float = 0.6,
        max_delay_seconds: float = 4.0,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.api_key = api_key.strip()
        self.model_name = model_name.strip()
        self.temperature = temperature
        self.fallback_model = fallback_model.strip() if fallback_model and fallback_model.strip() else None
        self.max_retries = max(1, min(5, max_retries))
        self.timeout_seconds = max(5.0, timeout_seconds)
        self.base_delay_seconds = base_delay_seconds
        self.max_delay_seconds = max_delay_seconds
        self._sleep = sleep_fn
        self._client = None
        self.last_model_used: str | None = None

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    def _candidate_models(self, allow_fallback: bool = True) -> list[str]:
        candidates = [self.model_name] if self.model_name else []
        if allow_fallback and self.fallback_model:
            for item in self.fallback_model.split(","):
                cleaned = item.strip()
                if cleaned and cleaned not in candidates:
                    candidates.append(cleaned)
        return candidates

    def _get_client(self):
        if not self.is_configured:
            raise LLMNotConfiguredError()
        if self._client is None:
            from google import genai
            from google.genai import types

            # Disable hidden SDK retries so GeminiClient owns bounded retry + fallback cleanly.
            self._client = genai.Client(
                api_key=self.api_key,
                http_options=types.HttpOptions(
                    timeout=int(self.timeout_seconds * 1000),
                    retry_options=types.HttpRetryOptions(attempts=1),
                ),
            )
        return self._client

    def _compute_backoff(self, attempt_idx: int) -> float:
        raw = min(self.max_delay_seconds, self.base_delay_seconds * (2**attempt_idx))
        jitter = random.uniform(0.0, min(0.25, raw * 0.25))
        return round(raw + jitter, 3)

    def _execute_with_retry_and_fallback(
        self,
        operation_name: str,
        call_fn: Callable[[object, str], SchemaT],
        max_attempts: int | None = None,
        allow_fallback: bool = True,
    ) -> SchemaT:
        client = self._get_client()
        models = self._candidate_models(allow_fallback=allow_fallback)
        if not models:
            raise LLMInvalidModelError("(empty)")

        attempts_per_model = max(1, max_attempts or self.max_retries)
        last_kind = "permanent"
        last_failed_model = models[0]
        last_status_code: int | None = None

        for model_idx, model in enumerate(models):
            for attempt in range(attempts_per_model):
                try:
                    result = call_fn(client, model)
                    self.last_model_used = model
                    if model_idx > 0:
                        logger.info(
                            "gemini_fallback_succeeded",
                            operation=operation_name,
                            primary_model=self.model_name,
                            fallback_model=model,
                        )
                    return result
                except AppError:
                    raise
                except Exception as exc:
                    kind = _classify_error(exc)
                    status_code = _extract_status_code(exc)
                    last_kind = kind
                    last_failed_model = model
                    last_status_code = status_code

                    logger.warning(
                        "gemini_call_error",
                        operation=operation_name,
                        model=model,
                        attempt=attempt + 1,
                        max_attempts=attempts_per_model,
                        error_kind=kind,
                        status_code=status_code,
                    )

                    if kind == "auth":
                        raise LLMAuthenticationError() from exc

                    if kind == "invalid_model":
                        # Do not waste retries on a retired/non-existent model; try fallback immediately.
                        break

                    if kind == "permanent":
                        raise LLMServiceError(
                            "Gemini request rejected due to invalid input parameters."
                        ) from exc

                    # Transient (429/500/502/503/504/timeout): backoff cleanly before next attempt.
                    if attempt + 1 < attempts_per_model:
                        self._sleep(self._compute_backoff(attempt))

        if last_kind == "invalid_model":
            raise LLMInvalidModelError(last_failed_model)
        if last_kind == "transient":
            raise LLMUnavailableError()
        raise LLMServiceError(
            f"Gemini generation failed (status={last_status_code or 'unknown'})."
        )

    def generate_text(
        self,
        system_instruction: str,
        user_prompt: str,
        max_attempts: int | None = None,
        allow_fallback: bool = True,
    ) -> str:
        """Generate a grounded completion synchronously with bounded retries & model fallback."""
        from google.genai import types

        def _invoke(client, model: str) -> str:
            response = client.models.generate_content(
                model=model,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    temperature=self.temperature,
                ),
            )
            text = getattr(response, "text", None)
            if not text or not text.strip():
                raise LLMServiceError("Gemini returned an empty response.")
            return text.strip()

        return self._execute_with_retry_and_fallback(
            operation_name="generate_text",
            call_fn=_invoke,
            max_attempts=max_attempts,
            allow_fallback=allow_fallback,
        )

    def generate_structured(
        self,
        system_instruction: str,
        user_prompt: str,
        response_schema: type[SchemaT],
        max_attempts: int | None = None,
        allow_fallback: bool = True,
    ) -> SchemaT:
        """Generate a JSON response validated against a strict Pydantic schema."""
        from google.genai import types

        def _invoke(client, model: str) -> SchemaT:
            response = client.models.generate_content(
                model=model,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    temperature=self.temperature,
                    response_mime_type="application/json",
                    response_schema=response_schema,
                ),
            )
            raw_text = getattr(response, "text", None)
            if not raw_text or not raw_text.strip():
                raise LLMServiceError("Gemini returned an empty structured response.")
            cleaned = raw_text.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.strip("`")
                if cleaned.lower().startswith("json"):
                    cleaned = cleaned[4:].strip()
            try:
                return response_schema.model_validate_json(cleaned)
            except Exception as exc:
                raise LLMServiceError(
                    f"Gemini returned invalid structured JSON for {response_schema.__name__}."
                ) from exc

        return self._execute_with_retry_and_fallback(
            operation_name="generate_structured",
            call_fn=_invoke,
            max_attempts=max_attempts,
            allow_fallback=allow_fallback,
        )

    def stream_text(
        self,
        system_instruction: str,
        user_prompt: str,
        max_attempts: int | None = None,
        allow_fallback: bool = True,
    ) -> Iterator[str]:
        """Stream response text chunks with pre-token bounded retries & model fallback.

        Retries and fallback occur ONLY before the first chunk is yielded, preventing
        duplicate partial answers.
        """
        from google.genai import types

        client = self._get_client()
        models = self._candidate_models(allow_fallback=allow_fallback)
        if not models:
            raise LLMInvalidModelError("(empty)")

        attempts_per_model = max(1, max_attempts or self.max_retries)
        last_kind = "permanent"
        last_failed_model = models[0]

        for model_idx, model in enumerate(models):
            for attempt in range(attempts_per_model):
                emitted_any = False
                try:
                    stream = client.models.generate_content_stream(
                        model=model,
                        contents=user_prompt,
                        config=types.GenerateContentConfig(
                            system_instruction=system_instruction,
                            temperature=self.temperature,
                        ),
                    )
                    for chunk in stream:
                        text = getattr(chunk, "text", None)
                        if text:
                            if not emitted_any:
                                self.last_model_used = model
                                if model_idx > 0:
                                    logger.info(
                                        "gemini_stream_fallback_succeeded",
                                        primary_model=self.model_name,
                                        fallback_model=model,
                                    )
                            emitted_any = True
                            yield text
                    if not emitted_any:
                        raise LLMServiceError("Gemini returned an empty stream.")
                    return
                except AppError:
                    raise
                except Exception as exc:
                    kind = _classify_error(exc)
                    status_code = _extract_status_code(exc)
                    last_kind = kind
                    last_failed_model = model

                    logger.warning(
                        "gemini_stream_error",
                        model=model,
                        attempt=attempt + 1,
                        max_attempts=attempts_per_model,
                        error_kind=kind,
                        status_code=status_code,
                        emitted_any=emitted_any,
                    )

                    if kind == "auth":
                        raise LLMAuthenticationError() from exc

                    if emitted_any:
                        # Never restart or duplicate already streamed tokens.
                        if kind == "transient":
                            raise LLMUnavailableError() from exc
                        raise LLMServiceError(
                            "Streaming interrupted before completion. Please retry."
                        ) from exc

                    if kind == "invalid_model":
                        break

                    if kind == "permanent":
                        raise LLMServiceError(
                            "Gemini streaming request rejected due to invalid input."
                        ) from exc

                    if attempt + 1 < attempts_per_model:
                        self._sleep(self._compute_backoff(attempt))

        if last_kind == "invalid_model":
            raise LLMInvalidModelError(last_failed_model)
        if last_kind == "transient":
            raise LLMUnavailableError()
        raise LLMServiceError("Gemini streaming failed unexpectedly.")


@lru_cache
def get_gemini_client() -> GeminiClient:
    """Return singleton GeminiClient configured from backend settings."""
    settings = get_settings()
    return GeminiClient(
        api_key=settings.GEMINI_API_KEY,
        model_name=settings.GEMINI_MODEL,
        temperature=settings.GEMINI_TEMPERATURE,
        fallback_model=settings.GEMINI_FALLBACK_MODEL,
        max_retries=settings.GEMINI_MAX_RETRIES,
        timeout_seconds=settings.GEMINI_TIMEOUT_SECONDS,
    )
