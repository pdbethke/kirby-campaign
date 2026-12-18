"""The bible's house rules as typed values (plan 2b-3, R15).

Seven rules were named by the one stored bible: a build total, a cap on Active Points per power, a
cap on a Multipower's pool, whether a Variable Power Pool is allowed, and prohibited powers,
Advantages and Limitations. Each is a typed field here; the service stores them as columns and a
child table (Task 4). The values in these tests are synthetic.
"""
from __future__ import annotations

import json

import pytest

from kirby_campaign.bible import HouseRules, ProhibitedKind, Prohibition, binds


def P(kind, xmlid):
    return Prohibition(kind, xmlid)


FULL = HouseRules(
    build_total=400,
    max_active_points_per_power=60,
    max_multipower_pool=75,
    vpp_allowed=False,
    prohibitions=frozenset({
        P(ProhibitedKind.POWER, "TELEPATHY"),
        P(ProhibitedKind.POWER, "EGOATTACK"),
        P(ProhibitedKind.ADVANTAGE, "ARMORPIERCING"),
        P(ProhibitedKind.LIMITATION, "OIHID"),
    }),
)
NONE = HouseRules(None, None, None, None, frozenset())


# -- Prohibition: what the campaign rules out --------------------------------------------------

def test_prohibited_kind_values():
    """The stored vocabulary; the service's CHECK is generated from it."""
    assert [k.value for k in ProhibitedKind] == ["power", "advantage", "limitation"]


def test_a_prohibition_is_an_upper_case_xmlid():
    p = Prohibition(ProhibitedKind.POWER, "telepathy")
    assert (p.kind, p.xmlid) == (ProhibitedKind.POWER, "TELEPATHY")
    with pytest.raises(AttributeError):
        p.xmlid = "X"  # type: ignore[misc]


@pytest.mark.parametrize("xmlid", ["", "  ", "Armor Piercing", "AOE ", None, 3])
def test_a_blank_or_a_display_name_is_refused_by_name(xmlid):
    with pytest.raises(ValueError, match="XMLID"):
        Prohibition(ProhibitedKind.ADVANTAGE, xmlid)


@pytest.mark.parametrize("kind", ["power", None])
def test_the_kind_is_a_prohibited_kind(kind):
    with pytest.raises(ValueError, match="ProhibitedKind"):
        Prohibition(kind, "TELEPATHY")


# -- HouseRules ----------------------------------------------------------------------------------

def test_every_field_is_stated():
    with pytest.raises(TypeError):
        HouseRules(400, 60, 75, False)  # type: ignore[call-arg]


def test_house_rules_are_frozen():
    with pytest.raises(AttributeError):
        FULL.build_total = 1  # type: ignore[misc]


@pytest.mark.parametrize("field", ["build_total", "max_active_points_per_power",
                                   "max_multipower_pool"])
@pytest.mark.parametrize("bad", [True, False, -1, 1.5, "60"])
def test_a_number_is_a_whole_number_of_zero_or_more_never_a_bool(field, bad):
    values = {"build_total": None, "max_active_points_per_power": None,
              "max_multipower_pool": None, "vpp_allowed": None, "prohibitions": frozenset()}
    values[field] = bad
    with pytest.raises(ValueError, match=field):
        HouseRules(**values)


def test_zero_is_a_number():
    assert HouseRules(0, 0, 0, None, frozenset()).max_multipower_pool == 0


@pytest.mark.parametrize("bad", [1, 0, "no"])
def test_vpp_allowed_is_a_bool_or_none(bad):
    with pytest.raises(ValueError, match="vpp_allowed"):
        HouseRules(None, None, None, bad, frozenset())


@pytest.mark.parametrize("bad", [set(), [], (), frozenset({"TELEPATHY"})])
def test_prohibitions_are_a_frozenset_of_prohibition(bad):
    with pytest.raises(ValueError, match="prohibitions"):
        HouseRules(None, None, None, None, bad)


# -- the wire --------------------------------------------------------------------------------------

@pytest.mark.parametrize("rules", [FULL, NONE, HouseRules(0, None, None, True, frozenset())],
                         ids=["full", "none", "partial"])
def test_round_trip(rules):
    wire = rules.to_wire()
    assert json.loads(json.dumps(wire)) == wire
    assert HouseRules.from_wire(wire) == rules


def test_the_wire_is_exact_and_sorted():
    assert FULL.to_wire() == {
        "build_total": 400,
        "max_active_points_per_power": 60,
        "max_multipower_pool": 75,
        "vpp_allowed": False,
        "prohibitions": [
            {"kind": "power", "xmlid": "EGOATTACK"},
            {"kind": "power", "xmlid": "TELEPATHY"},
            {"kind": "advantage", "xmlid": "ARMORPIERCING"},
            {"kind": "limitation", "xmlid": "OIHID"},
        ],
    }


def _wire(**over):
    wire = NONE.to_wire()
    wire.update(over)
    return wire


def test_from_wire_refuses_a_bool_as_a_number():
    with pytest.raises(ValueError, match="build_total"):
        HouseRules.from_wire(_wire(build_total=True))


def test_from_wire_refuses_a_missing_or_an_extra_key():
    wire = _wire()
    del wire["vpp_allowed"]
    with pytest.raises(ValueError, match="vpp_allowed"):
        HouseRules.from_wire(wire)
    with pytest.raises(ValueError, match="prohibited_powers"):
        HouseRules.from_wire(_wire(prohibited_powers=["TELEPATHY"]))


@pytest.mark.parametrize("bad", [
    "TELEPATHY",
    [{"kind": "power"}],
    [{"kind": "power", "xmlid": "TELEPATHY", "name": "Telepathy"}],
    [{"kind": "mental", "xmlid": "TELEPATHY"}],
    ["TELEPATHY"],
    [{"kind": "power", "xmlid": "TELEPATHY"}, {"kind": "power", "xmlid": "telepathy"}],
], ids=repr)
def test_from_wire_refuses_a_malformed_or_duplicate_prohibition(bad):
    with pytest.raises(ValueError, match="prohibition"):
        HouseRules.from_wire(_wire(prohibitions=bad))


def test_from_wire_refuses_a_non_object():
    with pytest.raises(ValueError, match="object"):
        HouseRules.from_wire([])  # type: ignore[arg-type]


# -- sentences -------------------------------------------------------------------------------------

def test_sentences_are_stable_and_in_a_fixed_order():
    assert FULL.sentences() == (
        "Characters are built on 400 points.",
        "No power may exceed 60 Active Points.",
        "A Multipower's pool may not exceed 75 points.",
        "Variable Power Pools are not allowed.",
        "Prohibited powers (Hero Designer XMLIDs): EGOATTACK, TELEPATHY.",
        "Prohibited Advantages (Hero Designer XMLIDs): ARMORPIERCING.",
        "Prohibited Limitations (Hero Designer XMLIDs): OIHID.",
    )


def test_an_unstated_rule_writes_no_sentence():
    assert NONE.sentences() == ()
    assert HouseRules(None, None, None, True, frozenset()).sentences() == (
        "Variable Power Pools are allowed.",)


# -- a Variable Power Pool is stated once, by vpp_allowed ----------------------------------------

@pytest.mark.parametrize("vpp_allowed", [True, False, None])
@pytest.mark.parametrize("xmlid", ["VPP", "vpp"])
def test_a_power_prohibition_of_vpp_is_refused_naming_vpp_allowed(vpp_allowed, xmlid):
    """``vpp_allowed`` is the only way to state it: a POWER prohibition of VPP would let the
    rules say both "allowed" and "prohibited"."""
    with pytest.raises(ValueError, match="vpp_allowed"):
        HouseRules(None, None, None, vpp_allowed,
                   frozenset({P(ProhibitedKind.POWER, xmlid)}))


@pytest.mark.parametrize("vpp_allowed", [True, False, None])
def test_from_wire_refuses_a_power_prohibition_of_vpp(vpp_allowed):
    wire = _wire(vpp_allowed=vpp_allowed, prohibitions=[{"kind": "power", "xmlid": "VPP"}])
    with pytest.raises(ValueError, match="vpp_allowed"):
        HouseRules.from_wire(wire)


@pytest.mark.parametrize("kind", [ProhibitedKind.ADVANTAGE, ProhibitedKind.LIMITATION])
def test_only_the_power_kind_is_vpp_allowed_s(kind):
    """A modifier is never named VPP; the rule is about the power kind, and only that is refused."""
    assert HouseRules(None, None, None, True, frozenset({P(kind, "VPP")})).vpp_allowed is True


def test_house_rules_bind_a_player_character_and_not_an_npc():
    assert binds(is_npc=False) is True
    assert binds(is_npc=True) is False


def test_binds_refuses_a_non_bool():
    with pytest.raises(ValueError, match="binds"):
        binds(is_npc=None)
