import re

from app.agents.state import ResearchAgentState
from app.schemas.agents import RoutedAgentType

COMPARE_PATTERNS = re.compile(
    r"\b(compare|comparison|versus|vs\.?|difference|differences|"
    r"contrast|side[- ]by[- ]side|matrix)\b",
    re.IGNORECASE,
)
GAP_PATTERNS = re.compile(
    r"\b(gap|gaps|limitation|limitations|underexplored|future\s+work|contradict|conflict|missing|opportunity|opportunities)\b",
    re.IGNORECASE,
)
REVIEW_PATTERNS = re.compile(
    r"\b(literature\s+review|survey|thematic|research\s+evolution|state\s+of\s+the\s+art|synthesize\s+literature|taxonomy)\b",
    re.IGNORECASE,
)


def classify_query_intent(query: str) -> tuple[RoutedAgentType, str]:
    """Route a natural-language research prompt to the appropriate specialized agent."""
    if GAP_PATTERNS.search(query):
        return (
            "research_gaps",
            "Detected gap/limitation/contradiction/future-work intent in query.",
        )
    if REVIEW_PATTERNS.search(query):
        return (
            "literature_review",
            "Detected thematic survey or literature-review synthesis intent in query.",
        )
    if COMPARE_PATTERNS.search(query):
        return (
            "compare",
            "Detected multi-paper comparison intent in query.",
        )
    return (
        "qa",
        "Routed to grounded Research Q&A agent.",
    )


def route_query_node(state: ResearchAgentState) -> ResearchAgentState:
    """LangGraph router node selecting the specialized agent branch."""
    requested = state.get("task_type", "auto")
    if requested != "auto":
        return {
            "routed_agent": requested,
            "routing_reason": f"Explicitly requested '{requested}' workflow.",
        }

    routed, reason = classify_query_intent(state.get("query", ""))
    return {
        "routed_agent": routed,
        "routing_reason": reason,
    }
