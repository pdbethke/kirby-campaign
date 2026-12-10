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
    check_xp(spent=50, awarded=100, already_spent=50)  # exactly available
    check_xp(spent=-20, awarded=0, already_spent=0)


def test_check_xp_refuses_over_budget_with_numbers():
    with pytest.raises(NotEnoughXp) as e:
        check_xp(spent=51, awarded=100, already_spent=50)
    assert e.value.spent == 51
    assert e.value.available == 50
    assert "51" in str(e.value) and "50" in str(e.value)


@pytest.mark.parametrize("kw", [{"awarded": -1, "already_spent": 0}, {"awarded": 0, "already_spent": -1}])
def test_check_xp_rejects_negative_inputs(kw):
    with pytest.raises(ValueError, match="negative"):
        check_xp(spent=0, **kw)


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
@pytest.mark.parametrize("field", ["spent", "awarded", "already_spent"])
def test_check_xp_refuses_non_int(field, bad):
    kw = {"spent": 1, "awarded": 5, "already_spent": 0}
    kw[field] = bad
    with pytest.raises(ValueError, match=field):
        check_xp(**kw)


def test_check_xp_p7_total_spend_over_base_must_not_exceed_awarded():
    # published costs 40 over base, draft costs 60: delta 20, awarded 60.
    check_xp(spent=60 - 40, awarded=60, already_spent=40)
    with pytest.raises(NotEnoughXp):
        check_xp(spent=61 - 40, awarded=60, already_spent=40)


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
