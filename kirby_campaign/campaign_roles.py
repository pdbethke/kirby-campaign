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
