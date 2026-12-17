import hashlib
import json
from collections import Counter


def fingerprint(data):
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


class LoopDetector:
    def __init__(self, threshold=3):
        if type(threshold) is not int or threshold < 2:
            raise ValueError("Loop threshold must be at least two")
        self.threshold = threshold
        self.counts = Counter()

    def observe(self, action_hash, result_hash, state_hash):
        key = (action_hash, result_hash, state_hash)
        self.counts[key] += 1
        return self.counts[key] > 1, self.counts[key] >= self.threshold
