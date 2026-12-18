"""The campaign bible's house rules as typed values (plan 2b-3, R15).

The one stored bible named seven rules in a free JSON object: a build total, a cap on Active Points
per power, a cap on a Multipower's pool, whether a Variable Power Pool is allowed, and prohibited
powers, Advantages and Limitations. Each is a typed field here; the service stores the numbers and
the flag as columns and the prohibitions as a child table, its CHECK generated from
``ProhibitedKind`` (every stored vocabulary is an Enum in this package).

A None rule is one the bible does not state, not a default: the rule is absent, and
``sentences`` says nothing about it. ``HouseRules(None, None, None, None, frozenset())`` is a
bible with no house rules.

WHAT A PROHIBITION IS FOR. The bible states what the campaign rules out; it does not hold a build
to it. Holding a build to it is the build engine's: kirby-cost's ``CampaignRules.remove`` takes an
XMLID out of a campaign, its builder refuses to buy one, and ``judge`` reports one a build holds
as REMOVED_FROM_CAMPAIGN. Carrying the bible's prohibitions into those rules is not wired here;
that comes in a later plan. This package does not import kirby-cost
(``tests/test_independence.py``), and every stored vocabulary is one of this package's Enums, so
``ProhibitedKind`` and ``Prohibition`` are stated here.

A VARIABLE POWER POOL IS STATED ONCE. ``vpp_allowed`` is the only way to say whether a VPP may be
bought: a POWER prohibition of ``VPP`` is refused whatever ``vpp_allowed`` is, so the rules can
never say both "allowed" and "prohibited".

PURE: no rows, no I/O.
"""
from __future__ import annotations

from dataclasses import dataclass, fields
from enum import Enum
from typing import Any


class ProhibitedKind(Enum):
    """What a prohibited XMLID names: a power, or a modifier of one kind."""

    POWER = "power"
    ADVANTAGE = "advantage"
    LIMITATION = "limitation"


#: The fixed order prohibitions are written and spoken in: kind, then XMLID.
_KIND_ORDER = {k: i for i, k in enumerate(ProhibitedKind)}

#: How ``sentences`` names each kind's list.
_KIND_WORDS = {
    ProhibitedKind.POWER: "powers",
    ProhibitedKind.ADVANTAGE: "Advantages",
    ProhibitedKind.LIMITATION: "Limitations",
}


@dataclass(frozen=True)
class Prohibition:
    """One thing a campaign rules out: ``kind`` and a Hero Designer XMLID, never a display name.

    The XMLID is upper-cased, as Hero Designer writes it; a blank one, or one holding a space (a
    display name), is refused by name."""

    kind: ProhibitedKind
    xmlid: str

    def __post_init__(self) -> None:
        if not isinstance(self.kind, ProhibitedKind):
            raise ValueError(  # noqa: TRY004
                f"Prohibition: kind {self.kind!r} is not a ProhibitedKind")
        if not isinstance(self.xmlid, str) or not self.xmlid.strip():
            raise ValueError(f"Prohibition: a prohibition names an XMLID, not {self.xmlid!r}")
        if any(c.isspace() for c in self.xmlid):
            raise ValueError(
                f"Prohibition: {self.xmlid!r} is a display name; a prohibition names a Hero "
                f"Designer XMLID (e.g. 'ARMORPIERCING')")
        object.__setattr__(self, "xmlid", self.xmlid.upper())

    @property
    def sort_key(self) -> tuple[int, str]:
        return _KIND_ORDER[self.kind], self.xmlid


#: The XMLID of a Variable Power Pool, which only ``HouseRules.vpp_allowed`` speaks for.
_VPP = "VPP"

_NUMBERS = ("build_total", "max_active_points_per_power", "max_multipower_pool")


@dataclass(frozen=True)
class HouseRules:
    """The bible's mechanical rules. Every field is stated; None is a rule the bible does not
    state. The numbers are whole numbers of 0 or more (a bool is refused); ``prohibitions`` is a
    frozenset of ``Prohibition`` (empty: none)."""

    build_total: int | None
    max_active_points_per_power: int | None
    max_multipower_pool: int | None
    vpp_allowed: bool | None
    prohibitions: frozenset[Prohibition]

    def __post_init__(self) -> None:
        for name in _NUMBERS:
            v = getattr(self, name)
            if v is not None and (isinstance(v, bool) or not isinstance(v, int) or v < 0):
                raise ValueError(
                    f"HouseRules: {name} must be a whole number of 0 or more, or None, not {v!r}")
        if self.vpp_allowed is not None and not isinstance(self.vpp_allowed, bool):
            raise ValueError(
                f"HouseRules: vpp_allowed must be True, False or None, not {self.vpp_allowed!r}")
        if not isinstance(self.prohibitions, frozenset) or not all(
                isinstance(p, Prohibition) for p in self.prohibitions):
            raise ValueError(
                f"HouseRules: prohibitions must be a frozenset of Prohibition, "
                f"not {self.prohibitions!r}")
        if Prohibition(ProhibitedKind.POWER, _VPP) in self.prohibitions:
            raise ValueError(
                "HouseRules: a Variable Power Pool is stated by vpp_allowed, not by prohibiting "
                "the power VPP")

    def _ordered(self) -> list[Prohibition]:
        return sorted(self.prohibitions, key=lambda p: p.sort_key)

    def sentences(self) -> tuple[str, ...]:
        """The rules as plain sentences, for anyone writing to them (a GM or a generation seat),
        in a fixed order: the build total, the Active Points cap, the Multipower cap, Variable
        Power Pools, then the prohibited powers, Advantages and Limitations (each list sorted).
        An unstated rule writes nothing."""
        out: list[str] = []
        if self.build_total is not None:
            out.append(f"Characters are built on {self.build_total} points.")
        if self.max_active_points_per_power is not None:
            out.append(f"No power may exceed {self.max_active_points_per_power} Active Points.")
        if self.max_multipower_pool is not None:
            out.append(f"A Multipower's pool may not exceed {self.max_multipower_pool} points.")
        if self.vpp_allowed is not None:
            out.append("Variable Power Pools are allowed." if self.vpp_allowed
                       else "Variable Power Pools are not allowed.")
        for kind in ProhibitedKind:
            ids = [p.xmlid for p in self._ordered() if p.kind is kind]
            if ids:
                out.append(f"Prohibited {_KIND_WORDS[kind]} (Hero Designer XMLIDs): "
                           f"{', '.join(ids)}.")
        return tuple(out)

    def to_wire(self) -> dict[str, Any]:
        """A JSON object with every field; prohibitions as ``{kind, xmlid}`` in a fixed order."""
        wire: dict[str, Any] = {name: getattr(self, name) for name in _NUMBERS}
        wire["vpp_allowed"] = self.vpp_allowed
        wire["prohibitions"] = [{"kind": p.kind.value, "xmlid": p.xmlid} for p in self._ordered()]
        return wire

    @classmethod
    def from_wire(cls, wire: dict[str, Any]) -> HouseRules:
        """Read ``to_wire``'s object exactly: a missing or extra key, a wrongly typed value, an
        unknown kind and a prohibition named twice all raise ValueError naming it."""
        if not isinstance(wire, dict):
            raise ValueError(f"HouseRules: the wire is an object, not {type(wire).__name__}")  # noqa: TRY004
        names = [f.name for f in fields(cls)]
        missing = [n for n in names if n not in wire]
        extra = [k for k in wire if k not in names]
        if missing or extra:
            raise ValueError(f"HouseRules: missing {missing}, unexpected {extra}")
        raw = wire["prohibitions"]
        if not isinstance(raw, list):
            raise ValueError(f"HouseRules: prohibitions must be a list, not {raw!r}")  # noqa: TRY004
        found: list[Prohibition] = []
        for item in raw:
            if not isinstance(item, dict) or set(item) != {"kind", "xmlid"}:
                raise ValueError(
                    f"HouseRules: a prohibition is an object of kind and xmlid, not {item!r}")
            try:
                found.append(Prohibition(ProhibitedKind(item["kind"]), item["xmlid"]))
            except ValueError as e:
                raise ValueError(f"HouseRules: prohibition {item!r}: {e}") from None
        prohibitions = frozenset(found)
        if len(prohibitions) != len(found):
            raise ValueError("HouseRules: a prohibition is named twice")
        return cls(wire["build_total"], wire["max_active_points_per_power"],
                   wire["max_multipower_pool"], wire["vpp_allowed"], prohibitions)


def binds(*, is_npc: bool) -> bool:
    """Whom the house rules bind (plan 2b-4, Q3): a player character, not a GM's NPC. House
    rules are table limits on players."""
    if not isinstance(is_npc, bool):
        raise ValueError(f"binds: is_npc {is_npc!r} is not a bool")  # noqa: TRY004
    return not is_npc
