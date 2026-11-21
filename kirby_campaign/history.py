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

from dataclasses import dataclass, replace

from kirby_campaign._checks import require_choice, require_text
from kirby_campaign.hits import HitResult, Squad, hit_outcome
from kirby_campaign.membership import Membership
from kirby_campaign.organisation import RELATION_KINDS, EntityRef, Organisation, Relation
from kirby_campaign.polity import TENURE_HOW, Tenure
from kirby_campaign.timeline import Cause, WorldEvent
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


def _casualties(x: Hit) -> tuple[str, ...]:
    return ((x.target_id,) if x.target_killed else ()) + x.other_casualties


def _dying(effects: tuple[Effect, ...]) -> tuple[str, ...]:
    """Everyone the event kills, in order (a hit's casualties, then deaths)."""
    found: list[str] = []
    for x in effects:
        if isinstance(x, Hit):
            found.extend(_casualties(x))
        elif isinstance(x, Death):
            found.append(x.person_id)
    return tuple(found)


def _check_one_event(owner: str, effects: tuple[Effect, ...]) -> None:
    """An event changes each thing once, and never contradicts itself."""
    def once(seen: set, key, what: str) -> None:
        if key in seen:
            raise ValueError(f"{owner}: {key[0]!r} is the subject of more than one {what}; "
                             "one event changes each thing once")
        seen.add(key)

    dying: set = set()
    for who in _dying(effects):
        once(dying, (who,), "death")
    in_org: set = set()
    in_office: set = set()
    heads: set = set()
    new_ids: set = set()
    for x in effects:
        if isinstance(x, (Join, Leave, RankChange)):
            once(in_org, (x.person_id, x.organisation_id), "membership change")
        elif isinstance(x, (TakeOffice, LeaveOffice)):
            once(in_office, (x.person_id, x.office_id), "change of office")
        elif isinstance(x, SetHead):
            once(heads, (x.organisation_id,), "set head")
        for field in ("membership_id", "tenure_id", "relation_id", "grudge_relation_id"):
            if isinstance(x, EndRelation):
                break
            new = getattr(x, field, None)
            if new is not None:
                once(new_ids, (new,), "new record id")
    for (who, place) in in_org | in_office:
        if (who,) in dying:
            raise ValueError(f"{owner}: {who!r} dies and also changes {place!r} in the same "
                             "event")
    for x in effects:
        if isinstance(x, Hit):
            for who in x.attackers:
                if (who,) in dying:
                    raise ValueError(f"{owner}: {who!r} is killed in this event and also "
                                     "carries out a hit in it")
        if isinstance(x, SetHead):
            for who in (x.head_id, x.heir_id):
                if who is None:
                    continue
                if (who,) in dying:
                    raise ValueError(f"{owner}: {who!r} is named to lead {x.organisation_id!r} "
                                     "but dies in the same event")
                if any(isinstance(y, Leave) and (y.person_id, y.organisation_id) == (
                        who, x.organisation_id) for y in effects):
                    raise ValueError(f"{owner}: {who!r} is named to lead {x.organisation_id!r} "
                                     "but leaves it in the same event")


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
        _check_one_event(owner, self.effects)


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
    ids: set[str] = set()
    for e in schedule:
        if e.id in ids:
            raise ValueError(f"scheduled event id {e.id!r} is used twice in the schedule")
        ids.add(e.id)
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
        self.dependency_dropped = False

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
            if self.present(who):
                if self.state.person(who).died is not None:
                    self.fail(f"{who} is dead")
                elif org.head_id != who:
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
            self.dependency_dropped = True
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

    def new_ids_unused(self) -> None:
        e, st = self.event, self.state
        taken = {
            "membership": {m.id for m in st.memberships},
            "tenure": {t.id for t in st.tenures},
            "relation": {r.id for r in st.relations},
        }
        if any(ev.id == e.id for ev in st.events):
            raise ValueError(f"scheduled event {e.id!r} reuses the id of an event already "
                             "on the world's timeline")
        for x in e.effects:
            for field, kind in (("membership_id", "membership"), ("tenure_id", "tenure"),
                                ("grudge_relation_id", "relation")):
                new = getattr(x, field, None)
                if new is not None and new in taken[kind]:
                    raise ValueError(f"scheduled event {e.id!r}: new {kind} id {new!r} is "
                                     "already used in the world")

    def successors_named(self) -> None:
        """A living head who leaves or changes rank needs a successor named in
        the same event. A dead head does not: history often names one later."""
        e = self.event
        named = {x.organisation_id for x in e.effects if isinstance(x, SetHead)}
        for x in e.effects:
            if isinstance(x, (Leave, RankChange)) and x.organisation_id not in named:
                org = self.org(x.organisation_id)
                if org.head_id == x.person_id:
                    raise ValueError(
                        f"scheduled event {e.id!r}: {x.person_id!r} is head of "
                        f"{x.organisation_id!r}; moving or removing them needs a set head "
                        f"for {x.organisation_id!r} in the same event")

    def nothing_closes_before_it_started(self) -> None:
        """An event the table plays late may land on a world that moved past its
        date. Ending a record before it began would rewrite later history."""
        e, st, when = self.event, self.state, self.event.date

        def late(started, what: str) -> None:
            if started is not None and started > when:
                self.fail(f"{what} started after {when}")

        for who in _dying(e.effects):
            if not st.has_person(who):
                continue
            for m in st.memberships_of(who):
                late(m.started, f"{who}'s membership of {m.organisation_id}")
            for t in st.tenures:
                if t.person_id == who and t.is_open:
                    late(t.started, f"{who}'s tenure of {t.office_id}")
        for x in e.effects:
            if isinstance(x, (Leave, RankChange)) and st.has_person(x.person_id):
                for m in st.memberships_of(x.person_id):
                    if m.organisation_id == x.organisation_id:
                        late(m.started, f"{x.person_id}'s membership of {m.organisation_id}")
            elif isinstance(x, LeaveOffice):
                for t in st.tenures:
                    if (t.person_id, t.office_id) == (x.person_id, x.office_id) and t.is_open:
                        late(t.started, f"{x.person_id}'s tenure of {t.office_id}")
            elif isinstance(x, EndRelation):
                r = self.relation(x.relation_id)
                if r is not None:
                    late(r.since, f"relation {r.id}")

    def _joins(self, who: str, org_id: str) -> bool:
        return any(isinstance(x, Join) and (x.person_id, x.organisation_id) == (who, org_id)
                   for x in self.event.effects)

    def verdict(self) -> HistoryVerdict:
        e = self.event
        if e.world_id != self.state.world_id:
            raise ValueError(f"scheduled event {e.id!r} belongs to world {e.world_id!r}, "
                             f"not {self.state.world_id!r}")
        self.new_ids_unused()
        for actor in e.actors:
            self.present(actor)
        for g in e.groups:
            if g.kind == "organisation":
                self.org(g.id)
        for c in e.conditions:
            self.condition(c)
        for x in e.effects:
            self.effect(x)
        self.successors_named()
        self.nothing_closes_before_it_started()
        # A dependency still waiting holds the event even when the world it
        # checks has not caught up yet (the funeral checks a death the staged
        # shooting has not made); a dependency that was dropped drops it.
        if self.waits and not self.dependency_dropped:
            return HistoryVerdict(event_id=e.id, outcome="waiting_on_session",
                                  reasons=tuple(self.waits), campaign_id=None)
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


# ── what a happening event changes ─────────────────────────────────────────

@dataclass(frozen=True, kw_only=True)
class HistoryChanges:
    """New records and replacements for the caller to apply. A closed or ended
    record is the existing one with its end date set to the event's date."""

    deaths: tuple[str, ...]
    memberships_opened: tuple[Membership, ...]
    memberships_closed: tuple[Membership, ...]
    tenures_opened: tuple[Tenure, ...]
    tenures_closed: tuple[Tenure, ...]
    relations_opened: tuple[Relation, ...]
    relations_ended: tuple[Relation, ...]
    #: Replacement organisations with their new head and heir.
    heads_set: tuple[Organisation, ...]
    grudges: tuple[Relation, ...]
    event: WorldEvent


def changes_of(event: ScheduledEvent, *, state: WorldState,
               schedule: tuple[ScheduledEvent, ...]) -> HistoryChanges:
    """The changes ``event`` makes, judged against the world before it. Raises
    unless the event happens."""
    verdict = judge(event, state=state, schedule=schedule)
    if verdict.outcome != "happens":
        raise ValueError(f"scheduled event {event.id!r} is {verdict.outcome} "
                         f"({'; '.join(verdict.reasons)}); only a happening event has changes")
    when, eid = event.date, event.id
    deaths: list[str] = []
    grudges: list[Relation] = []
    opened_m: list[Membership] = []
    closed_m: list[Membership] = []
    opened_t: list[Tenure] = []
    closed_t: list[Tenure] = []
    opened_r: list[Relation] = []
    ended_r: list[Relation] = []
    heads: list[Organisation] = []

    def open_membership(who: str, org_id: str) -> Membership:
        return next(m for m in state.memberships_of(who) if m.organisation_id == org_id)

    for x in event.effects:
        if isinstance(x, Hit):
            killed = (x.target_id,) if x.target_killed else ()
            casualties = killed + x.other_casualties
            defenders = tuple(dict.fromkeys(
                (x.target_id, *(w for w in x.other_casualties if w not in x.attackers),
                 *x.survivors_who_saw)))
            squad = Squad(attackers=x.attackers, defenders=defenders, target_id=x.target_id,
                          attacker_org_id=x.attacker_org_id, defender_org_id=x.target_org_id)
            result = HitResult(target_killed=x.target_killed, casualties=casualties,
                               survivors_who_saw=x.survivors_who_saw, leaked=x.leaked,
                               how="history")
            out = hit_outcome(squad, result, state=state, date=when, cause_event_id=eid,
                              relation_id=x.grudge_relation_id)
            deaths.extend(out.deaths)
            if out.grudge is not None:
                grudges.append(out.grudge)
        elif isinstance(x, Death):
            deaths.append(x.person_id)
        elif isinstance(x, (Join, Leave, RankChange)):
            if not isinstance(x, Join):
                closed_m.append(replace(open_membership(x.person_id, x.organisation_id),
                                        ended=when))
            if not isinstance(x, Leave):
                opened_m.append(Membership(
                    id=x.membership_id, world_id=state.world_id,
                    organisation_id=x.organisation_id, person_id=x.person_id, rank=x.rank,
                    started=when, ended=None, source_ref=None, source_status=None))
        elif isinstance(x, (TakeOffice, LeaveOffice)):
            if isinstance(x, LeaveOffice):
                closed_t.extend(replace(t, ended=when) for t in state.tenures
                                if (t.person_id, t.office_id) == (x.person_id, x.office_id)
                                and t.is_open)
            else:
                opened_t.append(Tenure(
                    id=x.tenure_id, world_id=state.world_id, office_id=x.office_id,
                    person_id=x.person_id, started=when, ended=None, how=x.how,
                    source_ref=None, source_status=None))
        elif isinstance(x, NewRelation):
            opened_r.append(Relation(
                id=x.relation_id, world_id=state.world_id, kind=x.kind, a=x.a, b=x.b,
                since=when, until=None, cause_event_id=eid, source_ref=None,
                source_status=None))
        elif isinstance(x, EndRelation):
            ended_r.append(replace(state.relation(x.relation_id), until=when))
        elif isinstance(x, SetHead):
            heads.append(replace(state.organisation(x.organisation_id), head_id=x.head_id,
                                 heir_id=x.heir_id))

    for who in deaths:
        closed_m.extend(replace(m, ended=when) for m in state.memberships_of(who))
        closed_t.extend(replace(t, ended=when) for t in state.tenures
                        if t.person_id == who and t.is_open)

    world_event = WorldEvent(
        id=eid, world_id=event.world_id, date=when, kind=event.kind, actors=event.actors,
        places=event.places, groups=event.groups, truth=event.truth,
        public_account=event.public_account, cause=Cause(kind="history", ref=eid),
        source_ref=None)
    return HistoryChanges(
        deaths=tuple(deaths), memberships_opened=tuple(opened_m),
        memberships_closed=tuple(closed_m), tenures_opened=tuple(opened_t),
        tenures_closed=tuple(closed_t), relations_opened=tuple(opened_r),
        relations_ended=tuple(ended_r), heads_set=tuple(heads), grudges=tuple(grudges),
        event=world_event)


# ── settling ───────────────────────────────────────────────────────────────

_SETTLED = {"happens": "happened", "dropped": "dropped",
            "waiting_on_session": "waiting_on_session"}


def settle(event: ScheduledEvent, verdict: HistoryVerdict) -> ScheduledEvent:
    """``event`` with the status its verdict gives it."""
    if verdict.event_id != event.id:
        raise ValueError(f"verdict on {verdict.event_id!r} cannot settle {event.id!r}")
    return replace(event, status=_SETTLED[verdict.outcome])


def _waiting_at_table(event: ScheduledEvent) -> None:
    if event.status != "waiting_on_session" or event.at_table is None:
        raise ValueError(f"scheduled event {event.id!r} is {event.status}, not waiting at a "
                         "table; only a staged event that is waiting is settled there")


def played_as_history(event: ScheduledEvent) -> ScheduledEvent:
    """The table played a staged event as recorded: un-stage it, so the next
    judgement lets it happen."""
    _waiting_at_table(event)
    return replace(event, at_table=None, status="pending")


def changed_at_table(event: ScheduledEvent) -> HistoryVerdict:
    """The table changed a staged event: it is dropped. The players' version is
    recorded as the session's own events."""
    _waiting_at_table(event)
    return HistoryVerdict(event_id=event.id, outcome="dropped",
                          reasons=("changed at the table",), campaign_id=None)
