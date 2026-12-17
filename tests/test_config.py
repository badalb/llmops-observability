import pytest

from common.config import load_settings


def test_offline_defaults(monkeypatch, tmp_path):
    for name in ("LLM_EXECUTION_MODE", "OPENAI_MODEL", "OPENAI_API_KEY"):
        monkeypatch.delenv(name, raising=False)

    settings = load_settings(tmp_path / ".env")
    assert settings.execution_mode == "mock"
    assert settings.model == "gpt-4o-mini"
    assert settings.api_key is None


def test_live_configuration(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("LLM_EXECUTION_MODE=live\nOPENAI_MODEL=file-model\n")
    monkeypatch.delenv("LLM_EXECUTION_MODE", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_MODEL", "override")
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        load_settings(env_file)

    monkeypatch.setenv("OPENAI_API_KEY", "dummy-test-value")
    settings = load_settings(env_file)
    assert settings.model == "override"
    assert "dummy-test-value" not in repr(settings)
