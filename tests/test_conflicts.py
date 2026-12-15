"""Name conflicts: the name half of the conflict check, as pure rules.

Lifted from kirby-api's ``campaigns/services/conflicts.py`` (``_normalize_name``,
the fuzzy-name layer of ``_fuzzy_name_match``, ``_rank_and_dedupe``) with its
thresholds unchanged. Characterized from that file and from
``tests/campaigns/test_conflict_detection.py``:

- equal after normalizing: confidence 0.99, MERGE;
- otherwise a token Jaccard of at least 0.5, or one name's tokens a subset of
  the other's: REVIEW at ``max(jaccard, 0.6)`` for a subset, ``jaccard`` if not;
- otherwise no match. A blank name (or one of punctuation only) matches nothing.

The vector layer's two thresholds, 0.85 cosine and 20 characters of prose,
move here as constants; the service compares with them (Task 8).
The names are invented here; none is carried over from the old suite or a campaign.
"""
from __future__ import annotations

from dataclasses import dataclass

import pytest

from kirby_campaign.conflicts import (
    MAX_CANDIDATES,
    MIN_PROSE,
    SIMILAR_TEXT,
    ConflictKind,
    NameMatch,
    SuggestedAction,
    match_names,
    normalize_name,
    rank,
)


def test_the_vocabularies():
    assert {k.value for k in ConflictKind} == {"fuzzy_name", "vector_similar"}
    assert {a.value for a in SuggestedAction} == {"review", "merge"}


def test_the_old_thresholds_move_exactly():
    assert SIMILAR_TEXT == 0.85
    assert MIN_PROSE == 20
    assert MAX_CANDIDATES == 5


# -- normalize_name -----------------------------------------------------------

@pytest.mark.parametrize(("raw", "normal"), [
    ("Corvin Ashgrove", "corvin ashgrove"),
    ("  CORVIN ashgrove!  ", "corvin ashgrove"),
    ("Tellen, Abbot", "tellen abbot"),
    ("O'Dell-Pike", "o dell pike"),
    ("hob_nail", "hob_nail"),   # \w keeps the underscore, as the old regex did
    ("!!!", ""),
    ("", ""),
])
def test_normalize_name(raw, normal):
    assert normalize_name(raw) == normal


# -- match_names --------------------------------------------------------------

def test_equal_after_normalizing_is_a_merge_at_0_99():
    assert match_names("  CORVIN ashgrove!  ", "Corvin Ashgrove") == NameMatch(
        0.99, SuggestedAction.MERGE)
    assert match_names("Abbot Tellen", "Abbot Tellen") == NameMatch(0.99, SuggestedAction.MERGE)


def test_a_token_subset_is_a_review_at_least_0_6():
    """'Tellen' is inside 'Tellen the abbot': Jaccard 1/3, raised to 0.6."""
    assert match_names("Tellen the abbot", "Tellen") == NameMatch(0.6, SuggestedAction.REVIEW)
    assert match_names("Tellen", "Tellen the abbot") == NameMatch(0.6, SuggestedAction.REVIEW)


def test_a_subset_with_a_higher_jaccard_keeps_the_jaccard():
    """'Gilded Lantern' inside 'The Gilded Lantern': Jaccard 2/3, above 0.6."""
    assert match_names("Gilded Lantern", "The Gilded Lantern") == NameMatch(
        2 / 3, SuggestedAction.REVIEW)


def test_a_jaccard_of_one_half_without_a_subset_is_a_review_at_the_jaccard():
    """{red, wolf, pack} and {red, wolf, den}: 2 of 4 tokens shared."""
    assert match_names("Red Wolf Pack", "Red Wolf Den") == NameMatch(0.5, SuggestedAction.REVIEW)


def test_just_under_one_half_without_a_subset_is_no_match():
    """{a, b, c} and {a, b, d, e}: 2 of 5."""
    assert match_names("Alpha Beta Gamma", "Alpha Beta Delta Epsilon") is None


def test_unrelated_names_do_not_match():
    """Three tokens against two, none shared, as the old suite's unrelated pair was."""
    assert match_names("Quillon Drave Ostrander", "Abbot Tellen") is None


def test_the_same_tokens_reordered_are_a_review_at_one():
    """Not equal after normalizing (order differs), Jaccard 1.0: REVIEW, not MERGE."""
    assert match_names("Tellen Abbot", "Abbot Tellen") == NameMatch(1.0, SuggestedAction.REVIEW)


@pytest.mark.parametrize("blank", ["", "   ", "!!!", " - "])
def test_a_blank_name_matches_nothing(blank):
    assert match_names(blank, "Abbot Tellen") is None
    assert match_names("Abbot Tellen", blank) is None
    assert match_names(blank, blank) is None


@pytest.mark.parametrize("bad", [None, 3, b"Tellen"])
def test_a_name_is_text(bad):
    with pytest.raises(TypeError):
        match_names(bad, "Tellen")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        match_names("Tellen", bad)  # type: ignore[arg-type]


def test_a_name_match_is_frozen_and_typed():
    m = NameMatch(0.6, SuggestedAction.REVIEW)
    with pytest.raises(AttributeError):
        m.confidence = 1.0  # type: ignore[misc]
    with pytest.raises(ValueError, match="SuggestedAction"):
        NameMatch(0.6, "review")  # type: ignore[arg-type]
    for bad in (True, "0.6", -0.1, 1.5):
        with pytest.raises(ValueError, match="confidence"):
            NameMatch(bad, SuggestedAction.REVIEW)  # type: ignore[arg-type]


# -- rank ---------------------------------------------------------------------

@dataclass(frozen=True)
class Found:
    """A caller's own candidate: rank reads kind, entity_id and confidence."""

    kind: ConflictKind
    entity_id: str
    confidence: float
    note: str


def test_rank_orders_best_first():
    a = Found(ConflictKind.FUZZY_NAME, "e1", 0.6, "a")
    b = Found(ConflictKind.VECTOR_SIMILAR, "e2", 0.91, "b")
    c = Found(ConflictKind.FUZZY_NAME, "e3", 0.99, "c")
    assert rank([a, b, c]) == [c, b, a]


def test_rank_keeps_one_per_kind_and_entity_the_best():
    """Two pages of one entry found by vector are one candidate (the closer);
    the same entry found by name as well is a second, of another kind."""
    far = Found(ConflictKind.VECTOR_SIMILAR, "e1", 0.86, "page 2")
    near = Found(ConflictKind.VECTOR_SIMILAR, "e1", 0.93, "page 1")
    by_name = Found(ConflictKind.FUZZY_NAME, "e1", 0.6, "name")
    assert rank([far, by_name, near]) == [near, by_name]


def test_rank_keeps_the_first_of_equal_confidence():
    """Stable, as the old sort was: input order breaks a tie."""
    first = Found(ConflictKind.FUZZY_NAME, "e1", 0.6, "first")
    second = Found(ConflictKind.FUZZY_NAME, "e2", 0.6, "second")
    again = Found(ConflictKind.FUZZY_NAME, "e1", 0.6, "again")
    assert rank([first, second, again]) == [first, second]


def test_rank_answers_at_most_five():
    many = [Found(ConflictKind.FUZZY_NAME, f"e{i}", i / 10, str(i)) for i in range(8)]
    assert [f.entity_id for f in rank(many)] == ["e7", "e6", "e5", "e4", "e3"]


def test_rank_of_nothing_is_nothing():
    assert rank([]) == []


def test_rank_refuses_a_kind_that_is_not_a_conflict_kind():
    with pytest.raises(ValueError, match="ConflictKind"):
        rank([Found("fuzzy_name", "e1", 0.6, "x")])  # type: ignore[arg-type]
