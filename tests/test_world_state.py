"""One world's records, checked together."""
import pytest

from kirby_campaign import EntityRef, Relation, Tenure, WorldDate, WorldState
from tests.conftest import membership, organisation, person


def test_lookups_find_records_by_id(records):
    state = WorldState(**records)
    assert state.person("p-sal").name("English") == "Sal Brenner"
    assert state.organisation("the-coil").kind == "villain_org"
    assert state.polity("harbour-city").kind == "city_state"
    assert state.office("mayor").title == "Mayor"
    assert state.relation("r-grudge").kind == "grudge"
    assert state.event("e-pier").kind == "hit"
    assert state.has_person("p-ada") and not state.has_person("p-404")
    with pytest.raises(KeyError, match="person.*p-nobody"):
        state.person("p-nobody")


def test_who_holds_an_office_now(records):
    state = WorldState(**records)
    assert tuple(p.id for p in state.holders_of("mayor")) == ("p-mayor",)
    assert tuple(o.id for o in state.offices_held_by("p-mayor")) == ("mayor",)
    assert state.offices_held_by("p-sal") == ()


def test_a_closed_tenure_holds_nothing(records):
    records["tenures"] = (Tenure(id="t-old", world_id="w-1", office_id="mayor",
                                 person_id="p-mayor", started=None,
                                 ended=WorldDate(year=120, month=1, day=1), how="elected", source_ref=None, source_status=None),)
    assert WorldState(**records).holders_of("mayor") == ()


def test_the_same_id_twice_is_refused(records):
    records["people"] = (*records["people"], person("p-sal", "Another Sal"))
    with pytest.raises(ValueError, match="person.*p-sal"):
        WorldState(**records)


def test_a_person_and_an_organisation_cannot_share_an_id(records):
    records["people"] = (*records["people"], person("the-coil", "A Person Named Coil"))
    with pytest.raises(ValueError, match="the-coil"):
        WorldState(**records)


def test_a_record_from_another_world_is_refused(records):
    records["people"] = (*records["people"], person("p-x", "Visitor", world_id="w-2"))
    with pytest.raises(ValueError, match="w-2.*w-1|w-1.*w-2"):
        WorldState(**records)


def test_a_head_who_is_not_in_the_world_is_refused(records):
    records["organisations"] = (organisation("ghosts", "Ghosts", "gang", "p-ghost", ()),)
    records["memberships"] = (membership("ghosts", "p-ghost", "boss"),)
    with pytest.raises(ValueError, match="p-ghost"):
        WorldState(**records)


def test_a_tenure_for_a_missing_person_is_refused(records):
    records["tenures"] = (Tenure(id="t-x", world_id="w-1", office_id="mayor",
                                 person_id="p-nobody", started=None, ended=None, how="elected", source_ref=None, source_status=None),)
    with pytest.raises(ValueError, match="p-nobody"):
        WorldState(**records)


def test_a_relation_with_a_missing_party_is_refused(records):
    records["relations"] = (Relation(id="r-x", world_id="w-1", kind="war",
                                     a=EntityRef(kind="polity", id="harbour-city"),
                                     b=EntityRef(kind="polity", id="atlantis"),
                                     since=None, until=None, cause_event_id=None, source_ref=None, source_status=None),)
    with pytest.raises(ValueError, match="atlantis"):
        WorldState(**records)


def test_two_records_with_the_same_source_ref_are_refused(records):
    from kirby_world import SourceRef
    ref = SourceRef(source="fms", world_id="w-1", kind="person", external_id="2855")
    records["people"] = (*records["people"],
                         person("p-a", "A", source_ref=ref, source_status="present"),
                         person("p-b", "B", source_ref=ref, source_status="present"))
    with pytest.raises(ValueError, match="fms:w-1:person:2855"):
        WorldState(**records)


def test_a_source_ref_from_another_world_is_refused(records):
    from kirby_world import SourceRef
    ref = SourceRef(source="fms", world_id="w-2", kind="person", external_id="1")
    records["people"] = (*records["people"],
                         person("p-a", "A", source_ref=ref, source_status="present"))
    with pytest.raises(ValueError, match="w-2"):
        WorldState(**records)


@pytest.mark.parametrize("collection", ["tenures", "relations", "memberships", "offices"])
def test_every_record_kind_is_matched_by_its_source_ref(records, collection):
    """Reigns, relations, memberships and offices come from a source too, and
    weekly sync matches them by source id."""
    from dataclasses import replace

    from kirby_world import SourceRef
    ref = SourceRef(source="fms", world_id="w-1", kind=collection, external_id="1")
    first, *rest = records[collection]
    tagged = replace(first, source_ref=ref, source_status="present")
    records[collection] = (tagged, *rest)
    assert WorldState(**records)  # a source ref is accepted on this kind
    twin = replace(tagged, id=f"{tagged.id}-twin")
    records[collection] = (tagged, twin, *rest)
    if collection == "memberships":
        twin = replace(twin, person_id="p-ada", organisation_id="the-coil", rank="agent")
        records[collection] = (tagged, twin, *rest)
    with pytest.raises(ValueError, match="fms:w-1"):
        WorldState(**records)


def _end(records, who, *, die):
    from dataclasses import replace
    day = WorldDate(year=122, month=7, day=1)
    if die:
        records["people"] = tuple(replace(p, died=day) if p.id == who else p
                                  for p in records["people"])
    records["memberships"] = tuple(replace(m, ended=day) if m.person_id == who else m
                                   for m in records["memberships"])
    return records


def test_a_dead_boss_may_still_be_named_head(records):
    state = WorldState(**_end(records, "p-sal", die=True))
    assert state.organisation("brenner-family").head_id == "p-sal"


def test_a_living_non_member_is_still_refused_as_head(records):
    with pytest.raises(ValueError, match="head_id 'p-sal' is not a current member"):
        WorldState(**_end(records, "p-sal", die=False))
