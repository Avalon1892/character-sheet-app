"""Editable armor slot for standalone sheets. Preview equipment without saving it."""
from dataclasses import replace

from app.athletics_rules import armored_athlete_reduction, running_multiplier
from app.item_effects import effective_item_state
from app.models import EquipmentItem
from app.rules import _active_armor_components, worn_armor_movement_category
from app.services.character_calculations import CharacterCalculationService


def armor_panel(sheet, calc):
    from app.ui.stats_pdf import TEAL
    items = _active_armor_components(calc.resolved_equipment())
    armor = next((a for a in items if effective_item_state(a) == "armor"), None)
    weight, name = worn_armor_movement_category(items)
    values = (("Name", "Armor", name, 172), ("Type", "Light / Medium / Heavy", weight.title(), 132),
              ("Bonus", "AC bonus", armor.ac_bonus + armor.enhancement_bonus if armor else "", 58),
              ("Cap", "Max Dex", armor.max_dex_bonus if armor else None, 58),
              ("Penalty", "Skill penalty", -abs(armor.armor_check_penalty) if armor else "", 70))
    x = 0
    for key, label, value, width in values:
        sheet.centered(x+width//2, sheet.y+10, label.upper(), 8, TEAL, True)
        sheet.entry("Armor"+key, "" if value is None else value, x+2, sheet.y+13, width-4, 18)
        x += width
    sheet.centered(512, sheet.y+10, "EQUIP", 8, TEAL, True)
    sheet.field("WearArmor", 504, sheet.y+14, 16, 16)
    sheet.y += 39
    load = calc.encumbrance()
    shield = [a for a in items if effective_item_state(a) == "shield"]
    caps = [load.maximum_dexterity, *(a.max_dex_bonus for a in shield)]
    talents = calc.state.martial_talents
    run = any(f.enabled and f.name.strip().lower() == "run" for f in calc.resolved_feats())
    sheet.nav.armor = dict(on=bool(armor), weight=weight, cap=min([1000]+[v for v in caps if v is not None]),
                           load=load.check_penalty, shield=sum(a.armor_check_penalty for a in shield),
                           penalty=armor.armor_check_penalty if armor else 0,
                           runs={w: running_multiplier(talents, w, load.load, run_feat=run)
                                 for w in ("", "light", "medium", "heavy")})
    for key, skill in sheet.nav.skills.items():
        reduction = armored_athlete_reduction(talents, sheet.nav.skill_names[key], skill[2])
        sheet.nav.skills[key] = (*skill, reduction)
    # Compute competing armor bonuses both with and without Unarmored Training.
    for worn, key in ((False, "bare"), (True, "other")):
        preview = CharacterCalculationService(calc.repository, calc.character_id)
        gear = [a for a in preview.state.equipment if effective_item_state(a) != "armor"]
        if worn:
            gear.append(EquipmentItem(-1, "Armor", "Armor", 1, 0, True, 0, "armor", None, state="armor"))
        preview.state = replace(preview.state, equipment=gear)
        sheet.nav.armor[key] = armor_bonus(preview.combat_results())


def armor_bonus(combat):
    return sum(c.value for c in combat["ac"].contributions if c.applied and c.bonus_type == "armor")
