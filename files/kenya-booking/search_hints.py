"""Spelling hints for a search box.

A desk types "dianni", "masai mara" or "kempinski villa rosa" and expects the
list to find the place anyway. This compares what was typed with the names on
file and returns the closest ones, so the page can say "did you mean" instead of
showing nothing.

Two rules:

* **A short word is not guessed at.** Under three letters almost everything
  looks alike, so nothing is suggested and the page stays quiet.
* **A name that contains the word wins.** "diani" inside "Diani Reef Beach
  Resort" is a better answer than a name that merely looks similar.
"""

from __future__ import annotations

import difflib
import re
import unicodedata

# Below this the two words are too different to offer as a correction.
CUTOFF = 0.62
MIN_LENGTH = 3


def _plain(text) -> str:
    """Lower case, no accents, single spaces, no punctuation."""
    folded = unicodedata.normalize("NFKD", str(text or ""))
    folded = "".join(char for char in folded if not unicodedata.combining(char))
    folded = re.sub(r"[^a-z0-9 ]+", " ", folded.lower())
    return " ".join(folded.split())


def _score(needle: str, name: str) -> float:
    """How close one typed word is to one name, from 0 to 1."""
    if needle in name:
        return 1.0
    best = difflib.SequenceMatcher(None, needle, name).ratio()
    for word in name.split():
        if word == needle:
            return 1.0
        best = max(best, difflib.SequenceMatcher(None, needle, word).ratio())
    return best


def suggest(query, names, limit: int = 3, cutoff: float = CUTOFF) -> list[str]:
    """The closest names to what was typed, best first. Empty when unsure."""
    needle = _plain(query)
    if len(needle) < MIN_LENGTH:
        return []
    scored: list[tuple[float, str]] = []
    seen: set[str] = set()
    for name in names:
        if not name or name in seen:
            continue
        seen.add(name)
        score = _score(needle, _plain(name))
        if score >= cutoff:
            scored.append((score, name))
    scored.sort(key=lambda pair: (-pair[0], pair[1]))
    return [name for _, name in scored[:limit]]
