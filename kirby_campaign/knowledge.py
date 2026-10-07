"""What is known about a character beyond its build (spec 2026-10-07).

Two tiers, like `tiers.effective`: the book entry is true of the character
DEFINITION in every campaign; campaign notes are true of one campaign's
INSTANCE. Pure: no database, no model. Callers build both halves.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal


@dataclass(frozen=True)
class CampaignNotes:
    """The GM's notes on a character in one campaign; the latest revision."""
    text: str
    revision: int
    updated_at: datetime


@dataclass(frozen=True)
class KnowledgeSource:
    kind: Literal["book", "campaign"]
    citation: str
    text: str


@dataclass(frozen=True)
class CharacterKnowledge:
    character_id: str
    name: str
    sources: tuple[KnowledgeSource, ...]

    def __post_init__(self) -> None:
        if not self.sources:
            raise ValueError("CharacterKnowledge needs at least one source; "
                             "nothing known is None, not an empty knowledge")


def knowledge_of(*, character_id: str, name: str, book: KnowledgeSource | None,
                 notes: CampaignNotes | None) -> CharacterKnowledge | None:
    """The book entry, then the campaign notes (latest revision). None when
    neither says anything."""
    sources: list[KnowledgeSource] = []
    if book is not None:
        if book.kind != "book":
            raise ValueError(f"the book source must have kind 'book', not {book.kind!r}")
        sources.append(book)
    if notes is not None and notes.text.strip():
        sources.append(KnowledgeSource(
            kind="campaign",
            citation=f"campaign notes r{notes.revision}, {notes.updated_at.date().isoformat()}",
            text=notes.text))
    if not sources:
        return None
    return CharacterKnowledge(character_id=character_id, name=name, sources=tuple(sources))
