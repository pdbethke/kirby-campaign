from datetime import datetime, timezone

import pytest

from kirby_campaign import CampaignNotes, CharacterKnowledge, KnowledgeSource, knowledge_of

BOOK = KnowledgeSource(kind="book", citation="Invented Villains p.12",
                       text="Glasswing despises cowards and never strikes a fleeing foe.")
NOTES = CampaignNotes(text="In our campaign she owes the heroes a life debt.", revision=3,
                      updated_at=datetime(2026, 10, 12, tzinfo=timezone.utc))


def test_book_only():
    k = knowledge_of(character_id="c1", name="Glasswing", book=BOOK, notes=None)
    assert k == CharacterKnowledge("c1", "Glasswing", (BOOK,))


def test_notes_only_cite_their_revision_and_date():
    k = knowledge_of(character_id="c1", name="Glasswing", book=None, notes=NOTES)
    (src,) = k.sources
    assert (src.kind, src.citation, src.text) == ("campaign", "campaign notes r3, 2026-10-12",
                                                  NOTES.text)


def test_campaign_notes_come_after_the_book():
    k = knowledge_of(character_id="c1", name="Glasswing", book=BOOK, notes=NOTES)
    assert [s.kind for s in k.sources] == ["book", "campaign"]


def test_nothing_known_is_none():
    assert knowledge_of(character_id="c1", name="Glasswing", book=None, notes=None) is None


@pytest.mark.parametrize("text", ["", "   "])
def test_blank_notes_are_nothing(text):
    blank = CampaignNotes(text=text, revision=1, updated_at=NOTES.updated_at)
    assert knowledge_of(character_id="c1", name="Glasswing", book=None, notes=blank) is None


def test_a_book_source_must_say_book():
    wrong = KnowledgeSource(kind="campaign", citation="x", text="y")
    with pytest.raises(ValueError, match="book"):
        knowledge_of(character_id="c1", name="Glasswing", book=wrong, notes=None)


def test_knowledge_is_never_empty():
    with pytest.raises(ValueError, match="at least one source"):
        CharacterKnowledge("c1", "Glasswing", ())
