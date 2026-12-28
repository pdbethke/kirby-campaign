"""Who may be seated how in a fight: the refusals a fight's create checks before anything is
stored (plan 3 Task 6; lifted from the old fight create door).

Two kinds of rule live here, and the difference matters:

* **Player agency** (``PlayerCharacterSeatedToAModel``) is a campaign rule: a player character is
  played by its player, and no seat answers for one.
* **The instance's standing** (``InstanceInactive``, ``InstanceRetired``) is a campaign rule too
  (plan 3b item 13, Peter 2026-12-22): a campaign instance that is not active, or is retired from
  the roster, is not seated. kirby-api checked neither. Only those two are refused: a
  benched or a dead character may be seated (Peter 2026-12-25).
* **The squad limits** (``PlayerInASquad``, ``ModelSquadAgainstPlayers``) are NOT game rules
  (plan 3, Q9). They are a capability limit of the fight harness: a squad leader is asked for
  orders at the top of their Phase, a player's seat has no way to be asked for orders yet, and a
  leader's orders are not on the answer tape, so a Phase replayed after a player's question would
  ask a model leader again and could get a different answer. Each limit lifts when its gap closes
  (players asked for orders; orders on the tape), and this module is where it is lifted.

PURE: the consumer states each seat (who the combatant is, who answers for it, whether it is an
NPC, its squad) and asks. ``check`` returns every refusal that applies, not only the first, so a
caller can say everything wrong with a seating at once.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum

from kirby_campaign._checks import require_bool, require_text
from kirby_campaign.campaign_roles import FightPurpose
from kirby_campaign.roster import RosterStatus


class Controller(Enum):
    """Who answers for a combatant. kirby-campaign's own vocabulary: it depends on no seat
    implementation, so the consumer maps its seat layer's controller to this one (or this one
    to it) at the seam, and the values are the ones the fight tables store.

    * ``PLAYER``: the participant's player declares.
    * ``GM``: the GM's seat, which in the harness is a model seat.
    * ``MODEL``: a model seat.
    * ``EV``: the expected-value seat, deterministic and drawing no dice.
    """

    PLAYER = "player"
    GM = "gm"
    MODEL = "model"
    EV = "ev"


#: The controllers whose seat is a model (both route to the model chooser).
MODEL_SEATED = frozenset({Controller.MODEL, Controller.GM})


@dataclass(frozen=True)
class InstanceStanding:
    """Where a campaign instance stands, as its row says: ``is_active`` (the instance's own flag)
    and its ``roster_status``. Both stated; neither is guessed from the other."""

    is_active: bool
    roster_status: RosterStatus

    def __post_init__(self) -> None:
        require_bool("InstanceStanding", is_active=self.is_active)
        if not isinstance(self.roster_status, RosterStatus):
            raise ValueError(f"InstanceStanding: roster_status {self.roster_status!r} is not a "  # noqa: TRY004
                             "RosterStatus")


@dataclass(frozen=True)
class Seat:
    """One combatant as the fight would seat it. Every field is stated: ``squad`` None is "in no
    squad", a meaning and not a default; ``is_npc`` is the character's, never guessed;
    ``instance`` is the campaign instance's standing, and None is "a base seated with no campaign
    instance" (a fight campaign's fighter), again a meaning."""

    combatant_id: str
    controller: Controller
    is_npc: bool
    squad: str | None
    instance: InstanceStanding | None

    def __post_init__(self) -> None:
        require_text("Seat", combatant_id=self.combatant_id)
        if not isinstance(self.controller, Controller):
            raise ValueError(f"Seat: controller {self.controller!r} is not a Controller")  # noqa: TRY004
        require_bool("Seat", is_npc=self.is_npc)
        if self.squad is not None:
            require_text("Seat", squad=self.squad)
        if self.instance is not None and not isinstance(self.instance, InstanceStanding):
            raise ValueError(f"Seat: instance {self.instance!r} is not an InstanceStanding or "
                             "None")


@dataclass(frozen=True)
class Refusal:
    """A seating the fight will not take, naming the combatants it is about (sorted)."""

    combatant_ids: tuple[str, ...]

    def __str__(self) -> str:
        raise NotImplementedError  # each refusal says its own sentence


@dataclass(frozen=True)
class PlayerCharacterSeatedToAModel(Refusal):
    """A player character seated to anything but ``PLAYER``. Player agency: nothing else may
    answer for one, the GM's seat and the EV seat included."""

    def __str__(self) -> str:
        return ("a player character may only be played by its player, and these were seated to "
                f"another controller: {list(self.combatant_ids)}")


@dataclass(frozen=True)
class PlayerInASquad(Refusal):
    """A ``PLAYER``-controlled combatant in a squad. Any squad member may come to lead (the
    engine's leader rule does not look at controllers), a leader is asked for orders, and a
    player cannot be asked yet. A harness capability limit (Q9), lifted when a player can be
    asked for orders."""

    def __str__(self) -> str:
        return ("a player cannot yet be asked for squad orders, and any squad member may come to "
                f"lead; seat these in no squad: {list(self.combatant_ids)}")


@dataclass(frozen=True)
class ModelSquadAgainstPlayers(Refusal):
    """A model-seated (``MODEL`` or ``GM``) squad member in a fight with a player. A model leader's
    orders are not on the answer tape, so a Phase replayed after a player's question asks it
    again and it may answer differently. An EV squad may fight players: EV leaders are
    deterministic. A harness capability limit (Q9), lifted when the tape carries orders."""

    def __str__(self) -> str:
        return ("squad orders are not taped yet, so a model-seated squad leader would be asked "
                "again for their orders on a Phase replayed after a player's question; in a "
                f"fight with a player, seat these in no squad or as ev: {list(self.combatant_ids)}")


@dataclass(frozen=True)
class InstanceInactive(Refusal):
    """A campaign instance whose ``is_active`` is false. Named for its reason, apart from
    ``InstanceRetired``, so a caller can say which (plan 3b item 13)."""

    def __str__(self) -> str:
        return ("a campaign instance that is not active may not be seated in a fight: "
                f"{list(self.combatant_ids)}")


@dataclass(frozen=True)
class InstanceRetired(Refusal):
    """A campaign instance retired from the roster (``RosterStatus.RETIRED``). The roster status
    is the GM's or the owner's to change back; a retired character is brought back first."""

    def __str__(self) -> str:
        return ("a retired campaign instance may not be seated in a fight; bring it back to the "
                f"roster first: {list(self.combatant_ids)}")


def character_player(*, is_npc: bool, gm_controlled: bool, owner: str | None,
                     gm: str) -> str | None:
    """Whose choice a campaign character is: its owner's, or the GM's (``gm``) while the GM has
    taken control of it. None for an NPC, which is nobody's own (the GM seats it as they like), and
    for a character whose owner is not known here (``owner`` None)."""
    require_bool("character_player", is_npc=is_npc, gm_controlled=gm_controlled)
    if is_npc:
        return None
    return gm if gm_controlled else owner


def may_seat_as_player(*, purpose: FightPurpose | None, seater_is_gm: bool, player: str,
                       character_player: str | None) -> bool:
    """May whoever sets up a fight seat ``player`` to answer for a character whose choice is
    ``character_player``'s (the function of that name)?

    In a story campaign only the GM may hand a character to somebody else, or take an NPC as their
    own seat; anybody else seats each character to its own player (Peter, 2026-12-28). A fight
    campaign (``purpose`` stated) has no story: anybody in it may play anything."""
    require_bool("may_seat_as_player", seater_is_gm=seater_is_gm)
    require_text("may_seat_as_player", player=player)
    return purpose is not None or seater_is_gm or player == character_player


def check(seats: Sequence[Seat]) -> tuple[Refusal, ...]:
    """Every refusal ``seats`` earns, in a fixed order (player agency, player in a squad, model
    squad against players, instance not active, instance retired); ``()`` is a seating the fight
    may take. A combatant seated twice, or
    anything but a ``Seat``, is bad input (``ValueError``), not a refusal."""
    seats = tuple(seats)
    seen: set[str] = set()
    for s in seats:
        if not isinstance(s, Seat):
            raise ValueError(f"seating.check: {s!r} is not a Seat")  # noqa: TRY004
        if s.combatant_id in seen:
            raise ValueError(f"seating.check: combatant {s.combatant_id!r} is seated twice")
        seen.add(s.combatant_id)

    refusals: list[Refusal] = []
    misseated = sorted(s.combatant_id for s in seats
                       if not s.is_npc and s.controller is not Controller.PLAYER)
    if misseated:
        refusals.append(PlayerCharacterSeatedToAModel(tuple(misseated)))

    in_squads = [s for s in seats if s.squad is not None]
    players = sorted(s.combatant_id for s in in_squads if s.controller is Controller.PLAYER)
    if players:
        refusals.append(PlayerInASquad(tuple(players)))
    if any(s.controller is Controller.PLAYER for s in seats):
        models = sorted(s.combatant_id for s in in_squads if s.controller in MODEL_SEATED)
        if models:
            refusals.append(ModelSquadAgainstPlayers(tuple(models)))

    instanced = [s for s in seats if s.instance is not None]
    inactive = sorted(s.combatant_id for s in instanced if not s.instance.is_active)
    if inactive:
        refusals.append(InstanceInactive(tuple(inactive)))
    retired = sorted(s.combatant_id for s in instanced
                     if s.instance.roster_status is RosterStatus.RETIRED)
    if retired:
        refusals.append(InstanceRetired(tuple(retired)))
    return tuple(refusals)
