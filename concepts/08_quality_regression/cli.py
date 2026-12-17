"""Read existing evaluation files only. Exit 0, 1 or 2 for CI."""

import argparse
import json
from decimal import InvalidOperation
from pathlib import Path

from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from common.telemetry import create_provider
from .baseline_manager import BaselineManager, EvaluationStore
from .quality_gate import DEFAULT, load_policy
from .regression_report import report, summary


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--baseline", default="approved")
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--policy", type=Path, default=DEFAULT)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(argv)
    provider = create_provider(InMemorySpanExporter(), "quality-gate")
    try:
        if not args.store.is_dir():
            raise ValueError("Missing evaluation store")
        store = EvaluationStore(args.store)
        manager = BaselineManager(store)
        baseline = manager.approved(None if args.baseline == "approved" else args.baseline)
        candidate = store.load(args.candidate)
        if candidate["run_id"] != args.candidate:
            raise ValueError("Run identity mismatch")
        result = report(baseline, candidate, load_policy(args.policy), provider.get_tracer("gate"))
        if args.report:
            if args.report.resolve().is_relative_to(args.store.resolve()):
                raise ValueError("Write reports outside the evaluation store")
            with args.report.open("x") as output:
                json.dump(result, output, indent=2)
        print(summary(result))
        return {"PASS": 0, "FAIL": 1, "INCONCLUSIVE": 2}[result["decision"]]
    except (OSError, ValueError, KeyError, TypeError, AttributeError, InvalidOperation, OverflowError):
        print("INCONCLUSIVE — check policy, approved baseline, run files and report location")
        return 2
    finally:
        provider.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
