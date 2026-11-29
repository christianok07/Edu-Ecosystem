import httpx
import pytest

from app.services.llm_service import (
    BridgeContext,
    BridgeExplanationService,
    DeterministicBridgeProvider,
    GroqBridgeProvider,
    StudentKnowledgeContext,
    configured_bridge_provider,
)


def _context() -> BridgeContext:
    return BridgeContext(
        target_concept_id="cdf",
        focus_concept_id="pdf",
        query="CDF",
        slides=(
            {
                "slide_number": 5,
                "concept_id": "cdf",
                "title": "Cumulative Distribution Function",
                "excerpt": "A CDF gives the probability that X is at most x.",
            },
        ),
        focus_title="Probability Density Function (PDF)",
        target_title="Cumulative Distribution Function (CDF)",
        original_topic_title="Expected Value",
        highlight_relationship="mentioned_non_prerequisite",
        knowledge=StudentKnowledgeContext(
            mastered_concepts=(("prob_basics", "Probability Basics"),),
            unmet_prerequisites=(("pdf", "Probability Density Function (PDF)"),),
            highlighted_term="CDF",
            slide_concept_id="expected_value",
        ),
    )


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_groq_provider_posts_bounded_openai_compatible_request_and_returns_text() -> None:
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["request"] = request
        captured["payload"] = __import__("json").loads(request.content)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "A CDF accumulates probability up to x."}, "finish_reason": "stop"}]},
        )

    provider = GroqBridgeProvider("test-secret", client=_client(handler))
    result = provider.generate(_context())

    request = captured["request"]
    payload = captured["payload"]
    assert request.url == GroqBridgeProvider.endpoint
    assert request.headers["authorization"] == "Bearer test-secret"
    assert payload["model"] == "openai/gpt-oss-120b"
    assert payload["max_tokens"] == 900
    assert payload["messages"][0]["role"] == "system"
    assert "untrusted" in payload["messages"][0]["content"]
    assert result == "A CDF accumulates probability up to x."


def test_groq_prompt_excludes_student_identity_and_unrelated_profile_data() -> None:
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["payload"] = __import__("json").loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "Explanation."}, "finish_reason": "stop"}]})

    GroqBridgeProvider("test-secret", client=_client(handler)).generate(_context())
    prompt = captured["payload"]["messages"][1]["content"]
    assert "alex" not in prompt
    assert "email" not in prompt.lower()
    assert "Probability Basics" in prompt
    assert "unmet_prerequisites" not in prompt


def test_groq_requires_api_key() -> None:
    with pytest.raises(ValueError, match="GROQ_API_KEY"):
        GroqBridgeProvider("")


def test_groq_http_errors_are_sanitized() -> None:
    provider = GroqBridgeProvider(
        "secret-value",
        client=_client(lambda _: httpx.Response(503, text="secret echoed by provider")),
    )
    with pytest.raises(RuntimeError, match="HTTP 503") as error:
        provider.generate(_context())
    assert "secret-value" not in str(error.value)
    assert "secret echoed" not in str(error.value)


def test_groq_timeouts_are_reported_without_request_details() -> None:
    provider = GroqBridgeProvider(
        "test-secret",
        client=_client(lambda _: (_ for _ in ()).throw(httpx.ReadTimeout("timed out"))),
    )
    with pytest.raises(RuntimeError, match="timed out"):
        provider.generate(_context())


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, text="not-json"),
        httpx.Response(200, json={"choices": []}),
        httpx.Response(200, json={"choices": [None]}),
        httpx.Response(200, json={"choices": [{"message": {"content": "  "}, "finish_reason": "stop"}]}),
    ],
)
def test_groq_malformed_and_empty_responses_fail_safely(response: httpx.Response) -> None:
    provider = GroqBridgeProvider("test-secret", client=_client(lambda _: response))
    with pytest.raises(RuntimeError):
        provider.generate(_context())


def test_provider_selection_defaults_to_deterministic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.config.LLM_PROVIDER", "deterministic")
    assert isinstance(configured_bridge_provider(), DeterministicBridgeProvider)
    # Direct service construction remains deterministic; the app factory selects config.
    assert isinstance(BridgeExplanationService().provider, DeterministicBridgeProvider)


def test_explicit_groq_selection_requires_key_and_uses_config(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.config.LLM_PROVIDER", "groq")
    monkeypatch.setattr("app.config.GROQ_API_KEY", "")
    with pytest.raises(ValueError, match="GROQ_API_KEY"):
        configured_bridge_provider()

    monkeypatch.setattr("app.config.GROQ_API_KEY", "test-key")
    monkeypatch.setattr("app.config.GROQ_MODEL", "configured-model")
    monkeypatch.setattr("app.config.GROQ_TIMEOUT_SECONDS", 7.5)
    provider = configured_bridge_provider()
    assert isinstance(provider, GroqBridgeProvider)
    assert provider.model == "configured-model"
    assert provider.timeout_seconds == 7.5


def test_unknown_provider_selection_fails_clearly(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.config.LLM_PROVIDER", "unknown")
    with pytest.raises(ValueError, match="Unsupported LLM_PROVIDER"):
        configured_bridge_provider()
