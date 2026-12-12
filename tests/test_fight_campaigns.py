"""The two campaigns an org holds for fights that belong to no story (CMP section 2.7, R4)."""
import itertools

import pytest

from kirby_campaign import FightPurpose, may_fight_in


def test_the_two_purposes_in_lobby_order():
    assert [p.value for p in FightPurpose] == ["arena", "test_fights"]


def test_a_fight_campaign_names_what_it_keeps_fixed():
    for purpose in FightPurpose:
        assert purpose.fixed_fields == ("name", "is_active")
        assert purpose.archivable is False


def test_the_title_is_the_purposes_own_name():
    assert [p.title for p in FightPurpose] == ["Arena", "Test fights"]


def _may(purpose, *, op=False, gm=False, active=False):
    return may_fight_in(purpose=purpose, is_operator=op, is_gm=gm, membership_active=active)


@pytest.mark.parametrize("purpose", [None, *FightPurpose])
@pytest.mark.parametrize("gm,active", itertools.product([False, True], repeat=2))
def test_an_operator_fights_anywhere(purpose, gm, active):
    assert _may(purpose, op=True, gm=gm, active=active)


@pytest.mark.parametrize("gm,active", itertools.product([False, True], repeat=2))
def test_everyone_in_the_org_fights_in_the_arena(gm, active):
    assert _may(FightPurpose.ARENA, gm=gm, active=active)


@pytest.mark.parametrize("gm,active", itertools.product([False, True], repeat=2))
def test_test_fights_are_the_operators_only(gm, active):
    assert not _may(FightPurpose.TEST_FIGHTS, gm=gm, active=active)


def test_a_story_campaign_is_its_gms_and_its_active_members():
    assert _may(None, gm=True)
    assert _may(None, active=True)
    assert not _may(None)
