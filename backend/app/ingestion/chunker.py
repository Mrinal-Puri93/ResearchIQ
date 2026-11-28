import re
from dataclasses import dataclass

from app.ingestion.section_parser import ParsedSection


@dataclass(frozen=True)
class ChunkData:
    """Section-aware document chunk preserving mandatory provenance fields."""

    paper_id: int
    chunk_id: str
    chunk_index: int
    page_number: int
    section_name: str
    content: str
    char_count: int
    token_count: int
    metadata_json: dict[str, object]


def _split_text_preserving_boundaries(
    text: str,
    max_chars: int = 1000,
    overlap_chars: int = 150,
) -> list[str]:
    """Split text cleanly at paragraph or sentence boundaries without losing overlap."""
    cleaned = text.strip()
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]

    paragraphs = [p.strip() for p in re.split(r"\n{2,}", cleaned) if p.strip()]
    units: list[str] = []
    for para in paragraphs:
        if len(para) <= max_chars:
            units.append(para)
        else:
            sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", para) if s.strip()]
            units.extend(sentences if sentences else [para])

    chunks: list[str] = []
    current = ""
    for unit in units:
        if len(unit) > max_chars:
            if current:
                chunks.append(current.strip())
                current = ""
            # Hard window split only for oversized single sentences/tables
            start = 0
            while start < len(unit):
                end = min(len(unit), start + max_chars)
                chunks.append(unit[start:end].strip())
                if end >= len(unit):
                    break
                start = max(start + 1, end - overlap_chars)
            continue

        candidate = f"{current}\n\n{unit}".strip() if current else unit
        if len(candidate) <= max_chars:
            current = candidate
        else:
            chunks.append(current.strip())
            tail = current[-overlap_chars:].strip() if overlap_chars > 0 else ""
            if tail and len(tail) + len(unit) < max_chars:
                current = f"{tail}\n{unit}".strip()
            else:
                current = unit

    if current.strip():
        chunks.append(current.strip())

    return chunks


def create_section_aware_chunks(
    paper_id: int,
    sections: list[ParsedSection],
    max_chars: int = 1000,
    overlap_chars: int = 150,
) -> list[ChunkData]:
    """Create section-aware chunks preserving paper_id, chunk_id, page_number, section, content."""
    chunks: list[ChunkData] = []
    chunk_index = 0

    for section in sections:
        for page_slice in section.page_slices:
            pieces = _split_text_preserving_boundaries(
                page_slice.text,
                max_chars=max_chars,
                overlap_chars=overlap_chars,
            )
            for piece in pieces:
                chunk_id = f"paper_{paper_id}_p{page_slice.page_number}_c{chunk_index}"
                token_count = len(piece.split())
                chunks.append(
                    ChunkData(
                        paper_id=paper_id,
                        chunk_id=chunk_id,
                        chunk_index=chunk_index,
                        page_number=page_slice.page_number,
                        section_name=section.section_name,
                        content=piece,
                        char_count=len(piece),
                        token_count=token_count,
                        metadata_json={
                            "paper_id": paper_id,
                            "chunk_id": chunk_id,
                            "page_number": page_slice.page_number,
                            "section_name": section.section_name,
                            "section_order": section.section_order,
                        },
                    )
                )
                chunk_index += 1

    return chunks
