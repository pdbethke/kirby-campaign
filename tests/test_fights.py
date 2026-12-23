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
    assert [r.value for r in DeclareRefusal] == ["not_yours", "a_seat_answers", "on_proxy"]


# ------------------------------------------------------------------ a Phase's declaration
def declare_phase(**over):
    args = {"is_gm": False, "is_operator": False, "actor_sub": "peter", "player_sub": "peter",
            "controller": Controller.PLAYER, "on_proxy": False}
    args.update(over)
    return fights.phase_declare_refusal(**args)


def test_a_phase_declaration_for_a_fighter_on_proxy_is_refused():
    """On proxy, the fighter's own Phase is the proxy's: a declaration for it would be dropped,
    so it is refused by name (the player switches off first), for the GM and operators too."""
    for who in ({}, {"actor_sub": "gm", "is_gm": True}, {"actor_sub": "ops", "is_operator": True}):
        assert declare_phase(on_proxy=True, **who) is DeclareRefusal.ON_PROXY
        assert declare_phase(on_proxy=False, **who) is None


def test_a_phase_declaration_asks_declare_refusal_first():
    """Ownership, then the controller, then the proxy: a stranger hears ``not_yours`` and learns
    nothing of whether the fighter is on proxy."""
    assert declare_phase(actor_sub="stranger", on_proxy=True) is NOT_YOURS
    assert declare_phase(controller=Controller.MODEL, on_proxy=True,
                         is_gm=True) is A_SEAT_ANSWERS


def test_declare_refusal_itself_never_answers_on_proxy():
    """An answer to an out-of-turn question and standing orders stay the player's on proxy:
    ``declare_refusal`` (which they ask) takes no proxy fact and never says ``on_proxy``."""
    import inspect

    assert "on_proxy" not in inspect.signature(fights.declare_refusal).parameters


@pytest.mark.parametrize("on_proxy", [None, 1, "yes"])
def test_a_phase_declaration_refuses_an_unstated_proxy_fact(on_proxy):
    with pytest.raises(ValueError, match="on_proxy"):
        declare_phase(on_proxy=on_proxy)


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
    args = {"purpose": None, "is_gm": False, "is_operator": False, "membership_active": True,
            "actor_sub": "peter", "creator_sub": "peter"}
    args.update(over)
    return fights.may_advance(**args)


def test_the_fights_creator_may_advance_it():
    """Plan 3 Task 10's D3 let members create a fight; a creator who could not step or run it
    would hold a dead fight."""
    assert advance() is True


def test_a_creator_removed_from_a_story_campaign_may_not_advance():
    """The creator advances only while still admitted (coordinator ruling 2026-12-22): the same
    admission ``may_fight_in`` checks, so a removed member of a story campaign is refused."""
    assert advance(membership_active=False) is False


def test_the_creators_admission_is_may_fight_ins():
    for purpose, active in itertools.product([None, *FightPurpose], (False, True)):
        assert advance(purpose=purpose, membership_active=active) is may_fight_in(
            purpose=purpose, is_operator=False, is_gm=False, membership_active=active)


def test_someone_else_may_not_advance_a_fight_they_did_not_create():
    assert advance(actor_sub="stranger") is False
    assert advance(actor_sub="stranger", purpose=FightPurpose.ARENA) is False


@pytest.mark.parametrize("who", [{"actor_sub": "gm", "is_gm": True},
                                 {"actor_sub": "ops", "is_operator": True}])
def test_the_gm_and_an_operator_advance_anybodys_fight(who):
    """The campaign's GM; and an operator, as in ``may_fight_in`` (an operator anywhere)."""
    assert advance(**who) is True
    assert advance(membership_active=False, **who) is True


@pytest.mark.parametrize("over", [
    {"purpose": "arena"}, {"membership_active": None},
    {"is_gm": None}, {"is_operator": 1}, {"actor_sub": ""}, {"actor_sub": None},
    {"creator_sub": ""}, {"creator_sub": None}, {"creator_sub": 7},
])
def test_may_advance_refuses_a_value_of_the_wrong_kind(over):
    with pytest.raises(ValueError):
        advance(**over)


# ------------------------------------------------------------------ standing orders (item 12)
def orders(**over):
    args = {"is_gm": False, "is_operator": False, "actor_sub": "peter", "player_sub": "peter"}
    args.update(over)
    return fights.may_read_orders(**args)


def test_a_player_reads_the_orders_of_a_fighter_they_play():
    assert orders() is True


def test_a_player_may_not_read_an_opponents_orders():
    """Peter's item 12 (coordinator ruling 2026-12-22): reading an opponent's orders is
    metagaming, the same rule that keeps the seats' decisions from players (Q7)."""
    assert orders(player_sub="opponent") is False
    assert orders(player_sub=None) is False


@pytest.mark.parametrize("who", [{"actor_sub": "gm", "is_gm": True},
                                 {"actor_sub": "ops", "is_operator": True}])
@pytest.mark.parametrize("player_sub", ["peter", "opponent", None])
def test_the_gm_and_operators_read_every_fighters_orders(who, player_sub):
    assert orders(player_sub=player_sub, **who) is True


@pytest.mark.parametrize("over", [
    {"is_gm": None}, {"is_operator": "no"}, {"actor_sub": ""}, {"actor_sub": None},
    {"player_sub": ""}, {"player_sub": 7},
])
def test_may_read_orders_refuses_a_value_of_the_wrong_kind(over):
    with pytest.raises(ValueError):
        orders(**over)


def test_every_argument_is_keyword_only_and_required():
    with pytest.raises(TypeError):
        fights.may_read_decisions(True, False)  # type: ignore[misc]
    with pytest.raises(TypeError):
        fights.may_watch(purpose=None, is_gm=True, is_operator=False)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        fights.may_read_orders(is_gm=True, is_operator=False, actor_sub="peter")  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        fights.may_advance(purpose=None, is_gm=False, is_operator=False,  # type: ignore[call-arg]
                           actor_sub="peter", creator_sub="peter")
