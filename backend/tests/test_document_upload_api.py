from __future__ import annotations

from hashlib import sha256
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.config import MAX_PDF_UPLOAD_BYTES
from app.db import connect
from app.main import create_app
from app.seed_data import DEMO_MODULE


def _pdf(page_texts: list[str | None], password: str | None = None) -> bytes:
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


def _upload(client: TestClient, file_bytes: bytes, filename: str = "lecture.pdf", **data):
    form = {"concept_id": "pdf", "lecturer_id": "lecturer", **data}
    return client.post(
        f"/api/modules/{DEMO_MODULE['id']}/documents",
        data=form,
        files={"file": (filename, file_bytes, "application/pdf")},
    )


def test_module_list_contains_seeded_probability_statistics_module(tmp_path) -> None:
    with TestClient(create_app(tmp_path / "modules.sqlite3")) as client:
        response = client.get("/api/modules")
    assert response.status_code == 200
    assert response.json() == [DEMO_MODULE]


def test_single_page_upload_returns_document_and_unique_slide_reference(tmp_path) -> None:
    app = create_app(tmp_path / "single-upload.sqlite3")
    pdf_bytes = _pdf(["A probability density function integrates to one."])
    with TestClient(app) as client:
        response = _upload(client, pdf_bytes, r"C:\private\lecture.pdf")
        persisted = app.state.confusion_service.slide_repository.get_all_slides()

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["document"]["module_id"] == DEMO_MODULE["id"]
    assert body["document"]["concept_id"] == "pdf"
    assert body["document"]["original_filename"] == "lecture.pdf"
    assert body["document"]["uploader_id"] == "lecturer"
    assert body["document"]["file_size"] == len(pdf_bytes)
    assert body["document"]["page_count"] == 1
    assert body["document"]["sha256"] == sha256(pdf_bytes).hexdigest()
    assert body["document"]["uploaded_at"]
    assert body["slides"] == [{
        "id": 11,
        "slide_number": 11,
        "page_number": 1,
        "concept_id": "pdf",
        "title": "lecture.pdf — page 1",
    }]
    assert [slide["id"] for slide in persisted[:10]] == list(range(1, 11))
    assert persisted[10]["id"] == 11
    assert persisted[10]["content_md"] == "A probability density function integrates to one."


def test_multi_page_upload_preserves_pdf_page_numbers_and_appends_order(tmp_path) -> None:
    app = create_app(tmp_path / "multi-upload.sqlite3")
    with TestClient(app) as client:
        response = _upload(
            client,
            _pdf(["Page one text.", None, "Page three text."]),
            "three-pages.pdf",
        )
        all_slides = app.state.confusion_service.slide_repository.get_all_slides()

    assert response.status_code == 201, response.text
    assert [slide["page_number"] for slide in response.json()["slides"]] == [1, 2, 3]
    assert [slide["slide_number"] for slide in response.json()["slides"]] == [11, 12, 13]
    assert [slide["id"] for slide in response.json()["slides"]] == [11, 12, 13]
    uploaded = all_slides[10:]
    assert [slide["page_number"] for slide in uploaded] == [1, 2, 3]
    assert [slide["content_md"] for slide in uploaded] == [
        "Page one text.", "", "Page three text."
    ]


def test_upload_classifies_mixed_topic_pages_without_changing_seed_slides(tmp_path) -> None:
    app = create_app(tmp_path / "classified-upload.sqlite3")
    with TestClient(app) as client:
        response = _upload(
            client,
            _pdf([
                "A probability density function describes a continuous random variable.",
                "The cumulative distribution function F(x) gives probability up to x.",
                "Expected Value is a probability-weighted average of outcomes.",
            ]),
            "mixed.pdf",
            concept_id="prob_basics",
        )
        slides = app.state.confusion_service.slide_repository.list_slides()

    assert response.status_code == 201, response.text
    assert [slide["id"] for slide in slides[:10]] == list(range(1, 11))
    assert [slide["concept_id"] for slide in response.json()["slides"]] == [
        "pdf", "cdf", "expected_value"
    ]
    assert [slide["page_number"] for slide in response.json()["slides"]] == [1, 2, 3]


def test_ambiguous_upload_page_uses_selected_concept_not_filename(tmp_path) -> None:
    app = create_app(tmp_path / "ambiguous-classified-upload.sqlite3")
    with TestClient(app) as client:
        response = _upload(
            client,
            _pdf(["Download the PDF file for the lecture."]),
            "variance-probability-density-notes.pdf",
            concept_id="variance",
        )

    assert response.status_code == 201, response.text
    assert response.json()["slides"][0]["concept_id"] == "variance"


def test_reclassification_is_idempotent_and_does_not_duplicate_document_or_slides(tmp_path) -> None:
    app = create_app(tmp_path / "reclassify-upload.sqlite3")
    with TestClient(app) as client:
        upload = _upload(
            client,
            _pdf([
                "A probability density function describes a continuous random variable.",
                "The cumulative distribution function F(x) gives probability up to x.",
            ]),
            "reclassify.pdf",
            concept_id="prob_basics",
        )
        document_id = upload.json()["document"]["id"]
        path = f"/api/modules/{DEMO_MODULE['id']}/documents/{document_id}/reclassify"
        first = client.post(path, data={"lecturer_id": "lecturer"})
        second = client.post(path, data={"lecturer_id": "lecturer"})
        all_slides = app.state.confusion_service.slide_repository.list_slides()
        documents = client.get(f"/api/modules/{DEMO_MODULE['id']}/documents").json()

    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    assert [row["concept_id"] for row in first.json()["slides"]] == ["pdf", "cdf"]
    assert [slide["id"] for slide in all_slides[:10]] == list(range(1, 11))
    assert len(all_slides) == 12
    assert len(documents) == 1


def test_uploaded_slide_confusion_uses_repository_evidence_and_cites_original_pdf_page(tmp_path) -> None:
    app = create_app(tmp_path / "uploaded-slide-tutor.sqlite3")
    page_text = (
        "A probability density function uses a normalizing constant. "
        "The normalizing constant makes the integral equal to one."
    )
    with TestClient(app) as client:
        upload = _upload(client, _pdf([page_text]), "density-week.pdf", concept_id="pdf")
        assert upload.status_code == 201, upload.text
        document = upload.json()["document"]
        uploaded_slide = upload.json()["slides"][0]
        response = client.post("/api/confusion", json={
            "user_id": "alex",
            "slide_id": uploaded_slide["id"],
            "concept_id": "pdf",
            "highlighted_term": "normalizing constant",
        })
        summary = client.get("/api/dashboard/summary").json()
        pulse = client.get("/api/confusion/pulse").json()

    assert response.status_code == 200, response.text
    citations = response.json()["intervention"]["citations"]
    uploaded_citations = [item for item in citations if item["slide_id"] == uploaded_slide["id"]]
    assert len(uploaded_citations) == 1
    citation = uploaded_citations[0]
    assert citation["document_id"] == document["id"]
    assert citation["document_name"] == "density-week.pdf"
    assert citation["page_number"] == 1
    assert citation["excerpt"] == page_text
    # Prerequisite-focus material remains retrieval context, not direct evidence for this term.
    assert all(item["slide_id"] == uploaded_slide["id"] for item in citations)
    assert any(row["slide_id"] == uploaded_slide["id"] for row in pulse["by_slide"])
    dashboard_slide = next(row for row in summary["by_slide"] if row["slide_id"] == uploaded_slide["id"])
    assert dashboard_slide["count"] == 1
    assert "user_id" not in summary

    retrieval = app.state.confusion_service.bridge.retrieval.retrieve(
        "pdf", search_term="normalizing constant", focus_concept_id="prob_basics"
    )
    assert [item["slide_id"] for item in retrieval["direct_support_slides"]] == [uploaded_slide["id"]]
    assert retrieval["context_slides"]
    assert all(item["concept_id"] == "prob_basics" for item in retrieval["context_slides"])


@pytest.mark.parametrize(
    ("module_id", "form_data", "status"),
    [
        ("missing-module", {"concept_id": "pdf", "lecturer_id": "lecturer"}, 404),
        (DEMO_MODULE["id"], {"concept_id": "quantum", "lecturer_id": "lecturer"}, 422),
        (DEMO_MODULE["id"], {"concept_id": "pdf", "lecturer_id": "alex"}, 400),
        (DEMO_MODULE["id"], {"concept_id": "pdf", "lecturer_id": "nobody"}, 400),
    ],
)
def test_upload_validates_module_concept_and_seeded_lecturer(tmp_path, module_id, form_data, status) -> None:
    with TestClient(create_app(tmp_path / f"validation-{status}-{module_id}.sqlite3")) as client:
        response = client.post(
            f"/api/modules/{module_id}/documents",
            data=form_data,
            files={"file": ("valid.pdf", _pdf(["Text."]), "application/pdf")},
        )
    assert response.status_code == status


@pytest.mark.parametrize(
    ("pdf_bytes", "status", "detail"),
    [
        (b"not a pdf", 422, "PDF signature"),
        (b"", 422, "empty"),
        (b"%PDF-1.7\\nmalformed", 422, "malformed"),
        (_pdf(["encrypted"], password="secret"), 422, "Encrypted"),
        (_image_only_pdf(), 422, "image-only"),
        (b"%PDF-1.7 " + b"x" * MAX_PDF_UPLOAD_BYTES, 413, "10 MiB"),
    ],
)
def test_upload_rejects_invalid_pdf_and_oversized_payloads(tmp_path, pdf_bytes, status, detail) -> None:
    with TestClient(create_app(tmp_path / f"invalid-pdf-{status}-{len(pdf_bytes)}.sqlite3")) as client:
        response = _upload(client, pdf_bytes)
    assert response.status_code == status
    assert detail.lower() in response.json()["detail"].lower()


def test_upload_rolls_back_document_and_pages_if_a_page_insert_fails(tmp_path) -> None:
    app = create_app(tmp_path / "atomic-upload.sqlite3")
    with TestClient(app) as client:
        with connect(app.state.confusion_service.database_path) as connection:
            connection.execute(
                """CREATE TRIGGER reject_uploaded_page BEFORE INSERT ON slides
                   WHEN NEW.source_type = 'uploaded'
                   BEGIN SELECT RAISE(ABORT, 'test-only insertion failure'); END"""
            )
        response = _upload(client, _pdf(["First page.", "Second page."]))
        with connect(app.state.confusion_service.database_path) as connection:
            documents = connection.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
            uploaded_slides = connection.execute(
                "SELECT COUNT(*) FROM slides WHERE source_type = 'uploaded'"
            ).fetchone()[0]

    assert response.status_code == 400
    assert "test-only" not in response.text
    assert documents == 0
    assert uploaded_slides == 0


def test_duplicate_pdf_upload_is_rejected_without_duplicate_rows(tmp_path) -> None:
    app = create_app(tmp_path / "duplicate-upload.sqlite3")
    pdf_bytes = _pdf(["Same document content."])
    with TestClient(app) as client:
        first = _upload(client, pdf_bytes, "one.pdf")
        second = _upload(client, pdf_bytes, "renamed-copy.pdf")
        documents = client.get(f"/api/modules/{DEMO_MODULE['id']}/documents").json()

    assert first.status_code == 201
    assert second.status_code == 400
    assert "already been uploaded" in second.json()["detail"]
    assert len(documents) == 1
    assert documents[0]["original_filename"] == "one.pdf"


def test_document_listing_excludes_pdf_bytes_and_unknown_module_is_404(tmp_path) -> None:
    app = create_app(tmp_path / "document-list.sqlite3")
    with TestClient(app) as client:
        _upload(client, _pdf(["Stored content."]))
        response = client.get(f"/api/modules/{DEMO_MODULE['id']}/documents")
        missing = client.get("/api/modules/missing-module/documents")
    assert response.status_code == 200
    assert len(response.json()) == 1
    assert "pdf_bytes" not in response.json()[0]
    assert "pdf_bytes" not in response.text
    assert missing.status_code == 404


def test_uploaded_document_and_pages_survive_demo_reset_and_seed_slides_stay_unchanged(tmp_path) -> None:
    app = create_app(tmp_path / "reset-upload.sqlite3")
    with TestClient(app) as client:
        seed_before = client.get("/api/slides").json()
        uploaded = _upload(client, _pdf(["Uploaded PDF content."]), "new-notes.pdf")
        reset = client.post("/api/demo/reset")
        document_list = client.get(f"/api/modules/{DEMO_MODULE['id']}/documents").json()
        slides_after = client.get("/api/slides").json()

    assert uploaded.status_code == 201
    assert reset.status_code == 200
    assert len(document_list) == 1
    assert slides_after[:10] == seed_before
    assert len(slides_after) == 11
    assert slides_after[10]["document_id"] == uploaded.json()["document"]["id"]
    assert slides_after[10]["page_number"] == 1
    assert len(seed_before) == 10
    with connect(app.state.confusion_service.database_path) as connection:
        uploaded_doc_count = connection.execute(
            "SELECT COUNT(*) FROM documents WHERE sha256 = ?",
            (uploaded.json()["document"]["sha256"],),
        ).fetchone()[0]
        uploaded_slide_count = connection.execute(
            "SELECT COUNT(*) FROM slides WHERE source_type = 'uploaded'"
        ).fetchone()[0]
    assert uploaded_doc_count == 1
    assert uploaded_slide_count == 1


def test_slide_api_returns_uploaded_pages_with_source_metadata_and_all_filters(tmp_path) -> None:
    app = create_app(tmp_path / "persisted-slide-api.sqlite3")
    with TestClient(app) as client:
        seeded_before = client.get("/api/slides").json()
        upload = _upload(
            client,
            _pdf(["PDF page one text.", "PDF page two text."]),
            "uploaded-density.pdf",
        )
        all_slides = client.get("/api/slides").json()
        by_module = client.get("/api/slides", params={"module_id": DEMO_MODULE["id"]}).json()
        by_concept = client.get("/api/slides", params={"concept_id": "pdf"}).json()
        combined = client.get(
            "/api/slides",
            params={"module_id": DEMO_MODULE["id"], "concept_id": "pdf"},
        ).json()
        repeated = client.get("/api/slides").json()

    assert upload.status_code == 201
    assert all_slides[:10] == seeded_before
    assert [slide["id"] for slide in all_slides] == list(range(1, 13))
    uploaded = all_slides[10:]
    document_id = upload.json()["document"]["id"]
    assert [slide["slide_number"] for slide in uploaded] == [11, 12]
    assert [slide["page_number"] for slide in uploaded] == [1, 2]
    assert [slide["content_md"] for slide in uploaded] == [
        "PDF page one text.", "PDF page two text."
    ]
    assert all(slide["document_id"] == document_id for slide in uploaded)
    assert all(slide["document_name"] == "uploaded-density.pdf" for slide in uploaded)
    assert len(by_module) == 12
    assert [slide["id"] for slide in by_concept] == [3, 4, 11, 12]
    assert combined == by_concept
    assert repeated == all_slides
    assert all(
        {"document_id", "document_name", "page_number"}.isdisjoint(slide)
        for slide in all_slides[:10]
    )


def test_persisted_slide_api_keeps_uploaded_pages_after_demo_reset(tmp_path) -> None:
    with TestClient(create_app(tmp_path / "slide-reset-api.sqlite3")) as client:
        upload = _upload(client, _pdf(["Persist after reset."]), "persist.pdf")
        client.post("/api/demo/reset")
        response = client.get("/api/slides")

    assert upload.status_code == 201
    uploaded_slides = [slide for slide in response.json() if slide.get("document_id")]
    assert len(uploaded_slides) == 1
    assert uploaded_slides[0]["document_id"] == upload.json()["document"]["id"]
    assert uploaded_slides[0]["content_md"] == "Persist after reset."
