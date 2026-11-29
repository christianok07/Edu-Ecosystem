"""Typed request and response models for the implemented confusion flow."""

from typing import Literal

from pydantic import BaseModel, Field


class ConfusionRequest(BaseModel):
    user_id: str
    slide_id: int | None = None
    concept_id: str | None = None
    highlighted_term: str | None = None


class DiagnosisResponse(BaseModel):
    type: str
    focus_concept_id: str
    unmet_prerequisite_ids: list[str]
    topic_concept_id: str
    recognized_highlighted_concept_id: str | None
    investigated_concept_id: str
    highlight_relationship: str


class CitationResponse(BaseModel):
    slide_id: int
    slide_number: int
    title: str
    excerpt: str
    document_name: str | None = None
    document_id: str | None = None
    page_number: int | None = None


class LearningRecommendation(BaseModel):
    concept_id: str | None
    concept_name: str
    reason: str
    in_course_graph: bool
    has_lecture_material: bool
    slide_ids: list[int]
    is_additional_material: bool


class InterventionResponse(BaseModel):
    grounded_status: str
    explanation_md: str
    citations: list[CitationResponse]
    explanation_source: Literal["lecture_grounded", "additional_ai", "unavailable"]
    learning_recommendations: list[LearningRecommendation] = Field(default_factory=list)


class ConfusionResponse(BaseModel):
    event_id: int
    diagnosis: DiagnosisResponse
    intervention: InterventionResponse


class AssessmentAnswer(BaseModel):
    assessment_id: int
    selected_index: int


class AssessmentSubmission(BaseModel):
    user_id: str
    concept_id: str
    answers: list[AssessmentAnswer]


class PeerHelpRequest(BaseModel):
    user_id: str
    mentor_id: str
    concept_id: str
    slide_id: int | None = None
    highlighted_term: str | None = None


class PeerHelpCompletion(BaseModel):
    successful: bool


class MentorPreferences(BaseModel):
    mentor_opt_in: bool
    is_available: bool


class SimulateConfusionRequest(BaseModel):
    count: int = Field(default=20, ge=0, le=20)
    document_id: str | None = Field(default=None, min_length=1)


class ModuleResponse(BaseModel):
    id: str
    title: str


class DocumentMetadataResponse(BaseModel):
    id: str
    module_id: str
    concept_id: str
    original_filename: str
    uploader_id: str
    file_size: int
    page_count: int
    sha256: str
    uploaded_at: str
    learning_concept_id: str | None = None
    topic_title: str = ""
    summary: str = ""
    analysis_source: str = "unavailable"
    analysis_diagnostics: str = ""
    assessment_count: int = 0
    assessment_source: str | None = None
    prerequisite_relationships: list[dict] = Field(default_factory=list)


class UploadedSlideResponse(BaseModel):
    id: int
    slide_number: int
    page_number: int
    concept_id: str
    title: str


class UploadedDocumentResponse(BaseModel):
    document: DocumentMetadataResponse
    slides: list[UploadedSlideResponse]


class ConfirmPrerequisiteRequest(BaseModel):
    lecturer_id: str = Field(min_length=1)


class ReclassifiedDocumentResponse(BaseModel):
    document_id: str
    slides: list[UploadedSlideResponse]


class RegeneratedDocumentAnalysisResponse(BaseModel):
    document_id: str
    summary: str
    analysis_source: str
    analysis_diagnostics: str = ""
    assessment_status: str
    assessment_count: int
    assessment_diagnostics: str = ""


class SlideResponse(BaseModel):
    id: int
    slide_number: int
    concept_id: str
    title: str
    content_md: str
    key_terms: list[str]
    document_id: str | None = None
    document_name: str | None = None
    page_number: int | None = None
