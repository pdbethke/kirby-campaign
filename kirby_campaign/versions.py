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


def _available(*, awarded: int, already_spent: int, forfeited: int) -> int:
    """The one statement of the XP an instance has to spend: awarded, less what the published
    version spends, less what regressions forfeited. ``check_xp`` and ``xp_available`` both ask
    it, so the check and the figure shown beside it cannot disagree."""
    return awarded - already_spent - forfeited


def xp_available(*, published_cost: int | None, awarded: int, forfeited: int) -> int:
    """The XP an instance has to spend now (plan 2b-4 Task 10): ``awarded`` less the xp_cost of
    the version published now (``published_cost``, None when none is) less ``forfeited``. A
    version costing more than this is refused by ``check_version_xp``. The ledger's honest
    numbers: it may be negative; only a negative ``forfeited`` and a non-int are refused."""
    _require_int("xp_available", awarded=awarded, forfeited=forfeited)
    if published_cost is not None:
        _require_int("xp_available", published_cost=published_cost)
    if forfeited < 0:
        raise ValueError(f"xp_available: forfeited ({forfeited}) may not be negative")
    return _available(awarded=awarded, already_spent=0 if published_cost is None else published_cost,
                      forfeited=forfeited)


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
    available = _available(awarded=awarded, already_spent=already_spent, forfeited=forfeited)
    if spent > available:
        raise NotEnoughXp(spent, available)


def check_version_xp(*, version_cost: int, published_cost: int | None, awarded: int,
                     forfeited: int) -> None:
    """Refuse making a version costing ``version_cost`` the instance's published one when it
    spends more than is available: ``check_xp`` with its arguments composed from the raw
    numbers, so no caller composes them (the composition IS the rule).

    ``published_cost`` is the xp_cost of the version published now, ``None`` when none is;
    ``awarded`` and ``forfeited`` are the instance's totals. ``spent`` is
    ``version_cost - published`` and ``already_spent`` is ``published`` (0 when none), which
    makes the check ``version_cost <= awarded - forfeited``. Raises ``NotEnoughXp``.
    """
    _require_int("check_version_xp", version_cost=version_cost, awarded=awarded,
                 forfeited=forfeited)
    if published_cost is not None:
        _require_int("check_version_xp", published_cost=published_cost)
    already = 0 if published_cost is None else published_cost
    check_xp(spent=version_cost - already, awarded=awarded, already_spent=already,
             forfeited=forfeited)


class BaseMoved(ValueError):
    """A draft approved against a base version other than the one it was costed on."""

    def __init__(self, submitted_against: int, reads_now: int) -> None:
        self.submitted_against = submitted_against
        self.reads_now = reads_now
        super().__init__(f"the draft was submitted against base version {submitted_against}; "
                         f"the instance reads base version {reads_now} now: resubmit it")


def check_approvable(*, submitted_against: int, reads_now: int) -> None:
    """A draft is approvable only against the base version it was costed on: when the instance
    reads another now, its cost and fit are unproven and the approval is refused
    (``BaseMoved``), never re-aimed at the new base."""
    _require_version_number("check_approvable", "submitted_against", submitted_against)
    _require_version_number("check_approvable", "reads_now", reads_now)
    if submitted_against != reads_now:
        raise BaseMoved(submitted_against, reads_now)


def base_version_to_read(mode: InheritanceMode, *, latest: int, pinned: int | None) -> int:
    if mode is InheritanceMode.LIVE:
        return latest
    if mode is InheritanceMode.PINNED:
        if pinned is None:
            raise PinRequired("base_version_to_read: a PINNED instance has no pinned base version")
        return pinned
    raise ValueError(f"base_version_to_read: mode {mode!r} is not an InheritanceMode")


# ---- pins and rebasing (decision 6b) -----------------------------------------
#
# WHERE THE PIN LIVES. An instance stores one pin: the base version it reads
# whenever its mode (``mode_of``) is PINNED, whether it states PINNED itself or
# inherits a PINNED campaign's. A switch of the instance to PINNED freezes
# the base version it reads now (stated as the pin; ``check_switch``), and
# only a rebase chooses another. A switch to LIVE or
# back to inheriting states no pin and leaves the stored one as it is, so an
# inheriting instance of a PINNED campaign keeps reading the release it was
# pinned to. A campaign has a mode and no pin.


class PinRequired(ValueError):
    """An instance that reads PINNED, or is switched to PINNED, with no pin."""


class PinRefused(ValueError):
    """A pin stated where none belongs: switching to LIVE, back to inheriting,
    or switching a campaign (which has no pin)."""


class NotPinned(ValueError):
    """A rebase of an instance that does not read PINNED."""


class RebaseUnchanged(ValueError):
    """A rebase onto the base version the instance already reads."""


def _require_version_number(owner: str, name: str, value: object) -> None:
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise ValueError(f"{owner}: {name} must be a base version number (an int of 1 or more), "
                         f"got {value!r}")


def check_pin(mode: InheritanceMode | None, pin: int | None) -> None:
    """The pin a switch of an instance to ``mode`` states: PINNED needs one
    (``PinRequired``); LIVE and None (inherit the campaign's) refuse one
    (``PinRefused``). A pin is a base version number."""
    if mode is not None and not isinstance(mode, InheritanceMode):
        raise ValueError(f"check_pin: mode {mode!r} is not an InheritanceMode or None")
    if mode is InheritanceMode.PINNED:
        if pin is None:
            raise PinRequired("check_pin: switching to PINNED needs the base version to pin")
        _require_version_number("check_pin", "pin", pin)
        return
    if pin is not None:
        said = "LIVE" if mode is InheritanceMode.LIVE else "inherit the campaign's mode"
        raise PinRefused(f"check_pin: a switch to {said} states no pin, got pin {pin!r}")


def require_pin_when_pinned(mode: InheritanceMode, pinned: int | None) -> None:
    """An instance whose mode (``mode_of``) is ``mode`` and whose stored pin is
    ``pinned`` can be read: PINNED with no pin raises ``PinRequired``. A LIVE
    read ignores a stored pin."""
    if not isinstance(mode, InheritanceMode):
        raise ValueError(  # noqa: TRY004
            f"require_pin_when_pinned: mode {mode!r} is not an InheritanceMode")
    if mode is InheritanceMode.PINNED and pinned is None:
        raise PinRequired("a PINNED instance has no pinned base version")


def check_rebase(mode: InheritanceMode, *, pinned: int | None, to: int) -> None:
    """A rebase moves a PINNED instance's pin from ``pinned`` to ``to``: only a
    PINNED instance is rebased (``NotPinned``), it must have a pin
    (``PinRequired``), and ``to`` must be another base version
    (``RebaseUnchanged``). An earlier base version is allowed: going back is the
    GM's call. Whether the instance's edits fit ``to`` is the blend's to say."""
    if not isinstance(mode, InheritanceMode):
        raise ValueError(f"check_rebase: mode {mode!r} is not an InheritanceMode")  # noqa: TRY004
    _require_version_number("check_rebase", "to", to)
    if mode is not InheritanceMode.PINNED:
        raise NotPinned(f"check_rebase: the instance reads {mode.name}: only a PINNED instance "
                        "is rebased")
    require_pin_when_pinned(mode, pinned)
    if to == pinned:
        raise RebaseUnchanged(f"check_rebase: the instance already reads base version {to}")


class UseRebase(ValueError):
    """A switch to PINNED at another base version than the instance reads now: a switch only
    freezes what it reads; choosing a base version is a rebase (``GmAct.REBASE``)."""


class SwitchUnchanged(ValueError):
    """A switch to the mode (and pin) the instance or campaign already has."""


def check_switch(*, reads: InheritanceMode, reads_now: int | None,
                 states: InheritanceMode | None, pinned: int | None,
                 to: InheritanceMode | None, pin: int | None) -> None:
    """A switch of an instance that reads ``reads`` (``mode_of``) at base version ``reads_now``,
    states ``states`` and stores pin ``pinned``, to ``to`` with ``pin``.

    A switch never chooses a base version; only a rebase does. ``reads_now`` is what the
    instance reads NOW: the latest base version when it reads LIVE, its pin when it reads PINNED,
    None when it reads PINNED with no pin (it reads nothing). The checks, in order:

    * the pin suits ``to`` (``check_pin``);
    * a switch to where the instance stands is refused (``SwitchUnchanged``);
    * a switch to PINNED freezes what the instance reads now, stated explicitly as ``pin`` (no
      default): any other pin is refused (``UseRebase``), so an AI GM cannot move a pin with
      SWITCH_MODE acts past a policy that gates REBASE, in one switch or in two. A pin left over
      from an earlier PINNED period is irrelevant while the instance reads LIVE, and is
      overwritten by the freeze. The one exception: an instance that reads nothing may be pinned
      at any stated version (a rebase needs a pin to move from). Switching to LIVE (reading the
      latest) is SWITCH_MODE's own meaning and stays allowed.
    """
    if not isinstance(reads, InheritanceMode):
        raise ValueError(f"check_switch: reads {reads!r} is not an InheritanceMode")  # noqa: TRY004
    if reads is InheritanceMode.LIVE:
        _require_version_number("check_switch", "reads_now (a LIVE read is the latest)",
                                reads_now)
    elif reads_now != pinned:
        raise ValueError(f"check_switch: reads_now {reads_now!r} is not the pin {pinned!r} a "
                         "PINNED instance reads")
    check_pin(to, pin)
    if to is states and (to is not InheritanceMode.PINNED or pin == pinned):
        said = "inherit the campaign's mode" if to is None else to.name
        raise SwitchUnchanged(f"check_switch: the instance already states {said}"
                              + (f" pinned to base version {pin}" if pin is not None else ""))
    if to is InheritanceMode.PINNED and reads_now is not None and pin != reads_now:
        raise UseRebase(f"check_switch: the instance reads base version {reads_now} now: a switch "
                        f"to PINNED freezes it at {reads_now}; use rebase to move it to base "
                        f"version {pin}")


def check_campaign_switch(*, current: InheritanceMode, to: InheritanceMode) -> None:
    """A campaign's switch from ``current`` to ``to``: refused when it is the same mode."""
    for name, value in (("current", current), ("to", to)):
        if not isinstance(value, InheritanceMode):
            raise ValueError(f"check_campaign_switch: {name} {value!r} is not an "  # noqa: TRY004
                             "InheritanceMode")
    if to is current:
        raise SwitchUnchanged(f"check_campaign_switch: the campaign already reads {to.name}")
