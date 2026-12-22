"""The campaign roster: who may add a character to a campaign, and where a rostered character
stands (CHR §7.6 R7; plan 2b-1 Task 7).

A character in a campaign is an INSTANCE over a codex base (the two-tier model). Adding one is
the campaign's to allow: a GM may add any base the org sees; a player adds only a base they own;
nobody adds a base the campaign already holds. PURE: the consumer reads the base's owner, the
actor's GM standing and active membership role, and whether the campaign holds the base, and
asks.
"""
from __future__ import annotations

from enum import Enum

from kirby_campaign._checks import require_text
from kirby_campaign.campaign_roles import CampaignRole
from kirby_campaign.versions import InheritanceMode, PinRefused, PinRequired, check_pin


class RosterStatus(Enum):
    """Where a rostered character stands in its campaign. Any status may follow any other (the
    GM's or the owner's call: a dead character may come back); none is a removal."""

    ACTIVE = "active"
    BENCHED = "benched"
    RETIRED = "retired"
    DEAD = "dead"


def may_submit_version(*, status: RosterStatus) -> bool:
    """Whether a character in ``status`` takes a new version (a build change): only an ACTIVE
    one. Ported from kirby-api's proposals (plan 2b-4 Task 10), which refused any other status
    ("revive it first"); the status is the GM's or the owner's to change back."""
    if not isinstance(status, RosterStatus):
        raise ValueError(f"may_submit_version: status {status!r} is not a RosterStatus")  # noqa: TRY004
    return status is RosterStatus.ACTIVE


class RosterRefusal(Enum):
    """Why a character may not be added."""

    #: The actor is neither a GM of the campaign nor an active player member of it.
    NOT_A_PLAYER = "not_a_player"
    #: A player's add of a base someone else owns.
    NOT_THE_OWNER = "not_the_owner"
    #: The campaign already holds the base.
    ALREADY_IN_CAMPAIGN = "already_in_campaign"


_WORDS = {
    RosterRefusal.NOT_A_PLAYER: "only a GM of the campaign or an active player member may add "
                                "a character to it",
    RosterRefusal.NOT_THE_OWNER: "a player adds only a character they own",
    RosterRefusal.ALREADY_IN_CAMPAIGN: "the campaign already holds this character",
}


class NotRosterable(ValueError):
    """The add is refused; ``reason`` says why."""

    def __init__(self, reason: RosterRefusal) -> None:
        self.reason = reason
        super().__init__(_WORDS[reason])


def check_may_add(*, is_gm: bool, member_role: CampaignRole | None) -> None:
    """Whether the actor may add a character at all, before anything about the base is known: a GM
    of the campaign, or an active ``PLAYER`` member (``member_role`` None: no active membership).
    Raises ``NotRosterable(NOT_A_PLAYER)``. ``check_rosterable`` asks it first."""
    if not isinstance(is_gm, bool):
        raise ValueError(f"check_may_add: is_gm {is_gm!r} is not a bool")  # noqa: TRY004
    if member_role is not None and not isinstance(member_role, CampaignRole):
        raise ValueError(
            f"check_may_add: member_role {member_role!r} is not a CampaignRole or None")
    if not is_gm and member_role is not CampaignRole.PLAYER:
        raise NotRosterable(RosterRefusal.NOT_A_PLAYER)


def check_rosterable(*, base_owner_sub: str | None, actor_sub: str, is_gm: bool,
                     member_role: CampaignRole | None, already_in_campaign: bool) -> None:
    """Whether ``actor_sub`` may add the base ``base_owner_sub`` owns. ``member_role`` is None for
    no active membership. Who may is asked before the duplicate, so a caller who may not add
    learns nothing of what the campaign holds. Raises ``NotRosterable``; bad input is a plain
    ``ValueError``.

    ``base_owner_sub`` None means OWNED OUTSIDE YOUR ORG (plan 3b item 6): the codex withholds the
    owner of a base another org granted. It is a stated meaning, not a missing value: a GM may add
    the base, and nobody else is ever its owner, so a player is refused ``NOT_THE_OWNER``. It is
    never compared as a sub (a None owner must not match anything) and never replaced by one. A
    blank string is still bad input."""
    if not isinstance(is_gm, bool):
        raise ValueError(f"check_rosterable: is_gm {is_gm!r} is not a bool")  # noqa: TRY004
    if not isinstance(already_in_campaign, bool):
        raise ValueError(  # noqa: TRY004
            f"check_rosterable: already_in_campaign {already_in_campaign!r} is not a bool")
    if member_role is not None and not isinstance(member_role, CampaignRole):
        raise ValueError(
            f"check_rosterable: member_role {member_role!r} is not a CampaignRole or None")
    require_text("check_rosterable", actor_sub=actor_sub)
    if base_owner_sub is not None:
        require_text("check_rosterable", base_owner_sub=base_owner_sub)
    check_may_add(is_gm=is_gm, member_role=member_role)
    if not is_gm and (base_owner_sub is None or actor_sub != base_owner_sub):
        raise NotRosterable(RosterRefusal.NOT_THE_OWNER)
    if already_in_campaign:
        raise NotRosterable(RosterRefusal.ALREADY_IN_CAMPAIGN)


def check_add_pin(campaign_mode: InheritanceMode, pin: int | None) -> None:
    """The pin an add states (2a C5: the pin is stated with the add). A new instance inherits its
    campaign's mode, so a PINNED campaign needs the base version it will read (``PinRequired``)
    and a LIVE one refuses a pin (``PinRefused``): the same rule as ``check_pin``, said of an add."""
    if not isinstance(campaign_mode, InheritanceMode):
        raise ValueError(  # noqa: TRY004
            f"check_add_pin: campaign_mode {campaign_mode!r} is not an InheritanceMode")
    try:
        check_pin(campaign_mode, pin)
    except PinRequired:
        raise PinRequired("the campaign reads PINNED: adding a character needs the base version "
                          "it will read (pin)") from None
    except PinRefused:
        raise PinRefused(f"the campaign reads LIVE: an added character reads the latest base "
                         f"version, so it states no pin (got {pin!r})") from None
