"""The campaign vocabularies (CMP section 2.3): roles, member status, fight purpose and genre."""
from __future__ import annotations

import pytest

from kirby_campaign.campaign_roles import (
    CampaignRole,
    FightPurpose,
    Genre,
    MemberStatus,
)


def test_member_status_has_pending_between_active_and_removed():
    assert [s.value for s in MemberStatus] == ["active", "pending", "removed"]


def test_genre_champions_round_trips():
    assert Genre("champions") is Genre.CHAMPIONS
    assert Genre.CHAMPIONS.value == "champions"


@pytest.mark.parametrize("other", ["", "fantasy", "Champions", "hero"])
def test_any_other_genre_is_refused(other):
    with pytest.raises(ValueError, match="is not a valid Genre"):
        Genre(other)


def test_role_and_purpose_are_unchanged():
    assert [r.value for r in CampaignRole] == ["gm", "player", "spectator"]
    assert [p.value for p in FightPurpose] == ["arena", "test_fights"]
