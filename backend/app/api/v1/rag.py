from fastapi import APIRouter, status
from fastapi.responses import StreamingResponse
from sqlalchemy import desc, select
from sqlalchemy.orm import selectinload

from app.api.deps import DbSession, WorkspaceUser
from app.core.exceptions import NotFoundError
from app.models.conversation import ResearchConversation
from app.rag.service import RAGPipelineService
from app.schemas.rag import (
    ConversationDetailResponse,
    ConversationSummaryResponse,
    RAGQueryRequest,
    RAGQueryResponse,
    RetrieveRequest,
    RetrieveResponse,
)

router = APIRouter(prefix="/rag", tags=["RAG Research Assistant"])


@router.post(
    "/retrieve",
    response_model=RetrieveResponse,
    summary="Execute hybrid retrieval (Vector + BM25 + RRF + BGE reranker)",
)
def retrieve_passages(
    payload: RetrieveRequest,
    db: DbSession,
    user: WorkspaceUser,
) -> RetrieveResponse:
    service = RAGPipelineService(db=db)
    return service.retrieve_only(payload=payload, user_id=user.id)


@router.post(
    "/query",
    response_model=RAGQueryResponse,
    summary="Ask a research question across selected or all papers with citation verification",
)
def ask_research_question(
    payload: RAGQueryRequest,
    db: DbSession,
    user: WorkspaceUser,
) -> RAGQueryResponse:
    service = RAGPipelineService(db=db)
    return service.answer_query(payload=payload, user_id=user.id)


@router.post(
    "/query/stream",
    summary="Stream RAG pipeline stages, Gemini synthesis tokens, and verified citations via SSE",
)
def stream_research_question(
    payload: RAGQueryRequest,
    db: DbSession,
    user: WorkspaceUser,
) -> StreamingResponse:
    service = RAGPipelineService(db=db)
    return StreamingResponse(
        service.stream_query(payload=payload, user_id=user.id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get(
    "/conversations",
    response_model=list[ConversationSummaryResponse],
    summary="List saved research assistant conversations",
)
def list_conversations(
    db: DbSession,
    user: WorkspaceUser,
) -> list[ConversationSummaryResponse]:
    rows = db.scalars(
        select(ResearchConversation)
        .where(ResearchConversation.user_id == user.id)
        .order_by(desc(ResearchConversation.updated_at))
    ).all()
    return [ConversationSummaryResponse.model_validate(row) for row in rows]


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationDetailResponse,
    summary="Load full message, citation, and evidence history for a conversation",
)
def get_conversation(
    conversation_id: int,
    db: DbSession,
    user: WorkspaceUser,
) -> ConversationDetailResponse:
    convo = db.scalar(
        select(ResearchConversation)
        .options(selectinload(ResearchConversation.messages))
        .where(
            ResearchConversation.id == conversation_id,
            ResearchConversation.user_id == user.id,
        )
    )
    if convo is None:
        raise NotFoundError(f"Conversation {conversation_id} not found")
    return ConversationDetailResponse.model_validate(convo)


@router.delete(
    "/conversations/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a saved research conversation",
)
def delete_conversation(
    conversation_id: int,
    db: DbSession,
    user: WorkspaceUser,
) -> None:
    convo = db.scalar(
        select(ResearchConversation).where(
            ResearchConversation.id == conversation_id,
            ResearchConversation.user_id == user.id,
        )
    )
    if convo is None:
        raise NotFoundError(f"Conversation {conversation_id} not found")
    db.delete(convo)
    db.commit()
