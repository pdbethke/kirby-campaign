"""A year of scheduled history in Harbour City, end to end: untouched it
plays as written; once the players touch a thread, that thread drops and the
rest carries on. Every name is invented."""
from dataclasses import replace

import pytest

from kirby_campaign import (
    Death,
    EntityRef,
    NewRelation,
    Rank,
    RankChange,
    SetHead,
    WorldDate,
    WorldState,
    changed_at_table,
    changes_of,
    played_as_history,
    settle,
)
from tests.conftest import organisation
from tests.history_apply import apply, run
from tests.test_history import cond, hit_effect, scheduled


def on(month, day):
    return WorldDate(year=122, month=month, day=day)


END = on(12, 31)


@pytest.fixture
def world(records):
    bureau = organisation("harbour-bureau", "The Harbour Bureau", "agency", None, (),
                          ranks=(Rank(name="agent", archetype_character_id=None,
                                      hit_failure_base=0.1, guards=0),))
    records["organisations"] += (bureau,)
    return WorldState(**records)


YEAR = (
    scheduled("se-promo", on(3, 1), 0, kind="promotion",
              conditions=(cond("holds_rank", person_id="p-b1", organisation_id="brenner-family",
                               rank="soldier"),),
              effects=(RankChange(person_id="p-b1", organisation_id="brenner-family",
                                  rank="lieutenant", membership_id="m-b1-lt"),)),
    scheduled("se-vic", on(5, 1), 0, conditions=(cond("alive", person_id="p-vic"),),
              effects=(hit_effect(survivors=("p-b2",)),),
              truth="Lenny Shaw and Dutch Okon shot Vic Brenner outside the bakery.",
              public_account="Vic Brenner was shot dead outside a bakery."),
    scheduled("se-funeral", on(5, 1), 1, kind="funeral",
              conditions=(cond("happened", scheduled_event_id="se-vic"),),
              truth="Half the Old Quarter turned out for Vic Brenner's funeral."),
    scheduled("se-shaw", on(6, 1), 0, kind="informant",
              conditions=(cond("member", person_id="p-t1", organisation_id="talley-outfit"),),
              effects=(NewRelation(relation_id="r-shaw", kind="informant",
                                   a=EntityRef(kind="person", id="p-t1"),
                                   b=EntityRef(kind="organisation", id="harbour-bureau")),),
              truth="Lenny Shaw started talking to the Harbour Bureau."),
    scheduled("se-stroke", on(9, 1), 0, kind="death",
              conditions=(cond("alive", person_id="p-sal"),),
              effects=(Death(person_id="p-sal"),
                       SetHead(organisation_id="brenner-family", head_id="p-b1", heir_id=None)),
              truth="Sal Brenner died of a stroke; Joey Brenner took the family."),
)


def by_id(verdicts):
    return {v.event_id: v for v in verdicts}


def test_an_untouched_year_happens_as_written(world):
    end, schedule, verdicts = run(YEAR, world, through=END)
    assert [v.outcome for v in verdicts] == ["happens"] * 5
    assert [e.status for e in schedule] == ["happened"] * 5
    assert end.person("p-vic").died == on(5, 1)
    assert end.organisation("brenner-family").head_id == "p-b1"
    assert end.relation("r-shaw").kind == "informant"
    assert [e.cause.kind for e in end.events[-5:]] == ["history"] * 5


def players_killed_t1_and_t2(state):
    hand = scheduled("se-players", on(4, 20), 0, origin="gm", citations=(),
                     effects=(Death(person_id="p-t1"), Death(person_id="p-t2")))
    return apply(state, changes_of(hand, state=state, schedule=(hand,)))


def test_saving_vic_drops_the_hit_and_its_funeral_and_nothing_else(world):
    end, _, verdicts = run(YEAR, players_killed_t1_and_t2(world), through=END)
    v = by_id(verdicts)
    assert {"p-t1 is dead", "p-t2 is dead"} <= set(v["se-vic"].reasons)
    assert v["se-funeral"].reasons == ("se-vic did not happen",)
    assert v["se-shaw"].outcome == "dropped"      # the informant was a shooter
    assert v["se-promo"].outcome == "happens"     # untouched threads carry on
    assert v["se-stroke"].outcome == "happens"
    assert end.person("p-vic").died is None


def test_a_boss_killed_without_a_successor_leaves_a_valid_world(world):
    stroke = scheduled("se-stroke", on(9, 1), 0, effects=(Death(person_id="p-sal"),))
    end, _, verdicts = run((stroke,), world, through=END)
    assert verdicts[0].outcome == "happens"
    assert end.organisation("brenner-family").head_id == "p-sal"
    assert end.person("p-sal").died == on(9, 1)
    assert end.rank_of("p-sal", "brenner-family") is None


def _staged_year():
    return tuple(replace(e, at_table="c-1") if e.id == "se-vic" else e for e in YEAR)


def test_a_staged_hit_holds_its_funeral_until_the_table_decides(world):
    end, schedule, verdicts = run(_staged_year(), world, through=END)
    v = by_id(verdicts)
    assert (v["se-vic"].outcome, v["se-vic"].campaign_id) == ("waiting_on_session", "c-1")
    assert v["se-funeral"].outcome == "waiting_on_session"
    assert v["se-stroke"].outcome == "happens"
    assert end.person("p-vic").died is None

    # Saturday's session played it as history: next tick both happen.
    replayed = tuple(played_as_history(e) if e.id == "se-vic" else e for e in schedule)
    end2, _, verdicts2 = run(replayed, end, through=END)
    assert [(x.event_id, x.outcome) for x in verdicts2] == [
        ("se-vic", "happens"), ("se-funeral", "happens")]
    assert end2.person("p-vic").died == on(5, 1)


def test_a_hit_changed_at_the_table_drops_its_funeral(world):
    end, schedule, _ = run(_staged_year(), world, through=END)
    changed = tuple(settle(e, changed_at_table(e)) if e.id == "se-vic" else e
                    for e in schedule)
    _, _, verdicts = run(changed, end, through=END)
    assert [(x.event_id, x.reasons) for x in verdicts] == [
        ("se-funeral", ("se-vic did not happen",))]
