import json
import socket
from importlib import import_module

import pytest
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from common.telemetry import create_provider

BASE = "concepts.08_quality_regression."
demo = import_module(BASE + "demo")
analysis = import_module(BASE + "regression_analyzer")
gate = import_module(BASE + "quality_gate")
cli = import_module(BASE + "cli")


@pytest.fixture(scope="module")
def replay(tmp_path_factory):
    store = demo.EvaluationStore(tmp_path_factory.mktemp("quality"))
    exporter = InMemorySpanExporter()
    provider = create_provider(exporter, "test")
    try:
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(socket.socket, "connect", lambda *_: pytest.fail("network"))
            patch.setenv("LLM_EXECUTION_MODE", "live")
            result = demo.replay(store, provider.get_tracer("test"))
        yield store, result, exporter.get_finished_spans()
    finally:
        provider.shutdown()


@pytest.fixture
def pair(replay):
    store, data, _ = replay
    return (store.load(data["approvals"][0]["run_id"]),
            store.load(data["scenarios"]["improved"]["candidate_id"]))


def test_baseline_history(replay):
    store, data, _ = replay
    manager = demo.BaselineManager(store)
    assert manager.history() == data["approvals"]
    assert manager.approved()["run_id"] == data["scenarios"]["improved"]["candidate_id"]
    assert manager.approved()["run_id"] != store.latest_completed()["run_id"]
    with pytest.raises(ValueError):
        manager.approve(data["scenarios"]["partial"]["candidate_id"], "invalid")
    with pytest.raises(FileNotFoundError):
        manager.approve("missing", "invalid")
    assert len(manager.history()) == 2


def test_explicit_approval(tmp_path, pair):
    a, b = pair
    store = demo.EvaluationStore(tmp_path)
    manager = demo.BaselineManager(store)
    store.save(a)
    store.save(b)
    with pytest.raises(ValueError):
        manager.approved()
    manager.approve(a["run_id"], "reviewed")
    assert manager.approved() == a
    assert gate.decide(analysis.analyze(a, b), a, b, gate.load_policy())["decision"] == "PASS"
    assert manager.approved() == a


@pytest.mark.parametrize("section,key", [
    ("config", "dataset_sha256"), ("config", "evaluator_version"), ("config", "execution_mode"),
    ("methodology", "scoring"), ("methodology", "latency_unit"), ("methodology", "latency_source"),
    ("methodology", "metrics"), ("methodology", "currency"),
])
def test_incompatible(pair, section, key):
    a, b = pair
    b[section][key] = "changed"
    result = analysis.analyze(a, b)
    assert key in result["reasons"]
    assert not result["comparable"] and not result["metrics"]


def test_compatible_changes(pair):
    a, b = pair
    b["config"].update(model="mock-new", application_version="changed", retrieval_id="kb")
    b["examples"].reverse()
    result = analysis.analyze(a, b)
    assert result["comparable"]
    assert set(result["application_changes"]) == {"model", "application_version", "retrieval_id", "prompt_version"}
    assert result["metrics"]["task_success_rate"]["change_pp"] == pytest.approx(100/18)


def test_changes():
    delta = analysis.change(.8, .6)
    assert delta["absolute_change"] == pytest.approx(-.2)
    assert delta["change_pp"] == -20
    assert delta["relative_pct"] == pytest.approx(-25)
    assert delta["direction"] == "deteriorated"
    assert analysis.change(0, .1)["relative_pct"] is None
    assert analysis.change(.8, None)["absolute_change"] is None


@pytest.mark.parametrize("name,decision,rule", [
    ("improved", "PASS", None), ("critical", "FAIL", "category.structured"),
    ("overall", "FAIL", "max_drop_pp"), ("overall", "FAIL", "task_success_rate"),
    ("missing", "FAIL", "coverage"), ("cost", "FAIL", "max_cost_increase_pct"),
    ("latency", "FAIL", "max_p95_increase_pct"), ("warning", "PASS", "p95_warning_pct"),
    ("partial", "INCONCLUSIVE", "run_integrity"), ("small_sample", "INCONCLUSIVE", "sample_size"),
    ("incompatible", "INCONCLUSIVE", "comparability"),
])
def test_scenarios(replay, name, decision, rule):
    report = replay[1]["scenarios"][name]
    assert report["decision"] == decision and report["deployment_eligible"] == (decision == "PASS")
    if rule:
        assert any(c["name"] == rule and c["result"] != "pass" for c in report["checks"])
    assert json.loads(json.dumps(report)) == report


def test_example_pairs(replay):
    scenarios = replay[1]["scenarios"]
    critical = scenarios["critical"]
    assert critical["analysis"]["metrics"]["task_success_rate"]["change_pp"] == 0
    assert [r["id"] for r in critical["regressions"]] == ["t04"]
    assert [r["id"] for r in critical["improvements"]] == ["t15"]
    assert critical["analysis"]["categories"]["structured"]["candidate"] == 2/3
    assert len(critical["blocking_violations"]) == 1
    assert any(r["outcome"] == "execution_failure" for r in scenarios["outage"]["analysis"]["examples"])
    assert any(r["outcome"] == "missing_candidate" for r in scenarios["missing"]["analysis"]["examples"])


def test_missing_and_duplicates(pair):
    a, b = pair
    first = b["examples"].pop(0)
    result = analysis.analyze(a, b)
    assert result["missing_records"] == [first["example_id"]]
    assert gate.decide(result, a, b, gate.load_policy())["decision"] == "INCONCLUSIVE"
    assert analysis.pair(None, first) == "missing_baseline"
    b["examples"].extend([first, first])
    with pytest.raises(ValueError, match="Duplicate"):
        analysis.analyze(a, b)


def test_insufficient_category_and_unknown_metric(pair):
    a, b = pair
    policy = gate.load_policy()
    policy["minimum_category_evaluated"] = 4
    result = gate.decide(analysis.analyze(a, b), a, b, policy)
    assert result["decision"] == "INCONCLUSIVE"
    b["metrics"]["known_cost_usd"] = None
    result = gate.decide(analysis.analyze(a, b), a, b, gate.load_policy())
    assert result["decision"] == "INCONCLUSIVE"
    assert result["missing_evidence"][0]["candidate"] is None


def test_precedence(replay):
    result = replay[1]["scenarios"]["outage"]
    assert result["missing_evidence"] and result["blocking_violations"]
    assert result["decision"] == "FAIL"


@pytest.mark.parametrize("field,value", [("threshold", -1), ("threshold", 2), ("threshold", True),
                                          ("threshold", float("nan")), ("severity", "ignore")])
def test_policy(field, value):
    policy = gate.load_policy()
    policy["rules"]["coverage"][field] = value
    with pytest.raises(ValueError):
        gate.validate(policy)


@pytest.mark.parametrize("name,code", [("improved", 0), ("critical", 1), ("incompatible", 2)])
def test_cli(replay, name, code, tmp_path):
    store, data, _ = replay
    path = tmp_path / "report.json"
    args = ["--store", str(store.directory), "--baseline", data["approvals"][0]["run_id"],
            "--candidate", data["scenarios"][name]["candidate_id"], "--report", str(path)]
    assert cli.main(args) == code
    assert json.loads(path.read_text())["deployment_eligible"] == (code == 0)
    assert cli.main(["--store", str(store.directory), "--candidate", "absent"]) == 2


def test_telemetry(replay):
    spans = [s for s in replay[2] if s.name == "quality_gate"]
    assert len(spans) == 11
    assert {s.attributes["app.gate.decision"] for s in spans} == {"PASS", "FAIL", "INCONCLUSIVE"}
    for span in spans:
        assert span.attributes["app.gate.eligible"] == (span.attributes["app.gate.decision"] == "PASS")
        assert "Maple" not in span.to_json() and "Juniper" not in span.to_json()
