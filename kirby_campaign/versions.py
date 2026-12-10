"""Version rules: states, live/pinned inheritance, XP spent.

Spec 2026-11-24 section 4. A campaign instance's changes are versions; the
states and their moves are djangocms-versioning's (draft, published,
archived) plus ``REJECTED`` for a draft the GM turned down.

WHY AN EXPLICIT TRANSITION TABLE. Four moves are legal; every other
(state, act) pair is refused by name rather than falling through to a
default, so a new state or act cannot silently gain a move.

XP SPENT. A version's cost is the blended build's cost minus its base's
(``xp_spent``); it may be negative (a version that removes points). A draft
is approvable iff its total spend over the base, plus what regressions
forfeited, is at most what the instance has been awarded. ``check_xp`` takes
that as a delta: the caller passes
``spent`` = draft.xp_cost - published.xp_cost (0 if nothing is published) and
``already_spent`` = the xp_cost of the instance's currently published version
(0 if none), and ``forfeited`` = the XP regressions forfeited. Then
``spent <= awarded - already_spent - forfeited`` is exactly
``draft.xp_cost <= awarded - forfeited``; passing the draft's whole cost as ``spent``
would count the published cost twice.

PURE: no I/O and no database; a service supplies the numbers.
"""
from __future__ import annotations

from enum import Enum
from types import MappingProxyType


class InheritanceMode(Enum):
    """Whether a campaign instance follows its codex base live or is pinned
    to the base version it was approved against (spec section 4, decision 6b)."""

    LIVE = "live"
    PINNED = "pinned"


class VersionState(Enum):
    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"
    REJECTED = "rejected"


class VersionAct(Enum):
    APPROVE = "approve"
    REJECT = "reject"
    REGRESS = "regress"
    SUPERSEDE = "supersede"


class VersionStateError(ValueError):
    """A version act that its state does not allow."""


class NotEnoughXp(ValueError):
    """A version costs more than the instance has available."""

    def __init__(self, spent: int, available: int) -> None:
        self.spent = spent
        self.available = available
        super().__init__(f"version spends {spent} XP but only {available} is available")


TRANSITIONS = MappingProxyType({
    (VersionState.DRAFT, VersionAct.APPROVE): VersionState.PUBLISHED,
    (VersionState.DRAFT, VersionAct.REJECT): VersionState.REJECTED,
    (VersionState.PUBLISHED, VersionAct.SUPERSEDE): VersionState.ARCHIVED,
    (VersionState.ARCHIVED, VersionAct.REGRESS): VersionState.PUBLISHED,
})


def _approved_states() -> frozenset[VersionState]:
    """Every state an approval can lead to: DRAFT --APPROVE--> and then any legal act onward.
    Derived from ``TRANSITIONS`` so a new move cannot leave this behind."""
    reached = {TRANSITIONS[(VersionState.DRAFT, VersionAct.APPROVE)]}
    while True:
        more = {to for (frm, _), to in TRANSITIONS.items() if frm in reached} - reached
        if not more:
            return frozenset(reached)
        reached |= more


#: The states of a version the GM approved: PUBLISHED, and ARCHIVED (approved, then superseded).
#: Exactly these record the base version they were approved against (spec section 4); a
#: service's CHECK and its "approved" reads are generated from this set, never restated.
APPROVED_STATES: frozenset[VersionState] = _approved_states()


def is_approved(state: VersionState) -> bool:
    """Whether a version in ``state`` was approved by the GM."""
    if not isinstance(state, VersionState):
        raise ValueError(f"is_approved: {state!r} is not a VersionState")  # noqa: TRY004
    return state in APPROVED_STATES


def next_state(state: VersionState, act: VersionAct) -> VersionState:
    """The state a version moves to when ``act`` is taken in ``state``; any
    pair not in ``TRANSITIONS`` raises ``VersionStateError`` naming both."""
    try:
        return TRANSITIONS[(state, act)]
    except (KeyError, TypeError):
        raise VersionStateError(
            f"a version in state {getattr(state, 'name', state)!r} cannot take act "
            f"{getattr(act, 'name', act)!r}",
        ) from None


def mode_of(campaign: InheritanceMode, instance: InheritanceMode | None) -> InheritanceMode:
    """The instance's own mode if it states one, else the campaign's (COALESCE,
    as ``tiers.effective``)."""
    if not isinstance(campaign, InheritanceMode):
        raise ValueError(f"mode_of: campaign {campaign!r} is not an InheritanceMode")  # noqa: TRY004
    if instance is not None and not isinstance(instance, InheritanceMode):
        raise ValueError(f"mode_of: instance {instance!r} is not an InheritanceMode or None")
    return campaign if instance is None else instance


def _require_int(owner: str, **values: object) -> None:
    for name, value in values.items():
        if not isinstance(value, int) or isinstance(value, bool):
            raise ValueError(f"{owner}: {name} must be an int, got {value!r}")  # noqa: TRY004


def xp_spent(*, blended_cost: int, base_cost: int) -> int:
    """XP a version spends over its base: blended cost minus base cost (may be negative)."""
    _require_int("xp_spent", blended_cost=blended_cost, base_cost=base_cost)
    return blended_cost - base_cost


def check_xp(*, spent: int, awarded: int, already_spent: int, forfeited: int) -> None:
    """Refuse a version that spends more than is available.

    ``spent`` is the draft's delta, draft.xp_cost - published.xp_cost (0 if
    none published; may be negative). ``awarded`` is the instance's awarded
    XP total. ``already_spent`` is the xp_cost of the currently published
    version (0 if none). ``forfeited`` is the XP the GM forfeited on
    regressions (spec section 8.2): spent on a version that was given up, and
    not given back. available = awarded - already_spent - forfeited; raises
    ``NotEnoughXp(spent, available)`` when spent > available.

    ``awarded`` and ``already_spent`` are the ledger's honest numbers and may
    be negative: a sell-back version costs less than its base (a negative
    xp_cost), and the GM's approval is what gates it. Only a negative
    ``forfeited`` (a forfeit is always XP lost) and a non-int are refused.
    """
    _require_int("check_xp", spent=spent, awarded=awarded, already_spent=already_spent,
                 forfeited=forfeited)
    if forfeited < 0:
        raise ValueError(f"check_xp: forfeited ({forfeited}) may not be negative")
    available = awarded - already_spent - forfeited
    if spent > available:
        raise NotEnoughXp(spent, available)


def base_version_to_read(mode: InheritanceMode, *, latest: int, pinned: int | None) -> int:
    if mode is InheritanceMode.LIVE:
        return latest
    if mode is InheritanceMode.PINNED:
        if pinned is None:
            raise ValueError("base_version_to_read: a PINNED instance has no pinned base version")
        return pinned
    raise ValueError(f"base_version_to_read: mode {mode!r} is not an InheritanceMode")
