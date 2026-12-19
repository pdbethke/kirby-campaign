"""Who may be seated how (plan 3 Task 6; ported from the parked kirby-api's fight create door).

Three refusals, each naming the combatants it is about, and every one that applies is returned:

* a player character seated to anything but its player (player agency);
* a player in a squad (Q9: a capability limit of the harness, not a game rule);
* a model-seated squad member in a fight with a player (Q9, the same kind of limit).

Ported from ``tests/combat/test_routes.py`` (the two player-agency tests) and
``tests/combat/test_squads_are_stored.py`` (the three squad tests). Those ran through the create
route with seeded characters; the rule is pure, so these state the seats directly.
"""
from __future__ import annotations

import pytest

from kirby_campaign import seating
from kirby_campaign.seating import (
    Controller,
    ModelSquadAgainstPlayers,
    PlayerCharacterSeatedToAModel,
    PlayerInASquad,
    Refusal,
    Seat,
)


def seat(combatant_id: str, controller: Controller, *, is_npc: bool = True,
         squad: str | None = None) -> Seat:
    return Seat(combatant_id=combatant_id, controller=controller, is_npc=is_npc, squad=squad)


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
])
def test_a_seat_refuses_a_value_of_the_wrong_kind(over):
    args = {"combatant_id": "ravel", "controller": Controller.PLAYER, "is_npc": False,
            "squad": None}
    args.update(over)
    with pytest.raises(ValueError):
        Seat(**args)


def test_a_seat_states_every_field():
    with pytest.raises(TypeError):
        Seat(combatant_id="ravel", controller=Controller.PLAYER, is_npc=False)  # type: ignore[call-arg]


def test_a_combatant_seated_twice_is_refused():
    with pytest.raises(ValueError, match="ravel"):
        seating.check([seat("ravel", Controller.MODEL), seat("ravel", Controller.EV)])


def test_check_takes_seats_only():
    with pytest.raises(ValueError):
        seating.check([("ravel", "model")])  # type: ignore[list-item]
