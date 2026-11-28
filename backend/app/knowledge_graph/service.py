from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.core.logging import get_logger
from app.knowledge_graph.extractor import extract_paper_graph_entities
from app.knowledge_graph.store import GraphStoreProtocol, get_graph_store
from app.models.paper import DocumentChunk, Paper, PaperStatus
from app.rag.gemini_client import GeminiClient, get_gemini_client
from app.schemas.graph import (
    EntityLabel,
    GraphExtractResponse,
    GraphNode,
    GraphNodeDetailResponse,
    GraphPathSummary,
    GraphStatusResponse,
    GraphViewResponse,
    SharedEntityItem,
)

logger = get_logger(__name__)


class KnowledgeGraphService:
    """Manages LLM entity extraction, validation, storage, exploration, and graph search."""

    def __init__(
        self,
        db: Session,
        graph_store: GraphStoreProtocol | None = None,
        llm_client: GeminiClient | None = None,
    ) -> None:
        self.db = db
        self.graph_store = graph_store or get_graph_store()
        self.llm_client = llm_client or get_gemini_client()

    def get_status(self, user_id: int) -> GraphStatusResponse:
        return self.graph_store.get_status(user_id=user_id)

    def extract_paper_to_graph(self, paper_id: int, user_id: int) -> GraphExtractResponse:
        """Extract entities & relationships from a paper and upsert into the Knowledge Graph."""
        paper = self.db.scalar(
            select(Paper).where(Paper.id == paper_id, Paper.user_id == user_id)
        )
        if paper is None:
            raise NotFoundError(f"Paper {paper_id} not found")

        chunks = self.db.scalars(
            select(DocumentChunk)
            .where(DocumentChunk.paper_id == paper.id)
            .order_by(DocumentChunk.chunk_index)
            .limit(12)
        ).all()
        section_snippets = [
            f"[{c.section_name} | p.{c.page_number}] {c.content}" for c in chunks
        ]

        existing_papers = self.db.scalars(
            select(Paper).where(Paper.user_id == user_id)
        ).all()

        try:
            validated = extract_paper_graph_entities(
                paper=paper,
                section_snippets=section_snippets,
                existing_papers=existing_papers,
                llm_client=self.llm_client,
            )
            nodes_upserted, edges_upserted = self.graph_store.upsert_paper_graph(validated)
            paper.graph_status = "indexed"
            paper.graph_error = None
            self.db.commit()

            counts_by_label: dict[str, int] = {"Paper": 1}
            for node in validated.entity_nodes:
                counts_by_label[node.label] = counts_by_label.get(node.label, 0) + 1

            logger.info(
                "paper_graph_extracted",
                paper_id=paper.id,
                nodes=nodes_upserted,
                edges=edges_upserted,
            )
            return GraphExtractResponse(
                paper_id=paper.id,
                paper_title=paper.title,
                nodes_upserted=nodes_upserted,
                edges_upserted=edges_upserted,
                entity_counts_by_label=counts_by_label,
                linked_paper_ids=validated.linked_paper_ids,
            )
        except Exception as exc:
            self.db.rollback()
            paper_row = self.db.scalar(select(Paper).where(Paper.id == paper_id))
            if paper_row is not None:
                paper_row.graph_status = "failed"
                paper_row.graph_error = str(exc)
                self.db.commit()
            raise

    def extract_all_processed_papers(self, user_id: int) -> list[GraphExtractResponse]:
        papers = self.db.scalars(
            select(Paper).where(
                Paper.user_id == user_id,
                Paper.status == PaperStatus.PROCESSED.value,
            )
        ).all()
        results: list[GraphExtractResponse] = []
        for paper in papers:
            results.append(self.extract_paper_to_graph(paper_id=paper.id, user_id=user_id))
        return results

    def get_graph_view(
        self,
        user_id: int,
        label_filter: EntityLabel | None = None,
        search: str | None = None,
    ) -> GraphViewResponse:
        return self.graph_store.get_graph_view(
            user_id=user_id,
            label_filter=label_filter,
            search=search,
        )

    def get_node_detail(self, user_id: int, node_id: str) -> GraphNodeDetailResponse:
        detail = self.graph_store.get_node_detail(user_id=user_id, node_id=node_id)
        if detail is None:
            raise NotFoundError(f"Graph node '{node_id}' not found")
        return detail

    def search_graph(
        self,
        user_id: int,
        query: str,
        limit: int = 8,
    ) -> tuple[list[GraphNode], list[GraphPathSummary], list[int]]:
        return self.graph_store.search_entities(user_id=user_id, query=query, limit=limit)

    def find_shared_entities(
        self,
        user_id: int,
        label: EntityLabel,
    ) -> list[SharedEntityItem]:
        return self.graph_store.find_shared_entities(user_id=user_id, label=label)

    def delete_paper(self, paper_id: int) -> None:
        self.graph_store.delete_paper(paper_id=paper_id)
