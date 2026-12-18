"""The two-tier merge: COALESCE(instance, definition), and why not `or`."""
from __future__ import annotations

from dataclasses import dataclass

import pytest

from kirby_campaign import TEAM_OVERRIDES, TEAM_STATE, effective, effective_team


@dataclass
class _Def:
    name: str = "Sentinels of Dawn"
    team_type: str = "hero"
    agenda: str | None = "Hold the line"
    history: str | None = None
    tactics: str | None = "Massed ranged fire"
    modus_operandi: str | None = None
    notes: str | None = None


@dataclass
class _Inst:
    name: str | None = None
    team_type: str | None = None
    agenda: str | None = None
    history: str | None = None
    tactics: str | None = None
    modus_operandi: str | None = None
    notes: str | None = None
    is_active: bool | None = True
    status_notes: str | None = None


# ---- Inheriting ----

def test_a_null_override_inherits_the_definition():
    merged = effective_team(_Def(), _Inst())
    assert merged["name"] == "Sentinels of Dawn"
    assert merged["agenda"] == "Hold the line"


def test_a_set_override_wins():
    merged = effective_team(_Def(), _Inst(name="Sentinels of Dusk"))
    assert merged["name"] == "Sentinels of Dusk"


def test_instance_only_state_comes_from_the_instance():
    merged = effective_team(_Def(), _Inst(is_active=False, status_notes="disbanded"))
    assert merged["is_active"] is False
    assert merged["status_notes"] == "disbanded"


def test_a_definition_with_no_instance_is_a_valid_view():
    """A library entry no campaign has instantiated is a perfectly good
    thing to look at; callers should not special-case it."""
    merged = effective_team(_Def())
    assert merged["name"] == "Sentinels of Dawn"
    assert merged["is_active"] is None


def test_a_null_on_both_tiers_stays_null():
    assert effective_team(_Def(), _Inst())["history"] is None


# ---- The falsy-override trap: COALESCE, not `or` ----

@pytest.mark.parametrize("falsy", ["", 0, False, ()])
def test_a_falsy_override_is_honoured_not_discarded(falsy):
    """`or` would silently throw every one of these away in favour of the
    definition. Only None means inherit.

    A campaign that renames a team to "" has made a mistake; one that sets
    a count to 0 has not, and the merge cannot tell them apart -- so it
    honours both rather than guessing."""
    merged = effective(
        {"col": "from the definition"}, {"col": falsy}, overrides=["col"],
    )
    assert merged["col"] == falsy


def test_an_explicitly_emptied_narrative_field_stays_empty():
    merged = effective_team(_Def(), _Inst(agenda=""))
    assert merged["agenda"] == ""


# ---- Shapes ----

def test_mappings_and_objects_both_work():
    """kirby-api hands over ORM rows, a test hands over dataclasses;
    neither should need converting."""
    as_objects = effective_team(_Def(), _Inst(name="Dusk"))
    as_maps = effective_team(
        {k: getattr(_Def(), k) for k in TEAM_OVERRIDES},
        {"name": "Dusk"},
    )
    assert as_maps["name"] == as_objects["name"] == "Dusk"
    assert as_maps["agenda"] == as_objects["agenda"] == "Hold the line"


def test_a_missing_key_on_the_instance_inherits():
    """An instance mapping need not carry every override column."""
    merged = effective({"a": 1, "b": 2}, {"a": 9}, overrides=["a", "b"])
    assert merged == {"a": 9, "b": 2}


def test_a_missing_state_key_reads_as_none():
    assert effective({"a": 1}, {}, overrides=["a"], state=["gone"])["gone"] is None


# ---- Contract ----

def test_an_override_absent_from_the_definition_raises():
    """It could never be inherited, so declaring it is a mistake worth
    naming rather than silently returning None for."""
    with pytest.raises(KeyError, match="both tiers"):
        effective({"a": 1}, {"b": 2}, overrides=["b"])


def test_the_team_column_sets_match_kirby_api():
    """Copied verbatim from `teams/services/effective.py` so the two
    cannot drift. If kirby-api changes its columns, this is the test that
    should fail."""
    assert TEAM_OVERRIDES == (
        "name", "team_type", "agenda", "history", "tactics",
        "modus_operandi", "notes",
    )
    assert TEAM_STATE == ("is_active", "status_notes")


# ---- the character merge (plan 2b-4) ----

def test_the_character_column_sets():
    from kirby_campaign import CHARACTER_OVERRIDES, CHARACTER_STATE
    assert CHARACTER_OVERRIDES == (
        "character_name", "background", "personality", "quote", "tactics",
        "appearance", "notes",
    )
    # the three current vitals are not character state here (plan ruling R4)
    assert CHARACTER_STATE == ("current_state", "current_location", "status_notes", "is_active")


def _char_def():
    return {"character_name": "Power Lad", "background": "Born under a lamp",
            "personality": "Earnest", "quote": "Up!", "tactics": "Fly high",
            "appearance": "Blue", "notes": None}


def test_an_instance_override_wins_and_an_empty_string_is_honoured():
    from kirby_campaign import effective_character
    inst = {"character_name": "PL", "quote": "", "is_active": True,
            "current_state": "hurt", "current_location": "Dock 4", "status_notes": "n"}
    got = effective_character(_char_def(), inst)
    assert got["character_name"] == "PL"
    assert got["quote"] == ""
    assert got["is_active"] is True
    assert got["current_location"] == "Dock 4"


def test_none_inherits_the_definition():
    from kirby_campaign import effective_character
    inst = {"character_name": None, "background": None, "is_active": False}
    got = effective_character(_char_def(), inst)
    assert got["character_name"] == "Power Lad"
    assert got["background"] == "Born under a lamp"
    assert got["notes"] is None


def test_a_missing_instance_answers_the_definition_with_state_none():
    from kirby_campaign import CHARACTER_STATE, effective_character
    got = effective_character(_char_def(), None)
    assert got["character_name"] == "Power Lad"
    assert all(got[k] is None for k in CHARACTER_STATE)


def test_the_merge_carries_no_vitals():
    from kirby_campaign import effective_character
    got = effective_character(_char_def(), {"current_stun": 5, "current_body": 5, "current_end": 5})
    assert not {"current_stun", "current_body", "current_end"} & set(got)
