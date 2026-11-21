"""Test-only: apply a scheduled event's changes to a world, and run a schedule.

The package applies nothing (applying belongs to whoever stores the world;
spec §5.5). The tests need the loop anyway, to prove an earlier event's
changes can drop a later one, so it lives here and nowhere else.
"""
from dataclasses import replace

from kirby_campaign import WorldState, changes_of, due, judge, settle


def _swap(records, replacements):
    by_id = {r.id: r for r in replacements}
    return tuple(by_id.pop(r.id, r) for r in records) + tuple(by_id.values())


def apply(state, changes):
    when = changes.event.date
    fields = {name: getattr(state, name) for name in (
        "world_id", "polities", "offices", "tenures", "people", "organisations",
        "memberships", "relations", "events", "laws")}
    fields["people"] = tuple(replace(p, died=when) if p.id in changes.deaths else p
                             for p in state.people)
    fields["memberships"] = _swap(state.memberships,
                                  changes.memberships_closed + changes.memberships_opened)
    fields["tenures"] = _swap(state.tenures, changes.tenures_closed + changes.tenures_opened)
    fields["relations"] = _swap(state.relations, changes.relations_ended
                                + changes.relations_opened + changes.grudges)
    fields["organisations"] = _swap(state.organisations, changes.heads_set)
    fields["events"] = state.events + (changes.event,)
    return WorldState(**fields)


def run(schedule, state, *, through):
    """Judge, apply and settle each due event in turn. Returns the final world,
    the settled schedule and every verdict in order."""
    schedule = list(schedule)
    verdicts = []
    for event in due(tuple(schedule), through=through):
        v = judge(event, state=state, schedule=tuple(schedule))
        if v.outcome == "happens":
            state = apply(state, changes_of(event, state=state, schedule=tuple(schedule)))
        schedule = [settle(e, v) if e.id == event.id else e for e in schedule]
        verdicts.append(v)
    return state, tuple(schedule), tuple(verdicts)
