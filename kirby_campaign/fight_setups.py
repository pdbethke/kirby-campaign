"""Named setups for a random fight: everything it must be told, chosen together by name.

A random fight states every term and defaults none. That is right, and it is a dozen terms. A setup
is a GM's shorthand: ONE stated choice ("a quick brawl") that names all of them. Nothing here is a
default: a setup is used only when somebody picks it, and every term may be changed after.

These are table choices, not rules of the game, so no page is cited. The seats are named as the
generation service names them; the caller checks they exist (this package knows no AI).

What a setup leaves out: the seed (rolled afresh each time, or the same setup would be the same
fight) and the campaign (it says only which of the org's fight campaigns it belongs in).
"""
from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass, replace

from kirby_combat import StopKind
from kirby_combat.template import TEMPLATES_BY_NAME
from kirby_world.generate import ArenaGenerator

from kirby_campaign._checks import require_text
from kirby_campaign.campaign_roles import FightPurpose


@dataclass(frozen=True)
class FightSetup:
    """One named setup. ``sources`` are book tags; ``review_seat`` and ``narration_seat`` may be
    None, which says "none"."""

    key: str
    name: str
    summary: str
    purpose: FightPurpose
    sources: tuple[str, ...]
    count: int
    template_id: str
    generator: ArenaGenerator
    stop: StopKind
    real_objects: bool
    max_turns: int
    stalemate_after: int
    max_steps: int
    seat: str
    review_seat: str | None
    narration_seat: str | None

    def __post_init__(self) -> None:
        require_text("FightSetup", key=self.key, name=self.name, summary=self.summary,
                     seat=self.seat)
        if not self.sources or len(set(self.sources)) != len(self.sources):
            raise ValueError(f"FightSetup {self.key}: name one or more distinct sources")
        if self.template_id not in TEMPLATES_BY_NAME:
            raise ValueError(f"FightSetup {self.key}: no ruleset {self.template_id!r}")
        for field in ("count", "max_turns", "stalemate_after", "max_steps"):
            value = getattr(self, field)
            if not isinstance(value, int) or isinstance(value, bool) or value < 1:
                raise ValueError(f"FightSetup {self.key}: {field} {value!r} is not at least 1")
        if self.max_steps < self.count * self.max_turns * 12:
            # A fighter acts at most twelve times a Turn (SPD 12): fewer steps than that could end
            # the fight on the worker's budget before its own last Turn, which reads as a fault.
            raise ValueError(f"FightSetup {self.key}: max_steps {self.max_steps} may not reach "
                             f"Turn {self.max_turns} with {self.count} fighters")


def offered(*, villains: Mapping[str, int], deciders: Collection[str],
            reviewers: Collection[str], narrators: Collection[str]) -> tuple[FightSetup, ...]:
    """The setups that can be fought here. ``villains`` is how many fighters each source the org may
    read holds; the other three are the seats available for each job.

    A setup draws from those of its books the org has: the others would find nobody. It is left out,
    never altered, when a seat it names is not available or its books hold too few fighters."""
    out = []
    for setup in SETUPS:
        held = tuple(s for s in setup.sources if villains.get(s, 0) > 0)
        if (sum(villains[s] for s in held) >= setup.count and setup.seat in deciders
                and (setup.review_seat is None or setup.review_seat in reviewers)
                and (setup.narration_seat is None or setup.narration_seat in narrators)):
            out.append(replace(setup, sources=held))
    return tuple(out)


#: The books of villains: people who fight, close enough in kind to be matched on points.
_VILLAINS = ("CV1", "CV2", "CV3", "OSE")

SETUPS: tuple[FightSetup, ...] = (
    FightSetup(
        key="quick_brawl", name="Quick brawl",
        summary="Three villains, some cover, over in a few Turns. Narrated.",
        purpose=FightPurpose.ARENA, sources=_VILLAINS, count=3, template_id="6e-superheroic",
        generator=ArenaGenerator.WITH_COVER, stop=StopKind.LAST_SIDE_STANDING, real_objects=False,
        max_turns=4, stalemate_after=30, max_steps=150, seat="combat-pick", review_seat=None,
        narration_seat="combat-atmosphere"),
    FightSetup(
        key="long_war", name="Long war",
        summary="Six villains to the last one standing, every declaration checked. Narrated.",
        purpose=FightPurpose.ARENA, sources=_VILLAINS, count=6, template_id="6e-superheroic",
        generator=ArenaGenerator.WITH_COVER, stop=StopKind.LAST_SIDE_STANDING, real_objects=True,
        max_turns=12, stalemate_after=60, max_steps=900, seat="combat-pick",
        review_seat="combat-review", narration_seat="combat-atmosphere"),
    FightSetup(
        key="first_blood", name="First blood",
        summary="Four villains; the first to lose any STUN ends it. Not narrated.",
        purpose=FightPurpose.ARENA, sources=_VILLAINS, count=4, template_id="6e-superheroic",
        generator=ArenaGenerator.WALLS_ONLY, stop=StopKind.FIRST_BLOOD, real_objects=False,
        max_turns=4, stalemate_after=40, max_steps=200, seat="combat-pick", review_seat=None,
        narration_seat=None),
)
