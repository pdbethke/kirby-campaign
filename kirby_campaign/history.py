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
from kirby_campaign.world_state import WorldState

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


# ── due and judge ──────────────────────────────────────────────────────────

HISTORY_OUTCOMES = ("happens", "dropped", "waiting_on_session")
_OPEN = ("pending", "waiting_on_session")


@dataclass(frozen=True, kw_only=True)
class HistoryVerdict:
    event_id: str
    outcome: str
    #: Every failed condition (dropped), or why it waits.
    reasons: tuple[str, ...]
    #: The campaign whose session it waits for, when it was staged there.
    campaign_id: str | None

    def __post_init__(self) -> None:
        require_choice(f"verdict on {self.event_id!r}", "outcome", self.outcome,
                       HISTORY_OUTCOMES)


def due(schedule: tuple[ScheduledEvent, ...], *,
        through: WorldDate) -> tuple[ScheduledEvent, ...]:
    """The unsettled events dated on or before ``through``, in the order they
    must be judged: by date, then ordinal."""
    seen: dict[tuple[WorldDate, int], str] = {}
    for e in schedule:
        key = (e.date, e.ordinal)
        if key in seen:
            raise ValueError(
                f"scheduled events {seen[key]!r} and {e.id!r} share {e.date} ordinal "
                f"{e.ordinal}; same-day events need distinct ordinals"
            )
        seen[key] = e.id
    found = [e for e in schedule if e.status in _OPEN and e.date <= through]
    return tuple(sorted(found, key=lambda e: (e.date, e.ordinal)))


class _Judge:
    """One event's judgement: breaks raise, failures collect as reasons."""

    def __init__(self, event: ScheduledEvent, state: WorldState,
                 schedule: tuple[ScheduledEvent, ...]) -> None:
        self.event, self.state, self.schedule = event, state, schedule
        self.reasons: list[str] = []
        self.waits: list[str] = []

    # ── lookups that raise on bad data ──
    def org(self, org_id: str):
        try:
            return self.state.organisation(org_id)
        except KeyError:
            raise ValueError(f"scheduled event {self.event.id!r} names no organisation "
                             f"{org_id!r} the world has") from None

    def rank(self, org_id: str, rank: str) -> None:
        org = self.org(org_id)
        if rank not in {r.name for r in org.ranks}:
            raise ValueError(f"scheduled event {self.event.id!r}: rank {rank!r} is not on "
                             f"{org_id!r}'s ladder")

    def office(self, office_id: str) -> None:
        try:
            self.state.office(office_id)
        except KeyError:
            raise ValueError(f"scheduled event {self.event.id!r} names no office "
                             f"{office_id!r} the world has") from None

    def relation(self, relation_id: str):
        for r in self.state.relations:
            if r.id == relation_id:
                return r
        return None

    # ── checks that record a reason ──
    def fail(self, reason: str) -> None:
        if reason not in self.reasons:
            self.reasons.append(reason)

    def present(self, who: str) -> bool:
        if not self.state.has_person(who):
            self.fail(f"{who} is not in the world")
            return False
        return True

    def alive(self, who: str) -> None:
        if self.present(who) and self.state.person(who).died is not None:
            self.fail(f"{who} is dead")

    def member(self, who: str, org_id: str) -> None:
        self.org(org_id)
        if self.present(who) and self.state.rank_of(who, org_id) is None:
            self.fail(f"{who} is not a member of {org_id}")

    def holds(self, who: str, office_id: str) -> bool:
        self.office(office_id)
        return any(p.id == who for p in self.state.holders_of(office_id))

    # ── the listed conditions ──
    def condition(self, c: Condition) -> None:
        who = c.person_id
        if c.kind == "happened":
            self.happened(c.scheduled_event_id)
        elif c.kind == "alive":
            self.alive(who)
        elif c.kind == "dead":
            if self.present(who) and self.state.person(who).died is None:
                self.fail(f"{who} is alive")
        elif c.kind == "member":
            self.member(who, c.organisation_id)
        elif c.kind == "not_member":
            self.org(c.organisation_id)
            if self.present(who) and self.state.rank_of(who, c.organisation_id) is not None:
                self.fail(f"{who} is a member of {c.organisation_id}")
        elif c.kind == "holds_rank":
            self.rank(c.organisation_id, c.rank)
            if self.present(who) and self.state.rank_of(who, c.organisation_id) != c.rank:
                self.fail(f"{who} is not {c.rank} of {c.organisation_id}")
        elif c.kind == "heads":
            org = self.org(c.organisation_id)
            if self.present(who) and org.head_id != who:
                self.fail(f"{who} is not head of {c.organisation_id}")
        elif c.kind == "holds_office":
            self.office(c.office_id)
            if self.present(who) and not self.holds(who, c.office_id):
                self.fail(f"{who} does not hold {c.office_id}")

    def happened(self, ref: str) -> None:
        if ref == self.event.id:
            raise ValueError(f"scheduled event {ref!r} waits on itself")
        other = next((e for e in self.schedule if e.id == ref), None)
        if other is None:
            raise ValueError(f"scheduled event {self.event.id!r} waits on {ref!r}, which is "
                             "not in the schedule")
        if (other.date, other.ordinal) > (self.event.date, self.event.ordinal):
            raise ValueError(f"scheduled event {self.event.id!r} waits on {ref!r}, which is "
                             "dated after it")
        if other.status == "dropped":
            self.fail(f"{ref} did not happen")
        elif other.status in _OPEN:
            self.waits.append(f"waits on {ref}")

    # ── what each effect needs of the world ──
    def effect(self, x: Effect) -> None:
        if isinstance(x, Hit):
            self.org(x.attacker_org_id)
            for who in (x.target_id, *x.attackers, *x.other_casualties, *x.survivors_who_saw):
                self.alive(who)
            for who in x.attackers:
                self.member(who, x.attacker_org_id)
            if x.target_org_id is not None:
                self.member(x.target_id, x.target_org_id)
        elif isinstance(x, Death):
            self.alive(x.person_id)
        elif isinstance(x, Join):
            self.rank(x.organisation_id, x.rank)
            self.alive(x.person_id)
            if self.state.has_person(x.person_id) and self.state.rank_of(
                    x.person_id, x.organisation_id) is not None:
                self.fail(f"{x.person_id} is already a member of {x.organisation_id}")
        elif isinstance(x, (Leave, RankChange)):
            if isinstance(x, RankChange):
                self.rank(x.organisation_id, x.rank)
            self.member(x.person_id, x.organisation_id)
        elif isinstance(x, TakeOffice):
            self.office(x.office_id)
            self.alive(x.person_id)
        elif isinstance(x, LeaveOffice):
            self.office(x.office_id)
            if self.present(x.person_id) and not self.holds(x.person_id, x.office_id):
                self.fail(f"{x.person_id} does not hold {x.office_id}")
        elif isinstance(x, NewRelation):
            if self.relation(x.relation_id) is not None:
                raise ValueError(f"scheduled event {self.event.id!r}: relation "
                                 f"{x.relation_id!r} already exists")
            for ref in (x.a, x.b):
                if ref.kind == "person":
                    self.present(ref.id)
                elif ref.kind == "organisation":
                    self.org(ref.id)
        elif isinstance(x, EndRelation):
            r = self.relation(x.relation_id)
            if r is None:
                raise ValueError(f"scheduled event {self.event.id!r} names no relation "
                                 f"{x.relation_id!r} the world has")
            if r.until is not None:
                self.fail(f"relation {x.relation_id} is already over")
        elif isinstance(x, SetHead):
            for who in (x.head_id, x.heir_id):
                if who is None:
                    continue
                self.alive(who)
                if not self._joins(who, x.organisation_id):
                    self.member(who, x.organisation_id)
            self.org(x.organisation_id)

    def _joins(self, who: str, org_id: str) -> bool:
        return any(isinstance(x, Join) and (x.person_id, x.organisation_id) == (who, org_id)
                   for x in self.event.effects)

    def verdict(self) -> HistoryVerdict:
        e = self.event
        if e.world_id != self.state.world_id:
            raise ValueError(f"scheduled event {e.id!r} belongs to world {e.world_id!r}, "
                             f"not {self.state.world_id!r}")
        for actor in e.actors:
            if not self.state.has_person(actor):
                raise ValueError(f"scheduled event {e.id!r}: actor {actor!r} is not in "
                                 "the world")
        for g in e.groups:
            if g.kind == "organisation":
                self.org(g.id)
        for c in e.conditions:
            self.condition(c)
        for x in e.effects:
            self.effect(x)
        if self.reasons:
            return HistoryVerdict(event_id=e.id, outcome="dropped",
                                  reasons=tuple(self.reasons), campaign_id=None)
        if self.waits:
            return HistoryVerdict(event_id=e.id, outcome="waiting_on_session",
                                  reasons=tuple(self.waits), campaign_id=None)
        if e.at_table is not None:
            return HistoryVerdict(event_id=e.id, outcome="waiting_on_session",
                                  reasons=("staged at the table",), campaign_id=e.at_table)
        return HistoryVerdict(event_id=e.id, outcome="happens", reasons=(), campaign_id=None)


def judge(event: ScheduledEvent, *, state: WorldState,
          schedule: tuple[ScheduledEvent, ...]) -> HistoryVerdict:
    """Whether ``event`` happens as recorded, is dropped (with every reason),
    or waits for a session. Bad data (an unknown organisation, rank, office or
    relation; a ``happened`` naming no earlier event) raises. ``schedule`` holds
    the other events' statuses, which a ``happened`` condition reads."""
    return _Judge(event, state, schedule).verdict()
