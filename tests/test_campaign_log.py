"""The campaign log's event kinds, wire format and timing rules (spec 4b)."""
from __future__ import annotations

import dataclasses
import itertools
import json

import pytest
from kirby_combat import Doubling, GearEconomy

from kirby_campaign import campaign_log as cl
from kirby_campaign.bible import HouseRules, ProhibitedKind, Prohibition
from kirby_campaign.campaign_log import (
    AiGmActApproved,
    AiGmActRefused,
    AiGmApprovalsSet,
    AppliesAt,
    AppliesAtSet,
    Author,
    AuthorKind,
    BibleField,
    BibleWritten,
    CampaignArchived,
    CampaignRenamed,
    CampaignRestored,
    ChangeAppliedNow,
    ChangeWithdrawn,
    DraftRebased,
    FightTermsSet,
    GearListSet,
    GmAct,
    InstanceAdded,
    InstanceAddedV1,
    InstanceAdmitted,
    InstanceTurnedAway,
    MemberAdded,
    MemberRemoved,
    ModeSwitched,
    NotWithdrawable,
    ProxySettingSet,
    Rebased,
    RestoreIsPersons,
    SettingsArePersons,
    TeamAdded,
    Timing,
    VersionApproved,
    VersionRegressed,
    VersionRejected,
    VersionSubmitted,
    XpAwarded,
    XpAwardedV1,
    XpOnRegression,
    XpRefunded,
    acts_of,
    from_wire,
    may_change_settings,
    may_restore_campaign,
    may_withdraw,
    needs_person,
    to_wire,
    when_it_applies,
)
from kirby_campaign.campaign_roles import CampaignRole
from kirby_campaign.versions import InheritanceMode

RULES = HouseRules(400, 60, None, False,
                   frozenset({Prohibition(ProhibitedKind.POWER, "TELEPATHY")}))

#: Two items of a money campaign's gear list as the service's wire states them (kirby-campaign
#: holds them as JSON and reads nothing inside).
ARSENAL_ITEM = {"shape": "arsenal", "item_id": "glock-17"}
GM_ITEM = {"shape": "purchase", "kind": "equipment", "xmlid": "RKA", "levels": 1,
           "name": "Monofilament Sabre", "option": None, "input": None, "adders": [],
           "modifiers": [{"variant": "plain", "xmlid": "OAF", "levels": 0, "option": None}],
           "split": None}

SAMPLES = [
    VersionSubmitted("inst-1", 2, 35),
    VersionApproved("inst-1", 2, 4),
    VersionRejected("inst-1", 2, "over budget"),
    VersionRegressed("inst-1", 1, XpOnRegression.REFUND),
    VersionRegressed("inst-1", 1, XpOnRegression.FORFEIT),
    DraftRebased("inst-1", 2, 3, 4, 40),
    DraftRebased("inst-1", 2, 4, 3, -5),
    XpAwarded("inst-1", 5, "session 3", "session-1"),
    XpAwarded("inst-1", -2, "fix", None),
    XpAwardedV1("inst-1", 5, "session 3"),
    XpRefunded("inst-1", 5, "regressed"),
    Rebased("inst-1", 3, 4),
    ModeSwitched(None, InheritanceMode.PINNED, None),
    ModeSwitched("inst-1", InheritanceMode.LIVE, None),
    ModeSwitched("inst-1", InheritanceMode.PINNED, 3),
    ModeSwitched("inst-1", None, None),
    ChangeAppliedNow(7),
    AiGmActApproved(7),
    AiGmActRefused(7, "needs the table"),
    InstanceAddedV1("inst-2", "codex-9", None, 12),
    InstanceAdded("inst-2", "codex-9", None, 12, None),
    InstanceAdded("inst-3", "codex-9", 2, 12, 5),
    InstanceAdded("inst-4", "codex-9", 2, 0, 0),
    InstanceAdmitted(7, 5),
    InstanceTurnedAway(7, "not this one"),
    TeamAdded("team-inst-1", "team-def-4"),
    ChangeWithdrawn(7, "changed my mind"),
    CampaignRenamed("The Long Night"),
    CampaignArchived(),
    CampaignRestored(),
    BibleWritten({BibleField.TONE: "grim", BibleField.HOUSE_RULES: RULES,
                  BibleField.TONAL_TOUCHSTONES: ["a", "b"], BibleField.ERA: None}),
    MemberAdded("sub-9", CampaignRole.PLAYER),
    MemberRemoved("sub-9"),
    AppliesAtSet(AppliesAt.IMMEDIATELY),
    AiGmApprovalsSet(frozenset({GmAct.AWARD_XP, GmAct.ADD_MEMBER})),
    AiGmApprovalsSet(frozenset()),
    FightTermsSet(GearEconomy.MONEY, Doubling.STRENGTH),
    FightTermsSet(GearEconomy.POINTS, Doubling.NOTHING),
    GearListSet((ARSENAL_ITEM, GM_ITEM)),
    GearListSet(()),
    ProxySettingSet(True, "proxy-seat-1"),
    ProxySettingSet(False, None),
]

TABLE = {  # kind -> (NEXT_SESSION setting, IMMEDIATELY setting)
    "version_submitted": (Timing.AT_ONCE, Timing.AT_ONCE),
    "version_approved": (Timing.NEXT_SESSION, Timing.IMMEDIATELY),
    "version_rejected": (Timing.AT_ONCE, Timing.AT_ONCE),
    "version_regressed": (Timing.NEXT_SESSION, Timing.IMMEDIATELY),
    "draft_rebased": (Timing.AT_ONCE, Timing.AT_ONCE),
    "xp_awarded": (Timing.AT_ONCE, Timing.AT_ONCE),
    "xp_refunded": (Timing.AT_ONCE, Timing.AT_ONCE),
    "rebased": (Timing.NEXT_SESSION, Timing.IMMEDIATELY),
    "mode_switched": (Timing.NEXT_SESSION, Timing.IMMEDIATELY),
    "change_applied_now": (Timing.AT_ONCE, Timing.AT_ONCE),
    "ai_gm_act_approved": (Timing.AT_ONCE, Timing.AT_ONCE),
    "ai_gm_act_refused": (Timing.AT_ONCE, Timing.AT_ONCE),
    "instance_added": (Timing.AT_ONCE, Timing.AT_ONCE),
    "instance_admitted": (Timing.AT_ONCE, Timing.AT_ONCE),
    "instance_turned_away": (Timing.AT_ONCE, Timing.AT_ONCE),
    "team_added": (Timing.AT_ONCE, Timing.AT_ONCE),
    "change_withdrawn": (Timing.AT_ONCE, Timing.AT_ONCE),
    "campaign_renamed": (Timing.AT_ONCE, Timing.AT_ONCE),
    "campaign_archived": (Timing.AT_ONCE, Timing.AT_ONCE),
    "campaign_restored": (Timing.AT_ONCE, Timing.AT_ONCE),
    "bible_written": (Timing.AT_ONCE, Timing.AT_ONCE),
    "member_added": (Timing.AT_ONCE, Timing.AT_ONCE),
    "member_removed": (Timing.AT_ONCE, Timing.AT_ONCE),
    "applies_at_set": (Timing.AT_ONCE, Timing.AT_ONCE),
    "ai_gm_approvals_set": (Timing.AT_ONCE, Timing.AT_ONCE),
    "fight_terms_set": (Timing.AT_ONCE, Timing.AT_ONCE),
    "gear_list_set": (Timing.AT_ONCE, Timing.AT_ONCE),
    "proxy_setting_set": (Timing.AT_ONCE, Timing.AT_ONCE),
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
        XpAwarded(" ", 1, "r", None)
    with pytest.raises(ValueError, match="amount"):
        XpAwarded("i", 0, "r", None)
    with pytest.raises(ValueError, match="amount"):
        XpRefunded("i", -1, "r")
    with pytest.raises(ValueError, match="version_number"):
        VersionApproved("i", 0, 1)
    with pytest.raises(ValueError, match="reason"):
        VersionRejected("i", 1, "")
    with pytest.raises(ValueError, match="entry_sequence"):
        ChangeAppliedNow(0)
    with pytest.raises(ValueError, match="campaign"):
        ModeSwitched(None, None, None)
    with pytest.raises(ValueError, match="xp"):
        VersionRegressed("i", 1, "refund")  # type: ignore[arg-type]
    assert VersionSubmitted("i", 1, 0).xp_cost == 0
    assert VersionSubmitted("i", 1, -3).xp_cost == -3  # a refunding edit


def test_acts_of():
    G = GmAct
    assert acts_of(VersionApproved("i", 1, 1)) == {G.APPROVE_VERSION}
    assert acts_of(VersionRejected("i", 1, "r")) == {G.REJECT_VERSION}
    assert acts_of(VersionRegressed("i", 1, XpOnRegression.REFUND)) == {G.REGRESS, G.REFUND_XP}
    assert acts_of(VersionRegressed("i", 1, XpOnRegression.FORFEIT)) == {G.REGRESS}
    assert acts_of(XpAwarded("i", 1, "r", None)) == {G.AWARD_XP}
    assert acts_of(XpRefunded("i", 1, "r")) == {G.REFUND_XP}
    assert acts_of(Rebased("i", 1, 2)) == {G.REBASE}
    assert acts_of(ModeSwitched(None, InheritanceMode.LIVE, None)) == {G.SWITCH_MODE}
    assert acts_of(ChangeAppliedNow(1)) == {G.APPLY_NOW}
    assert acts_of(VersionSubmitted("i", 1, 1)) == frozenset()
    assert acts_of(AiGmActApproved(1)) == frozenset()
    assert acts_of(AiGmActRefused(1, "r")) == frozenset()
    assert isinstance(acts_of(XpAwarded("i", 1, "r", None)), frozenset)


def test_every_regression_choice_has_an_acts_entry():
    """The XP choice's acts are an explicit table: a new XpOnRegression member without an entry
    fails at import, not by a default."""
    assert set(cl._REGRESSION_ACTS) == set(XpOnRegression)
    with pytest.raises(ValueError, match="XpOnRegression"):
        cl._check_regression_acts({XpOnRegression.REFUND: frozenset()})


def test_acts_of_refuses_an_unmapped_event():
    @dataclasses.dataclass(frozen=True)
    class Stray:
        pass
    with pytest.raises(ValueError, match="Stray"):
        acts_of(Stray())  # type: ignore[arg-type]


def test_needs_person():
    policy = frozenset({GmAct.APPROVE_VERSION})
    person = Author("sub-1", AuthorKind.PERSON)
    ai = Author("ai-1", AuthorKind.AI_GM)
    system = Author("sys", AuthorKind.SYSTEM)
    assert needs_person(ai, frozenset({GmAct.APPROVE_VERSION}), policy) is True
    assert needs_person(ai, frozenset({GmAct.AWARD_XP}), policy) is False
    assert needs_person(ai, frozenset(), policy) is False
    assert needs_person(person, frozenset({GmAct.APPROVE_VERSION}), policy) is False
    assert needs_person(system, frozenset({GmAct.APPROVE_VERSION}), policy) is False
    with pytest.raises(ValueError, match="id"):
        Author("", AuthorKind.PERSON)


def test_needs_person_refuses_a_single_act():
    ai = Author("ai-1", AuthorKind.AI_GM)
    with pytest.raises(ValueError, match="frozenset"):
        needs_person(ai, GmAct.REGRESS, frozenset({GmAct.REGRESS}))  # type: ignore[arg-type]


_POLICIES = [frozenset(c) for n in range(3)
             for c in itertools.combinations((GmAct.REGRESS, GmAct.REFUND_XP), n)]


@pytest.mark.parametrize("xp", list(XpOnRegression), ids=[x.value for x in XpOnRegression])
@pytest.mark.parametrize("policy", _POLICIES,
                         ids=lambda p: "+".join(sorted(a.value for a in p)) or "none")
@pytest.mark.parametrize("kind", list(AuthorKind), ids=[k.value for k in AuthorKind])
def test_a_regression_needs_a_person_when_any_of_its_acts_is_on_the_policy(xp, policy, kind):
    """A refunding regression is two GM acts (regress, refund XP): an AI GM's waits for a person
    when the policy names EITHER; a forfeiting one is only the regression."""
    event = VersionRegressed("i", 1, xp)
    acts = {GmAct.REGRESS} | ({GmAct.REFUND_XP} if xp is XpOnRegression.REFUND else set())
    expected = kind is AuthorKind.AI_GM and bool(acts & policy)
    assert needs_person(Author("x", kind), acts_of(event), policy) is expected


def test_coverage_check_refuses_an_event_without_a_timing_entry():
    class Fresh(cl.CampaignEvent):
        kind = "fresh_unmapped_for_test"
        format_version = 1
    try:
        with pytest.raises(ValueError, match="timing entry.*Fresh"):
            cl._check_covered(cl.EVENT_TYPES, {**cl._ACTS, Fresh: frozenset()}, cl._FOLLOWS_SETTING)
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
    (cl.Trigger.GM_DECIDED, Timing.AT_ONCE): True,
    (cl.Trigger.GM_DECIDED, Timing.IMMEDIATELY): True,
    (cl.Trigger.GM_DECIDED, Timing.NEXT_SESSION): False,
}


@pytest.mark.parametrize("trigger", list(cl.Trigger), ids=[t.value for t in cl.Trigger])
@pytest.mark.parametrize("timing", list(Timing), ids=[t.value for t in Timing])
@pytest.mark.parametrize("needs, approved", [(False, False), (True, False), (True, True)],
                         ids=["no person needed", "waiting for a person", "approved"])
def test_takes_effect_every_combination(trigger, timing, needs, approved):
    if trigger is cl.Trigger.PERSON_APPROVED and not approved:
        with pytest.raises(ValueError, match="PERSON_APPROVED"):
            cl.takes_effect(timing, needs_person=needs, approved=approved, undecided=False, trigger=trigger)
        return
    gate_open = not needs or approved
    assert cl.takes_effect(timing, needs_person=needs, approved=approved, undecided=False, trigger=trigger) is (
        gate_open and EXPECTED[(trigger, timing)])


@pytest.mark.parametrize("trigger", list(cl.Trigger), ids=[t.value for t in cl.Trigger])
def test_approved_without_needing_a_person_is_refused(trigger):
    with pytest.raises(ValueError, match="needs no person"):
        cl.takes_effect(Timing.AT_ONCE, needs_person=False, approved=True, undecided=False, trigger=trigger)


def test_takes_effect_refuses_what_is_not_its_vocabulary():
    with pytest.raises(ValueError, match="Timing"):
        cl.takes_effect("at_once", needs_person=False, approved=False,  # type: ignore[arg-type]
                        undecided=False, trigger=cl.Trigger.APPENDED)
    with pytest.raises(ValueError, match="Trigger"):
        cl.takes_effect(Timing.AT_ONCE, needs_person=False, approved=False,
                        undecided=False, trigger="appended")  # type: ignore[arg-type]


def test_the_effect_table_covers_every_trigger_and_timing():
    assert set(cl._TAKES_EFFECT) == set(EXPECTED)
    with pytest.raises(ValueError, match="takes_effect entry"):
        cl._check_effect_table({k: v for k, v in cl._TAKES_EFFECT.items()
                                if k != (cl.Trigger.APPLY_NOW, Timing.AT_ONCE)})


def test_takes_effect_is_exported():
    import kirby_campaign
    assert kirby_campaign.takes_effect is cl.takes_effect and kirby_campaign.Trigger is cl.Trigger
    assert {"takes_effect", "Trigger"} <= set(kirby_campaign.__all__)


# ---- ModeSwitched carries the pin it sets (plan 2a Task 12) -----------------

def test_mode_switched_carries_its_pin_on_the_wire():
    """A queued switch to PINNED is replayed from the log alone: the pin is in the entry."""
    event = ModeSwitched("inst-1", InheritanceMode.PINNED, 3)
    wire = to_wire(event)
    assert wire == {"instance_id": "inst-1", "to": "pinned", "pin": 3}
    assert from_wire("mode_switched", 1, wire) == event


def test_mode_switched_pin_is_required_as_a_field():
    with pytest.raises(TypeError):
        ModeSwitched("inst-1", InheritanceMode.LIVE)  # type: ignore[call-arg]


def test_mode_switched_to_pinned_needs_a_pin():
    from kirby_campaign.versions import PinRequired

    with pytest.raises(PinRequired, match="pin"):
        ModeSwitched("inst-1", InheritanceMode.PINNED, None)


@pytest.mark.parametrize("to", [InheritanceMode.LIVE, None])
def test_mode_switched_live_or_inherit_refuses_a_pin(to):
    from kirby_campaign.versions import PinRefused

    with pytest.raises(PinRefused, match="pin"):
        ModeSwitched("inst-1", to, 3)


@pytest.mark.parametrize("to", [InheritanceMode.LIVE, InheritanceMode.PINNED])
def test_the_campaigns_switch_has_no_pin(to):
    from kirby_campaign.versions import PinRefused

    with pytest.raises(PinRefused, match="campaign"):
        ModeSwitched(None, to, 3)


@pytest.mark.parametrize("pin", [0, -1, True, "3", 1.0])
def test_mode_switched_pin_is_a_positive_int(pin):
    with pytest.raises(ValueError, match="pin"):
        ModeSwitched("inst-1", InheritanceMode.PINNED, pin)


# ---- the XP consequence of a regression (spec 8.2, final review I-1) ------------------------

@pytest.mark.parametrize("xp, refunded, forfeited", [
    (XpOnRegression.REFUND, 20, 0),
    (XpOnRegression.FORFEIT, 0, 20),
])
def test_regression_xp_is_the_published_cost_less_the_republished(xp, refunded, forfeited):
    got = cl.regression_xp(xp=xp, published_cost=50, republished_cost=30)
    assert got == cl.RegressionXp(refunded=refunded, forfeited=forfeited)


@pytest.mark.parametrize("xp", list(XpOnRegression))
@pytest.mark.parametrize("published, republished", [(30, 30), (30, 50), (None, 10), (-5, 0)])
def test_regression_xp_only_when_the_difference_is_positive(xp, published, republished):
    got = cl.regression_xp(xp=xp, published_cost=published, republished_cost=republished)
    assert got == cl.RegressionXp(refunded=0, forfeited=0)


def test_regression_xp_with_nothing_published_and_a_sell_back():
    # nothing published reads as 0; republishing a sell-back (-10) gives 10 back
    got = cl.regression_xp(xp=XpOnRegression.REFUND, published_cost=None, republished_cost=-10)
    assert got == cl.RegressionXp(refunded=10, forfeited=0)


def test_every_regression_choice_has_a_consequence():
    for xp in XpOnRegression:
        got = cl.regression_xp(xp=xp, published_cost=2, republished_cost=1)
        assert got.refunded + got.forfeited == 1


@pytest.mark.parametrize("kw", [
    {"xp": "refund", "published_cost": 5, "republished_cost": 1},
    {"xp": XpOnRegression.REFUND, "published_cost": "5", "republished_cost": 1},
    {"xp": XpOnRegression.REFUND, "published_cost": 5, "republished_cost": 1.0},
])
def test_regression_xp_refuses_what_it_cannot_read(kw):
    with pytest.raises(ValueError, match="regression_xp"):
        cl.regression_xp(**kw)


# ---- 2b-1: the gated add and withdraw ---------------------------------------

def test_every_registered_kind_is_covered_including_the_new_ones():
    cl._check_covered(cl.EVENT_TYPES, cl._ACTS, cl._FOLLOWS_SETTING)
    assert {InstanceAdded, ChangeWithdrawn} <= set(cl.EVENT_TYPES)
    assert {InstanceAdded, ChangeWithdrawn} <= set(cl._ACTS) & set(cl._FOLLOWS_SETTING)


def test_adding_an_instance_is_the_add_instance_act_and_withdrawing_is_no_act():
    assert acts_of(InstanceAdded("i", "b", None, 0, 0)) == {GmAct.ADD_INSTANCE}
    assert acts_of(ChangeWithdrawn(1, "r")) == frozenset()


def test_adding_a_team_is_the_add_team_act_and_applies_at_once():
    assert acts_of(TeamAdded("t", "d")) == {GmAct.ADD_TEAM}
    assert GmAct.ADD_TEAM.value == "add_team"
    assert TeamAdded in cl.EVENT_TYPES
    assert cl._FOLLOWS_SETTING[TeamAdded] is False


def test_an_ai_gms_team_add_waits_for_a_person_when_the_policy_names_add_team():
    acts = acts_of(TeamAdded("t", "d"))
    ai = Author("x", AuthorKind.AI_GM)
    assert needs_person(ai, acts, frozenset({GmAct.ADD_TEAM})) is True
    assert needs_person(ai, acts, frozenset({GmAct.ADD_INSTANCE})) is False


@pytest.mark.parametrize("make", [lambda: TeamAdded("", "d"), lambda: TeamAdded("t", " ")])
def test_team_added_refuses_blank_ids(make):
    with pytest.raises(ValueError):
        make()


@pytest.mark.parametrize("kind,expected", [(AuthorKind.AI_GM, True), (AuthorKind.PERSON, False),
                                           (AuthorKind.SYSTEM, False)])
def test_an_ai_gms_add_waits_for_a_person_when_the_policy_names_add_instance(kind, expected):
    acts = acts_of(InstanceAdded("i", "b", None, 0, 0))
    assert needs_person(Author("x", kind), acts, frozenset({GmAct.ADD_INSTANCE})) is expected
    assert needs_person(Author("x", kind), acts, frozenset({GmAct.AWARD_XP})) is False


@pytest.mark.parametrize("make", [lambda: InstanceAdded("", "b", None, 0, 0),
                                  lambda: InstanceAdded("i", " ", None, 0, 0),
                                  lambda: InstanceAdded("i", "b", None, True, 0),
                                  lambda: InstanceAdded("i", "b", None, None, 0),
                                  lambda: InstanceAdded("i", "b", 0, 0, 0),
                                  lambda: InstanceAdded("i", "b", True, 0, 0),
                                  lambda: ChangeWithdrawn(0, "r"), lambda: ChangeWithdrawn(1, "")])
def test_the_new_events_refuse_blank_or_nonpositive_fields(make):
    with pytest.raises(ValueError):
        make()


PERSON = Author("peter", AuthorKind.PERSON)


def test_the_author_may_withdraw_their_own_pending_entry():
    may_withdraw(entry_author=PERSON, withdrawer=Author("peter", AuthorKind.PERSON),
                 entry_pending=True)


@pytest.mark.parametrize("entry_author,withdrawer,pending,match", [
    (PERSON, PERSON, False, "not pending"),
    (Author("gm-bot", AuthorKind.AI_GM), Author("gm-bot", AuthorKind.AI_GM), True, "not a person"),
    (Author("sys", AuthorKind.SYSTEM), Author("sys", AuthorKind.SYSTEM), True, "not a person"),
    (PERSON, Author("someone", AuthorKind.PERSON), True, "only the person who wrote"),
    (PERSON, Author("peter", AuthorKind.AI_GM), True, "cannot withdraw"),
])
def test_may_withdraw_refuses(entry_author, withdrawer, pending, match):
    with pytest.raises(NotWithdrawable, match=match) as e:
        may_withdraw(entry_author=entry_author, withdrawer=withdrawer, entry_pending=pending)
    assert e.value.reason


def test_may_withdraw_requires_real_arguments():
    with pytest.raises(ValueError):
        may_withdraw(entry_author="peter", withdrawer=PERSON, entry_pending=True)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        may_withdraw(entry_author=PERSON, withdrawer=PERSON, entry_pending="yes")  # type: ignore[arg-type]


# ---- 2b-2: rename, archive, bible, membership, settings --------------------

def test_new_gm_acts_exist():
    for name in ("RENAME_CAMPAIGN", "ARCHIVE_CAMPAIGN", "WRITE_BIBLE", "ADD_MEMBER",
                 "REMOVE_MEMBER"):
        assert GmAct[name].value == name.lower()


def test_new_events_record_their_acts_and_settings_record_none():
    assert acts_of(CampaignRenamed("n")) == {GmAct.RENAME_CAMPAIGN}
    assert acts_of(CampaignArchived()) == {GmAct.ARCHIVE_CAMPAIGN}
    assert acts_of(CampaignRestored()) == frozenset()  # a person's, never a gated GM act
    assert acts_of(BibleWritten({BibleField.TONE: "x"})) == {GmAct.WRITE_BIBLE}
    assert acts_of(MemberAdded("s", CampaignRole.GM)) == {GmAct.ADD_MEMBER}
    assert acts_of(MemberRemoved("s")) == {GmAct.REMOVE_MEMBER}
    assert acts_of(AppliesAtSet(AppliesAt.NEXT_SESSION)) == frozenset()
    assert acts_of(AiGmApprovalsSet(frozenset({GmAct.AWARD_XP}))) == frozenset()


def test_gated_acts_need_a_person_when_an_ai_gm_does_them():
    ai = Author("ai-1", AuthorKind.AI_GM)
    for act in (GmAct.RENAME_CAMPAIGN, GmAct.ARCHIVE_CAMPAIGN, GmAct.WRITE_BIBLE,
                GmAct.ADD_MEMBER, GmAct.REMOVE_MEMBER):
        assert needs_person(ai, frozenset({act}), frozenset({act})) is True


def test_wire_of_new_events_uses_values():
    assert to_wire(MemberAdded("s", CampaignRole.SPECTATOR)) == {
        "holder_sub": "s", "role": "spectator"}
    assert to_wire(AppliesAtSet(AppliesAt.IMMEDIATELY)) == {"applies_at": "immediately"}
    assert to_wire(AiGmApprovalsSet(frozenset({GmAct.WRITE_BIBLE, GmAct.AWARD_XP}))) == {
        "acts": ["award_xp", "write_bible"]}


def test_ai_gm_approvals_wire_refuses_an_unknown_act():
    with pytest.raises(ValueError, match="no_such_act"):
        from_wire("ai_gm_approvals_set", 1, {"acts": ["no_such_act"]})


@pytest.mark.parametrize("bad", ["", "  "])
def test_new_events_refuse_blank_text(bad):
    with pytest.raises(ValueError, match="name"):
        CampaignRenamed(bad)
    with pytest.raises(ValueError, match="holder_sub"):
        MemberAdded(bad, CampaignRole.GM)
    with pytest.raises(ValueError, match="holder_sub"):
        MemberRemoved(bad)


def test_new_events_refuse_the_wrong_type():
    with pytest.raises(ValueError, match="role"):
        MemberAdded("s", "player")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="applies_at"):
        AppliesAtSet("immediately")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="acts"):
        AiGmApprovalsSet({GmAct.AWARD_XP})  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="acts"):
        AiGmApprovalsSet(frozenset({"award_xp"}))  # type: ignore[arg-type]


def test_settings_are_a_persons():
    may_change_settings(AuthorKind.PERSON)
    for kind in (AuthorKind.AI_GM, AuthorKind.SYSTEM):
        with pytest.raises(SettingsArePersons, match=kind.value):
            may_change_settings(kind)
    with pytest.raises(ValueError, match="AuthorKind"):
        may_change_settings("person")  # type: ignore[arg-type]


def test_restoring_a_campaign_is_a_persons():
    may_restore_campaign(AuthorKind.PERSON)
    for kind in (AuthorKind.AI_GM, AuthorKind.SYSTEM):
        with pytest.raises(RestoreIsPersons, match=kind.value):
            may_restore_campaign(kind)
    with pytest.raises(ValueError, match="AuthorKind"):
        may_restore_campaign("person")  # type: ignore[arg-type]


def test_campaign_restored_is_on_the_wire_with_no_fields():
    assert to_wire(CampaignRestored()) == {}
    assert from_wire("campaign_restored", 1, {}) == CampaignRestored()


def test_bible_written_carries_its_changes_on_the_wire():
    event = BibleWritten({BibleField.TONE: "grim", BibleField.TONAL_TOUCHSTONES: ["a"]})
    wire = to_wire(event)
    assert wire == {"changes": {"tone": "grim", "tonal_touchstones": ["a"]}}
    assert from_wire("bible_written", 2, json.loads(json.dumps(wire))) == event


def test_bible_written_is_format_2():
    assert BibleWritten.format_version == 2


def test_bible_written_format_1_is_not_read():
    """Day 0: no reader is kept for format 1, whose vocabulary had source_documents and an untyped
    house_rules. The log is append-only, so the service migration refuses a stored version-1
    entry."""
    with pytest.raises(ValueError, match="bible_written.*format_version 1"):
        from_wire("bible_written", 1, {"changes": {"tone": "grim"}})


def test_house_rules_travel_as_house_rules_to_wire():
    event = BibleWritten({BibleField.HOUSE_RULES: RULES})
    wire = to_wire(event)
    assert wire == {"changes": {"house_rules": RULES.to_wire()}}
    back = from_wire("bible_written", 2, json.loads(json.dumps(wire)))
    assert back == event
    assert isinstance(back.changes[BibleField.HOUSE_RULES], HouseRules)  # type: ignore[attr-defined]


@pytest.mark.parametrize("bad", [None, {"max_ap": 50}, RULES.to_wire()], ids=repr)
def test_house_rules_are_a_house_rules_value(bad):
    """Cleared house rules are a HouseRules with every rule unstated, never None: one way to say
    it, and the same state as NULL columns with no prohibition rows."""
    with pytest.raises(ValueError, match="HouseRules"):
        BibleWritten({BibleField.HOUSE_RULES: bad})


def test_house_rules_on_the_wire_are_read_strictly():
    wire = RULES.to_wire()
    wire["build_total"] = True
    with pytest.raises(ValueError, match="build_total"):
        from_wire("bible_written", 2, {"changes": {"house_rules": wire}})


def test_bible_fields_are_the_bibles_writable_fields():
    """D4: source_documents is gone."""
    assert {f.value for f in BibleField} == {
        "tone", "era", "setting_summary", "house_rules", "style_examples", "forbidden_topics",
        "tonal_touchstones", "source_codex_book_ids"}


def test_bible_written_refuses_nothing_and_a_bare_string_key():
    with pytest.raises(ValueError, match="changes"):
        BibleWritten({})
    with pytest.raises(ValueError, match="BibleField"):
        BibleWritten({"tone": "grim"})  # type: ignore[dict-item]
    with pytest.raises(ValueError, match="changes"):
        BibleWritten([("tone", "x")])  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="JSON"):
        BibleWritten({BibleField.TONE: object()})


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf"),
                                 [1.0, float("nan")], {"max_ap": float("inf")}], ids=repr)
def test_bible_written_refuses_a_non_finite_number(bad):
    # JSON has no NaN or infinity; one reaching JSONB is a database error
    with pytest.raises(ValueError, match="JSON"):
        BibleWritten({BibleField.STYLE_EXAMPLES: bad})


def test_bible_written_keeps_a_finite_float():
    assert BibleWritten({BibleField.STYLE_EXAMPLES: {"ratio": 0.5}}).changes[
        BibleField.STYLE_EXAMPLES] == {"ratio": 0.5}


def test_bible_written_wire_refuses_an_unknown_field():
    with pytest.raises(ValueError, match="mood"):
        from_wire("bible_written", 2, {"changes": {"mood": "x"}})
    with pytest.raises(ValueError, match="source_documents"):
        from_wire("bible_written", 2, {"changes": {"source_documents": []}})
    with pytest.raises(ValueError, match="changes"):
        from_wire("bible_written", 2, {"changes": ["tone"]})


@pytest.mark.parametrize("bad", ["award_xp", {"award_xp": 1}, None])
def test_ai_gm_approvals_wire_refuses_a_payload_that_is_not_a_list(bad):
    with pytest.raises(ValueError, match="acts"):
        from_wire("ai_gm_approvals_set", 1, {"acts": bad})


# ---- 2b-4: a draft re-aimed at the base it reads now ---------------------------

def test_a_draft_rebased_is_a_record_and_no_gm_act():
    """Re-aiming a draft repeats its submission over another base version: like
    ``VersionSubmitted`` it is a record (AT_ONCE) and no GM act, so an AI GM's re-aim is never
    gated (plan 2b-4 Task 10)."""
    event = DraftRebased("i", 2, 3, 4, 40)
    assert DraftRebased in cl.EVENT_TYPES and DraftRebased.kind == "draft_rebased"
    assert acts_of(event) == frozenset()
    assert cl._FOLLOWS_SETTING[DraftRebased] is False
    assert needs_person(Author("x", AuthorKind.AI_GM), acts_of(event),
                        frozenset(GmAct)) is False


@pytest.mark.parametrize("make", [
    lambda: DraftRebased("", 1, 1, 2, 0),
    lambda: DraftRebased("i", 0, 1, 2, 0),
    lambda: DraftRebased("i", 1, 0, 2, 0),
    lambda: DraftRebased("i", 1, 1, 0, 0),
    lambda: DraftRebased("i", 1, 2, 2, 0),
    lambda: DraftRebased("i", 1, 1, 2, True),
    lambda: DraftRebased("i", 1, 1, 2, 1.5),
])
def test_draft_rebased_refuses_what_it_cannot_record(make):
    with pytest.raises(ValueError, match="DraftRebased"):
        make()


# ---- plan 3 (fights) Task 8: the campaign's fight terms --------------------

def test_the_fight_terms_are_a_gm_act_of_their_own():
    assert GmAct.SET_FIGHT_TERMS.value == "set_fight_terms"
    assert acts_of(FightTermsSet(GearEconomy.POINTS, Doubling.EVERYTHING)) == {
        GmAct.SET_FIGHT_TERMS}
    ai = Author("ai-1", AuthorKind.AI_GM)
    assert needs_person(ai, frozenset({GmAct.SET_FIGHT_TERMS}),
                        frozenset({GmAct.SET_FIGHT_TERMS})) is True


def test_the_fight_terms_take_effect_at_once_whatever_the_setting():
    """A fight pins its terms when it is created, so a change never reaches a fight already
    running; like a bible write (house rules), it is not held for the next session."""
    event = FightTermsSet(GearEconomy.MONEY, Doubling.NOTHING)
    for setting in AppliesAt:
        assert when_it_applies(event, setting) is Timing.AT_ONCE


def test_the_fight_terms_travel_as_the_engines_values():
    assert to_wire(FightTermsSet(GearEconomy.MONEY, Doubling.STRENGTH)) == {
        "gear_economy": "money", "doubling": "strength"}
    assert from_wire("fight_terms_set", 1, {"gear_economy": "points", "doubling": "everything"}
                     ) == FightTermsSet(GearEconomy.POINTS, Doubling.EVERYTHING)
    with pytest.raises(ValueError, match="barter"):
        from_wire("fight_terms_set", 1, {"gear_economy": "barter", "doubling": "nothing"})


def test_the_fight_terms_refuse_bare_strings():
    with pytest.raises(ValueError, match="gear_economy"):
        FightTermsSet("points", Doubling.NOTHING)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="doubling"):
        FightTermsSet(GearEconomy.POINTS, "nothing")  # type: ignore[arg-type]


# ---- plan 3b Task 5b, item 17: a money campaign's gear list -----------------

def test_the_gear_list_is_the_fight_terms_act():
    """The economy and its list are one thing, the campaign's gear (modern-arsenal spec, step
    2b): a policy that holds an AI GM's change of the economy for a person holds its list too."""
    assert acts_of(GearListSet((ARSENAL_ITEM,))) == {GmAct.SET_FIGHT_TERMS}
    ai = Author("ai-1", AuthorKind.AI_GM)
    assert needs_person(ai, frozenset({GmAct.SET_FIGHT_TERMS}),
                        acts_of(GearListSet(()))) is True


def test_the_gear_list_takes_effect_at_once_whatever_the_setting():
    for setting in AppliesAt:
        assert when_it_applies(GearListSet((GM_ITEM,)), setting) is Timing.AT_ONCE


def test_the_gear_list_travels_whole_as_json():
    event = GearListSet((ARSENAL_ITEM, GM_ITEM))
    wire = to_wire(event)
    assert wire == {"items": [ARSENAL_ITEM, GM_ITEM]}
    assert json.loads(json.dumps(wire)) == wire
    assert from_wire("gear_list_set", 1, json.loads(json.dumps(wire))) == event
    assert from_wire("gear_list_set", 1, {"items": []}) == GearListSet(())
    with pytest.raises(ValueError, match="items must be a list"):
        from_wire("gear_list_set", 1, {"items": {"shape": "arsenal"}})


@pytest.mark.parametrize("items", [
    [ARSENAL_ITEM],                       # a list, not a tuple
    ("glock-17",),                        # an item that is not an object
    ({"shape": "arsenal", 3: "x"},),      # a key that is not text
    ({"shape": "arsenal", "item_id": float("nan")},),  # not a JSON value
])
def test_the_gear_list_refuses_what_is_not_a_tuple_of_json_objects(items):
    with pytest.raises(ValueError, match="GearListSet"):
        GearListSet(items)  # type: ignore[arg-type]


# ---- player AI proxy, Task 1: the GM's setting ------------------------------

def test_proxy_setting_set_round_trips():
    for event in (ProxySettingSet(True, "proxy-seat-1"), ProxySettingSet(False, None)):
        wire = json.loads(json.dumps(to_wire(event)))
        assert from_wire("proxy_setting_set", 1, wire) == event
    assert to_wire(ProxySettingSet(True, "s")) == {"enabled": True, "seat": "s"}
    assert to_wire(ProxySettingSet(False, None)) == {"enabled": False, "seat": None}


def test_proxy_setting_is_a_gm_act_at_once():
    assert GmAct.SET_PROXY.value == "set_proxy"
    assert acts_of(ProxySettingSet(True, "s")) == {GmAct.SET_PROXY}
    ai = Author("ai-1", AuthorKind.AI_GM)
    assert needs_person(ai, frozenset({GmAct.SET_PROXY}), acts_of(ProxySettingSet(False, None)))
    for setting in AppliesAt:
        assert when_it_applies(ProxySettingSet(True, "s"), setting) is Timing.AT_ONCE


@pytest.mark.parametrize("seat", [None, "", "   "])
def test_proxy_setting_enabled_needs_seat(seat):
    with pytest.raises(ValueError, match="ProxySettingSet"):
        ProxySettingSet(True, seat)


def test_proxy_setting_disabled_has_no_seat():
    with pytest.raises(ValueError, match="ProxySettingSet"):
        ProxySettingSet(False, "proxy-seat-1")


def test_proxy_setting_refuses_a_non_bool():
    with pytest.raises(ValueError, match="enabled"):
        ProxySettingSet(1, "s")  # type: ignore[arg-type]


# ---- the experience a character brings waits for the GM (Peter, 2026-12-26) --------------------

@pytest.mark.parametrize("claimed, credited", [
    (12, -1), (12, 13), (12, True), (12, "5"),  # none, some or all of what is claimed
    (0, 1), (-4, -4), (-4, 1),                  # nothing claimed, nothing to credit
    (0, None), (-4, None)])                     # and nothing for a GM to decide
def test_an_add_credits_none_some_or_all_of_the_claim(claimed, credited):
    with pytest.raises(ValueError, match="credited_xp"):
        InstanceAdded("i", "b", None, claimed, credited)


def test_only_an_add_whose_credit_is_unstated_is_undecided():
    assert cl.is_undecided(InstanceAdded("i", "b", None, 12, None)) is True
    for event in (InstanceAdded("i", "b", None, 12, 0), InstanceAdded("i", "b", None, 0, 0),
                  InstanceAddedV1("i", "b", None, 12), InstanceAdmitted(1, 5),
                  ChangeWithdrawn(1, "r")):
        assert cl.is_undecided(event) is False


def test_crediting_experience_is_an_award_as_well_as_an_add():
    """An AI GM that may not award XP on its own may not credit any on its own either."""
    both = {GmAct.ADD_INSTANCE, GmAct.AWARD_XP}
    assert acts_of(InstanceAdded("i", "b", None, 12, 5)) == both
    assert acts_of(InstanceAdded("i", "b", None, 12, 0)) == {GmAct.ADD_INSTANCE}
    assert acts_of(InstanceAdded("i", "b", None, 12, None)) == {GmAct.ADD_INSTANCE}
    assert acts_of(InstanceAdmitted(1, 5)) == both
    assert acts_of(InstanceAdmitted(1, 0)) == {GmAct.ADD_INSTANCE}
    assert acts_of(InstanceTurnedAway(1, "no")) == {GmAct.ADD_INSTANCE}


@pytest.mark.parametrize("make", [lambda: InstanceAdmitted(0, 5), lambda: InstanceAdmitted(1, -1),
                                  lambda: InstanceAdmitted(1, None),
                                  lambda: InstanceAdmitted(1, True),
                                  lambda: InstanceTurnedAway(0, "r"),
                                  lambda: InstanceTurnedAway(1, " ")])
def test_a_decision_names_its_entry_and_says_what(make):
    with pytest.raises(ValueError):
        make()


@pytest.mark.parametrize("trigger", [t for t in cl.Trigger
                                     if t not in (cl.Trigger.PERSON_APPROVED,
                                                  cl.Trigger.GM_DECIDED)],
                         ids=lambda t: t.value)
@pytest.mark.parametrize("timing", list(Timing), ids=[t.value for t in Timing])
def test_nothing_but_the_decision_makes_an_undecided_entry_take_effect(trigger, timing):
    assert cl.takes_effect(timing, needs_person=False, approved=False, undecided=True,
                           trigger=trigger) is False


def test_a_decision_on_an_entry_still_undecided_is_a_contradiction():
    with pytest.raises(ValueError, match="GM_DECIDED"):
        cl.takes_effect(Timing.AT_ONCE, needs_person=False, approved=False, undecided=True,
                        trigger=cl.Trigger.GM_DECIDED)
    with pytest.raises(ValueError, match="undecided"):
        cl.takes_effect(Timing.AT_ONCE, needs_person=False, approved=False,
                        undecided=None, trigger=cl.Trigger.APPENDED)  # type: ignore[arg-type]
