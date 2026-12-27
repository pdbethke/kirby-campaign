"""The campaign log's rules: event kinds, wire format, timing, who must ask.

Spec 2026-11-24 section 4b. The log is the campaign's append-only record of
everything that changes a character, the rules or the table. The EVENTS are
defined here, beside the living world's own events; a service only stores
them (one row per event, payload = ``to_wire``) and never defines one.

WHY A REGISTRY BUILT FROM THE CLASSES. Each event class declares its own
``kind`` and ``format_version``; subclassing ``CampaignEvent`` registers it.
A hand-kept string table would drift from the classes; this cannot, and a
duplicate kind fails at import. A stored row is read back with the pair
(kind, format_version) so an old payload keeps its old reader when a class
changes shape (a new version is a new class registered under the same kind).

NO DEFAULTS. Every field is required, including ``XpOnRegression``: a
regression says refund or forfeit each time (spec section 8, question 2).
Ids are campaign-local text ids, never database keys.

WHY THE TIMING IS A TABLE IN CODE. ``when_it_applies`` says whether an event
that changes a character or the rules waits for the next session or takes
effect immediately, from the campaign's setting. Records of what happened
(a submission, XP, a refusal) are never held back.
"""
from __future__ import annotations

import math
import types
import typing
from collections.abc import Callable, Mapping
from dataclasses import dataclass, fields
from enum import Enum
from types import MappingProxyType
from typing import Any, ClassVar

from kirby_combat import Doubling, GearEconomy

from kirby_campaign._checks import require_text
from kirby_campaign.bible import HouseRules
from kirby_campaign.campaign_roles import CampaignRole
from kirby_campaign.versions import InheritanceMode, PinRefused, check_pin


class AppliesAt(Enum):
    """The campaign setting: when an approved change reaches the table."""

    NEXT_SESSION = "next_session"
    IMMEDIATELY = "immediately"


class Timing(Enum):
    """When one event takes effect."""

    AT_ONCE = "at_once"
    NEXT_SESSION = "next_session"
    IMMEDIATELY = "immediately"


class GmAct(Enum):
    """What a GM may do that the campaign can require a person to approve."""

    AWARD_XP = "award_xp"
    REFUND_XP = "refund_xp"
    APPROVE_VERSION = "approve_version"
    REJECT_VERSION = "reject_version"
    REGRESS = "regress"
    REBASE = "rebase"
    SWITCH_MODE = "switch_mode"
    APPLY_NOW = "apply_now"
    ADD_INSTANCE = "add_instance"
    ADD_TEAM = "add_team"
    RENAME_CAMPAIGN = "rename_campaign"
    ARCHIVE_CAMPAIGN = "archive_campaign"
    WRITE_BIBLE = "write_bible"
    ADD_MEMBER = "add_member"
    REMOVE_MEMBER = "remove_member"
    SET_FIGHT_TERMS = "set_fight_terms"
    SET_PROXY = "set_proxy"


class AuthorKind(Enum):
    PERSON = "person"
    AI_GM = "ai_gm"
    SYSTEM = "system"


class XpOnRegression(Enum):
    """The GM's call on each regression: no default (spec section 8.2)."""

    REFUND = "refund"
    FORFEIT = "forfeit"


@dataclass(frozen=True)
class Author:
    """Who did it: a Zitadel sub or machine id, and what kind of actor."""

    id: str
    kind: AuthorKind

    def __post_init__(self) -> None:
        require_text("Author", id=self.id)
        if not isinstance(self.kind, AuthorKind):
            raise ValueError(f"Author: kind {self.kind!r} is not an AuthorKind")  # noqa: TRY004


def _positive(owner: str, **values: object) -> None:
    for name, v in values.items():
        if not isinstance(v, int) or isinstance(v, bool) or v < 1:
            raise ValueError(f"{owner}: {name} must be an integer of 1 or more, got {v!r}")


_REGISTRY: dict[tuple[str, int], type[CampaignEvent]] = {}
EVENT_TYPES: list[type[CampaignEvent]] = []


class CampaignEvent:
    """Base of every campaign-log event. Subclasses declare ``kind`` and
    ``format_version`` and are registered the moment they are defined."""

    kind: ClassVar[str]
    format_version: ClassVar[int]

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        key = (cls.kind, cls.format_version)
        if key in _REGISTRY:
            raise ValueError(
                f"campaign event kind {cls.kind!r} version {cls.format_version} "
                f"is already registered by {_REGISTRY[key].__name__}")
        _REGISTRY[key] = cls
        EVENT_TYPES.append(cls)


@dataclass(frozen=True)
class VersionSubmitted(CampaignEvent):
    """A player submitted a build as a draft version. ``xp_cost`` comes from
    kirby-cost; any int is allowed (a revision can cost less than before)."""

    kind: ClassVar[str] = "version_submitted"
    format_version: ClassVar[int] = 1
    instance_id: str
    version_number: int
    xp_cost: int

    def __post_init__(self) -> None:
        require_text("VersionSubmitted", instance_id=self.instance_id)
        _positive("VersionSubmitted", version_number=self.version_number)
        if not isinstance(self.xp_cost, int) or isinstance(self.xp_cost, bool):
            raise ValueError(f"VersionSubmitted: xp_cost must be an int, got {self.xp_cost!r}")  # noqa: TRY004


@dataclass(frozen=True)
class VersionApproved(CampaignEvent):
    kind: ClassVar[str] = "version_approved"
    format_version: ClassVar[int] = 1
    instance_id: str
    version_number: int
    base_version: int

    def __post_init__(self) -> None:
        require_text("VersionApproved", instance_id=self.instance_id)
        _positive("VersionApproved", version_number=self.version_number,
                  base_version=self.base_version)


@dataclass(frozen=True)
class VersionRejected(CampaignEvent):
    kind: ClassVar[str] = "version_rejected"
    format_version: ClassVar[int] = 1
    instance_id: str
    version_number: int
    reason: str

    def __post_init__(self) -> None:
        require_text("VersionRejected", instance_id=self.instance_id, reason=self.reason)
        _positive("VersionRejected", version_number=self.version_number)


@dataclass(frozen=True)
class VersionRegressed(CampaignEvent):
    """An earlier version was republished. ``xp`` is required: refund or forfeit."""

    kind: ClassVar[str] = "version_regressed"
    format_version: ClassVar[int] = 1
    instance_id: str
    republished_number: int
    xp: XpOnRegression

    def __post_init__(self) -> None:
        require_text("VersionRegressed", instance_id=self.instance_id)
        _positive("VersionRegressed", republished_number=self.republished_number)
        if not isinstance(self.xp, XpOnRegression):
            raise ValueError(f"VersionRegressed: xp {self.xp!r} is not an XpOnRegression")  # noqa: TRY004


@dataclass(frozen=True)
class DraftRebased(CampaignEvent):
    """A draft version was re-aimed at the base version its instance reads now (plan 2b-4 Task
    10, Q2): its stored edits re-applied over ``to_base_version`` and re-costed by kirby-cost, so
    ``xp_cost`` is the new cost (any int, as ``VersionSubmitted``'s). A record, like the
    submission it repeats, and no GM act."""

    kind: ClassVar[str] = "draft_rebased"
    format_version: ClassVar[int] = 1
    instance_id: str
    version_number: int
    from_base_version: int
    to_base_version: int
    xp_cost: int

    def __post_init__(self) -> None:
        require_text("DraftRebased", instance_id=self.instance_id)
        _positive("DraftRebased", version_number=self.version_number,
                  from_base_version=self.from_base_version,
                  to_base_version=self.to_base_version)
        if self.from_base_version == self.to_base_version:
            raise ValueError(f"DraftRebased: from and to are both base version "
                             f"{self.to_base_version}")
        if not isinstance(self.xp_cost, int) or isinstance(self.xp_cost, bool):
            raise ValueError(f"DraftRebased: xp_cost must be an int, got {self.xp_cost!r}")  # noqa: TRY004


@dataclass(frozen=True)
class XpAwardedV1(CampaignEvent):
    """An award as 0.4.0 defined it: positive, with no session. NEVER WRITTEN since 0.5.0 (the
    ``XpAwarded`` below replaced it); kept so an entry stored under format_version 1 still reads
    (the registry reads a stored row by its kind AND version)."""

    kind: ClassVar[str] = "xp_awarded"
    format_version: ClassVar[int] = 1
    instance_id: str
    amount: int
    reason: str

    def __post_init__(self) -> None:
        require_text("XpAwarded", instance_id=self.instance_id, reason=self.reason)
        _positive("XpAwarded", amount=self.amount)


@dataclass(frozen=True)
class XpAwarded(CampaignEvent):
    """XP entered an instance's ledger: ``amount`` is a non-zero int (a negative one is a clawback,
    CHR 7.5's adjustment; ``xp_ledger.kind_of`` names which), ``session_id`` the session it was
    earned in, or None.

    Format version 2: version 1 allowed only a positive amount and had no session (XpAwardedV1,
    read-only). The ids are campaign-local text ids, as every event's are."""

    kind: ClassVar[str] = "xp_awarded"
    format_version: ClassVar[int] = 2
    instance_id: str
    amount: int
    reason: str
    session_id: str | None

    def __post_init__(self) -> None:
        require_text("XpAwarded", instance_id=self.instance_id, reason=self.reason)
        if (not isinstance(self.amount, int) or isinstance(self.amount, bool)
                or self.amount == 0):
            raise ValueError(f"XpAwarded: amount must be a non-zero integer, got {self.amount!r}")
        if self.session_id is not None:
            require_text("XpAwarded", session_id=self.session_id)


@dataclass(frozen=True)
class XpRefunded(CampaignEvent):
    kind: ClassVar[str] = "xp_refunded"
    format_version: ClassVar[int] = 1
    instance_id: str
    amount: int
    reason: str

    def __post_init__(self) -> None:
        require_text("XpRefunded", instance_id=self.instance_id, reason=self.reason)
        _positive("XpRefunded", amount=self.amount)


@dataclass(frozen=True)
class Rebased(CampaignEvent):
    kind: ClassVar[str] = "rebased"
    format_version: ClassVar[int] = 1
    instance_id: str
    from_base_version: int
    to_base_version: int

    def __post_init__(self) -> None:
        require_text("Rebased", instance_id=self.instance_id)
        _positive("Rebased", from_base_version=self.from_base_version,
                  to_base_version=self.to_base_version)


@dataclass(frozen=True)
class ModeSwitched(CampaignEvent):
    """``instance_id`` None is the campaign's own mode (and then ``to`` is
    required: a campaign always has one); ``to`` None sends an instance back
    to inheriting the campaign's.

    ``pin`` is the base version a switch of an instance to PINNED pins it to,
    and None otherwise (``versions.check_pin``; a campaign has no pin). It is
    in the event, not only in the row it ends up in, so the log alone says what
    a switch queued for the next session will do (spec 4b: the log is the
    table's changelog)."""

    kind: ClassVar[str] = "mode_switched"
    format_version: ClassVar[int] = 1
    instance_id: str | None
    to: InheritanceMode | None
    pin: int | None

    def __post_init__(self) -> None:
        if self.instance_id is not None:
            require_text("ModeSwitched", instance_id=self.instance_id)
        if self.to is not None and not isinstance(self.to, InheritanceMode):
            raise ValueError(f"ModeSwitched: to {self.to!r} is not an InheritanceMode")
        if self.instance_id is None:
            if self.to is None:
                raise ValueError("ModeSwitched: the campaign's mode needs a value (to is required)")
            if self.pin is not None:
                raise PinRefused(f"ModeSwitched: a campaign has a mode and no pin, got pin "
                                 f"{self.pin!r}")
            return
        check_pin(self.to, self.pin)


@dataclass(frozen=True)
class ChangeAppliedNow(CampaignEvent):
    kind: ClassVar[str] = "change_applied_now"
    format_version: ClassVar[int] = 1
    entry_sequence: int

    def __post_init__(self) -> None:
        _positive("ChangeAppliedNow", entry_sequence=self.entry_sequence)


@dataclass(frozen=True)
class AiGmActApproved(CampaignEvent):
    kind: ClassVar[str] = "ai_gm_act_approved"
    format_version: ClassVar[int] = 1
    entry_sequence: int

    def __post_init__(self) -> None:
        _positive("AiGmActApproved", entry_sequence=self.entry_sequence)


@dataclass(frozen=True)
class AiGmActRefused(CampaignEvent):
    kind: ClassVar[str] = "ai_gm_act_refused"
    format_version: ClassVar[int] = 1
    entry_sequence: int
    reason: str

    def __post_init__(self) -> None:
        _positive("AiGmActRefused", entry_sequence=self.entry_sequence)
        require_text("AiGmActRefused", reason=self.reason)


@dataclass(frozen=True)
class InstanceAddedV1(CampaignEvent):
    """An add as 0.9.0 and before defined it: the build's experience (``baseline_xp``) entered the
    ledger with the character, whoever added it. NEVER WRITTEN since 0.10.0 (``InstanceAdded``
    below replaced it); kept so an entry stored under format_version 1 still reads."""

    kind: ClassVar[str] = "instance_added"
    format_version: ClassVar[int] = 1
    instance_id: str
    base_id: str
    pin: int | None
    baseline_xp: int

    def __post_init__(self) -> None:
        require_text("InstanceAdded", instance_id=self.instance_id, base_id=self.base_id)
        if self.pin is not None:
            _positive("InstanceAdded", pin=self.pin)
        _whole("InstanceAdded", baseline_xp=self.baseline_xp)


def _whole(owner: str, **values: object) -> None:
    for name, v in values.items():
        if not isinstance(v, int) or isinstance(v, bool):
            raise ValueError(f"{owner}: {name} must be an int, got {v!r}")  # noqa: TRY004


@dataclass(frozen=True)
class InstanceAdded(CampaignEvent):
    """A character (``base_id``, a codex id) was brought to the campaign as ``instance_id``.
    AT_ONCE: admitting a character changes no rule and no build, so it does not wait for the
    session; its act is ``ADD_INSTANCE``, so an AI GM's add can still wait for a person.

    ``claimed_xp`` is the experience the build states: what its file says it earned elsewhere, a
    claim and not a fact of this campaign. ``credited_xp`` is what enters the campaign's ledger,
    0 up to the claim, stated by the GM who added it. **None: no GM has decided yet** (a player's
    add of a character that claims experience). The entry is then ``is_undecided``: the character
    is in the campaign only once a GM admits it (``InstanceAdmitted``, which states the credit),
    and never if a GM turns it away (Peter, 2026-12-26). A character that claims none leaves
    nothing to decide, so its credit is 0 and never None.

    ``pin`` is the base version the instance reads in a PINNED campaign (None in a LIVE one). Pin
    and claim are read when the add is made and are IN the entry, so that what a GM decides, and
    what admission does, is the log alone: the consumer applying it has no codex to ask.

    Format version 2: version 1 credited the build's experience unasked (InstanceAddedV1)."""

    kind: ClassVar[str] = "instance_added"
    format_version: ClassVar[int] = 2
    instance_id: str
    base_id: str
    pin: int | None
    claimed_xp: int
    credited_xp: int | None

    def __post_init__(self) -> None:
        require_text("InstanceAdded", instance_id=self.instance_id, base_id=self.base_id)
        if self.pin is not None:
            _positive("InstanceAdded", pin=self.pin)
        _whole("InstanceAdded", claimed_xp=self.claimed_xp)
        if self.credited_xp is None:
            if self.claimed_xp <= 0:
                raise ValueError("InstanceAdded: credited_xp must be 0, not None: the character "
                                 f"claims {self.claimed_xp} XP, so there is nothing to decide")
            return
        _whole("InstanceAdded", credited_xp=self.credited_xp)
        if not 0 <= self.credited_xp <= max(self.claimed_xp, 0):
            raise ValueError(f"InstanceAdded: credited_xp must be 0 to the {self.claimed_xp} XP "
                             f"claimed, got {self.credited_xp}")


@dataclass(frozen=True)
class InstanceAdmitted(CampaignEvent):
    """A GM let in the character whose add (entry ``entry_sequence``) was undecided, and credited
    it ``credited_xp`` of the experience it claims (0: none; ``xp_ledger.check_credit`` holds it
    to the claim, which is the add's). A control kind, like ``ChangeAppliedNow``: its effect is on
    the entry it names. A GM act, so an AI GM's decision can itself wait for a person."""

    kind: ClassVar[str] = "instance_admitted"
    format_version: ClassVar[int] = 1
    entry_sequence: int
    credited_xp: int

    def __post_init__(self) -> None:
        _positive("InstanceAdmitted", entry_sequence=self.entry_sequence)
        _whole("InstanceAdmitted", credited_xp=self.credited_xp)
        if self.credited_xp < 0:
            raise ValueError(
                f"InstanceAdmitted: credited_xp may not be negative, got {self.credited_xp}")


@dataclass(frozen=True)
class InstanceTurnedAway(CampaignEvent):
    """A GM turned away the character whose add (entry ``entry_sequence``) was undecided: the add
    never takes effect. A control kind and a GM act, like ``InstanceAdmitted``."""

    kind: ClassVar[str] = "instance_turned_away"
    format_version: ClassVar[int] = 1
    entry_sequence: int
    reason: str

    def __post_init__(self) -> None:
        _positive("InstanceTurnedAway", entry_sequence=self.entry_sequence)
        require_text("InstanceTurnedAway", reason=self.reason)


@dataclass(frozen=True)
class TeamAdded(CampaignEvent):
    """A team (``team_def_id``, a codex id) was admitted to the campaign as ``instance_id``.
    AT_ONCE like ``InstanceAdded``: admitting a team changes no rule and no build; its act is
    ``ADD_TEAM``, so an AI GM's add can still wait for a person."""

    kind: ClassVar[str] = "team_added"
    format_version: ClassVar[int] = 1
    instance_id: str
    team_def_id: str

    def __post_init__(self) -> None:
        require_text("TeamAdded", instance_id=self.instance_id, team_def_id=self.team_def_id)


@dataclass(frozen=True)
class ChangeWithdrawn(CampaignEvent):
    """The person who submitted a pending entry took it back (``may_withdraw``). A control
    kind, like ``AiGmActRefused``: a record, AT_ONCE, and not itself a GM act."""

    kind: ClassVar[str] = "change_withdrawn"
    format_version: ClassVar[int] = 1
    entry_sequence: int
    reason: str

    def __post_init__(self) -> None:
        _positive("ChangeWithdrawn", entry_sequence=self.entry_sequence)
        require_text("ChangeWithdrawn", reason=self.reason)


@dataclass(frozen=True)
class CampaignRenamed(CampaignEvent):
    """The campaign's name became ``name``. AT_ONCE; act ``RENAME_CAMPAIGN``."""

    kind: ClassVar[str] = "campaign_renamed"
    format_version: ClassVar[int] = 1
    name: str

    def __post_init__(self) -> None:
        require_text("CampaignRenamed", name=self.name)


@dataclass(frozen=True)
class CampaignArchived(CampaignEvent):
    """The campaign was archived. AT_ONCE; act ``ARCHIVE_CAMPAIGN``."""

    kind: ClassVar[str] = "campaign_archived"
    format_version: ClassVar[int] = 1


@dataclass(frozen=True)
class CampaignRestored(CampaignEvent):
    """An archived campaign was restored (made active again). AT_ONCE and no GM act: restoring is
    a person's (``may_restore_campaign``), so an AI GM never does it and no policy can gate it."""

    kind: ClassVar[str] = "campaign_restored"
    format_version: ClassVar[int] = 1


class BibleField(Enum):
    """The campaign bible's writable fields: the keys of a ``BibleWritten``. ``source_documents``
    was dropped in 0.7.0 (plan 2b-3, D4): nothing wrote it."""

    TONE = "tone"
    ERA = "era"
    SETTING_SUMMARY = "setting_summary"
    HOUSE_RULES = "house_rules"
    STYLE_EXAMPLES = "style_examples"
    FORBIDDEN_TOPICS = "forbidden_topics"
    TONAL_TOUCHSTONES = "tonal_touchstones"
    SOURCE_CODEX_BOOK_IDS = "source_codex_book_ids"


def _json_safe(value: Any) -> bool:
    """A JSON value: None, a str, an int, a bool, a FINITE float, or a list or str-keyed object of
    them. NaN and infinity are refused: JSON has no such number and JSONB rejects them."""
    if isinstance(value, float):
        return math.isfinite(value)
    if value is None or isinstance(value, str | int | bool):
        return True
    if isinstance(value, list):
        return all(_json_safe(v) for v in value)
    if isinstance(value, dict):
        return all(isinstance(k, str) and _json_safe(v) for k, v in value.items())
    return False


@dataclass(frozen=True)
class BibleWritten(CampaignEvent):
    """The campaign's bible was written: ``changes`` names each field written and its new value
    (None clears a nullable field). The text travels in the log entry, so a write an AI GM's
    policy holds for a person can be applied from the entry when approved; the payload is JSON
    by the log's settled exception, as ``CampaignRenamed`` carries its name. Ids are text.
    AT_ONCE; act ``WRITE_BIBLE``.

    ``HOUSE_RULES`` holds a ``HouseRules`` (never None: cleared house rules are a ``HouseRules``
    with every rule unstated, the same state as the service's NULL columns and no prohibition
    rows) and travels as ``HouseRules.to_wire()``.

    Format version 2 (0.7.0, plan 2b-3): version 1 carried house rules as free JSON and had
    ``source_documents``. No reader is kept for it (Day 0, nothing is live); unlike
    ``XpAwardedV1`` it would need the dropped field kept in a second vocabulary. The log is
    append-only, so the service migration refuses a stored version-1 entry rather than rewriting
    it."""

    kind: ClassVar[str] = "bible_written"
    format_version: ClassVar[int] = 2
    changes: Mapping[BibleField, Any]
    #: Fields whose value is read off the wire by its own reader, not taken as plain JSON.
    wire_readers: ClassVar[Mapping[BibleField, Callable[[Any], Any]]] = MappingProxyType(
        {BibleField.HOUSE_RULES: HouseRules.from_wire})

    def __post_init__(self) -> None:
        if not isinstance(self.changes, Mapping) or not self.changes:
            raise ValueError("BibleWritten: changes must be a non-empty mapping of BibleField")
        if not all(isinstance(k, BibleField) for k in self.changes):
            raise ValueError("BibleWritten: every key of changes must be a BibleField")
        rules = self.changes.get(BibleField.HOUSE_RULES, ...)
        if rules is not ... and not isinstance(rules, HouseRules):
            raise ValueError(
                f"BibleWritten: house_rules must be a HouseRules (every rule None clears them), "
                f"not {rules!r}")
        bad = [k.value for k, v in self.changes.items()
               if k is not BibleField.HOUSE_RULES and not _json_safe(v)]
        if bad:
            raise ValueError(f"BibleWritten: changes {bad} are not JSON values")
        object.__setattr__(self, "changes", MappingProxyType(dict(self.changes)))


@dataclass(frozen=True)
class MemberAdded(CampaignEvent):
    """``holder_sub`` was added to the campaign as ``role``. AT_ONCE; act ``ADD_MEMBER``, so an
    AI GM's add waits for a person as a PENDING member (``MemberStatus.PENDING``)."""

    kind: ClassVar[str] = "member_added"
    format_version: ClassVar[int] = 1
    holder_sub: str
    role: CampaignRole

    def __post_init__(self) -> None:
        require_text("MemberAdded", holder_sub=self.holder_sub)
        if not isinstance(self.role, CampaignRole):
            raise ValueError(f"MemberAdded: role {self.role!r} is not a CampaignRole")  # noqa: TRY004


@dataclass(frozen=True)
class MemberRemoved(CampaignEvent):
    """``holder_sub`` was removed from the campaign. AT_ONCE; act ``REMOVE_MEMBER``."""

    kind: ClassVar[str] = "member_removed"
    format_version: ClassVar[int] = 1
    holder_sub: str

    def __post_init__(self) -> None:
        require_text("MemberRemoved", holder_sub=self.holder_sub)


@dataclass(frozen=True)
class AppliesAtSet(CampaignEvent):
    """The campaign's ``AppliesAt`` setting became ``applies_at``. A setting is a person's
    (``may_change_settings``): AT_ONCE and no GM act, so no AI GM approval policy can gate it."""

    kind: ClassVar[str] = "applies_at_set"
    format_version: ClassVar[int] = 1
    applies_at: AppliesAt

    def __post_init__(self) -> None:
        if not isinstance(self.applies_at, AppliesAt):
            raise ValueError(  # noqa: TRY004
                f"AppliesAtSet: applies_at {self.applies_at!r} is not an AppliesAt")


@dataclass(frozen=True)
class AiGmApprovalsSet(CampaignEvent):
    """The set of GM acts an AI GM needs a person's approval for became ``acts`` (empty: none).
    A setting, so a person's (``may_change_settings``): AT_ONCE and no GM act."""

    kind: ClassVar[str] = "ai_gm_approvals_set"
    format_version: ClassVar[int] = 1
    acts: frozenset[GmAct]

    def __post_init__(self) -> None:
        if not isinstance(self.acts, frozenset) or not all(isinstance(a, GmAct) for a in self.acts):
            raise ValueError(
                f"AiGmApprovalsSet: acts {self.acts!r} is not a frozenset of GmAct")


@dataclass(frozen=True)
class FightTermsSet(CampaignEvent):
    """The campaign's part of a fight's terms became ``gear_economy`` and ``doubling``: what every
    fight it creates states for kirby-combat's ``FightTerms.gear`` and ``FightTerms.doubling``
    (plan 3, Q5). Both stated each time, whole. The classes ``FightTerms`` takes, from
    kirby-combat's import surface (kirby-cost's own, never copies), so the campaign, the fight and
    the build engine read one vocabulary.

    A GM act (``SET_FIGHT_TERMS``), so an AI GM's change can wait for a person, and AT_ONCE: a
    fight pins its terms when it is created, so a change never reaches a fight already running,
    and holding it for the next session would only make the next fight use the old ones (a bible
    write, which carries the house rules, is AT_ONCE for the same reason)."""

    kind: ClassVar[str] = "fight_terms_set"
    format_version: ClassVar[int] = 1
    gear_economy: GearEconomy
    doubling: Doubling

    def __post_init__(self) -> None:
        if not isinstance(self.gear_economy, GearEconomy):
            raise ValueError(  # noqa: TRY004
                f"FightTermsSet: gear_economy {self.gear_economy!r} is not a GearEconomy")
        if not isinstance(self.doubling, Doubling):
            raise ValueError(  # noqa: TRY004
                f"FightTermsSet: doubling {self.doubling!r} is not a Doubling")


@dataclass(frozen=True)
class GearListSet(CampaignEvent):
    """A money campaign's gear list became ``items``, whole (plan 3b item 17; modern-arsenal spec,
    step 2b: the list lives in the campaign database). kirby-cost's ``judge`` takes the GM's list
    to judge a money campaign's builds (``Gear``), and each item is either a kirby-arsenal item,
    unchanged, or a GM's own (Peter, 2026-12-02). This package may not import kirby-cost
    (``tests/test_independence.py``), so it reads nothing inside an item: each is a JSON object as
    the campaign service's wire states it, and the payload is JSON by the log's settled exception,
    as ``BibleWritten`` carries its text. The list travels in the entry so a change an AI GM's
    policy holds for a person is applied from the entry once approved. An empty tuple is a list
    with nothing on it, stated.

    The act is ``SET_FIGHT_TERMS``: the economy and its list are one thing, the campaign's gear,
    so a policy that holds an AI GM's change of the economy holds its list too (a new act would
    let a GM gate one and not the other). AT_ONCE, as the economy and the bible's house rules:
    the list binds a version when it is judged, so holding it for the next session would only
    judge the next versions by the old one."""

    kind: ClassVar[str] = "gear_list_set"
    format_version: ClassVar[int] = 1
    items: tuple[dict[str, Any], ...]

    def __post_init__(self) -> None:
        if not isinstance(self.items, tuple):
            raise ValueError(  # noqa: TRY004
                f"GearListSet: items must be a tuple of JSON objects, not {self.items!r}")
        bad = [i for i, item in enumerate(self.items)
               if not isinstance(item, dict) or not _json_safe(item)]
        if bad:
            raise ValueError(f"GearListSet: items {bad} are not JSON objects")


@dataclass(frozen=True)
class ProxySettingSet(CampaignEvent):
    """The campaign's player-AI-proxy setting became ``enabled`` with ``seat`` (player-AI-proxy
    spec: the GM switches proxies on and names the seat, or off). ``seat`` is required and
    non-blank when enabled and None when not: a seat with proxies off, or proxies on with no seat,
    would be a state the fight could not pin.

    A GM act (``SET_PROXY``), so an AI GM's change can wait for a person, and AT_ONCE, in the shape
    of ``FightTermsSet``: a fight pins the seat when it is created, so a change reaches the next
    fight and never one already running."""

    kind: ClassVar[str] = "proxy_setting_set"
    format_version: ClassVar[int] = 1
    enabled: bool
    seat: str | None

    def __post_init__(self) -> None:
        if not isinstance(self.enabled, bool):
            raise ValueError(f"ProxySettingSet: enabled {self.enabled!r} is not a bool")  # noqa: TRY004
        if self.enabled:
            if not isinstance(self.seat, str) or not self.seat.strip():
                raise ValueError("ProxySettingSet: a seat is required when proxies are enabled")
        elif self.seat is not None:
            raise ValueError(
                f"ProxySettingSet: proxies are off, so seat must be None, not {self.seat!r}")


# ---- wire format -----------------------------------------------------------

def _enum_of(hint: Any) -> type[Enum] | None:
    """The Enum a field hint names (``E`` or ``E | None``), else None."""
    args = typing.get_args(hint) if isinstance(hint, types.UnionType) else (hint,)
    for a in args:
        if isinstance(a, type) and issubclass(a, Enum):
            return a
    return None


def to_wire(event: CampaignEvent) -> dict[str, Any]:
    """The event's JSON-safe payload: enums by value, ints and strs as they are."""
    out: dict[str, Any] = {}
    for f in fields(event):  # type: ignore[arg-type]
        v = getattr(event, f.name)
        if isinstance(v, frozenset):
            out[f.name] = sorted(m.value for m in v)
        elif isinstance(v, tuple):
            out[f.name] = list(v)
        elif isinstance(v, Mapping):
            out[f.name] = {k.value: x.to_wire() if isinstance(x, HouseRules) else x
                           for k, x in v.items()}
        else:
            out[f.name] = v.value if isinstance(v, Enum) else v
    return out


def from_wire(kind: str, format_version: int, payload: dict[str, Any]) -> CampaignEvent:
    """Rebuild an event exactly. Unknown kind/version, a missing or an extra
    field all raise ValueError naming what was wrong."""
    cls = _REGISTRY.get((kind, format_version))
    if cls is None:
        raise ValueError(f"unknown campaign event kind {kind!r} format_version {format_version!r}")
    hints = typing.get_type_hints(cls)
    names = [f.name for f in fields(cls)]
    missing = [n for n in names if n not in payload]
    extra = [k for k in payload if k not in names]
    if missing or extra:
        raise ValueError(f"{kind} v{format_version}: missing {missing}, unexpected {extra}")
    values: dict[str, Any] = {}
    for n in names:
        raw = payload[n]
        hint = hints[n]
        if typing.get_origin(hint) is frozenset:
            (member,) = typing.get_args(hint)
            if not isinstance(raw, list):
                raise ValueError(f"{kind} v{format_version}: {n} must be a list, got {raw!r}")
            values[n] = frozenset(member(r) for r in raw)
            continue
        if typing.get_origin(hint) is tuple:
            if not isinstance(raw, list):
                raise ValueError(f"{kind} v{format_version}: {n} must be a list, got {raw!r}")
            values[n] = tuple(raw)
            continue
        if typing.get_origin(hint) is Mapping:
            key_enum = typing.get_args(hint)[0]
            if not isinstance(raw, dict):
                raise ValueError(f"{kind} v{format_version}: {n} must be an object, got {raw!r}")
            unknown = [k for k in raw if k not in {m.value for m in key_enum}]
            if unknown:
                raise ValueError(f"{kind} v{format_version}: {n} names unknown fields {unknown}")
            readers = getattr(cls, "wire_readers", {})
            values[n] = {key_enum(k): readers[key_enum(k)](x) if key_enum(k) in readers else x
                         for k, x in raw.items()}
            continue
        enum = _enum_of(hint)
        values[n] = enum(raw) if enum is not None and raw is not None else raw
    return cls(**values)


# ---- timing and approval ---------------------------------------------------

#: Per kind: True = changes a character or the rules, so it follows the
#: campaign's AppliesAt setting; False = a record of what happened, AT_ONCE.
#: Explicit for every class: a new kind without an entry fails at import.
_FOLLOWS_SETTING: dict[type[CampaignEvent], bool] = {
    VersionSubmitted: False,
    VersionApproved: True,
    VersionRejected: False,
    VersionRegressed: True,
    DraftRebased: False,
    XpAwardedV1: False,
    XpAwarded: False,
    XpRefunded: False,
    Rebased: True,
    ModeSwitched: True,
    ChangeAppliedNow: False,
    AiGmActApproved: False,
    AiGmActRefused: False,
    InstanceAddedV1: False,
    InstanceAdded: False,
    InstanceAdmitted: False,
    InstanceTurnedAway: False,
    TeamAdded: False,
    ChangeWithdrawn: False,
    CampaignRenamed: False,
    CampaignArchived: False,
    CampaignRestored: False,
    BibleWritten: False,
    MemberAdded: False,
    MemberRemoved: False,
    AppliesAtSet: False,
    AiGmApprovalsSet: False,
    FightTermsSet: False,
    GearListSet: False,
    ProxySettingSet: False,
}

#: Per kind: the GM acts its event records (empty: not a GM act). Explicit for every class: a
#: new kind without an entry fails at import.
_ACTS: dict[type[CampaignEvent], frozenset[GmAct]] = {
    VersionSubmitted: frozenset(),
    VersionApproved: frozenset({GmAct.APPROVE_VERSION}),
    VersionRejected: frozenset({GmAct.REJECT_VERSION}),
    VersionRegressed: frozenset({GmAct.REGRESS}),
    DraftRebased: frozenset(),
    XpAwardedV1: frozenset({GmAct.AWARD_XP}),
    XpAwarded: frozenset({GmAct.AWARD_XP}),
    XpRefunded: frozenset({GmAct.REFUND_XP}),
    Rebased: frozenset({GmAct.REBASE}),
    ModeSwitched: frozenset({GmAct.SWITCH_MODE}),
    ChangeAppliedNow: frozenset({GmAct.APPLY_NOW}),
    AiGmActApproved: frozenset(),
    AiGmActRefused: frozenset(),
    InstanceAddedV1: frozenset({GmAct.ADD_INSTANCE}),
    InstanceAdded: frozenset({GmAct.ADD_INSTANCE}),
    InstanceAdmitted: frozenset({GmAct.ADD_INSTANCE}),
    InstanceTurnedAway: frozenset({GmAct.ADD_INSTANCE}),
    TeamAdded: frozenset({GmAct.ADD_TEAM}),
    ChangeWithdrawn: frozenset(),
    CampaignRenamed: frozenset({GmAct.RENAME_CAMPAIGN}),
    CampaignArchived: frozenset({GmAct.ARCHIVE_CAMPAIGN}),
    CampaignRestored: frozenset(),
    BibleWritten: frozenset({GmAct.WRITE_BIBLE}),
    MemberAdded: frozenset({GmAct.ADD_MEMBER}),
    MemberRemoved: frozenset({GmAct.REMOVE_MEMBER}),
    AppliesAtSet: frozenset(),
    AiGmApprovalsSet: frozenset(),
    FightTermsSet: frozenset({GmAct.SET_FIGHT_TERMS}),
    GearListSet: frozenset({GmAct.SET_FIGHT_TERMS}),
    ProxySettingSet: frozenset({GmAct.SET_PROXY}),
}

#: A regression's XP choice is a GM act of its own: refunding the spent XP is REFUND_XP (spec
#: section 8.2), so a refunding regression records two acts and a campaign that asks a person
#: to approve an AI GM's refunds gates it even when regressing alone needs no one. Forfeiting
#: gives nothing back and adds no act. Explicit for every member: one without an entry fails at
#: import.
_REGRESSION_ACTS: dict[XpOnRegression, frozenset[GmAct]] = {
    XpOnRegression.REFUND: frozenset({GmAct.REFUND_XP}),
    XpOnRegression.FORFEIT: frozenset(),
}


def _check_regression_acts(table: dict[XpOnRegression, frozenset[GmAct]]) -> None:
    missing = [m.name for m in XpOnRegression if m not in table]
    if missing:
        raise ValueError(f"XpOnRegression members without an acts entry: {missing}")


_check_regression_acts(_REGRESSION_ACTS)


def _check_covered(types_: list[type[CampaignEvent]], acts: dict, timing: dict) -> None:
    """Every registered event class needs an acts entry and a timing entry."""
    for table, what in ((acts, "acts"), (timing, "timing")):
        missing = [t.__name__ for t in types_ if t not in table]
        if missing:
            raise ValueError(f"campaign events without a {what} entry: {missing}")


_check_covered(EVENT_TYPES, _ACTS, _FOLLOWS_SETTING)


def when_it_applies(event: CampaignEvent, setting: AppliesAt) -> Timing:
    if not isinstance(setting, AppliesAt):
        raise ValueError(f"when_it_applies: setting {setting!r} is not an AppliesAt")  # noqa: TRY004
    try:
        follows = _FOLLOWS_SETTING[type(event)]
    except KeyError:
        raise ValueError(f"when_it_applies: {type(event).__name__} has no timing entry") from None
    if not follows:
        return Timing.AT_ONCE
    return Timing.NEXT_SESSION if setting is AppliesAt.NEXT_SESSION else Timing.IMMEDIATELY


def acts_of(event: CampaignEvent) -> frozenset[GmAct]:
    """The GM acts this event records; empty when it is not a GM act. A regression adds the
    acts of its XP choice (``_REGRESSION_ACTS``); an add or an admission that credits experience is
    an ``AWARD_XP`` too, so an AI GM who may not award XP on its own may not credit any either."""
    try:
        acts = _ACTS[type(event)]
    except KeyError:
        raise ValueError(f"acts_of: {type(event).__name__} has no acts entry") from None
    if isinstance(event, VersionRegressed):
        acts = acts | _REGRESSION_ACTS[event.xp]
    if isinstance(event, InstanceAdded | InstanceAdmitted) and event.credited_xp:
        acts = acts | {GmAct.AWARD_XP}
    return acts


def is_undecided(event: CampaignEvent) -> bool:
    """Whether the event leaves its GM a decision: an add whose credit is None (``InstanceAdded``).
    Nothing but the decision makes such an entry take effect (``takes_effect``)."""
    return isinstance(event, InstanceAdded) and event.credited_xp is None


@dataclass(frozen=True)
class RegressionXp:
    """What a regression does with XP once it takes effect: at most one is non-zero."""

    refunded: int
    forfeited: int


def regression_xp(*, xp: XpOnRegression, published_cost: int | None,
                  republished_cost: int) -> RegressionXp:
    """The XP consequence of a regression (spec 8.2): the published version's xp_cost (0 when
    none is published) less the republished one's, refunded or forfeited as the GM said, and
    only when it is positive; a regression to a costlier version records nothing."""
    if not isinstance(xp, XpOnRegression):
        raise ValueError(f"regression_xp: xp {xp!r} is not an XpOnRegression")  # noqa: TRY004
    for name, value in (("published_cost", published_cost),
                        ("republished_cost", republished_cost)):
        if name == "published_cost" and value is None:
            continue
        if not isinstance(value, int) or isinstance(value, bool):
            raise ValueError(f"regression_xp: {name} must be an int, got {value!r}")  # noqa: TRY004
    difference = (0 if published_cost is None else published_cost) - republished_cost
    if difference <= 0:
        return RegressionXp(refunded=0, forfeited=0)
    if xp is XpOnRegression.REFUND:
        return RegressionXp(refunded=difference, forfeited=0)
    if xp is XpOnRegression.FORFEIT:
        return RegressionXp(refunded=0, forfeited=difference)
    raise ValueError(f"regression_xp: no consequence for {xp!r}")


def needs_person(author: Author, acts: frozenset[GmAct], policy: frozenset[GmAct]) -> bool:
    """True only for an AI GM author when ANY of the acts its event records (``acts_of``) is one
    the campaign says a person must approve."""
    if not isinstance(acts, frozenset) or not all(isinstance(a, GmAct) for a in acts):
        raise ValueError(f"needs_person: acts must be a frozenset of GmAct (acts_of), got "
                         f"{acts!r}")
    return author.kind is AuthorKind.AI_GM and bool(acts & policy)


# ---- does an entry take effect now -----------------------------------------

class Trigger(Enum):
    """What just happened to a stored entry that might make it take effect."""

    APPENDED = "appended"                # it was recorded
    SESSION_STARTED = "session_started"  # the GM started a session
    APPLY_NOW = "apply_now"              # the GM applied this one queued change now
    PERSON_APPROVED = "person_approved"  # a person approved the AI GM's act it records
    GM_DECIDED = "gm_decided"            # a GM decided what the entry left undecided


#: (trigger, timing) -> takes effect, once no person's approval is outstanding. A person's
#: approval lifts only the person gate: the entry then follows its timing, so an approved
#: NEXT_SESSION entry still waits for the session (plan 2a ruling A). The GM's apply-now is
#: the one trigger that overrides the timing (spec 4b: "the GM can apply one queued change
#: now"). Explicit for every pair: a new Trigger or Timing without its entries fails at import.
_TAKES_EFFECT: dict[tuple[Trigger, Timing], bool] = {
    (Trigger.APPENDED, Timing.AT_ONCE): True,
    (Trigger.APPENDED, Timing.IMMEDIATELY): True,
    (Trigger.APPENDED, Timing.NEXT_SESSION): False,
    (Trigger.SESSION_STARTED, Timing.AT_ONCE): False,
    (Trigger.SESSION_STARTED, Timing.IMMEDIATELY): False,
    (Trigger.SESSION_STARTED, Timing.NEXT_SESSION): True,
    (Trigger.APPLY_NOW, Timing.AT_ONCE): True,
    (Trigger.APPLY_NOW, Timing.IMMEDIATELY): True,
    (Trigger.APPLY_NOW, Timing.NEXT_SESSION): True,
    (Trigger.PERSON_APPROVED, Timing.AT_ONCE): True,
    (Trigger.PERSON_APPROVED, Timing.IMMEDIATELY): True,
    (Trigger.PERSON_APPROVED, Timing.NEXT_SESSION): False,
    (Trigger.GM_DECIDED, Timing.AT_ONCE): True,
    (Trigger.GM_DECIDED, Timing.IMMEDIATELY): True,
    (Trigger.GM_DECIDED, Timing.NEXT_SESSION): False,
}


def _check_effect_table(table: dict[tuple[Trigger, Timing], bool]) -> None:
    missing = [(t.name, m.name) for t in Trigger for m in Timing if (t, m) not in table]
    if missing:
        raise ValueError(f"(trigger, timing) pairs without a takes_effect entry: {missing}")


_check_effect_table(_TAKES_EFFECT)


def takes_effect(timing: Timing, *, needs_person: bool, approved: bool, undecided: bool,
                 trigger: Trigger) -> bool:
    """Whether a not-yet-applied entry takes effect on ``trigger``.

    ``needs_person``: the entry records an AI GM's act a person must approve (``needs_person``
    above); ``approved``: a person has approved it; ``undecided``: it leaves its GM a decision
    (``is_undecided``) that has not taken effect. While a needed approval or decision is
    outstanding nothing makes it take effect; otherwise the table decides. ``approved`` without
    ``needs_person``, ``PERSON_APPROVED`` without ``approved``, or ``GM_DECIDED`` while
    ``undecided``, is a contradiction and raises.
    """
    if not isinstance(timing, Timing):
        raise ValueError(f"takes_effect: timing {timing!r} is not a Timing")  # noqa: TRY004
    if not isinstance(trigger, Trigger):
        raise ValueError(f"takes_effect: trigger {trigger!r} is not a Trigger")  # noqa: TRY004
    if approved and not needs_person:
        raise ValueError("takes_effect: approved, but the entry needs no person")
    if trigger is Trigger.PERSON_APPROVED and not approved:
        raise ValueError("takes_effect: trigger PERSON_APPROVED, but approved is False")
    if not isinstance(undecided, bool):
        raise ValueError(f"takes_effect: undecided {undecided!r} is not a bool")  # noqa: TRY004
    if trigger is Trigger.GM_DECIDED and undecided:
        raise ValueError("takes_effect: trigger GM_DECIDED, but the entry is undecided")
    if undecided or (needs_person and not approved):
        return False
    return _TAKES_EFFECT[(trigger, timing)]


# ---- withdrawing a pending entry --------------------------------------------

class NotWithdrawable(ValueError):
    """An entry that cannot be withdrawn by this person; ``reason`` says why."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


def may_withdraw(*, entry_author: Author, withdrawer: Author, entry_pending: bool) -> None:
    """Whether ``withdrawer`` may take back an entry. Only a PENDING entry (one that has taken
    effect is history), submitted by a PERSON (an AI GM's act is approved or refused by a
    person, never withdrawn; a system record is not anyone's to withdraw), and only by that same
    person. Passes silently; otherwise raises ``NotWithdrawable`` naming which refusal."""
    for name, a in (("entry_author", entry_author), ("withdrawer", withdrawer)):
        if not isinstance(a, Author):
            raise ValueError(f"may_withdraw: {name} {a!r} is not an Author")  # noqa: TRY004
    if not isinstance(entry_pending, bool):
        raise ValueError(f"may_withdraw: entry_pending {entry_pending!r} is not a bool")  # noqa: TRY004
    if not entry_pending:
        raise NotWithdrawable("the entry is not pending: it has already taken effect")
    if entry_author.kind is not AuthorKind.PERSON:
        raise NotWithdrawable(f"the entry was written by {entry_author.kind.value}, not a person")
    if withdrawer.kind is not AuthorKind.PERSON:
        raise NotWithdrawable(f"{withdrawer.kind.value} cannot withdraw an entry")
    if withdrawer.id != entry_author.id:
        raise NotWithdrawable("only the person who wrote the entry can withdraw it")


# ---- settings are a person's -------------------------------------------------

class SettingsArePersons(ValueError):
    """A campaign setting changed by someone who is not a person; ``reason`` says who."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


def may_change_settings(author: AuthorKind) -> None:
    """Whether this kind of author may change a campaign setting (``AppliesAt``, the AI GM's
    approval policy). Only a PERSON: an AI GM must never loosen the policy that gates it (R9),
    and a system record is not a decision. Passes silently; otherwise raises
    ``SettingsArePersons`` naming the kind."""
    if not isinstance(author, AuthorKind):
        raise ValueError(f"may_change_settings: author {author!r} is not an AuthorKind")  # noqa: TRY004
    if author is not AuthorKind.PERSON:
        raise SettingsArePersons(f"{author.value} cannot change a campaign setting: only a person can")


class RestoreIsPersons(ValueError):
    """An archived campaign restored by someone who is not a person; ``reason`` says who."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


def may_restore_campaign(author: AuthorKind) -> None:
    """Whether this kind of author may restore an archived campaign. Only a PERSON: archiving is
    a gated act an AI GM's policy can hold for a person, so an AI GM undoing it ungated would undo
    what a person had to approve; a system record is not a decision. Passes silently; otherwise
    raises ``RestoreIsPersons`` naming the kind."""
    if not isinstance(author, AuthorKind):
        raise ValueError(f"may_restore_campaign: author {author!r} is not an AuthorKind")  # noqa: TRY004
    if author is not AuthorKind.PERSON:
        raise RestoreIsPersons(
            f"{author.value} cannot restore an archived campaign: only a person can")
