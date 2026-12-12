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
