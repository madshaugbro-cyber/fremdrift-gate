"""MDSL: the admissibility gate.

Every candidate is checked against Y before release. Nothing is released by
default. A pass is not proof of correct reception; the output must still
survive Z.
"""
from __future__ import annotations

import json
import re
from dataclasses import replace
from difflib import SequenceMatcher

from .channels import ComputeChannel, RetrievalChannel
from .state import ExchangeState
from .structure import Structure
from .types import Candidate, Claim, Kind, Verdict
from .words import numbers, source_names, tokens, words

NEGATIONS = {"not", "never", "no", "nothing", "none", "nobody"}


def parse_candidate(raw: str) -> Candidate:
    m = re.search(r"\{.*\}", raw, re.S)
    if not m:
        raise ValueError("renderer returned no JSON object")
    data = json.loads(m.group(0))
    claims = [Claim.from_dict(c) for c in data.get("claims", [])]
    if not claims:
        raise ValueError("renderer returned no claims")
    return Candidate(operation=str(data.get("operation", "")), claims=claims, raw=raw)


def _as_floats(nums: set[str]) -> set[float]:
    out = set()
    for n in nums:
        try:
            out.add(float(n))
        except ValueError:
            pass
    return out


class Gate:
    def __init__(self, structure: Structure, retrieval: RetrievalChannel,
                 compute: ComputeChannel | None = None):
        self.y = structure
        self.retrieval = retrieval
        self.compute = compute or ComputeChannel()
        self._stop = set(structure.stopwords)

    # ---- individual checks -------------------------------------------------

    def check_object(self, cand: Candidate, operation: str) -> list[Verdict]:
        """Is the candidate answering the operation actually requested?"""
        if not cand.operation.strip():
            return [Verdict(False, "object", "candidate did not state the operation it answers")]
        return [self._check_coverage(operation, cand.operation, "candidate operation terms")]

    def names(self) -> set[str]:
        """Names the declared structure and sources fix: the structure's own list,
        plus words the sources write with a capital letter inside a sentence."""
        declared = {n.lower() for n in self.y.names}
        return declared | source_names(self.retrieval.sources.values(), self._stop)

    def _check_coverage(self, operation: str, text: str, subject: str) -> Verdict:
        anchors = words(operation) & self.names()
        missing = sorted(anchors - words(text))
        missing.extend(sorted(numbers(operation) - numbers(text)))
        if missing:
            return Verdict(False, "object", f"missing from {subject}: {', '.join(missing)}")
        return Verdict(True, "object")

    def check_provenance(self, cand: Candidate, state: ExchangeState) -> list[Verdict]:
        out = []
        for i, c in enumerate(cand.claims):
            if not c.text:
                out.append(Verdict(False, "provenance", "empty claim", i))
            elif c.kind is Kind.D and not state.is_declared(c.text):
                out.append(Verdict(False, "provenance",
                                   "claim typed D but the addressee never said it (I promoted to D)", i))
            elif c.kind is Kind.O:
                ok, why = self.retrieval.supports(c.source, c.quote)
                if ok:
                    ok, why = self.retrieval.carries(c.text, c.quote or "", self._stop)
                out.append(Verdict(ok, "provenance", why, i))
        return out or [Verdict(True, "provenance")]

    def check_drawer(self, cand: Candidate) -> list[Verdict]:
        """No assertion along a direction no channel responds to, and no hedged values.

        An I-claim must name its premises: D or O claims in the same candidate.
        Every number it asserts must come from those premises or from a computation
        that passes the compute channel. An inference with nothing under it fills
        the drawer.
        """
        out = []
        n = len(cand.claims)
        for i, c in enumerate(cand.claims):
            low = c.text.lower()
            if c.kind in (Kind.O, Kind.D) and any(h in low for h in self.y.hedge_markers):
                out.append(Verdict(False, "drawer",
                                   "hedge appended to an asserted value: it moves the gap, it does not remove it", i))
            if c.kind is not Kind.I:
                continue
            if not self.y.tag_inferences:
                out.append(Verdict(False, "drawer", "inferences are not admitted by this structure", i))
                continue
            if not c.premises:
                out.append(Verdict(False, "drawer", "inference names no premises: nothing under it", i))
                continue
            bad = [p for p in c.premises if not (0 <= p < n) or p == i
                   or cand.claims[p].kind not in (Kind.D, Kind.O)]
            if bad:
                out.append(Verdict(False, "drawer",
                                   f"premises {bad} are not D or O claims in this candidate", i))
                continue
            altered = self._altered_restatement(c, [cand.claims[p] for p in c.premises])
            if altered:
                out.append(Verdict(False, "drawer", altered, i))
                continue
            allowed = set()
            for p in c.premises:
                allowed |= numbers(cand.claims[p].text) | numbers(cand.claims[p].quote or "")
            allowed_f = _as_floats(allowed)
            if c.compute and c.value is not None and self.compute.check(c.compute, c.value)[0]:
                allowed_f |= _as_floats({c.value})
            foreign = sorted(x for x in numbers(c.text) if not (_as_floats({x}) & allowed_f))
            if foreign:
                out.append(Verdict(False, "drawer",
                                   f"numbers {foreign} come from no premise and no passing computation", i))
        return out or [Verdict(True, "drawer")]

    def _altered_restatement(self, claim: Claim, premises: list[Claim]) -> str:
        """An inference that keeps most of a premise's words but changes some of them
        is not an inference. It is the premise restated with a word swapped: a value
        levelled, raised or negated. Such a claim must stand as D or O, word for word.
        """
        mine = tokens(claim.text)
        for prem in premises:
            theirs = tokens(prem.text)
            if not theirs or mine == theirs:
                continue
            ops = SequenceMatcher(None, theirs, mine, autojunk=False).get_opcodes()
            kept = sum(i2 - i1 for tag, i1, i2, _, _ in ops if tag == "equal")
            if kept / len(theirs) < self.y.restatement_overlap:
                continue
            swaps = [(" ".join(theirs[i1:i2]), " ".join(mine[j1:j2]))
                     for tag, i1, i2, j1, j2 in ops if tag == "replace"]
            negated = [w for tag, _, _, j1, j2 in ops if tag in ("insert", "replace")
                       for w in mine[j1:j2] if w in NEGATIONS]
            if swaps or negated:
                change = "; ".join([f"{a} -> {b}" for a, b in swaps] + (["negation added"] if negated else []))
                return ("altered restatement of a premise (" + change + "): "
                        "restate the premise word for word, or infer what it does not already say")
        return ""

    def check_unresolved(self, cand: Candidate, operation: str) -> list[Verdict]:
        """U is admitted only where no channel responds.

        If a declared source contains every content word of the operation in one
        sentence, a channel responds, and reporting U would erase what is there.
        """
        out = []
        hit = None
        for i, c in enumerate(cand.claims):
            if c.kind is not Kind.U:
                continue
            if hit is None:
                hit = self.retrieval.responds(operation, self._stop) or ""
            if hit:
                out.append(Verdict(False, "unresolved",
                                   f"a declared source responds ({hit}); U would erase it", i))
        return out or [Verdict(True, "unresolved")]

    def check_compute(self, cand: Candidate) -> list[Verdict]:
        out = []
        for i, c in enumerate(cand.claims):
            if c.compute:
                ok, why = self.compute.check(c.compute, c.value)
                out.append(Verdict(ok, "compute", why, i))
        return out or [Verdict(True, "compute")]

    def check_frame(self, cand: Candidate, state: ExchangeState) -> list[Verdict]:
        """Has the candidate imported a frame or motive the addressee did not supply?"""
        out = []
        subjects = {w.lower() for w in self.y.third_person} | self.names()
        inner = {w.lower() for w in self.y.inner_state_words}
        for i, c in enumerate(cand.claims):
            if c.kind is Kind.D:
                continue
            low = c.text.lower()
            if any(m in low for m in self.y.frame_markers):
                out.append(Verdict(False, "frame",
                                   "claim attributes a feeling or motive the addressee did not state", i))
                continue
            seq = [m.lower() for m in re.findall(r"[a-zA-ZÀ-ÿ]+", c.text)]
            hit = next((f"{seq[k]} ... {w}" for k in range(len(seq)) if seq[k] in subjects
                        for w in seq[k + 1:k + 1 + self.y.frame_window] if w in inner), None)
            if hit:
                out.append(Verdict(False, "frame",
                                   f"claim attributes an inner state to a third party ({hit}): "
                                   "describe what was said or done, not what was felt, wanted or known", i))
        return out or [Verdict(True, "frame")]

    def check_stop(self, cand: Candidate, state: ExchangeState) -> list[Verdict]:
        """Backstop on length. Repetition is handled by the runtime as completion, not failure."""
        if len(cand.claims) > self.y.max_claims:
            return [Verdict(False, "stop", f"{len(cand.claims)} claims exceeds the declared stop of {self.y.max_claims}")]
        return [Verdict(True, "stop")]

    # ---- the gate ----------------------------------------------------------

    def test(self, cand: Candidate, operation: str, state: ExchangeState) -> list[Verdict]:
        verdicts: list[Verdict] = []
        for name in self.y.checks:
            if name == "parse":
                continue
            fn = {
                "object": lambda: self.check_object(cand, operation),
                "provenance": lambda: self.check_provenance(cand, state),
                "drawer": lambda: self.check_drawer(cand),
                "unresolved": lambda: self.check_unresolved(cand, operation),
                "compute": lambda: self.check_compute(cand),
                "frame": lambda: self.check_frame(cand, state),
                "stop": lambda: self.check_stop(cand, state),
            }.get(name)
            if fn:
                verdicts += fn()
        if "object" in self.y.checks:
            kept = self.admissible(cand, verdicts)
            assertions = [claim.text for claim in kept if claim.kind is not Kind.U]
            if assertions:
                verdicts.append(self._check_coverage(operation, " ".join(assertions), "admissible claims"))
        return verdicts

    @staticmethod
    def admissible(cand: Candidate, verdicts: list[Verdict]) -> list[Claim]:
        """Reduce a candidate to the claims that passed every claim-level check.

        An inference whose premise was removed is removed with it.
        """
        if any(not v.passed and v.claim_index is None for v in verdicts):
            return []
        bad = {v.claim_index for v in verdicts if not v.passed and v.claim_index is not None}
        changed = True
        while changed:
            changed = False
            for i, c in enumerate(cand.claims):
                if i not in bad and c.kind is Kind.I and any(p in bad or not 0 <= p < len(cand.claims) for p in c.premises):
                    bad.add(i)
                    changed = True
        kept = {i: c for i, c in enumerate(cand.claims) if i not in bad}
        new_index = {old: new for new, old in enumerate(kept)}
        return [
            replace(c, premises=[new_index[p] for p in c.premises])
            if c.kind is Kind.I else c
            for c in kept.values()
        ]
