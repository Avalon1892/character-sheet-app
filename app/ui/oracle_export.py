"""Oracle panels shared by the printed, interactive and phone sheets."""
from PySide6.QtGui import QColor

from app.class_choice_rules import resolve_class_choice_slots
from app.class_power_rules import resolve_class_power_sets
from app.content import archetype_entry
from app.traditional_spellcasting import spontaneous_caster_capacities


PURPLE = "#544374"
BLUE = "#295779"


def render_oracle(sheet, snapshot, calc):
    owner = next((c for c in snapshot.classes if c.preset_key in
                  {"oracle", "pathfinder-class:oracle"}), None)
    if not owner:
        return False
    repo, cid = calc.repository, calc.character_id
    sheet.start("Oracle")
    keys = repo.list_class_archetype_keys(cid).get(owner.id, ())
    names = [(archetype_entry(k) or {}).get("name", k) for k in keys]
    sheet.section("Archetypes", ["  /  ".join(names)] if names else [], color=PURPLE)
    sheet.band(0, sheet.y, 535, f"Class choices   /   Level {owner.level}", PURPLE)
    sheet.y += 24
    for slot in resolve_class_choice_slots(repo, cid):
        if slot.class_level_id != owner.id:
            continue
        choices = slot.selected_options
        for choice in choices or (None,):
            title = choice.name if choice else "Not selected"
            for i, line in enumerate(sheet.wrapped(title, 335)):
                if sheet.y > 720:
                    sheet.start("Oracle")
                y = sheet.y
                sheet.p.fillRect(0,y,184,21,QColor("#e9e4f2"))
                sheet.p.fillRect(185,y,350,21,QColor("#f5f3f8"))
                if not i:
                    sheet.text(7,y+14,slot.label,10,PURPLE,True)
                sheet.text(192,y+14,line,11)
                if choice and choice.description:
                    sheet.link(("Oracle",choice.key),185,y,350,21)
                    sheet.oracle_rules[choice.key] = (title,choice.description)
                sheet.y += 22
    sheet.y += 6
    for powers in resolve_class_power_sets(repo,cid):
        if powers.class_level_id != owner.id or powers.key != "oracle-revelations":
            continue
        sheet.band(0,sheet.y,535,f"Revelations   /   {len(powers.selected_options)} of {powers.maximum}",PURPLE)
        sheet.y += 23
        for index, level in enumerate(powers.slot_levels):
            power = powers.selected_options[index] if index < len(powers.selected_options) else None
            for line in sheet.wrapped(power.name if power else "Not selected",450):
                if sheet.y > 720:
                    sheet.start("Revelations")
                sheet.text(7,sheet.y+13,f"LV {level}",10,PURPLE,True)
                sheet.text(61,sheet.y+13,line,11)
                if power and power.description:
                    sheet.link(("Oracle",power.key),0,sheet.y,535,18)
                    sheet.oracle_rules[power.key] = (power.name,power.description)
                sheet.y += 18
    caster = next((c for c in spontaneous_caster_capacities(repo,cid)
                   if c.class_level_id == owner.id),None)
    if not caster:
        return False
    used = {u.spell_level:u.used_count for u in repo.list_spontaneous_slot_uses(cid)
            if u.class_level_id == owner.id}
    dc = 10 + calc.ability_result(caster.casting_ability).ability_modifier + calc.automatic_total("save_dc")
    spells = [a for a in snapshot.spells if a.system != "Sphere"]
    sheet.y += 8
    if sheet.y > 650:
        sheet.start("Oracle spells")
    sheet.band(0,sheet.y,535,"Oracle slots   /   Charisma     •     Spells known" if len(snapshot.classes)==1
               else "Oracle slots   /   Charisma     •     All traditional spells",BLUE)
    sheet.y += 25
    tags = {"oracle-wounds":"Bonus spell", "oracle-mystery":"Mystery / archetype",
            "oracle-curse":"Curse", "oracle-spirit-guide-spirit":"Spirit"}
    for level in sorted(set(range(len(caster.total_slots))) | {s.level for s in spells}):
        known = sorted((s for s in spells if s.level==level),key=lambda s:s.name.casefold())
        if sheet.y > 692:
            sheet.start("Oracle spells")
        sheet.p.fillRect(0,sheet.y,535,25,QColor("#e6eff6"))
        sheet.text(7,sheet.y+16,f"LEVEL {level}",10,BLUE,True)
        if level < len(caster.total_slots):
            if sheet.nav:
                sheet.field(f"OracleDC{level}",65,sheet.y+2,57,20)
                sheet.nav.oracle_dcs[f"OracleDC{level}"] = dc+level
            else:
                sheet.text(71,sheet.y+16,f"DC {dc+level}",11,BLUE,True)
            if level:
                maximum = caster.total_slots[level]
                sheet.tracker("Slots",max(0,maximum-used.get(level,0)),maximum,132,400,BLUE,
                              f"PoolOracle{level}")
            else:
                sheet.text(136,sheet.y+16,"Orisons   /   At will",11,BLUE,True)
        sheet.y += 27
        for spell in known:
            source = next((label for key,label in tags.items() if f":{key}:" in spell.choice),spell.system)
            title = spell.name if spell.enabled else spell.name+" (inactive)"
            for i,line in enumerate(sheet.wrapped(title,350)):
                if sheet.y > 723:
                    sheet.start(f"Spells   /   Level {level}")
                sheet.text(8,sheet.y+13,line,11)
                if not i:
                    sheet.text(370,sheet.y+13,source,10,BLUE,True)
                if spell.notes:
                    sheet.link(("Spell",spell.id),0,sheet.y,535,18)
                sheet.y += 18
        sheet.y += 5
    return True
