"""Who may declare for, watch, advance, or read the decisions and orders of a fight (plan 3 Task 6;
Q7, Q10; plan 3b items 12 and 30).

Ported from the parked kirby-api's ``tests/combat/test_routes.py``:
``test_a_player_may_not_declare_for_another_players_combatant``,
``test_the_gm_may_declare_for_anybodys_combatant``,
``test_a_declaration_for_a_model_controlled_actor_is_refused_not_dropped`` and
``test_a_player_may_not_read_the_decisions_yet``.
"""
from __future__ import annotations

import itertools

import pytest

from kirby_campaign import DeclareRefusal, FightPurpose, fights, may_fight_in
from kirby_campaign.seating import Controller

NOT_YOURS = DeclareRefusal.NOT_YOURS
A_SEAT_ANSWERS = DeclareRefusal.A_SEAT_ANSWERS


def declare(**over):
    args = {"is_gm": False, "is_operator": False, "actor_sub": "peter", "player_sub": "peter",
            "controller": Controller.PLAYER}
    args.update(over)
    return fights.declare_refusal(**args)


# ------------------------------------------------------------------ declare
def test_the_refusal_vocabulary():
    assert [r.value for r in DeclareRefusal] == ["not_yours", "a_seat_answers"]


def test_a_player_declares_for_their_own_combatant():
    assert declare() is None


def test_a_player_may_not_declare_for_another_players_combatant():
    assert declare(actor_sub="stranger") is NOT_YOURS


def test_nobody_but_the_gm_declares_for_a_combatant_with_no_player():
    assert declare(player_sub=None) is NOT_YOURS
    assert declare(player_sub=None, is_gm=True) is None


def test_the_gm_may_declare_for_anybodys_combatant():
    assert declare(actor_sub="gm", is_gm=True) is None


def test_an_operator_declares_as_the_gm_does():
    """The operator rule of the one GM check passes an operator of the campaign's org."""
    assert declare(actor_sub="ops", is_operator=True) is None


@pytest.mark.parametrize("controller", [Controller.MODEL, Controller.GM, Controller.EV])
@pytest.mark.parametrize("who", [{"actor_sub": "gm", "is_gm": True},
                                 {"actor_sub": "ops", "is_operator": True},
                                 {}])
def test_a_declaration_for_a_seats_combatant_is_refused_not_dropped(controller, who):
    """Ported from ``test_a_declaration_for_a_model_controlled_actor_is_refused_not_dropped``: the
    GM may declare for anybody, but a seat answers for this combatant, so the declaration would be
    dropped; it is refused, with its own reason. Also its own player (``{}``): a player's
    character seated to a seat is refused at create, and if one were here it is still a seat's."""
    assert declare(controller=controller, **who) is A_SEAT_ANSWERS


@pytest.mark.parametrize("controller", [Controller.MODEL, Controller.GM, Controller.EV])
def test_a_stranger_asking_about_a_seats_combatant_hears_not_yours(controller):
    """Ownership is asked first (the old declaration order), so a stranger learns nothing of who
    controls a combatant that is not theirs."""
    assert declare(actor_sub="stranger", controller=controller) is NOT_YOURS
    assert declare(player_sub=None, controller=controller) is NOT_YOURS


@pytest.mark.parametrize("over", [
    {"is_gm": None}, {"is_operator": 1}, {"actor_sub": ""}, {"actor_sub": None},
    {"player_sub": ""}, {"player_sub": 7}, {"controller": "player"},
])
def test_declare_refusal_refuses_a_value_of_the_wrong_kind(over):
    with pytest.raises(ValueError):
        declare(**over)


def test_the_story_watch_rule_agrees_with_may_fight_in_today():
    """``may_watch`` keeps the story rule as its own statement (Q10); today it says what
    ``may_fight_in`` says for a story campaign. If one changes, this names the drift."""
    for is_gm, is_operator, active in itertools.product((False, True), repeat=3):
        assert fights.may_watch(purpose=None, is_gm=is_gm, is_operator=is_operator,
                                membership_active=active) is may_fight_in(
            purpose=None, is_gm=is_gm, is_operator=is_operator, membership_active=active)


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


# ------------------------------------------------------------------ advance (item 30)
def advance(**over):
    args = {"is_gm": False, "is_operator": False, "actor_sub": "peter", "creator_sub": "peter"}
    args.update(over)
    return fights.may_advance(**args)


def test_the_fights_creator_may_advance_it():
    """Plan 3 Task 10's D3 let members create a fight; a creator who could not step or run it
    would hold a dead fight."""
    assert advance() is True


def test_someone_else_may_not_advance_a_fight_they_did_not_create():
    assert advance(actor_sub="stranger") is False


@pytest.mark.parametrize("who", [{"actor_sub": "gm", "is_gm": True},
                                 {"actor_sub": "ops", "is_operator": True}])
def test_the_gm_and_an_operator_advance_anybodys_fight(who):
    """The campaign's GM; and an operator, as in ``may_fight_in`` (an operator anywhere)."""
    assert advance(**who) is True


@pytest.mark.parametrize("over", [
    {"is_gm": None}, {"is_operator": 1}, {"actor_sub": ""}, {"actor_sub": None},
    {"creator_sub": ""}, {"creator_sub": None}, {"creator_sub": 7},
])
def test_may_advance_refuses_a_value_of_the_wrong_kind(over):
    with pytest.raises(ValueError):
        advance(**over)


# ------------------------------------------------------------------ standing orders (item 12)
@pytest.mark.parametrize("is_gm,is_operator,expected", [
    (True, False, True), (False, True, True), (True, True, True), (False, False, False),
])
def test_standing_orders_are_read_by_the_gm_and_operators(is_gm, is_operator, expected):
    """Standing orders are decisions: the same metagaming rule as the seats' picks (Peter
    2026-12-22). A player or member reading an opponent's orders is refused."""
    assert fights.may_read_orders(is_gm=is_gm, is_operator=is_operator) is expected


def test_the_orders_rule_agrees_with_the_decisions_rule_today():
    """Two statements on purpose (opening one must not silently open the other); today they agree.
    If one changes, this names the drift."""
    for is_gm, is_operator in itertools.product((False, True), repeat=2):
        assert fights.may_read_orders(is_gm=is_gm, is_operator=is_operator) is \
            fights.may_read_decisions(is_gm=is_gm, is_operator=is_operator)


def test_may_read_orders_refuses_a_value_of_the_wrong_kind():
    with pytest.raises(ValueError):
        fights.may_read_orders(is_gm=False, is_operator="no")


def test_every_argument_is_keyword_only_and_required():
    with pytest.raises(TypeError):
        fights.may_read_decisions(True, False)  # type: ignore[misc]
    with pytest.raises(TypeError):
        fights.may_watch(purpose=None, is_gm=True, is_operator=False)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        fights.may_read_orders(True, False)  # type: ignore[misc]
    with pytest.raises(TypeError):
        fights.may_advance(is_gm=False, is_operator=False, actor_sub="peter")  # type: ignore[call-arg]
