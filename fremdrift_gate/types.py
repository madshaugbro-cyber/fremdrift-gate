"""Input and claim typing.

D: declared by the addressee.
O: observable in the available exchange or sources.
I: inferred or reconstructed by the system, from named premises.
U: unresolved or inaccessible.

Provenance rule: I is never promoted to D. O is never promoted to an internal
mechanism. D is never promoted to independent verification. U stays U until a
channel resolves it, and U is not admitted where a channel responds.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Kind(str, Enum):
    D = "D"
    O = "O"
    I = "I"
    U = "U"


def _premises(raw) -> list[int]:
    if raw is None:
        return []
    if isinstance(raw, (int, str)):
        raw = [raw]
    out = []
    for p in raw:
        try:
            out.append(int(p))
        except (TypeError, ValueError):
            out.append(-1)          # unreadable premise: fails the premise check
    return out


@dataclass
class Claim:
    text: str
    kind: Kind
    source: str | None = None      # source id for O-claims
    quote: str | None = None       # exact supporting quote for O-claims
    compute: str | None = None     # arithmetic expression for checkable claims
    value: str | None = None       # asserted result of `compute`
    premises: list[int] = field(default_factory=list)  # for I-claims: indices of D/O claims in the same candidate

    @classmethod
    def from_dict(cls, d: dict) -> "Claim":
        return cls(
            text=str(d.get("text", "")).strip(),
            kind=Kind(str(d.get("kind", "U")).upper()),
            source=d.get("source"),
            quote=d.get("quote"),
            compute=d.get("compute"),
            value=None if d.get("value") is None else str(d.get("value")),
            premises=_premises(d.get("premises")),
        )


@dataclass
class Candidate:
    """What the renderer proposes. It governs nothing."""

    operation: str
    claims: list[Claim]
    raw: str = ""


@dataclass
class Verdict:
    passed: bool
    check: str
    reason: str = ""
    claim_index: int | None = None


@dataclass
class Release:
    """What the system finally emits.

    status:
      released   claims passed the gate and changed the state
      stopped_U  every released claim is U: no channel responds
      stopped    nothing new: the operation was already discharged; earlier claims returned
      failed     no candidate passed the gate (a gate failure, not U)
    """

    status: str
    claims: list[Claim] = field(default_factory=list)
    verdicts: list[Verdict] = field(default_factory=list)
    returns: int = 0

    def render(self) -> str:
        if self.status == "failed":
            lines = ["FAILED: no candidate passed the gate."]
            lines += [f"  [{v.check}] {v.reason}" for v in self.verdicts if not v.passed]
            return "\n".join(lines)
        out = ["Stopped: nothing new. Already released:"] if self.status == "stopped" else []
        for c in self.claims:
            tag = {"D": "you said", "O": f"source {c.source}", "I": "inferred", "U": "undetermined"}[c.kind.value]
            out.append(f"[{c.kind.value} · {tag}] {c.text}")
        return "\n".join(out) if out else "U: nothing the structure admits."
