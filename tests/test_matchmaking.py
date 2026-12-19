"""Matchmaking: N fighters close enough in points to make a real fight (plan 3 Task 6).

Ported from the parked kirby-api's ``tests/combat/random_fight/test_roster.py``. The pool was a
query there; it is a list of candidates here (the pool query becomes a codex command). The bands
and the bounds were constants there; they are required arguments here, and these tests state the
harness's values (bands 10, 20, 35 percent; 3 to 10 fighters).
"""
from __future__ import annotations

import random

import pytest

from kirby_campaign import matchmaking
from kirby_campaign.matchmaking import Candidate, Roster, RosterUnavailable

#: The harness's values, stated by the caller (they were the old module's constants).
BANDS = (10, 20, 35)
FEWEST = 3
MOST = 10


def pick(pool, *, count, rng, bands=BANDS, fewest=FEWEST, most=MOST):
    return matchmaking.pick(pool, count=count, rng=rng, bands=bands, fewest=fewest, most=most)


def by_names(pool, names, *, fewest=FEWEST, most=MOST):
    return matchmaking.by_names(pool, names=names, fewest=fewest, most=most)


def c(base_id: str, name: str, cost: int) -> Candidate:
    return Candidate(base_id=base_id, name=name, total_cost=cost)


#: A synthetic pool at several costs (names invented, not book characters).
POOL = (
    c("b-01", "Gravel", 300), c("b-02", "Slate", 310), c("b-03", "Quartz", 320),
    c("b-04", "Basalt", 340), c("b-05", "Flint", 355), c("b-06", "Shale", 390),
    c("b-07", "Marble", 420), c("b-08", "Granite", 450), c("b-09", "Pumice", 500),
    c("b-10", "Obsidian", 520), c("b-11", "Jasper", 600), c("b-12", "Onyx", 640),
)

#: Seed 42, count 3 over POOL. Checked by hand: the anchor is Jasper (600); +/-10% (540..660)
#: holds only Onyx, +/-20% (480..720) holds Pumice, Obsidian and Onyx, so the band is 20 and two
#: of those three are sampled.
PINNED_42 = Roster(base_ids=("b-11", "b-09", "b-12"), names=("Jasper", "Pumice", "Onyx"),
                   costs=(600, 500, 640), anchor_cost=600, band_pct=20)


def test_returns_the_requested_count_of_distinct_fighters():
    r = pick(POOL, rng=random.Random(1234), count=4)
    assert isinstance(r, Roster)
    assert len(r.base_ids) == 4
    assert len(set(r.base_ids)) == 4, "no fighter fights themselves"
    assert len(r.names) == len(r.costs) == 4


def test_every_pick_is_inside_the_reported_band():
    for seed in range(40):
        try:
            r = pick(POOL, rng=random.Random(seed), count=5)
        except RosterUnavailable:
            continue
        lo = r.anchor_cost * (1 - r.band_pct / 100)
        hi = r.anchor_cost * (1 + r.band_pct / 100)
        for cost in r.costs:
            assert lo <= cost <= hi, f"{cost} outside +/-{r.band_pct}% of {r.anchor_cost}"
        assert r.band_pct in BANDS
        assert r.costs[0] == r.anchor_cost, "the anchor is seated first"


def test_same_seed_gives_the_same_roster():
    a = pick(POOL, rng=random.Random(7), count=3)
    b = pick(POOL, rng=random.Random(7), count=3)
    assert a == b


def test_the_pools_order_does_not_change_the_roster():
    """The old query ordered by id so a seed reproduced a roster; the pool is ordered by base id
    here for the same reason, whatever order the caller hands it in."""
    shuffled = list(POOL)
    random.Random(3).shuffle(shuffled)
    assert pick(shuffled, rng=random.Random(7), count=4) == pick(POOL, rng=random.Random(7),
                                                                 count=4)


def test_a_seed_gives_a_known_roster():
    """Determinism pinned to numbers: the whole roster seed 42 draws from ``POOL`` (the anchor
    first, then the sample, both from the one ``random.Random``)."""
    assert pick(POOL, rng=random.Random(42), count=3) == PINNED_42


def test_the_band_widens_only_as_far_as_it_must():
    """Anchor 1000 with neighbours at 1150 and 1300: 10 holds none, 20 holds one, 35 holds both.
    A 3-way fight widens to 35, a 2-way one stops at 20."""
    pool = [c("a", "Anchor", 1000), c("b", "Near", 1150), c("d", "Far", 1300)]

    class First(random.Random):
        def choice(self, seq):
            return seq[0]

    r3 = pick(pool, rng=First(1), count=3)
    assert r3.band_pct == 35 and set(r3.base_ids) == {"a", "b", "d"}
    r2 = pick(pool, rng=First(1), count=2, fewest=2)
    assert r2.band_pct == 20 and r2.base_ids == ("a", "b")


def test_count_outside_the_stated_range_is_refused():
    with pytest.raises(ValueError):
        pick(POOL, rng=random.Random(1), count=FEWEST - 1)
    with pytest.raises(ValueError):
        pick(POOL, rng=random.Random(1), count=MOST + 1)


def test_an_impossible_band_raises_rather_than_seating_a_mismatch():
    """A 3574-point fighter must never be seated against a 194-point one. The old test truncated
    the pool below what any band could hold; here the pool is simply that small."""
    with pytest.raises(RosterUnavailable, match="only 2 eligible"):
        pick(POOL[:2], rng=random.Random(1), count=10)


def test_a_pool_no_band_can_seat_is_refused_naming_the_widest_band():
    pool = [c("x", "Huge", 3574), c("y", "Tiny", 194), c("z", "Mid", 900)]
    with pytest.raises(RosterUnavailable, match=r"35%"):
        pick(pool, rng=random.Random(1), count=3)


def test_a_candidate_not_in_the_pool_is_never_sampled():
    """The old tenancy sweep, as the pure rule can state it: the pool IS who may be seated (the
    caller's query decides it), so over many seeds nothing outside it is ever drawn."""
    planted = c("b-99", "Plant", 400)
    sampled = 0
    for seed in range(60):
        try:
            r = pick(POOL, rng=random.Random(seed), count=4)
        except RosterUnavailable:
            continue
        sampled += 1
        assert planted.base_id not in r.base_ids
    assert sampled >= 20, f"only {sampled} of 60 seeds produced a roster; the sweep proves nothing"
    # ...and the control: in the pool, the plant is reachable.
    reachable = pick([*POOL[:4], c("b-99", "Plant", 320)], rng=random.Random(5), count=5)
    assert "b-99" in reachable.base_ids


def test_an_empty_pool_is_refused():
    with pytest.raises(RosterUnavailable):
        pick([], rng=random.Random(1), count=3)
    with pytest.raises(RosterUnavailable):
        by_names([], ["Gravel", "Slate", "Quartz"])


@pytest.mark.parametrize("over", [
    {"bands": ()},
    {"bands": (20, 10)},
    {"bands": (10, 10)},
    {"bands": (0, 10)},
    {"bands": (10.0, 20)},
    {"fewest": 1},
    {"fewest": 5, "most": 4},
    {"fewest": True},
    {"rng": 7},
    {"count": "3"},
])
def test_pick_refuses_bad_arguments(over):
    args = {"count": 3, "rng": random.Random(1), "bands": BANDS, "fewest": FEWEST, "most": MOST}
    args.update(over)
    with pytest.raises(ValueError):
        matchmaking.pick(POOL, **args)


def test_pick_states_every_argument():
    with pytest.raises(TypeError):
        matchmaking.pick(POOL, count=3, rng=random.Random(1), bands=BANDS)  # type: ignore[call-arg]


def test_a_pool_holding_one_base_twice_is_refused():
    with pytest.raises(ValueError, match="b-01"):
        pick([*POOL, c("b-01", "Again", 300)], rng=random.Random(1), count=3)


@pytest.mark.parametrize("over", [
    {"base_id": ""}, {"name": " "}, {"total_cost": None}, {"total_cost": True},
    {"total_cost": 300.0}, {"total_cost": -1},
])
def test_a_candidate_refuses_a_value_of_the_wrong_kind(over):
    args = {"base_id": "b-1", "name": "Gravel", "total_cost": 300}
    args.update(over)
    with pytest.raises(ValueError):
        Candidate(**args)


# ------------------------------------------------------------------ by name
def test_a_name_given_twice_is_refused_naming_it():
    """A fighter does not fight themselves; ``pick`` never seats one base twice and neither does a
    named roster. Compared as the match is, regardless of case."""
    with pytest.raises(RosterUnavailable, match="Gravel"):
        by_names(POOL, ["Gravel", "Slate", "Gravel"])
    with pytest.raises(RosterUnavailable, match="twice"):
        by_names(POOL, ["Gravel", "Slate", "GRAVEL"])


def test_named_fighters_are_seated_in_the_order_named():
    r = by_names(POOL, ["Quartz", "Gravel", "Onyx"])
    assert r.base_ids == ("b-03", "b-01", "b-12")
    assert r.names == ("Quartz", "Gravel", "Onyx")
    assert r.costs == (320, 300, 640)
    assert r.anchor_cost == 320


def test_the_named_band_is_the_spread_around_the_first():
    """band = round(100 * largest distance from the first's cost / the first's cost)."""
    r = by_names(POOL, ["Quartz", "Gravel", "Onyx"])
    assert r.band_pct == round(100 * (640 - 320) / 320)


def test_a_zero_cost_anchor_has_a_zero_band():
    pool = [c("z", "Nobody", 0), *POOL]
    assert by_names(pool, ["Nobody", "Gravel", "Slate"]).band_pct == 0


def test_a_name_matches_regardless_of_case():
    """The old match was a SQL ILIKE: case-insensitive."""
    assert by_names(POOL, ["quartz", "GRAVEL", "OnYx"]).base_ids == ("b-03", "b-01", "b-12")


def test_a_name_with_no_candidate_is_refused_naming_it():
    """Ported from ``test_a_villain_in_another_tenant_cannot_be_named``: a name outside the pool
    (another org's, or nobody's) is refused by name."""
    with pytest.raises(RosterUnavailable, match="Plant"):
        by_names(POOL, ["Gravel", "Slate", "Plant"])


def test_a_name_matching_two_candidates_is_ambiguous():
    pool = [*POOL, c("b-13", "gravel", 305)]
    with pytest.raises(RosterUnavailable, match="ambiguous"):
        by_names(pool, ["Gravel", "Slate", "Quartz"])


def test_a_name_is_matched_whole_not_as_a_pattern():
    with pytest.raises(RosterUnavailable):
        by_names(POOL, ["Grav%", "Slate", "Quartz"])


def test_a_named_roster_outside_the_stated_range_is_refused():
    with pytest.raises(ValueError):
        by_names(POOL, ["Gravel", "Slate"])
    with pytest.raises(ValueError):
        by_names(POOL, [p.name for p in POOL[:11]])


def test_names_must_be_a_list_of_names():
    with pytest.raises(ValueError):
        by_names(POOL, "Gravel")
