"""Real Weapon statements: a GM's sentence is checked, stored records become engine statements."""
import kirby_combat.weapon_groups as engine_weapon_groups
import pytest
from kirby_combat.ammunition import Calibre, WeaponCalibre
from kirby_combat.weapon_groups import WeaponGroup
from kirby_combat.weapons import MoneyAttackSource, RealWeaponSource

from kirby_campaign import (
    CalibreRecord,
    RealWeaponRefused,
    WeaponGroupRecord,
    calibres_in_fight,
    real_weapons,
    state_real_weapon,
    weapon_groups_in_fight,
)

#: Taken at import, before the fixture swaps the module attribute for a synthetic one.
_ENGINE_WF_VOCABULARY = real_weapons.wf_vocabulary


def src(charged: bool, name: str = "Synthetic Gun") -> RealWeaponSource:
    return RealWeaponSource(
        source=MoneyAttackSource(owner_id="o", source_id="P1", name=name,
                                 power_ids=frozenset({"P1"}), money=False),
        charged=charged)


#: A made-up vocabulary. The real one is read from the licensed HERO Designer template, which
#: CI deliberately lacks; these tests check the campaign's own rules (calibre, Charges, refusal),
#: not the template's contents.
SYNTHETIC_WF = "SYNTHETIC_WF"


@pytest.fixture(autouse=True)
def synthetic_vocabulary(monkeypatch):
    monkeypatch.setattr(real_weapons, "wf_vocabulary", lambda: ("OTHER_WF", SYNTHETIC_WF))


def wf() -> str:
    return SYNTHETIC_WF


def test_vocabulary_is_the_engines_single_source():
    """The check reads kirby-combat's `wf_vocabulary`, the same function `check_statement`
    validates against, so a stored group and the fight's refusal cannot disagree."""
    assert _ENGINE_WF_VOCABULARY is engine_weapon_groups.wf_vocabulary


def state(source, **kw):
    args = {"campaign_id": "c1", "character_id": "ravel", "power_id": "P1",
            "wf": wf(), "calibre": None, **kw}
    return state_real_weapon(source, **args)


def test_charged_with_calibre_gives_both_records():
    g, c = state(src(True), calibre="9mm")
    assert g == WeaponGroupRecord("c1", "ravel", "P1", wf())
    assert c == CalibreRecord("c1", "ravel", "P1", "9mm")


def test_calibre_is_stored_as_the_engine_normalises_it():
    _, c = state(src(True), calibre=" 9mm ")
    assert c.calibre == "9mm"


def test_uncharged_without_calibre_gives_group_only():
    g, c = state(src(False))
    assert g.wf == wf() and c is None


def test_wf_outside_vocabulary_refused_naming_power():
    with pytest.raises(RealWeaponRefused, match="Synthetic Gun.*P1.*vocabulary"):
        state(src(False), wf="NOT_A_WF")


def test_charged_without_calibre_refused():
    with pytest.raises(RealWeaponRefused, match="Synthetic Gun.*P1.*needs a calibre"):
        state(src(True))


def test_calibre_on_uncharged_refused():
    with pytest.raises(RealWeaponRefused, match="Synthetic Gun.*P1.*no Charges"):
        state(src(False), calibre="9mm")


def test_blank_calibre_refused():
    with pytest.raises(RealWeaponRefused, match="Synthetic Gun.*P1"):
        state(src(True), calibre="   ")


def gr(campaign="c1", char="ravel", power="P1", w="X"):
    return WeaponGroupRecord(campaign, char, power, w)


def cr(campaign="c1", char="ravel", power="P1", cal="9mm"):
    return CalibreRecord(campaign, char, power, cal)


def test_groups_filtered_to_campaign_and_character():
    recs = [gr(campaign="c2"), gr(char="bokor"), gr()]
    assert weapon_groups_in_fight(recs, campaign_id="c1", character_id="ravel") == (
        WeaponGroup("P1", "X"),)


def test_groups_sorted_by_power_id_whatever_input_order():
    recs = [gr(power="P2"), gr(power="P1")]
    out = weapon_groups_in_fight(recs, campaign_id="c1", character_id="ravel")
    assert [g.weapon_id for g in out] == ["P1", "P2"]
    assert out == weapon_groups_in_fight(reversed(recs), campaign_id="c1", character_id="ravel")


def test_calibres_filtered_sorted_and_typed():
    recs = [cr(power="P2", cal="12ga"), cr(campaign="c2"), cr(char="bokor"), cr(power="P1")]
    out = calibres_in_fight(recs, campaign_id="c1", character_id="ravel")
    assert out == (WeaponCalibre("P1", Calibre("9mm")), WeaponCalibre("P2", Calibre("12ga")))


def test_empty_calibre_string_raises_value_error():
    with pytest.raises(ValueError):
        calibres_in_fight([cr(cal="")], campaign_id="c1", character_id="ravel")


def test_no_records_gives_empty_tuples():
    assert weapon_groups_in_fight([], campaign_id="c1", character_id="ravel") == ()
    assert calibres_in_fight([], campaign_id="c1", character_id="ravel") == ()
