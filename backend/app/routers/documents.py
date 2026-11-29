"""Lecturer demo endpoints for module PDF documents."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile

from app.config import MAX_PDF_UPLOAD_BYTES
from app.db import connect
from app.schemas import (
    DocumentMetadataResponse,
    ModuleResponse,
    ReclassifiedDocumentResponse,
    UploadedDocumentResponse,
)
from app.seed_data import DEMO_USERS
from app.services.pdf_extraction_service import PdfExtractionService, PdfValidationError
from app.services.concept_classification import PageConceptClassifier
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

    graph = request.app.state.confusion_service.graph.graph
    if concept_id not in graph:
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

    try:
        page_concept_ids = PageConceptClassifier(
            request.app.state.confusion_service.graph
        ).classify_pages(extracted.pages, concept_id)
        return repository.create_uploaded_document(
            module_id=module_id,
            concept_id=concept_id,
            uploader_id=lecturer_id,
            pdf_bytes=pdf_bytes,
            extracted=extracted,
            page_concept_ids=page_concept_ids,
        )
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
