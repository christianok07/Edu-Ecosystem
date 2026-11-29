"""Lecturer demo endpoints for module PDF documents."""

from __future__ import annotations

import sqlite3
from uuid import uuid4

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile

from app.config import MAX_PDF_UPLOAD_BYTES
from app.db import connect
from app.schemas import (
    DocumentMetadataResponse,
    ConfirmPrerequisiteRequest,
    ModuleResponse,
    ReclassifiedDocumentResponse,
    RegeneratedDocumentAnalysisResponse,
    UploadedDocumentResponse,
)
from app.seed_data import DEMO_USERS
from app.services.pdf_extraction_service import PdfExtractionService, PdfValidationError
from app.services.concept_classification import PageConceptClassifier, SUPPORTED_PAGE_CONCEPT_IDS
from app.services.slide_repository import DuplicateDocumentError, SlideRepository


router = APIRouter(prefix="/api/modules", tags=["modules"])
_READ_CHUNK_SIZE = 64 * 1024
_SEEDED_LECTURER_IDS = {
    str(user["id"]) for user in DEMO_USERS if user["role"] == "lecturer"
}


def _repository(request: Request) -> SlideRepository:
    return request.app.state.confusion_service.slide_repository


@router.get("", response_model=list[ModuleResponse])
def list_modules(request: Request) -> list[dict[str, str]]:
    return _repository(request).list_modules()


@router.post(
    "/{module_id}/documents",
    response_model=UploadedDocumentResponse,
    status_code=201,
)
async def upload_document(
    module_id: str,
    request: Request,
    file: UploadFile = File(...),
    concept_id: str = Form(..., min_length=1),
    lecturer_id: str = Form(..., min_length=1),
) -> dict:
    repository = _repository(request)
    if not repository.module_exists(module_id):
        raise HTTPException(status_code=404, detail=f"Unknown module: {module_id}")

    if concept_id not in SUPPORTED_PAGE_CONCEPT_IDS:
        raise HTTPException(status_code=422, detail=f"Unsupported concept for this module: {concept_id}")

    if lecturer_id not in _SEEDED_LECTURER_IDS:
        raise HTTPException(status_code=400, detail="lecturer_id must identify a seeded lecturer persona")
    with connect(request.app.state.confusion_service.database_path) as connection:
        lecturer = connection.execute(
            "SELECT role FROM users WHERE id = ?", (lecturer_id,)
        ).fetchone()
    if lecturer is None or lecturer["role"] != "lecturer":
        raise HTTPException(status_code=400, detail="lecturer_id must identify a seeded lecturer persona")

    chunks: list[bytes] = []
    total_size = 0
    while True:
        chunk = await file.read(_READ_CHUNK_SIZE)
        if not chunk:
            break
        total_size += len(chunk)
        if total_size > MAX_PDF_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail="PDF exceeds the 10 MiB upload limit. Choose a smaller file.",
            )
        chunks.append(chunk)
    pdf_bytes = b"".join(chunks)

    try:
        extracted = PdfExtractionService().extract(pdf_bytes, file.filename or "uploaded.pdf")
    except PdfValidationError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    if repository.document_hash_exists(module_id, extracted.metadata.sha256):
        raise HTTPException(status_code=400, detail="This PDF has already been uploaded to the selected module.")

    try:
        page_concept_ids = PageConceptClassifier(
            request.app.state.confusion_service.graph
        ).classify_pages(extracted.pages, concept_id)
        curriculum = request.app.state.document_curriculum_service
        existing = repository.document_materials(module_id)
        pages = [{"page_number": page.page_number, "text": page.text} for page in extracted.pages]
        analysis = curriculum.analyze(pages, existing)
        document_id = str(uuid4())
        learning_concept_id = f"uploaded_{document_id.replace('-', '')}"
        material = {"id": document_id, "pages": pages}
        suggestions = curriculum._suggestions_for_existing(material, existing, analysis["topic_title"])
        suggestions.extend(analysis["prerequisites"])
        safe_suggestions = curriculum.validate_suggestions(suggestions, document_id, learning_concept_id)
        created = repository.create_uploaded_document(
            module_id=module_id,
            concept_id=concept_id,
            uploader_id=lecturer_id,
            pdf_bytes=pdf_bytes,
            extracted=extracted,
            page_concept_ids=page_concept_ids,
            topic_title=analysis["topic_title"],
            summary=analysis["summary"],
            analysis_source=analysis["analysis_source"],
            analysis_diagnostics=analysis.get("analysis_diagnostics", ""),
            learning_concept_id=learning_concept_id,
            prerequisite_suggestions=safe_suggestions,
            assessment_questions=analysis["assessment_questions"],
            document_id=document_id,
        )
        curriculum.refresh_graph()
        request.app.state.confusion_service.bridge.set_source_slides(repository.get_all_slides())
        return created
    except KeyError as error:
        raise HTTPException(status_code=404, detail="The selected module is no longer available") from error
    except DuplicateDocumentError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except (sqlite3.DatabaseError, ValueError):
        # Do not expose SQL or internal persistence details to the client.
        raise HTTPException(
            status_code=400,
            detail="The document could not be saved. Check the PDF and try again.",
        ) from None


@router.patch("/{module_id}/prerequisites/{edge_id}/confirm")
def confirm_prerequisite(module_id: str, edge_id: int, payload: ConfirmPrerequisiteRequest, request: Request) -> dict:
    repository = _repository(request)
    if not repository.module_exists(module_id):
        raise HTTPException(status_code=404, detail=f"Unknown module: {module_id}")
    if payload.lecturer_id not in _SEEDED_LECTURER_IDS:
        raise HTTPException(status_code=400, detail="lecturer_id must identify a seeded lecturer persona")
    with connect(request.app.state.confusion_service.database_path) as connection:
        lecturer = connection.execute("SELECT role FROM users WHERE id = ?", (payload.lecturer_id,)).fetchone()
    if lecturer is None or lecturer["role"] != "lecturer":
        raise HTTPException(status_code=400, detail="lecturer_id must identify a seeded lecturer persona")
    curriculum = request.app.state.document_curriculum_service
    if not curriculum.can_confirm_prerequisite(module_id, edge_id):
        if not any(item["edge_id"] == edge_id for item in repository.prerequisite_relationships(module_id)):
            raise HTTPException(status_code=404, detail="Unknown prerequisite suggestion")
        raise HTTPException(status_code=422, detail="This prerequisite would create a cycle in the learning graph.")
    relation = repository.confirm_prerequisite(module_id, edge_id)
    if relation is None:
        raise HTTPException(status_code=404, detail="Unknown prerequisite suggestion")
    curriculum.refresh_graph()
    return relation


@router.post(
    "/{module_id}/documents/{document_id}/reclassify",
    response_model=ReclassifiedDocumentResponse,
)
def reclassify_document(
    module_id: str,
    document_id: str,
    request: Request,
    lecturer_id: str = Form(..., min_length=1),
) -> dict:
    """Re-run deterministic page classification on an already stored PDF."""
    repository = _repository(request)
    if not repository.module_exists(module_id):
        raise HTTPException(status_code=404, detail=f"Unknown module: {module_id}")
    if lecturer_id not in _SEEDED_LECTURER_IDS:
        raise HTTPException(status_code=400, detail="lecturer_id must identify a seeded lecturer persona")
    with connect(request.app.state.confusion_service.database_path) as connection:
        lecturer = connection.execute("SELECT role FROM users WHERE id = ?", (lecturer_id,)).fetchone()
    if lecturer is None or lecturer["role"] != "lecturer":
        raise HTTPException(status_code=400, detail="lecturer_id must identify a seeded lecturer persona")

    document = repository.get_document_for_reclassification(module_id, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Unknown document for this module")
    try:
        extracted = PdfExtractionService().extract(
            bytes(document["pdf_bytes"]), document["original_filename"]
        )
        if extracted.total_page_count != document["page_count"]:
            raise ValueError("Stored page count does not match the PDF")
        concepts = PageConceptClassifier(
            request.app.state.confusion_service.graph
        ).classify_pages(extracted.pages, document["concept_id"])
        slides = repository.reclassify_uploaded_document(module_id, document_id, concepts)
    except PdfValidationError:
        raise HTTPException(
            status_code=422,
            detail="The stored PDF can no longer be validated for reclassification.",
        ) from None
    except (sqlite3.DatabaseError, ValueError):
        raise HTTPException(
            status_code=422,
            detail="The stored PDF pages could not be reclassified.",
        ) from None
    if slides is None:
        raise HTTPException(status_code=404, detail="Unknown document for this module")
    return {"document_id": document_id, "slides": slides}


@router.get(
    "/{module_id}/documents",
    response_model=list[DocumentMetadataResponse],
)
def list_documents(module_id: str, request: Request) -> list[dict]:
    repository = _repository(request)
    if not repository.module_exists(module_id):
        raise HTTPException(status_code=404, detail=f"Unknown module: {module_id}")
    return repository.list_documents(module_id)


@router.post(
    "/{module_id}/documents/{document_id}/regenerate-analysis",
    response_model=RegeneratedDocumentAnalysisResponse,
)
def regenerate_document_analysis(
    module_id: str,
    document_id: str,
    request: Request,
    lecturer_id: str = Form(..., min_length=1),
) -> dict:
    """Regenerate a PDF summary and safe quiz without resetting learning history."""
    repository = _repository(request)
    if not repository.module_exists(module_id):
        raise HTTPException(status_code=404, detail=f"Unknown module: {module_id}")
    if lecturer_id not in _SEEDED_LECTURER_IDS:
        raise HTTPException(status_code=400, detail="lecturer_id must identify a seeded lecturer persona")
    with connect(request.app.state.confusion_service.database_path) as connection:
        lecturer = connection.execute("SELECT role FROM users WHERE id = ?", (lecturer_id,)).fetchone()
    if lecturer is None or lecturer["role"] != "lecturer":
        raise HTTPException(status_code=400, detail="lecturer_id must identify a seeded lecturer persona")
    materials = repository.document_materials(module_id)
    document = next((item for item in materials if item["id"] == document_id), None)
    if document is None:
        raise HTTPException(status_code=404, detail="Unknown document for this module")
    existing = [item for item in materials if item["id"] != document_id]
    try:
        analysis = request.app.state.document_curriculum_service.analyze(document["pages"], existing)
        result = repository.regenerate_document_analysis(document_id, analysis)
        if result is None:
            raise HTTPException(status_code=404, detail="Unknown document for this module")
        request.app.state.document_curriculum_service.refresh_graph()
        return {"document_id": document_id, "summary": analysis["summary"],
                "analysis_source": analysis["analysis_source"],
                "analysis_diagnostics": analysis.get("analysis_diagnostics", ""),
                "assessment_diagnostics": analysis.get("assessment_diagnostics", ""), **result}
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=422, detail="Document analysis could not be regenerated safely.") from None
