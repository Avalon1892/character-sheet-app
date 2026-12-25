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
