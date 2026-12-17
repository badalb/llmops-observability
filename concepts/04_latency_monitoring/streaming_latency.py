"""Track monotonic timestamps in seconds without retaining generated content."""

import time
from math import isfinite


class StreamTracker:
    def __init__(self, *, token_level=False, clock=time.perf_counter):
        self.clock = clock
        self.token_level = token_level
        self.invoked = clock()
        self.chunks = []
        self.content = []

    def chunk(self, text: str):
        now = self.clock()
        self.chunks.append(now)
        if text:
            self.content.append(now)

    def finish(self, output_tokens=None, status="success"):
        ended = self.clock()
        if output_tokens is not None and (type(output_tokens) is not int or output_tokens < 0):
            raise ValueError("Expected a non-negative token count")
        if status not in ("success", "failed", "timed_out", "cancelled", "interrupted"):
            raise ValueError("Invalid stream status")
        times = [self.invoked, *self.chunks, ended]
        if any(not isfinite(t) for t in times) or times != sorted(times):
            raise ValueError("Expected ordered timestamps")

        def offset(t):
            return round((t - self.invoked) * 1000, 6)

        content = [offset(t) for t in self.content]
        chunks = [offset(t) for t in self.chunks]
        first = content[0] if content else None
        complete = status == "success"
        last = content[-1] if content and complete else None
        if self.token_level and complete and output_tokens is not None and output_tokens != len(content):
            raise ValueError("Expected one non-empty event per token")
        # Decode rate excludes the first token and the time spent waiting for it.
        intervals = output_tokens - 1 if output_tokens else 0
        measurable = last is not None and last > first and intervals > 0
        result = {
            "status": status, "invocation_ms": 0,
            "first_chunk_ms": chunks[0] if chunks else None,
            "first_content_ms": first, "final_content_ms": last,
            "completion_ms": offset(ended) if complete else None,
            "observed_ms": offset(ended), "generation_ms": last,
            "output_tokens": output_tokens,
            "avg_ms_per_output_token": (last - first) / intervals if measurable else None,
            "output_tokens_per_second": 1000 * intervals / (last - first) if measurable else None,
            "inter_chunk_ms": [b - a for a, b in zip(chunks, chunks[1:])],
        }
        if self.token_level:
            result["ttft_ms"] = first
            result["inter_token_ms"] = [b - a for a, b in zip(content, content[1:])]
        return result
