import re
from dataclasses import dataclass, field

from app.ingestion.extractors import ExtractedDocument

CANONICAL_SECTION_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("Abstract", re.compile(r"^\s*abstract\s*[:.\-—]?$", re.IGNORECASE)),
    (
        "Introduction",
        re.compile(r"^\s*(?:\d+\.?\s+|[ivx]+\.?\s+)?introduction\s*$", re.IGNORECASE),
    ),
    (
        "Related Work",
        re.compile(
            r"^\s*(?:\d+\.?\s+|[ivx]+\.?\s+)?(?:related\s+work|background(?:\s+and\s+related\s+work)?|literature\s+review|prior\s+work)\s*$",
            re.IGNORECASE,
        ),
    ),
    (
        "Methodology",
        re.compile(
            r"^\s*(?:\d+\.?\s+|[ivx]+\.?\s+)?(?:methodology|methods?|approach|proposed\s+(?:method|approach|framework|architecture)|system\s+design|model\s+architecture)\s*$",
            re.IGNORECASE,
        ),
    ),
    (
        "Experiments",
        re.compile(
            r"^\s*(?:\d+\.?\s+|[ivx]+\.?\s+)?(?:experiments?|experimental\s+(?:setup|design|evaluation)|implementation\s+details|evaluation\s+setup)\s*$",
            re.IGNORECASE,
        ),
    ),
    (
        "Results",
        re.compile(
            r"^\s*(?:\d+\.?\s+|[ivx]+\.?\s+)?(?:results?(?:\s+and\s+discussion)?|findings|empirical\s+results|experimental\s+results)\s*$",
            re.IGNORECASE,
        ),
    ),
    (
        "Limitations",
        re.compile(
            r"^\s*(?:\d+\.?\s+|[ivx]+\.?\s+)?(?:limitations?(?:\s+and\s+future\s+work)?|threats\s+to\s+validity)\s*$",
            re.IGNORECASE,
        ),
    ),
    (
        "Future Work",
        re.compile(
            r"^\s*(?:\d+\.?\s+|[ivx]+\.?\s+)?future\s+work\s*$",
            re.IGNORECASE,
        ),
    ),
    (
        "Conclusion",
        re.compile(
            r"^\s*(?:\d+\.?\s+|[ivx]+\.?\s+)?(?:conclusions?(?:\s+and\s+future\s+work)?|concluding\s+remarks)\s*$",
            re.IGNORECASE,
        ),
    ),
    (
        "References",
        re.compile(
            r"^\s*(?:\d+\.?\s+)?(?:references|bibliography)\s*$",
            re.IGNORECASE,
        ),
    ),
]

NUMBERED_HEADING_FALLBACK = re.compile(
    r"^\s*(?:\d+(?:\.\d+)?\.?\s+)([A-Z][A-Za-z0-9\s\-:,/]{2,70})\s*$"
)


@dataclass
class SectionPageSlice:
    """Text slice belonging to a single page inside a detected section."""

    page_number: int
    text: str


@dataclass
class ParsedSection:
    """Academic section preserving page bounds and page-tagged text slices."""

    section_name: str
    section_order: int
    page_slices: list[SectionPageSlice] = field(default_factory=list)

    @property
    def page_start(self) -> int | None:
        return self.page_slices[0].page_number if self.page_slices else None

    @property
    def page_end(self) -> int | None:
        return self.page_slices[-1].page_number if self.page_slices else None

    @property
    def full_text(self) -> str:
        return "\n\n".join(sl.text for sl in self.page_slices if sl.text.strip())

    @property
    def char_count(self) -> int:
        return len(self.full_text)

    @property
    def content_preview(self) -> str:
        text = " ".join(self.full_text.split())
        return text[:320] + ("…" if len(text) > 320 else "")


def detect_section_heading(line: str) -> str | None:
    """Match canonical academic section headings or clear numbered top-level headings."""
    candidate = line.strip()
    if not candidate or len(candidate) > 90:
        return None

    for canonical_name, pattern in CANONICAL_SECTION_RULES:
        if pattern.match(candidate):
            return canonical_name

    # Handle inline "Abstract. Text..." or "Abstract: Text..."
    if re.match(r"^abstract\s*[:.\-—]\s+\S+", candidate, re.IGNORECASE):
        return "Abstract"

    fallback_match = NUMBERED_HEADING_FALLBACK.match(candidate)
    if fallback_match:
        heading_title = fallback_match.group(1).strip()
        if len(heading_title.split()) <= 6 and not heading_title.endswith("."):
            return heading_title

    return None


def parse_document_sections(extracted: ExtractedDocument) -> list[ParsedSection]:
    """Segment extracted pages into ordered academic sections while preserving page numbers."""
    sections: list[ParsedSection] = []
    current_name = "Front Matter"
    current_slices: dict[int, list[str]] = {}

    def flush_section() -> None:
        if not current_slices:
            return
        slices = [
            SectionPageSlice(page_number=pno, text="\n".join(lines).strip())
            for pno, lines in sorted(current_slices.items())
            if "\n".join(lines).strip()
        ]
        if not slices:
            return
        sections.append(
            ParsedSection(
                section_name=current_name,
                section_order=len(sections) + 1,
                page_slices=slices,
            )
        )

    for page in extracted.pages:
        if not page.text:
            continue
        for raw_line in page.text.splitlines():
            heading = detect_section_heading(raw_line)
            if heading is not None:
                flush_section()
                current_name = heading
                current_slices = {}
                # Preserve inline abstract text on the same line after "Abstract:"
                inline_abs = re.sub(
                    r"^abstract\s*[:.\-—]\s*", "", raw_line.strip(), flags=re.IGNORECASE
                )
                if (
                    heading == "Abstract"
                    and inline_abs
                    and inline_abs.lower() != raw_line.strip().lower()
                ):
                    current_slices.setdefault(page.page_number, []).append(inline_abs)
                continue

            current_slices.setdefault(page.page_number, []).append(raw_line)

    flush_section()

    # Fallback if PDF had text but no section headers were matched beyond Front Matter
    if not sections and any(p.text for p in extracted.pages):
        slices = [
            SectionPageSlice(page_number=p.page_number, text=p.text)
            for p in extracted.pages
            if p.text
        ]
        sections.append(
            ParsedSection(section_name="Body", section_order=1, page_slices=slices)
        )

    return sections
