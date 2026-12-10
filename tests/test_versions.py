"""Version states, live/pinned and XP spent (spec 2026-11-24 section 4)."""
from __future__ import annotations

import itertools

import pytest

from kirby_campaign import versions as v
from kirby_campaign.versions import (
    InheritanceMode,
    NotEnoughXp,
    VersionAct,
    VersionState,
    VersionStateError,
    base_version_to_read,
    check_xp,
    mode_of,
    next_state,
    xp_spent,
)

S, A = VersionState, VersionAct

LEGAL = {
    (S.DRAFT, A.APPROVE): S.PUBLISHED,
    (S.DRAFT, A.REJECT): S.REJECTED,
    (S.PUBLISHED, A.SUPERSEDE): S.ARCHIVED,
    (S.ARCHIVED, A.REGRESS): S.PUBLISHED,
}


@pytest.mark.parametrize(("state", "act"), list(itertools.product(S, A)))
def test_every_pair_is_legal_or_refused_by_name(state, act):
    if (state, act) in LEGAL:
        assert next_state(state, act) is LEGAL[(state, act)]
    else:
        with pytest.raises(VersionStateError) as e:
            next_state(state, act)
        assert f"{state.name!r}" in str(e.value)
        assert f"{act.name!r}" in str(e.value)


def test_the_table_is_exactly_the_four_legal_transitions():
    assert dict(v.TRANSITIONS) == LEGAL


def test_next_state_rejects_non_members():
    with pytest.raises(VersionStateError):
        next_state("draft", A.APPROVE)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("campaign", "instance", "expected"),
    [
        (InheritanceMode.LIVE, None, InheritanceMode.LIVE),
        (InheritanceMode.PINNED, None, InheritanceMode.PINNED),
        (InheritanceMode.LIVE, InheritanceMode.PINNED, InheritanceMode.PINNED),
        (InheritanceMode.PINNED, InheritanceMode.LIVE, InheritanceMode.LIVE),
    ],
)
def test_mode_of(campaign, instance, expected):
    assert mode_of(campaign, instance) is expected


def test_mode_of_rejects_non_modes():
    with pytest.raises(ValueError, match="campaign"):
        mode_of("live", None)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="instance"):
        mode_of(InheritanceMode.LIVE, "pinned")  # type: ignore[arg-type]


def test_xp_spent_is_blended_minus_base_and_may_be_negative():
    assert xp_spent(blended_cost=350, base_cost=300) == 50
    assert xp_spent(blended_cost=300, base_cost=300) == 0
    assert xp_spent(blended_cost=290, base_cost=300) == -10


def test_check_xp_allows_within_budget():
    check_xp(spent=50, awarded=100, already_spent=50, forfeited=0)  # exactly available
    check_xp(spent=-20, awarded=0, already_spent=0, forfeited=0)


def test_check_xp_refuses_over_budget_with_numbers():
    with pytest.raises(NotEnoughXp) as e:
        check_xp(spent=51, awarded=100, already_spent=50, forfeited=0)
    assert e.value.spent == 51
    assert e.value.available == 50
    assert "51" in str(e.value) and "50" in str(e.value)


def test_forfeited_xp_is_not_available():
    """Spec 8.2: a regression that forfeits loses the XP the abandoned version spent."""
    check_xp(spent=40, awarded=100, already_spent=50, forfeited=10)
    with pytest.raises(NotEnoughXp) as e:
        check_xp(spent=41, awarded=100, already_spent=50, forfeited=10)
    assert e.value.available == 40


def test_forfeited_may_not_be_negative():
    with pytest.raises(ValueError, match="forfeited"):
        check_xp(spent=0, awarded=10, already_spent=0, forfeited=-1)


def test_check_xp_requires_forfeited():
    with pytest.raises(TypeError):
        check_xp(spent=0, awarded=10, already_spent=0)  # type: ignore[call-arg]


@pytest.mark.parametrize("kw", [{"awarded": -1, "already_spent": 0},
                                {"awarded": 0, "already_spent": -5}])
def test_check_xp_takes_the_ledgers_honest_numbers(kw):
    """A sell-back version (cheaper than its base) has a negative xp_cost, and an adjusted
    ledger can sum below zero: both are numbers, not errors (the GM's approval gates them)."""
    check_xp(spent=-10, forfeited=0, **kw)


def test_a_sell_back_then_a_new_version():
    # published sells back 5 (xp_cost -5), awarded 0: a draft costing +5 over base spends 10
    # more than the published one, with 0 - (-5) = 5 available.
    check_xp(spent=0 - (-5), awarded=0, already_spent=-5, forfeited=0)
    with pytest.raises(NotEnoughXp):
        check_xp(spent=6 - (-5), awarded=0, already_spent=-5, forfeited=0)


def test_base_version_live_reads_latest():
    assert base_version_to_read(InheritanceMode.LIVE, latest=7, pinned=3) == 7
    assert base_version_to_read(InheritanceMode.LIVE, latest=7, pinned=None) == 7


def test_base_version_pinned_reads_pin():
    assert base_version_to_read(InheritanceMode.PINNED, latest=7, pinned=3) == 3


def test_base_version_pinned_without_pin_is_refused_by_name():
    with pytest.raises(ValueError, match="PINNED"):
        base_version_to_read(InheritanceMode.PINNED, latest=7, pinned=None)


@pytest.mark.parametrize("bad", [1.5, "3", None, True])
def test_xp_spent_refuses_non_int(bad):
    with pytest.raises(ValueError, match="blended_cost"):
        xp_spent(blended_cost=bad, base_cost=1)
    with pytest.raises(ValueError, match="base_cost"):
        xp_spent(blended_cost=1, base_cost=bad)


@pytest.mark.parametrize("bad", [1.5, "3", None, True])
@pytest.mark.parametrize("field", ["spent", "awarded", "already_spent", "forfeited"])
def test_check_xp_refuses_non_int(field, bad):
    kw = {"spent": 1, "awarded": 5, "already_spent": 0, "forfeited": 0}
    kw[field] = bad
    with pytest.raises(ValueError, match=field):
        check_xp(**kw)


def test_check_xp_p7_total_spend_over_base_must_not_exceed_awarded():
    # published costs 40 over base, draft costs 60: delta 20, awarded 60.
    check_xp(spent=60 - 40, awarded=60, already_spent=40, forfeited=0)
    with pytest.raises(NotEnoughXp):
        check_xp(spent=61 - 40, awarded=60, already_spent=40, forfeited=0)


# --- approved states (plan 2a Task 11) ------------------------------------------------------

def test_the_approved_states_are_the_ones_an_approval_can_reach():
    """A version is approved once APPROVE moved it on: published, and archived (a published
    version superseded or regressed away). A draft and a rejected version never were."""
    assert v.APPROVED_STATES == frozenset({S.PUBLISHED, S.ARCHIVED})
    assert isinstance(v.APPROVED_STATES, frozenset)


def test_the_approved_states_follow_the_transition_table():
    """Derived, not restated: every state reachable from an approval by legal acts."""
    reached = {next_state(S.DRAFT, A.APPROVE)}
    while True:
        more = {to for (frm, _), to in v.TRANSITIONS.items() if frm in reached} - reached
        if not more:
            break
        reached |= more
    assert reached == v.APPROVED_STATES


@pytest.mark.parametrize("state", list(S))
def test_is_approved(state):
    assert v.is_approved(state) is (state in {S.PUBLISHED, S.ARCHIVED})


def test_is_approved_refuses_a_non_state():
    with pytest.raises(ValueError, match="VersionState"):
        v.is_approved("published")


# ---- pins and rebasing (plan 2a Task 12, spec section 4, decision 6b) --------

def test_check_pin_pinned_needs_one():
    v.check_pin(InheritanceMode.PINNED, 2)
    with pytest.raises(v.PinRequired, match="PINNED"):
        v.check_pin(InheritanceMode.PINNED, None)


@pytest.mark.parametrize("mode", [InheritanceMode.LIVE, None])
def test_check_pin_live_and_inherit_refuse_one(mode):
    v.check_pin(mode, None)
    with pytest.raises(v.PinRefused, match="pin"):
        v.check_pin(mode, 2)


@pytest.mark.parametrize("pin", [0, -2, True, "2", 2.0])
def test_check_pin_refuses_a_pin_that_is_not_a_version_number(pin):
    with pytest.raises(ValueError, match="pin"):
        v.check_pin(InheritanceMode.PINNED, pin)


def test_check_pin_refuses_a_non_mode():
    with pytest.raises(ValueError, match="mode"):
        v.check_pin("pinned", 2)  # type: ignore[arg-type]


def test_pin_errors_are_value_errors():
    assert issubclass(v.PinRequired, ValueError) and issubclass(v.PinRefused, ValueError)


def test_require_pin_when_pinned():
    v.require_pin_when_pinned(InheritanceMode.PINNED, 1)
    v.require_pin_when_pinned(InheritanceMode.LIVE, None)
    v.require_pin_when_pinned(InheritanceMode.LIVE, 4)  # a stored pin a LIVE read ignores
    with pytest.raises(v.PinRequired):
        v.require_pin_when_pinned(InheritanceMode.PINNED, None)


def test_base_version_to_read_refuses_with_pin_required():
    with pytest.raises(v.PinRequired):
        base_version_to_read(InheritanceMode.PINNED, latest=7, pinned=None)


def test_check_rebase():
    v.check_rebase(InheritanceMode.PINNED, pinned=1, to=2)
    v.check_rebase(InheritanceMode.PINNED, pinned=3, to=2)  # back to an earlier base is allowed


def test_check_rebase_refuses_a_live_instance():
    with pytest.raises(v.NotPinned, match="LIVE"):
        v.check_rebase(InheritanceMode.LIVE, pinned=1, to=2)


def test_check_rebase_refuses_the_base_it_reads():
    with pytest.raises(v.RebaseUnchanged, match="2"):
        v.check_rebase(InheritanceMode.PINNED, pinned=2, to=2)


def test_check_rebase_refuses_a_pinned_instance_with_no_pin():
    with pytest.raises(v.PinRequired):
        v.check_rebase(InheritanceMode.PINNED, pinned=None, to=2)


@pytest.mark.parametrize("to", [0, True, "2", None])
def test_check_rebase_refuses_a_target_that_is_not_a_version_number(to):
    with pytest.raises(ValueError, match="to"):
        v.check_rebase(InheritanceMode.PINNED, pinned=1, to=to)


def test_rebase_errors_are_value_errors():
    assert issubclass(v.NotPinned, ValueError) and issubclass(v.RebaseUnchanged, ValueError)


# ---- what a switch may do, given where the instance stands (Task 12 review round 1) -------

P, L = InheritanceMode.PINNED, InheritanceMode.LIVE


@pytest.mark.parametrize("reads, states, pinned, to, pin", [
    (L, None, None, P, 1),      # a live inheriting instance is pinned
    (L, L, 3, P, 3),            # a LIVE instance restates its stored pin
    (L, None, 4, P, 4),         # an inheriting LIVE one restates its stored pin
    (P, None, 2, P, 2),         # states the PINNED it inherits, same pin: no pin moves
    (P, P, 2, L, None),
    (P, P, 2, None, None),
    (L, None, None, L, None),
    (P, None, 2, L, None),
    (P, None, None, P, 1),      # inherits PINNED with no pin (unreadable): pinning it is no move
])
def test_check_switch_allows(reads, states, pinned, to, pin):
    v.check_switch(reads=reads, states=states, pinned=pinned, to=to, pin=pin)


@pytest.mark.parametrize("reads, states, pinned, pin", [
    (P, P, 2, 3), (P, None, 2, 3), (L, L, 3, 1), (L, None, 3, 1)])
def test_a_switch_to_pinned_that_would_move_a_stored_pin_is_refused(reads, states, pinned, pin):
    """A pin moves only by REBASE, whatever the instance reads now (round 2 ruling)."""
    with pytest.raises(v.UseRebase, match="rebase"):
        v.check_switch(reads=reads, states=states, pinned=pinned, to=P, pin=pin)


def test_two_switches_cannot_move_a_pin_through_live():
    """PINNED v1, then LIVE (the pin stays 1), then PINNED v2: the second switch is refused."""
    v.check_switch(reads=P, states=P, pinned=1, to=L, pin=None)
    with pytest.raises(v.UseRebase):
        v.check_switch(reads=L, states=L, pinned=1, to=P, pin=2)


def test_two_switches_cannot_move_the_pin_of_an_instance_inheriting_a_pinned_campaign():
    """Inheriting a PINNED campaign at pin 1, then LIVE, then PINNED v2: refused."""
    v.check_switch(reads=P, states=None, pinned=1, to=L, pin=None)
    with pytest.raises(v.UseRebase):
        v.check_switch(reads=L, states=L, pinned=1, to=P, pin=2)
    with pytest.raises(v.UseRebase):
        v.check_switch(reads=P, states=None, pinned=1, to=P, pin=2)


@pytest.mark.parametrize("reads, states, pinned, to, pin", [
    (P, P, 2, P, 2), (L, L, None, L, None), (L, None, None, None, None),
    (P, None, 2, None, None)])
def test_a_switch_to_where_the_instance_stands_is_refused(reads, states, pinned, to, pin):
    with pytest.raises(v.SwitchUnchanged):
        v.check_switch(reads=reads, states=states, pinned=pinned, to=to, pin=pin)


def test_check_switch_checks_the_pin_first():
    with pytest.raises(v.PinRequired):
        v.check_switch(reads=L, states=None, pinned=None, to=P, pin=None)
    with pytest.raises(v.PinRefused):
        v.check_switch(reads=L, states=None, pinned=None, to=L, pin=1)


def test_check_campaign_switch():
    v.check_campaign_switch(current=L, to=P)
    with pytest.raises(v.SwitchUnchanged, match="LIVE"):
        v.check_campaign_switch(current=L, to=L)
    with pytest.raises(ValueError, match="to"):
        v.check_campaign_switch(current=L, to=None)  # type: ignore[arg-type]


def test_switch_errors_are_value_errors():
    assert issubclass(v.UseRebase, ValueError) and issubclass(v.SwitchUnchanged, ValueError)
