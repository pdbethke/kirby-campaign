"""Scheduled history: a recorded timeline that runs until the players touch it.

A ``ScheduledEvent`` is something that happened in the recorded history (a
real one, or one the GM wrote), held with the conditions it depends on and the
changes it makes. When its date comes round it is judged against the world as
it now stands: if every condition holds it happens exactly as recorded, with no
dice; if the world has moved on it is dropped, with the reasons; if the GM has
staged it at the table, or it depends on an event that is waiting, it waits.

Nothing here applies a change or mints an id. The caller applies the changes
one event at a time and keeps the statuses (spec: kirby
``docs/superpowers/specs/2026-11-21-scheduled-history-design.md``).
"""
from __future__ import annotations

from dataclasses import dataclass

from kirby_campaign._checks import require_choice, require_text
from kirby_campaign.organisation import RELATION_KINDS, EntityRef
from kirby_campaign.polity import TENURE_HOW
from kirby_campaign.world_date import WorldDate

CONDITION_KINDS = ("alive", "dead", "member", "not_member", "holds_rank", "heads",
                   "holds_office", "happened")
_CONDITION_FIELDS = ("person_id", "organisation_id", "rank", "office_id", "scheduled_event_id")
#: The fields each condition kind needs; every other field must be None.
_CONDITION_NEEDS = {
    "alive": ("person_id",),
    "dead": ("person_id",),
    "member": ("person_id", "organisation_id"),
    "not_member": ("person_id", "organisation_id"),
    "holds_rank": ("person_id", "organisation_id", "rank"),
    "heads": ("person_id", "organisation_id"),
    "holds_office": ("person_id", "office_id"),
    "happened": ("scheduled_event_id",),
}

SCHEDULE_ORIGINS = ("historical", "gm")
SCHEDULE_STATUSES = ("pending", "waiting_on_session", "happened", "dropped")


@dataclass(frozen=True, kw_only=True)
class Condition:
    kind: str
    person_id: str | None
    organisation_id: str | None
    rank: str | None
    office_id: str | None
    scheduled_event_id: str | None

    def __post_init__(self) -> None:
        require_choice("condition", "kind", self.kind, CONDITION_KINDS)
        needs = _CONDITION_NEEDS[self.kind]
        for field in _CONDITION_FIELDS:
            value = getattr(self, field)
            if field in needs:
                if not isinstance(value, str) or not value.strip():
                    raise ValueError(f"a {self.kind} condition needs {field.removesuffix('_id')}")
            elif value is not None:
                raise ValueError(f"a {self.kind} condition takes no {field}")


# ── effects: one record per kind ───────────────────────────────────────────

@dataclass(frozen=True, kw_only=True)
class Hit:
    """A killing or a failed attempt, as recorded. History names who did it."""

    attacker_org_id: str
    attackers: tuple[str, ...]
    target_id: str
    #: The target's organisation; None for an outsider.
    target_org_id: str | None
    target_killed: bool
    #: Everyone else who died, on either side.
    other_casualties: tuple[str, ...]
    #: Defenders who lived and saw who came for them.
    survivors_who_saw: tuple[str, ...]
    leaked: bool
    #: The id of the grudge this hit leaves, if it leaves one.
    grudge_relation_id: str

    def __post_init__(self) -> None:
        require_text("hit effect", attacker_org_id=self.attacker_org_id,
                     target_id=self.target_id, grudge_relation_id=self.grudge_relation_id)
        if not self.attackers:
            raise ValueError(f"hit effect on {self.target_id!r}: attackers is empty; "
                             "history names who did it")


@dataclass(frozen=True, kw_only=True)
class Death:
    """A death that is not a hit: illness, execution, suicide."""

    person_id: str

    def __post_init__(self) -> None:
        require_text("death effect", person_id=self.person_id)


@dataclass(frozen=True, kw_only=True)
class Join:
    person_id: str
    organisation_id: str
    rank: str
    membership_id: str

    def __post_init__(self) -> None:
        require_text("join effect", person_id=self.person_id,
                     organisation_id=self.organisation_id, rank=self.rank,
                     membership_id=self.membership_id)


@dataclass(frozen=True, kw_only=True)
class Leave:
    person_id: str
    organisation_id: str

    def __post_init__(self) -> None:
        require_text("leave effect", person_id=self.person_id,
                     organisation_id=self.organisation_id)


@dataclass(frozen=True, kw_only=True)
class RankChange:
    person_id: str
    organisation_id: str
    rank: str
    #: The new membership at the new rank; the old one is closed.
    membership_id: str

    def __post_init__(self) -> None:
        require_text("rank effect", person_id=self.person_id,
                     organisation_id=self.organisation_id, rank=self.rank,
                     membership_id=self.membership_id)


@dataclass(frozen=True, kw_only=True)
class TakeOffice:
    person_id: str
    office_id: str
    tenure_id: str
    how: str

    def __post_init__(self) -> None:
        require_text("take-office effect", person_id=self.person_id,
                     office_id=self.office_id, tenure_id=self.tenure_id)
        require_choice("take-office effect", "how", self.how, TENURE_HOW)


@dataclass(frozen=True, kw_only=True)
class LeaveOffice:
    person_id: str
    office_id: str

    def __post_init__(self) -> None:
        require_text("leave-office effect", person_id=self.person_id, office_id=self.office_id)


@dataclass(frozen=True, kw_only=True)
class NewRelation:
    relation_id: str
    kind: str
    a: EntityRef
    b: EntityRef

    def __post_init__(self) -> None:
        require_text("relation effect", relation_id=self.relation_id)
        require_choice("relation effect", "kind", self.kind, RELATION_KINDS)


@dataclass(frozen=True, kw_only=True)
class EndRelation:
    relation_id: str

    def __post_init__(self) -> None:
        require_text("end-relation effect", relation_id=self.relation_id)


@dataclass(frozen=True, kw_only=True)
class SetHead:
    organisation_id: str
    head_id: str
    heir_id: str | None

    def __post_init__(self) -> None:
        require_text("set-head effect", organisation_id=self.organisation_id,
                     head_id=self.head_id)
        if self.heir_id is not None:
            require_text("set-head effect", heir_id=self.heir_id)


Effect = (Hit | Death | Join | Leave | RankChange | TakeOffice | LeaveOffice | NewRelation
          | EndRelation | SetHead)
_EFFECT_TYPES = (Hit, Death, Join, Leave, RankChange, TakeOffice, LeaveOffice, NewRelation,
                 EndRelation, SetHead)


@dataclass(frozen=True, kw_only=True)
class ScheduledEvent:
    id: str
    world_id: str
    #: When it happened in the recorded history.
    date: WorldDate
    #: Order among the same day's events: one killing can break the next.
    ordinal: int
    #: Free text, like ``WorldEvent.kind`` ("hit", "informant", "indicted").
    kind: str
    #: May be empty: "this happens regardless".
    conditions: tuple[Condition, ...]
    effects: tuple[Effect, ...]
    truth: str
    public_account: str | None
    actors: tuple[str, ...]
    places: tuple[str, ...]
    groups: tuple[EntityRef, ...]
    #: Where this fact comes from. Required for a historical event.
    citations: tuple[str, ...]
    origin: str
    #: A campaign id: the GM is staging this event in that campaign's session.
    at_table: str | None
    status: str

    def __post_init__(self) -> None:
        owner = f"scheduled event {self.id!r}"
        require_text(owner, id=self.id, world_id=self.world_id, kind=self.kind,
                     truth=self.truth)
        require_choice(owner, "origin", self.origin, SCHEDULE_ORIGINS)
        require_choice(owner, "status", self.status, SCHEDULE_STATUSES)
        if not isinstance(self.ordinal, int) or isinstance(self.ordinal, bool) or self.ordinal < 0:
            raise ValueError(f"{owner}: ordinal must be a whole number >= 0, got {self.ordinal!r}")
        if self.at_table is not None:
            require_text(owner, at_table=self.at_table)
        if self.origin == "historical" and not any(c.strip() for c in self.citations):
            raise ValueError(f"historical {owner} needs a citation")
        for effect in self.effects:
            if not isinstance(effect, _EFFECT_TYPES):
                raise TypeError(f"{owner}: {effect!r} is not an effect")
