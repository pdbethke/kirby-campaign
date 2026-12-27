"""The XP ledger's rules (plan 2b-1 Task 8; CHR 7.5, restated over 2a P7's numbers).

Ported from kirby-api's ``tests/characters/test_xp_service.py`` (``test_clawback_guards``,
``test_seed_roster_baseline``'s kind) and ``test_xp_api.py`` (``test_bulk_award_skips_dead``).
"""
from __future__ import annotations

import pytest

from kirby_campaign import RosterStatus
from kirby_campaign.campaign_log import XpAwarded, from_wire, to_wire
from kirby_campaign.xp_ledger import (
    CreditRefusal,
    CreditRefused,
    XpBelowSpent,
    XpBelowZero,
    XpKind,
    bulk_targets,
    check_award,
    check_credit,
    credit_on_add,
    kind_of,
)


def test_the_vocabulary():
    assert [k.value for k in XpKind] == ["award", "adjustment", "roster_baseline"]


@pytest.mark.parametrize("amount, baseline, kind", [
    (5, False, XpKind.AWARD),
    (-5, False, XpKind.ADJUSTMENT),
    (1, False, XpKind.AWARD),
    (25, True, XpKind.ROSTER_BASELINE),
    (-3, True, XpKind.ROSTER_BASELINE),
])
def test_kind_of(amount, baseline, kind):
    assert kind_of(amount, baseline=baseline) is kind


@pytest.mark.parametrize("amount, baseline", [(0, False), (0, True), (True, False),
                                              (1.5, False), (None, False)])
def test_kind_of_refuses_what_is_not_a_nonzero_int(amount, baseline):
    with pytest.raises(ValueError, match="amount"):
        kind_of(amount, baseline=baseline)


def test_kind_of_wants_a_bool():
    with pytest.raises(ValueError, match="baseline"):
        kind_of(5, baseline="yes")  # type: ignore[arg-type]


def test_a_plain_award_passes():
    check_award(amount=10, awarded=0, forfeited=0, published_cost=None)
    check_award(amount=5, awarded=20, forfeited=0, published_cost=20)


def test_clawback_within_the_published_spend_passes():
    """kirby-api's test_clawback_guards: 20 awarded, 5 clawed back, 15 left: fine at a spend of 15."""
    check_award(amount=-5, awarded=20, forfeited=0, published_cost=15)


def test_clawback_below_the_published_spend_refuses_naming_both_numbers():
    with pytest.raises(XpBelowSpent) as caught:
        check_award(amount=-5, awarded=20, forfeited=0, published_cost=20)
    assert (caught.value.would_have, caught.value.spent) == (15, 20)
    assert "15" in str(caught.value) and "20" in str(caught.value)


def test_forfeited_xp_is_not_available():
    with pytest.raises(XpBelowSpent) as caught:
        check_award(amount=-1, awarded=30, forfeited=10, published_cost=20)
    assert (caught.value.would_have, caught.value.spent) == (19, 20)
    check_award(amount=-1, awarded=31, forfeited=10, published_cost=20)


def test_no_published_version_spends_nothing():
    check_award(amount=-20, awarded=20, forfeited=0, published_cost=None)


def test_a_sell_back_version_has_a_negative_published_cost():
    """2a's honest numbers: a cheaper-than-base version has a negative xp_cost, so the clawback
    that leaves 0 is fine, and only the floor stops the one below it."""
    check_award(amount=-4, awarded=4, forfeited=0, published_cost=-3)
    with pytest.raises(XpBelowZero) as caught:
        check_award(amount=-5, awarded=4, forfeited=0, published_cost=-3)
    assert caught.value.would_have == -1


def test_below_zero_is_asked_before_below_spent():
    with pytest.raises(XpBelowZero):
        check_award(amount=-100, awarded=10, forfeited=0, published_cost=5)


def test_both_refusals_are_value_errors():
    assert issubclass(XpBelowSpent, ValueError) and issubclass(XpBelowZero, ValueError)


@pytest.mark.parametrize("kwargs", [
    {"amount": 0, "awarded": 0, "forfeited": 0, "published_cost": None},
    {"amount": True, "awarded": 0, "forfeited": 0, "published_cost": None},
    {"amount": 1, "awarded": "3", "forfeited": 0, "published_cost": None},
    {"amount": 1, "awarded": 0, "forfeited": -1, "published_cost": None},
    {"amount": 1, "awarded": 0, "forfeited": 0, "published_cost": 1.5},
])
def test_bad_input_is_a_plain_value_error(kwargs):
    with pytest.raises(ValueError) as caught:
        check_award(**kwargs)
    assert not isinstance(caught.value, (XpBelowSpent, XpBelowZero))


def test_bulk_skips_everyone_not_active():
    """kirby-api's test_bulk_award_skips_dead, over all four statuses."""
    statuses = {"a": RosterStatus.ACTIVE, "b": RosterStatus.DEAD, "c": RosterStatus.BENCHED,
                "d": RosterStatus.ACTIVE, "e": RosterStatus.RETIRED}
    assert bulk_targets(statuses) == ["a", "d"]
    assert bulk_targets({"x": RosterStatus.DEAD}) == []
    assert bulk_targets({}) == []


def test_bulk_wants_roster_statuses():
    with pytest.raises(ValueError, match="RosterStatus"):
        bulk_targets({"a": "active"})  # type: ignore[dict-item]


def test_the_award_event_carries_its_session_and_a_clawback():
    event = XpAwarded("inst-1", -5, "fix", "session-2")
    assert from_wire("xp_awarded", 2, to_wire(event)) == event
    assert to_wire(XpAwarded("inst-1", 5, "r", None))["session_id"] is None


def test_an_entry_stored_as_version_1_still_reads():
    from kirby_campaign.campaign_log import XpAwardedV1

    old = from_wire("xp_awarded", 1, {"instance_id": "i", "amount": 5, "reason": "r"})
    assert old == XpAwardedV1("i", 5, "r") and type(old).format_version == 1


@pytest.mark.parametrize("make", [
    lambda: XpAwarded("i", 0, "r", None),
    lambda: XpAwarded("i", True, "r", None),
    lambda: XpAwarded("i", 5, " ", None),
    lambda: XpAwarded("i", 5, "r", " "),
])
def test_the_award_event_refuses_bad_fields(make):
    with pytest.raises(ValueError, match="XpAwarded"):
        make()


def test_a_positive_award_is_never_refused_by_the_floor_or_the_spend():
    """CHR 7.5: the rule stops a clawback below zero or below spend. A ledger that regression
    forfeits put below its published spend must be able to receive awards."""
    check_award(amount=3, awarded=10, forfeited=8, published_cost=10)  # under water: 2 < 10
    check_award(amount=1, awarded=0, forfeited=0, published_cost=10)


def test_a_clawback_on_an_under_water_ledger_still_refuses_naming_both_numbers():
    with pytest.raises(XpBelowSpent) as caught:
        check_award(amount=-1, awarded=10, forfeited=8, published_cost=10)
    assert (caught.value.would_have, caught.value.spent) == (1, 10)


# ---- the experience a character brings (Peter, 2026-12-26: "its an import-stage approval by the gm")

def test_a_players_add_that_claims_experience_waits_for_the_gm():
    assert credit_on_add(is_gm=False, claimed=25, credited=None) is None


@pytest.mark.parametrize("is_gm", [True, False])
@pytest.mark.parametrize("claimed", [0, -5])
@pytest.mark.parametrize("credited", [None, 0])
def test_a_character_that_claims_none_joins_with_none(is_gm, claimed, credited):
    assert credit_on_add(is_gm=is_gm, claimed=claimed, credited=credited) == 0


@pytest.mark.parametrize("credited", [0, 10, 25])
def test_a_gms_add_credits_what_the_gm_states(credited):
    assert credit_on_add(is_gm=True, claimed=25, credited=credited) == credited


@pytest.mark.parametrize("is_gm, claimed, credited, reason", [
    (True, 25, None, CreditRefusal.NOT_STATED),
    (True, 25, 26, CreditRefusal.MORE_THAN_CLAIMED),
    (True, 25, -1, CreditRefusal.BELOW_ZERO),
    (True, 0, 1, CreditRefusal.MORE_THAN_CLAIMED),
    (False, 25, 25, CreditRefusal.NOT_THE_PLAYERS),
    (False, 25, 0, CreditRefusal.NOT_THE_PLAYERS),
])
def test_a_refused_credit_says_why_and_what_was_claimed(is_gm, claimed, credited, reason):
    with pytest.raises(CreditRefused) as caught:
        credit_on_add(is_gm=is_gm, claimed=claimed, credited=credited)
    assert (caught.value.reason, caught.value.claimed) == (reason, claimed)
    assert str(claimed) in str(caught.value)


def test_check_credit_is_the_gms_decision_on_a_waiting_add():
    for credited in (0, 7, 25):
        check_credit(claimed=25, credited=credited)
    for credited in (-1, 26):
        with pytest.raises(CreditRefused):
            check_credit(claimed=25, credited=credited)


@pytest.mark.parametrize("kw", [{"is_gm": "yes", "claimed": 1, "credited": None},
                                {"is_gm": True, "claimed": None, "credited": 0},
                                {"is_gm": True, "claimed": 1, "credited": True}])
def test_credit_on_add_refuses_what_it_cannot_read(kw):
    with pytest.raises(ValueError, match="credit"):
        credit_on_add(**kw)
