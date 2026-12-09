"""Real Weapon statements as a campaign stores them, and as one fight is handed them.

In a realistic-ammunition campaign the GM states, per Real Weapon a character
bought with points, its Weapon Familiarity group and (for a gun with Charges)
its calibre. A campaign keeps one record per statement. The engine reads
`kirby_combat.weapon_groups.WeaponGroup` and `kirby_combat.ammunition.WeaponCalibre`
at the start of a fight; this module is the one place a stored record becomes
those, and the one place a statement is checked, so kirby-api maps rows onto
the records and never re-implements either.

WHY HERE AND NOT IN THE ENGINE. A record knows its campaign; the engine must
not (same direction as `rulings.py`). The checks that need only the weapon
and the closed WF vocabulary live here because they run when the GM speaks,
before any fight exists; the engine re-validates at fight start regardless.

`state_real_weapon` is the GM's act, one function for an AI GM and a human
one alike. It stores nothing: it returns the records for the caller to keep.

No defaults, no coercion: a bad statement raises `RealWeaponRefused` naming
the power and what to fix.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from kirby_combat.ammunition import Calibre, WeaponCalibre
from kirby_combat.weapon_groups import WeaponGroup, wf_vocabulary
from kirby_combat.weapons import RealWeaponSource


@dataclass(frozen=True)
class WeaponGroupRecord:
    """One stored WF statement. ``power_id`` is the key the campaign stores
    the weapon under (kirby-api passes the HD ID of the purchase)."""

    campaign_id: str
    character_id: str
    power_id: str
    wf: str


@dataclass(frozen=True)
class CalibreRecord:
    """One stored calibre statement, for a Real Weapon with Charges."""

    campaign_id: str
    character_id: str
    power_id: str
    calibre: str


class RealWeaponRefused(ValueError):
    """A statement the GM may not make; the message names the power and the fix."""


def weapon_groups_in_fight(
    records: Iterable[WeaponGroupRecord], *, campaign_id: str, character_id: str,
) -> tuple[WeaponGroup, ...]:
    """The engine WF statements for one character in one campaign.

    Only that campaign's and that character's records count: statements are a
    table's, never shared across campaigns. Order is stable by ``power_id`` so
    a replay folds the same rows the same way whatever order the database
    returned them in.
    """
    mine = [r for r in records
            if r.campaign_id == campaign_id and r.character_id == character_id]
    mine.sort(key=lambda r: r.power_id)
    return tuple(WeaponGroup(r.power_id, r.wf) for r in mine)


def calibres_in_fight(
    records: Iterable[CalibreRecord], *, campaign_id: str, character_id: str,
) -> tuple[WeaponCalibre, ...]:
    """The engine calibre statements for one character in one campaign.

    Same selection and order as `weapon_groups_in_fight`. An empty calibre
    name raises ValueError from the engine's `Calibre`; it is not repaired.
    """
    mine = [r for r in records
            if r.campaign_id == campaign_id and r.character_id == character_id]
    mine.sort(key=lambda r: r.power_id)
    return tuple(WeaponCalibre(r.power_id, Calibre(r.calibre)) for r in mine)


def state_real_weapon(
    source: RealWeaponSource, *, campaign_id: str, character_id: str,
    power_id: str, wf: str, calibre: str | None,
) -> tuple[WeaponGroupRecord, CalibreRecord | None]:
    """Check the GM's statement for one Real Weapon and return the records to store.

    Refuses a ``wf`` outside `wf_vocabulary()`, a charged weapon with no
    calibre, a calibre on a weapon with no Charges (a blade holds no
    ammunition), and a calibre the engine's `Calibre` rejects. Stores nothing.
    """
    name = f"{source.source.name!r} ({power_id})"
    # wf_vocabulary is the engine's single source; check_statement validates against it too.
    vocabulary = wf_vocabulary()
    if wf not in vocabulary:
        raise RealWeaponRefused(
            f"{name}: {wf!r} is not a Weapon Familiarity group; state one from the "
            f"vocabulary: {', '.join(vocabulary)}")
    if source.charged and calibre is None:
        raise RealWeaponRefused(
            f"{name}: a gun with Charges needs a calibre; state the cartridge it fires")
    if not source.charged and calibre is not None:
        raise RealWeaponRefused(
            f"{name}: it has no Charges and holds no ammunition; leave the calibre out")
    group = WeaponGroupRecord(campaign_id, character_id, power_id, wf)
    if calibre is None:
        return group, None
    try:
        engine_name = Calibre(calibre).name
    except ValueError as e:
        raise RealWeaponRefused(f"{name}: {e}; state the cartridge's name") from e
    # Store the engine's normalised (stripped) name: the row equals what the engine compares.
    return group, CalibreRecord(campaign_id, character_id, power_id, engine_name)
