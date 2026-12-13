"""The campaign vocabularies (CMP section 2.3) and the settings gate."""
from __future__ import annotations

import pytest

from kirby_campaign.campaign_roles import (
    CampaignRole,
    FightPurpose,
    Genre,
    MemberStatus,
    may_fight_in,
)


def test_member_status_has_pending_between_active_and_removed():
    assert [s.value for s in MemberStatus] == ["active", "pending", "removed"]


def test_a_pending_member_is_not_an_active_one():
    # PENDING holds no access: the callers state ``membership_active`` from ACTIVE alone.
    for status in MemberStatus:
        active = status is MemberStatus.ACTIVE
        assert may_fight_in(purpose=None, is_operator=False, is_gm=False,
                            membership_active=active) is (status is MemberStatus.ACTIVE)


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
