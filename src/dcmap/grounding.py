"""Check that a quoted sentence really appears in the source document.

LLMs paraphrase and occasionally invent. We accept a quote if a fuzzy partial
match against the document scores above a threshold, after normalising
whitespace, quotes and dashes. The score is stored so the threshold can be
tuned against the hand-labelled set.
"""
from __future__ import annotations

import re
import unicodedata

from rapidfuzz import fuzz

DEFAULT_THRESHOLD = 90.0

_TRANSLATE = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"',
                            "–": "-", "—": "-", " ": " "})


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate(_TRANSLATE).lower()
    return re.sub(r"\s+", " ", text).strip()


def grounding_score(quote: str, document: str) -> float:
    q, d = normalise(quote), normalise(document)
    if not q or not d:
        return 0.0
    if q in d:
        return 100.0
    # partial_ratio on very long docs is slow; scan windows around shared rare words
    if len(d) > 20000:
        best = 0.0
        words = sorted(set(q.split()), key=len, reverse=True)[:3]
        for w in words:
            for m in re.finditer(re.escape(w), d):
                lo = max(0, m.start() - len(q))
                best = max(best, fuzz.partial_ratio(q, d[lo : m.end() + len(q)]))
                if best >= 99:
                    return best
        return best
    return float(fuzz.partial_ratio(q, d))


def is_grounded(quote: str, document: str, threshold: float = DEFAULT_THRESHOLD) -> tuple[bool, float]:
    s = grounding_score(quote, document)
    return s >= threshold, s
