"""The XP ledger's rules: what an entry is called, how far a clawback may go, who a bulk award
reaches (CHR 7.5; plan 2b-1 Task 8).

An instance's experience is the SUM of its ledger (``xp_award`` rows, one per ``XpAwarded`` entry
that took effect). PURE: the consumer reads the numbers (what the ledger holds, what the
instance's regressions forfeited, what its published version spends: plan 2a P7) and asks; there is
no stored total to disagree with them (CHR R2 closed).

WHY A CLAWBACK IS CHECKED AGAINST THE PUBLISHED SPEND AND NOT A STORED ``total_cost``. kirby-api
asked ``character_def.total_cost > base_points + disad_points + new_total``: a cached cost, in the
variant's own copy of the build. The instance has no copy; what it spends is the ``xp_cost`` of its
published version, and what it may spend is what it was awarded less what its regressions forfeited
(``versions.check_version_xp`` makes the same comparison on approval, over the same numbers). Both
gates now ask one ledger.
"""
from __future__ import annotations

from collections.abc import Mapping
from enum import Enum

from kirby_campaign.roster import RosterStatus


class XpKind(Enum):
    """What an ``xp_award`` row is."""

    #: A GM's grant.
    AWARD = "award"
    #: A GM's clawback (a negative amount).
    ADJUSTMENT = "adjustment"
    #: What a GM credited of the experience the character brought when it joined (CHR 7.5).
    ROSTER_BASELINE = "roster_baseline"


def _int(owner: str, **values: object) -> None:
    for name, v in values.items():
        if not isinstance(v, int) or isinstance(v, bool):
            raise ValueError(f"{owner}: {name} must be an integer, got {v!r}")  # noqa: TRY004


def kind_of(amount: int, *, baseline: bool) -> XpKind:
    """What a ledger entry of ``amount`` is: a baseline when it is the add's, else an AWARD, or an
    ADJUSTMENT when negative (CHR 7.5's rule, which kirby-api kept inline). An entry of 0 is
    nothing and is refused."""
    _int("kind_of", amount=amount)
    if not isinstance(baseline, bool):
        raise ValueError(f"kind_of: baseline {baseline!r} is not a bool")  # noqa: TRY004
    if amount == 0:
        raise ValueError("kind_of: amount must not be 0: an entry of nothing is not an entry")
    if baseline:
        return XpKind.ROSTER_BASELINE
    return XpKind.ADJUSTMENT if amount < 0 else XpKind.AWARD


class XpBelowZero(ValueError):
    """The entry would leave the instance with less than no XP."""

    def __init__(self, would_have: int) -> None:
        self.would_have = would_have
        super().__init__(f"the entry would leave {would_have} XP awarded, below zero")


class XpBelowSpent(ValueError):
    """The entry would leave the instance with less XP than its published version spends."""

    def __init__(self, would_have: int, spent: int) -> None:
        self.would_have = would_have
        self.spent = spent
        super().__init__(f"the entry would leave {would_have} XP available, but the published "
                         f"version spends {spent}")


def check_award(*, amount: int, awarded: int, forfeited: int, published_cost: int | None) -> None:
    """Refuse an entry of ``amount`` the ledger cannot take.

    ``awarded`` is the ledger's sum now, ``forfeited`` the XP the instance's regressions forfeited
    (``xp_forfeit``), ``published_cost`` the ``xp_cost`` of its published version (None: none is
    published, spending nothing; it may be negative, a sell-back). The floor is asked first:
    ``XpBelowZero`` when ``awarded + amount < 0``; then ``XpBelowSpent(would_have, spent)`` when
    ``awarded + amount - forfeited < published_cost``.

    BOTH CHECKS BIND ONLY A REDUCTION (``amount < 0``). CHR 7.5's rule stops a clawback below zero
    or below what the instance has spent; it is not a gate on adding XP. A ledger that regression
    forfeits put below its published spend must be able to receive awards (a positive entry only
    moves it toward sound), so a positive ``amount`` is never refused here. ``amount`` of 0 and
    non-integers are a plain ``ValueError``."""
    _int("check_award", amount=amount, awarded=awarded, forfeited=forfeited)
    if published_cost is not None:
        _int("check_award", published_cost=published_cost)
    if amount == 0:
        raise ValueError("check_award: amount must not be 0")
    if forfeited < 0:
        raise ValueError(f"check_award: forfeited ({forfeited}) may not be negative")
    if amount > 0:
        return
    total = awarded + amount
    if total < 0:
        raise XpBelowZero(total)
    available = total - forfeited
    spent = 0 if published_cost is None else published_cost
    if available < spent:
        raise XpBelowSpent(available, spent)


def bulk_targets(statuses: Mapping[str, RosterStatus]) -> list[str]:
    """The ids a bulk award reaches, in the mapping's order: the ACTIVE ones. A benched, retired or
    dead character earns nothing from the table's session."""
    for key, status in statuses.items():
        if not isinstance(status, RosterStatus):
            raise ValueError(  # noqa: TRY004
                f"bulk_targets: {key!r} has status {status!r}, not a RosterStatus")
    return [key for key, status in statuses.items() if status is RosterStatus.ACTIVE]


# --- the experience a character brings ------------------------------------------------------------

class CreditRefusal(Enum):
    """Why a credit for the experience a character brings is refused."""

    #: A GM's add of a character that claims experience, with no amount stated.
    NOT_STATED = "not_stated"
    #: A player stated the amount: it is the GM's to decide.
    NOT_THE_PLAYERS = "not_the_players"
    #: More than the character claims (a GM who wants to give more awards it).
    MORE_THAN_CLAIMED = "more_than_claimed"
    BELOW_ZERO = "below_zero"


_CREDIT_WORDS = {
    CreditRefusal.NOT_STATED: "the GM adding it states how much of that to credit",
    CreditRefusal.NOT_THE_PLAYERS: "how much of that to credit is the GM's to decide",
    CreditRefusal.MORE_THAN_CLAIMED: "no more than that can be credited",
    CreditRefusal.BELOW_ZERO: "the credit may not be negative",
}


class CreditRefused(ValueError):
    """The credit is refused; ``reason`` says why, ``claimed`` what the character claims."""

    def __init__(self, reason: CreditRefusal, claimed: int) -> None:
        self.reason = reason
        self.claimed = claimed
        super().__init__(f"the character claims {claimed} XP: {_CREDIT_WORDS[reason]}")


def check_credit(*, claimed: int, credited: int) -> None:
    """Whether a GM may credit ``credited`` of the ``claimed`` experience a character brings: none,
    some or all of it. Raises ``CreditRefused``. A claim below zero is a claim of nothing."""
    _int("check_credit", claimed=claimed, credited=credited)
    if credited < 0:
        raise CreditRefused(CreditRefusal.BELOW_ZERO, claimed)
    if credited > max(claimed, 0):
        raise CreditRefused(CreditRefusal.MORE_THAN_CLAIMED, claimed)


def credit_on_add(*, is_gm: bool, claimed: int, credited: int | None) -> int | None:
    """What adding a character credits, or None: a GM must decide first (``InstanceAdded``).

    The campaign's ledger is what its GM awarded. A build's own number is what its player says it
    earned elsewhere, so it enters the ledger only as a GM's decision, made as the character joins
    (Peter, 2026-12-26). A GM adding a character states the amount (``credited``) and it is done; a
    player states none and waits. A character that claims nothing joins at once with nothing.
    Afterwards only the ledger counts: a newer file's higher number is never read.

    Rejected: letting the character in with no experience while the claim waits (it would play, and
    fight, as something its GM had not agreed to)."""
    if not isinstance(is_gm, bool):
        raise ValueError(f"credit_on_add: is_gm {is_gm!r} is not a bool")  # noqa: TRY004
    _int("credit_on_add", claimed=claimed)
    if credited is not None:
        _int("credit_on_add", credited=credited)
        if claimed > 0 and not is_gm:
            raise CreditRefused(CreditRefusal.NOT_THE_PLAYERS, claimed)
        check_credit(claimed=claimed, credited=credited)
        return credited
    if claimed <= 0:
        return 0
    if is_gm:
        raise CreditRefused(CreditRefusal.NOT_STATED, claimed)
    return None
