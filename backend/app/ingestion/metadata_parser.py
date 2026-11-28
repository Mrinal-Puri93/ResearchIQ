import re
from dataclasses import dataclass, field
from pathlib import Path

from app.ingestion.extractors import ExtractedDocument

DOI_REGEX = re.compile(r"\b(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)\b")
YEAR_REGEX = re.compile(r"\b(19\d{2}|20[0-3]\d)\b")
KEYWORDS_REGEX = re.compile(
    r"(?:keywords|index terms)\s*[:\-—]\s*(.+?)(?:\n\n|\n(?=[A-Z0-9]+\.?\s+[A-Z])|$)",
    re.IGNORECASE | re.DOTALL,
)
ABSTRACT_REGEX = re.compile(
    r"(?:^|\n)\s*abstract\s*(?:[:.\-—]\s*|\n)(.+?)"
    r"(?=\n\s*(?:1[\s.]*|i[\s.]*)?(?:introduction|keywords|index terms|background)\b|\n\n\n|$)",
    re.IGNORECASE | re.DOTALL,
)
NOISE_LINE_PATTERNS = (
    re.compile(r"^arxiv:\d{4}\.\d+", re.IGNORECASE),
    re.compile(r"^preprint\.?", re.IGNORECASE),
    re.compile(r"^published as a conference paper", re.IGNORECASE),
    re.compile(r"^proceedings of", re.IGNORECASE),
    re.compile(r"^\d+$"),
)


@dataclass
class ParsedPaperMetadata:
    """Structured scholarly metadata extracted from PDF content and properties."""

    title: str
    authors: str | None = None
    abstract: str | None = None
    publication_year: int | None = None
    venue: str | None = None
    doi: str | None = None
    keywords: list[str] = field(default_factory=list)
    references: list[str] = field(default_factory=list)


def _is_noise_line(line: str) -> bool:
    stripped = line.strip()
    if len(stripped) < 3:
        return True
    return any(pattern.search(stripped) for pattern in NOISE_LINE_PATTERNS)


def _extract_title(first_page_text: str, pdf_metadata: dict[str, str], fallback_name: str) -> str:
    meta_title = pdf_metadata.get("title", "").strip()
    if meta_title and len(meta_title) >= 8 and not meta_title.lower().endswith(".pdf"):
        if "microsoft word" not in meta_title.lower() and "untitled" not in meta_title.lower():
            return meta_title[:500]

    lines = [ln.strip() for ln in first_page_text.splitlines() if ln.strip()]
    candidate_lines: list[str] = []
    for line in lines[:12]:
        if _is_noise_line(line):
            continue
        if line.lower().startswith("abstract"):
            break
        if "@" in line or "university" in line.lower() or "institute" in line.lower():
            break
        candidate_lines.append(line)
        if len(" ".join(candidate_lines)) > 160 or len(candidate_lines) >= 3:
            break

    if candidate_lines:
        return " ".join(candidate_lines)[:500]

    return Path(fallback_name).stem.replace("_", " ").replace("-", " ").strip()[:500]


def _extract_authors(
    first_page_text: str, pdf_metadata: dict[str, str], title: str
) -> str | None:
    meta_author = pdf_metadata.get("author", "").strip()
    if meta_author and len(meta_author) >= 3:
        return meta_author[:1000]

    lines = [ln.strip() for ln in first_page_text.splitlines() if ln.strip()]
    author_lines: list[str] = []
    passed_title = False
    for line in lines[:20]:
        if not passed_title:
            if line in title or title.startswith(line):
                passed_title = True
            continue
        if line.lower().startswith("abstract"):
            break
        if _is_noise_line(line):
            continue
        if "@" in line or "department" in line.lower() or "university" in line.lower():
            if author_lines:
                break
            continue
        author_lines.append(line)
        if len(author_lines) >= 3:
            break

    if author_lines:
        return ", ".join(author_lines)[:1000]
    return None


def _extract_year(first_page_text: str, pdf_metadata: dict[str, str]) -> int | None:
    creation_date = pdf_metadata.get("creationDate", "") or pdf_metadata.get("modDate", "")
    if creation_date.startswith("D:") and len(creation_date) >= 6:
        year_str = creation_date[2:6]
        if year_str.isdigit() and 1980 <= int(year_str) <= 2035:
            return int(year_str)

    matches = YEAR_REGEX.findall(first_page_text[:2500])
    for match in matches:
        yr = int(match)
        if 1990 <= yr <= 2035:
            return yr
    return None


def _extract_doi(full_text_head_and_tail: str, pdf_metadata: dict[str, str]) -> str | None:
    for val in pdf_metadata.values():
        match = DOI_REGEX.search(val)
        if match:
            return match.group(1).rstrip(".,;)")
    match = DOI_REGEX.search(full_text_head_and_tail)
    if match:
        return match.group(1).rstrip(".,;)")
    return None


def _extract_keywords(first_two_pages: str) -> list[str]:
    match = KEYWORDS_REGEX.search(first_two_pages)
    if not match:
        return []
    raw_block = match.group(1).replace("\n", " ").strip()
    parts = re.split(r"[,;•·|]", raw_block)
    cleaned = [part.strip(" .") for part in parts if 2 <= len(part.strip(" .")) <= 60]
    return cleaned[:15]


def _extract_references(pages_text: list[str]) -> list[str]:
    combined_tail = "\n".join(pages_text[-4:]) if len(pages_text) > 4 else "\n".join(pages_text)
    ref_match = re.search(
        r"(?:^|\n)\s*(?:\d+\.?\s+)?(?:references|bibliography)\s*\n(.+)$",
        combined_tail,
        re.IGNORECASE | re.DOTALL,
    )
    if not ref_match:
        return []

    ref_body = ref_match.group(1).strip()
    # Split bracketed [1] or numbered 1. references
    entries = re.split(r"(?m)(?=^\s*(?:\[\d+\]|\d{1,3}\.\s+[A-Z]))", ref_body)
    cleaned: list[str] = []
    for entry in entries:
        compact = " ".join(line.strip() for line in entry.splitlines() if line.strip())
        if len(compact) >= 20:
            cleaned.append(compact[:500])
    return cleaned[:100]


def parse_paper_metadata(
    extracted: ExtractedDocument,
    fallback_file_name: str,
) -> ParsedPaperMetadata:
    """Extract scholarly metadata fields from an extracted PDF document."""
    page_texts = [p.text for p in extracted.pages if p.text]
    first_page = page_texts[0] if page_texts else ""
    first_two_pages = "\n\n".join(page_texts[:2])
    tail_pages = "\n".join(page_texts[-2:]) if len(page_texts) > 2 else ""
    head_and_tail = f"{first_two_pages}\n{tail_pages}"

    title = _extract_title(first_page, extracted.pdf_metadata, fallback_file_name)
    authors = _extract_authors(first_page, extracted.pdf_metadata, title)

    abstract_match = ABSTRACT_REGEX.search(first_two_pages)
    abstract = (
        " ".join(abstract_match.group(1).split())[:4000]
        if abstract_match
        else None
    )

    keywords = _extract_keywords(first_two_pages)
    if not keywords and extracted.pdf_metadata.get("keywords"):
        keywords = [
            k.strip()
            for k in re.split(r"[,;]", extracted.pdf_metadata["keywords"])
            if k.strip()
        ][:15]

    return ParsedPaperMetadata(
        title=title,
        authors=authors,
        abstract=abstract,
        publication_year=_extract_year(first_page, extracted.pdf_metadata),
        venue=extracted.pdf_metadata.get("subject") or None,
        doi=_extract_doi(head_and_tail, extracted.pdf_metadata),
        keywords=keywords,
        references=_extract_references(page_texts),
    )
