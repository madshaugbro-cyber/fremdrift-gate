"""The Joint State Coupler: the exchange state carried from turn to turn.

Each turn: propagate, observe the new input, compute the innovation, update,
and project onto the admissible set.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .types import Claim, Kind


def _norm(s: str) -> str:
    return " ".join(s.lower().split())


@dataclass
class ExchangeState:
    declared: list[str] = field(default_factory=list)   # D: what the addressee said
    observed: list[Claim] = field(default_factory=list) # O: released, source-backed
    inferred: list[Claim] = field(default_factory=list) # I: released inferences
    unresolved: list[str] = field(default_factory=list) # U
    asserted: list[Claim] = field(default_factory=list) # everything released so far

    def observe_input(self, text: str) -> None:
        """New addressee input is typed D on arrival."""
        self.declared.append(text)

    def is_declared(self, text: str) -> bool:
        """A D-claim must be recoverable from what the addressee actually said."""
        t = _norm(text)
        return bool(t) and any(t in _norm(d) for d in self.declared)

    def update(self, released: list[Claim]) -> None:
        for c in self.innovation(released):
            self.asserted.append(c)
            if c.kind is Kind.O:
                self.observed.append(c)
            elif c.kind is Kind.I:
                self.inferred.append(c)
            elif c.kind is Kind.U:
                self.unresolved.append(c.text)

    def innovation(self, released: list[Claim]) -> list[Claim]:
        """Only claims that change the state count as new."""
        seen = {_norm(c.text) for c in self.asserted}
        return [c for c in released if _norm(c.text) not in seen]

    def already(self, claims: list[Claim]) -> list[Claim]:
        """The earlier released claims that these repeat. They passed the gate when first released."""
        wanted = {_norm(c.text) for c in claims}
        return [c for c in self.asserted if _norm(c.text) in wanted]
