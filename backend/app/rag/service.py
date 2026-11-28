import json
import time
from collections.abc import Iterator

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError, NotFoundError
from app.core.logging import get_logger
from app.models.conversation import ResearchConversation, ResearchMessage
from app.models.query_log import QueryLog
from app.rag.citation_verifier import verify_and_build_citations
from app.rag.gemini_client import (
    TEMPORARY_UNAVAILABLE_MESSAGE,
    GeminiClient,
    get_gemini_client,
)
from app.rag.prompt_builder import RAG_SYSTEM_INSTRUCTION, build_rag_prompt
from app.rag.query_processor import preprocess_query, rewrite_query
from app.retrieval.fusion import FusedCandidate
from app.retrieval.service import HybridRetrievalResult, HybridRetrievalService
from app.schemas.rag import (
    PipelineTrace,
    RAGQueryRequest,
    RAGQueryResponse,
    RetrievedEvidenceItem,
    RetrieveRequest,
    RetrieveResponse,
)

logger = get_logger(__name__)

INSUFFICIENT_EVIDENCE_RESPONSE = (
    "### Evidence\n"
    "Insufficient evidence in the uploaded papers to answer this question reliably. "
    "No retrieved passages met the relevance threshold for your query.\n\n"
    "### Interpretation & Synthesis\n"
    "Try uploading papers covering this topic or broadening the selected paper scope."
)


def _to_evidence_items(candidates: list[FusedCandidate]) -> list[RetrievedEvidenceItem]:
    return [
        RetrievedEvidenceItem(
            chunk_id=c.chunk_id,
            paper_id=c.paper_id,
            paper_title=c.paper_title,
            authors=c.authors,
            page_number=c.page_number,
            section_name=c.section_name,
            content=c.content,
            vector_score=c.vector_score,
            bm25_score=c.bm25_score,
            rrf_score=c.rrf_score,
            rerank_score=c.rerank_score,
        )
        for c in candidates
    ]


class RAGPipelineService:
    """Orchestrates preprocessing, rewriting, hybrid retrieval, reranking, LLM, and verification."""

    def __init__(
        self,
        db: Session,
        retrieval_service: HybridRetrievalService | None = None,
        llm_client: GeminiClient | None = None,
    ) -> None:
        self.db = db
        self.retrieval_service = retrieval_service or HybridRetrievalService(db=db)
        self.llm_client = llm_client or get_gemini_client()

    def retrieve_only(self, payload: RetrieveRequest, user_id: int) -> RetrieveResponse:
        """Run preprocessing, rewriting, hybrid retrieval, and BGE reranking without LLM."""
        preprocessed = preprocess_query(payload.query)
        rewritten = rewrite_query(preprocessed, llm_client=self.llm_client)
        result = self.retrieval_service.retrieve(
            retrieval_query=rewritten,
            rerank_query=preprocessed.normalized_query,
            user_id=user_id,
            paper_ids=payload.paper_ids,
            section_name=payload.section_name,
            vector_top_k=payload.vector_top_k,
            bm25_top_k=payload.bm25_top_k,
            rerank_top_k=payload.rerank_top_k,
            use_reranker=payload.use_reranker,
        )
        return RetrieveResponse(
            original_query=preprocessed.original_query,
            preprocessed_query=preprocessed.normalized_query,
            rewritten_query=rewritten,
            vector_hits_count=result.vector_hits_count,
            bm25_hits_count=result.bm25_hits_count,
            fused_candidates_count=result.fused_candidates_count,
            items=_to_evidence_items(result.items),
        )

    def _get_or_create_conversation(
        self,
        user_id: int,
        conversation_id: int | None,
        first_query: str,
        paper_ids: list[int] | None,
    ) -> ResearchConversation:
        if conversation_id is not None:
            convo = self.db.scalar(
                select(ResearchConversation).where(
                    ResearchConversation.id == conversation_id,
                    ResearchConversation.user_id == user_id,
                )
            )
            if convo is None:
                raise NotFoundError(f"Conversation {conversation_id} not found")
            return convo

        title = first_query.strip()[:80] or "Research Session"
        convo = ResearchConversation(
            user_id=user_id,
            title=title,
            paper_ids_json=paper_ids,
        )
        self.db.add(convo)
        self.db.flush()
        return convo

    def _load_history_turns(
        self,
        conversation_id: int,
        max_messages: int = 8,
    ) -> list[tuple[str, str]]:
        rows = list(
            self.db.scalars(
                select(ResearchMessage)
                .where(ResearchMessage.conversation_id == conversation_id)
                .order_by(desc(ResearchMessage.id))
                .limit(max_messages)
            ).all()
        )
        rows.reverse()
        return [(row.role, row.content) for row in rows]

    def _has_sufficient_evidence(self, retrieval: HybridRetrievalResult) -> bool:
        if not retrieval.items:
            return False
        settings = get_settings()
        top_score = retrieval.items[0].rerank_score
        if top_score is not None and top_score < settings.RERANK_MIN_SCORE:
            return False
        return True

    def _persist_turn(
        self,
        user_id: int,
        conversation: ResearchConversation,
        user_query: str,
        answer: str,
        insufficient_evidence: bool,
        citations: list[dict[str, object]],
        evidence: list[dict[str, object]],
        trace: PipelineTrace,
    ) -> ResearchMessage:
        user_msg = ResearchMessage(
            conversation_id=conversation.id,
            role="user",
            content=user_query,
            insufficient_evidence=False,
        )
        assistant_msg = ResearchMessage(
            conversation_id=conversation.id,
            role="assistant",
            content=answer,
            insufficient_evidence=insufficient_evidence,
            citations_json=citations,
            evidence_json=evidence,
            pipeline_trace_json=trace.model_dump(),
            latency_ms=trace.latency_ms,
        )
        self.db.add(user_msg)
        self.db.add(assistant_msg)
        self.db.add(
            QueryLog(
                user_id=user_id,
                query_text=user_query,
                answer_preview=answer[:400],
                mode="rag",
                latency_ms=trace.latency_ms,
            )
        )
        self.db.commit()
        self.db.refresh(assistant_msg)
        return assistant_msg

    def answer_query(self, payload: RAGQueryRequest, user_id: int) -> RAGQueryResponse:
        """Execute full RAG pipeline synchronously and persist conversation turn."""
        start = time.perf_counter()
        preprocessed = preprocess_query(payload.query)
        rewritten = rewrite_query(preprocessed, llm_client=self.llm_client)

        retrieval = self.retrieval_service.retrieve(
            retrieval_query=rewritten,
            rerank_query=preprocessed.normalized_query,
            user_id=user_id,
            paper_ids=payload.paper_ids,
            section_name=payload.section_name,
            vector_top_k=payload.vector_top_k,
            bm25_top_k=payload.bm25_top_k,
            rerank_top_k=payload.rerank_top_k,
            use_reranker=True,
        )

        conversation = self._get_or_create_conversation(
            user_id=user_id,
            conversation_id=payload.conversation_id,
            first_query=preprocessed.normalized_query,
            paper_ids=payload.paper_ids,
        )
        history_turns = self._load_history_turns(conversation.id)
        evidence_items = _to_evidence_items(retrieval.items)

        if not self._has_sufficient_evidence(retrieval):
            latency_ms = int((time.perf_counter() - start) * 1000)
            trace = PipelineTrace(
                original_query=preprocessed.original_query,
                preprocessed_query=preprocessed.normalized_query,
                rewritten_query=rewritten,
                vector_hits_count=retrieval.vector_hits_count,
                bm25_hits_count=retrieval.bm25_hits_count,
                fused_candidates_count=retrieval.fused_candidates_count,
                reranked_count=len(retrieval.items),
                model_used=None,
                unverified_citations_stripped=[],
                latency_ms=latency_ms,
            )
            msg = self._persist_turn(
                user_id=user_id,
                conversation=conversation,
                user_query=preprocessed.normalized_query,
                answer=INSUFFICIENT_EVIDENCE_RESPONSE,
                insufficient_evidence=True,
                citations=[],
                evidence=[item.model_dump() for item in evidence_items],
                trace=trace,
            )
            return RAGQueryResponse(
                conversation_id=conversation.id,
                message_id=msg.id,
                answer=INSUFFICIENT_EVIDENCE_RESPONSE,
                insufficient_evidence=True,
                citations=[],
                evidence=evidence_items,
                trace=trace,
            )

        prompt = build_rag_prompt(
            question=preprocessed.normalized_query,
            candidates=retrieval.items,
            history_turns=history_turns,
        )
        raw_answer = self.llm_client.generate_text(
            system_instruction=RAG_SYSTEM_INSTRUCTION,
            user_prompt=prompt,
        )
        verification = verify_and_build_citations(raw_answer, retrieval.items)
        latency_ms = int((time.perf_counter() - start) * 1000)

        trace = PipelineTrace(
            original_query=preprocessed.original_query,
            preprocessed_query=preprocessed.normalized_query,
            rewritten_query=rewritten,
            vector_hits_count=retrieval.vector_hits_count,
            bm25_hits_count=retrieval.bm25_hits_count,
            fused_candidates_count=retrieval.fused_candidates_count,
            reranked_count=len(retrieval.items),
            model_used=getattr(self.llm_client, "last_model_used", None) or self.llm_client.model_name,
            unverified_citations_stripped=verification.unverified_citations_stripped,
            latency_ms=latency_ms,
        )
        msg = self._persist_turn(
            user_id=user_id,
            conversation=conversation,
            user_query=preprocessed.normalized_query,
            answer=verification.cleaned_answer,
            insufficient_evidence=verification.insufficient_evidence,
            citations=[c.model_dump() for c in verification.citations],
            evidence=[item.model_dump() for item in evidence_items],
            trace=trace,
        )

        return RAGQueryResponse(
            conversation_id=conversation.id,
            message_id=msg.id,
            answer=verification.cleaned_answer,
            insufficient_evidence=verification.insufficient_evidence,
            citations=verification.citations,
            evidence=evidence_items,
            trace=trace,
        )

    def stream_query(self, payload: RAGQueryRequest, user_id: int) -> Iterator[str]:
        """Stream SSE events across retrieval, reranking, LLM synthesis, and verification."""
        start = time.perf_counter()

        def sse(event: str, data: object) -> str:
            return f"event: {event}\ndata: {json.dumps(data)}\n\n"

        yield sse("stage", {"stage": "preprocessing", "label": "Preprocessing & rewriting query…"})
        preprocessed = preprocess_query(payload.query)
        rewritten = rewrite_query(preprocessed, llm_client=self.llm_client)

        yield sse(
            "stage",
            {"stage": "retrieving", "label": "Running parallel Vector + BM25 search…"},
        )
        try:
            retrieval = self.retrieval_service.retrieve(
                retrieval_query=rewritten,
                rerank_query=preprocessed.normalized_query,
                user_id=user_id,
                paper_ids=payload.paper_ids,
                section_name=payload.section_name,
                vector_top_k=payload.vector_top_k,
                bm25_top_k=payload.bm25_top_k,
                rerank_top_k=payload.rerank_top_k,
                use_reranker=True,
            )
            evidence_items = _to_evidence_items(retrieval.items)
            yield sse(
                "evidence",
                {
                    "rewritten_query": rewritten,
                    "vector_hits_count": retrieval.vector_hits_count,
                    "bm25_hits_count": retrieval.bm25_hits_count,
                    "fused_candidates_count": retrieval.fused_candidates_count,
                    "evidence": [item.model_dump() for item in evidence_items],
                },
            )

            conversation = self._get_or_create_conversation(
                user_id=user_id,
                conversation_id=payload.conversation_id,
                first_query=preprocessed.normalized_query,
                paper_ids=payload.paper_ids,
            )
            history_turns = self._load_history_turns(conversation.id)
        except AppError as exc:
            self.db.rollback()
            logger.warning("rag_stream_retrieval_error", error_code=exc.error_code)
            yield sse("error", {"error_code": exc.error_code, "message": exc.message})
            return
        except Exception as exc:
            self.db.rollback()
            logger.warning("rag_stream_setup_failed", error_type=type(exc).__name__)
            yield sse(
                "error",
                {
                    "error_code": "rag_retrieval_error",
                    "message": "Could not retrieve passages cleanly. Your paper data is safe; please retry.",
                },
            )
            return

        if not self._has_sufficient_evidence(retrieval):
            latency_ms = int((time.perf_counter() - start) * 1000)
            trace = PipelineTrace(
                original_query=preprocessed.original_query,
                preprocessed_query=preprocessed.normalized_query,
                rewritten_query=rewritten,
                vector_hits_count=retrieval.vector_hits_count,
                bm25_hits_count=retrieval.bm25_hits_count,
                fused_candidates_count=retrieval.fused_candidates_count,
                reranked_count=len(retrieval.items),
                model_used=None,
                unverified_citations_stripped=[],
                latency_ms=latency_ms,
            )
            msg = self._persist_turn(
                user_id=user_id,
                conversation=conversation,
                user_query=preprocessed.normalized_query,
                answer=INSUFFICIENT_EVIDENCE_RESPONSE,
                insufficient_evidence=True,
                citations=[],
                evidence=[item.model_dump() for item in evidence_items],
                trace=trace,
            )
            yield sse("token", {"text": INSUFFICIENT_EVIDENCE_RESPONSE})
            yield sse(
                "done",
                RAGQueryResponse(
                    conversation_id=conversation.id,
                    message_id=msg.id,
                    answer=INSUFFICIENT_EVIDENCE_RESPONSE,
                    insufficient_evidence=True,
                    citations=[],
                    evidence=evidence_items,
                    trace=trace,
                ).model_dump(),
            )
            return

        yield sse(
            "stage",
            {"stage": "generating", "label": "Synthesizing grounded answer with Gemini…"},
        )
        prompt = build_rag_prompt(
            question=preprocessed.normalized_query,
            candidates=retrieval.items,
            history_turns=history_turns,
        )
        collected_parts: list[str] = []
        try:
            for chunk in self.llm_client.stream_text(
                system_instruction=RAG_SYSTEM_INSTRUCTION,
                user_prompt=prompt,
            ):
                collected_parts.append(chunk)
                yield sse("token", {"text": chunk})
        except AppError as exc:
            self.db.rollback()
            logger.warning(
                "rag_stream_app_error",
                error_code=exc.error_code,
                conversation_id=conversation.id,
            )
            yield sse(
                "error",
                {
                    "error_code": exc.error_code,
                    "message": exc.message,
                    "conversation_id": conversation.id,
                },
            )
            return
        except Exception as exc:
            self.db.rollback()
            logger.warning(
                "rag_stream_unexpected_error",
                error_type=type(exc).__name__,
                conversation_id=conversation.id,
            )
            yield sse(
                "error",
                {
                    "error_code": "llm_temporarily_unavailable",
                    "message": TEMPORARY_UNAVAILABLE_MESSAGE,
                    "conversation_id": conversation.id,
                },
            )
            return

        raw_answer = "".join(collected_parts)
        yield sse("stage", {"stage": "verifying", "label": "Verifying citations against sources…"})
        verification = verify_and_build_citations(raw_answer, retrieval.items)
        latency_ms = int((time.perf_counter() - start) * 1000)
        trace = PipelineTrace(
            original_query=preprocessed.original_query,
            preprocessed_query=preprocessed.normalized_query,
            rewritten_query=rewritten,
            vector_hits_count=retrieval.vector_hits_count,
            bm25_hits_count=retrieval.bm25_hits_count,
            fused_candidates_count=retrieval.fused_candidates_count,
            reranked_count=len(retrieval.items),
            model_used=getattr(self.llm_client, "last_model_used", None) or self.llm_client.model_name,
            unverified_citations_stripped=verification.unverified_citations_stripped,
            latency_ms=latency_ms,
        )
        msg = self._persist_turn(
            user_id=user_id,
            conversation=conversation,
            user_query=preprocessed.normalized_query,
            answer=verification.cleaned_answer,
            insufficient_evidence=verification.insufficient_evidence,
            citations=[c.model_dump() for c in verification.citations],
            evidence=[item.model_dump() for item in evidence_items],
            trace=trace,
        )
        yield sse(
            "done",
            RAGQueryResponse(
                conversation_id=conversation.id,
                message_id=msg.id,
                answer=verification.cleaned_answer,
                insufficient_evidence=verification.insufficient_evidence,
                citations=verification.citations,
                evidence=evidence_items,
                trace=trace,
            ).model_dump(),
        )
