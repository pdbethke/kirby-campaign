"""Version vocabulary. Task 6 adds the rest of this module; the campaign
log needs only the inheritance mode now (ModeSwitched names it)."""
from __future__ import annotations

from enum import Enum


class InheritanceMode(Enum):
    """Whether a campaign instance follows its codex base live or is pinned
    to the base version it was approved against (spec section 4, decision 6b)."""

    LIVE = "live"
    PINNED = "pinned"
