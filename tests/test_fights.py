"""Who may declare for, watch, or read the decisions of a fight (plan 3 Task 6; Q7, Q10).

Ported from the parked kirby-api's ``tests/combat/test_routes.py``:
``test_a_player_may_not_declare_for_another_players_combatant``,
``test_the_gm_may_declare_for_anybodys_combatant``,
``test_a_declaration_for_a_model_controlled_actor_is_refused_not_dropped`` and
``test_a_player_may_not_read_the_decisions_yet``.
"""
from __future__ import annotations

import itertools

import pytest

from kirby_campaign import FightPurpose, fights, may_fight_in
from kirby_campaign.seating import Controller


def declare(**over):
    args = {"is_gm": False, "is_operator": False, "actor_sub": "peter", "player_sub": "peter",
            "controller": Controller.PLAYER}
    args.update(over)
    return fights.may_declare(**args)


# ------------------------------------------------------------------ declare
def test_a_player_declares_for_their_own_combatant():
    assert declare() is True


def test_a_player_may_not_declare_for_another_players_combatant():
    assert declare(actor_sub="stranger") is False


def test_nobody_but_the_gm_declares_for_a_combatant_with_no_player():
    assert declare(player_sub=None) is False
    assert declare(player_sub=None, is_gm=True) is True


def test_the_gm_may_declare_for_anybodys_combatant():
    assert declare(actor_sub="gm", is_gm=True) is True


def test_an_operator_declares_as_the_gm_does():
    """kirby-command's one GM check passes an operator of the campaign's org (``holds_gm``)."""
    assert declare(actor_sub="ops", is_operator=True) is True


@pytest.mark.parametrize("controller", [Controller.MODEL, Controller.GM, Controller.EV])
@pytest.mark.parametrize("who", [{}, {"is_gm": True}, {"is_operator": True}])
def test_nobody_declares_for_a_combatant_a_seat_answers_for(controller, who):
    """A model's Phase is nobody's to declare, the GM's included."""
    assert declare(controller=controller, **who) is False


@pytest.mark.parametrize("over", [
    {"is_gm": None}, {"is_operator": 1}, {"actor_sub": ""}, {"actor_sub": None},
    {"player_sub": ""}, {"player_sub": 7}, {"controller": "player"},
])
def test_may_declare_refuses_a_value_of_the_wrong_kind(over):
    with pytest.raises(ValueError):
        declare(**over)


# ------------------------------------------------------------------ watch (Q10)
@pytest.mark.parametrize("is_gm,is_operator,membership_active,expected", [
    (True, False, False, True),
    (False, True, False, True),
    (False, False, True, True),
    (False, False, False, False),
])
def test_a_story_fight_is_watched_by_its_gm_operators_and_active_members(
        is_gm, is_operator, membership_active, expected):
    assert fights.may_watch(purpose=None, is_gm=is_gm, is_operator=is_operator,
                            membership_active=membership_active) is expected


@pytest.mark.parametrize("purpose", list(FightPurpose))
def test_a_fight_campaigns_fight_is_watched_by_whoever_may_fight_in_it(purpose):
    for is_gm, is_operator, active in itertools.product((False, True), repeat=3):
        assert fights.may_watch(purpose=purpose, is_gm=is_gm, is_operator=is_operator,
                                membership_active=active) is may_fight_in(
            purpose=purpose, is_gm=is_gm, is_operator=is_operator, membership_active=active)


def test_the_arena_is_open_and_test_fights_are_the_operators():
    assert fights.may_watch(purpose=FightPurpose.ARENA, is_gm=False, is_operator=False,
                            membership_active=False) is True
    assert fights.may_watch(purpose=FightPurpose.TEST_FIGHTS, is_gm=True, is_operator=False,
                            membership_active=True) is False


@pytest.mark.parametrize("over", [
    {"purpose": "arena"}, {"is_gm": None}, {"is_operator": "yes"}, {"membership_active": 0},
])
def test_may_watch_refuses_a_value_of_the_wrong_kind(over):
    args = {"purpose": None, "is_gm": False, "is_operator": False, "membership_active": True}
    args.update(over)
    with pytest.raises(ValueError):
        fights.may_watch(**args)


# ------------------------------------------------------------------ decisions (Q7)
@pytest.mark.parametrize("is_gm,is_operator,expected", [
    (True, False, True), (False, True, True), (True, True, True), (False, False, False),
])
def test_decisions_are_read_by_the_gm_and_operators(is_gm, is_operator, expected):
    """Ported from ``test_a_player_may_not_read_the_decisions_yet``: a player reading a
    villain's reasons is a metagaming question not yet decided, so the GM only (Q7: and
    operators, who pass the one GM check)."""
    assert fights.may_read_decisions(is_gm=is_gm, is_operator=is_operator) is expected


def test_may_read_decisions_refuses_a_value_of_the_wrong_kind():
    with pytest.raises(ValueError):
        fights.may_read_decisions(is_gm=None, is_operator=False)


def test_every_argument_is_keyword_only_and_required():
    with pytest.raises(TypeError):
        fights.may_read_decisions(True, False)  # type: ignore[misc]
    with pytest.raises(TypeError):
        fights.may_watch(purpose=None, is_gm=True, is_operator=False)  # type: ignore[call-arg]
