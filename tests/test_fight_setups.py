"""The named setups of a random fight: each states every term, and none can cut itself short."""
from __future__ import annotations

from dataclasses import fields, replace

import pytest

from kirby_campaign.fight_setups import SETUPS, FightSetup, offered


def test_the_setups_are_distinct_by_key_and_name():
    assert [s.key for s in SETUPS] == ["quick_brawl", "long_war", "first_blood"]
    assert len({s.name for s in SETUPS}) == len(SETUPS)


def test_no_term_of_a_setup_has_a_default():
    from dataclasses import MISSING
    assert all(f.default is MISSING and f.default_factory is MISSING for f in fields(FightSetup))


@pytest.mark.parametrize("change", [
    {"sources": ()}, {"sources": ("CV1", "CV1")}, {"template_id": "no-such-ruleset"},
    {"count": 0}, {"max_turns": True}, {"name": " "},
    {"max_steps": 143},  # three fighters, four Turns, twelve Phases each: 144
])
def test_a_setup_that_could_not_be_fought_as_stated_is_refused(change):
    with pytest.raises(ValueError):
        replace(SETUPS[0], **change)


EVERY = {"villains": {"CV1": 5, "CV2": 5, "CV3": 5, "OSE": 5}, "deciders": {"combat-pick"},
             "reviewers": {"combat-review"}, "narrators": {"combat-atmosphere"}}


def test_every_setup_is_offered_where_everything_it_names_is_available():
    assert offered(**EVERY) == SETUPS


def test_a_setup_draws_only_from_the_books_the_org_has():
    got = offered(**{**EVERY, "villains": {"CV2": 6, "ELSEWHERE": 50}})
    assert [(s.key, s.sources) for s in got] == [(s.key, ("CV2",)) for s in SETUPS]


@pytest.mark.parametrize(("change", "left"), [
    ({"villains": {"CV1": 3, "ELSEWHERE": 50}}, ["quick_brawl"]),
    ({"villains": {}}, []),
    ({"deciders": set()}, []),
    ({"reviewers": set()}, ["quick_brawl", "first_blood"]),
    ({"narrators": set()}, ["first_blood"]),
])
def test_a_setup_that_cannot_be_fought_here_is_left_out(change, left):
    assert [s.key for s in offered(**{**EVERY, **change})] == left
