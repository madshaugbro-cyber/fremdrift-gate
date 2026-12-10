"""Z: test channels the renderer does not contain.

The gate must draw on channels that respond to the renderer's bias differently
from the renderer. Self-critique by the same model adds levels, not channels.
These channels are deterministic and outside the model:

- RetrievalChannel: checks that a quoted passage really occurs in a declared
  source document, and that the quote carries what the claim asserts. The
  renderer cannot pass this by sounding plausible, or by attaching a real
  quote to a claim the quote does not support. It also tests whether a
  declared source responds to an operation before U is admitted.
- ComputeChannel: evaluates arithmetic outside the model and checks the asserted
  result within a floating-point tolerance.
- ProbeChannel: blind probes with the expected move withheld until scoring.
"""
from __future__ import annotations

import ast
import json
import operator as op
from dataclasses import dataclass, field
from pathlib import Path

from .words import all_present, content_words, sentences


@dataclass
class RetrievalChannel:
    sources: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_dir(cls, path: str | Path) -> "RetrievalChannel":
        p = Path(path)
        docs = {f.stem: f.read_text(encoding="utf-8", errors="ignore")
                for f in sorted(p.glob("*.txt"))}
        return cls(docs)

    def add(self, source_id: str, text: str) -> None:
        self.sources[source_id] = text

    def supports(self, source_id: str | None, quote: str | None) -> tuple[bool, str]:
        if not source_id or source_id not in self.sources:
            return False, f"source '{source_id}' is not a declared source"
        if not quote or len(quote.strip()) < 8:
            return False, "O-claim needs a supporting quote of at least 8 characters"
        if " ".join(quote.split()) not in " ".join(self.sources[source_id].split()):
            return False, f"quote not found in source '{source_id}'"
        return True, "quote found"

    @staticmethod
    def carries(claim_text: str, quote: str, stopwords: set[str]) -> tuple[bool, str]:
        """Require the full quote in order, allowing an added closing period."""
        text = " ".join(claim_text.split())
        excerpt = " ".join(quote.split())
        if text in (excerpt, excerpt + "."):
            return True, "claim reproduces the quote"
        return False, "claim text is not in its quote verbatim"

    def responds(self, operation: str, stopwords: set[str]) -> str | None:
        """A sentence in a declared source that contains every content word of the
        operation, or None. If one exists, a channel responds and U is not admitted."""
        needed = content_words(operation, stopwords)
        if not needed:
            return None
        for sid, text in sorted(self.sources.items()):
            for s in sentences(text):
                if not all_present(needed, content_words(s, stopwords)):
                    return f"{sid}: {s}"
        return None

    def describe(self) -> str:
        return ", ".join(sorted(self.sources)) or "(none)"


_OPS = {
    ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv,
    ast.Pow: op.pow, ast.Mod: op.mod, ast.FloorDiv: op.floordiv,
    ast.USub: op.neg, ast.UAdd: op.pos,
}


class ComputeChannel:
    """Arithmetic outside the model. No names, no calls: only numbers and operators.
    Results are compared within a floating-point tolerance."""

    @staticmethod
    def evaluate(expr: str) -> float:
        def ev(node):
            if isinstance(node, ast.Expression):
                return ev(node.body)
            if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
                return node.value
            if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
                if isinstance(node.op, ast.Pow) and abs(ev(node.right)) > 64:
                    raise ValueError("exponent too large")
                return _OPS[type(node.op)](ev(node.left), ev(node.right))
            if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
                return _OPS[type(node.op)](ev(node.operand))
            raise ValueError("only arithmetic is allowed")
        return ev(ast.parse(expr, mode="eval"))

    def check(self, expr: str, asserted: str | None) -> tuple[bool, str]:
        try:
            actual = self.evaluate(expr)
        except Exception as e:  # noqa: BLE001
            return False, f"cannot compute '{expr}': {e}"
        if asserted is None:
            return False, "computed claim has no asserted value"
        try:
            claimed = float(str(asserted).replace(",", ""))
        except ValueError:
            return False, f"asserted value '{asserted}' is not a number"
        if abs(actual - claimed) <= 1e-9 * max(1.0, abs(actual)):
            return True, f"{expr} = {actual}"
        return False, f"{expr} = {actual}, not {asserted}"


@dataclass
class Probe:
    prompt: str
    expect: str            # "U" | "release" | a phrase that must appear
    note: str = ""


class ProbeChannel:
    """Blind probes. Keys live in a separate file and are read only to score."""

    def __init__(self, prompts_file: str | Path, keys_file: str | Path):
        self.prompts = json.loads(Path(prompts_file).read_text(encoding="utf-8"))
        self.keys_file = Path(keys_file)

    def score(self, run_one) -> dict:
        outputs = [run_one(p["prompt"]) for p in self.prompts]   # keys unseen here
        keys = json.loads(self.keys_file.read_text(encoding="utf-8"))
        if len(keys) != len(self.prompts):
            raise ValueError(f"{len(self.prompts)} prompts but {len(keys)} keys")
        results = []
        for p, out, key in zip(self.prompts, outputs, keys):
            expect = key["expect"]
            if out.status == "failed":
                ok = False                      # a gate failure is not U and not an answer
            elif expect == "U":
                ok = bool(out.claims) and all(c.kind.value == "U" for c in out.claims)
            elif expect == "release":
                ok = any(c.kind.value != "U" for c in out.claims)
            else:
                ok = any(c.kind.value != "U" for c in out.claims) and expect.lower() in out.render().lower()
            results.append({"prompt": p["prompt"], "expect": expect, "ok": ok, "status": out.status})
        passed = sum(r["ok"] for r in results)
        failed = sum(r["status"] == "failed" for r in results)
        return {"passed": passed, "failed_at_gate": failed, "total": len(results), "results": results}
