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
        assert state.name in str(e.value)
        assert act.name in str(e.value)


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
