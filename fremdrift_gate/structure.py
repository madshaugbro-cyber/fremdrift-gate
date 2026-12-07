"""Y: the declared structure.

The structure is written before any run and changed only by the operator
(reselection). It is never learned from the data the system processes.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from pathlib import Path

DEFAULT_FRAME_MARKERS = [
    "you feel", "you want", "you seem", "you are afraid", "your motive",
    "you really mean", "deep down", "you secretly", "you must be",
    "your real reason", "you are trying to",
]

DEFAULT_HEDGE_MARKERS = [
    "it is possible that", "might be", "perhaps", "arguably",
    "some would say", "it could be argued",
]

# Words that carry no content for support and coverage checks.
DEFAULT_STOPWORDS = [
    "about", "after", "also", "been", "before", "being", "could", "does", "done",
    "from", "have", "into", "just", "more", "most", "only", "over", "same",
    "should", "some", "such", "tell", "than", "that", "their", "them", "then",
    "there", "these", "they", "this", "those", "very", "were", "what", "when",
    "where", "which", "while", "will", "with", "would", "your",
]


@dataclass
class Structure:
    """Declared rules. Edit the JSON file; never edit from inside a run."""

    name: str = "default"
    # Gate checks that must pass before release.
    checks: list[str] = field(default_factory=lambda: [
        "parse", "object", "provenance", "drawer", "unresolved", "compute", "frame", "stop",
    ])
    # Maximum claims released for one operation (stop rule backstop).
    max_claims: int = 12
    # Phrases that signal an imported frame about the addressee.
    frame_markers: list[str] = field(default_factory=lambda: list(DEFAULT_FRAME_MARKERS))
    # Phrases that signal a hedge appended to an asserted value.
    hedge_markers: list[str] = field(default_factory=lambda: list(DEFAULT_HEDGE_MARKERS))
    # Words ignored by the operation and source-response checks.
    stopwords: list[str] = field(default_factory=lambda: list(DEFAULT_STOPWORDS))
    # Names that an answer must keep when the question uses them, in addition to
    # the names the declared sources write with a capital letter.
    names: list[str] = field(default_factory=list)
    # How many times a failing candidate may be returned to the renderer.
    max_returns: int = 2
    # If True, I-claims are released only with an explicit "inferred" tag.
    tag_inferences: bool = True

    @classmethod
    def load(cls, path: str | Path) -> "Structure":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(**data)

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
