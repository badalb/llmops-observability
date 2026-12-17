import json
from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime
from importlib import import_module
from pathlib import Path

import pytest
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from common.telemetry import create_provider

demo = import_module("concepts.05_prompt_versioning.demo")
NAME = demo.NAME


@pytest.fixture
def registry():
    return demo.Registry.load()


@pytest.fixture
def prompt(registry):
    return registry.get(NAME, "1.1")


def test_registry(registry, prompt):
    assert registry.versions(NAME) == ["1.0", "1.1", "1.2"]
    assert prompt.version == "1.1" and prompt.created_at.tzinfo is UTC
    with pytest.raises(KeyError):
        registry.get(NAME, "latest")


def test_invalid_file(tmp_path):
    (tmp_path / "invalid.json").write_text("{}")
    with pytest.raises(ValueError):
        demo.Registry.load(tmp_path)


def test_immutable(prompt):
    with pytest.raises(FrozenInstanceError):
        prompt.model = "changed"
    with pytest.raises(FrozenInstanceError):
        prompt.generation.temperature = 1
    names = list(prompt.required_variables)
    copied = replace(prompt, required_variables=names)
    names.clear()
    assert copied.required_variables == prompt.required_variables


def test_no_overwrite(registry, prompt):
    with pytest.raises(ValueError, match="Duplicate"):
        registry.register(prompt)
    with pytest.raises(ValueError, match="Conflicting"):
        registry.register(replace(prompt, model="other"))
    assert registry.get(NAME, prompt.version) is prompt


def test_hash(prompt):
    assert prompt.content_hash == "6950344b0f93241b58c7f8cedd72e977591b2b381082857bedc607f8daa57b6a"
    assert replace(prompt, version="1.9", description="updated",
                   required_variables=prompt.required_variables[::-1]).content_hash == prompt.content_hash
    for changes in ({"system_template": "different"}, {"model": "other"},
                    {"generation": replace(prompt.generation, temperature=0.5)},
                    {"user_template": prompt.user_template + "!"}):
        assert replace(prompt, **changes).content_hash != prompt.content_hash


def test_render(prompt):
    values = dict(demo.INPUTS, retrieved_evidence=r"{incident_summary} \1 {bad()} 🌙")
    system, user = demo.render(prompt, values)
    assert system == prompt.system_template
    assert user == (f"Incident: {values['incident_summary']}\nEvidence: {values['retrieved_evidence']}"
                    f"\nQuestion: {values['investigation_question']}")


@pytest.mark.parametrize("values", [{}, dict(demo.INPUTS, extra="x"), dict(demo.INPUTS, incident_summary=1)])
def test_bad_inputs(prompt, values):
    with pytest.raises(ValueError):
        demo.render(prompt, values)


@pytest.mark.parametrize("syntax", ["{a.b}", "{x[0]}", "{call()}", "{a!r}", "{{a}}", "{", "{undeclared}"])
def test_bad_template(prompt, syntax):
    with pytest.raises(ValueError):
        replace(prompt, system_template=syntax)


def test_deployments(registry):
    now = datetime(2025, 1, 4, tzinfo=UTC)
    manager = demo.DeploymentManager(registry, clock=lambda: now)
    with pytest.raises(KeyError):
        manager.promote(NAME, "production", "9.0", "missing")
    assert not manager.history
    manager.promote(NAME, "production", "1.0", "initial")
    with pytest.raises(ValueError):
        manager.rollback(NAME, "production", "no predecessor")
    manager.promote(NAME, "production", "1.1", "release")
    assert manager.resolve(NAME, "production").version == "1.1"
    manager.promote(NAME, "staging", "1.2", "trial")
    event = manager.rollback(NAME, "production", "restore")
    assert manager.resolve(NAME, "production").version == "1.0"
    assert manager.resolve(NAME, "staging").version == "1.2"
    assert len(manager.history) == 4 and manager.history[-1] == event
    assert (event.previous_version, event.new_version, event.timestamp, event.reason) == (
        "1.1", "1.0", now, "restore")


def test_routing(registry, prompt):
    stable = registry.get(NAME, "1.0")
    for i in range(100):
        key = str(i)
        assert demo.route(stable, prompt, key, 0) == (stable, "stable")
        assert demo.route(stable, prompt, key, 100) == (prompt, "canary")
        assert demo.route(stable, prompt, key, 10) == demo.route(stable, prompt, key, 10)


@pytest.mark.parametrize("percent", [-1, 101, float("nan"), True])
def test_invalid_percentage(registry, prompt, percent):
    with pytest.raises(ValueError):
        demo.route(registry.get(NAME, "1.0"), prompt, "session", percent)


def test_telemetry_and_replay(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "secret-canary")
    monkeypatch.setenv("LLM_EXECUTION_MODE", "live")
    exporter = InMemorySpanExporter()
    provider = create_provider(exporter, "test")
    try:
        report = demo.run_demo(provider.get_tracer("test"))
        spans = exporter.get_finished_spans()
        assert len(spans) == 2
        saved = json.loads(Path(demo.__file__).with_name("sample_output.json").read_text())
        assert report["canary_before_promotion"] == saved["canary_before_promotion"]
        assert report["final_aliases"]["production"] == "1.0"
        for span in spans:
            attrs = span.attributes
            version = {"stable": "1.0", "canary": "1.1"}[attrs["app.prompt.variant"]]
            assert attrs["app.prompt.version"] == version
            assert attrs["app.prompt.sha256"] == report["versions"][version]
            assert attrs["gen_ai.prompt.name"] == NAME
            assert attrs["gen_ai.request.model"] == "mock-rca"
            assert attrs["deployment.environment.name"] == "production"
            assert attrs["app.execution.mode"] == "mock"
            for value in (*demo.INPUTS.values(), "secret-canary", "session-", "Separate observations"):
                assert value not in span.to_json()
    finally:
        provider.shutdown()
