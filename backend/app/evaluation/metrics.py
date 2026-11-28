import math
import re

from app.retrieval.fusion import FusedCandidate
from app.schemas.evaluation import BenchmarkCaseInput
from app.schemas.rag import CitationItem


def _normalize(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def is_candidate_relevant(candidate: FusedCandidate, case: BenchmarkCaseInput) -> bool:
    """Determine objectively whether a retrieved chunk matches ground-truth provenance."""
    paper_match = True
    if case.expected_paper_id is not None:
        paper_match = candidate.paper_id == case.expected_paper_id
    elif case.expected_paper_title:
        paper_match = _normalize(case.expected_paper_title) in _normalize(candidate.paper_title)

    if not paper_match:
        return False

    page_match = True
    if case.expected_pages:
        page_match = candidate.page_number in case.expected_pages

    section_match = True
    if case.expected_section:
        section_match = _normalize(case.expected_section) == _normalize(candidate.section_name)

    keyword_match = True
    if case.expected_keywords:
        norm_content = _normalize(candidate.content)
        hits = sum(1 for kw in case.expected_keywords if _normalize(kw) in norm_content)
        keyword_match = hits >= 1

    # Relevant if paper matches AND (page or section matches) AND keyword evidence is present
    if case.expected_keywords:
        return keyword_match and (page_match or section_match)
    return page_match and section_match


def compute_retrieval_case_metrics(
    retrieved: list[FusedCandidate],
    case: BenchmarkCaseInput,
    top_k: int,
) -> tuple[float, float, float, int | None, int]:
    """Compute Recall@K, Precision@K, Reciprocal Rank, first relevant rank, and relevant count."""
    window = retrieved[:top_k]
    if not window:
        return 0.0, 0.0, 0.0, None, 0

    relevant_flags = [is_candidate_relevant(item, case) for item in window]
    relevant_count = sum(1 for flag in relevant_flags if flag)

    first_rank: int | None = None
    for idx, flag in enumerate(relevant_flags, start=1):
        if flag:
            first_rank = idx
            break

    # Expected relevant targets: distinct expected pages if provided, else 1 target passage
    expected_target_count = max(1, len(case.expected_pages)) if case.expected_pages else 1
    if case.expected_pages:
        matched_expected_pages = {
            item.page_number
            for item, flag in zip(window, relevant_flags, strict=True)
            if flag
        }
        recall = min(1.0, len(matched_expected_pages) / expected_target_count)
    else:
        recall = 1.0 if relevant_count > 0 else 0.0

    precision = relevant_count / len(window)
    reciprocal_rank = (1.0 / first_rank) if first_rank is not None else 0.0
    return recall, precision, reciprocal_rank, first_rank, relevant_count


def compute_citation_case_metrics(
    citations: list[CitationItem],
    retrieved: list[FusedCandidate],
    case: BenchmarkCaseInput,
) -> tuple[float, float, float]:
    """Compute Citation Correctness, Evidence Coverage, and Page Reference Accuracy."""
    retrieved_ids = {item.chunk_id for item in retrieved}

    if citations:
        valid_and_relevant = 0
        page_hits = 0
        for cit in citations:
            in_context = cit.chunk_id in retrieved_ids and cit.verified
            paper_ok = True
            if case.expected_paper_id is not None:
                paper_ok = cit.paper_id == case.expected_paper_id
            elif case.expected_paper_title:
                paper_ok = _normalize(case.expected_paper_title) in _normalize(cit.paper_title)

            if in_context and paper_ok:
                valid_and_relevant += 1
            if paper_ok and (not case.expected_pages or cit.page_number in case.expected_pages):
                page_hits += 1

        citation_correctness = valid_and_relevant / len(citations)
        page_accuracy = page_hits / len(citations)
        evidence_blob = _normalize(" ".join(c.snippet for c in citations))
    else:
        # When evaluating retrieval provenance without LLM citations, score top retrieved items
        if not retrieved:
            return 0.0, 0.0, 0.0
        relevant_flags = [is_candidate_relevant(item, case) for item in retrieved[:3]]
        citation_correctness = 1.0 if any(relevant_flags) else 0.0
        if case.expected_pages:
            page_hits = sum(
                1 for item in retrieved[:3] if item.page_number in case.expected_pages
            )
            page_accuracy = page_hits / len(retrieved[:3])
        else:
            page_accuracy = citation_correctness
        evidence_blob = _normalize(" ".join(item.content for item in retrieved[:3]))

    if case.expected_keywords:
        matched_kw = sum(1 for kw in case.expected_keywords if _normalize(kw) in evidence_blob)
        evidence_coverage = matched_kw / len(case.expected_keywords)
    else:
        evidence_coverage = 1.0 if evidence_blob else 0.0

    return citation_correctness, evidence_coverage, page_accuracy


def percentile_95(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, math.ceil(0.95 * len(ordered)) - 1))
    return ordered[idx]
