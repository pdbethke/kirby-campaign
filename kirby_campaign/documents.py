"""The vocabularies of a campaign's documents, and who may create and read them (plan 2b-2, R7).

A campaign holds journal entries, items, scenes and events, and points at them (and at
relationships) from shares and knowledge tiers. Each kind of document has its own vocabulary of
``kind``; ``EntityType`` names the things a share, a knowledge tier or a relationship endpoint can
point at.

Why Enums and not the old free strings: the column comments listed the values and nothing
enforced them (any string was stored). An Enum is the one list, and the service's CHECK is
generated from it.

``EntityType`` is ONE Enum with every member. The old routes used three overlapping sets (shares,
knowledge tiers, relationship endpoints); a subset is named where its rule lives
(``acl.SHAREABLE``, ``investigation.TIERABLE``) and here for relationship endpoints
(``RELATABLE``), each pinned by a test. Alternative rejected: three Enums, which would make the
same ``character`` three different objects.

PURE: the consumer states who is asking and where they stand.
"""
from __future__ import annotations

from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from kirby_campaign.acl import ShareTier


class EntityType(Enum):
    """What a share, a knowledge tier or a relationship endpoint can point at. ``character``
    covers a PC and an NPC alike."""

    CHARACTER = "character"
    JOURNAL_ENTRY = "journal_entry"
    ITEM = "item"
    SCENE = "scene"
    EVENT = "event"
    RELATIONSHIP = "relationship"


#: What a relationship can join. Named from the model's own statement of its endpoints; events
#: and relationships are not among them.
RELATABLE: frozenset[EntityType] = frozenset({
    EntityType.CHARACTER, EntityType.ITEM, EntityType.SCENE, EntityType.JOURNAL_ENTRY,
})


class JournalKind(Enum):
    """What a journal entry is. ``organization`` is deliberately NOT a member: an organisation is
    a Team (created as one), and an entry of that kind is refused."""

    CONCEPT = "concept"
    EVENT_NARRATIVE = "event_narrative"
    PLAYER_NOTE = "player_note"
    BIBLE_CHAPTER = "bible_chapter"
    LORE = "lore"
    HANDOUT = "handout"


class ItemKind(Enum):
    """What an item is. ``artifact`` is the stored value; the others are named by the old model's
    column comment and are kept so a value the code allowed stays one."""

    ARTIFACT = "artifact"
    EQUIPMENT = "equipment"
    FOCUS = "focus"
    TREASURE = "treasure"


class SceneKind(Enum):
    """What a scene is. ``building``, ``region`` and ``historical_location`` are the stored
    values; the others are named by the old model's column comment and by an extraction test
    (``city``)."""

    BUILDING = "building"
    REGION = "region"
    HISTORICAL_LOCATION = "historical_location"
    DUNGEON = "dungeon"
    CITY = "city"
    COSMIC_REALM = "cosmic_realm"
    WILDERNESS = "wilderness"


class EventKind(Enum):
    """What a narrative event is. ``narrative`` and ``state_change`` are the stored values; the
    others are named by the old model's column comment."""

    NARRATIVE = "narrative"
    STATE_CHANGE = "state_change"
    META = "meta"
    RUMOR = "rumor"
    DISCOVERY = "discovery"
    PROMISE = "promise"
    REVELATION = "revelation"


class BodyFormat(Enum):
    """How a journal page's body is written. The old model's column comment named these three;
    ``markdown`` is the only value stored in the real data."""

    MARKDOWN = "markdown"
    HTML = "html"
    PLAINTEXT = "plaintext"


class PageType(Enum):
    """What a journal page is (Foundry's page types, named by the old model's comment); ``text`` is
    the only value stored in the real data."""

    TEXT = "text"
    IMAGE = "image"
    PDF = "pdf"
    VIDEO = "video"


class Strictness(Enum):
    """How closely a real person's or a real event's documented record is followed, from
    ``strict`` through ``moderate`` to ``loose``; ``pure_fiction``: the content is invented and
    follows no record. The four stored values, as the parked kirby-api's ``real_history_strictness``
    column comment names them (the same in kirby/characters/models.py and kirby/teams/models.py);
    the service's CHECK on the stored field is generated from this (plan 2b-3)."""

    STRICT = "strict"
    MODERATE = "moderate"
    LOOSE = "loose"
    PURE_FICTION = "pure_fiction"


class NotCreatable(ValueError):
    """This person may not create a document of this kind."""

    def __init__(self, kind: Enum, *, is_gm: bool, is_active_member: bool):
        self.kind = kind
        self.is_gm = is_gm
        self.is_active_member = is_active_member
        why = ("only the GM and an active member may create anything"
               if not is_active_member else "a player may create only a player note")
        super().__init__(f"{kind.value!r} cannot be created here: {why}")


def _require_bool(owner: str, **values: object) -> None:
    for name, value in values.items():
        if not isinstance(value, bool):
            raise ValueError(f"{owner}: {name} {value!r} is not a bool")  # noqa: TRY004


class BlankTag(ValueError):
    """A tag with nothing in it once trimmed."""


def normalise_tag(tag: str) -> str:
    """The one form of a tag, a document's or a tier's: trimmed and lowercased (the old routes'
    ``strip().lower()``), so 'Paper Clip' and ' paper clip' are one tag. A blank tag is refused
    (``BlankTag``)."""
    if not isinstance(tag, str):
        raise ValueError(f"normalise_tag: {tag!r} is not a str")  # noqa: TRY004
    normal = tag.strip().lower()
    if not normal:
        raise BlankTag("a tag must not be blank")
    return normal


def may_publish(*, is_gm: bool) -> bool:
    """Publishing an entry (and withdrawing it) is the GM's, whatever tier the person holds: a
    published entry reads whole to every active member (``reading_tier``), so the one who releases
    it is the one who runs the table. The old route let any owner-tier writer set it."""
    _require_bool("may_publish", is_gm=is_gm)
    return is_gm


def may_create(kind: JournalKind | ItemKind | SceneKind, *, is_gm: bool,
               is_active_member: bool) -> None:
    """Refuse (``NotCreatable``) a creation this person may not make, else return None.

    The GM creates anything. An active member who is not the GM creates only a ``PLAYER_NOTE``
    (their own account of play); items and scenes, and every other journal kind, are the GM's.
    Anyone else, including a removed or pending member, creates nothing. A spectator is an active
    member here: the role is not stated, so it is not told apart.
    """
    if not isinstance(kind, (JournalKind, ItemKind, SceneKind)):
        raise ValueError(  # noqa: TRY004
            f"may_create: {kind!r} is not a JournalKind, ItemKind or SceneKind")
    _require_bool("may_create", is_gm=is_gm, is_active_member=is_active_member)
    if is_gm:
        return
    if is_active_member and kind is JournalKind.PLAYER_NOTE:
        return
    raise NotCreatable(kind, is_gm=is_gm, is_active_member=is_active_member)


def may_read_relationship(*, is_gm: bool, is_active_member: bool, live_share: bool) -> bool:
    """May this person read a relationship (an edge between two documents)? The GM reads every
    one; an ACTIVE member reads an edge only if the GM shared it with them (a live share, binary:
    an edge has no tiers). Anyone else reads none.

    Standing comes first: a share held by a person who is no longer an active member (removed, or
    waiting) grants nothing, so the row may stay for audit. ``is_secret`` is NOT an input: the old
    routes stored it and read it nowhere, so a secret edge and a plain one are read by the same
    people, the GM and whoever holds a share.
    """
    _require_bool("may_read_relationship", is_gm=is_gm, is_active_member=is_active_member,
                  live_share=live_share)
    return is_gm or (is_active_member and live_share)


def reading_tier(*, tier: ShareTier, is_published: bool, is_active_member: bool) -> ShareTier:
    """The tier a person READS an entry at: ``tier`` (their ``acl.resolve_tier`` answer), raised to
    OBSERVER when the entry is published and they are an ACTIVE member of its campaign.

    Publishing is the GM releasing the entry to the table, so a member reads it whole (the old
    route returned it unprojected), even one with an explicit LIMITED grant; a higher tier is kept.
    Publication gives a non-member nothing: it never reaches beyond the campaign.
    """
    from kirby_campaign.acl import ShareTier  # here, not at the top: ``acl`` imports this module

    if not isinstance(tier, ShareTier):
        raise ValueError(f"reading_tier: tier {tier!r} is not a ShareTier")  # noqa: TRY004
    _require_bool("reading_tier", is_published=is_published, is_active_member=is_active_member)
    if is_published and is_active_member:
        return max(tier, ShareTier.OBSERVER)
    return tier
