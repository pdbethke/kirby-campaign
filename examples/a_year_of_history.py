"""A year of scheduled history: a recorded timeline that runs until the
players touch it.

Harbour City's recorded history says the Talleys shoot Vic Brenner on 1 May
and the Old Quarter buries him the same day. The GM stages the shooting at
the table, because the players will be in the bakery, and the funeral waits
on it. After the session the GM records that it went as history; the waiting
events happen, and the year runs on to the old boss's stroke in September.

Every name is invented.
"""
from dataclasses import replace

from kirby_campaign import (
    Condition,
    Death,
    Hit,
    Kin,
    Membership,
    Organisation,
    Person,
    Rank,
    ScheduledEvent,
    SetHead,
    WorldDate,
    WorldState,
    changes_of,
    due,
    judge,
    played_as_history,
    settle,
)

W = "harbour"
NO_KIN = Kin(spouse_ids=(), parent_ids=(), child_ids=())
LADDER = (Rank(name="boss", archetype_character_id=None, hit_failure_base=0.4, guards=2),
          Rank(name="soldier", archetype_character_id=None, hit_failure_base=0.1, guards=0))


def npc(id, name):
    return Person(id=id, world_id=W, names={"English": name}, gender=None, born=None,
                  died=None, polity_id=None, culture=None, religion=None, traits=(), skills={},
                  kin=NO_KIN, character_id=None, pc=False, campaign_id=None, source_ref=None,
                  source_status=None)


def family(id, name, head):
    return Organisation(id=id, world_id=W, name=name, kind="mob_family", ranks=LADDER,
                        head_id=head, heir_id=None, territory=(), influence=50.0, wealth=None,
                        source_refs=(), source_status=None)


def member(org, who, rank):
    return Membership(id=f"m-{who}", world_id=W, organisation_id=org, person_id=who, rank=rank,
                      started=None, ended=None, source_ref=None, source_status=None)


def condition(kind, **fields):
    full = dict.fromkeys(("person_id", "organisation_id", "rank", "office_id",
                          "scheduled_event_id"))
    full.update(fields)
    return Condition(kind=kind, **full)


def event(id, month, ordinal, kind, truth, *, conditions, effects, at_table=None):
    return ScheduledEvent(id=id, world_id=W, date=WorldDate(year=122, month=month, day=1),
                          ordinal=ordinal, kind=kind, conditions=conditions, effects=effects,
                          truth=truth, public_account=None, actors=(), places=(), groups=(),
                          citations=("Harbour City Herald",), origin="historical",
                          at_table=at_table, status="pending")


state = WorldState(
    world_id=W, polities=(), offices=(), tenures=(),
    people=(npc("sal", "Sal Brenner"), npc("vic", "Vic Brenner"), npc("joey", "Joey Brenner"),
            npc("rook", "Rook Talley"), npc("lenny", "Lenny Shaw")),
    organisations=(family("brenners", "The Brenner Family", "sal"),
                   family("talleys", "The Talley Outfit", "rook")),
    memberships=(member("brenners", "sal", "boss"), member("brenners", "vic", "soldier"),
                 member("brenners", "joey", "soldier"), member("talleys", "rook", "boss"),
                 member("talleys", "lenny", "soldier")),
    relations=(), events=(), laws=(),
)

schedule = (
    event("shooting", 5, 0, "hit", "Lenny Shaw shot Vic Brenner outside the bakery.",
          at_table="our-campaign",
          conditions=(condition("alive", person_id="vic"),),
          effects=(Hit(attacker_org_id="talleys", attackers=("lenny",), target_id="vic",
                       target_org_id="brenners", target_killed=True, other_casualties=(),
                       survivors_who_saw=("joey",), leaked=False,
                       grudge_relation_id="r-bakery"),)),
    event("funeral", 5, 1, "funeral", "The Old Quarter buried Vic Brenner.",
          conditions=(condition("happened", scheduled_event_id="shooting"),), effects=()),
    event("stroke", 9, 0, "death", "Sal Brenner died of a stroke; Joey took the family.",
          conditions=(condition("alive", person_id="sal"),),
          effects=(Death(person_id="sal"),
                   SetHead(organisation_id="brenners", head_id="joey", heir_id=None))),
)


def apply(state, changes):
    """What a caller with storage does. The package applies nothing."""
    def swap(records, new):
        by_id = {r.id: r for r in new}
        return tuple(by_id.pop(r.id, r) for r in records) + tuple(by_id.values())
    return replace_state(
        state,
        people=tuple(replace(p, died=changes.event.date) if p.id in changes.deaths else p
                     for p in state.people),
        memberships=swap(state.memberships,
                         changes.memberships_closed + changes.memberships_opened),
        relations=swap(state.relations, changes.relations_opened + changes.grudges),
        organisations=swap(state.organisations, changes.heads_set),
        events=state.events + (changes.event,),
    )


def replace_state(state, **fields):
    names = ("world_id", "polities", "offices", "tenures", "people", "organisations",
             "memberships", "relations", "events", "laws")
    return WorldState(**({n: getattr(state, n) for n in names} | fields))


def tick(state, schedule, label, *, through):
    print(label)
    for e in due(schedule, through=through):
        v = judge(e, state=state, schedule=schedule)
        if v.outcome == "happens":
            state = apply(state, changes_of(e, state=state, schedule=schedule))
        schedule = tuple(settle(x, v) if x.id == e.id else x for x in schedule)
        why = f" ({'; '.join(v.reasons)})" if v.reasons else ""
        print(f"  {e.date} {e.id}: {v.outcome}{why}")
    return state, schedule


# The clock reaches the session's date (1 May) and stops for the table.
state, schedule = tick(state, schedule, "Up to the session:",
                       through=WorldDate(year=122, month=5, day=1))
schedule = tuple(played_as_history(e) if e.id == "shooting" else e for e in schedule)
state, schedule = tick(state, schedule, "After the session, which played it as history:",
                       through=WorldDate(year=122, month=12, day=31))
print("Boss of the Brenners:", state.organisation("brenners").head_id)
for e in state.events:
    print(f"  {e.date} {e.truth}")
