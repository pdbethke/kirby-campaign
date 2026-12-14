"""The investigation mechanic: which knowledge tiers a roll unlocks (plan 2b-2, CMP section 2.15).

A character, entry, item, scene, event or relationship may carry tiers of information, from common
knowledge up to what only a hard investigation turns up. A tier is gated by any of: a skill roll
made, another tier already unlocked, a relationship the player holds, an item the player has. A
tier unlocks when EVERY gate on it holds.

``evaluate_unlocks`` is the gate evaluation alone, PURE. It does not roll dice (the caller states
the result as ``made_by``), does not know who is calling, and does not record anything: that the
GM is the one who records a knowledge check is the service's rule, and so is writing the unlock
rows. Ported from the old loop exactly, including its two quirks, which are pinned by tests:

* A tier unlocked EARLIER IN THE SAME CALL satisfies a later tier's prerequisite (the loop adds
  each unlock to the working set). So a chain unlocks in one call only when each prerequisite has
  a lower tier number than its dependant. The old query ordered tiers by number, lowest first;
  the order is part of the rule, so ``evaluate_unlocks`` sorts by ``Tier.tier`` ascending itself
  (ties by tier id, which the old query left undefined), whatever order the caller sends.
* A tier that names a skill is blocked, not unlocked, when the check names a different skill or
  none, whatever ``made_by`` is. ``made_by`` is only read once the skill matches.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import Enum

from kirby_campaign.documents import EntityType

#: What a knowledge tier can attach to: every entity type.
TIERABLE: frozenset[EntityType] = frozenset(EntityType)


class TierSource(Enum):
    """Where a tier's information comes from. (Named for the tier: ``KnowledgeSource`` is already
    the book-or-campaign passage of ``knowledge.py``.)"""

    DOCUMENTARY = "documentary"
    TESTIMONIAL = "testimonial"
    INFERENCE = "inference"
    EXTRACTION = "extraction"
    GM_LORE = "gm_lore"


class Confidence(Enum):
    """How far a tier's information can be trusted."""

    DEFINITIVE = "definitive"
    STRONG = "strong"
    SUGGESTIVE = "suggestive"
    SPECULATIVE = "speculative"


class LinkType(Enum):
    """How two tiers relate laterally (a prerequisite is vertical and is not a link)."""

    SEE_ALSO = "see_also"
    CONTRADICTS = "contradicts"
    SUPPORTS = "supports"
    EXTENDS = "extends"
    SAME_EVENT_DIFFERENT_WITNESS = "same_event_different_witness"


class UnlockMethod(Enum):
    """How a tier came to be unlocked. ``evaluate_unlocks`` yields ROLL and GM_GRANT, as the old
    loop did; the other members are the vocabulary the old code allowed and never read."""

    ROLL = "roll"
    GM_GRANT = "gm_grant"
    PREREQUISITE_CASCADE = "prerequisite_cascade"
    RELATIONSHIP = "relationship"
    ITEM = "item"


class BlockReason(Enum):
    """Why a tier stays locked. Declared in the order the gates are evaluated, which is the order
    a blocked tier lists its reasons."""

    SKILL_MISMATCH = "skill_mismatch"
    ROLL_FAILED = "roll_failed"
    PREREQUISITE_TIER = "prerequisite_tier"
    PREREQUISITE_RELATIONSHIP = "prerequisite_relationship"
    PREREQUISITE_ITEM = "prerequisite_item"


class BlankTag(ValueError):
    """A tag with nothing in it once trimmed."""


def normalise_tag(tag: str) -> str:
    """The one form of a tier tag: trimmed and lowercased (the old route's ``strip().lower()``),
    so 'Paper Clip' and ' paper clip' are one tag. A blank tag is refused (``BlankTag``)."""
    if not isinstance(tag, str):
        raise ValueError(f"normalise_tag: {tag!r} is not a str")  # noqa: TRY004
    normal = tag.strip().lower()
    if not normal:
        raise BlankTag("a tag must not be blank")
    return normal


def may_read_tier(*, is_gm: bool, is_active_member: bool, holds_unlock: bool) -> bool:
    """May this person read a knowledge tier? The GM reads every one; an ACTIVE member reads a tier
    whose unlock they hold; anyone else reads none.

    Standing comes first: an unlock held by a person who is no longer an active member (removed, or
    waiting) opens nothing, so the row may stay for audit (kirby-api read the unlock alone, so a
    removed member kept reading; ``test_hole_a_removed_member_with_an_unlock_still_lists_the_tier``).
    """
    for name, value in (("is_gm", is_gm), ("is_active_member", is_active_member),
                        ("holds_unlock", holds_unlock)):
        if not isinstance(value, bool):
            raise ValueError(f"may_read_tier: {name} {value!r} is not a bool")  # noqa: TRY004
    return is_gm or (is_active_member and holds_unlock)


class PrerequisiteCycle(ValueError):
    """A tier's prerequisite chain would lead back to the tier."""


def check_prerequisite(*, tier_id: str, prerequisite_id: str,
                       prerequisites: Mapping[str, str | None]) -> None:
    """Refuse (``PrerequisiteCycle``) a prerequisite that is the tier itself or whose own chain of
    prerequisites leads back to it: a tier in a loop could never unlock. ``prerequisites`` maps each
    tier id of the campaign to the id of its prerequisite (None for none). The old routes checked
    neither. A loop elsewhere in stored data ends the walk; it is not this tier's to refuse."""
    if not isinstance(prerequisites, Mapping):
        raise ValueError(f"check_prerequisite: prerequisites {prerequisites!r} is not a mapping")  # noqa: TRY004
    if prerequisite_id == tier_id:
        raise PrerequisiteCycle(f"tier {tier_id} cannot be its own prerequisite")
    path, seen, here = [tier_id, prerequisite_id], {prerequisite_id}, prerequisites.get(prerequisite_id)
    while here is not None and here not in seen:
        path.append(here)
        if here == tier_id:
            raise PrerequisiteCycle("prerequisites would form a loop: " + " -> ".join(path))
        seen.add(here)
        here = prerequisites.get(here)


@dataclass(frozen=True, kw_only=True)
class Tier:
    """A tier's gates. Ids are strings: the caller states them in one form (a uuid's text)."""

    id: str
    #: The tier's number as stored (0 is common knowledge, higher is harder): the evaluation order.
    tier: int
    #: A skill the roll must be made with; None means no roll gate.
    skill: str | None
    prerequisite_tier_id: str | None
    prerequisite_relationship: str | None
    prerequisite_item_id: str | None

    def __post_init__(self) -> None:
        if not isinstance(self.tier, int) or isinstance(self.tier, bool):
            raise ValueError(f"Tier {self.id!r}: number {self.tier!r} is not an int")  # noqa: TRY004
        # None is "no gate"; a blank string is neither a gate nor nothing, so it is refused (the
        # old code gate-checked "" yet recorded the unlock as a grant).
        for name in ("skill", "prerequisite_relationship"):
            value = getattr(self, name)
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise ValueError(f"Tier {self.id!r}: {name} {value!r} must be None or a "
                                 "non-blank string")


@dataclass(frozen=True, kw_only=True)
class Check:
    """What the caller asserts for this call. ``made_by`` is how far the roll was made by (0 or
    more is a success, negative a failure, None no roll)."""

    skill: str | None
    made_by: int | None
    satisfied_relationships: frozenset[str]
    satisfied_items: frozenset[str]

    def __post_init__(self) -> None:
        # A str here would turn the ``in`` gates into substring matches.
        for name in ("satisfied_relationships", "satisfied_items"):
            if not isinstance(getattr(self, name), frozenset):
                raise ValueError(f"Check: {name} {getattr(self, name)!r} is not a frozenset")  # noqa: TRY004
        if self.made_by is not None and (
                not isinstance(self.made_by, int) or isinstance(self.made_by, bool)):
            raise ValueError(f"Check: made_by {self.made_by!r} is not an int or None")
        if self.skill is not None and not isinstance(self.skill, str):
            raise ValueError(f"Check: skill {self.skill!r} is not a str or None")


@dataclass(frozen=True, kw_only=True)
class Unlock:
    tier_id: str
    method: UnlockMethod


@dataclass(frozen=True, kw_only=True)
class Blocked:
    tier_id: str
    #: Every reason that applies, in ``BlockReason`` declaration order; never empty.
    reasons: tuple[BlockReason, ...]


@dataclass(frozen=True, kw_only=True)
class Unlocks:
    """The newly unlocked tiers and the blocked ones, each in evaluation order. A tier the person
    already held is in neither."""

    unlocked: tuple[Unlock, ...]
    blocked: tuple[Blocked, ...]


def _reasons(tier: Tier, held: set[str], check: Check) -> tuple[BlockReason, ...]:
    reasons: list[BlockReason] = []
    if tier.skill is not None:
        if check.skill != tier.skill:
            reasons.append(BlockReason.SKILL_MISMATCH)
        elif check.made_by is None or check.made_by < 0:
            reasons.append(BlockReason.ROLL_FAILED)
    if tier.prerequisite_tier_id is not None and tier.prerequisite_tier_id not in held:
        reasons.append(BlockReason.PREREQUISITE_TIER)
    if (tier.prerequisite_relationship is not None
            and tier.prerequisite_relationship not in check.satisfied_relationships):
        reasons.append(BlockReason.PREREQUISITE_RELATIONSHIP)
    if (tier.prerequisite_item_id is not None
            and tier.prerequisite_item_id not in check.satisfied_items):
        reasons.append(BlockReason.PREREQUISITE_ITEM)
    return tuple(reasons)


def evaluate_unlocks(tiers: Sequence[Tier], unlocked: frozenset[str], check: Check) -> Unlocks:
    """Which of ``tiers`` this check unlocks, and why the rest stay locked.

    ``unlocked`` is the ids this person already holds (campaign-wide: a prerequisite may sit on
    another entity). ``tiers`` are evaluated in ascending tier number, ties by id, whatever order
    they arrive in; see the module note on cascade.
    A tier unlocked by a skill gate has method ROLL, any other GM_GRANT.
    """
    if isinstance(tiers, (str, bytes)) or not isinstance(tiers, Sequence):
        raise ValueError(f"evaluate_unlocks: tiers {tiers!r} is not a sequence")  # noqa: TRY004
    if not isinstance(unlocked, frozenset):
        raise ValueError(f"evaluate_unlocks: unlocked {unlocked!r} is not a frozenset")  # noqa: TRY004
    if not isinstance(check, Check):
        raise ValueError(f"evaluate_unlocks: {check!r} is not a Check")  # noqa: TRY004
    for tier in tiers:
        if not isinstance(tier, Tier):
            raise ValueError(f"evaluate_unlocks: {tier!r} is not a Tier")  # noqa: TRY004
    held = set(unlocked)
    newly: list[Unlock] = []
    blocked: list[Blocked] = []
    for tier in sorted(tiers, key=lambda t: (t.tier, t.id)):
        if tier.id in held:
            continue
        reasons = _reasons(tier, held, check)
        if reasons:
            blocked.append(Blocked(tier_id=tier.id, reasons=reasons))
            continue
        newly.append(Unlock(
            tier_id=tier.id,
            method=UnlockMethod.ROLL if tier.skill is not None else UnlockMethod.GM_GRANT))
        held.add(tier.id)
    return Unlocks(unlocked=tuple(newly), blocked=tuple(blocked))
