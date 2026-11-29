"""Validate text-based PDFs and extract page-preserving lecture text."""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import PurePosixPath
import re
import unicodedata

from pypdf import PdfReader

from app.config import MAX_PDF_UPLOAD_BYTES


MAX_PDF_PAGES = 50
_GREEK_LETTER = "\u0370-\u03ff\u1f00-\u1fff"


class PdfValidationError(ValueError):
    """Raised when an uploaded file cannot be safely used as lecture material."""


@dataclass(frozen=True)
class ExtractedPdfPage:
    page_number: int
    text: str


@dataclass(frozen=True)
class PdfDocumentMetadata:
    original_filename: str
    file_size: int
    sha256: str


@dataclass(frozen=True)
class ExtractedPdfDocument:
    total_page_count: int
    pages: tuple[ExtractedPdfPage, ...]
    metadata: PdfDocumentMetadata


def normalize_pdf_text(text: str) -> str:
    """Normalize common extraction artifacts while retaining math and line structure."""
    normalized = unicodedata.normalize("NFC", text)
    # Separate common word/symbol and known-term/verb joins without rewriting
    # Greek symbols or mathematical operators.
    normalized = re.sub(
        rf"(?i)\b(with|when|where|let|take|choose|suppose)(?=[{_GREEK_LETTER}])",
        r"\1 ", normalized,
    )
    normalized = re.sub(
        rf"(?i)\b(estimator|estimate|sequence|probability|convergence|distribution|variable|function|variance|sample)(?=(?:fails|failed|is|are|was|were|has|have|does|do|remains|becomes|approaches|converges|diverges|satisfies|increases|decreases)\b)",
        r"\1 ", normalized,
    )
    normalized = normalized.translate(str.maketrans({"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl", "\u00ad": ""}))
    normalized = re.sub(r"(?<=[a-z])-[ \t]*\n[ \t]*(?=[a-z])", "", normalized)
    normalized = normalized.replace("\r\n", "\n").replace("\r", "\n")
    normalized = re.sub(r"[\t\f\v ]+", " ", normalized)
    normalized = re.sub(r" *\n *", "\n", normalized)
    normalized = re.sub(r"\n{3,}", "\n\n", normalized)
    return normalized.strip()


class PdfExtractionService:
    """Deterministic PDF validation and text extraction, independent of tutor logic."""

    def __init__(self) -> None:
        self.max_file_size = MAX_PDF_UPLOAD_BYTES
        self.max_pages = MAX_PDF_PAGES

    def extract(self, file_bytes: bytes, original_filename: str) -> ExtractedPdfDocument:
        """Validate the file and return one result per source PDF page."""
        if not isinstance(file_bytes, (bytes, bytearray, memoryview)):
            raise PdfValidationError("The uploaded file could not be read as bytes.")
        pdf_bytes = bytes(file_bytes)
        if not pdf_bytes:
            raise PdfValidationError("The uploaded file is empty. Choose a non-empty PDF.")
        if len(pdf_bytes) > self.max_file_size:
            limit_mib = self.max_file_size / (1024 * 1024)
            raise PdfValidationError(
                f"PDF exceeds the {limit_mib:g} MiB upload limit. Choose a smaller file."
            )
        if b"%PDF-" not in pdf_bytes[:1024]:
            raise PdfValidationError(
                "The uploaded file does not have a PDF signature. Choose a valid PDF."
            )

        try:
            reader = PdfReader(BytesIO(pdf_bytes), strict=True)
        except Exception:
            raise PdfValidationError(
                "The uploaded PDF is malformed or unreadable. Check the file and try again."
            ) from None

        if reader.is_encrypted:
            raise PdfValidationError(
                "Encrypted or password-protected PDFs are not supported. Upload an unencrypted PDF."
            )

        try:
            page_count = len(reader.pages)
        except Exception:
            raise PdfValidationError(
                "The uploaded PDF is malformed or unreadable. Check the file and try again."
            ) from None
        if page_count == 0:
            raise PdfValidationError("The PDF contains no pages. Upload a PDF with lecture pages.")
        if page_count > self.max_pages:
            raise PdfValidationError(
                f"PDF has {page_count} pages; the maximum is {self.max_pages}."
            )

        extracted_pages: list[ExtractedPdfPage] = []
        try:
            for page_number, page in enumerate(reader.pages, start=1):
                page_text = normalize_pdf_text(page.extract_text() or "")
                extracted_pages.append(ExtractedPdfPage(page_number=page_number, text=page_text))
        except Exception:
            raise PdfValidationError(
                f"Could not extract text from PDF page {len(extracted_pages) + 1}. "
                "Check the file and try again."
            ) from None

        if not any(page.text for page in extracted_pages):
            raise PdfValidationError(
                "No selectable text was found. Scanned or image-only PDFs are not supported; "
                "upload a text-based PDF."
            )

        filename = self._safe_original_filename(original_filename)
        metadata = PdfDocumentMetadata(
            original_filename=filename,
            file_size=len(pdf_bytes),
            sha256=sha256(pdf_bytes).hexdigest(),
        )
        return ExtractedPdfDocument(
            total_page_count=page_count,
            pages=tuple(extracted_pages),
            metadata=metadata,
        )

    @staticmethod
    def _safe_original_filename(filename: str) -> str:
        normalized = str(filename or "").replace("\\", "/")
        basename = PurePosixPath(normalized).name.strip()
        return basename or "uploaded.pdf"
