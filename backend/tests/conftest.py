import pytest

from app import config


@pytest.fixture(autouse=True)
def use_deterministic_provider_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep tests isolated from machine-specific provider settings and real API calls."""
    monkeypatch.setattr(config, "LLM_PROVIDER", "deterministic")
