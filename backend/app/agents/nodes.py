from app.agents.state import ResearchAgentState
from app.agents.tools import ResearchToolkit
from app.core.exceptions import AppError
from app.rag.gemini_client import GeminiClient
from app.rag.service import RAGPipelineService
from app.schemas.agents import (
    DEFAULT_CORPUS_SCOPE_DISCLAIMER,
    ComparisonMatrixRow,
    ExplicitLimitationCluster,
    HypotheticalOpportunityItem,
    LiteratureReviewResult,
    ObservedPatternItem,
    PaperComparisonEntry,
    PaperComparisonResult,
    ResearchGapResult,
    ResearchQAResult,
    TopicThemeGroup,
    _LLMComparisonPayload,
    _LLMLiteratureReviewPayload,
    _LLMResearchGapPayload,
)
from app.schemas.rag import CitationItem, RAGQueryRequest

COMPARE_SYSTEM_INSTRUCTION = """You are ResearchIQ's Literature Review Matrix & Paper Comparison Agent.
Extract and compare each selected research paper ONLY from the numbered evidence passages.
For every paper in the input, populate objectives, methodology, algorithms, datasets,
evaluation_metrics, results, limitations, source_tags (e.g. ["S1", "S3"]), and
dimension-specific tag lists (objectives_source_tags, methodology_source_tags,
algorithms_source_tags, datasets_source_tags, metrics_source_tags, results_source_tags,
limitations_source_tags).
If a paper does not report a field, state "Not reported in retrieved passages" instead of guessing.
Respond with valid JSON matching the requested schema."""

REVIEW_SYSTEM_INSTRUCTION = """You are ResearchIQ's Literature Review Agent.
Synthesize the selected papers into thematic topic groups, compare existing approaches,
summarize research evolution, and produce a structured Markdown literature review.
Attach valid source_tags (e.g. ["S1", "S2"]) to every topic group and include inline [S#]
citations in full_review_markdown. Never cite any tag outside the provided passages.
Respond with valid JSON matching the schema."""

GAP_SYSTEM_INSTRUCTION = """You are ResearchIQ's Research Gap Analysis Agent.
Analyze ONLY the uploaded papers' retrieved passages and strictly separate:
1. explicit_limitations: Author-stated limitations and future work clustered by theme.
2. observed_cross_paper_patterns: Underexplored combinations, conflicting findings,
   or methodological concentrations observed strictly within these uploaded papers.
3. hypothetical_opportunities: Grounded future directions inferred from the themes above.
CRITICAL: Never claim any research gap is globally novel across all published literature;
frame every opportunity strictly relative to the uploaded corpus.
Attach accurate source_tags (e.g. ["S1", "S4"]) to every item.
Respond with valid JSON matching the schema."""


class AgentNodes:
    """Specialized LangGraph node implementations backed by shared retrieval and Gemini services."""

    def __init__(
        self,
        toolkit: ResearchToolkit,
        rag_service: RAGPipelineService,
        llm_client: GeminiClient,
    ) -> None:
        self.toolkit = toolkit
        self.rag_service = rag_service
        self.llm_client = llm_client

    def qa_node(self, state: ResearchAgentState) -> ResearchAgentState:
        """Agent 1: Grounded Research Q&A using the Phase 4 RAG pipeline."""
        try:
            paper_ids = state.get("paper_ids") or None
            response = self.rag_service.answer_query(
                payload=RAGQueryRequest(
                    query=state["query"],
                    conversation_id=state.get("conversation_id"),
                    paper_ids=paper_ids,
                ),
                user_id=state["user_id"],
            )
            qa_result = ResearchQAResult(
                answer=response.answer,
                insufficient_evidence=response.insufficient_evidence,
                citations=response.citations,
            )
            return {
                "qa_result": qa_result.model_dump(),
                "citations": response.citations,
                "evidence": response.evidence,
                "status": "completed",
                "error": None,
            }
        except AppError as exc:
            return {
                "status": "failed",
                "error": exc.message,
                "error_code": exc.error_code,
                "error_status": exc.status_code,
            }

    def compare_node(self, state: ResearchAgentState) -> ResearchAgentState:
        """Agent 2: Extract & compare 2-10 papers across 7 scholarly dimensions."""
        try:
            papers = self.toolkit.resolve_papers(
                user_id=state["user_id"],
                paper_ids=state.get("paper_ids") or None,
                min_papers=2,
                max_papers=10,
            )
            query = (
                state.get("query")
                or "objectives methodology algorithms datasets metrics results limitations"
            )
            evidence = self.toolkit.retrieve_per_paper_evidence(
                papers=papers,
                user_id=state["user_id"],
                query=f"objectives methodology algorithms datasets results limitations {query}",
                preferred_sections=(
                    "Abstract",
                    "Introduction",
                    "Methodology",
                    "Experiments",
                    "Results",
                    "Limitations",
                ),
                top_k_per_paper=5,
            )
            context, source_map = self.toolkit.build_numbered_context(papers, evidence)
            prompt = (
                f"{context}\n\nComparison Focus:\n{query}\n\n"
                f"Produce a structured comparison covering all {len(papers)} papers."
            )
            llm_out = self.llm_client.generate_structured(
                system_instruction=COMPARE_SYSTEM_INSTRUCTION,
                user_prompt=prompt,
                response_schema=_LLMComparisonPayload,
            )

            paper_by_id = {p.id: p for p in papers}
            llm_entry_by_id = {entry.paper_id: entry for entry in llm_out.papers}

            entries: list[PaperComparisonEntry] = []
            all_citations: list[CitationItem] = []

            for paper in papers:
                raw_entry = llm_entry_by_id.get(paper.id)
                if raw_entry is None:
                    entries.append(
                        PaperComparisonEntry(
                            paper_id=paper.id,
                            paper_title=paper.title,
                            authors=paper.authors,
                            publication_year=paper.publication_year,
                            objectives="Not reported in retrieved passages",
                            methodology="Not reported in retrieved passages",
                            results="Not reported in retrieved passages",
                            limitations="Not reported in retrieved passages",
                        )
                    )
                    continue

                item_citations = self.toolkit.resolve_source_tags(
                    raw_entry.source_tags, source_map
                )
                dim_tag_map = {
                    "Objectives": raw_entry.objectives_source_tags,
                    "Methodology": raw_entry.methodology_source_tags,
                    "Algorithms": raw_entry.algorithms_source_tags,
                    "Datasets": raw_entry.datasets_source_tags,
                    "Evaluation Metrics": raw_entry.metrics_source_tags,
                    "Results": raw_entry.results_source_tags,
                    "Limitations": raw_entry.limitations_source_tags,
                }
                dimension_citations: dict[str, list[CitationItem]] = {}
                for dim_name, dim_tags in dim_tag_map.items():
                    resolved_dim = (
                        self.toolkit.resolve_source_tags(dim_tags, source_map)
                        if dim_tags
                        else item_citations
                    )
                    dimension_citations[dim_name] = resolved_dim
                    all_citations.extend(resolved_dim)

                all_citations.extend(item_citations)
                entries.append(
                    PaperComparisonEntry(
                        paper_id=paper.id,
                        paper_title=paper_by_id[paper.id].title,
                        authors=paper_by_id[paper.id].authors,
                        publication_year=paper_by_id[paper.id].publication_year,
                        objectives=raw_entry.objectives,
                        methodology=raw_entry.methodology,
                        algorithms=raw_entry.algorithms,
                        datasets=raw_entry.datasets,
                        evaluation_metrics=raw_entry.evaluation_metrics,
                        results=raw_entry.results,
                        limitations=raw_entry.limitations,
                        citations=self.toolkit.deduplicate_citations(
                            [*item_citations, *[c for lst in dimension_citations.values() for c in lst]]
                        ),
                        dimension_citations=dimension_citations,
                    )
                )

            dimensions = [
                ("Objectives", lambda e: e.objectives),
                ("Methodology", lambda e: e.methodology),
                ("Algorithms", lambda e: ", ".join(e.algorithms) or "Not reported"),
                ("Datasets", lambda e: ", ".join(e.datasets) or "Not reported"),
                ("Evaluation Metrics", lambda e: ", ".join(e.evaluation_metrics) or "Not reported"),
                ("Results", lambda e: e.results),
                ("Limitations", lambda e: e.limitations),
            ]
            matrix = [
                ComparisonMatrixRow(
                    dimension=dim_name,
                    values_by_paper={str(e.paper_id): getter(e) for e in entries},
                    citations_by_paper={
                        str(e.paper_id): e.dimension_citations.get(dim_name, e.citations)
                        for e in entries
                    },
                )
                for dim_name, getter in dimensions
            ]
            unique_citations = self.toolkit.deduplicate_citations(all_citations)

            result = PaperComparisonResult(
                papers=entries,
                comparison_matrix=matrix,
                cross_paper_synthesis=llm_out.cross_paper_synthesis,
                citations=unique_citations,
            )
            return {
                "paper_ids": [p.id for p in papers],
                "comparison_result": result.model_dump(),
                "citations": unique_citations,
                "evidence": evidence,
                "status": "completed",
                "error": None,
            }
        except AppError as exc:
            return {
                "status": "failed",
                "error": exc.message,
                "error_code": exc.error_code,
                "error_status": exc.status_code,
            }

    def literature_review_node(self, state: ResearchAgentState) -> ResearchAgentState:
        """Agent 3: Group papers by topic and synthesize a structured literature review."""
        try:
            papers = self.toolkit.resolve_papers(
                user_id=state["user_id"],
                paper_ids=state.get("paper_ids") or None,
                min_papers=2,
                max_papers=10,
            )
            topic = state.get("topic") or state.get("query") or "Academic Literature Synthesis"
            evidence = self.toolkit.retrieve_per_paper_evidence(
                papers=papers,
                user_id=state["user_id"],
                query=f"themes approaches evolution findings {topic}",
                preferred_sections=(
                    "Abstract",
                    "Introduction",
                    "Related Work",
                    "Methodology",
                    "Results",
                    "Conclusion",
                ),
                top_k_per_paper=5,
            )
            context, source_map = self.toolkit.build_numbered_context(papers, evidence)
            prompt = (
                f"{context}\n\nLiterature Review Topic:\n{topic}\n\n"
                "Group papers by research theme, compare approaches, summarize evolution, "
                "and attach [S#] citations to claims."
            )
            llm_out = self.llm_client.generate_structured(
                system_instruction=REVIEW_SYSTEM_INSTRUCTION,
                user_prompt=prompt,
                response_schema=_LLMLiteratureReviewPayload,
            )

            paper_title_map = {p.id: p.title for p in papers}
            groups: list[TopicThemeGroup] = []
            all_citations: list[CitationItem] = []

            for grp in llm_out.topic_groups:
                valid_pids = [pid for pid in grp.paper_ids if pid in paper_title_map]
                grp_citations = self.toolkit.resolve_source_tags(grp.source_tags, source_map)
                all_citations.extend(grp_citations)
                groups.append(
                    TopicThemeGroup(
                        theme_name=grp.theme_name,
                        description=grp.description,
                        paper_ids=valid_pids,
                        paper_titles=[paper_title_map[pid] for pid in valid_pids],
                        key_findings=grp.key_findings,
                        citations=grp_citations,
                    )
                )

            unique_citations = self.toolkit.deduplicate_citations(all_citations)
            result = LiteratureReviewResult(
                topic=llm_out.topic or topic,
                executive_summary=llm_out.executive_summary,
                topic_groups=groups,
                approach_comparison=llm_out.approach_comparison,
                research_evolution=llm_out.research_evolution,
                full_review_markdown=llm_out.full_review_markdown,
                citations=unique_citations,
            )
            return {
                "paper_ids": [p.id for p in papers],
                "literature_review_result": result.model_dump(),
                "citations": unique_citations,
                "evidence": evidence,
                "status": "completed",
                "error": None,
            }
        except AppError as exc:
            return {
                "status": "failed",
                "error": exc.message,
                "error_code": exc.error_code,
                "error_status": exc.status_code,
            }

    def research_gaps_node(self, state: ResearchAgentState) -> ResearchAgentState:
        """Agent 4: Identify explicit limitations, cross-paper patterns, and opportunities."""
        try:
            papers = self.toolkit.resolve_papers(
                user_id=state["user_id"],
                paper_ids=state.get("paper_ids") or None,
                min_papers=2,
                max_papers=10,
            )
            focus = state.get("topic") or state.get("query") or "limitations future work conflicts"
            evidence = self.toolkit.retrieve_per_paper_evidence(
                papers=papers,
                user_id=state["user_id"],
                query=f"limitations future work threats to validity conflicting results {focus}",
                preferred_sections=(
                    "Limitations",
                    "Future Work",
                    "Conclusion",
                    "Results",
                    "Experiments",
                ),
                top_k_per_paper=5,
            )
            context, source_map = self.toolkit.build_numbered_context(papers, evidence)
            prompt = (
                f"{context}\n\nGap Analysis Focus:\n{focus}\n\n"
                "Extract explicit limitations, observed cross-paper patterns, and grounded "
                "hypothetical research opportunities without claiming global novelty."
            )
            llm_out = self.llm_client.generate_structured(
                system_instruction=GAP_SYSTEM_INSTRUCTION,
                user_prompt=prompt,
                response_schema=_LLMResearchGapPayload,
            )

            valid_paper_ids = {p.id for p in papers}
            all_citations: list[CitationItem] = []

            limitations: list[ExplicitLimitationCluster] = []
            for lim in llm_out.explicit_limitations:
                cits = self.toolkit.resolve_source_tags(lim.source_tags, source_map)
                all_citations.extend(cits)
                limitations.append(
                    ExplicitLimitationCluster(
                        cluster_theme=lim.cluster_theme,
                        description=lim.description,
                        supporting_paper_ids=[
                            pid for pid in lim.supporting_paper_ids if pid in valid_paper_ids
                        ],
                        citations=cits,
                    )
                )

            patterns: list[ObservedPatternItem] = []
            for pat in llm_out.observed_cross_paper_patterns:
                cits = self.toolkit.resolve_source_tags(pat.source_tags, source_map)
                all_citations.extend(cits)
                patterns.append(
                    ObservedPatternItem(
                        pattern_title=pat.pattern_title,
                        pattern_type=pat.pattern_type,
                        description=pat.description,
                        supporting_paper_ids=[
                            pid for pid in pat.supporting_paper_ids if pid in valid_paper_ids
                        ],
                        citations=cits,
                    )
                )

            opportunities: list[HypotheticalOpportunityItem] = []
            for opp in llm_out.hypothetical_opportunities:
                cits = self.toolkit.resolve_source_tags(opp.source_tags, source_map)
                all_citations.extend(cits)
                opportunities.append(
                    HypotheticalOpportunityItem(
                        opportunity_title=opp.opportunity_title,
                        rationale=opp.rationale,
                        grounded_in_limitation_themes=opp.grounded_in_limitation_themes,
                        proposed_direction=opp.proposed_direction,
                        corpus_scoped_caveat=DEFAULT_CORPUS_SCOPE_DISCLAIMER,
                        citations=cits,
                    )
                )

            unique_citations = self.toolkit.deduplicate_citations(all_citations)
            result = ResearchGapResult(
                scope_disclaimer=DEFAULT_CORPUS_SCOPE_DISCLAIMER,
                explicit_limitations=limitations,
                observed_cross_paper_patterns=patterns,
                hypothetical_opportunities=opportunities,
                citations=unique_citations,
            )
            return {
                "paper_ids": [p.id for p in papers],
                "research_gap_result": result.model_dump(),
                "citations": unique_citations,
                "evidence": evidence,
                "status": "completed",
                "error": None,
            }
        except AppError as exc:
            return {
                "status": "failed",
                "error": exc.message,
                "error_code": exc.error_code,
                "error_status": exc.status_code,
            }
