import re
from dataclasses import dataclass

from app.retrieval.fusion import FusedCandidate
from app.schemas.rag import CitationItem

SOURCE_TAG_REGEX = re.compile(r"\[([^\]]*S\d+[^\]]*)\]")
INDIVIDUAL_S_REGEX = re.compile(r"\bS(\d+)\b")
INSUFFICIENT_PHRASES = (
    "insufficient evidence",
    "not enough evidence",
    "does not contain enough information",
    "do not contain enough information",
    "cannot be answered from the provided",
    "no evidence in the provided",
)


@dataclass
class CitationVerificationResult:
    cleaned_answer: str
    citations: list[CitationItem]
    insufficient_evidence: bool
    unverified_citations_stripped: list[str]


def _make_snippet(text: str, max_len: int = 240) -> str:
    compact = " ".join(text.split())
    if len(compact) <= max_len:
        return compact
    return compact[: max_len - 1].rstrip() + "…"


def verify_and_build_citations(
    answer_text: str,
    candidates: list[FusedCandidate],
) -> CitationVerificationResult:
    """Validate LLM source citations against retrieved chunks and build structured citations."""
    source_map: dict[int, FusedCandidate] = {
        idx: item for idx, item in enumerate(candidates, start=1)
    }

    cited_indices: list[int] = []
    unverified: list[str] = []

    def _replace_tag_group(match: re.Match[str]) -> str:
        inner = match.group(1)
        nums = [int(n) for n in INDIVIDUAL_S_REGEX.findall(inner)]
        valid_tags: list[str] = []
        for num in nums:
            if num in source_map:
                if num not in cited_indices:
                    cited_indices.append(num)
                valid_tags.append(f"S{num}")
            else:
                tag = f"S{num}"
                if tag not in unverified:
                    unverified.append(tag)
        if not valid_tags:
            return ""
        return "[" + ", ".join(valid_tags) + "]"

    cleaned_answer = SOURCE_TAG_REGEX.sub(_replace_tag_group, answer_text).strip()
    cleaned_answer = re.sub(r"\s+([.,;:])", r"\1", cleaned_answer)

    lowered = cleaned_answer.lower()
    insufficient = any(phrase in lowered for phrase in INSUFFICIENT_PHRASES)

    if unverified and not cited_indices:
        insufficient = True
        notice = (
            "Insufficient verified evidence: cited source markers could not be matched to "
            "retrieved passages."
        )
        cleaned_answer = f"{cleaned_answer}\n\n{notice}".strip() if cleaned_answer else notice

    citations: list[CitationItem] = []
    for num in cited_indices:
        item = source_map[num]
        citations.append(
            CitationItem(
                source_label=f"S{num}",
                paper_id=item.paper_id,
                paper_title=item.paper_title,
                authors=item.authors,
                page_number=item.page_number,
                section_name=item.section_name,
                chunk_id=item.chunk_id,
                snippet=_make_snippet(item.content),
                rerank_score=item.rerank_score,
                verified=True,
            )
        )

    return CitationVerificationResult(
        cleaned_answer=cleaned_answer,
        citations=citations,
        insufficient_evidence=insufficient,
        unverified_citations_stripped=unverified,
    )
