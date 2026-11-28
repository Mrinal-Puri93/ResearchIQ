from pathlib import Path
from uuid import uuid4

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ConflictError
from app.core.logging import get_logger
from app.embeddings.service import compute_chunk_content_hash
from app.ingestion.chunker import create_section_aware_chunks
from app.ingestion.extractors import extract_document_text
from app.ingestion.metadata_parser import parse_paper_metadata
from app.ingestion.section_parser import parse_document_sections
from app.ingestion.validator import compute_metadata_fingerprint, validate_pdf_upload
from app.models.paper import (
    DocumentChunk,
    Paper,
    PaperProcessingStatus,
    PaperSection,
    PaperStatus,
)

logger = get_logger(__name__)


class PaperIngestionService:
    """Coordinates PDF validation, deduplication, extraction, section chunking, and persistence."""

    def __init__(self, db: Session, upload_dir: Path | None = None) -> None:
        settings = get_settings()
        self.db = db
        self.max_upload_size_mb = settings.MAX_UPLOAD_SIZE_MB
        self.upload_dir = (upload_dir or Path(settings.UPLOAD_DIR)).resolve()
        self.upload_dir.mkdir(parents=True, exist_ok=True)

    def _record_stage(
        self,
        paper_id: int,
        stage: str,
        status: str,
        progress_percent: int,
        message: str,
    ) -> None:
        self.db.add(
            PaperProcessingStatus(
                paper_id=paper_id,
                stage=stage,
                status=status,
                progress_percent=progress_percent,
                message=message,
            )
        )

    def _find_duplicate_by_hash(self, user_id: int, file_hash: str) -> Paper | None:
        return self.db.scalar(
            select(Paper).where(Paper.user_id == user_id, Paper.file_hash == file_hash)
        )

    def _find_duplicate_by_metadata(
        self,
        user_id: int,
        doi: str | None,
        metadata_fingerprint: str | None,
    ) -> Paper | None:
        filters = []
        if doi:
            filters.append(Paper.doi == doi)
        if metadata_fingerprint:
            filters.append(Paper.metadata_fingerprint == metadata_fingerprint)
        if not filters:
            return None
        return self.db.scalar(
            select(Paper).where(Paper.user_id == user_id, or_(*filters))
        )

    def ingest_pdf(
        self,
        user_id: int,
        file_name: str | None,
        content: bytes,
        prefer_docling: bool = False,
    ) -> Paper:
        """Validate, deduplicate, extract, chunk, and persist a research paper PDF."""
        validated = validate_pdf_upload(
            file_name=file_name,
            content=content,
            max_size_mb=self.max_upload_size_mb,
        )

        existing_by_hash = self._find_duplicate_by_hash(user_id, validated.file_hash)
        if existing_by_hash is not None:
            raise ConflictError(
                f"Duplicate PDF detected: already exists as '{existing_by_hash.title}'.",
                details={
                    "duplicate_reason": "file_hash",
                    "existing_paper_id": existing_by_hash.id,
                    "existing_title": existing_by_hash.title,
                },
            )

        stored_name = f"{validated.file_hash[:12]}_{uuid4().hex[:8]}_{validated.file_name}"
        stored_path = self.upload_dir / stored_name
        stored_path.write_bytes(validated.content)

        try:
            extracted = extract_document_text(stored_path, prefer_docling=prefer_docling)
            metadata = parse_paper_metadata(extracted, fallback_file_name=validated.file_name)
            meta_fingerprint = compute_metadata_fingerprint(
                title=metadata.title,
                publication_year=metadata.publication_year,
                doi=metadata.doi,
            )

            existing_by_meta = self._find_duplicate_by_metadata(
                user_id=user_id,
                doi=metadata.doi,
                metadata_fingerprint=meta_fingerprint,
            )
            if existing_by_meta is not None:
                stored_path.unlink(missing_ok=True)
                reason = (
                    "doi"
                    if metadata.doi and existing_by_meta.doi == metadata.doi
                    else "title_metadata"
                )
                raise ConflictError(
                    f"Duplicate paper detected by {reason}: matches '{existing_by_meta.title}'.",
                    details={
                        "duplicate_reason": reason,
                        "existing_paper_id": existing_by_meta.id,
                        "existing_title": existing_by_meta.title,
                    },
                )

            paper = Paper(
                user_id=user_id,
                title=metadata.title,
                authors=metadata.authors,
                abstract=metadata.abstract,
                publication_year=metadata.publication_year,
                venue=metadata.venue,
                doi=metadata.doi,
                keywords=metadata.keywords,
                references=metadata.references,
                file_name=validated.file_name,
                file_path=str(stored_path),
                file_hash=validated.file_hash,
                metadata_fingerprint=meta_fingerprint,
                file_size_bytes=validated.file_size_bytes,
                page_count=validated.page_count,
                extraction_engine=extracted.engine_used,
                status=PaperStatus.PROCESSING.value,
            )
            self.db.add(paper)
            self.db.flush()

            self._record_stage(
                paper.id,
                stage="validating",
                status="completed",
                progress_percent=20,
                message=(
                    f"Validated PDF ({validated.page_count} pages, "
                    f"{validated.file_size_bytes} bytes)."
                ),
            )
            self._record_stage(
                paper.id,
                stage="extracting",
                status="completed",
                progress_percent=50,
                message=f"Extracted text using {extracted.engine_used}."
                + (f" Notes: {' '.join(extracted.warnings)}" if extracted.warnings else ""),
            )

            sections = parse_document_sections(extracted)
            for section in sections:
                self.db.add(
                    PaperSection(
                        paper_id=paper.id,
                        section_name=section.section_name,
                        section_order=section.section_order,
                        page_start=section.page_start,
                        page_end=section.page_end,
                        char_count=section.char_count,
                        content_preview=section.content_preview,
                    )
                )

            self._record_stage(
                paper.id,
                stage="section_parsing",
                status="completed",
                progress_percent=75,
                message=f"Identified {len(sections)} document sections.",
            )

            chunks = create_section_aware_chunks(paper_id=paper.id, sections=sections)
            for chunk in chunks:
                self.db.add(
                    DocumentChunk(
                        paper_id=chunk.paper_id,
                        chunk_id=chunk.chunk_id,
                        chunk_index=chunk.chunk_index,
                        page_number=chunk.page_number,
                        section_name=chunk.section_name,
                        content=chunk.content,
                        char_count=chunk.char_count,
                        token_count=chunk.token_count,
                        content_hash=compute_chunk_content_hash(chunk.content),
                        metadata_json=chunk.metadata_json,
                    )
                )

            paper.status = PaperStatus.PROCESSED.value
            self._record_stage(
                paper.id,
                stage="chunking",
                status="completed",
                progress_percent=100,
                message=f"Created {len(chunks)} section-aware chunks with page provenance.",
            )

            self.db.commit()
            self.db.refresh(paper)
            logger.info(
                "paper_ingested",
                paper_id=paper.id,
                pages=paper.page_count,
                sections=len(sections),
                chunks=len(chunks),
                engine=extracted.engine_used,
            )
            return paper
        except ConflictError:
            self.db.rollback()
            raise
        except Exception as exc:
            self.db.rollback()
            stored_path.unlink(missing_ok=True)
            logger.exception(
                "paper_ingestion_failed",
                file_name=validated.file_name,
                error=str(exc),
            )
            raise
