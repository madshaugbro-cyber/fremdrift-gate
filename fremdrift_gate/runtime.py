"""The runtime: Y → MDSL → V → Z → V → Y.

Recursion belongs to Z: tests can always be rerun, and no number of reruns
becomes what governs. A turn stops when the operation is discharged or at the
empty drawer. The system never changes its own structure from its own record:
the ruling index is information, not Return.
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict
from pathlib import Path

from .gate import Gate, parse_candidate
from .renderer import Renderer
from .state import ExchangeState
from .types import Release, Verdict


class RulingIndex:
    """Recorded cases: cue, move, correction. Read by the operator, never by the gate."""

    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else None

    def record(self, operation: str, raw: str, verdicts: list[Verdict]) -> None:
        if not self.path:
            return
        failed = [asdict(v) for v in verdicts if not v.passed]
        if not failed:
            return
        entry = {"time": time.strftime("%Y-%m-%dT%H:%M:%S"), "cue": operation,
                 "move": raw[:2000], "corrections": failed}
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")


class Runtime:
    def __init__(self, gate: Gate, renderer: Renderer, ruling_index: RulingIndex | None = None):
        self.gate = gate
        self.v = renderer
        self.index = ruling_index or RulingIndex()
        self.state = ExchangeState()
        self._released_by_operation = {}

    def turn(self, operation: str) -> Release:
        self.state.observe_input(operation)
        feedback = ""
        all_verdicts: list[Verdict] = []
        for attempt in range(self.gate.y.max_returns + 1):
            raw = self.v.render(operation, self.gate.retrieval.describe(), feedback)
            try:
                cand = parse_candidate(raw)
            except Exception as e:  # noqa: BLE001
                v = [Verdict(False, "parse", str(e))]
                self.index.record(operation, raw, v)
                all_verdicts = v
                feedback = f"[parse] {e}. Return only the JSON object."
                continue
            verdicts = self.gate.test(cand, operation, self.state)
            all_verdicts = verdicts
            self.index.record(operation, raw, verdicts)
            failures = [v for v in verdicts if not v.passed]
            if not failures:
                return self._release(operation, cand.claims, verdicts, attempt)
            kept = self.gate.admissible(cand, verdicts)
            if attempt == self.gate.y.max_returns:
                if kept:
                    return self._release(operation, kept, verdicts, attempt)
                break
            feedback = "\n".join(f"[{v.check}] claim {v.claim_index}: {v.reason}" for v in failures)
        return Release("failed", [], all_verdicts, self.gate.y.max_returns)

    def _release(self, operation, claims, verdicts, returns) -> Release:
        key = " ".join(operation.split())
        if self._released_by_operation.get(key) == claims:
            stopped = Verdict(True, "stop", "operation repeats its last admissible release")
            return Release("stopped", claims, [*verdicts, stopped], returns)
        self._released_by_operation[key] = claims
        self.state.update(claims)
        status = "stopped_U" if claims and all(c.kind.value == "U" for c in claims) else "released"
        return Release(status, claims, verdicts, returns)
