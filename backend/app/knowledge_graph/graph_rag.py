from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.knowledge_graph.service import KnowledgeGraphService
from app.knowledge_graph.store import GraphStoreProtocol
from app.rag.citation_verifier import verify_and_build_citations
from app.rag.gemini_client import GeminiClient, get_gemini_client
from app.rag.prompt_builder import RAG_SYSTEM_INSTRUCTION, build_rag_prompt
from app.rag.query_processor import preprocess_query, rewrite_query
from app.retrieval.service import HybridRetrievalService
from app.schemas.graph import GraphRAGRequest, GraphRAGResponse
from app.schemas.rag import RetrievedEvidenceItem


class GraphRAGService:
    """Combines Knowledge Graph neighborhood traversal with Hybrid Vector+BM25 retrieval."""

    def __init__(
        self,
        db: Session,
        graph_service: KnowledgeGraphService | None = None,
        retrieval_service: HybridRetrievalService | None = None,
        llm_client: GeminiClient | None = None,
        graph_store: GraphStoreProtocol | None = None,
    ) -> None:
        self.db = db
        self.llm_client = llm_client or get_gemini_client()
        self.graph_service = graph_service or KnowledgeGraphService(
            db=db,
            graph_store=graph_store,
            llm_client=self.llm_client,
        )
        self.retrieval_service = retrieval_service or HybridRetrievalService(db=db)

    def query(self, payload: GraphRAGRequest, user_id: int) -> GraphRAGResponse:
        preprocessed = preprocess_query(payload.query)
        rewritten = rewrite_query(preprocessed, llm_client=self.llm_client)

        matched_entities, graph_paths, discovered_paper_ids = self.graph_service.search_graph(
            user_id=user_id,
            query=preprocessed.normalized_query,
            limit=8,
        )

        # Combine user-selected paper_ids with graph-discovered paper_ids when unrestricted
        scoped_paper_ids = payload.paper_ids
        if not scoped_paper_ids and discovered_paper_ids:
            scoped_paper_ids = discovered_paper_ids

        # Expand retrieval query with matched graph entity names for stronger hybrid recall
        entity_terms = " ".join(e.name for e in matched_entities[:5])
        augmented_query = f"{rewritten} {entity_terms}".strip()

        retrieval = self.retrieval_service.retrieve(
            retrieval_query=augmented_query,
            rerank_query=preprocessed.normalized_query,
            user_id=user_id,
            paper_ids=scoped_paper_ids,
            rerank_top_k=payload.rerank_top_k,
            use_reranker=True,
        )

        # Also pull fallback corpus hits across all papers if graph-scoped retrieval returned 0
        if not retrieval.items and scoped_paper_ids and not payload.paper_ids:
            retrieval = self.retrieval_service.retrieve(
                retrieval_query=augmented_query,
                rerank_query=preprocessed.normalized_query,
                user_id=user_id,
                paper_ids=None,
                rerank_top_k=payload.rerank_top_k,
                use_reranker=True,
            )

        evidence_items = [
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
            for c in retrieval.items
        ]

        settings = get_settings()
        top_score = retrieval.items[0].rerank_score if retrieval.items else None
        weak_evidence = (
            not matched_entities
            and top_score is not None
            and top_score < settings.RERANK_MIN_SCORE
        )
        if not retrieval.items or weak_evidence:
            return GraphRAGResponse(
                query=preprocessed.normalized_query,
                answer=(
                    "Insufficient evidence in the uploaded papers and knowledge graph "
                    "to answer this question reliably."
                ),
                insufficient_evidence=True,
                matched_entities=matched_entities,
                graph_paths=graph_paths,
                graph_discovered_paper_ids=discovered_paper_ids,
                citations=[],
                evidence=evidence_items if retrieval.items else [],
            )

        graph_context_lines = [
            f"- ({p.source_name}) -[{p.relation_type}]-> ({p.target_name} [{p.target_label}])"
            for p in graph_paths[:12]
        ]
        base_prompt = build_rag_prompt(
            question=preprocessed.normalized_query,
            candidates=retrieval.items,
        )
        graph_block = (
            "\n".join(graph_context_lines)
            if graph_context_lines
            else "No direct graph paths matched."
        )
        full_prompt = (
            "Knowledge Graph Relationship Context:\n"
            + graph_block
            + "\n\n"
            + base_prompt
        )

        raw_answer = self.llm_client.generate_text(
            system_instruction=RAG_SYSTEM_INSTRUCTION,
            user_prompt=full_prompt,
        )
        verification = verify_and_build_citations(raw_answer, retrieval.items)

        return GraphRAGResponse(
            query=preprocessed.normalized_query,
            answer=verification.cleaned_answer,
            insufficient_evidence=verification.insufficient_evidence,
            matched_entities=matched_entities,
            graph_paths=graph_paths,
            graph_discovered_paper_ids=discovered_paper_ids,
            citations=verification.citations,
            evidence=evidence_items,
        )
