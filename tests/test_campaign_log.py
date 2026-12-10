"""The campaign log's event kinds, wire format and timing rules (spec 4b)."""
from __future__ import annotations

import dataclasses
import json

import pytest

from kirby_campaign import campaign_log as cl
from kirby_campaign.campaign_log import (
    AiGmActApproved,
    AiGmActRefused,
    AppliesAt,
    Author,
    AuthorKind,
    ChangeAppliedNow,
    GmAct,
    ModeSwitched,
    Rebased,
    Timing,
    VersionApproved,
    VersionRegressed,
    VersionRejected,
    VersionSubmitted,
    XpAwarded,
    XpOnRegression,
    XpRefunded,
    act_of,
    from_wire,
    needs_person,
    to_wire,
    when_it_applies,
)
from kirby_campaign.versions import InheritanceMode

SAMPLES = [
    VersionSubmitted("inst-1", 2, 35),
    VersionApproved("inst-1", 2, 4),
    VersionRejected("inst-1", 2, "over budget"),
    VersionRegressed("inst-1", 1, XpOnRegression.REFUND),
    VersionRegressed("inst-1", 1, XpOnRegression.FORFEIT),
    XpAwarded("inst-1", 5, "session 3"),
    XpRefunded("inst-1", 5, "regressed"),
    Rebased("inst-1", 3, 4),
    ModeSwitched(None, InheritanceMode.PINNED),
    ModeSwitched("inst-1", InheritanceMode.LIVE),
    ModeSwitched("inst-1", None),
    ChangeAppliedNow(7),
    AiGmActApproved(7),
    AiGmActRefused(7, "needs the table"),
]

TABLE = {  # kind -> (NEXT_SESSION setting, IMMEDIATELY setting)
    "version_submitted": (Timing.AT_ONCE, Timing.AT_ONCE),
    "version_approved": (Timing.NEXT_SESSION, Timing.IMMEDIATELY),
    "version_rejected": (Timing.AT_ONCE, Timing.AT_ONCE),
    "version_regressed": (Timing.NEXT_SESSION, Timing.IMMEDIATELY),
    "xp_awarded": (Timing.AT_ONCE, Timing.AT_ONCE),
    "xp_refunded": (Timing.AT_ONCE, Timing.AT_ONCE),
    "rebased": (Timing.NEXT_SESSION, Timing.IMMEDIATELY),
    "mode_switched": (Timing.NEXT_SESSION, Timing.IMMEDIATELY),
    "change_applied_now": (Timing.AT_ONCE, Timing.AT_ONCE),
    "ai_gm_act_approved": (Timing.AT_ONCE, Timing.AT_ONCE),
    "ai_gm_act_refused": (Timing.AT_ONCE, Timing.AT_ONCE),
}


@pytest.mark.parametrize("event", SAMPLES, ids=repr)
def test_round_trip(event):
    wire = to_wire(event)
    assert json.loads(json.dumps(wire)) == wire
    assert from_wire(event.kind, event.format_version, wire) == event


def test_wire_uses_enum_values():
    assert to_wire(VersionRegressed("i", 1, XpOnRegression.FORFEIT))["xp"] == "forfeit"


def test_unknown_kind_and_version_raise_naming_them():
    with pytest.raises(ValueError, match="no_such_kind.*1"):
        from_wire("no_such_kind", 1, {})
    with pytest.raises(ValueError, match="xp_awarded.*99"):
        from_wire("xp_awarded", 99, {"instance_id": "i", "amount": 1, "reason": "r"})


def test_from_wire_refuses_missing_and_extra_fields():
    with pytest.raises(ValueError, match="amount"):
        from_wire("xp_awarded", 1, {"instance_id": "i", "reason": "r"})
    with pytest.raises(ValueError, match="surprise"):
        from_wire("xp_awarded", 1, {"instance_id": "i", "amount": 1,
                                    "reason": "r", "surprise": 1})


def test_registry_covers_every_event_class_and_table_covers_registry():
    kinds = {t.kind for t in cl.EVENT_TYPES}
    assert kinds == set(TABLE)
    assert {type(e).kind for e in SAMPLES} == kinds


def test_duplicate_kind_is_an_error_at_definition():
    with pytest.raises(ValueError, match="version_approved"):
        @dataclasses.dataclass(frozen=True)
        class Dup(cl.CampaignEvent):
            kind = "version_approved"
            format_version = 1


@pytest.mark.parametrize("event", SAMPLES, ids=repr)
def test_when_it_applies_table(event):
    nxt, now = TABLE[event.kind]
    assert when_it_applies(event, AppliesAt.NEXT_SESSION) is nxt
    assert when_it_applies(event, AppliesAt.IMMEDIATELY) is now


def test_every_field_is_required_no_defaults():
    for t in cl.EVENT_TYPES:
        for f in dataclasses.fields(t):
            assert f.default is dataclasses.MISSING
            assert f.default_factory is dataclasses.MISSING
    with pytest.raises(TypeError):
        VersionRegressed("inst-1", 1)  # type: ignore[call-arg]


def test_validation():
    with pytest.raises(ValueError, match="instance_id"):
        XpAwarded(" ", 1, "r")
    with pytest.raises(ValueError, match="amount"):
        XpAwarded("i", 0, "r")
    with pytest.raises(ValueError, match="amount"):
        XpRefunded("i", -1, "r")
    with pytest.raises(ValueError, match="version_number"):
        VersionApproved("i", 0, 1)
    with pytest.raises(ValueError, match="reason"):
        VersionRejected("i", 1, "")
    with pytest.raises(ValueError, match="entry_sequence"):
        ChangeAppliedNow(0)
    with pytest.raises(ValueError, match="campaign"):
        ModeSwitched(None, None)
    with pytest.raises(ValueError, match="xp"):
        VersionRegressed("i", 1, "refund")  # type: ignore[arg-type]
    assert VersionSubmitted("i", 1, 0).xp_cost == 0
    assert VersionSubmitted("i", 1, -3).xp_cost == -3  # a refunding edit


def test_act_of():
    assert act_of(VersionApproved("i", 1, 1)) is GmAct.APPROVE_VERSION
    assert act_of(VersionRejected("i", 1, "r")) is GmAct.REJECT_VERSION
    assert act_of(VersionRegressed("i", 1, XpOnRegression.REFUND)) is GmAct.REGRESS
    assert act_of(XpAwarded("i", 1, "r")) is GmAct.AWARD_XP
    assert act_of(XpRefunded("i", 1, "r")) is GmAct.REFUND_XP
    assert act_of(Rebased("i", 1, 2)) is GmAct.REBASE
    assert act_of(ModeSwitched(None, InheritanceMode.LIVE)) is GmAct.SWITCH_MODE
    assert act_of(ChangeAppliedNow(1)) is GmAct.APPLY_NOW
    assert act_of(VersionSubmitted("i", 1, 1)) is None
    assert act_of(AiGmActApproved(1)) is None
    assert act_of(AiGmActRefused(1, "r")) is None


def test_needs_person():
    policy = frozenset({GmAct.APPROVE_VERSION})
    person = Author("sub-1", AuthorKind.PERSON)
    ai = Author("ai-1", AuthorKind.AI_GM)
    system = Author("sys", AuthorKind.SYSTEM)
    assert needs_person(ai, GmAct.APPROVE_VERSION, policy) is True
    assert needs_person(ai, GmAct.AWARD_XP, policy) is False
    assert needs_person(ai, None, policy) is False
    assert needs_person(person, GmAct.APPROVE_VERSION, policy) is False
    assert needs_person(system, GmAct.APPROVE_VERSION, policy) is False
    with pytest.raises(ValueError, match="id"):
        Author("", AuthorKind.PERSON)


def test_coverage_check_refuses_an_event_without_a_timing_entry():
    class Fresh(cl.CampaignEvent):
        kind = "fresh_unmapped_for_test"
        format_version = 1
    try:
        with pytest.raises(ValueError, match="timing entry.*Fresh"):
            cl._check_covered(cl.EVENT_TYPES, {**cl._ACTS, Fresh: None}, cl._FOLLOWS_SETTING)
    finally:
        cl.EVENT_TYPES.remove(Fresh)
        del cl._REGISTRY[(Fresh.kind, 1)]
    cl._check_covered(cl.EVENT_TYPES, cl._ACTS, cl._FOLLOWS_SETTING)


def test_unmapped_event_type_raises_instead_of_defaulting():
    @dataclasses.dataclass(frozen=True)
    class Stray:
        pass
    with pytest.raises(ValueError, match="Stray"):
        when_it_applies(Stray(), AppliesAt.IMMEDIATELY)  # type: ignore[arg-type]


# ---- does an entry take effect now (plan 2a Task 9, ruling B) ---------------------------

#: (trigger, timing) -> takes effect once no person's approval is outstanding. The expected
#: table, written out: a person's approval lifts only the person gate (ruling A), so an approved
#: NEXT_SESSION entry still waits for the session; the GM's apply-now applies any timing.
EXPECTED = {
    (cl.Trigger.APPENDED, Timing.AT_ONCE): True,
    (cl.Trigger.APPENDED, Timing.IMMEDIATELY): True,
    (cl.Trigger.APPENDED, Timing.NEXT_SESSION): False,
    (cl.Trigger.SESSION_STARTED, Timing.AT_ONCE): False,
    (cl.Trigger.SESSION_STARTED, Timing.IMMEDIATELY): False,
    (cl.Trigger.SESSION_STARTED, Timing.NEXT_SESSION): True,
    (cl.Trigger.APPLY_NOW, Timing.AT_ONCE): True,
    (cl.Trigger.APPLY_NOW, Timing.IMMEDIATELY): True,
    (cl.Trigger.APPLY_NOW, Timing.NEXT_SESSION): True,
    (cl.Trigger.PERSON_APPROVED, Timing.AT_ONCE): True,
    (cl.Trigger.PERSON_APPROVED, Timing.IMMEDIATELY): True,
    (cl.Trigger.PERSON_APPROVED, Timing.NEXT_SESSION): False,
}


@pytest.mark.parametrize("trigger", list(cl.Trigger), ids=[t.value for t in cl.Trigger])
@pytest.mark.parametrize("timing", list(Timing), ids=[t.value for t in Timing])
@pytest.mark.parametrize("needs, approved", [(False, False), (True, False), (True, True)],
                         ids=["no person needed", "waiting for a person", "approved"])
def test_takes_effect_every_combination(trigger, timing, needs, approved):
    if trigger is cl.Trigger.PERSON_APPROVED and not approved:
        with pytest.raises(ValueError, match="PERSON_APPROVED"):
            cl.takes_effect(timing, needs_person=needs, approved=approved, trigger=trigger)
        return
    gate_open = not needs or approved
    assert cl.takes_effect(timing, needs_person=needs, approved=approved, trigger=trigger) is (
        gate_open and EXPECTED[(trigger, timing)])


@pytest.mark.parametrize("trigger", list(cl.Trigger), ids=[t.value for t in cl.Trigger])
def test_approved_without_needing_a_person_is_refused(trigger):
    with pytest.raises(ValueError, match="needs no person"):
        cl.takes_effect(Timing.AT_ONCE, needs_person=False, approved=True, trigger=trigger)


def test_takes_effect_refuses_what_is_not_its_vocabulary():
    with pytest.raises(ValueError, match="Timing"):
        cl.takes_effect("at_once", needs_person=False, approved=False,  # type: ignore[arg-type]
                        trigger=cl.Trigger.APPENDED)
    with pytest.raises(ValueError, match="Trigger"):
        cl.takes_effect(Timing.AT_ONCE, needs_person=False, approved=False,
                        trigger="appended")  # type: ignore[arg-type]


def test_the_effect_table_covers_every_trigger_and_timing():
    assert set(cl._TAKES_EFFECT) == set(EXPECTED)
    with pytest.raises(ValueError, match="takes_effect entry"):
        cl._check_effect_table({k: v for k, v in cl._TAKES_EFFECT.items()
                                if k != (cl.Trigger.APPLY_NOW, Timing.AT_ONCE)})


def test_takes_effect_is_exported():
    import kirby_campaign
    assert kirby_campaign.takes_effect is cl.takes_effect and kirby_campaign.Trigger is cl.Trigger
    assert {"takes_effect", "Trigger"} <= set(kirby_campaign.__all__)
