"""Sessions and their events: how a session's summary moves, and who reads an event (plan 2b-2,
R8 and Peter's event decision).

A session's summary goes ``unstarted -> draft -> published``, and a published one may go back to
``draft`` (a correction). Nothing returns to ``unstarted``, and no step is skipped. The old code
accepted any move; a GM who now wants another has no command for it (the cost, accepted in R8).

Restating the state a session already holds is no move and is accepted: the old code accepted it
(a PATCH setting the value it already had), and a client that resends a whole record must not be
refused for a field it did not change.
"""
from __future__ import annotations

from enum import Enum


class SummaryState(Enum):
    UNSTARTED = "unstarted"
    DRAFT = "draft"
    PUBLISHED = "published"


#: The moves, and only these (R8).
_MOVES: frozenset[tuple[SummaryState, SummaryState]] = frozenset({
    (SummaryState.UNSTARTED, SummaryState.DRAFT),
    (SummaryState.DRAFT, SummaryState.PUBLISHED),
    (SummaryState.PUBLISHED, SummaryState.DRAFT),
})


class MoveRefused(ValueError):
    """The summary may not move from ``current`` to ``wanted``. Names both states."""

    def __init__(self, current: SummaryState, wanted: SummaryState):
        self.current = current
        self.wanted = wanted
        super().__init__(
            f"a session summary cannot move from {current.value!r} to {wanted.value!r}")


def _require_state(owner: str, **values: object) -> None:
    for name, value in values.items():
        if not isinstance(value, SummaryState):
            raise ValueError(f"{owner}: {name} {value!r} is not a SummaryState")  # noqa: TRY004


def check_move(current: SummaryState, wanted: SummaryState) -> None:
    """Refuse (``MoveRefused``) a move R8 does not allow; a move to the same state is no move."""
    _require_state("check_move", current=current, wanted=wanted)
    if current is wanted or (current, wanted) in _MOVES:
        return
    raise MoveRefused(current, wanted)


def on_end(current: SummaryState) -> SummaryState:
    """The summary state once a session ends: an ``unstarted`` one becomes ``draft`` (a hint to
    write the recap); any other stays as it is, so ending never undoes a published summary."""
    _require_state("on_end", current=current)
    return SummaryState.DRAFT if current is SummaryState.UNSTARTED else current


def may_read_event(*, is_gm: bool, session_participant: bool) -> bool:
    """May this person read a narrative event? The GM reads all. An active member reads an event
    only if they took part in its session. An event with no session is the GM's alone.

    The caller states ``session_participant``: True only for an ACTIVE member listed on the
    event's session; False for an event with no session, a session they did not attend, or a
    person who is not an active member.
    """
    for name, value in (("is_gm", is_gm), ("session_participant", session_participant)):
        if not isinstance(value, bool):
            raise ValueError(f"may_read_event: {name} {value!r} is not a bool")  # noqa: TRY004
    return is_gm or session_participant


def may_read_session(*, is_gm: bool, session_participant: bool) -> bool:
    """May this person read a session? The GM reads all; an active member reads a session only if
    they are listed on it (kirby-api's list and get filtered on the participant array and on
    nothing else, so a member who did not attend never saw it). The caller states
    ``session_participant``: True only for an ACTIVE member listed on the session."""
    for name, value in (("is_gm", is_gm), ("session_participant", session_participant)):
        if not isinstance(value, bool):
            raise ValueError(f"may_read_session: {name} {value!r} is not a bool")  # noqa: TRY004
    return is_gm or session_participant
