"""Name conflicts: does a draft's name match a name the campaign already holds (plan 2b-3).

The name half of the conflict check, lifted from kirby-api's
``campaigns/services/conflicts.py`` with its thresholds unchanged; the service reads the rows,
embeds the prose and builds its own candidates, and this module decides. The house-rule layer is
not here: the bible states what the campaign rules out (``bible.HouseRules``), and kirby-cost's
``CampaignRules.remove`` is what holds a build to it (R15; wired in a later plan). The
historical-grounding stub is not ported (R16).

THE THRESHOLDS, exactly as kirby-api had them:

- names equal after ``normalize_name`` match at 0.99 and suggest a MERGE;
- otherwise, over the names' token sets, a Jaccard of at least 0.5, or one set inside the other,
  match for REVIEW at ``max(jaccard, 0.6)`` when one is inside the other and at the Jaccard when
  not (so the same tokens reordered match for REVIEW at 1.0, above an equal name's 0.99, as they
  did);
- otherwise there is no match. A name that normalizes to nothing matches nothing.

``normalize_name`` is a coarse first pass: 'Abbot Tellen' and 'Tellen the abbot' normalize
differently and meet only through their tokens.

PURE: no rows, no embedder. The vector layer's two thresholds live here as constants so the one
number has one home; the service compares a cosine and a prose length with them.
"""
from __future__ import annotations

import re
from collections.abc import Hashable, Iterable
from dataclasses import dataclass
from enum import Enum
from typing import Protocol

#: A cosine similarity of at least this between a draft's prose and a stored document's is a
#: VECTOR_SIMILAR candidate ("suspiciously close"); below it is noise.
SIMILAR_TEXT = 0.85
#: Prose shorter than this many characters is too short to compare by vector.
MIN_PROSE = 20
#: ``rank`` answers at most this many candidates (the GM's screen shows the first three).
MAX_CANDIDATES = 5

#: The exact match's confidence, and the floor a token subset is raised to.
_EQUAL = 0.99
_SUBSET_FLOOR = 0.6
_JACCARD_FLOOR = 0.5

_NOT_WORD = re.compile(r"[^\w\s]")


class ConflictKind(Enum):
    """How a candidate was found: by its name, or by its prose's vector."""

    FUZZY_NAME = "fuzzy_name"
    VECTOR_SIMILAR = "vector_similar"


class SuggestedAction(Enum):
    """What the GM is offered for a candidate: look at it, or merge the draft into it."""

    REVIEW = "review"
    MERGE = "merge"


@dataclass(frozen=True)
class NameMatch:
    """A draft's name matched an existing one: how sure (0 to 1), and what to suggest."""

    confidence: float
    action: SuggestedAction

    def __post_init__(self) -> None:
        c = self.confidence
        if isinstance(c, bool) or not isinstance(c, int | float) or not 0 <= c <= 1:
            raise ValueError(f"NameMatch: confidence must be a number from 0 to 1, got {c!r}")
        if not isinstance(self.action, SuggestedAction):
            raise ValueError(  # noqa: TRY004
                f"NameMatch: action {self.action!r} is not a SuggestedAction")


def normalize_name(name: str) -> str:
    """Lower case, punctuation to spaces, whitespace collapsed. ``_`` is a word character and
    stays, as it did."""
    if not isinstance(name, str):
        raise TypeError(f"a name is text, not {type(name).__name__}")
    return " ".join(_NOT_WORD.sub(" ", name.lower()).split())


def match_names(draft: str, existing: str) -> NameMatch | None:
    """Whether ``draft`` names what ``existing`` names, by the thresholds above; None if not."""
    a, b = normalize_name(draft), normalize_name(existing)
    if not a or not b:
        return None
    if a == b:
        return NameMatch(_EQUAL, SuggestedAction.MERGE)
    ta, tb = set(a.split()), set(b.split())
    shared = ta & tb
    jaccard = len(shared) / len(ta | tb)
    subset = shared in (ta, tb)
    if jaccard >= _JACCARD_FLOOR or subset:
        return NameMatch(max(jaccard, _SUBSET_FLOOR) if subset else jaccard,
                         SuggestedAction.REVIEW)
    return None


class Candidate(Protocol):
    """What ``rank`` reads of a caller's candidate. The service's own candidate carries more (the
    entity's type and name, a reason); rank needs only these three."""

    @property
    def kind(self) -> ConflictKind: ...
    @property
    def entity_id(self) -> Hashable: ...
    @property
    def confidence(self) -> float: ...


def rank[C: Candidate](candidates: Iterable[C]) -> list[C]:
    """The candidates best first (a stable sort: input order breaks a tie), one per kind and
    entity (its best), at most ``MAX_CANDIDATES``."""
    items = list(candidates)
    for c in items:
        if not isinstance(c.kind, ConflictKind):
            raise ValueError(f"rank: kind {c.kind!r} is not a ConflictKind")  # noqa: TRY004
    seen: set[tuple[ConflictKind, Hashable]] = set()
    out: list[C] = []
    for c in sorted(items, key=lambda c: c.confidence, reverse=True):
        key = (c.kind, c.entity_id)
        if key in seen:
            continue
        seen.add(key)
        out.append(c)
    return out[:MAX_CANDIDATES]
