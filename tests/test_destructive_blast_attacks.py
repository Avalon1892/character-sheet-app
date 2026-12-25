import os
from dataclasses import replace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QWidget
from app.database import CharacterRepository
from app.destruction_attacks import blast_options
from app.models import Spell
from app.services.character_calculations import CharacterCalculationService
from app.ui.dialogs import AttackDialog
from app.ui.live_sheet import range_mentions


def test_range_context():
    text = ("Close the Gap. Medium or heavy load. As long as you can. Within close\r\nrange. "
            "Increase range to medium instead of close. Long-range attacks.")
    assert [m[0] for m in range_mentions(text)] == ["close", "medium", "close", "Long"]


def test_destructive_presets(tmp_path):
    app = QApplication.instance() or QApplication([])
    repo = CharacterRepository(tmp_path / "blast.db")
    cid = repo.create_character("Iris", "Spheres")
    parent = QWidget()
    parent._calculator = lambda: CharacterCalculationService(repo, cid)
    assert not AttackDialog(parent).blasts
    repo.add_spell(cid, "Destruction Sphere", "Sphere", 0, "Destruction", catalog_category="Base Sphere")
    profile = repo.get_casting_profile(cid)
    repo.update_casting_profile(replace(profile, caster_level=3))
    dialog = AttackDialog(parent)
    dialog.preset.setCurrentIndex(dialog.preset.findData("blast:Ranged:0:base"))
    assert dialog.values["damage_dice"] == "2d6"
    assert dialog.values["damage_ability"] is None
    repo.add_attack(cid, **dialog.values)
    attack = repo.list_attacks(cid)[0]
    repo.update_casting_profile(replace(profile, caster_level=5))
    assert parent._calculator().resolve_attack_profile(attack).attack.damage_dice == "3d6"
    repo.add_spell(cid, "Destructive Touch", "Sphere", 0, "Destruction", catalog_category="Drawback")
    assert not parent._calculator().attack_is_visible(attack)
    melee = AttackDialog(parent)
    assert len(melee.blasts) == 2
    melee.preset.setCurrentIndex(melee.preset.findData("blast:Melee:1:base"))
    assert melee.values["damage_dice"] == "5d6"
    assert melee.values["damage_ability"] is None
    assert melee.values["ability"] == "strength"
    assert not melee.attack_type.isEnabled()
    parent.close()
    repo.close()


def test_energy_strike_uses_weapon_and_live_blast(tmp_path):
    from app.services.sheet_presentation import build_character_sheet_snapshot
    app = QApplication.instance() or QApplication([])
    repo = CharacterRepository(tmp_path / "strike.db")
    cid = repo.create_character("Iris", "Spheres")
    parent = QWidget()
    parent._calculator = lambda: CharacterCalculationService(repo, cid)
    repo.add_spell(cid, "Destruction Sphere", "Sphere", 0, "Destruction", catalog_category="Base Sphere")
    profile = repo.get_casting_profile(cid)
    repo.update_casting_profile(replace(profile, caster_level=3))
    assert AttackDialog(parent).preset.findData("energy-strike") == -1
    repo.add_spell(cid, "Energy Strike (blast shape) [strike]", "Sphere", 0, "Destruction",
                   catalog_category="Blast Shape Talent")
    repo.add_attack(cid, "Unarmed Strike", "Melee", "dexterity", 1, "1d3", "dexterity", 1,
                    2, "19-20/x2", "", profile_key="unarmed")
    sword = repo.add_equipment(cid, "Sword", "Weapon", 1, 2, True, 0, "armor", None, "",
                               weapon_damage_dice="1d8", enhancement_bonus=2, state="wielded")
    d = AttackDialog(parent, equipment=repo.list_equipment(cid))
    d.preset.setCurrentIndex(d.preset.findData("energy-strike"))
    assert d.values["ability"] == "dexterity"
    unarmed = repo.add_attack(cid, **d.values)
    d.linked_weapon.setCurrentIndex(d.linked_weapon.findData(sword))
    assert d.values["equipment_id"] == sword
    d.strike_choice.setCurrentIndex(1)
    armed = repo.add_attack(cid, **d.values)
    repo.update_casting_profile(replace(profile, caster_level=5))
    attacks = {a.record.id: a.result for a in build_character_sheet_snapshot(repo, cid).attacks}
    assert attacks[unarmed].attack_bonus == 1
    assert attacks[unarmed].damage_display.endswith("+2 + 3d6")
    assert attacks[armed].attack_bonus == 2
    assert attacks[armed].damage_display == "1d8+2 + 5d6"
    saved = next(a for a in repo.list_attacks(cid) if a.id == armed)
    assert AttackDialog(parent, saved, repo.list_equipment(cid)).values["profile_key"] == saved.profile_key
    parent.close()
    repo.close()


def test_blast_restrictions():
    base = Spell(1, "Destruction Sphere", "Sphere", school_or_sphere="Destruction", catalog_category="Base Sphere")
    focus = replace(base, name="Energy Focus", catalog_category="Drawback", choice="Fire")
    fire = replace(base, name="Searing Blast (blast type, fire)", catalog_category="Blast Type Talent")
    cold = replace(fire, name="Frost Blast (blast type, cold)")
    options, reason = blast_options([base, focus, fire, cold], 5)
    assert not reason and len(options) == 4
    assert {b.dice for b in options.values()} == {"3d8", "5d8"}
    for drawback in ("Shape Focus", "Uncontrolled Blaster [Alienist HB]", "Soft Blaster [3PP]"):
        options, reason = blast_options([base, replace(focus, name=drawback)], 5)
        assert not options and reason
