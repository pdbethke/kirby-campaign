"""Who may do what in a fight: declare for a combatant, watch, advance it, read the seats'
decisions and the standing orders (plan 3 Task 6, lifted from the old fight routes' guards, Q7
and Q10; plan 3b items 12 and 30, Peter 2026-12-22).

PURE: the caller states each fact (whether the actor holds GM in the fight's campaign, whether
they are an operator of its org, the identity provider's subject for the actor and for the
combatant's player, their membership) and asks. Org tenancy is the caller's: nobody outside the
campaign's org is ever asked about here.

**Operators count as the GM** in every rule below, as they do in the operator rule of the one GM
check (an operator of the campaign's org passes it). The rules take ``is_operator`` separately so
a caller states it rather than folding it into ``is_gm`` by hand.
"""
from __future__ import annotations

from enum import Enum

from kirby_campaign._checks import require_bool, require_text
from kirby_campaign.campaign_roles import FightPurpose, may_fight_in
from kirby_campaign.seating import Controller


class DeclareRefusal(Enum):
    """Why a declaration is refused. Two different answers on purpose: one is "not yours", the
    other "nobody declares for this combatant", and a caller says them differently."""

    #: The actor holds no GM, is not an operator and is not the combatant's player.
    NOT_YOURS = "not_yours"
    #: The actor may declare for the combatant, but a seat (not a player) answers for it, so a
    #: declaration would be dropped rather than honoured. Refused, not dropped.
    A_SEAT_ANSWERS = "a_seat_answers"
    #: The combatant is his player's, but on proxy: his own Phase is the proxy's, so a Phase
    #: declared for him would be dropped. Refused, not dropped: the player switches off first.
    #: Answered only by ``phase_declare_refusal`` (player-AI-proxy final review I1).
    ON_PROXY = "on_proxy"


def declare_refusal(*, is_gm: bool, is_operator: bool, actor_sub: str, player_sub: str | None,
                    controller: Controller) -> DeclareRefusal | None:
    """Why ``actor_sub`` may not declare this combatant's actions (its Phase, its orders, its answer
    to an out-of-turn question), or None when they may.

    Asked in the old order of a declaration: ownership first, then the controller. Ownership: the
    GM (or an operator) may declare for anybody; anyone else only for the combatant whose
    ``player_sub`` is theirs (``player_sub`` None is a combatant no player was named for: the
    GM's alone); otherwise ``NOT_YOURS``. Then only a ``PLAYER``-controlled combatant takes a
    declaration at all; for any other a seat answers, the GM included: ``A_SEAT_ANSWERS``. So a
    stranger asking about a seat's combatant hears ``NOT_YOURS``, and learns nothing of who
    controls it.

    This is the OWNERSHIP half of a declaration; whether the declared action is legal is the
    engine's.
    """
    require_bool("declare_refusal", is_gm=is_gm, is_operator=is_operator)
    require_text("declare_refusal", actor_sub=actor_sub)
    if player_sub is not None:
        require_text("declare_refusal", player_sub=player_sub)
    if not isinstance(controller, Controller):
        raise ValueError(f"declare_refusal: controller {controller!r} is not a Controller")  # noqa: TRY004
    if not (is_gm or is_operator or (player_sub is not None and actor_sub == player_sub)):
        return DeclareRefusal.NOT_YOURS
    if controller is not Controller.PLAYER:
        return DeclareRefusal.A_SEAT_ANSWERS
    return None


def phase_declare_refusal(*, is_gm: bool, is_operator: bool, actor_sub: str,
                          player_sub: str | None, controller: Controller,
                          on_proxy: bool) -> DeclareRefusal | None:
    """Why ``actor_sub`` may not declare this combatant's OWN Phase, or None when they may.

    ``declare_refusal`` first (ownership, then the controller: a stranger hears ``NOT_YOURS``
    whatever the fighter is), then the proxy: a fighter ``on_proxy`` has his Phases chosen by the
    proxy, and nothing reads a declaration for him, so one is refused ``ON_PROXY`` for everybody,
    the GM included (player-AI-proxy final review I1, coordinator ruling: no silent substitution).

    ONLY THE PHASE. An answer to an out-of-turn question and standing orders ask
    ``declare_refusal``, which takes no proxy fact: the player may still answer the question his
    fighter was asked, and his standing orders sit over the proxy (spec precedence 1).
    """
    require_bool("phase_declare_refusal", on_proxy=on_proxy)
    refusal = declare_refusal(is_gm=is_gm, is_operator=is_operator, actor_sub=actor_sub,
                              player_sub=player_sub, controller=controller)
    if refusal is not None:
        return refusal
    if on_proxy:
        return DeclareRefusal.ON_PROXY
    return None


def may_watch(*, purpose: FightPurpose | None, is_gm: bool, is_operator: bool,
              membership_active: bool) -> bool:
    """May this person watch a fight in a campaign (Q10)?

    A story campaign's fight (``purpose`` None): its GM, operators and its active members. A fight
    in the Arena or in Test fights: exactly whoever ``campaign_roles.may_fight_in`` admits to
    start one there, so who may watch and who may fight in a fight campaign cannot drift apart.
    """
    if purpose is not None and not isinstance(purpose, FightPurpose):
        raise ValueError(f"may_watch: purpose {purpose!r} is not a FightPurpose or None")
    require_bool("may_watch", is_gm=is_gm, is_operator=is_operator,
                 membership_active=membership_active)
    # Watching a story fight is deliberately its own rule (Q10), not may_fight_in's: the two agree
    # today, and a change to who may START a story fight must not silently change who may watch.
    if purpose is None:
        return is_gm or is_operator or membership_active
    return may_fight_in(purpose=purpose, is_operator=is_operator, is_gm=is_gm,
                        membership_active=membership_active)


def may_read_decisions(*, is_gm: bool, is_operator: bool) -> bool:
    """May this person read a fight's seat decisions, with their reasons and the reviewer's
    objections (Q7)? The campaign's GM and operators. Whether a player may read a villain's reasons
    is a metagaming question not yet decided; opening it later is a widening, never a leak to take
    back."""
    require_bool("may_read_decisions", is_gm=is_gm, is_operator=is_operator)
    return is_gm or is_operator


def may_advance(*, purpose: FightPurpose | None, is_gm: bool, is_operator: bool,
                membership_active: bool, actor_sub: str, creator_sub: str) -> bool:
    """May ``actor_sub`` advance a fight (step it a Phase, or run it)? The campaign's GM, an
    operator (anywhere, as in ``campaign_roles.may_fight_in``), or the fight's creator while they
    are still admitted to the campaign.

    Why the creator: plan 3 Task 10's D3 lets an active member (or anyone in the org, in the Arena)
    create a fight, and a creator who could not advance it would hold a dead fight. Why "still
    admitted" (coordinator ruling 2026-12-22): a creator removed from a story campaign is refused.
    The admission is ``may_fight_in``'s own, asked of the actor's facts (``purpose``,
    ``membership_active``), so who may advance their fight and who may start one cannot drift
    apart. ``creator_sub`` is the subject the caller stored when the fight was created; it is never
    inferred from a participant (a creator need not be seated in their own fight).

    Org tenancy, and whether the actor may see the fight at all, is the caller's check first.
    """
    if purpose is not None and not isinstance(purpose, FightPurpose):
        raise ValueError(f"may_advance: purpose {purpose!r} is not a FightPurpose or None")
    require_bool("may_advance", is_gm=is_gm, is_operator=is_operator,
                 membership_active=membership_active)
    require_text("may_advance", actor_sub=actor_sub, creator_sub=creator_sub)
    if is_gm or is_operator:
        return True
    return actor_sub == creator_sub and may_fight_in(
        purpose=purpose, is_operator=is_operator, is_gm=is_gm,
        membership_active=membership_active)


def may_read_orders(*, is_gm: bool, is_operator: bool, actor_sub: str,
                    player_sub: str | None) -> bool:
    """May ``actor_sub`` read one fighter's standing orders? The campaign's GM and operators read
    every fighter's; a player reads the orders of a fighter they play (``player_sub``, the
    fighter's player, None for a fighter no player was named for: the GM's alone).

    Reading an OPPONENT's orders is refused (Peter's item 12, coordinator ruling 2026-12-22): it is
    metagaming, the same reason the seats' decisions are the GM's (``may_read_decisions``, Q7).
    Who plays a fighter is the ownership half of ``declare_refusal``: a player reads back exactly
    the orders they may set.
    """
    require_bool("may_read_orders", is_gm=is_gm, is_operator=is_operator)
    require_text("may_read_orders", actor_sub=actor_sub)
    if player_sub is not None:
        require_text("may_read_orders", player_sub=player_sub)
    return is_gm or is_operator or (player_sub is not None and actor_sub == player_sub)
