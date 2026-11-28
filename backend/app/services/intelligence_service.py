from sqlalchemy import delete, desc, select
from sqlalchemy.orm import Session

from app.agents.tools import ResearchToolkit
from app.knowledge_graph.extractor import make_paper_node_id
from app.knowledge_graph.service import KnowledgeGraphService
from app.models.paper import Paper
from app.models.research_intelligence import (
    ContradictionAnalysisRun,
    PaperClaim,
    ReproducibilityReport,
)
from app.rag.citation_verifier import _make_snippet
from app.rag.gemini_client import GeminiClient, get_gemini_client
from app.retrieval.service import HybridRetrievalService
from app.schemas.intelligence import (
    ClaimEvidencePassage,
    ClaimExtractRequest,
    ClaimsExplorerResponse,
    ClaimsSummaryCounts,
    ContradictionAnalysisResponse,
    ContradictionAnalyzeRequest,
    ContradictionFindingItem,
    EmergingTopicItem,
    PaperClaimResponse,
    ReproducibilityAnalyzeRequest,
    ReproducibilityReportResponse,
    ResearchTimelineResponse,
    TimelineChartPoint,
    TimelinePaperItem,
    TimelineYearBucket,
    _LLMClaimsExtractionPayload,
    _LLMContradictionPayload,
    _LLMReproducibilityPayload,
)
from app.schemas.rag import CitationItem

CLAIMS_SYSTEM_INSTRUCTION = """You are ResearchIQ's Scientific Claim & Evidence Verification Agent.
Extract the core scientific, empirical, methodological, theoretical, and limitation claims
from the numbered evidence passages [S1], [S2], ... for the provided research papers.

For each claim:
- Assign the exact paper_id it originates from.
- Classify claim_type as one of: empirical, methodological, theoretical, limitation.
- Classify support_status strictly based on the retrieved evidence:
  - "supported": directly backed by concrete numbers, ablation findings, or explicit proof in [S#].
  - "uncertain": tentative, preliminary, qualitative-only, conditional, or lacks explicit verification metrics.
  - "unsupported": stated without quantitative or empirical evidence inside the retrieved passages.
- Set confidence_score between 0.0 and 1.0 reflecting evidential strength.
- Attach source_tags (e.g. ["S1", "S3"]) citing ONLY tags present in the input passages.
Respond with valid JSON matching the requested schema."""

CONTRADICTION_SYSTEM_INSTRUCTION = """You are ResearchIQ's Scientific Contradiction & Condition Analysis Agent.
Compare findings, methodologies, datasets, and experimental conditions across the numbered
evidence passages [S1], [S2], ... from the uploaded research papers.

CRITICAL SCIENTIFIC RULE:
- NEVER classify two differing results as a "true_contradiction" when the difference is
  explained by different datasets, different baselines, different hyperparameters, hardware,
  or different experimental conditions!
- Set experimental_conditions_match=true ONLY if both papers test under directly comparable
  datasets/tasks/conditions and still reach conflicting conclusions.
- Otherwise use finding_type="methodological_difference" or "dataset_or_setting_variance"
  with experimental_conditions_match=false and explain the conditioning difference clearly.
- Attach valid source_tags (e.g. ["S1", "S4"]) citing ONLY provided passages.
Respond with valid JSON matching the requested schema."""

REPRODUCIBILITY_SYSTEM_INSTRUCTION = """You are ResearchIQ's Reproducibility Audit Agent.
Inspect ONLY the numbered evidence passages [S1], [S2], ... for each target paper and extract:
- datasets: benchmark names, dataset versions, or split sizes reported.
- model_configs: architectures, backbone models, parameter counts, prompt/chunk configs.
- hyperparameters: learning rate, batch size, top_k, temperature, epochs, random seeds, thresholds.
- metrics: exact evaluation metrics used (MRR@10, Recall@k, F1, RAGAS Faithfulness, etc.).
- experimental_settings: hardware (GPU/CPU), software libraries, train/test splits, runtime setup.
- missing_details: concrete methodological/experimental parameters NOT specified in the passages.
- code_available / code_reference: whether GitHub/code repository URL or artifact availability is referenced.
- dataset_links_referenced / dataset_reference: whether public datasets, DOIs, or URLs are referenced.
- source_tags: valid [S#] citations supporting extracted details.
Never invent parameters missing from the passages. Respond with valid JSON."""


class ResearchIntelligenceService:
    """Service layer for advanced research intelligence workflows built on shared RAG & graph tools."""

    def __init__(
        self,
        db: Session,
        retrieval_service: HybridRetrievalService | None = None,
        llm_client: GeminiClient | None = None,
    ) -> None:
        self.db = db
        self._retrieval_service = retrieval_service
        self._llm_client = llm_client
        self._toolkit: ResearchToolkit | None = None

    @property
    def retrieval_service(self) -> HybridRetrievalService:
        if self._retrieval_service is None:
            self._retrieval_service = HybridRetrievalService(db=self.db)
        return self._retrieval_service

    @property
    def llm_client(self) -> GeminiClient:
        if self._llm_client is None:
            self._llm_client = get_gemini_client()
        return self._llm_client

    @property
    def toolkit(self) -> ResearchToolkit:
        if self._toolkit is None:
            self._toolkit = ResearchToolkit(
                db=self.db,
                retrieval_service=self.retrieval_service,
            )
        return self._toolkit

    @staticmethod
    def _build_claims_summary(items: list[PaperClaimResponse]) -> ClaimsSummaryCounts:
        return ClaimsSummaryCounts(
            total=len(items),
            supported=sum(1 for c in items if c.support_status == "supported"),
            uncertain=sum(1 for c in items if c.support_status == "uncertain"),
            unsupported=sum(1 for c in items if c.support_status == "unsupported"),
        )

    @staticmethod
    def _to_claim_response(row: PaperClaim, paper: Paper) -> PaperClaimResponse:
        passages = [
            ClaimEvidencePassage.model_validate(item)
            for item in (row.evidence_passages_json or [])
        ]
        return PaperClaimResponse(
            id=row.id,
            paper_id=row.paper_id,
            paper_title=paper.title,
            authors=paper.authors,
            publication_year=paper.publication_year,
            claim_text=row.claim_text,
            claim_type=row.claim_type,  # type: ignore[arg-type]
            support_status=row.support_status,  # type: ignore[arg-type]
            confidence_score=row.confidence_score,
            rationale=row.rationale,
            page_number=row.page_number,
            section_name=row.section_name,
            evidence_passages=passages,
            created_at=row.created_at,
        )

    def extract_claims(
        self,
        user_id: int,
        payload: ClaimExtractRequest,
    ) -> ClaimsExplorerResponse:
        """Extract claims across 1-10 processed papers and verify supporting passages."""
        papers = self.toolkit.resolve_papers(
            user_id=user_id,
            paper_ids=payload.paper_ids,
            min_papers=1,
            max_papers=10,
        )
        paper_by_id = {p.id: p for p in papers}
        query = (
            payload.focus_query.strip()
            if payload.focus_query and payload.focus_query.strip()
            else "core scientific claims experimental results methodology hypotheses limitations"
        )

        evidence = self.toolkit.retrieve_per_paper_evidence(
            papers=papers,
            user_id=user_id,
            query=query,
            preferred_sections=(
                "Abstract",
                "Introduction",
                "Methodology",
                "Experiments",
                "Results",
                "Discussion",
                "Conclusion",
                "Limitations",
            ),
            top_k_per_paper=6,
        )
        context, source_map = self.toolkit.build_numbered_context(papers, evidence)

        prompt = (
            f"{context}\n\nVerification Focus:\n{query}\n\n"
            f"Extract 2 to 5 high-signal research claims per paper across these {len(papers)} paper(s), "
            f"grounding every supported or uncertain claim with exact [S#] source tags."
        )
        llm_out = self.llm_client.generate_structured(
            system_instruction=CLAIMS_SYSTEM_INSTRUCTION,
            user_prompt=prompt,
            response_schema=_LLMClaimsExtractionPayload,
        )

        target_paper_ids = [p.id for p in papers]
        self.db.execute(
            delete(PaperClaim).where(
                PaperClaim.user_id == user_id,
                PaperClaim.paper_id.in_(target_paper_ids),
            )
        )

        created_rows: list[PaperClaim] = []
        for raw in llm_out.claims:
            paper = paper_by_id.get(raw.paper_id)
            if paper is None:
                continue

            resolved_citations = self.toolkit.resolve_source_tags(raw.source_tags, source_map)
            # Prioritize passages belonging to the target paper
            paper_citations = [c for c in resolved_citations if c.paper_id == paper.id]
            selected_citations = paper_citations or resolved_citations

            passages: list[ClaimEvidencePassage] = [
                ClaimEvidencePassage(
                    chunk_id=c.chunk_id,
                    paper_id=c.paper_id,
                    paper_title=c.paper_title,
                    page_number=c.page_number,
                    section_name=c.section_name,
                    snippet=c.snippet,
                    rerank_score=c.rerank_score,
                    verified=True,
                )
                for c in selected_citations
            ]

            # Fallback verification search inside paper chunks if LLM provided invalid/missing tags
            if not passages:
                fallback = self.retrieval_service.retrieve(
                    retrieval_query=raw.claim_text,
                    rerank_query=raw.claim_text,
                    user_id=user_id,
                    paper_ids=[paper.id],
                    rerank_top_k=2,
                    use_reranker=True,
                )
                for item in fallback.items:
                    passages.append(
                        ClaimEvidencePassage(
                            chunk_id=item.chunk_id,
                            paper_id=item.paper_id,
                            paper_title=item.paper_title,
                            page_number=item.page_number,
                            section_name=item.section_name,
                            snippet=_make_snippet(item.content),
                            rerank_score=item.rerank_score,
                            verified=True,
                        )
                    )

            support_status = raw.support_status
            confidence = float(raw.confidence_score)
            rationale = raw.rationale.strip()

            if not passages:
                support_status = "unsupported"
                confidence = min(confidence, 0.25)
                if "no verified" not in rationale.lower():
                    rationale = (
                        f"{rationale} (Verification note: no supporting passage found in paper chunks.)"
                    ).strip()
            elif support_status == "supported" and not any(
                p.paper_id == paper.id for p in passages
            ):
                support_status = "uncertain"
                confidence = min(confidence, 0.55)

            primary_passage = next((p for p in passages if p.paper_id == paper.id), None)
            if primary_passage is None and passages:
                primary_passage = passages[0]

            row = PaperClaim(
                user_id=user_id,
                paper_id=paper.id,
                claim_text=raw.claim_text.strip(),
                claim_type=raw.claim_type,
                support_status=support_status,
                confidence_score=round(confidence, 3),
                rationale=rationale,
                page_number=primary_passage.page_number if primary_passage else None,
                section_name=primary_passage.section_name if primary_passage else None,
                evidence_passages_json=[p.model_dump() for p in passages],
            )
            self.db.add(row)
            created_rows.append(row)

        self.db.commit()
        for row in created_rows:
            self.db.refresh(row)

        response_items = [
            self._to_claim_response(row, paper_by_id[row.paper_id]) for row in created_rows
        ]
        return ClaimsExplorerResponse(
            claims=response_items,
            summary=self._build_claims_summary(response_items),
            analyzed_paper_ids=target_paper_ids,
        )

    def list_claims(
        self,
        user_id: int,
        paper_id: int | None = None,
        support_status: str | None = None,
    ) -> ClaimsExplorerResponse:
        """List stored claims filtered optionally by paper_id or support_status."""
        stmt = (
            select(PaperClaim, Paper)
            .join(Paper, PaperClaim.paper_id == Paper.id)
            .where(PaperClaim.user_id == user_id)
        )
        if paper_id is not None:
            stmt = stmt.where(PaperClaim.paper_id == paper_id)
        if support_status is not None:
            stmt = stmt.where(PaperClaim.support_status == support_status)

        rows = self.db.execute(stmt.order_by(desc(PaperClaim.created_at), PaperClaim.id)).all()
        items = [self._to_claim_response(claim_row, paper_row) for claim_row, paper_row in rows]
        analyzed_ids = list(dict.fromkeys(item.paper_id for item in items))
        return ClaimsExplorerResponse(
            claims=items,
            summary=self._build_claims_summary(items),
            analyzed_paper_ids=analyzed_ids,
        )

    @staticmethod
    def _to_contradiction_response(
        row: ContradictionAnalysisRun,
    ) -> ContradictionAnalysisResponse:
        findings = [
            ContradictionFindingItem.model_validate(item)
            for item in (row.findings_json or [])
        ]
        citations = [CitationItem.model_validate(c) for c in (row.citations_json or [])]
        true_count = sum(1 for f in findings if f.is_true_contradiction)
        cond_count = sum(1 for f in findings if not f.is_true_contradiction)
        return ContradictionAnalysisResponse(
            id=row.id,
            focus_topic=row.focus_topic,
            paper_ids=list(row.paper_ids_json or []),
            summary=row.summary,
            true_contradictions_count=true_count,
            conditional_differences_count=cond_count,
            findings=findings,
            citations=citations,
            created_at=row.created_at,
        )

    def analyze_contradictions(
        self,
        user_id: int,
        payload: ContradictionAnalyzeRequest,
    ) -> ContradictionAnalysisResponse:
        """Compare findings across 2-10 papers while separating true contradictions from condition variance."""
        papers = self.toolkit.resolve_papers(
            user_id=user_id,
            paper_ids=payload.paper_ids,
            min_papers=2,
            max_papers=10,
        )
        paper_by_id = {p.id: p for p in papers}
        query = (
            payload.focus_topic.strip()
            if payload.focus_topic and payload.focus_topic.strip()
            else "conflicting experimental results methodologies datasets hyperparameters conditions"
        )

        evidence = self.toolkit.retrieve_per_paper_evidence(
            papers=papers,
            user_id=user_id,
            query=query,
            preferred_sections=(
                "Methodology",
                "Experiments",
                "Results",
                "Discussion",
                "Limitations",
                "Conclusion",
            ),
            top_k_per_paper=6,
        )
        context, source_map = self.toolkit.build_numbered_context(papers, evidence)
        prompt = (
            f"{context}\n\nAnalysis Focus:\n{query}\n\n"
            f"Compare findings across these {len(papers)} papers. Distinguish genuine "
            "contradictions under matching conditions from variances caused by different datasets, "
            "metrics, or experimental settings."
        )
        llm_out = self.llm_client.generate_structured(
            system_instruction=CONTRADICTION_SYSTEM_INSTRUCTION,
            user_prompt=prompt,
            response_schema=_LLMContradictionPayload,
        )

        validated_findings: list[ContradictionFindingItem] = []
        all_citations: list[CitationItem] = []

        for raw in llm_out.findings:
            paper_a = paper_by_id.get(raw.paper_a_id)
            paper_b = paper_by_id.get(raw.paper_b_id)
            if paper_a is None or paper_b is None or paper_a.id == paper_b.id:
                continue

            item_citations = self.toolkit.resolve_source_tags(raw.source_tags, source_map)
            all_citations.extend(item_citations)

            finding_type = raw.finding_type
            conditions_match = bool(raw.experimental_conditions_match)
            explanation = raw.explanation.strip()

            # Deterministic scientific guardrail: never claim a true contradiction
            # if experimental conditions/datasets do not match.
            if not conditions_match and finding_type == "true_contradiction":
                finding_type = "dataset_or_setting_variance"
                if "experimental conditions" not in explanation.lower():
                    explanation = (
                        f"{explanation} Reclassified as setting variance because experimental "
                        "conditions differ across the compared papers."
                    ).strip()

            is_true_contradiction = finding_type == "true_contradiction" and conditions_match

            validated_findings.append(
                ContradictionFindingItem(
                    topic=raw.topic.strip(),
                    finding_type=finding_type,
                    is_true_contradiction=is_true_contradiction,
                    paper_a_id=paper_a.id,
                    paper_a_title=paper_a.title,
                    paper_a_claim=raw.paper_a_claim.strip(),
                    paper_a_conditions=raw.paper_a_conditions.strip(),
                    paper_b_id=paper_b.id,
                    paper_b_title=paper_b.title,
                    paper_b_claim=raw.paper_b_claim.strip(),
                    paper_b_conditions=raw.paper_b_conditions.strip(),
                    experimental_conditions_match=conditions_match,
                    explanation=explanation,
                    citations=item_citations,
                )
            )

        unique_citations = self.toolkit.deduplicate_citations(all_citations)
        row = ContradictionAnalysisRun(
            user_id=user_id,
            focus_topic=payload.focus_topic.strip() if payload.focus_topic else None,
            paper_ids_json=[p.id for p in papers],
            summary=llm_out.summary.strip(),
            findings_json=[f.model_dump() for f in validated_findings],
            citations_json=[c.model_dump() for c in unique_citations],
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return self._to_contradiction_response(row)

    def list_contradiction_analyses(
        self,
        user_id: int,
        limit: int = 20,
    ) -> list[ContradictionAnalysisResponse]:
        """List saved contradiction detection runs for a workspace."""
        rows = self.db.scalars(
            select(ContradictionAnalysisRun)
            .where(ContradictionAnalysisRun.user_id == user_id)
            .order_by(desc(ContradictionAnalysisRun.created_at), desc(ContradictionAnalysisRun.id))
            .limit(limit)
        ).all()
        return [self._to_contradiction_response(row) for row in rows]

    def get_research_timeline(
        self,
        user_id: int,
        topic: str | None = None,
        year_from: int | None = None,
        year_to: int | None = None,
    ) -> ResearchTimelineResponse:
        """Build chronological timeline, landmark paper rankings, and emerging topics from real paper metadata and Knowledge Graph links."""
        papers = self.db.scalars(
            select(Paper)
            .where(Paper.user_id == user_id)
            .order_by(Paper.publication_year.asc(), Paper.created_at.desc())
        ).all()

        graph_view = KnowledgeGraphService(db=self.db).get_graph_view(user_id=user_id)
        node_by_id = {n.node_id: n for n in graph_view.nodes}

        # Map each paper_id -> graph connections
        degree_by_paper: dict[int, int] = {}
        incoming_by_paper: dict[int, int] = {}
        topics_by_paper: dict[int, list[str]] = {}
        algos_by_paper: dict[int, list[str]] = {}
        datasets_by_paper: dict[int, list[str]] = {}
        topic_node_ids: dict[str, str] = {}

        paper_node_to_pid = {make_paper_node_id(p.id): p.id for p in papers}

        for edge in graph_view.edges:
            if edge.target_id in paper_node_to_pid and edge.relation_type in {"CITES", "EXTENDS"}:
                pid = paper_node_to_pid[edge.target_id]
                incoming_by_paper[pid] = incoming_by_paper.get(pid, 0) + 1

            for end_node_id, other_node_id in (
                (edge.source_id, edge.target_id),
                (edge.target_id, edge.source_id),
            ):
                if end_node_id not in paper_node_to_pid:
                    continue
                pid = paper_node_to_pid[end_node_id]
                degree_by_paper[pid] = degree_by_paper.get(pid, 0) + 1
                other = node_by_id.get(other_node_id)
                if other is None:
                    continue
                if other.label == "ResearchTopic":
                    topics_by_paper.setdefault(pid, [])
                    if other.name not in topics_by_paper[pid]:
                        topics_by_paper[pid].append(other.name)
                    topic_node_ids.setdefault(other.name.lower(), other.node_id)
                elif other.label == "Algorithm":
                    algos_by_paper.setdefault(pid, [])
                    if other.name not in algos_by_paper[pid]:
                        algos_by_paper[pid].append(other.name)
                elif other.label == "Dataset":
                    datasets_by_paper.setdefault(pid, [])
                    if other.name not in datasets_by_paper[pid]:
                        datasets_by_paper[pid].append(other.name)

        timeline_items: list[TimelinePaperItem] = []
        topic_filter = topic.strip().lower() if topic and topic.strip() else None

        for p in papers:
            if year_from is not None and (p.publication_year is None or p.publication_year < year_from):
                continue
            if year_to is not None and (p.publication_year is None or p.publication_year > year_to):
                continue

            paper_topics = list(topics_by_paper.get(p.id, []))
            if not paper_topics and p.keywords:
                paper_topics = [str(kw).strip() for kw in p.keywords if str(kw).strip()][:5]

            if topic_filter and not any(topic_filter in t.lower() for t in paper_topics):
                continue

            deg = degree_by_paper.get(p.id, 0)
            inc = incoming_by_paper.get(p.id, 0)
            score = round(
                deg * 1.5
                + inc * 3.0
                + (2.0 if p.status == "processed" else 0.0)
                + min(p.indexed_chunks_count, 20) * 0.1,
                2,
            )
            timeline_items.append(
                TimelinePaperItem(
                    paper_id=p.id,
                    title=p.title,
                    authors=p.authors,
                    publication_year=p.publication_year,
                    venue=p.venue,
                    doi=p.doi,
                    status=p.status,
                    graph_node_id=make_paper_node_id(p.id),
                    graph_degree=deg,
                    incoming_links=inc,
                    importance_score=score,
                    is_landmark=False,
                    topics=paper_topics,
                    algorithms=algos_by_paper.get(p.id, []),
                    datasets=datasets_by_paper.get(p.id, []),
                )
            )

        ranked_for_landmark = sorted(
            timeline_items,
            key=lambda item: (item.importance_score, item.graph_degree, item.paper_id),
            reverse=True,
        )
        landmark_ids = {
            item.paper_id
            for item in ranked_for_landmark[: min(3, len(ranked_for_landmark))]
            if item.importance_score > 0
        }
        for item in timeline_items:
            if item.paper_id in landmark_ids:
                item.is_landmark = True

        dated_years = [item.publication_year for item in timeline_items if item.publication_year]
        min_year = min(dated_years) if dated_years else None
        max_year = max(dated_years) if dated_years else None

        buckets_map: dict[int | None, list[TimelinePaperItem]] = {}
        for item in timeline_items:
            buckets_map.setdefault(item.publication_year, []).append(item)

        sorted_keys = sorted([k for k in buckets_map if k is not None])
        ordered_keys: list[int | None] = [*sorted_keys]
        if None in buckets_map:
            ordered_keys.append(None)

        year_groups: list[TimelineYearBucket] = []
        yearly_series: list[TimelineChartPoint] = []
        for year_key in ordered_keys:
            group_papers = sorted(
                buckets_map[year_key],
                key=lambda x: x.importance_score,
                reverse=True,
            )
            bucket_topics = list(dict.fromkeys(t for p in group_papers for t in p.topics))
            bucket_algos = list(dict.fromkeys(a for p in group_papers for a in p.algorithms))
            label = str(year_key) if year_key is not None else "Undated"
            year_groups.append(
                TimelineYearBucket(
                    year=year_key,
                    label=label,
                    paper_count=len(group_papers),
                    topics=bucket_topics,
                    algorithms=bucket_algos,
                    papers=group_papers,
                )
            )
            if year_key is not None:
                yearly_series.append(
                    TimelineChartPoint(
                        year_label=label,
                        papers_count=len(group_papers),
                        topics_count=len(bucket_topics),
                        methods_count=len(bucket_algos),
                    )
                )

        # Emerging topics derived strictly from paper years + graph/keyword topics
        topic_acc: dict[str, dict[str, object]] = {}
        for item in timeline_items:
            for topic_name in item.topics:
                key = topic_name.strip().lower()
                if not key:
                    continue
                slot = topic_acc.setdefault(
                    key,
                    {"display": topic_name.strip(), "years": [], "paper_ids": []},
                )
                years_list = slot["years"]
                pids_list = slot["paper_ids"]
                assert isinstance(years_list, list) and isinstance(pids_list, list)
                if item.paper_id not in pids_list:
                    pids_list.append(item.paper_id)
                if item.publication_year is not None:
                    years_list.append(item.publication_year)

        emerging_topics: list[EmergingTopicItem] = []
        for key, slot in topic_acc.items():
            years_list = slot["years"]
            pids_list = slot["paper_ids"]
            assert isinstance(years_list, list) and isinstance(pids_list, list)
            first_y = min(years_list) if years_list else None
            latest_y = max(years_list) if years_list else None
            if max_year is not None and years_list:
                recent_cutoff = max(max_year - 1, min_year or max_year)
                recent_hits = sum(1 for y in years_list if y >= recent_cutoff)
                recent_share = round(recent_hits / len(years_list), 2)
            else:
                recent_share = 0.0

            if latest_y is not None and max_year is not None and (
                (first_y is not None and first_y >= max_year - 1) or recent_share >= 0.7
            ):
                trend = "emerging"
            elif recent_share >= 0.45:
                trend = "growing"
            else:
                trend = "established"

            emerging_topics.append(
                EmergingTopicItem(
                    topic=str(slot["display"]),
                    trend=trend,
                    paper_count=len(pids_list),
                    first_year=first_y,
                    latest_year=latest_y,
                    recent_share=recent_share,
                    paper_ids=pids_list,
                    graph_node_id=topic_node_ids.get(key),
                )
            )

        emerging_topics.sort(
            key=lambda t: (t.trend == "emerging", t.paper_count, t.latest_year or 0),
            reverse=True,
        )

        return ResearchTimelineResponse(
            total_papers=len(timeline_items),
            dated_papers_count=sum(1 for i in timeline_items if i.publication_year is not None),
            undated_papers_count=sum(1 for i in timeline_items if i.publication_year is None),
            min_year=min_year,
            max_year=max_year,
            year_groups=year_groups,
            key_papers=ranked_for_landmark[:5],
            emerging_topics=emerging_topics,
            yearly_series=yearly_series,
        )

    @staticmethod
    def _to_reproducibility_response(
        row: ReproducibilityReport,
        paper: Paper,
    ) -> ReproducibilityReportResponse:
        return ReproducibilityReportResponse(
            id=row.id,
            paper_id=row.paper_id,
            paper_title=paper.title,
            authors=paper.authors,
            publication_year=paper.publication_year,
            reproducibility_score=row.reproducibility_score,
            reproducibility_level=row.reproducibility_level,  # type: ignore[arg-type]
            datasets=list(row.datasets_json or []),
            model_configs=list(row.model_configs_json or []),
            hyperparameters=list(row.hyperparameters_json or []),
            metrics=list(row.metrics_json or []),
            experimental_settings=list(row.experimental_settings_json or []),
            missing_details=list(row.missing_details_json or []),
            code_available=row.code_available,
            code_reference=row.code_reference,
            dataset_links_referenced=row.dataset_links_referenced,
            dataset_reference=row.dataset_reference,
            summary=row.summary,
            citations=[CitationItem.model_validate(c) for c in (row.citations_json or [])],
            created_at=row.created_at,
        )

    def analyze_reproducibility(
        self,
        user_id: int,
        payload: ReproducibilityAnalyzeRequest,
    ) -> list[ReproducibilityReportResponse]:
        """Audit experimental reproducibility across 1-10 processed papers with grounded citations."""
        papers = self.toolkit.resolve_papers(
            user_id=user_id,
            paper_ids=payload.paper_ids,
            min_papers=1,
            max_papers=10,
        )
        paper_by_id = {p.id: p for p in papers}
        query = (
            "datasets model architecture hyperparameters learning rate batch size top_k "
            "evaluation metrics experimental setup hardware random seed code repository github"
        )
        evidence = self.toolkit.retrieve_per_paper_evidence(
            papers=papers,
            user_id=user_id,
            query=query,
            preferred_sections=(
                "Methodology",
                "Experiments",
                "Implementation",
                "Results",
                "Appendix",
                "Limitations",
            ),
            top_k_per_paper=6,
        )
        context, source_map = self.toolkit.build_numbered_context(papers, evidence)
        prompt = (
            f"{context}\n\nAudit Reproducibility for all {len(papers)} paper(s):\n"
            "Extract reported datasets, model configs, hyperparameters, metrics, experimental settings, "
            "code/dataset references, and list concrete missing reproducibility details."
        )
        llm_out = self.llm_client.generate_structured(
            system_instruction=REPRODUCIBILITY_SYSTEM_INSTRUCTION,
            user_prompt=prompt,
            response_schema=_LLMReproducibilityPayload,
        )

        raw_by_pid = {item.paper_id: item for item in llm_out.reports}
        target_pids = [p.id for p in papers]
        self.db.execute(
            delete(ReproducibilityReport).where(
                ReproducibilityReport.user_id == user_id,
                ReproducibilityReport.paper_id.in_(target_pids),
            )
        )

        created: list[ReproducibilityReport] = []
        for paper in papers:
            raw = raw_by_pid.get(paper.id)
            if raw is None:
                datasets: list[str] = []
                model_configs: list[str] = []
                hyperparams: list[str] = []
                metrics: list[str] = []
                exp_settings: list[str] = []
                missing = [
                    "Datasets not extracted",
                    "Model configuration missing",
                    "Hyperparameters missing",
                    "Experimental setup missing",
                ]
                code_avail = False
                code_ref = None
                ds_ref_flag = False
                ds_ref = None
                summary = "No reproducibility details found in retrieved passages."
                citations: list[CitationItem] = []
            else:
                datasets = [x.strip() for x in raw.datasets if x.strip()]
                model_configs = [x.strip() for x in raw.model_configs if x.strip()]
                hyperparams = [x.strip() for x in raw.hyperparameters if x.strip()]
                metrics = [x.strip() for x in raw.metrics if x.strip()]
                exp_settings = [x.strip() for x in raw.experimental_settings if x.strip()]
                missing = [x.strip() for x in raw.missing_details if x.strip()]
                code_avail = bool(raw.code_available)
                code_ref = raw.code_reference.strip() if raw.code_reference else None
                ds_ref_flag = bool(raw.dataset_links_referenced)
                ds_ref = raw.dataset_reference.strip() if raw.dataset_reference else None
                summary = raw.summary.strip()

                resolved = self.toolkit.resolve_source_tags(raw.source_tags, source_map)
                paper_specific = [c for c in resolved if c.paper_id == paper.id]
                citations = paper_specific or resolved

            # Deterministic missing checks & transparent rubric score (0-100)
            if not datasets and not any("dataset" in m.lower() for m in missing):
                missing.append("Datasets / benchmark split details not specified")
            if not model_configs and not any("model" in m.lower() or "config" in m.lower() for m in missing):
                missing.append("Model architecture / configuration parameters not reported")
            if not hyperparams and not any("hyperparameter" in m.lower() for m in missing):
                missing.append("Hyperparameters (e.g., batch size, learning rate, seeds) missing")
            if not metrics and not any("metric" in m.lower() for m in missing):
                missing.append("Evaluation metrics not specified")
            if not exp_settings and not any("setting" in m.lower() or "hardware" in m.lower() for m in missing):
                missing.append("Hardware, runtime, or evaluation environment settings missing")
            if (
                not code_avail
                and not any(
                    kw in m.lower()
                    for m in missing
                    for kw in ("source code", "code repository", "code link", "github")
                )
            ):
                missing.append("Source code repository link not referenced")

            score = 0.0
            if datasets:
                score += 20.0
            if model_configs:
                score += 15.0
            if hyperparams:
                score += 20.0
            if metrics:
                score += 15.0
            if exp_settings:
                score += 15.0
            if code_avail:
                score += 10.0
            if ds_ref_flag:
                score += 5.0

            level = "high" if score >= 75 else "moderate" if score >= 45 else "low"

            row = ReproducibilityReport(
                user_id=user_id,
                paper_id=paper.id,
                reproducibility_score=score,
                reproducibility_level=level,
                datasets_json=datasets,
                model_configs_json=model_configs,
                hyperparameters_json=hyperparams,
                metrics_json=metrics,
                experimental_settings_json=exp_settings,
                missing_details_json=missing,
                code_available=code_avail,
                code_reference=code_ref,
                dataset_links_referenced=ds_ref_flag,
                dataset_reference=ds_ref,
                summary=summary,
                citations_json=[c.model_dump() for c in citations],
            )
            self.db.add(row)
            created.append(row)

        self.db.commit()
        for row in created:
            self.db.refresh(row)

        return [self._to_reproducibility_response(r, paper_by_id[r.paper_id]) for r in created]

    def list_reproducibility_reports(
        self,
        user_id: int,
        paper_id: int | None = None,
    ) -> list[ReproducibilityReportResponse]:
        """List stored reproducibility audit reports."""
        stmt = (
            select(ReproducibilityReport, Paper)
            .join(Paper, ReproducibilityReport.paper_id == Paper.id)
            .where(ReproducibilityReport.user_id == user_id)
        )
        if paper_id is not None:
            stmt = stmt.where(ReproducibilityReport.paper_id == paper_id)
        rows = self.db.execute(
            stmt.order_by(desc(ReproducibilityReport.created_at), ReproducibilityReport.id)
        ).all()
        return [self._to_reproducibility_response(rep, p) for rep, p in rows]
