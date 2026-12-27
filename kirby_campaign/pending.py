"""What blocks an act while a change waits in the campaign log, who may submit, what a campaign
switch to PINNED needs.

Lifted from kirby-campaign-service (plan 2b-1, R5-R7) so the rules sit with the vocabulary they
read: ``PendingEntry`` is the plain-value mirror of a stored log entry, carrying only what these
rules look at. PURE: the service loads its pending entries, maps them, and asks.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from kirby_campaign._checks import require_text
from kirby_campaign.campaign_log import (
    InstanceAdded,
    ModeSwitched,
    Rebased,
    VersionApproved,
    VersionRegressed,
    VersionRejected,
)
from kirby_campaign.campaign_roles import CampaignRole
from kirby_campaign.versions import InheritanceMode, PinRequired, require_pin_when_pinned

#: The log kinds that change an instance's versions: at most one of them pending per instance.
#: (``XpRefunded`` is a SYSTEM record, AT_ONCE, so it is never pending and needs no place here.)
VERSION_CHANGES = frozenset({VersionApproved.kind, VersionRejected.kind, VersionRegressed.kind})
#: Every kind that changes what an instance is or reads: its versions, its mode and pin, its
#: rebase, its admission (an add carries the pin it will read). At most one pending per instance,
#: and none while a switch of the campaign's mode is pending (that switch changes what every
#: inheriting instance reads); a waiting add blocks a switch of the campaign's mode in turn.
INSTANCE_CHANGES = VERSION_CHANGES | {ModeSwitched.kind, Rebased.kind, InstanceAdded.kind}


@dataclass(frozen=True)
class PendingEntry:
    """A log entry that has not taken effect: its position, its event kind, the instance it
    names (None for the campaign's own), whether it waits for a person's approval, and whether it
    waits for a GM's decision (``campaign_log.is_undecided``, until one took effect)."""

    sequence: int
    kind: str
    instance_id: str | None
    waiting_for_person: bool
    undecided: bool

    def __post_init__(self) -> None:
        if not isinstance(self.sequence, int) or isinstance(self.sequence, bool) or self.sequence < 1:
            raise ValueError(f"PendingEntry: sequence must be an integer of 1 or more, got "
                             f"{self.sequence!r}")
        require_text("PendingEntry", kind=self.kind)
        if self.instance_id is not None:
            require_text("PendingEntry", instance_id=self.instance_id)
        if not isinstance(self.waiting_for_person, bool):
            raise ValueError(  # noqa: TRY004
                f"PendingEntry: waiting_for_person must be a bool, got {self.waiting_for_person!r}")
        if not isinstance(self.undecided, bool):
            raise ValueError(  # noqa: TRY004
                f"PendingEntry: undecided must be a bool, got {self.undecided!r}")


BlockCode = Literal["mode_change_pending", "version_change_pending", "instance_change_pending"]


@dataclass(frozen=True)
class Blocker:
    """The pending entry that blocks an act, and the refusal code the caller reports."""

    entry: PendingEntry
    code: BlockCode


def is_campaign_switch(entry: PendingEntry) -> bool:
    """A switch of the campaign's own mode (``ModeSwitched`` naming no instance)."""
    return entry.kind == ModeSwitched.kind and entry.instance_id is None


def blocking_entry(pending: Sequence[PendingEntry], *, instance_id: str) -> Blocker | None:
    """What blocks an act on ``instance_id``: a waiting switch of the campaign's mode blocks
    every instance (``mode_change_pending``); else a waiting change of this instance
    (``INSTANCE_CHANGES``) blocks it (``version_change_pending``). None when nothing does."""
    require_text("blocking_entry", instance_id=instance_id)
    for e in pending:
        if is_campaign_switch(e):
            return Blocker(e, "mode_change_pending")
    for e in pending:
        if e.instance_id == instance_id and e.kind in INSTANCE_CHANGES:
            return Blocker(e, "version_change_pending")
    return None


def blocking_campaign_switch(pending: Sequence[PendingEntry]) -> Blocker | None:
    """What blocks a switch of the campaign's mode, the first waiting entry in order: another
    switch (``mode_change_pending``) or any instance change (``instance_change_pending``)."""
    for e in pending:
        if is_campaign_switch(e):
            return Blocker(e, "mode_change_pending")
        if e.kind in INSTANCE_CHANGES:
            return Blocker(e, "instance_change_pending")
    return None


def what_unblocks(entry: PendingEntry) -> str:
    """What the GM can do about a pending entry that blocks an act: an AI GM's act waiting for
    a person is approved or refused by one; an add whose experience no GM has decided is admitted
    or turned away; anything else (a change queued for the session) can
    only be applied now, since nobody can refuse a person's own entry."""
    if entry.undecided:
        return "a GM admits the character or turns it away first"
    if entry.waiting_for_person:
        return "a person approves or refuses it first"
    return "apply it now first"


def may_submit(*, is_gm: bool, member_role: CampaignRole | None, actor_sub: str,
               owner_sub: str | None) -> bool:
    """Who may submit a version of a character (2a P6): a GM of the campaign, or an ACTIVE
    ``PLAYER`` member whose sub is the character's owner. ``member_role`` is None for no active
    membership (never a member, or removed): that is nobody.

    ``owner_sub`` None means OWNED OUTSIDE YOUR ORG (plan 3b item 6, the codex's grantee view):
    only a GM may submit, since no member of this org is the owner. A blank string is bad input."""
    if not isinstance(is_gm, bool):
        raise ValueError(f"may_submit: is_gm {is_gm!r} is not a bool")  # noqa: TRY004
    if member_role is not None and not isinstance(member_role, CampaignRole):
        raise ValueError(f"may_submit: member_role {member_role!r} is not a CampaignRole or None")
    require_text("may_submit", actor_sub=actor_sub)
    if owner_sub is not None:
        require_text("may_submit", owner_sub=owner_sub)
    if is_gm:
        return True
    return member_role is CampaignRole.PLAYER and owner_sub is not None and actor_sub == owner_sub


def _gm_not_the_submitter(rule: str, *, is_gm: bool, actor_sub: str,
                          submitted_by_sub: str) -> bool:
    if not isinstance(is_gm, bool):
        raise ValueError(f"{rule}: is_gm {is_gm!r} is not a bool")  # noqa: TRY004
    require_text(rule, actor_sub=actor_sub, submitted_by_sub=submitted_by_sub)
    if actor_sub == submitted_by_sub:
        return False
    return is_gm


def may_approve(*, is_gm: bool, actor_sub: str, submitted_by_sub: str) -> bool:
    """Who may approve a version (plan 2b-4, R10): never the actor who submitted it, whether or
    not they hold GM; then only a GM of the campaign. A campaign whose only GM plays the
    character needs a second GM to approve."""
    return _gm_not_the_submitter("may_approve", is_gm=is_gm, actor_sub=actor_sub,
                                 submitted_by_sub=submitted_by_sub)


def may_reject(*, is_gm: bool, actor_sub: str, submitted_by_sub: str) -> bool:
    """Who may reject a version: the same rule as ``may_approve`` (kirby-api's approver rule
    guarded both; plan 2b-4 Task 10): never its submitter, then only a GM of the campaign."""
    return _gm_not_the_submitter("may_reject", is_gm=is_gm, actor_sub=actor_sub,
                                 submitted_by_sub=submitted_by_sub)


def _submitter_or_gm(rule: str, *, is_gm: bool, actor_sub: str, submitted_by_sub: str) -> bool:
    if not isinstance(is_gm, bool):
        raise ValueError(f"{rule}: is_gm {is_gm!r} is not a bool")  # noqa: TRY004
    require_text(rule, actor_sub=actor_sub, submitted_by_sub=submitted_by_sub)
    return is_gm or actor_sub == submitted_by_sub


def may_rebase_draft(*, is_gm: bool, actor_sub: str, submitted_by_sub: str) -> bool:
    """Who may re-aim a draft at the base version its instance reads now (plan 2b-4 Task 10,
    Q2): the actor who submitted it, or a GM of the campaign."""
    return _submitter_or_gm("may_rebase_draft", is_gm=is_gm, actor_sub=actor_sub,
                            submitted_by_sub=submitted_by_sub)


def may_read_version(*, is_gm: bool, actor_sub: str, submitted_by_sub: str) -> bool:
    """Who may read one version in full (its edits, blended build and XP; plan 2b-4 Task 10):
    the actor who submitted it, or a GM of the campaign. Another player may not."""
    return _submitter_or_gm("may_read_version", is_gm=is_gm, actor_sub=actor_sub,
                            submitted_by_sub=submitted_by_sub)


@dataclass(frozen=True)
class InstancePin:
    """What a pin check reads of an instance: its own mode (None: it inherits the campaign's)
    and its stored pin (None: unpinned)."""

    instance_id: str
    mode: InheritanceMode | None
    pinned: int | None

    def __post_init__(self) -> None:
        require_text("InstancePin", instance_id=self.instance_id)
        if self.mode is not None and not isinstance(self.mode, InheritanceMode):
            raise ValueError(f"InstancePin: mode {self.mode!r} is not an InheritanceMode or None")
        if self.pinned is not None and (not isinstance(self.pinned, int)
                                        or isinstance(self.pinned, bool) or self.pinned < 1):
            raise ValueError(f"InstancePin: pinned must be an integer of 1 or more or None, "
                             f"got {self.pinned!r}")


class InstancesUnpinned(ValueError):
    """The campaign cannot read PINNED: these instances inherit its mode and have no pin."""

    def __init__(self, ids: Sequence[str]) -> None:
        self.ids = tuple(ids)
        super().__init__(f"these instances inherit the campaign's mode and have no pinned base "
                         f"version: {', '.join(self.ids)}; pin each first")


def check_campaign_pinnable(instances: Sequence[InstancePin]) -> None:
    """A campaign may switch to PINNED only when every instance that INHERITS its mode has a
    pin (an instance stating its own mode is unaffected). Raises ``InstancesUnpinned`` naming
    every one that has none, in the order given."""
    unpinned = []
    for i in instances:
        if i.mode is not None:
            continue
        try:
            require_pin_when_pinned(InheritanceMode.PINNED, i.pinned)
        except PinRequired:
            unpinned.append(i.instance_id)
    if unpinned:
        raise InstancesUnpinned(unpinned)
