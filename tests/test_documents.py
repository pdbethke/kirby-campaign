"""Document vocabularies and who may create or read a document (plan 2b-2, R7)."""
from __future__ import annotations

import pytest

from kirby_campaign.acl import SHAREABLE, ShareTier
from kirby_campaign.documents import (
    RELATABLE,
    EntityType,
    EventKind,
    ItemKind,
    JournalKind,
    NotCreatable,
    SceneKind,
    may_create,
    may_read_entry,
    may_read_relationship,
)


def values(enum):
    return [m.value for m in enum]


# -- vocabularies (every value is pinned; the service generates its CHECK from them) ---------


def test_journal_kinds():
    assert values(JournalKind) == [
        "concept", "event_narrative", "player_note", "bible_chapter", "lore", "handout"]


def test_organization_is_not_a_journal_kind():
    # an organisation is a Team; the entry of that kind is refused
    with pytest.raises(ValueError, match="is not a valid JournalKind"):
        JournalKind("organization")


def test_item_kinds_hold_the_stored_artifact():
    assert values(ItemKind) == ["artifact", "equipment", "focus", "treasure"]


def test_scene_kinds_hold_the_stored_ones():
    assert values(SceneKind) == [
        "building", "region", "historical_location", "dungeon", "city", "cosmic_realm",
        "wilderness"]


def test_event_kinds_hold_the_stored_ones():
    assert values(EventKind) == [
        "narrative", "state_change", "meta", "rumor", "discovery", "promise", "revelation"]


def test_entity_types_are_one_enum_with_every_member():
    assert values(EntityType) == [
        "character", "journal_entry", "item", "scene", "event", "relationship"]


def test_relationship_endpoints_are_pinned():
    assert RELATABLE == {EntityType.CHARACTER, EntityType.ITEM, EntityType.SCENE,
                         EntityType.JOURNAL_ENTRY}


def test_shares_and_relationships_name_the_same_four_types():
    assert SHAREABLE == RELATABLE


@pytest.mark.parametrize("enum", [JournalKind, ItemKind, SceneKind, EventKind, EntityType])
def test_any_other_value_is_refused(enum):
    for other in ("", "Lore", "unknown_kind"):
        with pytest.raises(ValueError, match="is not a valid"):
            enum(other)


# -- may_create ------------------------------------------------------------------------------

ALL_KINDS = [*JournalKind, *ItemKind, *SceneKind]


@pytest.mark.parametrize("kind", ALL_KINDS)
def test_the_gm_creates_every_kind(kind):
    assert may_create(kind, is_gm=True, is_active_member=True) is None


def test_a_player_creates_a_player_note():
    assert may_create(JournalKind.PLAYER_NOTE, is_gm=False, is_active_member=True) is None


@pytest.mark.parametrize("kind", [k for k in ALL_KINDS if k is not JournalKind.PLAYER_NOTE])
def test_a_player_creates_nothing_else(kind):
    with pytest.raises(NotCreatable, match="only a player note"):
        may_create(kind, is_gm=False, is_active_member=True)


@pytest.mark.parametrize("kind", ALL_KINDS)
def test_someone_who_is_no_active_member_creates_nothing_not_even_a_note(kind):
    with pytest.raises(NotCreatable, match="active member"):
        may_create(kind, is_gm=False, is_active_member=False)


def test_the_refusal_names_what_was_refused():
    with pytest.raises(NotCreatable) as caught:
        may_create(SceneKind.REGION, is_gm=False, is_active_member=True)
    assert caught.value.kind is SceneKind.REGION
    assert "'region'" in str(caught.value)


def test_may_create_refuses_a_bare_string_kind_and_a_non_bool_standing():
    with pytest.raises(ValueError, match="is not a JournalKind"):
        may_create("lore", is_gm=True, is_active_member=True)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="is_gm 1 is not a bool"):
        may_create(JournalKind.LORE, is_gm=1, is_active_member=True)  # type: ignore[arg-type]


# -- may_read_entry --------------------------------------------------------------------------


@pytest.mark.parametrize("tier", [ShareTier.LIMITED, ShareTier.OBSERVER, ShareTier.OWNER])
def test_a_share_reads_even_an_unpublished_entry_and_beyond_membership(tier):
    assert may_read_entry(tier, is_published=False, is_active_member=False) is True


def test_a_published_entry_is_read_by_an_active_member():
    assert may_read_entry(ShareTier.NONE, is_published=True, is_active_member=True) is True


def test_a_published_entry_is_never_read_beyond_the_campaign():
    # the old gate had no campaign check: any signed-in person of any organisation read it
    assert may_read_entry(ShareTier.NONE, is_published=True, is_active_member=False) is False


def test_an_unpublished_entry_is_not_read_without_a_share_even_by_a_member():
    assert may_read_entry(ShareTier.NONE, is_published=False, is_active_member=True) is False


def test_may_read_entry_refuses_a_non_bool():
    with pytest.raises(ValueError, match="is_published .* is not a bool"):
        may_read_entry(ShareTier.NONE, is_published="yes", is_active_member=True)  # type: ignore[arg-type]


# -- reading_tier ----------------------------------------------------------------------------

from kirby_campaign.documents import BodyFormat, PageType, reading_tier


@pytest.mark.parametrize("tier", list(ShareTier))
def test_a_published_entry_reads_at_observer_at_least_for_an_active_member(tier):
    assert reading_tier(tier=tier, is_published=True, is_active_member=True) is max(
        tier, ShareTier.OBSERVER)


def test_an_explicit_limited_grant_on_a_published_entry_reads_at_observer():
    assert reading_tier(tier=ShareTier.LIMITED, is_published=True,
                        is_active_member=True) is ShareTier.OBSERVER


def test_publication_gives_a_non_member_nothing():
    for tier in ShareTier:
        assert reading_tier(tier=tier, is_published=True, is_active_member=False) is tier


@pytest.mark.parametrize("tier", list(ShareTier))
@pytest.mark.parametrize("member", [True, False])
def test_an_unpublished_entry_reads_at_the_tier_it_was_given(tier, member):
    assert reading_tier(tier=tier, is_published=False, is_active_member=member) is tier


def test_reading_tier_refuses_wrong_types():
    with pytest.raises(ValueError, match="is not a ShareTier"):
        reading_tier(tier=1, is_published=True, is_active_member=True)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="is_published .* is not a bool"):
        reading_tier(tier=ShareTier.NONE, is_published=1, is_active_member=True)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="is_active_member .* is not a bool"):
        reading_tier(tier=ShareTier.NONE, is_published=True, is_active_member="y")  # type: ignore[arg-type]


# -- the page vocabularies ---------------------------------------------------------------------


def test_the_page_vocabularies_are_what_the_old_model_named():
    assert [m.value for m in BodyFormat] == ["markdown", "html", "plaintext"]
    assert [m.value for m in PageType] == ["text", "image", "pdf", "video"]


# -- may_publish -------------------------------------------------------------------------------


def test_publishing_is_the_gms():
    from kirby_campaign.documents import may_publish

    assert may_publish(is_gm=True) is True
    assert may_publish(is_gm=False) is False
    with pytest.raises(ValueError, match="is_gm 1 is not a bool"):
        may_publish(is_gm=1)  # type: ignore[arg-type]


# -- may_read_relationship -------------------------------------------------------------------


@pytest.mark.parametrize("is_member,share", [(False, False), (True, False), (True, True), (False, True)])
def test_the_gm_reads_every_relationship(is_member, share):
    assert may_read_relationship(is_gm=True, is_active_member=is_member, live_share=share) is True


def test_an_active_member_reads_a_relationship_shared_with_them():
    assert may_read_relationship(is_gm=False, is_active_member=True, live_share=True) is True


def test_an_active_member_does_not_read_an_unshared_relationship_secret_or_not():
    assert may_read_relationship(is_gm=False, is_active_member=True, live_share=False) is False


def test_a_share_grants_nothing_to_a_person_who_is_not_an_active_member():
    # a removed or waiting member's row stays; standing comes first
    assert may_read_relationship(is_gm=False, is_active_member=False, live_share=True) is False


@pytest.mark.parametrize("kwargs", [
    {"is_gm": 1, "is_active_member": True, "live_share": True},
    {"is_gm": False, "is_active_member": None, "live_share": True},
    {"is_gm": False, "is_active_member": True, "live_share": "yes"}])
def test_may_read_relationship_refuses_a_non_bool(kwargs):
    with pytest.raises(ValueError, match="is not a bool"):
        may_read_relationship(**kwargs)  # type: ignore[arg-type]
