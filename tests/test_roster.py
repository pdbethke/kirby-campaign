"""The campaign roster's rules (plan 2b-1 Task 7; CHR §7.6 R7): who may add a character to a
campaign, and the roster status vocabulary."""
from __future__ import annotations

import pytest

from kirby_campaign import (
    CampaignRole,
    NotRosterable,
    RosterRefusal,
    RosterStatus,
    check_add_pin,
    check_may_add,
    check_rosterable,
    may_submit_version,
)
from kirby_campaign.versions import InheritanceMode, PinRefused, PinRequired


def test_roster_status_vocabulary():
    assert [s.value for s in RosterStatus] == ["active", "benched", "retired", "dead"]


def test_roster_refusal_vocabulary():
    assert {r.name for r in RosterRefusal} == {"NOT_A_PLAYER", "NOT_THE_OWNER",
                                              "ALREADY_IN_CAMPAIGN"}


def _check(**over):
    args = {"base_owner_sub": "peter", "actor_sub": "peter", "is_gm": False,
            "member_role": CampaignRole.PLAYER, "already_in_campaign": False}
    args.update(over)
    check_rosterable(**args)


def test_a_player_rosters_their_own_base():
    _check()


def test_a_gm_adds_any_base_the_org_sees():
    _check(actor_sub="gm", is_gm=True, member_role=None)
    _check(actor_sub="gm", is_gm=True, member_role=CampaignRole.GM)


@pytest.mark.parametrize("over,reason", [
    ({"actor_sub": "someone", "member_role": CampaignRole.PLAYER}, RosterRefusal.NOT_THE_OWNER),
    ({"member_role": None}, RosterRefusal.NOT_A_PLAYER),
    ({"member_role": CampaignRole.SPECTATOR}, RosterRefusal.NOT_A_PLAYER),
    ({"already_in_campaign": True}, RosterRefusal.ALREADY_IN_CAMPAIGN),
    ({"already_in_campaign": True, "is_gm": True}, RosterRefusal.ALREADY_IN_CAMPAIGN),
])
def test_refusals_name_their_reason(over, reason):
    with pytest.raises(NotRosterable) as refused:
        _check(**over)
    assert refused.value.reason is reason
    assert str(refused.value)


def test_who_may_is_asked_before_the_duplicate():
    """Someone who may not roster learns nothing about what the campaign already holds."""
    with pytest.raises(NotRosterable) as refused:
        _check(member_role=None, already_in_campaign=True)
    assert refused.value.reason is RosterRefusal.NOT_A_PLAYER


def test_a_base_owned_outside_the_org_is_rosterable_by_a_gm_only():
    """Plan 3b item 6: the codex withholds a granted base's owner from a grantee (``owner_sub``
    None, "owned outside your org"). A GM adds it; a player is never its owner, so a player is
    refused ``NOT_THE_OWNER``, whatever their own sub is."""
    _check(base_owner_sub=None, actor_sub="gm", is_gm=True, member_role=None)
    with pytest.raises(NotRosterable) as refused:
        _check(base_owner_sub=None)
    assert refused.value.reason is RosterRefusal.NOT_THE_OWNER


def test_a_withheld_owner_still_asks_who_may_and_the_duplicate():
    with pytest.raises(NotRosterable) as refused:
        _check(base_owner_sub=None, member_role=CampaignRole.SPECTATOR)
    assert refused.value.reason is RosterRefusal.NOT_A_PLAYER
    with pytest.raises(NotRosterable) as refused:
        _check(base_owner_sub=None, actor_sub="gm", is_gm=True, already_in_campaign=True)
    assert refused.value.reason is RosterRefusal.ALREADY_IN_CAMPAIGN


@pytest.mark.parametrize("over", [
    {"is_gm": 1}, {"member_role": "player"}, {"actor_sub": ""}, {"base_owner_sub": " "},
    {"base_owner_sub": ""}, {"base_owner_sub": 7}, {"actor_sub": None},
    {"already_in_campaign": None},
])
def test_bad_input_is_a_value_error_not_a_refusal(over):
    with pytest.raises(ValueError) as raised:
        _check(**over)
    assert not isinstance(raised.value, NotRosterable)


def test_an_add_in_a_pinned_campaign_states_its_pin_and_a_live_one_none():
    check_add_pin(InheritanceMode.PINNED, 2)
    check_add_pin(InheritanceMode.LIVE, None)
    with pytest.raises(PinRequired, match="PINNED"):
        check_add_pin(InheritanceMode.PINNED, None)
    with pytest.raises(PinRefused, match="LIVE"):
        check_add_pin(InheritanceMode.LIVE, 1)
    with pytest.raises(ValueError):
        check_add_pin(InheritanceMode.PINNED, 0)
    with pytest.raises(ValueError):
        check_add_pin(None, None)  # type: ignore[arg-type]


def test_who_may_add_at_all_is_asked_on_its_own():
    """A caller who is neither a GM nor an active player is refused before anything about the base
    is read."""
    check_may_add(is_gm=True, member_role=None)
    check_may_add(is_gm=False, member_role=CampaignRole.PLAYER)
    for role in (None, CampaignRole.SPECTATOR):
        with pytest.raises(NotRosterable) as refused:
            check_may_add(is_gm=False, member_role=role)
        assert refused.value.reason is RosterRefusal.NOT_A_PLAYER
    with pytest.raises(ValueError):
        check_may_add(is_gm=1, member_role=None)  # type: ignore[arg-type]


@pytest.mark.parametrize("status,expected", [
    (RosterStatus.ACTIVE, True),
    (RosterStatus.BENCHED, False),
    (RosterStatus.RETIRED, False),
    (RosterStatus.DEAD, False),
])
def test_only_an_active_character_takes_a_new_version(status, expected):
    """Plan 2b-4 Task 10, ported from kirby-api's proposals (``roster_status != "active"`` was
    refused, "revive it first"): a benched, retired or dead character takes no build change."""
    assert may_submit_version(status=status) is expected


@pytest.mark.parametrize("bad", ["active", None, 1])
def test_may_submit_version_takes_only_a_roster_status(bad):
    with pytest.raises(ValueError, match="may_submit_version"):
        may_submit_version(status=bad)
