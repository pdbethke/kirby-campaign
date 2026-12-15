"""Share tiers: the pure algebra of who sees and changes a document (plan 2b-2, CMP 2.18).

Retargets the pure cases of the old permissions tests by name. Synthetic data only.
"""
from __future__ import annotations

import pytest

from kirby_campaign.acl import (
    LIMITED_FIELDS,
    SHAREABLE,
    NoLimitedView,
    ShareTier,
    can_edit,
    can_read,
    project,
    resolve_tier,
)
from kirby_campaign.documents import EntityType


def _tier(**over):
    return resolve_tier(**({"is_gm": False, "is_owner": False, "page_grant": None,
                            "entity_grant": None} | over))


# -- the vocabulary --------------------------------------------------------------------------


def test_the_tiers_are_the_stored_integers_in_order():
    assert [(t.name, int(t)) for t in ShareTier] == [
        ("NONE", 0), ("LIMITED", 1), ("OBSERVER", 2), ("OWNER", 3)]


def test_a_tier_outside_the_four_is_refused():
    # was test_grant_share_invalid_tier_raises: the Enum is the check now
    for bad in (-1, 4, 7):
        with pytest.raises(ValueError, match="is not a valid ShareTier"):
            ShareTier(bad)


def test_shareable_types_are_pinned():
    assert SHAREABLE == {EntityType.CHARACTER, EntityType.ITEM, EntityType.SCENE,
                         EntityType.JOURNAL_ENTRY}


def test_every_shareable_type_has_a_limited_whitelist_and_nothing_else_does():
    assert set(LIMITED_FIELDS) == SHAREABLE


def test_the_whitelists_are_pinned():
    assert LIMITED_FIELDS[EntityType.CHARACTER] == {
        "id", "name", "portrait_asset_id", "is_npc", "campaign_id", "power_theme"}
    assert LIMITED_FIELDS[EntityType.ITEM] == {"id", "name", "kind", "portrait_asset_id"}
    assert LIMITED_FIELDS[EntityType.SCENE] == {"id", "name", "kind", "map_asset_id"}
    assert LIMITED_FIELDS[EntityType.JOURNAL_ENTRY] == {"id", "name", "kind", "summary"}


def test_the_whitelist_table_cannot_be_edited():
    with pytest.raises(TypeError):
        LIMITED_FIELDS[EntityType.EVENT] = frozenset({"id"})  # type: ignore[index]


# -- resolve_tier: GM, owner, page grant, entity grant, NONE ---------------------------------


def test_gm_gets_owner_on_any_entity():
    assert _tier(is_gm=True) is ShareTier.OWNER


def test_gm_is_owner_even_over_a_lower_grant():
    assert _tier(is_gm=True, page_grant=ShareTier.NONE,
                 entity_grant=ShareTier.LIMITED) is ShareTier.OWNER


def test_entity_owner_gets_owner_tier():
    assert _tier(is_owner=True) is ShareTier.OWNER


def test_owner_is_owner_even_over_a_page_grant_of_none():
    assert _tier(is_owner=True, page_grant=ShareTier.NONE) is ShareTier.OWNER


@pytest.mark.parametrize("granted", list(ShareTier))
def test_explicit_grant_returns_granted_tier(granted):
    assert _tier(entity_grant=granted) is granted


def test_no_grant_returns_none():
    assert _tier() is ShareTier.NONE


def test_entry_level_grant_covers_all_pages():
    # a page with no grant of its own falls back to the entry's
    assert _tier(page_grant=None, entity_grant=ShareTier.OBSERVER) is ShareTier.OBSERVER


def test_page_level_grant_overrides_entry_level():
    assert _tier(page_grant=ShareTier.OWNER,
                 entity_grant=ShareTier.LIMITED) is ShareTier.OWNER


def test_a_lower_page_grant_hides_a_page_of_a_shared_entry():
    assert _tier(page_grant=ShareTier.NONE,
                 entity_grant=ShareTier.OBSERVER) is ShareTier.NONE


@pytest.mark.parametrize("field", ["is_gm", "is_owner"])
def test_resolve_tier_refuses_a_non_bool_standing(field):
    with pytest.raises(ValueError, match=f"{field} .* is not a bool"):
        _tier(**{field: 1})


@pytest.mark.parametrize("field", ["page_grant", "entity_grant"])
def test_resolve_tier_refuses_a_grant_that_is_a_bare_int(field):
    with pytest.raises(ValueError, match=f"{field} .* is not a ShareTier"):
        _tier(**{field: 2})


# -- can_edit / can_read ---------------------------------------------------------------------


def test_can_edit_only_owner():
    assert [can_edit(t) for t in ShareTier] == [False, False, False, True]


def test_can_read_includes_limited_observer_owner():
    assert [can_read(t) for t in ShareTier] == [False, True, True, True]


@pytest.mark.parametrize("gate", [can_read, can_edit], ids=lambda g: g.__name__)
@pytest.mark.parametrize("bare", [1, 3, True, "owner"])
def test_can_read_and_can_edit_refuse_a_bare_value(gate, bare):
    # can_read(1) was True: an int compared as a tier
    with pytest.raises(ValueError, match=f"{gate.__name__}: .* is not a ShareTier"):
        gate(bare)


# -- project ---------------------------------------------------------------------------------

PAYLOAD = {
    "id": "x", "name": "Marcus", "portrait_asset_id": "img-1", "is_npc": True,
    "campaign_id": "c1", "power_theme": "cosmic",
    "secret_motive": "leaking", "structured": {"goal": "hidden"},
}


@pytest.mark.parametrize("tier", [ShareTier.OWNER, ShareTier.OBSERVER])
def test_project_owner_and_observer_return_the_full_payload(tier):
    out = project(tier, EntityType.CHARACTER, PAYLOAD)
    assert out == PAYLOAD
    assert out is not PAYLOAD  # a copy: the caller may edit it


def test_project_limited_strips_to_whitelist():
    out = project(ShareTier.LIMITED, EntityType.CHARACTER, PAYLOAD)
    assert "secret_motive" not in out
    assert "structured" not in out
    assert out == {k: PAYLOAD[k] for k in LIMITED_FIELDS[EntityType.CHARACTER]}


def test_project_limited_leaves_out_a_whitelisted_field_the_payload_lacks():
    out = project(ShareTier.LIMITED, EntityType.ITEM, {"id": "i", "name": "Lamp", "owner": "z"})
    assert out == {"id": "i", "name": "Lamp"}


@pytest.mark.parametrize("entity_type", sorted(SHAREABLE, key=lambda e: e.value))
def test_project_limited_never_returns_a_key_outside_its_whitelist(entity_type):
    payload = {k: 1 for k in LIMITED_FIELDS[entity_type]} | {"secret": 2, "gm_notes": 3}
    out = project(ShareTier.LIMITED, entity_type, payload)
    assert set(out) == set(LIMITED_FIELDS[entity_type])


def test_project_none_returns_empty():
    assert project(ShareTier.NONE, EntityType.CHARACTER, PAYLOAD) == {}


@pytest.mark.parametrize("entity_type", [EntityType.EVENT, EntityType.RELATIONSHIP])
def test_project_limited_on_a_type_with_no_whitelist_raises_not_everything(entity_type):
    with pytest.raises(NoLimitedView, match=entity_type.value):
        project(ShareTier.LIMITED, entity_type, PAYLOAD)


def test_project_refuses_a_bare_string_type_and_a_bare_int_tier():
    with pytest.raises(ValueError, match="is not an EntityType"):
        project(ShareTier.OWNER, "character", PAYLOAD)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="is not a ShareTier"):
        project(3, EntityType.CHARACTER, PAYLOAD)  # type: ignore[arg-type]


# -- can_read_pages ----------------------------------------------------------------------------

def test_the_pages_are_read_from_observer_up():
    from kirby_campaign.acl import can_read_pages

    assert [(t.name, can_read_pages(t)) for t in ShareTier] == [
        ("NONE", False), ("LIMITED", False), ("OBSERVER", True), ("OWNER", True)]
    with pytest.raises(ValueError, match="is not a ShareTier"):
        can_read_pages(2)  # type: ignore[arg-type]
