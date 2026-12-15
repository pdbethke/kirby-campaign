"""Who may see and change a document: the four share tiers (plan 2b-2, CMP section 2.18).

Foundry's four tiers per document per person. The GM has OWNER on everything in their campaign
and a document's owner has OWNER on it; anyone else needs a grant. A page of a journal entry may
carry its own grant, which beats the entry's. The rules here are PURE: the service reads the
grants (live ones, a revoked one is not passed) and asks.

LIMITED shows a fixed whitelist of fields per entity type (the name and the face, not the
secrets). ``project`` applies it; the old code defined the projection and no route called it, so a
LIMITED reader received every field. Here a LIMITED payload for a type with no whitelist raises
rather than defaulting to some fields: a default would be one type's guess imposed on another.
"""
from __future__ import annotations

from collections.abc import Mapping
from enum import IntEnum
from types import MappingProxyType

from kirby_campaign.documents import EntityType


class ShareTier(IntEnum):
    """An IntEnum because the tiers are an ORDER (``can_read`` is "above NONE"); the integers
    are what the share table stores."""

    NONE = 0
    LIMITED = 1
    OBSERVER = 2
    OWNER = 3


#: What a share can be on. Events and relationships have no shares (a relationship has its own
#: edge shares; an event is read by taking part in its session).
SHAREABLE: frozenset[EntityType] = frozenset({
    EntityType.CHARACTER, EntityType.ITEM, EntityType.SCENE, EntityType.JOURNAL_ENTRY,
})

#: The fields a LIMITED reader sees, by entity type: names and faces, never the secrets.
LIMITED_FIELDS: Mapping[EntityType, frozenset[str]] = MappingProxyType({
    EntityType.CHARACTER: frozenset({
        "id", "name", "portrait_asset_id", "is_npc", "campaign_id", "power_theme"}),
    EntityType.ITEM: frozenset({"id", "name", "kind", "portrait_asset_id"}),
    EntityType.SCENE: frozenset({"id", "name", "kind", "map_asset_id"}),
    EntityType.JOURNAL_ENTRY: frozenset({"id", "name", "kind", "summary"}),
})


class NoLimitedView(ValueError):
    """A LIMITED payload was projected for a type that has no whitelist."""

    def __init__(self, entity_type: EntityType):
        self.entity_type = entity_type
        super().__init__(f"project: {entity_type.value!r} has no LIMITED field whitelist")


def resolve_tier(*, is_gm: bool, is_owner: bool, page_grant: ShareTier | None,
                 entity_grant: ShareTier | None) -> ShareTier:
    """A person's tier on a document, first match wins: the campaign's GM, the document's owner
    (both OWNER), the grant on the page, the grant on the whole entity, else NONE.

    A page grant, when there is one, decides even if it is lower than the entity's (a GM can hide
    one page of an entry that is otherwise shared); ``None`` is "no grant", ``NONE`` is a grant
    of nothing.
    """
    for name, value in (("is_gm", is_gm), ("is_owner", is_owner)):
        if not isinstance(value, bool):
            raise ValueError(f"resolve_tier: {name} {value!r} is not a bool")  # noqa: TRY004
    for name, grant in (("page_grant", page_grant), ("entity_grant", entity_grant)):
        if grant is not None and not isinstance(grant, ShareTier):
            raise ValueError(f"resolve_tier: {name} {grant!r} is not a ShareTier")
    if is_gm or is_owner:
        return ShareTier.OWNER
    if page_grant is not None:
        return page_grant
    if entity_grant is not None:
        return entity_grant
    return ShareTier.NONE


def can_read(tier: ShareTier) -> bool:
    """LIMITED, OBSERVER and OWNER read, each in their own measure. A bare int is refused: the
    tier is a ``ShareTier``, so ``can_read(1)`` is an error, not True."""
    if not isinstance(tier, ShareTier):
        raise ValueError(f"can_read: {tier!r} is not a ShareTier")  # noqa: TRY004
    return tier >= ShareTier.LIMITED


def can_read_pages(tier: ShareTier) -> bool:
    """The pages are the body of an entry: OBSERVER and OWNER read them, a LIMITED reader sees only
    the whitelist (``LIMITED_FIELDS``) and nothing else, so no page."""
    if not isinstance(tier, ShareTier):
        raise ValueError(f"can_read_pages: {tier!r} is not a ShareTier")  # noqa: TRY004
    return tier >= ShareTier.OBSERVER


def can_edit(tier: ShareTier) -> bool:
    """Only OWNER changes a document. A bare int is refused, as ``can_read`` refuses one."""
    if not isinstance(tier, ShareTier):
        raise ValueError(f"can_edit: {tier!r} is not a ShareTier")  # noqa: TRY004
    return tier >= ShareTier.OWNER


def project(tier: ShareTier, entity_type: EntityType, payload: Mapping) -> dict:
    """What a reader at ``tier`` sees of ``payload``: everything at OBSERVER and OWNER, the
    entity type's whitelist at LIMITED (a key outside it is dropped, a whitelisted key the payload
    lacks is simply absent), nothing at NONE (the caller answers not found).

    Raises ``NoLimitedView`` for LIMITED on a type with no whitelist, so a type added later is
    refused until its whitelist is written, never shown whole.
    """
    if not isinstance(tier, ShareTier):
        raise ValueError(f"project: {tier!r} is not a ShareTier")  # noqa: TRY004
    if not isinstance(entity_type, EntityType):
        raise ValueError(f"project: {entity_type!r} is not an EntityType")  # noqa: TRY004
    if tier >= ShareTier.OBSERVER:
        return dict(payload)
    if tier is ShareTier.LIMITED:
        if entity_type not in LIMITED_FIELDS:
            raise NoLimitedView(entity_type)
        whitelist = LIMITED_FIELDS[entity_type]
        return {k: v for k, v in payload.items() if k in whitelist}
    return {}
