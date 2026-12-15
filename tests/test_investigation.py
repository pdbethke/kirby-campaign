"""The knowledge unlock rule (plan 2b-2, CMP 2.15): which tiers a check unlocks and why not."""
from __future__ import annotations

import pytest

from kirby_campaign.documents import EntityType
from kirby_campaign.investigation import (
    TIERABLE,
    Blocked,
    BlockReason,
    Check,
    Confidence,
    LinkType,
    Tier,
    TierSource,
    Unlock,
    UnlockMethod,
    evaluate_unlocks,
)


def tier(id, *, n=0, skill=None, tier_id=None, relationship=None, item=None):
    return Tier(id=id, tier=n, skill=skill, prerequisite_tier_id=tier_id,
                prerequisite_relationship=relationship, prerequisite_item_id=item)


def check(*, skill=None, made_by=None, relationships=(), items=()):
    return Check(skill=skill, made_by=made_by, satisfied_relationships=frozenset(relationships),
                 satisfied_items=frozenset(items))


NOTHING = frozenset()


def run(tiers, *, unlocked=NOTHING, chk=None):
    return evaluate_unlocks(tiers, unlocked, chk if chk is not None else check())


# -- vocabularies ----------------------------------------------------------------------------


def test_sources():
    assert [m.value for m in TierSource] == [
        "documentary", "testimonial", "inference", "extraction", "gm_lore"]


def test_confidence():
    assert [m.value for m in Confidence] == [
        "definitive", "strong", "suggestive", "speculative"]


def test_link_types():
    assert [m.value for m in LinkType] == [
        "see_also", "contradicts", "supports", "extends", "same_event_different_witness"]


def test_unlock_methods():
    assert [m.value for m in UnlockMethod] == [
        "roll", "gm_grant", "prerequisite_cascade", "relationship", "item"]


def test_a_tier_can_attach_to_every_entity_type():
    assert TIERABLE == frozenset(EntityType)
    assert len(TIERABLE) == 6


def test_the_block_reasons_are_in_gate_order():
    assert [m.name for m in BlockReason] == [
        "SKILL_MISMATCH", "ROLL_FAILED", "PREREQUISITE_TIER", "PREREQUISITE_RELATIONSHIP",
        "PREREQUISITE_ITEM"]


# -- the skill gate --------------------------------------------------------------------------


@pytest.mark.parametrize("made_by", [0, 1, 7])
def test_a_skill_tier_unlocks_when_made_by_zero_or_more(made_by):
    out = run([tier("t", skill="Streetwise")], chk=check(skill="Streetwise", made_by=made_by))
    assert out.unlocked == (Unlock(tier_id="t", method=UnlockMethod.ROLL),)
    assert out.blocked == ()


def test_a_skill_tier_blocks_when_missed_by_one():
    out = run([tier("t", skill="Streetwise")], chk=check(skill="Streetwise", made_by=-1))
    assert out.unlocked == ()
    assert out.blocked == (Blocked(tier_id="t", reasons=(BlockReason.ROLL_FAILED,)),)


def test_a_skill_tier_blocks_when_no_roll_was_made():
    out = run([tier("t", skill="Streetwise")], chk=check(skill="Streetwise", made_by=None))
    assert out.blocked == (Blocked(tier_id="t", reasons=(BlockReason.ROLL_FAILED,)),)


def test_a_different_skill_is_a_mismatch_however_well_it_was_made():
    out = run([tier("t", skill="Streetwise")], chk=check(skill="Stealth", made_by=9))
    assert out.blocked == (Blocked(tier_id="t", reasons=(BlockReason.SKILL_MISMATCH,)),)


def test_a_check_naming_no_skill_is_a_mismatch_for_a_skill_tier():
    out = run([tier("t", skill="Streetwise")], chk=check(skill=None, made_by=9))
    assert out.blocked == (Blocked(tier_id="t", reasons=(BlockReason.SKILL_MISMATCH,)),)


def test_a_mismatch_hides_the_roll_gate_the_two_are_one_gate():
    # made_by is read only once the skill matches: never both reasons
    out = run([tier("t", skill="Streetwise")], chk=check(skill="Stealth", made_by=-5))
    assert out.blocked[0].reasons == (BlockReason.SKILL_MISMATCH,)


def test_a_tier_with_no_skill_ignores_the_roll():
    out = run([tier("t")], chk=check(skill="Anything", made_by=-9))
    assert out.unlocked == (Unlock(tier_id="t", method=UnlockMethod.GM_GRANT),)


def test_a_tier_with_no_gates_unlocks_as_a_gm_grant():
    out = run([tier("t")])
    assert out.unlocked == (Unlock(tier_id="t", method=UnlockMethod.GM_GRANT),)


# -- prerequisite tier ----------------------------------------------------------------------


def test_a_prerequisite_not_unlocked_blocks():
    out = run([tier("b", tier_id="a")])
    assert out.blocked == (Blocked(tier_id="b", reasons=(BlockReason.PREREQUISITE_TIER,)),)


def test_a_prerequisite_already_held_satisfies():
    out = run([tier("b", tier_id="a")], unlocked=frozenset({"a"}))
    assert [u.tier_id for u in out.unlocked] == ["b"]


def test_a_prerequisite_on_another_entity_counts_when_held():
    # the held set is campaign-wide; "a" is not among the tiers being evaluated
    out = run([tier("b", tier_id="elsewhere")], unlocked=frozenset({"elsewhere"}))
    assert [u.tier_id for u in out.unlocked] == ["b"]


def test_a_prerequisite_of_lower_tier_number_cascades_in_one_call():
    # pinned from the old loop: it adds each unlock to the working set, and evaluates by
    # ascending tier number, so a chain whose numbers rise unlocks in ONE call
    out = run([tier("a", n=0), tier("b", n=1, tier_id="a"), tier("c", n=2, tier_id="b")])
    assert [u.tier_id for u in out.unlocked] == ["a", "b", "c"]
    assert out.blocked == ()


def test_a_dependant_of_lower_tier_number_than_its_prerequisite_does_not_cascade():
    # ascending order means "b" (1) is judged before "a" (2): blocked now, unlocked next call
    tiers = [tier("a", n=2), tier("b", n=1, tier_id="a")]
    first = run(tiers)
    assert [u.tier_id for u in first.unlocked] == ["a"]
    assert first.blocked == (Blocked(tier_id="b", reasons=(BlockReason.PREREQUISITE_TIER,)),)
    second = run(tiers, unlocked=frozenset({"a"}))
    assert [u.tier_id for u in second.unlocked] == ["b"]


def test_the_input_order_does_not_change_the_answer():
    tiers = [tier("a", n=0), tier("b", n=1, tier_id="a"), tier("c", n=1, relationship="r"),
             tier("d", n=2, tier_id="c"), tier("e", n=0, item="i")]
    expected = run(tiers)
    for order in (tiers[::-1], [tiers[2], tiers[4], tiers[0], tiers[3], tiers[1]]):
        assert run(order) == expected
    assert [u.tier_id for u in expected.unlocked] == ["a", "b"]
    assert [b.tier_id for b in expected.blocked] == ["e", "c", "d"]


def test_equal_tier_numbers_are_taken_by_id():
    out = run([tier("z", n=1), tier("m", n=1), tier("a", n=1)])
    assert [u.tier_id for u in out.unlocked] == ["a", "m", "z"]


def test_a_tier_number_must_be_an_int():
    for bad in ("1", None, True, 1.0):
        with pytest.raises(ValueError, match="is not an int"):
            run([tier("t", n=bad)])


def test_a_blocked_tier_does_not_satisfy_a_dependant():
    out = run([tier("a", n=0, skill="Streetwise"), tier("b", n=1, tier_id="a")],
              chk=check(skill="Streetwise", made_by=-1))
    assert out.unlocked == ()
    assert [b.tier_id for b in out.blocked] == ["a", "b"]


# -- relationship and item gates -------------------------------------------------------------


def test_a_missing_relationship_blocks_with_its_reason():
    out = run([tier("t", relationship="owes a favour")])
    assert out.blocked == (
        Blocked(tier_id="t", reasons=(BlockReason.PREREQUISITE_RELATIONSHIP,)),)


def test_a_stated_relationship_satisfies():
    out = run([tier("t", relationship="owes a favour")],
              chk=check(relationships=["owes a favour"]))
    assert [u.tier_id for u in out.unlocked] == ["t"]


def test_the_relationship_is_matched_exactly():
    out = run([tier("t", relationship="owes a favour")], chk=check(relationships=["Owes a favour"]))
    assert out.unlocked == ()


def test_a_missing_item_blocks_with_its_reason():
    out = run([tier("t", item="item-1")])
    assert out.blocked == (Blocked(tier_id="t", reasons=(BlockReason.PREREQUISITE_ITEM,)),)


def test_a_stated_item_satisfies():
    out = run([tier("t", item="item-1")], chk=check(items=["item-1"]))
    assert [u.tier_id for u in out.unlocked] == ["t"]


# -- every gate must hold, every reason is named, in a stable order --------------------------


def test_a_tier_with_every_gate_unmet_lists_every_reason_in_gate_order():
    t = tier("t", skill="Streetwise", tier_id="a", relationship="r", item="i")
    out = run([t], chk=check(skill="Streetwise", made_by=-1))
    assert out.blocked == (Blocked(tier_id="t", reasons=(
        BlockReason.ROLL_FAILED, BlockReason.PREREQUISITE_TIER,
        BlockReason.PREREQUISITE_RELATIONSHIP, BlockReason.PREREQUISITE_ITEM)),)


def test_one_unmet_gate_blocks_a_tier_whose_others_are_met():
    t = tier("t", skill="Streetwise", relationship="r", item="i")
    out = run([t], chk=check(skill="Streetwise", made_by=2, relationships=["r"]))
    assert out.blocked == (Blocked(tier_id="t", reasons=(BlockReason.PREREQUISITE_ITEM,)),)


def test_all_gates_met_unlocks_by_roll():
    t = tier("t", skill="Streetwise", tier_id="a", relationship="r", item="i")
    out = run([t], unlocked=frozenset({"a"}),
              chk=check(skill="Streetwise", made_by=0, relationships=["r"], items=["i"]))
    assert out.unlocked == (Unlock(tier_id="t", method=UnlockMethod.ROLL),)


# -- what is in neither list, and the order of the lists -------------------------------------


def test_an_already_unlocked_tier_is_in_neither_list():
    out = run([tier("t", skill="Streetwise")], unlocked=frozenset({"t"}),
              chk=check(skill="Stealth", made_by=-3))
    assert out.unlocked == () and out.blocked == ()


def test_no_tiers_is_nothing():
    out = run([])
    assert out.unlocked == () and out.blocked == ()


def test_each_list_is_in_evaluation_order():
    out = run([tier("z", n=0), tier("y", n=1, relationship="r"), tier("x", n=2),
               tier("w", n=3, item="i")])
    assert [u.tier_id for u in out.unlocked] == ["z", "x"]
    assert [b.tier_id for b in out.blocked] == ["y", "w"]


def test_the_inputs_are_not_changed():
    held = frozenset({"a"})
    tiers = [tier("b", n=1, tier_id="a"), tier("a", n=0)]
    run(tiers, unlocked=held)
    assert held == frozenset({"a"}) and [t.id for t in tiers] == ["b", "a"]


def test_a_check_cannot_be_edited():
    chk = check()
    with pytest.raises(AttributeError):
        chk.made_by = 5  # type: ignore[misc]


# -- wrong types -----------------------------------------------------------------------------


def test_wrong_types_are_refused():
    with pytest.raises(ValueError, match="not a frozenset"):
        evaluate_unlocks([], {"a"}, check())  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="not a Check"):
        evaluate_unlocks([], NOTHING, None)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="not a sequence"):
        evaluate_unlocks("tiers", NOTHING, check())  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="not a Tier"):
        evaluate_unlocks(["t"], NOTHING, check())  # type: ignore[list-item]


# -- the fields inside Tier and Check are checked too ----------------------------------------


@pytest.mark.parametrize("field", ["satisfied_relationships", "satisfied_items"])
@pytest.mark.parametrize("bad", ["owes a favour", ["owes a favour"], {"owes a favour"}, None])
def test_check_refuses_anything_but_a_frozenset(field, bad):
    args = {"skill": None, "made_by": None, "satisfied_relationships": frozenset(),
            "satisfied_items": frozenset(), field: bad}
    with pytest.raises(ValueError, match=f"{field} .* is not a frozenset"):
        Check(**args)


def test_a_string_can_no_longer_unlock_by_substring():
    # a str "owes a favour" would have satisfied the relationship "favour" through ``in``
    with pytest.raises(ValueError, match="is not a frozenset"):
        Check(skill=None, made_by=None, satisfied_relationships="owes a favour",
              satisfied_items=frozenset())


@pytest.mark.parametrize("bad", [True, False, 1.5, "2"])
def test_check_made_by_is_an_int_or_none(bad):
    with pytest.raises(ValueError, match="made_by .* is not an int or None"):
        check(made_by=bad)


def test_check_skill_is_a_str_or_none():
    with pytest.raises(ValueError, match="skill 3 is not a str or None"):
        check(skill=3)


@pytest.mark.parametrize("field", ["skill", "prerequisite_relationship"])
@pytest.mark.parametrize("blank", ["", "  ", "\t\n"])
def test_a_blank_gate_is_refused_not_read_as_a_gate_or_as_none(field, blank):
    args = {"id": "t", "tier": 0, "skill": None, "prerequisite_tier_id": None,
            "prerequisite_relationship": None, "prerequisite_item_id": None, field: blank}
    with pytest.raises(ValueError, match=f"{field} .* must be None or a non-blank string"):
        Tier(**args)


def test_a_gate_that_is_not_a_string_is_refused():
    with pytest.raises(ValueError, match="skill 5 must be None or a non-blank string"):
        tier("t", skill=5)


# -- may_read_tier ----------------------------------------------------------------------------

from kirby_campaign.documents import BlankTag, normalise_tag
from kirby_campaign.investigation import may_read_tier


@pytest.mark.parametrize("gm,member,unlock,expected", [
    (True, True, False, True), (True, False, False, True), (True, True, True, True),
    (False, True, True, True), (False, True, False, False),
    # standing comes first: an unlock held by someone no longer an active member opens nothing
    (False, False, True, False), (False, False, False, False)])
def test_a_tier_is_read_by_the_gm_or_an_active_member_holding_its_unlock(gm, member, unlock,
                                                                         expected):
    assert may_read_tier(is_gm=gm, is_active_member=member, holds_unlock=unlock) is expected


@pytest.mark.parametrize("field", ["is_gm", "is_active_member", "holds_unlock"])
@pytest.mark.parametrize("bad", [1, "yes", None])
def test_may_read_tier_refuses_a_non_bool(field, bad):
    args = {"is_gm": False, "is_active_member": True, "holds_unlock": True, field: bad}
    with pytest.raises(ValueError, match=field):
        may_read_tier(**args)


# -- normalise_tag ----------------------------------------------------------------------------

def test_a_tag_is_trimmed_and_lowercased():
    assert normalise_tag("  Paper Clip  ") == "paper clip"
    assert normalise_tag("ÉCOLE") == normalise_tag("école") == "école"


@pytest.mark.parametrize("blank", ["", "   ", "\t\n"])
def test_a_blank_tag_is_refused(blank):
    with pytest.raises(BlankTag):
        normalise_tag(blank)


def test_a_tag_that_is_not_a_string_is_refused():
    with pytest.raises(ValueError, match="not a str"):
        normalise_tag(None)  # type: ignore[arg-type]


# -- check_prerequisite -----------------------------------------------------------------------

from kirby_campaign.investigation import PrerequisiteCycle, check_prerequisite


def test_a_prerequisite_that_ends_the_chain_is_accepted():
    check_prerequisite(tier_id="a", prerequisite_id="b", prerequisites={"b": "c", "c": None})
    check_prerequisite(tier_id="a", prerequisite_id="b", prerequisites={"b": None})


def test_a_tier_cannot_be_its_own_prerequisite():
    with pytest.raises(PrerequisiteCycle, match="own prerequisite"):
        check_prerequisite(tier_id="a", prerequisite_id="a", prerequisites={"a": None})


def test_a_chain_that_comes_back_to_the_tier_is_a_cycle():
    with pytest.raises(PrerequisiteCycle, match="a -> b -> c -> a"):
        check_prerequisite(tier_id="a", prerequisite_id="b",
                           prerequisites={"b": "c", "c": "a", "a": None})


def test_a_cycle_that_does_not_include_the_tier_stops_the_walk():
    """Stored data may already hold a loop elsewhere; the walk ends rather than spins."""
    check_prerequisite(tier_id="a", prerequisite_id="b", prerequisites={"b": "c", "c": "b"})


def test_check_prerequisite_refuses_what_is_not_a_mapping():
    with pytest.raises(ValueError, match="prerequisites"):
        check_prerequisite(tier_id="a", prerequisite_id="b", prerequisites=[("b", None)])  # type: ignore[arg-type]
