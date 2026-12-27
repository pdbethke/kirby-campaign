"""The pending-change table, the submit permission and the pinnable check (plan 2b-1, R5-R7)."""
from __future__ import annotations

import itertools

import pytest

from kirby_campaign import (
    INSTANCE_CHANGES,
    VERSION_CHANGES,
    Blocker,
    CampaignRole,
    InheritanceMode,
    InstancePin,
    InstancesUnpinned,
    PendingEntry,
    blocking_campaign_switch,
    blocking_entry,
    check_campaign_pinnable,
    may_approve,
    may_read_version,
    may_rebase_draft,
    may_reject,
    may_submit,
    what_unblocks,
)
from kirby_campaign import campaign_log as cl

KINDS = [t.kind for t in cl.EVENT_TYPES]
NOT_CHANGES = [k for k in KINDS if k not in INSTANCE_CHANGES]


def entry(seq, kind, instance_id, waiting=False, undecided=False):
    return PendingEntry(seq, kind, instance_id, waiting, undecided)


def test_instance_changes_are_the_version_changes_plus_mode_rebase_and_add():
    assert VERSION_CHANGES == {"version_approved", "version_rejected", "version_regressed"}
    assert INSTANCE_CHANGES == VERSION_CHANGES | {"mode_switched", "rebased", "instance_added"}


def test_a_waiting_add_blocks_a_switch_of_the_campaigns_mode():
    """An add waiting for a person names an instance whose mode and pin the switch would change
    under it (its pin is in its entry): the switch waits until a person approves or refuses it."""
    e = entry(3, "instance_added", "i1", waiting=True)
    assert blocking_campaign_switch([e]) == Blocker(e, "instance_change_pending")
    assert what_unblocks(e) == "a person approves or refuses it first"


def test_pending_entry_refuses_bad_values():
    for bad in (lambda: PendingEntry(0, "k", None, False, False), lambda: PendingEntry(1, "", None, False, False),
                lambda: PendingEntry(1, "k", " ", False, False), lambda: PendingEntry(1, "k", None, 1, False),
                lambda: PendingEntry(1, "k", None, False, None)):
        with pytest.raises(ValueError):
            bad()


# every (pending kind, this instance or another, campaign switch) combination
# only a ModeSwitched can be a campaign switch
_COMBOS = [(k, m, s) for k, m, s in itertools.product(KINDS, [True, False], [True, False])
           if not s or k == "mode_switched"]


@pytest.mark.parametrize("kind,mine,is_switch", _COMBOS)
def test_blocking_entry_table(kind, mine, is_switch):
    inst = None if is_switch else ("i1" if mine else "i2")
    e = entry(5, kind, inst)
    got = blocking_entry([e], instance_id="i1")
    if is_switch:
        assert got == Blocker(e, "mode_change_pending")
    elif mine and kind in INSTANCE_CHANGES:
        assert got == Blocker(e, "version_change_pending")
    else:
        assert got is None


def test_a_campaign_switch_wins_over_an_instance_change_whatever_the_order():
    change = entry(1, "version_approved", "i1")
    switch = entry(2, "mode_switched", None)
    assert blocking_entry([change, switch], instance_id="i1").code == "mode_change_pending"
    assert blocking_entry([switch, change], instance_id="i1").entry is switch


def test_nothing_pending_blocks_nothing():
    assert blocking_entry([], instance_id="i1") is None
    assert blocking_campaign_switch([]) is None


@pytest.mark.parametrize("kind,instance_id", list(itertools.product(KINDS, [None, "i1"])))
def test_blocking_campaign_switch_table(kind, instance_id):
    e = entry(3, kind, instance_id)
    got = blocking_campaign_switch([e])
    if kind == "mode_switched" and instance_id is None:
        assert got == Blocker(e, "mode_change_pending")
    elif kind in INSTANCE_CHANGES:
        assert got == Blocker(e, "instance_change_pending")
    else:
        assert got is None


def test_blocking_campaign_switch_reports_the_first_waiting_in_order():
    a, b = entry(1, "rebased", "i1"), entry(2, "mode_switched", None)
    assert blocking_campaign_switch([a, b]) == Blocker(a, "instance_change_pending")
    assert blocking_campaign_switch([b, a]) == Blocker(b, "mode_change_pending")


def test_what_unblocks_words():
    assert what_unblocks(entry(1, "rebased", "i", waiting=True)) == \
        "a person approves or refuses it first"
    assert what_unblocks(entry(1, "rebased", "i")) == "apply it now first"
    assert what_unblocks(entry(1, "instance_added", "i", undecided=True)) == \
        "a GM admits the character or turns it away first"


@pytest.mark.parametrize("is_gm,role,actor,owner,expected", [
    (True, CampaignRole.GM, "a", "b", True),
    (True, None, "a", "b", True),
    (False, CampaignRole.PLAYER, "a", "a", True),
    (False, CampaignRole.PLAYER, "a", "b", False),
    (False, CampaignRole.SPECTATOR, "a", "a", False),
    (False, CampaignRole.GM, "a", "a", False),
    (False, None, "a", "a", False),
])
def test_may_submit(is_gm, role, actor, owner, expected):
    assert may_submit(is_gm=is_gm, member_role=role, actor_sub=actor, owner_sub=owner) is expected


@pytest.mark.parametrize("is_gm, role, expected", [
    (True, None, True), (True, CampaignRole.GM, True),
    (False, CampaignRole.PLAYER, False), (False, CampaignRole.SPECTATOR, False),
    (False, None, False),
])
def test_may_submit_a_character_owned_outside_the_org(is_gm, role, expected):
    """Plan 3b item 6: ``owner_sub`` None is the codex withholding the owner from a grantee
    ("owned outside your org"): a GM may submit, a player is never its owner."""
    assert may_submit(is_gm=is_gm, member_role=role, actor_sub="a", owner_sub=None) is expected


def test_may_submit_refuses_bad_input():
    with pytest.raises(ValueError):
        may_submit(is_gm=False, member_role="player", actor_sub="a", owner_sub="a")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        may_submit(is_gm=False, member_role=None, actor_sub="", owner_sub="a")
    with pytest.raises(ValueError):
        may_submit(is_gm=1, member_role=None, actor_sub="a", owner_sub="a")  # type: ignore[arg-type]
    for owner in ("", "  ", 7):
        with pytest.raises(ValueError):
            may_submit(is_gm=True, member_role=None, actor_sub="a", owner_sub=owner)  # type: ignore[arg-type]


def test_campaign_role_vocabulary():
    assert {r.name for r in CampaignRole} == {"GM", "PLAYER", "SPECTATOR"}


def test_pinnable_names_every_unpinned_inheriting_instance():
    with pytest.raises(InstancesUnpinned) as e:
        check_campaign_pinnable([
            InstancePin("a", None, None), InstancePin("b", None, 3),
            InstancePin("c", InheritanceMode.LIVE, None), InstancePin("d", None, None),
            InstancePin("e", InheritanceMode.PINNED, None)])
    assert e.value.ids == ("a", "d")
    assert "a, d" in str(e.value)


def test_pinnable_passes_when_every_inheriting_instance_is_pinned():
    check_campaign_pinnable([])
    check_campaign_pinnable([InstancePin("a", None, 1), InstancePin("b", InheritanceMode.LIVE, None)])


def test_instance_pin_refuses_bad_values():
    for bad in (lambda: InstancePin("", None, None), lambda: InstancePin("a", "live", None),
                lambda: InstancePin("a", None, 0)):
        with pytest.raises(ValueError):
            bad()


@pytest.mark.parametrize("is_gm,actor,submitter,expected", [
    (True, "gm-1", "player-1", True),
    (False, "player-2", "player-1", False),
    (True, "gm-1", "gm-1", False),
    (False, "player-1", "player-1", False),
])
def test_may_approve_refuses_the_submitter_and_a_non_gm(is_gm, actor, submitter, expected):
    assert may_approve(is_gm=is_gm, actor_sub=actor, submitted_by_sub=submitter) is expected


@pytest.mark.parametrize("kw", [
    {"is_gm": "yes", "actor_sub": "a", "submitted_by_sub": "b"},
    {"is_gm": True, "actor_sub": "", "submitted_by_sub": "b"},
    {"is_gm": True, "actor_sub": "a", "submitted_by_sub": " "},
])
def test_may_approve_refuses_what_it_cannot_read(kw):
    with pytest.raises(ValueError, match="may_approve"):
        may_approve(**kw)


@pytest.mark.parametrize("rule", [may_rebase_draft, may_read_version])
@pytest.mark.parametrize("is_gm,actor,submitter,expected", [
    (True, "gm-1", "player-1", True),
    (True, "gm-1", "gm-1", True),
    (False, "player-1", "player-1", True),
    (False, "player-2", "player-1", False),
])
def test_the_submitter_or_a_gm_may_rebase_or_read_a_version(rule, is_gm, actor, submitter,
                                                            expected):
    """Plan 2b-4 Task 10: a draft is re-aimed, and a version read, by whoever submitted it or a
    GM of the campaign; another player may do neither."""
    assert rule(is_gm=is_gm, actor_sub=actor, submitted_by_sub=submitter) is expected


@pytest.mark.parametrize("rule", [may_rebase_draft, may_read_version])
@pytest.mark.parametrize("kw", [
    {"is_gm": "yes", "actor_sub": "a", "submitted_by_sub": "b"},
    {"is_gm": True, "actor_sub": "", "submitted_by_sub": "b"},
    {"is_gm": True, "actor_sub": "a", "submitted_by_sub": " "},
])
def test_the_version_access_rules_refuse_what_they_cannot_read(rule, kw):
    with pytest.raises(ValueError, match=rule.__name__):
        rule(**kw)


@pytest.mark.parametrize("is_gm,actor,submitter,expected", [
    (True, "gm-1", "player-1", True),
    (False, "player-2", "player-1", False),
    (True, "gm-1", "gm-1", False),
    (False, "player-1", "player-1", False),
])
def test_may_reject_refuses_the_submitter_and_a_non_gm(is_gm, actor, submitter, expected):
    """kirby-api's approver rule guarded reject as well as approve: the submitter resolves
    neither, even holding GM (plan 2b-4 Task 10 fix round 1)."""
    assert may_reject(is_gm=is_gm, actor_sub=actor, submitted_by_sub=submitter) is expected


@pytest.mark.parametrize("kw", [
    {"is_gm": "yes", "actor_sub": "a", "submitted_by_sub": "b"},
    {"is_gm": True, "actor_sub": "", "submitted_by_sub": "b"},
    {"is_gm": True, "actor_sub": "a", "submitted_by_sub": " "},
])
def test_may_reject_refuses_what_it_cannot_read(kw):
    with pytest.raises(ValueError, match="may_reject"):
        may_reject(**kw)
