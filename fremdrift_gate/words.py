"""Deterministic word and number matching shared by the gate and the channels.

No model is involved. Matching is literal, with one allowance: two words of at
least four letters match if one begins with the other (open / opened,
office / offices). This keeps the checks outside the renderer's channel.
"""
from __future__ import annotations

import re

_WORD = re.compile(r"[a-zA-ZÀ-ÿ]+")
_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


def numbers(text: str) -> set[str]:
    """Numbers in a text, with thousands separators removed (42,000 -> 42000)."""
    out = set()
    for n in _NUMBER.findall(text or ""):
        out.add(n.replace(",", "") if re.fullmatch(r"\d{1,3}(,\d{3})+", n) else n.replace(",", "."))
    return out


def content_words(text: str, stopwords: set[str]) -> set[str]:
    """Words of more than three letters that are not declared stopwords."""
    return {w for w in (m.lower() for m in _WORD.findall(text or ""))
            if len(w) > 3 and w not in stopwords}


def source_names(texts, stopwords: set[str]) -> set[str]:
    """Names declared by the sources: words written with a capital letter
    somewhere other than the start of a sentence (Oslo, Bergen). The question's
    own capitalization is not used, so a lowercase question keeps its names and
    an opening word such as Give or Please never becomes one."""
    found = set()
    for text in texts:
        for sentence in sentences(text):
            tokens = _WORD.findall(sentence)
            for word in tokens[1:]:
                if word[0].isupper() and word.lower() not in stopwords:
                    found.add(word.lower())
    return found


def words(text: str) -> set[str]:
    """Return all word tokens, including short names."""
    return {word.lower() for word in _WORD.findall(text)}


def word_matches(word: str, pool: set[str]) -> bool:
    if word in pool:
        return True
    return any(len(p) >= 4 and (p.startswith(word) or word.startswith(p)) for p in pool)


def all_present(needed: set[str], pool: set[str]) -> list[str]:
    """Return the words in `needed` that have no match in `pool` (empty list: all present)."""
    return sorted(w for w in needed if not word_matches(w, pool))


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text or "") if s.strip()]


_PRONOUN = {
    **{w: "<subject>" for w in ("i", "he", "she", "you", "they", "we")},
    **{w: "<object>" for w in ("me", "him", "them", "us")},
    **{w: "<possessive>" for w in ("my", "his", "her", "your", "their", "our", "mine")},
}


def tokens(text: str) -> list[str]:
    """Word tokens in order, lowercased, with personal pronouns reduced to their role.

    A restatement that only shifts the speaker (my -> his, I -> he) keeps its tokens.
    """
    return [_PRONOUN.get(w, w) for w in (m.lower() for m in _WORD.findall(text or ""))]
