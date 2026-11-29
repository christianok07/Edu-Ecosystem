from hashlib import sha256
from io import BytesIO

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.config import MAX_PDF_UPLOAD_BYTES
from app.services.pdf_extraction_service import (
    MAX_PDF_PAGES,
    PdfExtractionService,
    PdfValidationError,
    normalize_pdf_text,
)


def _pdf_with_pages(page_texts: list[str | None], password: str | None = None) -> bytes:
    writer = PdfWriter()
    for text in page_texts:
        page = writer.add_blank_page(width=612, height=792)
        if text is None:
            continue

        font = DictionaryObject({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        })
        font_ref = writer._add_object(font)
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref}),
        })
        escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode("latin-1"))
        page[NameObject("/Contents")] = writer._add_object(stream)

    if password:
        writer.encrypt(password)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def _image_only_pdf() -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    stream = DecodedStreamObject()
    stream.set_data(
        b"q 100 0 0 100 72 600 cm BI /W 1 /H 1 /CS /RGB /BPC 8 ID "
        b"\xff\x00\x00 EI Q"
    )
    page[NameObject("/Contents")] = writer._add_object(stream)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def test_extracts_valid_single_page_pdf_and_metadata() -> None:
    pdf_bytes = _pdf_with_pages(["Expected value E[X] = p."])
    result = PdfExtractionService().extract(pdf_bytes, "lecture.pdf")

    assert result.total_page_count == 1
    assert len(result.pages) == 1
    assert result.pages[0].page_number == 1
    assert "Expected value E[X] = p." in result.pages[0].text
    assert result.metadata.original_filename == "lecture.pdf"
    assert result.metadata.file_size == len(pdf_bytes)
    assert result.metadata.sha256 == sha256(pdf_bytes).hexdigest()


def test_extracts_each_page_with_original_one_based_numbering() -> None:
    pdf_bytes = _pdf_with_pages(["First page formula: E[X] = p.", "Second page: Var(X) = p(1-p)."])
    result = PdfExtractionService().extract(pdf_bytes, "stats.pdf")

    assert result.total_page_count == 2
    assert [page.page_number for page in result.pages] == [1, 2]
    assert "E[X] = p" in result.pages[0].text
    assert "Var(X) = p(1-p)" in result.pages[1].text


def test_blank_page_is_retained_without_shifting_later_page_numbers() -> None:
    result = PdfExtractionService().extract(
        _pdf_with_pages(["Page one text.", None, "Page three text."]),
        "with-blank-page.pdf",
    )

    assert result.total_page_count == 3
    assert [(page.page_number, bool(page.text)) for page in result.pages] == [
        (1, True), (2, False), (3, True)
    ]
    assert "Page three text." in result.pages[2].text


@pytest.mark.parametrize(
    ("pdf_bytes", "message"),
    [
        (b"not a pdf", "PDF signature"),
        (b"", "empty"),
        (b"%PDF-1.7\\nnot a valid PDF structure", "malformed"),
    ],
)
def test_rejects_invalid_signature_malformed_and_empty_files(pdf_bytes: bytes, message: str) -> None:
    with pytest.raises(PdfValidationError, match=message):
        PdfExtractionService().extract(pdf_bytes, "bad.pdf")


def test_rejects_file_above_configured_ten_mib_limit() -> None:
    pdf_bytes = b"%PDF-1.7 " + b"x" * MAX_PDF_UPLOAD_BYTES
    with pytest.raises(PdfValidationError, match="10 MiB"):
        PdfExtractionService().extract(pdf_bytes, "large.pdf")


def test_rejects_pdf_with_more_than_fifty_pages() -> None:
    pdf_bytes = _pdf_with_pages([None] * (MAX_PDF_PAGES + 1))
    with pytest.raises(PdfValidationError, match="maximum is 50"):
        PdfExtractionService().extract(pdf_bytes, "too-many-pages.pdf")


def test_rejects_encrypted_pdf() -> None:
    pdf_bytes = _pdf_with_pages(["Secret lecture text."], password="secret")
    with pytest.raises(PdfValidationError, match="Encrypted or password-protected"):
        PdfExtractionService().extract(pdf_bytes, "encrypted.pdf")


def test_rejects_image_only_pdf_without_extractable_text() -> None:
    pdf_bytes = _image_only_pdf()
    with pytest.raises(PdfValidationError, match="Scanned or image-only"):
        PdfExtractionService().extract(pdf_bytes, "scan.pdf")


def test_normalizes_whitespace_without_flattening_formula_lines() -> None:
    normalized = normalize_pdf_text("  E[X]  =\t p  \r\n \r\n\r\nVar(X) = p(1 - p)  ")

    assert normalized == "E[X] = p\n\nVar(X) = p(1 - p)"


def test_repairs_safe_pdf_text_encoding_artifacts_without_rewriting_math() -> None:
    normalized = normalize_pdf_text("probabil-\nity uses the ﬁnite sample space.\nE[X] = p")
    assert normalized == "probability uses the finite sample space.\nE[X] = p"


def test_filename_metadata_uses_basename_only() -> None:
    result = PdfExtractionService().extract(_pdf_with_pages(["Text."]), r"C:\private\lecture.pdf")
    assert result.metadata.original_filename == "lecture.pdf"


def test_normalizes_merged_greek_and_lecture_words_without_changing_formula() -> None:
    normalized = normalize_pdf_text("With\u03b5=1/4, estimatorfails to be consistent. E[X]=p.")
    assert normalized == "With \u03b5=1/4, estimator fails to be consistent. E[X]=p."
