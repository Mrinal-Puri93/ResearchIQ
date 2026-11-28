from dataclasses import dataclass, field
from pathlib import Path

import pymupdf

from app.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class ExtractedPage:
    """Text and layout diagnostics extracted from a single PDF page."""

    page_number: int
    text: str
    char_count: int
    has_complex_layout: bool = False


@dataclass
class ExtractedDocument:
    """Full extracted document across all pages with PDF metadata."""

    pages: list[ExtractedPage]
    pdf_metadata: dict[str, str]
    engine_used: str
    warnings: list[str] = field(default_factory=list)


def _clean_page_text(raw: str) -> str:
    """Normalize line breaks and hyphenated line wraps without losing paragraph structure."""
    lines = [line.rstrip() for line in raw.replace("\r\n", "\n").splitlines()]
    normalized: list[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped:
            normalized.append("")
            continue
        if normalized and normalized[-1].endswith("-") and stripped[0].islower():
            normalized[-1] = normalized[-1][:-1] + stripped
        else:
            normalized.append(stripped)
    text = "\n".join(normalized)
    while "\n\n\n" in text:
        text = text.replace("\n\n\n", "\n\n")
    return text.strip()


class PyMuPDFExtractor:
    """Primary high-speed PDF text and reading-order block extractor using PyMuPDF."""

    def extract(self, pdf_path: Path) -> ExtractedDocument:
        pages: list[ExtractedPage] = []
        with pymupdf.open(pdf_path) as doc:
            raw_meta = doc.metadata or {}
            pdf_metadata = {
                str(k): str(v).strip()
                for k, v in raw_meta.items()
                if v is not None and str(v).strip()
            }

            for idx, page in enumerate(doc, start=1):
                blocks = page.get_text("blocks")
                # Sort text blocks top-to-bottom, left-to-right (type 0 = text)
                text_blocks = [b for b in blocks if len(b) >= 7 and b[6] == 0 and str(b[4]).strip()]
                page_width = page.rect.width or 600.0

                # Heuristic two-column awareness: detect distinct left/right columns
                left_col = [b for b in text_blocks if b[2] <= page_width * 0.55]
                right_col = [b for b in text_blocks if b[0] >= page_width * 0.45]
                is_two_column = len(left_col) >= 3 and len(right_col) >= 3

                if is_two_column:
                    full_width = [
                        b
                        for b in text_blocks
                        if b[0] < page_width * 0.45 and b[2] > page_width * 0.55
                    ]
                    strict_left = [
                        b
                        for b in text_blocks
                        if b not in full_width and b[0] < page_width * 0.5
                    ]
                    strict_right = [
                        b
                        for b in text_blocks
                        if b not in full_width and b not in strict_left
                    ]
                    ordered = (
                        sorted(full_width, key=lambda b: (round(b[1], 1), round(b[0], 1)))
                        + sorted(strict_left, key=lambda b: (round(b[1], 1), round(b[0], 1)))
                        + sorted(strict_right, key=lambda b: (round(b[1], 1), round(b[0], 1)))
                    )
                else:
                    ordered = sorted(text_blocks, key=lambda b: (round(b[1], 1), round(b[0], 1)))

                raw_text = "\n\n".join(str(b[4]).strip() for b in ordered)
                cleaned = _clean_page_text(raw_text)
                images_count = len(page.get_images(full=False))
                complex_layout = len(cleaned) < 120 and images_count > 0

                pages.append(
                    ExtractedPage(
                        page_number=idx,
                        text=cleaned,
                        char_count=len(cleaned),
                        has_complex_layout=complex_layout,
                    )
                )

        return ExtractedDocument(
            pages=pages,
            pdf_metadata=pdf_metadata,
            engine_used="pymupdf",
        )


class DoclingExtractor:
    """Optional advanced layout extractor powered by Docling when installed."""

    @staticmethod
    def is_available() -> bool:
        try:
            import docling.document_converter  # noqa: F401

            return True
        except Exception:
            return False

    def extract(self, pdf_path: Path, pdf_metadata: dict[str, str]) -> ExtractedDocument:
        from docling.document_converter import DocumentConverter

        converter = DocumentConverter()
        result = converter.convert(str(pdf_path))
        doc = result.document

        pages: list[ExtractedPage] = []
        # Export page-by-page markdown if page count is exposed, else whole markdown on page 1
        page_numbers = sorted(getattr(doc, "pages", {}).keys()) if hasattr(doc, "pages") else []
        if page_numbers:
            for pno in page_numbers:
                page_md = _clean_page_text(doc.export_to_markdown(page_no=pno))
                pages.append(
                    ExtractedPage(
                        page_number=int(pno),
                        text=page_md,
                        char_count=len(page_md),
                        has_complex_layout=False,
                    )
                )
        else:
            full_md = _clean_page_text(doc.export_to_markdown())
            pages.append(
                ExtractedPage(
                    page_number=1,
                    text=full_md,
                    char_count=len(full_md),
                    has_complex_layout=False,
                )
            )

        return ExtractedDocument(
            pages=pages,
            pdf_metadata=pdf_metadata,
            engine_used="docling",
        )


def should_use_docling(extracted: ExtractedDocument) -> bool:
    """Decide whether a document needs Docling advanced layout parsing."""
    if not extracted.pages:
        return False
    low_density_pages = sum(1 for page in extracted.pages if page.has_complex_layout)
    return low_density_pages >= max(1, len(extracted.pages) // 2)


def extract_document_text(
    pdf_path: Path,
    prefer_docling: bool = False,
) -> ExtractedDocument:
    """Extract page-preserving text with PyMuPDF and upgrade to Docling when needed."""
    pymupdf_doc = PyMuPDFExtractor().extract(pdf_path)

    if prefer_docling or should_use_docling(pymupdf_doc):
        if DoclingExtractor.is_available():
            try:
                docling_doc = DoclingExtractor().extract(pdf_path, pymupdf_doc.pdf_metadata)
                if any(p.char_count > 0 for p in docling_doc.pages):
                    return docling_doc
            except Exception as exc:
                logger.warning("docling_extraction_fallback", error=str(exc))
                pymupdf_doc.warnings.append(
                    f"Docling advanced extraction failed ({exc.__class__.__name__}); used PyMuPDF."
                )
        elif prefer_docling:
            pymupdf_doc.warnings.append(
                "Docling is not installed in this environment; used PyMuPDF extractor."
            )

    return pymupdf_doc
