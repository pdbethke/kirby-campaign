"""Session summary moves (R8) and who reads an event (plan 2b-2)."""
from __future__ import annotations

import itertools

import pytest

from kirby_campaign.sessions import (
    MoveRefused,
    SummaryState,
    check_move,
    may_read_by_session,
    on_end,
)

U, D, P = SummaryState.UNSTARTED, SummaryState.DRAFT, SummaryState.PUBLISHED


def test_the_states():
    assert [s.value for s in SummaryState] == ["unstarted", "draft", "published"]


@pytest.mark.parametrize("current,wanted", [(U, D), (D, P), (P, D)])
def test_the_three_moves_r8_allows(current, wanted):
    assert check_move(current, wanted) is None


@pytest.mark.parametrize("current,wanted", [(D, U), (P, U), (U, P)])
def test_nothing_returns_to_unstarted_and_no_step_is_skipped(current, wanted):
    with pytest.raises(MoveRefused) as caught:
        check_move(current, wanted)
    # a 409 names both states
    assert f"'{current.value}'" in str(caught.value) and f"'{wanted.value}'" in str(caught.value)
    assert (caught.value.current, caught.value.wanted) == (current, wanted)


@pytest.mark.parametrize("state", list(SummaryState))
def test_restating_the_held_state_is_no_move(state):
    # pinned: the old code accepted a PATCH that set the value it already held
    assert check_move(state, state) is None


def test_the_move_table_is_exactly_the_nine_pairs():
    allowed = set()
    for a, b in itertools.product(SummaryState, SummaryState):
        try:
            check_move(a, b)
        except MoveRefused:
            continue
        allowed.add((a, b))
    assert allowed == {(U, U), (D, D), (P, P), (U, D), (D, P), (P, D)}


def test_check_move_refuses_a_bare_string():
    with pytest.raises(ValueError, match="is not a SummaryState"):
        check_move("draft", D)  # type: ignore[arg-type]


def test_ending_moves_unstarted_to_draft_and_leaves_the_others():
    assert on_end(U) is D
    assert on_end(D) is D
    assert on_end(P) is P


def test_on_end_refuses_a_bare_string():
    with pytest.raises(ValueError, match="is not a SummaryState"):
        on_end("unstarted")  # type: ignore[arg-type]


@pytest.mark.parametrize("is_gm,active,listed,expected", [
    (True, True, True, True),
    (True, False, False, True),    # the GM reads all, an event with no session included
    (True, True, False, True),
    (False, True, True, True),     # an active member listed on the session
    (False, True, False, False),   # not listed, or an event with no session: the GM's alone
    (False, False, True, False),   # listed, but removed or waiting: a listing grants nothing
    (False, False, False, False),
])
def test_who_reads_by_session(is_gm, active, listed, expected):
    assert may_read_by_session(is_gm=is_gm, is_active_member=active, listed=listed) is expected


@pytest.mark.parametrize("kwargs", [
    {"is_gm": 1, "is_active_member": True, "listed": True},
    {"is_gm": False, "is_active_member": None, "listed": True},
    {"is_gm": False, "is_active_member": True, "listed": "yes"},
])
def test_may_read_by_session_refuses_a_non_bool(kwargs):
    with pytest.raises(ValueError, match="is not a bool"):
        may_read_by_session(**kwargs)  # type: ignore[arg-type]
