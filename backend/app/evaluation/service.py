import time

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.core.logging import get_logger
from app.evaluation.dataset import build_corpus_benchmark_cases
from app.evaluation.metrics import (
    compute_citation_case_metrics,
    compute_retrieval_case_metrics,
    percentile_95,
)
from app.evaluation.ragas_runner import RAGASBenchmarkRunner, RAGASRecordInput
from app.models.evaluation import EvaluationRun
from app.models.paper import Paper
from app.rag.citation_verifier import verify_and_build_citations
from app.rag.gemini_client import GeminiClient, get_gemini_client
from app.rag.prompt_builder import RAG_SYSTEM_INSTRUCTION, build_rag_prompt
from app.rag.query_processor import preprocess_query, rewrite_query
from app.retrieval.bm25_retriever import BM25Retriever
from app.retrieval.fusion import FusedCandidate, reciprocal_rank_fusion
from app.retrieval.service import HybridRetrievalService
from app.schemas.evaluation import (
    ArchitectureBenchmarkResult,
    ArchitectureMode,
    BenchmarkCaseInput,
    CitationMetrics,
    EvaluationCaseTrace,
    EvaluationHistoryItem,
    EvaluationRunRequest,
    EvaluationRunResponse,
    RAGASMetrics,
    RetrievalMetrics,
)

logger = get_logger(__name__)

ARCHITECTURE_LABELS: dict[ArchitectureMode, str] = {
    "vector_only": "Basic Vector RAG (Qdrant + BGE)",
    "hybrid": "Hybrid RAG (Vector + BM25 + RRF)",
    "hybrid_reranked": "Hybrid RAG + BGE Reranker",
}


class EvaluationService:
    """Benchmarks Vector, Hybrid, and Hybrid+Reranked RAG with retrieval, citation, and RAGAS."""

    def __init__(
        self,
        db: Session,
        retrieval_service: HybridRetrievalService | None = None,
        llm_client: GeminiClient | None = None,
        ragas_runner: RAGASBenchmarkRunner | None = None,
    ) -> None:
        self.db = db
        self.retrieval_service = retrieval_service or HybridRetrievalService(db=db)
        self.llm_client = llm_client or get_gemini_client()
        self.ragas_runner = ragas_runner or RAGASBenchmarkRunner(
            gemini_api_key=self.llm_client.api_key if hasattr(self.llm_client, "api_key") else None,
            gemini_model=getattr(self.llm_client, "model_name", None),
            embedder=self.retrieval_service.embedder,
        )

    def _retrieve_for_mode(
        self,
        mode: ArchitectureMode,
        query: str,
        user_id: int,
        top_k: int,
        authors_by_paper_id: dict[int, str | None],
    ) -> list[FusedCandidate]:
        preprocessed = preprocess_query(query)
        rewritten = rewrite_query(preprocessed, llm_client=self.llm_client)

        if mode == "vector_only":
            query_vec = self.retrieval_service.embedder.embed_texts([rewritten], is_query=True)[0]
            hits = self.retrieval_service.vector_store.search(
                query_vector=query_vec,
                user_id=user_id,
                limit=top_k,
            )
            return [
                FusedCandidate(
                    chunk_id=h.chunk_id,
                    paper_id=h.paper_id,
                    paper_title=h.paper_title,
                    authors=authors_by_paper_id.get(h.paper_id),
                    page_number=h.page_number,
                    section_name=h.section_name,
                    content=h.content,
                    vector_score=h.score,
                    rrf_score=h.score,
                )
                for h in hits
            ]

        if mode == "hybrid":
            res = self.retrieval_service.retrieve(
                retrieval_query=rewritten,
                rerank_query=preprocessed.normalized_query,
                user_id=user_id,
                vector_top_k=max(10, top_k * 2),
                bm25_top_k=max(10, top_k * 2),
                rrf_top_k=max(12, top_k * 2),
                rerank_top_k=top_k,
                use_reranker=False,
            )
            return res.items

        res = self.retrieval_service.retrieve(
            retrieval_query=rewritten,
            rerank_query=preprocessed.normalized_query,
            user_id=user_id,
            vector_top_k=max(10, top_k * 2),
            bm25_top_k=max(10, top_k * 2),
            rrf_top_k=max(12, top_k * 2),
            rerank_top_k=top_k,
            use_reranker=True,
        )
        return res.items

    def run_benchmark(
        self,
        payload: EvaluationRunRequest,
        user_id: int,
    ) -> EvaluationRunResponse:
        cases = (
            payload.cases
            if payload.cases
            else build_corpus_benchmark_cases(db=self.db, user_id=user_id, max_cases=8)
        )

        authors_rows = self.db.execute(
            select(Paper.id, Paper.authors).where(Paper.user_id == user_id)
        ).all()
        authors_by_paper_id = {row.id: row.authors for row in authors_rows}

        # Pre-check BM25 availability cleanly for vector_only vs hybrid clarity
        _ = BM25Retriever(self.db)
        _ = reciprocal_rank_fusion

        architecture_results: list[ArchitectureBenchmarkResult] = []
        llm_available = bool(getattr(self.llm_client, "is_configured", False))

        for mode in payload.architectures:
            recalls: list[float] = []
            precisions: list[float] = []
            mrrs: list[float] = []
            retrieval_latencies: list[float] = []
            total_latencies: list[float] = []
            cit_correctness_list: list[float] = []
            ev_coverage_list: list[float] = []
            page_acc_list: list[float] = []
            case_traces: list[EvaluationCaseTrace] = []
            ragas_records: list[RAGASRecordInput] = []

            for case in cases:
                t0 = time.perf_counter()
                retrieved = self._retrieve_for_mode(
                    mode=mode,
                    query=case.question,
                    user_id=user_id,
                    top_k=payload.top_k,
                    authors_by_paper_id=authors_by_paper_id,
                )
                retrieval_ms = round((time.perf_counter() - t0) * 1000, 2)

                recall, precision, rr, first_rank, rel_count = compute_retrieval_case_metrics(
                    retrieved=retrieved,
                    case=case,
                    top_k=payload.top_k,
                )

                generated_answer: str | None = None
                citations = []
                if llm_available and retrieved:
                    try:
                        prompt = build_rag_prompt(question=case.question, candidates=retrieved)
                        raw_ans = self.llm_client.generate_text(
                            system_instruction=RAG_SYSTEM_INSTRUCTION,
                            user_prompt=prompt,
                        )
                        verification = verify_and_build_citations(raw_ans, retrieved)
                        generated_answer = verification.cleaned_answer
                        citations = verification.citations
                    except Exception as exc:
                        logger.warning("eval_llm_case_failed", case_id=case.case_id, error=str(exc))

                total_ms = round((time.perf_counter() - t0) * 1000, 2)
                cit_corr, ev_cov, page_acc = compute_citation_case_metrics(
                    citations=citations,
                    retrieved=retrieved,
                    case=case,
                )

                recalls.append(recall)
                precisions.append(precision)
                mrrs.append(rr)
                retrieval_latencies.append(retrieval_ms)
                total_latencies.append(total_ms)
                cit_correctness_list.append(cit_corr)
                ev_coverage_list.append(ev_cov)
                page_acc_list.append(page_acc)

                if generated_answer:
                    ragas_records.append(
                        RAGASRecordInput(
                            question=case.question,
                            answer=generated_answer,
                            contexts=[item.content for item in retrieved],
                            ground_truth=case.ground_truth_answer,
                        )
                    )

                case_traces.append(
                    EvaluationCaseTrace(
                        case_id=case.case_id,
                        question=case.question,
                        retrieved_count=len(retrieved),
                        relevant_found_count=rel_count,
                        first_relevant_rank=first_rank,
                        recall_at_k=round(recall, 4),
                        precision_at_k=round(precision, 4),
                        reciprocal_rank=round(rr, 4),
                        retrieval_latency_ms=retrieval_ms,
                        total_latency_ms=total_ms,
                        citation_correctness=round(cit_corr, 4),
                        evidence_coverage=round(ev_cov, 4),
                        page_reference_accuracy=round(page_acc, 4),
                        top_hit_title=retrieved[0].paper_title if retrieved else None,
                        top_hit_page=retrieved[0].page_number if retrieved else None,
                        generated_answer_preview=(
                            generated_answer[:220] if generated_answer else None
                        ),
                    )
                )

            ragas_metrics: RAGASMetrics = self.ragas_runner.evaluate_records(
                records=ragas_records,
                enabled=payload.run_ragas and llm_available,
            )
            if not llm_available and payload.run_ragas:
                ragas_metrics = RAGASMetrics(
                    status="skipped_no_gemini_key",
                    error="GEMINI_API_KEY is not configured; RAGAS requires a live LLM judge.",
                )

            n = max(1, len(cases))
            architecture_results.append(
                ArchitectureBenchmarkResult(
                    architecture=mode,
                    label=ARCHITECTURE_LABELS[mode],
                    retrieval=RetrievalMetrics(
                        recall_at_k=round(sum(recalls) / n, 4),
                        precision_at_k=round(sum(precisions) / n, 4),
                        mrr=round(sum(mrrs) / n, 4),
                        avg_retrieval_latency_ms=round(sum(retrieval_latencies) / n, 2),
                        p95_retrieval_latency_ms=round(percentile_95(retrieval_latencies), 2),
                    ),
                    citation=CitationMetrics(
                        citation_correctness=round(sum(cit_correctness_list) / n, 4),
                        evidence_coverage=round(sum(ev_coverage_list) / n, 4),
                        page_reference_accuracy=round(sum(page_acc_list) / n, 4),
                        evaluation_mode="llm_grounded" if llm_available else "retrieval_provenance",
                    ),
                    ragas=ragas_metrics,
                    avg_response_latency_ms=round(sum(total_latencies) / n, 2),
                    case_traces=case_traces,
                )
            )

        ragas_summary_status = (
            architecture_results[-1].ragas.status if architecture_results else "skipped"
        )
        run_row = EvaluationRun(
            user_id=user_id,
            name=payload.name,
            top_k=payload.top_k,
            total_cases=len(cases),
            architectures_json=list(payload.architectures),
            ragas_status=ragas_summary_status,
            results_json=[res.model_dump() for res in architecture_results],
            dataset_json=[c.model_dump() for c in cases],
            notes=(
                "Evaluated with real retrieval, citation verification, and latency timings. "
                + (
                    "RAGAS LLM-judge metrics skipped because GEMINI_API_KEY is not set."
                    if not llm_available
                    else "RAGAS LLM-judge metrics evaluated via Gemini."
                )
            ),
        )
        self.db.add(run_row)
        self.db.commit()
        self.db.refresh(run_row)

        return EvaluationRunResponse(
            id=run_row.id,
            name=run_row.name,
            top_k=run_row.top_k,
            total_cases=run_row.total_cases,
            architectures=list(payload.architectures),
            ragas_status=run_row.ragas_status,
            results=architecture_results,
            notes=run_row.notes,
            created_at=run_row.created_at,
        )

    def get_default_dataset(self, user_id: int) -> list[BenchmarkCaseInput]:
        return build_corpus_benchmark_cases(db=self.db, user_id=user_id, max_cases=8)

    def list_runs(self, user_id: int, limit: int = 20) -> list[EvaluationHistoryItem]:
        rows = self.db.scalars(
            select(EvaluationRun)
            .where(EvaluationRun.user_id == user_id)
            .order_by(desc(EvaluationRun.created_at))
            .limit(limit)
        ).all()
        return [EvaluationHistoryItem.model_validate(row) for row in rows]

    def get_run(self, run_id: int, user_id: int) -> EvaluationRunResponse:
        row = self.db.scalar(
            select(EvaluationRun).where(
                EvaluationRun.id == run_id,
                EvaluationRun.user_id == user_id,
            )
        )
        if row is None:
            raise NotFoundError(f"Evaluation run {run_id} not found")
        return EvaluationRunResponse(
            id=row.id,
            name=row.name,
            top_k=row.top_k,
            total_cases=row.total_cases,
            architectures=row.architectures_json,  # type: ignore[arg-type]
            ragas_status=row.ragas_status,
            results=[ArchitectureBenchmarkResult.model_validate(r) for r in row.results_json],
            notes=row.notes,
            created_at=row.created_at,
        )

    def delete_run(self, run_id: int, user_id: int) -> None:
        row = self.db.scalar(
            select(EvaluationRun).where(
                EvaluationRun.id == run_id,
                EvaluationRun.user_id == user_id,
            )
        )
        if row is None:
            raise NotFoundError(f"Evaluation run {run_id} not found")
        self.db.delete(row)
        self.db.commit()
