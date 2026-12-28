"""Who may be seated how (plan 3 Task 6; ported from the parked kirby-api's fight create door).

Five refusals, each naming the combatants it is about, and every one that applies is returned:

* a player character seated to anything but its player (player agency);
* a player in a squad (Q9: a capability limit of the harness, not a game rule);
* a model-seated squad member in a fight with a player (Q9, the same kind of limit);
* a campaign instance that is not active, and one that is retired (plan 3b item 13, Peter
  2026-12-22; kirby-api checked neither).

Ported from ``tests/combat/test_routes.py`` (the two player-agency tests) and
``tests/combat/test_squads_are_stored.py`` (the three squad tests). Those ran through the create
route with seeded characters; the rule is pure, so these state the seats directly.
"""
from __future__ import annotations

import pytest

from kirby_campaign import seating
from kirby_campaign.campaign_roles import FightPurpose
from kirby_campaign.roster import RosterStatus
from kirby_campaign.seating import (
    Controller,
    InstanceInactive,
    InstanceRetired,
    InstanceStanding,
    ModelSquadAgainstPlayers,
    PlayerCharacterSeatedToAModel,
    PlayerInASquad,
    Refusal,
    Seat,
)

#: An instance in good standing: active, on the roster as ACTIVE.
IN_PLAY = InstanceStanding(is_active=True, roster_status=RosterStatus.ACTIVE)


def seat(combatant_id: str, controller: Controller, *, is_npc: bool = True,
         squad: str | None = None, instance: InstanceStanding | None = IN_PLAY) -> Seat:
    return Seat(combatant_id=combatant_id, controller=controller, is_npc=is_npc, squad=squad,
                instance=instance)


def test_the_controller_vocabulary_is_the_four_seats():
    assert [c.value for c in Controller] == ["player", "gm", "model", "ev"]


def test_a_clean_seating_is_no_refusal():
    assert seating.check([seat("ravel", Controller.PLAYER, is_npc=False),
                          seat("bokor", Controller.MODEL)]) == ()


# ------------------------------------------------------------------ player agency
@pytest.mark.parametrize("controller", [Controller.MODEL, Controller.GM, Controller.EV])
def test_a_pc_may_not_be_seated_to_anything_but_its_player(controller):
    """Ported from ``test_a_pc_may_not_be_seated_to_a_model``: the PC is named, the NPC beside
    it (also model-seated) is not the finding."""
    refusals = seating.check([seat("ravel", controller, is_npc=False),
                              seat("bokor", Controller.MODEL)])
    assert len(refusals) == 1
    [refused] = refusals
    assert isinstance(refused, PlayerCharacterSeatedToAModel)
    assert isinstance(refused, Refusal)
    assert refused.combatant_ids == ("ravel",)
    assert "ravel" in str(refused) and "bokor" not in str(refused)


def test_a_pc_seated_to_its_player_is_fine():
    """The negative control (``test_a_pc_seated_to_its_player_is_fine``): the rule refuses a PC
    seated to a model, not a PC in a fight."""
    assert seating.check([seat("ravel", Controller.PLAYER, is_npc=False),
                          seat("bokor", Controller.MODEL)]) == ()


def test_every_misseated_pc_is_named_in_order():
    refusals = seating.check([seat("ravel", Controller.MODEL, is_npc=False),
                              seat("power-lad", Controller.EV, is_npc=False),
                              seat("bokor", Controller.MODEL)])
    [refused] = refusals
    assert refused.combatant_ids == ("power-lad", "ravel")


# ------------------------------------------------------------------ squads (Q9)
def test_a_player_in_a_squad_is_refused_naming_them():
    """Ported from ``test_a_player_in_a_squad_is_refused_naming_him`` (R42)."""
    [refused] = seating.check([seat("ravel", Controller.PLAYER, is_npc=False, squad="alpha"),
                               seat("bokor", Controller.EV)])
    assert isinstance(refused, PlayerInASquad)
    assert refused.combatant_ids == ("ravel",)
    assert "orders" in str(refused)


def test_a_model_squad_against_a_player_is_refused():
    """Ported from ``test_a_model_squad_against_a_player_is_refused`` (R44): the squad member is
    named, the unsquadded GM-seated fighter is not."""
    [refused] = seating.check([seat("ravel", Controller.PLAYER, is_npc=False),
                               seat("bokor", Controller.MODEL, squad="bravo"),
                               seat("power-lad", Controller.GM)])
    assert isinstance(refused, ModelSquadAgainstPlayers)
    assert refused.combatant_ids == ("bokor",)
    assert "replay" in str(refused)


def test_a_gm_seated_squad_member_is_model_seated_too():
    [refused] = seating.check([seat("ravel", Controller.PLAYER, is_npc=False),
                               seat("bokor", Controller.GM, squad="bravo")])
    assert isinstance(refused, ModelSquadAgainstPlayers)


def test_an_ev_squad_may_fight_a_player():
    """Ported from ``test_an_ev_squad_may_fight_a_player``: EV leaders are deterministic."""
    assert seating.check([seat("ravel", Controller.PLAYER, is_npc=False),
                          seat("bokor", Controller.EV, squad="bravo"),
                          seat("power-lad", Controller.EV, squad="bravo")]) == ()


def test_a_model_squad_with_no_player_in_the_fight_is_fine():
    assert seating.check([seat("bokor", Controller.MODEL, squad="bravo"),
                          seat("power-lad", Controller.MODEL, squad="bravo"),
                          seat("ravel", Controller.EV)]) == ()


def test_every_refusal_that_applies_is_returned_not_just_the_first():
    """The old door raised the first; a caller now hears every reason at once, in a fixed order
    (player agency, player in a squad, model squad against players)."""
    refusals = seating.check([
        seat("ravel", Controller.PLAYER, is_npc=False, squad="alpha"),
        seat("power-lad", Controller.MODEL, is_npc=False),
        seat("bokor", Controller.MODEL, squad="bravo"),
    ])
    assert [type(r) for r in refusals] == [PlayerCharacterSeatedToAModel, PlayerInASquad,
                                           ModelSquadAgainstPlayers]
    assert [r.combatant_ids for r in refusals] == [("power-lad",), ("ravel",), ("bokor",)]


# ------------------------------------------------------------------ input
@pytest.mark.parametrize("over", [
    {"combatant_id": ""},
    {"combatant_id": "  "},
    {"controller": "player"},
    {"is_npc": None},
    {"is_npc": 1},
    {"squad": ""},
    {"squad": 7},
    {"instance": True},
    {"instance": "active"},
])
def test_a_seat_refuses_a_value_of_the_wrong_kind(over):
    args = {"combatant_id": "ravel", "controller": Controller.PLAYER, "is_npc": False,
            "squad": None, "instance": IN_PLAY}
    args.update(over)
    with pytest.raises(ValueError):
        Seat(**args)


def test_a_seat_states_every_field():
    with pytest.raises(TypeError):
        Seat(combatant_id="ravel", controller=Controller.PLAYER, is_npc=False)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        Seat(combatant_id="ravel", controller=Controller.PLAYER, is_npc=False,  # type: ignore[call-arg]
             squad=None)


def test_a_combatant_seated_twice_is_refused():
    with pytest.raises(ValueError, match="ravel"):
        seating.check([seat("ravel", Controller.MODEL), seat("ravel", Controller.EV)])


def test_check_takes_seats_only():
    with pytest.raises(ValueError):
        seating.check([("ravel", "model")])  # type: ignore[list-item]


# ------------------------------------------------------------------ the instance's standing (item 13)
def test_a_base_with_no_campaign_instance_has_no_standing_to_refuse():
    """A codex base seated with no instance (a fight campaign's fighter) states ``instance`` None:
    there is no campaign instance whose standing could refuse it."""
    assert seating.check([seat("bokor", Controller.MODEL, instance=None),
                          seat("ravel", Controller.EV)]) == ()


def test_an_inactive_instance_is_refused_a_seat_naming_it():
    away = InstanceStanding(is_active=False, roster_status=RosterStatus.ACTIVE)
    [refused] = seating.check([seat("bokor", Controller.MODEL, instance=away),
                               seat("ravel", Controller.EV)])
    assert isinstance(refused, InstanceInactive)
    assert isinstance(refused, Refusal)
    assert refused.combatant_ids == ("bokor",)
    assert "bokor" in str(refused) and "ravel" not in str(refused)
    assert "not active" in str(refused)


def test_a_retired_instance_is_refused_a_seat_naming_it():
    retired = InstanceStanding(is_active=True, roster_status=RosterStatus.RETIRED)
    [refused] = seating.check([seat("ravel", Controller.PLAYER, is_npc=False, instance=retired),
                               seat("bokor", Controller.MODEL)])
    assert isinstance(refused, InstanceRetired)
    assert refused.combatant_ids == ("ravel",)
    assert "retired" in str(refused)


@pytest.mark.parametrize("status", [RosterStatus.ACTIVE, RosterStatus.BENCHED, RosterStatus.DEAD])
def test_only_retired_is_refused_by_roster_status(status):
    """Peter's 2026-12-22 answer refuses inactive and retired; his 2026-12-25 ruling is that a
    benched or a dead character can be seated."""
    standing = InstanceStanding(is_active=True, roster_status=status)
    assert seating.check([seat("ravel", Controller.EV, instance=standing)]) == ()


def test_an_inactive_retired_instance_earns_both_refusals_after_the_others():
    """Every refusal that applies, the two standing refusals last, inactive then retired."""
    gone = InstanceStanding(is_active=False, roster_status=RosterStatus.RETIRED)
    refusals = seating.check([
        seat("ravel", Controller.MODEL, is_npc=False, instance=gone),
        seat("power-lad", Controller.EV, instance=gone),
    ])
    assert [type(r) for r in refusals] == [PlayerCharacterSeatedToAModel, InstanceInactive,
                                           InstanceRetired]
    assert refusals[1].combatant_ids == ("power-lad", "ravel")
    assert refusals[2].combatant_ids == ("power-lad", "ravel")


@pytest.mark.parametrize("over", [
    {"is_active": None}, {"is_active": 1}, {"roster_status": "retired"}, {"roster_status": None},
])
def test_an_instance_standing_refuses_a_value_of_the_wrong_kind(over):
    args = {"is_active": True, "roster_status": RosterStatus.ACTIVE}
    args.update(over)
    with pytest.raises(ValueError):
        InstanceStanding(**args)


def test_an_instance_standing_states_every_field():
    with pytest.raises(TypeError):
        InstanceStanding(is_active=True)  # type: ignore[call-arg]


# --- whose choice a campaign character is, and who may seat somebody to it -------------------------

@pytest.mark.parametrize("is_npc,gm_controlled,owner,expected", [
    (False, False, "pat", "pat"), (False, True, "pat", "gm"), (True, False, "pat", None),
    (True, True, "gm", None), (False, False, None, None), (False, True, None, "gm")])
def test_whose_choice_a_character_is(is_npc, gm_controlled, owner, expected):
    assert seating.character_player(is_npc=is_npc, gm_controlled=gm_controlled, owner=owner,
                                    gm="gm") == expected


@pytest.mark.parametrize("purpose,seater_is_gm,player,whose,allowed", [
    (None, False, "pat", "pat", True), (None, False, "pat", "bea", False),
    (None, False, "pat", None, False), (None, True, "pat", "bea", True),
    (None, True, "pat", None, True), (FightPurpose.ARENA, False, "pat", None, True)])
def test_only_the_gm_seats_somebody_else_in_a_story(purpose, seater_is_gm, player, whose, allowed):
    assert seating.may_seat_as_player(purpose=purpose, seater_is_gm=seater_is_gm, player=player,
                                      character_player=whose) is allowed
