from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import DbSession, WorkspaceUser
from app.knowledge_graph.graph_rag import GraphRAGService
from app.knowledge_graph.service import KnowledgeGraphService
from app.schemas.graph import (
    EntityLabel,
    GraphExtractResponse,
    GraphNodeDetailResponse,
    GraphRAGRequest,
    GraphRAGResponse,
    GraphStatusResponse,
    GraphViewResponse,
    SharedEntityItem,
)

router = APIRouter(prefix="/graph", tags=["Knowledge Graph"])


@router.get(
    "/status",
    response_model=GraphStatusResponse,
    summary="Inspect Knowledge Graph connection and node/edge counts",
)
def get_graph_status(db: DbSession, user: WorkspaceUser) -> GraphStatusResponse:
    return KnowledgeGraphService(db=db).get_status(user_id=user.id)


@router.post(
    "/extract/{paper_id}",
    response_model=GraphExtractResponse,
    summary="Extract scholarly entities and relationships from a paper into the Knowledge Graph",
)
def extract_paper_graph(
    paper_id: int,
    db: DbSession,
    user: WorkspaceUser,
) -> GraphExtractResponse:
    return KnowledgeGraphService(db=db).extract_paper_to_graph(
        paper_id=paper_id,
        user_id=user.id,
    )


@router.post(
    "/extract-all",
    response_model=list[GraphExtractResponse],
    summary="Extract Knowledge Graph entities for all processed papers",
)
def extract_all_papers_graph(
    db: DbSession,
    user: WorkspaceUser,
) -> list[GraphExtractResponse]:
    return KnowledgeGraphService(db=db).extract_all_processed_papers(user_id=user.id)


@router.get(
    "/explore",
    response_model=GraphViewResponse,
    summary="Fetch nodes and edges for interactive Knowledge Graph visualization",
)
def explore_graph(
    db: DbSession,
    user: WorkspaceUser,
    label: Annotated[EntityLabel | None, Query()] = None,
    search: Annotated[str | None, Query(max_length=200)] = None,
) -> GraphViewResponse:
    return KnowledgeGraphService(db=db).get_graph_view(
        user_id=user.id,
        label_filter=label,
        search=search,
    )


@router.get(
    "/node/{node_id}",
    response_model=GraphNodeDetailResponse,
    summary="Inspect a Knowledge Graph node and its connected papers and entities",
)
def get_node_detail(
    node_id: str,
    db: DbSession,
    user: WorkspaceUser,
) -> GraphNodeDetailResponse:
    return KnowledgeGraphService(db=db).get_node_detail(user_id=user.id, node_id=node_id)


@router.get(
    "/shared",
    response_model=list[SharedEntityItem],
    summary="Discover datasets, algorithms, authors, or topics shared across multiple papers",
)
def get_shared_entities(
    db: DbSession,
    user: WorkspaceUser,
    label: Annotated[EntityLabel, Query()] = "Dataset",
) -> list[SharedEntityItem]:
    return KnowledgeGraphService(db=db).find_shared_entities(user_id=user.id, label=label)


@router.post(
    "/rag",
    response_model=GraphRAGResponse,
    summary="Execute Graph RAG combining Knowledge Graph relationships with hybrid vector search",
)
def run_graph_rag(
    payload: GraphRAGRequest,
    db: DbSession,
    user: WorkspaceUser,
) -> GraphRAGResponse:
    return GraphRAGService(db=db).query(payload=payload, user_id=user.id)
