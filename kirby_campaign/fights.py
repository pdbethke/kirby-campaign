"""Who may do what in a fight: declare for a combatant, watch, read the seats' decisions (plan 3
Task 6; lifted from the old fight routes' guards, Q7 and Q10).

PURE: the consumer states each fact (whether the actor holds GM in the fight's campaign, whether
they are an operator of its org, their Zitadel ``sub``, their membership) and asks. Org tenancy is
the consumer's: nobody outside the campaign's org is ever asked about here.

**Operators count as the GM** in every rule below, as they do in the one GM check the campaign
service already makes (an operator of the campaign's org passes it). The rules take ``is_operator``
separately so a caller states it rather than folding it into ``is_gm`` by hand.
"""
from __future__ import annotations

from kirby_campaign._checks import require_bool, require_text
from kirby_campaign.campaign_roles import FightPurpose, may_fight_in
from kirby_campaign.seating import Controller


def may_declare(*, is_gm: bool, is_operator: bool, actor_sub: str, player_sub: str | None,
                controller: Controller) -> bool:
    """May ``actor_sub`` declare this combatant's actions (its Phase, its orders, its answer to an
    out-of-turn question)?

    Only a ``PLAYER``-controlled combatant takes declarations at all: a seat answers for every
    other one, so nobody declares for it, the GM included. For a player's combatant: the GM (or an
    operator) may declare for anybody; anyone else only for the combatant whose ``player_sub``
    is theirs. ``player_sub`` None is a combatant no player was named for: the GM's alone.

    This is the OWNERSHIP half of a declaration; whether the declared action is legal is the
    engine's.
    """
    require_bool("may_declare", is_gm=is_gm, is_operator=is_operator)
    require_text("may_declare", actor_sub=actor_sub)
    if player_sub is not None:
        require_text("may_declare", player_sub=player_sub)
    if not isinstance(controller, Controller):
        raise ValueError(f"may_declare: controller {controller!r} is not a Controller")  # noqa: TRY004
    if controller is not Controller.PLAYER:
        return False
    if is_gm or is_operator:
        return True
    return player_sub is not None and actor_sub == player_sub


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
