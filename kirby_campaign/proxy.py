"""A player's AI proxy: what a valid set of guidelines is, who may set and read them, who may put a
fighter on proxy (player-AI-proxy spec, 2026-12-23).

PURE: the caller states each fact and asks. The choosing (the proxy seat, how guidelines reach the
model's page) is kirby-ai's; the rows are the campaign service's. This package holds the rules
both ask, and the enums the service's CHECK constraints are written from.

Reuse, not copy: who may set or read guidelines is ``fights.may_read_orders``'s rule (Peter
confirmed it for orders 2026-12-23: a player reads and sets their own fighter's, the GM and
operators every fighter's), so the two functions here delegate to it and cannot drift from it.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType
from typing import get_args
from uuid import UUID

from kirby_combat.health import HealthState

from kirby_campaign._checks import require_bool, require_text
from kirby_campaign.fights import may_read_orders
from kirby_campaign.seating import Controller

#: The stated style value that means "the style the build's own role gives" (the engine's read),
#: as against a named style from kirby-ai's catalog. A value, not a missing one: a player who
#: wants the build's style says so.
FROM_BUILD = "from_build"

MAX_LINES = 12
MAX_LINE_LENGTH = 200


class BreakOff(Enum):
    """The health rung at which the proxy's fighter breaks contact. ``NEVER`` is stated, not a
    missing choice."""

    HURT = "hurt"
    BADLY_HURT = "badly_hurt"
    NEVER = "never"

    @property
    def rung(self) -> HealthState | None:
        """The engine's health rung this break-off names (kirby-combat's ``HealthState``, the
        ladder ``classify_health`` answers on): the spec's fixed values, ``hurt`` is
        ``"wounded"``, ``badly_hurt`` is ``"critical"``; ``never`` is no rung, None (stated).
        The meaning lives here, beside the choice, so no caller holds a second copy of it
        (player-AI-proxy final review M1b)."""
        return _BREAK_OFF_RUNGS[self]


_BREAK_OFF_RUNGS: Mapping[BreakOff, HealthState | None] = MappingProxyType({
    BreakOff.HURT: "wounded", BreakOff.BADLY_HURT: "critical", BreakOff.NEVER: None})
# Held to the engine's vocabulary at import: a rung the engine renamed fails here, not mid-fight.
if not ({r for r in _BREAK_OFF_RUNGS.values() if r is not None} <= set(get_args(HealthState))
        and set(_BREAK_OFF_RUNGS) == set(BreakOff)):
    raise ImportError(f"BreakOff's rungs {dict(_BREAK_OFF_RUNGS)} are not kirby-combat's "
                      f"HealthState {get_args(HealthState)}, or a BreakOff has none")


class LethalForce(Enum):
    FREELY = "freely"
    LAST_RESORT = "last_resort"


@dataclass(frozen=True)
class Guidelines:
    """One set of a player's guidelines for a character instance. Every choice is stated;
    ``protect_instance_id=None`` is "nobody", stated. ``lines`` are the free text, in order."""

    style: str
    break_off: BreakOff
    protect_instance_id: UUID | None
    lethal: LethalForce
    lines: tuple[str, ...]

    def __post_init__(self) -> None:
        require_text("Guidelines", style=self.style)
        if not isinstance(self.break_off, BreakOff):
            raise ValueError(f"Guidelines: break_off {self.break_off!r} is not a BreakOff")  # noqa: TRY004
        if not isinstance(self.lethal, LethalForce):
            raise ValueError(f"Guidelines: lethal {self.lethal!r} is not a LethalForce")  # noqa: TRY004
        if self.protect_instance_id is not None and not isinstance(self.protect_instance_id, UUID):
            raise ValueError(
                f"Guidelines: protect_instance_id {self.protect_instance_id!r} is not a UUID or None")
        if not isinstance(self.lines, tuple):
            raise ValueError(f"Guidelines: lines must be a tuple of text, not {self.lines!r}")  # noqa: TRY004
        if len(self.lines) > MAX_LINES:
            raise ValueError(f"Guidelines: lines are {len(self.lines)}, at most {MAX_LINES}")
        for i, line in enumerate(self.lines):
            if not isinstance(line, str) or not line.strip():
                raise ValueError(f"Guidelines: lines[{i}] is blank or not text")
            if len(line) > MAX_LINE_LENGTH:
                raise ValueError(
                    f"Guidelines: lines[{i}] is {len(line)} characters, at most {MAX_LINE_LENGTH}")


class GuidelinesRefusal(Enum):
    UNKNOWN_STYLE = "unknown_style"
    PROTECT_SELF = "protect_self"
    #: The protectee is not a character instance of this campaign.
    PROTECT_NOT_IN_CAMPAIGN = "protect_not_in_campaign"
    #: The protectee is in the campaign but not active (retired, removed).
    PROTECT_NOT_ACTIVE = "protect_not_active"


def guidelines_refusal(guidelines: Guidelines, *, own_instance_id: UUID,
                       campaign_instance_ids: frozenset[UUID],
                       active_instance_ids: frozenset[UUID],
                       known_styles: frozenset[str]) -> GuidelinesRefusal | None:
    """Why these guidelines cannot be stored for ``own_instance_id``, or None. ``known_styles`` is
    the caller's (kirby-ai's catalog; this package cannot import it); ``FROM_BUILD`` is always a
    style. A protectee must be ANOTHER character instance of the same campaign, and active."""
    if guidelines.style != FROM_BUILD and guidelines.style not in known_styles:
        return GuidelinesRefusal.UNKNOWN_STYLE
    protectee = guidelines.protect_instance_id
    if protectee is None:
        return None
    if protectee == own_instance_id:
        return GuidelinesRefusal.PROTECT_SELF
    if protectee not in campaign_instance_ids:
        return GuidelinesRefusal.PROTECT_NOT_IN_CAMPAIGN
    if protectee not in active_instance_ids:
        return GuidelinesRefusal.PROTECT_NOT_ACTIVE
    return None


def may_read_guidelines(*, is_gm: bool, is_operator: bool, actor_sub: str,
                        player_sub: str | None) -> bool:
    """May ``actor_sub`` read one fighter's guidelines? ``fights.may_read_orders``'s rule."""
    return may_read_orders(is_gm=is_gm, is_operator=is_operator, actor_sub=actor_sub,
                           player_sub=player_sub)


def may_set_guidelines(*, is_gm: bool, is_operator: bool, actor_sub: str,
                       player_sub: str | None) -> bool:
    """May ``actor_sub`` set one fighter's guidelines? The same people who may read them: the
    fighter's player, the GM and operators."""
    return may_read_orders(is_gm=is_gm, is_operator=is_operator, actor_sub=actor_sub,
                           player_sub=player_sub)


class ProxySwitchRefusal(Enum):
    #: The fight pinned no proxy seat: proxies are off for it.
    PROXIES_OFF = "proxies_off"
    #: The fighter's controller is not a player's.
    NOT_A_PLAYER_FIGHTER = "not_a_player_fighter"
    #: The fighter's base carries canon directives (pinned in the fight at create). On proxy his
    #: guidelines take the page's canon place, so the directives would reach no page; kirby-ai
    #: refuses such a stack. Refused at the switch, by name, rather than failing every Phase
    #: after it (player-AI-proxy final review I3). Whether guidelines should override canon is
    #: Peter's call, open.
    HAS_CANON_DIRECTIVES = "has_canon_directives"
    NO_GUIDELINES = "no_guidelines"


def proxy_switch_refusal(*, proxy_seat: str | None, controller: Controller,
                         has_directives: bool,
                         has_guidelines: bool) -> ProxySwitchRefusal | None:
    """Why a fighter cannot be put on proxy, in the order stated, or None. Ownership (who may
    flip it) is ``fights.declare_refusal``'s, asked first by the caller. ``proxy_seat`` is the
    seat the fight pinned at create (None: proxies off). ``has_directives`` is whether the fight
    pinned canon directives for this fighter (the caller reads its own pins: no codex is asked).
    Canon directives come before guidelines: guidelines would not make the switch possible."""
    if proxy_seat is not None:
        require_text("proxy_switch_refusal", proxy_seat=proxy_seat)
    if not isinstance(controller, Controller):
        raise ValueError(  # noqa: TRY004
            f"proxy_switch_refusal: controller {controller!r} is not a Controller")
    require_bool("proxy_switch_refusal", has_directives=has_directives,
                 has_guidelines=has_guidelines)
    if proxy_seat is None:
        return ProxySwitchRefusal.PROXIES_OFF
    if controller is not Controller.PLAYER:
        return ProxySwitchRefusal.NOT_A_PLAYER_FIGHTER
    if has_directives:
        return ProxySwitchRefusal.HAS_CANON_DIRECTIVES
    if not has_guidelines:
        return ProxySwitchRefusal.NO_GUIDELINES
    return None


@dataclass(frozen=True)
class SeatedInstance:
    """A character instance seated in a fight, as the protectee rule reads him: his combatant id
    (the engine's) and his side, None in a free-for-all."""

    combatant_id: str
    side: str | None

    def __post_init__(self) -> None:
        require_text("SeatedInstance", combatant_id=self.combatant_id)
        if self.side is not None:
            require_text("SeatedInstance", side=self.side)


@dataclass(frozen=True)
class ProtecteeSeated:
    """The protectee is seated on the fighter's own side: the proxy covers ``combatant_id``."""

    combatant_id: str


@dataclass(frozen=True)
class ProtecteeAbsent:
    """The protectee is not seated on the fighter's side (not seated, across the table, or the
    fight is a free-for-all): the page says he is not in this fight."""


def protectee_placement(*, protect_instance_id: UUID, own_side: str | None,
                        seated: Mapping[UUID, SeatedInstance]
                        ) -> ProtecteeSeated | ProtecteeAbsent:
    """Where the named protectee stands for this fight (spec: "Protect applies only while the
    named ally is seated in the same fight on the fighter's side").

    ``seated`` maps each seated instance to his seat; ``own_side`` is the fighter's side, None in a
    free-for-all, where nobody shares a side, so the protectee is absent whatever his own side.
    "Nobody" (no protectee) is the caller's, stated before asking: this takes an instance id."""
    if not isinstance(protect_instance_id, UUID):
        raise ValueError(  # noqa: TRY004
            f"protectee_placement: protect_instance_id {protect_instance_id!r} is not a UUID")
    if own_side is not None:
        require_text("protectee_placement", own_side=own_side)
    for instance_id, seat in seated.items():
        if not isinstance(instance_id, UUID) or not isinstance(seat, SeatedInstance):
            raise ValueError(  # noqa: TRY004
                f"protectee_placement: seated maps an instance UUID to a "
                f"SeatedInstance, not {instance_id!r}: {seat!r}")
    ally = seated.get(protect_instance_id)
    if ally is None or own_side is None or ally.side != own_side:
        return ProtecteeAbsent()
    return ProtecteeSeated(combatant_id=ally.combatant_id)
