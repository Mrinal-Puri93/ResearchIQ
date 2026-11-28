"""RAGAS evaluation runner, retrieval/citation metrics, and benchmark suite."""

from app.evaluation.dataset import build_corpus_benchmark_cases
from app.evaluation.metrics import (
    compute_citation_case_metrics,
    compute_retrieval_case_metrics,
    is_candidate_relevant,
)
from app.evaluation.ragas_runner import RAGASBenchmarkRunner, RAGASRecordInput
from app.evaluation.service import EvaluationService

__all__ = [
    "EvaluationService",
    "RAGASBenchmarkRunner",
    "RAGASRecordInput",
    "build_corpus_benchmark_cases",
    "compute_citation_case_metrics",
    "compute_retrieval_case_metrics",
    "is_candidate_relevant",
]
