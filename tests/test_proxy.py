"""A player's AI proxy: what valid guidelines are, who sets/reads them, who may switch a fighter
onto proxy (player-AI-proxy spec, Task 1)."""
from __future__ import annotations

import itertools
from uuid import uuid4

import pytest

from kirby_campaign import fights
from kirby_campaign.proxy import (
    FROM_BUILD,
    MAX_LINE_LENGTH,
    MAX_LINES,
    BreakOff,
    Guidelines,
    GuidelinesRefusal,
    LethalForce,
    ProxySwitchRefusal,
    guidelines_refusal,
    may_read_guidelines,
    may_set_guidelines,
    proxy_switch_refusal,
)
from kirby_campaign.seating import Controller

STYLES = frozenset({"brick", "skirmisher"})


def make(**over):
    base = {"style": "brick", "break_off": BreakOff.HURT, "protect_instance_id": None,
            "lethal": LethalForce.FREELY, "lines": ("Stay out of melee",)}
    base.update(over)
    return Guidelines(**base)


def test_guidelines_refuse_thirteen_lines():
    with pytest.raises(ValueError, match="lines"):
        make(lines=tuple(f"line {i}" for i in range(MAX_LINES + 1)))


def test_guidelines_refuse_201_char_line():
    with pytest.raises(ValueError, match="lines"):
        make(lines=("x" * (MAX_LINE_LENGTH + 1),))


def test_guidelines_refuse_blank_line():
    for blank in ("", "   "):
        with pytest.raises(ValueError, match="lines"):
            make(lines=("ok", blank))


def test_guidelines_accept_12_lines_of_200():
    g = make(lines=tuple("x" * 200 for _ in range(12)))
    assert len(g.lines) == 12


def test_guidelines_refuse_wrong_types():
    with pytest.raises(ValueError, match="break_off"):
        make(break_off="hurt")
    with pytest.raises(ValueError, match="lethal"):
        make(lethal="freely")
    with pytest.raises(ValueError, match="protect_instance_id"):
        make(protect_instance_id="not-a-uuid")
    with pytest.raises(ValueError, match="lines"):
        make(lines=["a list"])
    with pytest.raises(ValueError, match="style"):
        make(style="")


def test_protect_self_refused():
    me = uuid4()
    g = make(protect_instance_id=me)
    assert guidelines_refusal(g, own_instance_id=me, campaign_instance_ids=frozenset({me}),
                              active_instance_ids=frozenset({me}),
                              known_styles=STYLES) is GuidelinesRefusal.PROTECT_SELF


def test_protectee_must_be_active_instance_of_campaign():
    me, ally = uuid4(), uuid4()
    g = make(protect_instance_id=ally)
    kw = {"own_instance_id": me, "known_styles": STYLES}
    assert guidelines_refusal(g, campaign_instance_ids=frozenset({me}),
                              active_instance_ids=frozenset({me}),
                              **kw) is GuidelinesRefusal.PROTECT_NOT_IN_CAMPAIGN
    assert guidelines_refusal(g, campaign_instance_ids=frozenset({me, ally}),
                              active_instance_ids=frozenset({me}),
                              **kw) is GuidelinesRefusal.PROTECT_NOT_ACTIVE
    assert guidelines_refusal(g, campaign_instance_ids=frozenset({me, ally}),
                              active_instance_ids=frozenset({me, ally}), **kw) is None


def test_protect_nobody_is_accepted():
    me = uuid4()
    assert guidelines_refusal(make(), own_instance_id=me, campaign_instance_ids=frozenset(),
                              active_instance_ids=frozenset(), known_styles=STYLES) is None


def test_unknown_style_refused():
    me = uuid4()
    assert guidelines_refusal(make(style="nonesuch"), own_instance_id=me,
                              campaign_instance_ids=frozenset(), active_instance_ids=frozenset(),
                              known_styles=STYLES) is GuidelinesRefusal.UNKNOWN_STYLE


def test_from_build_is_a_style_value():
    me = uuid4()
    assert FROM_BUILD == "from_build"
    assert guidelines_refusal(make(style=FROM_BUILD), own_instance_id=me,
                              campaign_instance_ids=frozenset(), active_instance_ids=frozenset(),
                              known_styles=STYLES) is None


@pytest.mark.parametrize(("is_gm", "is_operator", "actor", "player"), [
    *list(itertools.product((True, False), (True, False), ("alice",), ("alice", "bob", None))),
    (False, False, "bob", "alice"),
])
def test_may_read_guidelines_matches_may_read_orders(is_gm, is_operator, actor, player):
    kw = {"is_gm": is_gm, "is_operator": is_operator, "actor_sub": actor, "player_sub": player}
    expected = fights.may_read_orders(**kw)
    assert may_read_guidelines(**kw) is expected
    assert may_set_guidelines(**kw) is expected


def test_the_named_cases_of_who_reads():
    assert may_read_guidelines(is_gm=True, is_operator=False, actor_sub="g", player_sub=None)
    assert may_read_guidelines(is_gm=False, is_operator=True, actor_sub="o", player_sub="p")
    assert may_read_guidelines(is_gm=False, is_operator=False, actor_sub="p", player_sub="p")
    assert not may_read_guidelines(is_gm=False, is_operator=False, actor_sub="q", player_sub="p")
    assert not may_read_guidelines(is_gm=False, is_operator=False, actor_sub="p", player_sub=None)


def test_switch_refusals_in_order():
    S = ProxySwitchRefusal
    # no pinned seat: off, even for a fighter no player plays and with no guidelines
    assert proxy_switch_refusal(proxy_seat=None, controller=Controller.GM,
                                has_guidelines=False) is S.PROXIES_OFF
    assert proxy_switch_refusal(proxy_seat="s", controller=Controller.GM,
                                has_guidelines=False) is S.NOT_A_PLAYER_FIGHTER
    assert proxy_switch_refusal(proxy_seat="s", controller=Controller.PLAYER,
                                has_guidelines=False) is S.NO_GUIDELINES
    assert proxy_switch_refusal(proxy_seat="s", controller=Controller.PLAYER,
                                has_guidelines=True) is None


def test_switch_refuses_blank_seat_and_bad_types():
    with pytest.raises(ValueError, match="proxy_seat"):
        proxy_switch_refusal(proxy_seat="  ", controller=Controller.PLAYER, has_guidelines=True)
    with pytest.raises(ValueError, match="controller"):
        proxy_switch_refusal(proxy_seat="s", controller="player", has_guidelines=True)
    with pytest.raises(ValueError, match="has_guidelines"):
        proxy_switch_refusal(proxy_seat="s", controller=Controller.PLAYER, has_guidelines=1)
