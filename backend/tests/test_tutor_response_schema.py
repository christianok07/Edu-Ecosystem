import pytest
from pydantic import ValidationError

from app.schemas import InterventionResponse, LearningRecommendation


def test_learning_recommendation_schema_supports_graph_and_additional_material() -> None:
    recommendation = LearningRecommendation(
        concept_id=None,
        concept_name="Additional concept",
        reason="This background is outside the module graph.",
        in_course_graph=False,
        has_lecture_material=False,
        slide_ids=[],
        is_additional_material=True,
    )

    assert recommendation.model_dump() == {
        "concept_id": None,
        "concept_name": "Additional concept",
        "reason": "This background is outside the module graph.",
        "in_course_graph": False,
        "has_lecture_material": False,
        "slide_ids": [],
        "is_additional_material": True,
    }


@pytest.mark.parametrize(
    "source",
    ["lecture_grounded", "additional_ai", "unavailable"],
)
def test_intervention_schema_accepts_documented_explanation_sources(source: str) -> None:
    intervention = InterventionResponse(
        grounded_status="no_matching_material",
        explanation_md="A clearly labelled explanation.",
        citations=[],
        explanation_source=source,
    )

    assert intervention.explanation_source == source
    assert intervention.learning_recommendations == []


def test_intervention_schema_rejects_undocumented_explanation_source() -> None:
    with pytest.raises(ValidationError):
        InterventionResponse(
            grounded_status="grounded",
            explanation_md="Explanation.",
            citations=[],
            explanation_source="unknown",
        )
