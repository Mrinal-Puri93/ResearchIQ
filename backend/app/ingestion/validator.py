import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

import pymupdf

from app.core.exceptions import AppError, PayloadTooLargeError


@dataclass(frozen=True)
class ValidatedPDF:
    """Validated PDF payload ready for storage and extraction."""

    file_name: str
    content: bytes
    file_hash: str
    file_size_bytes: int
    page_count: int


def compute_sha256(content: bytes) -> str:
    """Compute hex SHA-256 digest for duplicate file detection."""
    return hashlib.sha256(content).hexdigest()


def compute_metadata_fingerprint(
    title: str | None, publication_year: int | None, doi: str | None
) -> str | None:
    """Build a normalized SHA-256 fingerprint for metadata-level duplicate detection."""
    if doi:
        normalized = f"doi:{doi.strip().lower()}"
        return hashlib.sha256(normalized.encode("utf-8")).hexdigest()

    if not title:
        return None

    clean_title = re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()
    if len(clean_title) < 8:
        return None
    year_part = str(publication_year) if publication_year else "unknown"
    normalized = f"title:{clean_title}|year:{year_part}"
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def sanitize_filename(file_name: str | None) -> str:
    """Strip path components and unsafe header/control characters from an uploaded filename."""
    base = Path(file_name or "document.pdf").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
    if not cleaned:
        cleaned = "document.pdf"
    if not cleaned.lower().endswith(".pdf"):
        cleaned = f"{cleaned}.pdf"
    return cleaned[:160]


def validate_pdf_upload(
    file_name: str | None,
    content: bytes,
    max_size_mb: int = 50,
) -> ValidatedPDF:
    """Validate uploaded PDF filename, size, magic header, and PyMuPDF readability."""
    raw_name = Path(file_name or "document.pdf").name
    if not raw_name.lower().endswith(".pdf"):
        raise AppError("Only .pdf files are supported.", error_code="invalid_file_type")
    safe_name = sanitize_filename(raw_name)

    size_bytes = len(content)
    if size_bytes == 0:
        raise AppError("Uploaded PDF file is empty.", error_code="empty_file")

    max_bytes = max_size_mb * 1024 * 1024
    if size_bytes > max_bytes:
        raise PayloadTooLargeError(
            f"PDF size ({size_bytes / (1024 * 1024):.1f} MB) exceeds {max_size_mb} MB limit."
        )

    if b"%PDF-" not in content[:1024]:
        raise AppError("File does not contain a valid PDF header.", error_code="invalid_pdf")

    try:
        with pymupdf.open(stream=content, filetype="pdf") as doc:
            if doc.needs_pass:
                raise AppError(
                    "Encrypted or password-protected PDFs cannot be ingested.",
                    error_code="encrypted_pdf",
                )
            page_count = doc.page_count
            if page_count < 1:
                raise AppError("PDF contains zero pages.", error_code="empty_pdf")
    except AppError:
        raise
    except Exception as exc:
        raise AppError(
            f"Corrupted or unreadable PDF file: {exc}",
            error_code="corrupt_pdf",
        ) from exc

    return ValidatedPDF(
        file_name=safe_name,
        content=content,
        file_hash=compute_sha256(content),
        file_size_bytes=size_bytes,
        page_count=page_count,
    )
