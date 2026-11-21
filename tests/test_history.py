"""Scheduled history: dated events that happen as recorded until the world
they depend on has moved on."""

import pytest

from kirby_campaign import (
    Condition,
    Death,
    EntityRef,
    Hit,
    ScheduledEvent,
    WorldDate,
    WorldState,
)

W = "w-1"
D = WorldDate(year=122, month=7, day=1)
_CONDITION_FIELDS = ("person_id", "organisation_id", "rank", "office_id", "scheduled_event_id")

def cond(kind, **fields):
    full = dict.fromkeys(_CONDITION_FIELDS)
    full.update(fields)
    return Condition(kind=kind, **full)

def scheduled(id, date, ordinal, *, conditions=(), effects=(), **over):
    fields = {"id": id, "world_id": W, "date": date, "ordinal": ordinal, "kind": "hit",
              "conditions": conditions, "effects": effects,
              "truth": "It happened.", "public_account": None, "actors": (), "places": (),
              "groups": (), "citations": ("Harbour City Herald, 2 July 122",),
              "origin": "historical", "at_table": None, "status": "pending"}
    fields.update(over)
    return ScheduledEvent(**fields)

def hit_effect(*, target="p-vic", target_org="brenner-family", attackers=("p-t1", "p-t2"),
               killed=True, others=(), survivors=(), leaked=False, grudge="r-g"):
    return Hit(attacker_org_id="talley-outfit", attackers=attackers, target_id=target,
               target_org_id=target_org, target_killed=killed, other_casualties=others,
               survivors_who_saw=survivors, leaked=leaked, grudge_relation_id=grudge)

@pytest.fixture
def state(records):
    return WorldState(**records)

# ── the records ────────────────────────────────────────────────────────────

def test_each_condition_kind_requires_its_fields():
    with pytest.raises(ValueError, match="holds_rank condition needs rank"):
        cond("holds_rank", person_id="p-sal", organisation_id="brenner-family")

def test_a_condition_refuses_fields_its_kind_does_not_use():
    with pytest.raises(ValueError, match="alive condition takes no organisation_id"):
        cond("alive", person_id="p-sal", organisation_id="brenner-family")

def test_unknown_kinds_are_refused_by_name():
    with pytest.raises(ValueError, match="kind 'missing'"):
        cond("missing", person_id="p-sal")

def test_every_condition_kind_constructs_with_its_fields():
    assert cond("happened", scheduled_event_id="se-0").scheduled_event_id == "se-0"
    assert cond("holds_office", person_id="p-mayor", office_id="mayor").office_id == "mayor"

def test_a_historical_event_needs_a_citation():
    with pytest.raises(ValueError, match="historical .* needs a citation"):
        scheduled("se-1", D, 0, citations=())
    with pytest.raises(ValueError, match="historical .* needs a citation"):
        scheduled("se-1", D, 0, citations=("  ",))

def test_a_gm_event_may_have_no_citation():
    assert scheduled("se-1", D, 0, citations=(), origin="gm").origin == "gm"

def test_a_hit_needs_someone_to_send():
    with pytest.raises(ValueError, match="attackers"):
        hit_effect(attackers=())

@pytest.mark.parametrize(("over", "match"), [
    ({"ordinal": -1}, "ordinal"),
    ({"status": "maybe"}, "status 'maybe'"),
    ({"origin": "rumour"}, "origin 'rumour'"),
    ({"at_table": " "}, "at_table"),
    ({"truth": ""}, "truth"),
])
def test_a_scheduled_event_refuses_bad_fields(over, match):
    over = dict(over)
    with pytest.raises(ValueError, match=match):
        scheduled("se-1", D, over.pop("ordinal", 0), **over)

def test_effects_are_typed_records():
    e = scheduled("se-1", D, 0, effects=(hit_effect(), Death(person_id="p-sal")))
    assert [type(x).__name__ for x in e.effects] == ["Hit", "Death"]

def test_relation_and_office_effects_check_their_kinds():
    from kirby_campaign import NewRelation, TakeOffice
    with pytest.raises(ValueError, match="kind 'feud'"):
        NewRelation(relation_id="r-1", kind="feud", a=EntityRef(kind="person", id="p-t1"),
                    b=EntityRef(kind="organisation", id="the-coil"))
    with pytest.raises(ValueError, match="how 'bribed'"):
        TakeOffice(person_id="p-sal", office_id="mayor", tenure_id="t-1", how="bribed")

