from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.embeddings.embedder import BGEEmbedder, get_embedder
from app.embeddings.qdrant_store import QdrantVectorStore, VectorSearchHit, get_qdrant_store
from app.models.paper import Paper
from app.retrieval.bm25_retriever import BM25Hit, BM25Retriever
from app.retrieval.fusion import FusedCandidate, reciprocal_rank_fusion
from app.retrieval.reranker import BGEReranker, get_reranker

logger = get_logger(__name__)


@dataclass
class HybridRetrievalResult:
    """Full output of parallel hybrid retrieval, RRF fusion, and reranking."""

    items: list[FusedCandidate]
    vector_hits_count: int
    bm25_hits_count: int
    fused_candidates_count: int


class HybridRetrievalService:
    """Executes parallel Vector + BM25 search, RRF fusion, and BGE cross-encoder reranking."""

    def __init__(
        self,
        db: Session,
        embedder: BGEEmbedder | None = None,
        vector_store: QdrantVectorStore | None = None,
        reranker: BGEReranker | None = None,
    ) -> None:
        self.db = db
        self.embedder = embedder or get_embedder()
        self.vector_store = vector_store or get_qdrant_store()
        self.reranker = reranker or get_reranker()

    def _run_vector_search(
        self,
        query: str,
        user_id: int,
        paper_ids: list[int] | None,
        section_name: str | None,
        limit: int,
    ) -> list[VectorSearchHit]:
        try:
            query_vec = self.embedder.embed_texts([query], is_query=True)[0]
            return self.vector_store.search(
                query_vector=query_vec,
                user_id=user_id,
                paper_ids=paper_ids,
                section_name=section_name,
                limit=limit,
            )
        except Exception as exc:
            logger.warning("hybrid_vector_branch_unavailable", error=str(exc))
            return []

    def retrieve(
        self,
        retrieval_query: str,
        rerank_query: str,
        user_id: int,
        paper_ids: list[int] | None = None,
        section_name: str | None = None,
        vector_top_k: int | None = None,
        bm25_top_k: int | None = None,
        rrf_top_k: int | None = None,
        rerank_top_k: int | None = None,
        use_reranker: bool = True,
    ) -> HybridRetrievalResult:
        """Run parallel dense vector + BM25 search, fuse via RRF, and rerank."""
        settings = get_settings()
        v_k = vector_top_k or settings.VECTOR_TOP_K
        b_k = bm25_top_k or settings.BM25_TOP_K
        f_k = rrf_top_k or settings.RRF_TOP_K
        r_k = rerank_top_k or settings.RERANK_TOP_K

        # Load scoped corpus & paper authors on the request thread before parallel execution
        bm25_retriever = BM25Retriever(self.db)
        corpus_rows = bm25_retriever.load_corpus(
            user_id=user_id,
            paper_ids=paper_ids,
            section_name=section_name,
        )
        authors_rows = self.db.execute(
            select(Paper.id, Paper.authors).where(Paper.user_id == user_id)
        ).all()
        authors_by_paper_id = {row.id: row.authors for row in authors_rows}

        with ThreadPoolExecutor(max_workers=2) as executor:
            vector_future = executor.submit(
                self._run_vector_search,
                retrieval_query,
                user_id,
                paper_ids,
                section_name,
                v_k,
            )
            bm25_future = executor.submit(
                BM25Retriever.score_corpus,
                retrieval_query,
                corpus_rows,
                b_k,
            )
            vector_hits: list[VectorSearchHit] = vector_future.result()
            bm25_hits: list[BM25Hit] = bm25_future.result()

        fused = reciprocal_rank_fusion(
            vector_hits=vector_hits,
            bm25_hits=bm25_hits,
            authors_by_paper_id=authors_by_paper_id,
            rrf_k=settings.RRF_K,
            top_k=f_k,
        )

        if use_reranker and fused:
            reranked = self.reranker.rerank(
                query=rerank_query,
                candidates=fused,
                top_k=r_k,
            )
        else:
            reranked = fused[:r_k]

        return HybridRetrievalResult(
            items=reranked,
            vector_hits_count=len(vector_hits),
            bm25_hits_count=len(bm25_hits),
            fused_candidates_count=len(fused),
        )
