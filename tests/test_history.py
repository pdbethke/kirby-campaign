"""Scheduled history: dated events that happen as recorded until the world
they depend on has moved on."""

from dataclasses import replace

import pytest

from kirby_campaign import (
    Condition,
    Death,
    EndRelation,
    EntityRef,
    Hit,
    Join,
    Leave,
    LeaveOffice,
    NewRelation,
    RankChange,
    ScheduledEvent,
    SetHead,
    TakeOffice,
    WorldDate,
    WorldState,
    changed_at_table,
    changes_of,
    due,
    judge,
    played_as_history,
    settle,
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



# ── due and judge ──────────────────────────────────────────────────────────

def _without(records, person_id, org_id):
    records["memberships"] = tuple(m for m in records["memberships"]
                                   if (m.person_id, m.organisation_id) != (person_id, org_id))
    return WorldState(**records)


def _verdict(e, state, schedule=None):
    return judge(e, state=state, schedule=schedule or (e,))


def test_an_untouched_event_happens(state):
    e = scheduled("se-1", D, 0, conditions=(cond("alive", person_id="p-vic"),))
    v = _verdict(e, state)
    assert (v.event_id, v.outcome, v.reasons, v.campaign_id) == ("se-1", "happens", (), None)


def test_every_failed_condition_is_listed(state):
    e = scheduled("se-1", D, 0, conditions=(
        cond("alive", person_id="p-dead"),
        cond("heads", person_id="p-vic", organisation_id="brenner-family")))
    v = _verdict(e, state)
    assert v.outcome == "dropped"
    assert v.reasons == ("p-dead is dead", "p-vic is not head of brenner-family")


@pytest.mark.parametrize(("condition", "reason"), [
    (cond("dead", person_id="p-sal"), "p-sal is alive"),
    (cond("member", person_id="p-sal", organisation_id="talley-outfit"),
     "p-sal is not a member of talley-outfit"),
    (cond("not_member", person_id="p-sal", organisation_id="brenner-family"),
     "p-sal is a member of brenner-family"),
    (cond("holds_rank", person_id="p-vic", organisation_id="brenner-family", rank="boss"),
     "p-vic is not boss of brenner-family"),
    (cond("holds_office", person_id="p-sal", office_id="mayor"), "p-sal does not hold mayor"),
])
def test_each_condition_kind_says_why_it_failed(state, condition, reason):
    assert _verdict(scheduled("se-1", D, 0, conditions=(condition,)), state).reasons == (reason,)


@pytest.mark.parametrize("condition", [
    cond("dead", person_id="p-dead"),
    cond("member", person_id="p-vic", organisation_id="brenner-family"),
    cond("not_member", person_id="p-vic", organisation_id="talley-outfit"),
    cond("holds_rank", person_id="p-sal", organisation_id="brenner-family", rank="boss"),
    cond("heads", person_id="p-sal", organisation_id="brenner-family"),
    cond("holds_office", person_id="p-mayor", office_id="mayor"),
])
def test_each_condition_kind_holds_when_true(state, condition):
    assert _verdict(scheduled("se-1", D, 0, conditions=(condition,)), state).outcome == "happens"


def test_a_hit_on_a_dead_man_drops_even_without_an_alive_condition(state):
    e = scheduled("se-1", D, 0, effects=(hit_effect(target="p-dead", target_org=None),))
    v = _verdict(e, state)
    assert (v.outcome, v.reasons) == ("dropped", ("p-dead is dead",))


def test_a_reason_given_twice_is_listed_once(state):
    e = scheduled("se-1", D, 0, conditions=(cond("alive", person_id="p-dead"),),
                  effects=(hit_effect(target="p-dead", target_org=None),))
    assert _verdict(e, state).reasons == ("p-dead is dead",)


def test_a_shooter_who_left_the_crew_drops_the_hit(records):
    state = _without(records, "p-t1", "talley-outfit")
    v = _verdict(scheduled("se-1", D, 0, effects=(hit_effect(),)), state)
    assert v.reasons == ("p-t1 is not a member of talley-outfit",)


def test_a_target_who_changed_sides_drops_the_hit(records):
    state = _without(records, "p-vic", "brenner-family")
    v = _verdict(scheduled("se-1", D, 0, effects=(hit_effect(),)), state)
    assert v.reasons == ("p-vic is not a member of brenner-family",)


def test_dead_witnesses_and_casualties_drop_the_hit(state):
    e = scheduled("se-1", D, 0, effects=(hit_effect(others=("p-dead",), survivors=()),))
    assert _verdict(e, state).reasons == ("p-dead is dead",)


@pytest.mark.parametrize(("effect", "reason"), [
    (Death(person_id="p-dead"), "p-dead is dead"),
    (Join(person_id="p-vic", organisation_id="brenner-family", rank="soldier",
          membership_id="m-new"), "p-vic is already a member of brenner-family"),
    (Leave(person_id="p-vic", organisation_id="talley-outfit"),
     "p-vic is not a member of talley-outfit"),
    (RankChange(person_id="p-vic", organisation_id="talley-outfit", rank="soldier",
                membership_id="m-new"), "p-vic is not a member of talley-outfit"),
    (SetHead(organisation_id="talley-outfit", head_id="p-vic", heir_id=None),
     "p-vic is not a member of talley-outfit"),
])
def test_effects_bring_their_own_conditions(state, effect, reason):
    assert _verdict(scheduled("se-1", D, 0, effects=(effect,)), state).reasons == (reason,)


def test_a_new_boss_may_join_in_the_same_event(state):
    e = scheduled("se-1", D, 0, effects=(
        Join(person_id="p-mayor", organisation_id="talley-outfit", rank="boss",
             membership_id="m-new"),
        SetHead(organisation_id="talley-outfit", head_id="p-mayor", heir_id=None)))
    assert _verdict(e, state).outcome == "happens"


def test_ending_a_relation_that_is_over_is_a_drop(records):
    records["relations"] = tuple(replace(r, until=WorldDate(year=121, month=1, day=1))
                                 for r in records["relations"])
    e = scheduled("se-1", D, 0, effects=(EndRelation(relation_id="r-grudge"),))
    assert _verdict(e, WorldState(**records)).reasons == ("relation r-grudge is already over",)


def test_a_person_the_world_no_longer_holds_is_a_drop_not_an_error(state):
    e = scheduled("se-1", D, 0, conditions=(cond("alive", person_id="p-ghost"),))
    assert _verdict(e, state).reasons == ("p-ghost is not in the world",)


@pytest.mark.parametrize(("over", "match"), [
    ({"conditions": (cond("holds_rank", person_id="p-vic", organisation_id="brenner-family",
                          rank="capo"),)}, "'capo' is not on 'brenner-family'"),
    ({"conditions": (cond("member", person_id="p-vic", organisation_id="no-such"),)},
     "no organisation 'no-such'"),
    ({"conditions": (cond("holds_office", person_id="p-vic", office_id="pope"),)},
     "no office 'pope'"),
    ({"effects": (EndRelation(relation_id="r-none"),)}, "no relation 'r-none'"),
    ({"effects": (NewRelation(relation_id="r-grudge", kind="informant",
                              a=EntityRef(kind="person", id="p-t1"),
                              b=EntityRef(kind="organisation", id="the-coil")),)},
     "relation 'r-grudge' already exists"),
    ({"world_id": "w-2"}, "world 'w-2'"),
])
def test_bad_data_raises_by_name(state, over, match):
    with pytest.raises(ValueError, match=match):
        _verdict(scheduled("se-1", D, 0, **over), state)


def test_due_orders_by_date_then_ordinal_and_skips_settled():
    later = scheduled("se-c", WorldDate(year=122, month=8, day=1), 0)
    second = scheduled("se-b", D, 1)
    first = scheduled("se-a", D, 0)
    done = scheduled("se-d", D, 2, status="happened")
    gone = scheduled("se-e", D, 3, status="dropped")
    waiting = scheduled("se-f", D, 4, status="waiting_on_session", at_table="c-1")
    future = scheduled("se-g", WorldDate(year=123, month=1, day=1), 0)
    found = due((later, second, first, done, gone, waiting, future),
                through=WorldDate(year=122, month=12, day=31))
    assert [e.id for e in found] == ["se-a", "se-b", "se-f", "se-c"]


def test_two_events_sharing_a_day_and_ordinal_are_refused():
    a, b = scheduled("se-a", D, 1), scheduled("se-b", D, 1)
    with pytest.raises(ValueError, match="se-a.*se-b"):
        due((a, b), through=D)


def test_the_shared_ordinal_check_covers_settled_and_future_events():
    a = scheduled("se-a", D, 1, status="happened")
    b = scheduled("se-b", D, 1)
    with pytest.raises(ValueError, match="se-a.*se-b"):
        due((a, b), through=WorldDate(year=100, month=1, day=1))


def _shot(**over):
    return scheduled("se-shot", D, 0, effects=(hit_effect(),), **over)


def _funeral():
    return scheduled("se-funeral", WorldDate(year=122, month=7, day=5), 0,
                     conditions=(cond("happened", scheduled_event_id="se-shot"),))


def test_a_dependant_waits_while_its_staged_event_waits(state):
    shot = _shot(at_table="c-1", status="waiting_on_session")
    funeral = _funeral()
    v = _verdict(funeral, state, (shot, funeral))
    assert (v.outcome, v.reasons, v.campaign_id) == (
        "waiting_on_session", ("waits on se-shot",), None)


def test_a_dependant_of_an_event_that_happened_happens(state):
    shot, funeral = _shot(status="happened"), _funeral()
    assert _verdict(funeral, state, (shot, funeral)).outcome == "happens"


def test_a_dropped_dependency_drops_its_dependant(state):
    shot, funeral = _shot(status="dropped"), _funeral()
    v = _verdict(funeral, state, (shot, funeral))
    assert (v.outcome, v.reasons) == ("dropped", ("se-shot did not happen",))


def test_a_staged_event_waits_for_its_campaign(state):
    v = _verdict(scheduled("se-1", D, 0, at_table="c-1"), state)
    assert (v.outcome, v.reasons, v.campaign_id) == (
        "waiting_on_session", ("staged at the table",), "c-1")


def test_a_staged_event_whose_world_moved_on_is_dropped_not_held(state):
    e = scheduled("se-1", D, 0, at_table="c-1", conditions=(cond("alive", person_id="p-dead"),))
    assert _verdict(e, state).outcome == "dropped"


@pytest.mark.parametrize("ref", ["se-missing", "se-later", "se-funeral"])
def test_happened_must_name_an_earlier_event_in_the_schedule(state, ref):
    later = scheduled("se-later", WorldDate(year=122, month=9, day=1), 0)
    funeral = replace(_funeral(), conditions=(cond("happened", scheduled_event_id=ref),))
    with pytest.raises(ValueError, match=ref):
        _verdict(funeral, state, (later, funeral))


# ── changes_of and settle ──────────────────────────────────────────────────

def _changes(e, state):
    return changes_of(e, state=state, schedule=(e,))


def test_a_historical_hit_kills_closes_and_leaves_a_grudge(state):
    e = scheduled("se-1", D, 0, effects=(hit_effect(survivors=("p-b1",)),),
                  public_account="Vic Brenner was found in his car.")
    ch = _changes(e, state)
    assert ch.deaths == ("p-vic",)
    assert [(m.person_id, m.ended) for m in ch.memberships_closed] == [("p-vic", D)]
    assert [(g.id, g.a.id, g.b.id, g.cause_event_id) for g in ch.grudges] == [
        ("r-g", "brenner-family", "talley-outfit", "se-1")]
    assert (ch.event.id, ch.event.cause.kind, ch.event.cause.ref) == ("se-1", "history", "se-1")
    assert (ch.event.truth, ch.event.public_account) == (e.truth, e.public_account)


def test_a_failed_historical_hit_kills_nobody_but_still_makes_a_grudge(state):
    e = scheduled("se-1", D, 0, effects=(hit_effect(killed=False, survivors=("p-vic",)),))
    ch = _changes(e, state)
    assert ch.deaths == () and ch.memberships_closed == ()
    assert len(ch.grudges) == 1


def test_a_hit_with_no_witness_leaves_no_grudge(state):
    assert _changes(scheduled("se-1", D, 0, effects=(hit_effect(),)), state).grudges == ()


def test_a_promotion_closes_the_old_rank_and_opens_the_new(state):
    e = scheduled("se-1", D, 0, effects=(RankChange(
        person_id="p-b1", organisation_id="brenner-family", rank="lieutenant",
        membership_id="m-b1-lt"),))
    ch = _changes(e, state)
    assert [(m.id, m.ended) for m in ch.memberships_closed] == [("m-brenner-family-p-b1", D)]
    assert [(m.id, m.rank, m.started, m.ended) for m in ch.memberships_opened] == [
        ("m-b1-lt", "lieutenant", D, None)]


def test_joining_and_leaving(state):
    e = scheduled("se-1", D, 0, effects=(
        Leave(person_id="p-t2", organisation_id="talley-outfit"),
        Join(person_id="p-t2", organisation_id="brenner-family", rank="soldier",
             membership_id="m-t2-b")))
    ch = _changes(e, state)
    assert [m.organisation_id for m in ch.memberships_closed] == ["talley-outfit"]
    assert [m.organisation_id for m in ch.memberships_opened] == ["brenner-family"]


def test_an_informant_relation_opens_on_the_date(state):
    e = scheduled("se-1", D, 0, effects=(NewRelation(
        relation_id="r-inf", kind="informant", a=EntityRef(kind="person", id="p-t1"),
        b=EntityRef(kind="organisation", id="the-coil")),))
    (r,) = _changes(e, state).relations_opened
    assert (r.id, r.kind, r.since, r.until, r.cause_event_id) == ("r-inf", "informant", D, None,
                                                                  "se-1")


def test_ending_a_relation_sets_until(state):
    e = scheduled("se-1", D, 0, effects=(EndRelation(relation_id="r-grudge"),))
    (r,) = _changes(e, state).relations_ended
    assert (r.id, r.until) == ("r-grudge", D)


def test_a_dead_officeholder_leaves_office(state):
    ch = _changes(scheduled("se-1", D, 0, effects=(Death(person_id="p-mayor"),)), state)
    assert ch.deaths == ("p-mayor",)
    assert [(t.id, t.ended) for t in ch.tenures_closed] == [("t-mayor", D)]


def test_taking_and_leaving_office(state):
    e = scheduled("se-1", D, 0, effects=(
        LeaveOffice(person_id="p-mayor", office_id="mayor"),
        TakeOffice(person_id="p-sal", office_id="mayor", tenure_id="t-sal", how="elected")))
    ch = _changes(e, state)
    assert [t.id for t in ch.tenures_closed] == ["t-mayor"]
    assert [(t.id, t.person_id, t.started, t.how) for t in ch.tenures_opened] == [
        ("t-sal", "p-sal", D, "elected")]


def test_set_head_names_the_new_boss(state):
    e = scheduled("se-1", D, 0, effects=(
        Death(person_id="p-sal"),
        SetHead(organisation_id="brenner-family", head_id="p-vic", heir_id="p-b1")))
    (org,) = _changes(e, state).heads_set
    assert (org.id, org.head_id, org.heir_id) == ("brenner-family", "p-vic", "p-b1")


def test_the_boss_cannot_leave_without_a_successor(state):
    e = scheduled("se-1", D, 0, effects=(Leave(person_id="p-sal",
                                               organisation_id="brenner-family"),))
    with pytest.raises(ValueError, match="head of 'brenner-family'"):
        _verdict(e, state)


def test_a_boss_may_step_down_when_a_successor_is_named(state):
    e = scheduled("se-1", D, 0, effects=(
        Leave(person_id="p-sal", organisation_id="brenner-family"),
        SetHead(organisation_id="brenner-family", head_id="p-vic", heir_id=None)))
    assert _changes(e, state).heads_set[0].head_id == "p-vic"


def test_changes_are_refused_for_an_event_that_does_not_happen(state):
    e = scheduled("se-1", D, 0, conditions=(cond("alive", person_id="p-dead"),))
    with pytest.raises(ValueError, match="dropped"):
        _changes(e, state)


def test_settle_and_the_table(state):
    staged = scheduled("se-1", D, 0, at_table="c-1")
    e = settle(staged, judge(staged, state=state, schedule=(staged,)))
    assert e.status == "waiting_on_session"
    played = played_as_history(e)
    assert (played.at_table, played.status) == (None, "pending")
    assert judge(played, state=state, schedule=(played,)).outcome == "happens"
    v = changed_at_table(e)
    assert (v.outcome, v.reasons) == ("dropped", ("changed at the table",))
    assert settle(e, v).status == "dropped"


def test_settle_maps_each_outcome(state):
    e = scheduled("se-1", D, 0)
    assert settle(e, judge(e, state=state, schedule=(e,))).status == "happened"


def test_settle_refuses_another_events_verdict(state):
    a, b = scheduled("se-a", D, 0), scheduled("se-b", D, 1)
    with pytest.raises(ValueError, match="se-b"):
        settle(a, judge(b, state=state, schedule=(a, b)))


@pytest.mark.parametrize("status", ["pending", "happened", "dropped"])
def test_only_a_waiting_event_can_be_settled_at_the_table(status):
    e = scheduled("se-1", D, 0, at_table="c-1", status=status)
    with pytest.raises(ValueError, match="waiting"):
        played_as_history(e)
    with pytest.raises(ValueError, match="waiting"):
        changed_at_table(e)


# ── final-review fixes ─────────────────────────────────────────────────────

def test_a_funeral_checking_the_death_waits_while_the_staged_shooting_waits(state):
    shot = _shot(at_table="c-1", status="waiting_on_session")
    funeral = replace(_funeral(), conditions=(
        cond("happened", scheduled_event_id="se-shot"), cond("dead", person_id="p-vic")))
    v = _verdict(funeral, state, (shot, funeral))
    assert (v.outcome, v.reasons) == ("waiting_on_session", ("waits on se-shot",))


def test_a_dead_boss_no_longer_heads_the_family(records):
    records["people"] = tuple(replace(p, died=D) if p.id == "p-sal" else p
                              for p in records["people"])
    records["memberships"] = tuple(replace(m, ended=D) if m.person_id == "p-sal" else m
                                   for m in records["memberships"])
    e = scheduled("se-1", D, 0, conditions=(
        cond("heads", person_id="p-sal", organisation_id="brenner-family"),))
    assert _verdict(e, WorldState(**records)).reasons == ("p-sal is dead",)


def test_a_record_started_after_the_event_drops_it(records):
    # the world moved past a staged event: Vic was promoted after the shooting's date
    records["memberships"] = tuple(
        replace(m, started=WorldDate(year=122, month=7, day=3))
        if m.person_id == "p-vic" else m for m in records["memberships"])
    v = _verdict(scheduled("se-1", D, 0, effects=(hit_effect(),)), WorldState(**records))
    assert v.outcome == "dropped"
    assert v.reasons == (
        "p-vic's membership of brenner-family started after 0122-07-01",)


@pytest.mark.parametrize(("effects", "match"), [
    ((hit_effect(), Death(person_id="p-vic")), "p-vic"),
    ((RankChange(person_id="p-b1", organisation_id="brenner-family", rank="lieutenant",
                 membership_id="m-1"), Leave(person_id="p-b1", organisation_id="brenner-family")),
     "p-b1"),
    ((Death(person_id="p-b1"), RankChange(person_id="p-b1", organisation_id="brenner-family",
                                          rank="lieutenant", membership_id="m-1")), "p-b1"),
    ((SetHead(organisation_id="brenner-family", head_id="p-vic", heir_id=None),
      SetHead(organisation_id="brenner-family", head_id="p-b1", heir_id=None)), "brenner-family"),
    ((Leave(person_id="p-vic", organisation_id="brenner-family"),
      SetHead(organisation_id="brenner-family", head_id="p-vic", heir_id=None)), "p-vic"),
    ((hit_effect(), SetHead(organisation_id="brenner-family", head_id="p-vic", heir_id=None)),
     "p-vic"),
    ((hit_effect(target="p-sal"), hit_effect(target="p-b1", attackers=("p-sal",), grudge="r-2")),
     "p-sal"),
    ((NewRelation(relation_id="r-x", kind="alliance", a=EntityRef(kind="person", id="p-t1"),
                  b=EntityRef(kind="person", id="p-t2")),
      NewRelation(relation_id="r-x", kind="debt", a=EntityRef(kind="person", id="p-t1"),
                  b=EntityRef(kind="person", id="p-t2"))), "r-x"),
])
def test_an_event_contradicting_itself_is_refused_when_built(effects, match):
    with pytest.raises(ValueError, match=match):
        scheduled("se-1", D, 0, effects=effects)


@pytest.mark.parametrize(("effect", "match"), [
    (hit_effect(survivors=("p-b1",), grudge="r-grudge"), "r-grudge"),
    (Join(person_id="p-mayor", organisation_id="brenner-family", rank="soldier",
          membership_id="m-brenner-family-p-sal"), "m-brenner-family-p-sal"),
    (TakeOffice(person_id="p-sal", office_id="mayor", tenure_id="t-mayor", how="elected"),
     "t-mayor"),
])
def test_a_new_record_reusing_an_id_in_the_world_is_bad_data(state, effect, match):
    with pytest.raises(ValueError, match=match):
        _verdict(scheduled("se-1", D, 0, effects=(effect,)), state)


def test_a_scheduled_event_reusing_a_timeline_event_id_is_bad_data(state):
    with pytest.raises(ValueError, match="e-pier"):
        _verdict(scheduled("e-pier", D, 0), state)


def test_two_scheduled_events_with_one_id_are_refused():
    with pytest.raises(ValueError, match="se-a"):
        due((scheduled("se-a", D, 0), scheduled("se-a", D, 1)), through=D)


def test_an_actor_the_world_no_longer_holds_drops_the_event(state):
    v = _verdict(scheduled("se-1", D, 0, actors=("p-ghost",)), state)
    assert (v.outcome, v.reasons) == ("dropped", ("p-ghost is not in the world",))


def test_the_boss_needs_a_successor_named_when_his_rank_moves(state):
    e = scheduled("se-1", D, 0, effects=(RankChange(
        person_id="p-sal", organisation_id="brenner-family", rank="lieutenant",
        membership_id="m-1"),))
    with pytest.raises(ValueError, match="needs a set head"):
        _verdict(e, state)
