from fastapi import APIRouter

from app.api.v1 import (
    agents,
    auth,
    dashboard,
    embeddings,
    evaluation,
    graph,
    health,
    intelligence,
    papers,
    rag,
    workspace,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(dashboard.router)
api_router.include_router(papers.router)
api_router.include_router(embeddings.router)
api_router.include_router(rag.router)
api_router.include_router(agents.router)
api_router.include_router(intelligence.router)
api_router.include_router(workspace.router)
api_router.include_router(graph.router)
api_router.include_router(evaluation.router)
