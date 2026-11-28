import time
from typing import Literal

from langgraph.graph import END, START, StateGraph
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.agents.nodes import AgentNodes
from app.agents.router_node import route_query_node
from app.agents.state import ResearchAgentState
from app.agents.tools import ResearchToolkit
from app.core.exceptions import AppError, NotFoundError
from app.core.logging import get_logger
from app.models.agent_run import AgentWorkflowRun
from app.rag.gemini_client import GeminiClient, get_gemini_client
from app.rag.service import RAGPipelineService
from app.retrieval.service import HybridRetrievalService
from app.schemas.agents import (
    AgentRunSummaryResponse,
    AgentTaskType,
    AgentWorkflowRequest,
    AgentWorkflowResponse,
    LiteratureReviewResult,
    PaperComparisonResult,
    ResearchGapResult,
    ResearchQAResult,
)

logger = get_logger(__name__)


def _select_agent_branch(
    state: ResearchAgentState,
) -> Literal["qa_agent", "compare_agent", "literature_review_agent", "research_gaps_agent"]:
    routed = state.get("routed_agent", "qa")
    mapping: dict[
        str,
        Literal["qa_agent", "compare_agent", "literature_review_agent", "research_gaps_agent"],
    ] = {
        "qa": "qa_agent",
        "compare": "compare_agent",
        "literature_review": "literature_review_agent",
        "research_gaps": "research_gaps_agent",
    }
    return mapping.get(routed, "qa_agent")


def _check_node_outcome(state: ResearchAgentState) -> Literal["finalize", "error_handler"]:
    if state.get("status") == "failed" or state.get("error"):
        return "error_handler"
    return "finalize"


def _finalize_node(state: ResearchAgentState) -> ResearchAgentState:
    return {"status": "completed"}


def _error_handler_node(state: ResearchAgentState) -> ResearchAgentState:
    logger.warning(
        "agent_workflow_node_error",
        routed_agent=state.get("routed_agent"),
        error=state.get("error"),
        error_code=state.get("error_code"),
    )
    return {"status": "failed"}


def build_research_graph(nodes: AgentNodes):
    """Compile the coordinated LangGraph StateGraph across all 4 research agents."""
    graph = StateGraph(ResearchAgentState)

    graph.add_node("route_query", route_query_node)
    graph.add_node("qa_agent", nodes.qa_node)
    graph.add_node("compare_agent", nodes.compare_node)
    graph.add_node("literature_review_agent", nodes.literature_review_node)
    graph.add_node("research_gaps_agent", nodes.research_gaps_node)
    graph.add_node("finalize", _finalize_node)
    graph.add_node("error_handler", _error_handler_node)

    graph.add_edge(START, "route_query")
    graph.add_conditional_edges(
        "route_query",
        _select_agent_branch,
        {
            "qa_agent": "qa_agent",
            "compare_agent": "compare_agent",
            "literature_review_agent": "literature_review_agent",
            "research_gaps_agent": "research_gaps_agent",
        },
    )

    agent_nodes = (
        "qa_agent",
        "compare_agent",
        "literature_review_agent",
        "research_gaps_agent",
    )
    for node_name in agent_nodes:
        graph.add_conditional_edges(
            node_name,
            _check_node_outcome,
            {
                "finalize": "finalize",
                "error_handler": "error_handler",
            },
        )

    graph.add_edge("finalize", END)
    graph.add_edge("error_handler", END)
    return graph.compile()


class AgentOrchestratorService:
    """Executes coordinated LangGraph workflows and persists run history."""

    def __init__(
        self,
        db: Session,
        retrieval_service: HybridRetrievalService | None = None,
        llm_client: GeminiClient | None = None,
    ) -> None:
        self.db = db
        self.llm_client = llm_client or get_gemini_client()
        self.retrieval_service = retrieval_service or HybridRetrievalService(db=db)
        self.rag_service = RAGPipelineService(
            db=db,
            retrieval_service=self.retrieval_service,
            llm_client=self.llm_client,
        )
        self.toolkit = ResearchToolkit(db=db, retrieval_service=self.retrieval_service)
        self.nodes = AgentNodes(
            toolkit=self.toolkit,
            rag_service=self.rag_service,
            llm_client=self.llm_client,
        )
        self.graph = build_research_graph(self.nodes)

    def run_workflow(
        self,
        user_id: int,
        query: str,
        task_type: AgentTaskType = "auto",
        paper_ids: list[int] | None = None,
        topic: str | None = None,
    ) -> AgentWorkflowResponse:
        """Run the LangGraph router -> agent -> finalizer workflow and persist the run."""
        start = time.perf_counter()
        initial_state: ResearchAgentState = {
            "user_id": user_id,
            "task_type": task_type,
            "query": query.strip(),
            "paper_ids": paper_ids or [],
            "topic": topic,
            "status": "pending",
        }
        final_state: ResearchAgentState = self.graph.invoke(initial_state)
        latency_ms = int((time.perf_counter() - start) * 1000)

        routed_agent = final_state.get("routed_agent", "qa")
        routing_reason = final_state.get("routing_reason", "")
        resolved_paper_ids = final_state.get("paper_ids", paper_ids or [])

        if final_state.get("status") == "failed" or final_state.get("error"):
            err_msg = final_state.get("error") or "Agent workflow failed"
            err_code = final_state.get("error_code") or "agent_error"
            err_status = final_state.get("error_status") or 400
            self.db.add(
                AgentWorkflowRun(
                    user_id=user_id,
                    task_type=task_type,
                    routed_agent=routed_agent,
                    query=query,
                    paper_ids_json=resolved_paper_ids,
                    status="failed",
                    error_message=err_msg,
                    latency_ms=latency_ms,
                )
            )
            self.db.commit()
            raise AppError(message=err_msg, status_code=err_status, error_code=err_code)

        qa_res = (
            ResearchQAResult.model_validate(final_state["qa_result"])
            if final_state.get("qa_result")
            else None
        )
        compare_res = (
            PaperComparisonResult.model_validate(final_state["comparison_result"])
            if final_state.get("comparison_result")
            else None
        )
        review_res = (
            LiteratureReviewResult.model_validate(final_state["literature_review_result"])
            if final_state.get("literature_review_result")
            else None
        )
        gap_res = (
            ResearchGapResult.model_validate(final_state["research_gap_result"])
            if final_state.get("research_gap_result")
            else None
        )

        persisted_payload = (
            qa_res.model_dump()
            if qa_res
            else compare_res.model_dump()
            if compare_res
            else review_res.model_dump()
            if review_res
            else gap_res.model_dump()
            if gap_res
            else None
        )

        run_row = AgentWorkflowRun(
            user_id=user_id,
            task_type=task_type,
            routed_agent=routed_agent,
            query=query,
            paper_ids_json=resolved_paper_ids,
            status="completed",
            result_json=persisted_payload,
            latency_ms=latency_ms,
        )
        self.db.add(run_row)
        self.db.commit()
        self.db.refresh(run_row)

        return AgentWorkflowResponse(
            run_id=run_row.id,
            task_type=task_type,
            routed_agent=routed_agent,
            routing_reason=routing_reason,
            status="completed",
            paper_ids=resolved_paper_ids,
            latency_ms=latency_ms,
            qa_result=qa_res,
            comparison_result=compare_res,
            literature_review_result=review_res,
            research_gap_result=gap_res,
            citations=final_state.get("citations", []),
            evidence=final_state.get("evidence", []),
        )

    def run_from_request(
        self, user_id: int, payload: AgentWorkflowRequest
    ) -> AgentWorkflowResponse:
        return self.run_workflow(
            user_id=user_id,
            query=payload.query,
            task_type=payload.task_type,
            paper_ids=payload.paper_ids,
            topic=payload.topic,
        )

    def list_runs(
        self,
        user_id: int,
        routed_agent: str | None = None,
        limit: int = 20,
    ) -> list[AgentRunSummaryResponse]:
        stmt = select(AgentWorkflowRun).where(AgentWorkflowRun.user_id == user_id)
        if routed_agent:
            stmt = stmt.where(AgentWorkflowRun.routed_agent == routed_agent)
        rows = self.db.scalars(
            stmt.order_by(desc(AgentWorkflowRun.created_at)).limit(limit)
        ).all()
        return [AgentRunSummaryResponse.model_validate(row) for row in rows]

    def get_comparison_run(
        self,
        user_id: int,
        run_id: int,
    ) -> tuple[AgentWorkflowRun, PaperComparisonResult]:
        """Load and validate a persisted Paper Comparison / Literature Matrix run."""
        row = self.db.scalar(
            select(AgentWorkflowRun).where(
                AgentWorkflowRun.id == run_id,
                AgentWorkflowRun.user_id == user_id,
                AgentWorkflowRun.routed_agent == "compare",
            )
        )
        if row is None or row.result_json is None:
            raise NotFoundError(f"Comparison matrix run {run_id} was not found.")
        return row, PaperComparisonResult.model_validate(row.result_json)
