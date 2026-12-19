"""Matchmaking for a random fight: N fighters close enough in points (plan 3 Task 6; lifted from
the old random-fight roster module).

Point parity is the ONLY balance rule. A fight between a 3574-point fighter and a 194-point one is
not a fight, and seating one silently would make every downstream result (outcome, telemetry)
meaningless. So the band widens a stated number of times and then this module refuses.

THE POOL IS THE CALLER'S. Who may be seated (which books count as villains, which org's bases
the caller may see, only bases with a build and a cost) is decided by the query that builds the
pool, not here: a candidate this module is handed is eligible, and one it is not handed is never
drawn. The bands and the fighter bounds are the caller's too, stated on every call (no defaults:
they are one harness's values, not a rule of the game).

PURE: the randomness is an explicit ``random.Random``, so a seed reproduces a roster.
"""
from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise

from kirby_campaign._checks import require_text


class RosterUnavailable(RuntimeError):
    """No roster can be seated from this pool: too few candidates, no band holds enough of them,
    or a named fighter is not (or not uniquely) in the pool."""


@dataclass(frozen=True)
class Candidate:
    """One fighter the pool offers: a codex base, its name and its total cost in points."""

    base_id: str
    name: str
    total_cost: int

    def __post_init__(self) -> None:
        require_text("Candidate", base_id=self.base_id, name=self.name)
        _require_count("Candidate", "total_cost", self.total_cost, least=0)


@dataclass(frozen=True)
class Roster:
    """The fighters seated, in seating order (the anchor first), their costs, the anchor's cost and
    the band (a +/- percentage of the anchor's cost) that held them."""

    base_ids: tuple[str, ...]
    names: tuple[str, ...]
    costs: tuple[int, ...]
    anchor_cost: int
    band_pct: int


def _require_count(owner: str, field: str, value: object, *, least: int) -> None:
    if not isinstance(value, int) or isinstance(value, bool) or value < least:
        raise ValueError(f"{owner}: {field} {value!r} is not a whole number of at least {least}")


def _require_bounds(owner: str, fewest: object, most: object) -> None:
    # Two fighters is the least that is a fight at all.
    _require_count(owner, "fewest", fewest, least=2)
    _require_count(owner, "most", most, least=2)
    if most < fewest:  # type: ignore[operator]
        raise ValueError(f"{owner}: most {most} is below fewest {fewest}")


def _require_pool(owner: str, pool: Sequence[Candidate]) -> tuple[Candidate, ...]:
    pool = tuple(pool)
    seen: set[str] = set()
    for candidate in pool:
        if not isinstance(candidate, Candidate):
            raise ValueError(f"{owner}: {candidate!r} is not a Candidate")  # noqa: TRY004
        if candidate.base_id in seen:
            raise ValueError(f"{owner}: base {candidate.base_id!r} is in the pool twice")
        seen.add(candidate.base_id)
    return pool


def pick(pool: Sequence[Candidate], *, count: int, rng: random.Random, bands: Sequence[int],
         fewest: int, most: int) -> Roster:
    """``count`` fighters within a point band of a randomly chosen anchor.

    The pool is ordered by base id first, so the same seed over the same pool reproduces the same
    roster whatever order the caller handed it in. One anchor is drawn; then each band of
    ``bands`` (ascending whole percentages, tried in order) is tried around the anchor's cost
    until ``count - 1`` other candidates fall inside it, and that many are sampled from it. The
    band that held them is recorded. ``count`` must lie in ``fewest..most``.

    Raises ``RosterUnavailable`` when the pool holds fewer than ``count`` candidates, or when even
    the widest band cannot hold ``count - 1`` around the anchor; bad arguments are ``ValueError``.
    """
    if not isinstance(rng, random.Random):
        raise ValueError(f"pick: rng {rng!r} is not a random.Random")  # noqa: TRY004
    bands = tuple(bands)
    if not bands:
        raise ValueError("pick: bands is empty; state at least one band")
    for band in bands:
        _require_count("pick", "band", band, least=1)
    if any(later <= earlier for earlier, later in pairwise(bands)):
        raise ValueError(f"pick: bands {bands} do not widen band by band")
    _require_bounds("pick", fewest, most)
    _require_count("pick", "count", count, least=0)
    if not fewest <= count <= most:
        raise ValueError(f"pick: count must be {fewest}..{most}, got {count}")
    ordered = sorted(_require_pool("pick", pool), key=lambda c: c.base_id)
    if len(ordered) < count:
        raise RosterUnavailable(f"only {len(ordered)} eligible candidates for a {count}-way fight")

    anchor = rng.choice(ordered)
    anchor_cost = anchor.total_cost
    for band in bands:
        lo = anchor_cost * (1 - band / 100)
        hi = anchor_cost * (1 + band / 100)
        in_band = [c for c in ordered
                   if lo <= c.total_cost <= hi and c.base_id != anchor.base_id]
        if len(in_band) >= count - 1:
            chosen = [anchor, *rng.sample(in_band, count - 1)]
            return Roster(base_ids=tuple(c.base_id for c in chosen),
                          names=tuple(c.name for c in chosen),
                          costs=tuple(c.total_cost for c in chosen),
                          anchor_cost=anchor_cost, band_pct=band)

    raise RosterUnavailable(
        f"no band up to +/-{bands[-1]}% around {anchor_cost} points holds {count} candidates; "
        f"refusing to seat a mismatched fight")


def by_names(pool: Sequence[Candidate], *, names: Sequence[str], fewest: int,
             most: int) -> Roster:
    """A roster of NAMED fighters, bypassing the band: for staging a particular matchup or
    reproducing a reported fight.

    Each name must match exactly one candidate, compared whole and regardless of case (the old
    match was a SQL ILIKE on the name; a ``%`` or ``_`` in a name is now an ordinary character,
    never a pattern). An unknown or ambiguous name raises ``RosterUnavailable`` naming it rather
    than quietly seating someone else, and so does a name given twice (compared as the match is,
    regardless of case). The fighters are seated in the order named; the first is
    the anchor and the band is ``round(100 * largest cost distance from the anchor / the
    anchor's cost)`` (0 for a zero-cost anchor). The number named must lie in ``fewest..most``
    (``ValueError``), checked after every name is found, as before.
    """
    if isinstance(names, str):
        raise ValueError(f"by_names: names {names!r} is one string, not a list of names")  # noqa: TRY004
    names = tuple(names)
    for want in names:
        require_text("by_names", name=want)
    _require_bounds("by_names", fewest, most)
    candidates = _require_pool("by_names", pool)
    seen: set[str] = set()
    for want in names:
        if want.lower() in seen:
            raise RosterUnavailable(f"{want!r} is named twice; a fighter does not fight themselves")
        seen.add(want.lower())

    chosen: list[Candidate] = []
    for want in names:
        matches = [c for c in candidates if c.name.lower() == want.lower()]
        if not matches:
            raise RosterUnavailable(f"no eligible candidate named {want!r}")
        if len(matches) > 1:
            raise RosterUnavailable(f"{want!r} is ambiguous: matches {len(matches)} candidates")
        chosen.append(matches[0])

    if not fewest <= len(chosen) <= most:
        raise ValueError(f"by_names: a fight needs {fewest}..{most} fighters, got {len(chosen)}")

    costs = tuple(c.total_cost for c in chosen)
    anchor = costs[0]
    spread = max(abs(cost - anchor) for cost in costs)
    band = round(100 * spread / anchor) if anchor else 0
    return Roster(base_ids=tuple(c.base_id for c in chosen), names=tuple(c.name for c in chosen),
                  costs=costs, anchor_cost=anchor, band_pct=band)
