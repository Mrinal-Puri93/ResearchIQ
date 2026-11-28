from dataclasses import dataclass

from app.core.config import get_settings
from app.core.logging import get_logger
from app.embeddings.embedder import BGEEmbedder, get_embedder
from app.schemas.evaluation import RAGASMetrics

logger = get_logger(__name__)


@dataclass(frozen=True)
class RAGASRecordInput:
    question: str
    answer: str
    contexts: list[str]
    ground_truth: str


class _BGERagasEmbeddingsAdapter:
    """Minimal LangChain-compatible Embeddings adapter reusing our local BGEEmbedder."""

    def __init__(self, embedder: BGEEmbedder) -> None:
        self.embedder = embedder

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self.embedder.embed_texts(texts, is_query=False)

    def embed_query(self, text: str) -> list[float]:
        return self.embedder.embed_texts([text], is_query=True)[0]


class RAGASBenchmarkRunner:
    """Runs official RAGAS metrics (Faithfulness, Answer Relevancy, Context Precision/Recall)."""

    def __init__(
        self,
        gemini_api_key: str | None = None,
        gemini_model: str | None = None,
        embedder: BGEEmbedder | None = None,
    ) -> None:
        settings = get_settings()
        self.gemini_api_key = (
            gemini_api_key if gemini_api_key is not None else settings.GEMINI_API_KEY
        ).strip()
        self.gemini_model = gemini_model or settings.GEMINI_MODEL
        self.embedder = embedder or get_embedder()

    def evaluate_records(
        self,
        records: list[RAGASRecordInput],
        enabled: bool = True,
    ) -> RAGASMetrics:
        if not enabled:
            return RAGASMetrics(status="disabled")

        if not self.gemini_api_key:
            return RAGASMetrics(
                status="skipped_no_gemini_key",
                error="GEMINI_API_KEY is not set; RAGAS LLM-judge metrics skipped.",
            )

        if not records:
            return RAGASMetrics(status="skipped_no_records")

        try:
            from langchain_google_genai import ChatGoogleGenerativeAI
            from ragas import EvaluationDataset, evaluate
            from ragas.embeddings import LangchainEmbeddingsWrapper
            from ragas.llms import LangchainLLMWrapper
            from ragas.metrics import (
                AnswerRelevancy,
                ContextPrecision,
                ContextRecall,
                Faithfulness,
            )

            judge_llm = LangchainLLMWrapper(
                ChatGoogleGenerativeAI(
                    model=self.gemini_model,
                    google_api_key=self.gemini_api_key,
                    temperature=0.0,
                )
            )
            ragas_embeddings = LangchainEmbeddingsWrapper(
                _BGERagasEmbeddingsAdapter(self.embedder)  # type: ignore[arg-type]
            )

            dataset_rows = [
                {
                    "user_input": rec.question,
                    "response": rec.answer,
                    "retrieved_contexts": rec.contexts,
                    "reference": rec.ground_truth,
                }
                for rec in records
            ]
            dataset = EvaluationDataset.from_list(dataset_rows)
            result = evaluate(
                dataset=dataset,
                metrics=[
                    Faithfulness(),
                    AnswerRelevancy(),
                    ContextPrecision(),
                    ContextRecall(),
                ],
                llm=judge_llm,
                embeddings=ragas_embeddings,
            )
            df = result.to_pandas()

            def _mean_col(col_name: str) -> float | None:
                if col_name not in df.columns:
                    return None
                series = df[col_name].dropna()
                if series.empty:
                    return None
                return round(float(series.mean()), 4)

            return RAGASMetrics(
                faithfulness=_mean_col("faithfulness"),
                answer_relevancy=_mean_col("answer_relevancy"),
                context_precision=_mean_col("context_precision"),
                context_recall=_mean_col("context_recall"),
                status="completed",
            )
        except Exception as exc:
            logger.warning("ragas_evaluation_failed", error=str(exc))
            return RAGASMetrics(status="failed", error=str(exc))
