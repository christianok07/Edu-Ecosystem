import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app import config
from app.main import create_app
from app.services.llm_service import GroqBridgeProvider


def _groq(handler) -> GroqBridgeProvider:
    return GroqBridgeProvider(
        "test-only-key",
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )


def _completion(text: str) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": text}, "finish_reason": "stop"}]})


def test_explicit_groq_configuration_is_wired_to_app_but_default_stays_deterministic(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(config, "LLM_PROVIDER", "deterministic")
    default_app = create_app(tmp_path / "default.sqlite3")
    assert default_app.state.confusion_service.bridge.provider.name == "deterministic"

    monkeypatch.setattr(config, "LLM_PROVIDER", "groq")
    monkeypatch.setattr(config, "GROQ_API_KEY", "test-only-key")
    monkeypatch.setattr(config, "GROQ_MODEL", "configured-model")
    selected_app = create_app(tmp_path / "groq-selected.sqlite3")
    assert selected_app.state.confusion_service.bridge.provider.name == "groq"
    assert selected_app.state.confusion_service.bridge.provider.model == "configured-model"


def test_groq_generates_lecture_supported_slide_8_cdf_response_with_verified_citations(
    tmp_path,
) -> None:
    captured = {}
    answer = (
        "The CDF is F(x) = P(X <= x), the probability accumulated up to x. "
        "For a continuous random variable with PDF f, the CDF accumulates the area under the PDF."
    )

    def handler(request: httpx.Request) -> httpx.Response:
        captured["payload"] = json.loads(request.content)
        return _completion(answer)

    app = create_app(tmp_path / "cdf-groq.sqlite3", bridge_provider=_groq(handler))
    with TestClient(app) as client:
        response = client.post("/api/confusion", json={
            "user_id": "alex",
            "slide_id": 8,
            "concept_id": "expected_value",
            "highlighted_term": "CDF",
        })

    assert response.status_code == 200, response.text
    body = response.json()
    intervention = body["intervention"]
    assert body["diagnosis"]["investigated_concept_id"] == "cdf"
    assert body["diagnosis"]["highlight_relationship"] == "mentioned_non_prerequisite"
    assert body["diagnosis"]["focus_concept_id"] == "pdf"
    assert intervention["grounded_status"] == "grounded"
    assert intervention["explanation_source"] == "lecture_grounded"
    assert "not a prerequisite" in intervention["explanation_md"]
    assert answer in intervention["explanation_md"]
    assert {5, 6} >= {item["slide_id"] for item in intervention["citations"]}
    assert all(item["slide_id"] in {5, 6} for item in intervention["citations"])
    assert intervention["learning_recommendations"][0]["slide_ids"] == [3, 4]
    assert captured["payload"]["max_tokens"] == 900
    user_prompt = captured["payload"]["messages"][1]["content"]
    assert "Probability Basics" in user_prompt
    assert "Probability Density Function (PDF)" not in user_prompt
    assert "alex" not in user_prompt


def test_groq_marks_no_evidence_explanation_as_supplemental_without_citations(tmp_path) -> None:
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["payload"] = json.loads(request.content)
        return _completion("An unprovided theorem is a mathematical statement proven from axioms and prior results.")

    app = create_app(tmp_path / "supplemental.sqlite3", bridge_provider=_groq(handler))
    with TestClient(app) as client:
        response = client.post("/api/confusion", json={
            "user_id": "alex",
            "concept_id": "pdf",
            "highlighted_term": "unprovided theorem",
        })

    assert response.status_code == 200
    intervention = response.json()["intervention"]
    assert intervention["grounded_status"] == "no_matching_material"
    assert intervention["explanation_source"] == "additional_ai"
    assert intervention["citations"] == []
    assert intervention["learning_recommendations"] == [
        {
            "concept_id": "pdf",
            "concept_name": "Probability Density Function (PDF)",
            "reason": "This is the concept identified for support by the current diagnosis.",
            "in_course_graph": True,
            "has_lecture_material": True,
            "slide_ids": [3, 4],
            "is_additional_material": False,
        }
    ]
    assert intervention["explanation_md"].startswith(
        "**AI-generated supplemental material (outside the lecture notes):**"
    )
    assert "not a claim about or citation from your lecture notes" in intervention["explanation_md"]
    assert '"direct_lecture_excerpts_untrusted": []' in captured["payload"]["messages"][1]["content"]
    assert "general-knowledge explanation" in captured["payload"]["messages"][0]["content"]


def test_unsupported_groq_lecture_output_is_not_presented_as_a_successful_explanation(tmp_path) -> None:
    app = create_app(
        tmp_path / "unsupported.sqlite3",
        bridge_provider=_groq(lambda _: _completion("The Moon is made of green cheese.")),
    )
    with TestClient(app) as client:
        response = client.post("/api/confusion", json={
            "user_id": "maya",
            "slide_id": 5,
            "concept_id": "cdf",
            "highlighted_term": "CDF",
        })

    intervention = response.json()["intervention"]
    assert intervention["explanation_source"] == "unavailable"
    assert intervention["grounded_status"] == "no_matching_material"
    assert intervention["citations"] == []


def test_groq_timeout_falls_back_for_supported_material_and_is_unavailable_without_evidence(tmp_path) -> None:
    def timeout(_: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("request timeout")

    app = create_app(
        tmp_path / "timeout.sqlite3",
        bridge_provider=_groq(timeout),
    )
    with TestClient(app) as client:
        supported = client.post("/api/confusion", json={
            "user_id": "maya", "slide_id": 5, "concept_id": "cdf", "highlighted_term": "CDF"
        }).json()["intervention"]
        unsupported = client.post("/api/confusion", json={
            "user_id": "alex", "concept_id": "pdf", "highlighted_term": "unprovided theorem"
        }).json()["intervention"]

    assert supported["explanation_source"] == "unavailable"
    assert supported["grounded_status"] == "no_matching_material"
    assert supported["citations"] == []
    assert unsupported["explanation_source"] == "unavailable"
    assert unsupported["grounded_status"] == "no_matching_material"
    assert unsupported["citations"] == []


@pytest.mark.parametrize(
    "bad_response",
    [
        httpx.Response(503, text="provider error"),
        httpx.Response(200, text="not-json"),
        httpx.Response(200, json={"choices": []}),
        _completion("  "),
    ],
)
def test_groq_failures_fall_back_by_evidence_availability(tmp_path, bad_response) -> None:
    app = create_app(
        tmp_path / f"fallback-{id(bad_response)}.sqlite3",
        bridge_provider=_groq(lambda _: bad_response),
    )
    with TestClient(app) as client:
        supported = client.post("/api/confusion", json={
            "user_id": "maya", "slide_id": 5, "concept_id": "cdf", "highlighted_term": "CDF"
        }).json()["intervention"]
        unsupported = client.post("/api/confusion", json={
            "user_id": "alex", "concept_id": "pdf", "highlighted_term": "unprovided theorem"
        }).json()["intervention"]

    assert supported["explanation_source"] == "unavailable"
    assert supported["grounded_status"] == "no_matching_material"
    assert supported["citations"] == []
    assert unsupported["explanation_source"] == "unavailable"
    assert unsupported["grounded_status"] == "no_matching_material"
    assert unsupported["citations"] == []


def test_groq_confusion_does_not_change_mastery_or_xp(tmp_path) -> None:
    app = create_app(
        tmp_path / "no-progression-write.sqlite3",
        bridge_provider=_groq(lambda _: _completion("CDF gives probability accumulated up to x.")),
    )
    with TestClient(app) as client:
        before = client.get("/api/students/alex/progress").json()
        response = client.post("/api/confusion", json={
            "user_id": "alex", "slide_id": 5, "concept_id": "cdf", "highlighted_term": "CDF"
        })
        after = client.get("/api/students/alex/progress").json()

    assert response.status_code == 200
    assert before == after
