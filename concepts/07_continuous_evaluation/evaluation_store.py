"""One immutable JSON file per run on a local filesystem."""

import json
import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile


class EvaluationStore:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)

    def _path(self, run_id):
        if not re.fullmatch(r"[A-Za-z0-9_-]+", run_id):
            raise ValueError("Invalid run ID")
        return self.directory / f"{run_id}.json"

    def save(self, run):
        path = self._path(run["run_id"])
        payload = json.dumps(run, sort_keys=True, allow_nan=False).encode()
        with NamedTemporaryFile(dir=self.directory, delete=False) as temp:
            try:
                temp.write(payload)
                temp.flush()
                os.fsync(temp.fileno())
                # Atomic create-if-absent. A replay never replaces an earlier file.
                os.link(temp.name, path)
            except FileExistsError:
                if path.read_bytes() != payload:
                    raise ValueError("Conflicting run ID") from None
            finally:
                os.unlink(temp.name)

    def load(self, run_id):
        return json.loads(self._path(run_id).read_bytes())

    def history(self, *, model=None, prompt_version=None, dataset_version=None):
        filters = {"model": model, "prompt_version": prompt_version, "dataset_version": dataset_version}
        runs = [self.load(path.stem) for path in self.directory.glob("*.json")]
        return sorted((r for r in runs if all(v is None or r["config"][k] == v
                                              for k, v in filters.items())),
                      key=lambda r: (r["started_at"], r["run_id"]))

    def latest_completed(self, **filters):
        return max((r for r in self.history(**filters) if r["status"] == "completed"),
                   key=lambda r: (r["completed_at"], r["run_id"]), default=None)
