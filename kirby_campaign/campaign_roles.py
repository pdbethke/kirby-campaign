"""A person's role in a campaign (spec CMP section 2.3's vocabulary).

Not ``membership.Membership``, which is a person's place in a WORLD organisation. A removed
member has no role at all: callers pass ``None``, never a fourth member here.
"""
from __future__ import annotations

from enum import Enum


class CampaignRole(Enum):
    GM = "gm"
    PLAYER = "player"
    SPECTATOR = "spectator"


class MemberStatus(Enum):
    """Where a person or AI GM stands in a campaign's member list. Removal is soft: the row stays,
    so a re-add reactivates it. (Who a holder IS, a person or an AI GM, is kirby-command's
    ``ActorKind``, which the service's ``holder_kind`` column already stores.)"""

    ACTIVE = "active"
    REMOVED = "removed"


class FightPurpose(Enum):
    """Which of an org's two fight campaigns a campaign is (CMP section 2.7); a story campaign has
    none (``None``, never a third member).

    * ``ARENA``: storyless fights people play or watch, open to everyone in the org.
    * ``TEST_FIGHTS``: automated tests and harness runs, an operator's.

    Both are ordinary campaigns apart from what is stated here. The order of the members is the
    lobby's order. A title is the purpose's own name, spelled from its value, so no consumer's
    wording is stored; genre and template are NOT here (they were one project's values): whoever
    provisions the campaigns states them.
    """

    ARENA = "arena"
    TEST_FIGHTS = "test_fights"

    @property
    def title(self) -> str:
        """The campaign's name as the lobby shows it: ``Arena``, ``Test fights``."""
        return self.value.replace("_", " ").capitalize()

    @property
    def fixed_fields(self) -> tuple[str, ...]:
        """The campaign fields a fight campaign refuses to change: the name the lobby shows and
        staying active so the lobby keeps offering it. Restating a held value is no change."""
        return ("name", "is_active")

    @property
    def archivable(self) -> bool:
        """A fight campaign is never archived."""
        return False


def may_fight_in(*, purpose: FightPurpose | None, is_operator: bool, is_gm: bool,
                 membership_active: bool) -> bool:
    """May this person start a fight in a campaign of their own org (CMP section 2.7, R4)?

    An operator, anywhere. Otherwise the Arena, by anyone in the org; Test fights, nobody else;
    and a story campaign (``purpose`` None), its GM and its active members. The caller states each
    fact (who holds GM is kirby-command's check; this is only the lobby's rule), and org
    membership is the caller's: nobody outside the org is ever asked about.
    """
    if is_operator:
        return True
    if purpose is FightPurpose.ARENA:
        return True
    if purpose is FightPurpose.TEST_FIGHTS:
        return False
    return is_gm or membership_active
