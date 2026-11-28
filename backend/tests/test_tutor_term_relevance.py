import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services.llm_service import GroqBridgeProvider


def test_bernoulli_variable_on_expected_value_slide_gets_direct_grounded_answer(tmp_path) -> None:
    app = create_app(tmp_path / "bernoulli-relevance.sqlite3")
    with TestClient(app) as client:
        response = client.post("/api/confusion", json={
            "user_id": "alex",
            "slide_id": 8,
            "concept_id": "expected_value",
            "highlighted_term": "Bernoulli variable",
        })

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["diagnosis"]["type"] == "prerequisite_gap"
    assert body["diagnosis"]["focus_concept_id"] == "pdf"
    intervention = body["intervention"]
    assert intervention["grounded_status"] == "grounded"
    assert intervention["explanation_source"] == "lecture_grounded"
    assert intervention["explanation_md"].startswith("**Direct answer:**")
    assert "Bernoulli random variable" in intervention["explanation_md"]
    assert "Prerequisite bridge" not in intervention["explanation_md"]
    assert [citation["slide_id"] for citation in intervention["citations"]] == [8]
    assert intervention["citations"][0]["excerpt"].find("Bernoulli random variable") >= 0
    assert [item["concept_id"] for item in intervention["learning_recommendations"]] == ["pdf"]
    assert intervention["learning_recommendations"][0]["slide_ids"] == [3, 4]


def test_quantum_entanglement_on_slide_8_is_labeled_supplemental_without_citations(tmp_path) -> None:
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["payload"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "Quantum entanglement is a shared quantum state in which measurements of separated systems are correlated."}, "finish_reason": "stop"}]},
        )

    provider = GroqBridgeProvider(
        "test-only-key",
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    app = create_app(tmp_path / "quantum-relevance.sqlite3", bridge_provider=provider)
    with TestClient(app) as client:
        response = client.post("/api/confusion", json={
            "user_id": "alex",
            "slide_id": 8,
            "concept_id": "expected_value",
            "highlighted_term": "quantum entanglement",
        })

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["diagnosis"]["focus_concept_id"] == "pdf"
    intervention = body["intervention"]
    assert intervention["grounded_status"] == "no_matching_material"
    assert intervention["explanation_source"] == "additional_ai"
    assert "quantum entanglement" in intervention["explanation_md"].lower()
    assert intervention["citations"] == []
    assert intervention["learning_recommendations"][0]["slide_ids"] == [3, 4]
    prompt = captured["payload"]["messages"][1]["content"]
    assert '"requested_subject_untrusted": "quantum entanglement"' in prompt
    assert '"slide_topic_context_only": "Expected Value"' in prompt
    assert '"concept_to_explain"' not in prompt


def test_single_word_quantum_supplemental_answer_stays_on_subject(tmp_path) -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={
            "choices": [{
                "message": {"content": "Quantum refers to discrete physical quantities or states at very small scales."},
                "finish_reason": "stop",
            }]
        })

    provider = GroqBridgeProvider(
        "test-only-key",
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    app = create_app(tmp_path / "quantum-term.sqlite3", bridge_provider=provider)
    with TestClient(app) as client:
        response = client.post("/api/confusion", json={
            "user_id": "alex",
            "slide_id": 8,
            "concept_id": "expected_value",
            "highlighted_term": "quantum",
        })

    intervention = response.json()["intervention"]
    assert intervention["explanation_source"] == "additional_ai"
    assert intervention["grounded_status"] == "no_matching_material"
    assert intervention["citations"] == []
    assert "Quantum refers to discrete physical quantities or states at very small scales." in intervention["explanation_md"]


def test_quantum_custom_question_is_the_primary_subject(tmp_path) -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={
            "choices": [{
                "message": {"content": "Quantum entanglement is a connection between quantum systems whose measurement outcomes are correlated."},
                "finish_reason": "stop",
            }]
        })

    provider = GroqBridgeProvider(
        "test-only-key",
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    app = create_app(tmp_path / "quantum-question.sqlite3", bridge_provider=provider)
    with TestClient(app) as client:
        response = client.post("/api/confusion", json={
            "user_id": "alex",
            "slide_id": 8,
            "concept_id": "expected_value",
            "highlighted_term": "What is quantum entanglement?",
        })

    assert response.status_code == 200
    intervention = response.json()["intervention"]
    assert intervention["explanation_source"] == "additional_ai"
    assert intervention["grounded_status"] == "no_matching_material"
    assert "quantum entanglement" in intervention["explanation_md"].lower()
    assert "Expected Value" not in intervention["explanation_md"]
    assert intervention["citations"] == []


@pytest.mark.parametrize(
    ("content", "finish_reason"),
    [
        ("Expected Value is the average of possible outcomes.", "stop"),
        ("Expected Value is the average of outcomes. Quantum is a physics term.", "stop"),
        ("Quantum is a physical system whose state can", "length"),
        ("Quantum is a physical system whose state can", "stop"),
    ],
)
def test_irrelevant_or_incomplete_supplemental_text_is_unavailable(
    tmp_path, content: str, finish_reason: str
) -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={
            "choices": [{
                "message": {"content": content},
                "finish_reason": finish_reason,
            }]
        })

    provider = GroqBridgeProvider(
        "test-only-key",
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    app = create_app(tmp_path / f"invalid-supplement-{finish_reason}-{len(content)}.sqlite3", bridge_provider=provider)
    with TestClient(app) as client:
        response = client.post("/api/confusion", json={
            "user_id": "alex",
            "slide_id": 8,
            "concept_id": "expected_value",
            "highlighted_term": "quantum",
        })

    assert response.status_code == 200
    intervention = response.json()["intervention"]
    assert intervention["explanation_source"] == "unavailable"
    assert intervention["grounded_status"] == "no_matching_material"
    assert intervention["citations"] == []
    assert content not in intervention["explanation_md"]

