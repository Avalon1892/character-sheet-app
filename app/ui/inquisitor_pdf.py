"""Print live Inquisitor trackers and the Sacred Huntsmaster's companion."""
import json
from app.animal_companion_rules import (
    companion_entry, companion_progression, calculate_companion_statistics,
)
from app.class_feature_systems import resolve_class_feature_modules
from app.content import archetype_entry
from app.martial_book import FOCUS_NONE


def saved(text, default):
    try:
        value = json.loads(text)
    except (ValueError, TypeError):
        return default
    return value if isinstance(value, type(default)) else default


def companion_data(repo, cid, owner):
    record = repo.get_animal_companion(cid)
    entry = companion_entry(record.species_key)
    details = saved(record.details_json, {})
    feats = saved(record.feats_json, [])
    level = record.effective_level_override
    if level is None:
        level = max(1, owner.level + record.effective_level_adjustment)
    stats = calculate_companion_statistics(
        entry, companion_progression(level),
        ability_overrides=saved(record.ability_overrides_json, {}),
        ability_increases=details.get("ability_increases") or {},
        skill_ranks=saved(record.skill_ranks_json, {}), details=details, feats=feats,
    )
    species = (entry or {}).get("name") or details.get("custom_species_name") or "Custom animal"
    return record, stats, species, feats


def phone_companion(repo, cid, snapshot):
    keys = repo.list_class_archetype_keys(cid)
    for owner in snapshot.classes:
        if any(k.endswith(":sacred-huntsmaster") for k in keys.get(owner.id, ())):
            return companion_data(repo, cid, owner)


def card_row(ref, prefix, cells):
    if ref.y+36>745:
        ref.start("Companions")
    width=534//len(cells)
    for i,(label,value) in enumerate(cells):
        x=i*width
        ref.centered(x+width//2,ref.y+10,label.upper(),9,"#14665f",True)
        ref.entry(f"{prefix}_{ref.number}_{ref.y}_{i}",value,x+1,ref.y+13,width-3,19)
        if not ref.nav:
            ref.centered(x+width//2,ref.y+26,str(value),10)
    ref.y+=34


def render_inquisitor(ref, s, calc, companions=False):
    repo, cid = calc.repository, calc.character_id
    owners = [c for c in s.classes if c.preset_key in {"inquisitor", "pathfinder-class:inquisitor"}]
    if not owners:
        return
    by_id = repo.list_class_archetype_keys(cid)
    modules = resolve_class_feature_modules(repo, cid, {
        key: ability.ability_modifier for key, ability in s.abilities.items()
    })
    for owner in owners:
        keys = by_id.get(owner.id, ())
        hunts = any(k.endswith(":sacred-huntsmaster") for k in keys)
        if not hunts and not any(k.endswith(":champion-inquisitor") for k in keys):
            continue
        if not companions:
            names = [(archetype_entry(k) or {}).get("name", k) for k in keys]
            if ref.y > 90:
                ref.start("Special Abilities")
            ref.band(0, ref.y, 535, "    /    ".join(names))
            ref.y += 23
            for i,a in enumerate(a for m in modules if m.class_level_id == owner.id for a in m.resources):
                if a.tracks_uses:
                    label = a.name + (": " + ", ".join(a.choices) if a.choices else "")
                    ref.tracker(label,a.current,a.maximum,0,535,"#14665f",f"Pool{i}")
                    ref.y += 27
                else:
                    ref.section(a.name, ["Active" if a.active else "Inactive"])
                    if a.choices:
                        ref.section("Selected", [", ".join(a.choices)])
            return True
        if not hunts:
            continue
        record, stats, species, feats = companion_data(repo, cid, owner)
        level = stats.progression.level
        ref.start("Companions")
        ref.band(0,ref.y,535,"Animal companion   /   "+(record.name or "Unnamed"))
        ref.y+=22
        def row(*cells):
            card_row(ref,"Animal",cells)
        row(("Species",species),("Size",stats.size),("Level",level),("HD",stats.progression.hit_dice),
            ("Speed"," / ".join(f"{mode} {v}" for mode,v in stats.speeds.items() if v)))
        row(("HP",f"{record.current_hp}/{stats.maximum_hp}"),("Temp",record.temporary_hp),
            ("AC",stats.armor_class),("Touch",stats.touch_ac),("Flat-footed",stats.flat_footed_ac),("Natural",stats.natural_armor))
        row(*[(k[:3],f"{v} ({stats.ability_modifiers[k]:+})") for k,v in stats.ability_scores.items()])
        row(*[(k,v) for k,v in stats.saves.items()],("BAB",stats.base_attack_bonus),("CMB",stats.cmb),("CMD",stats.cmd))
        for a in stats.attacks:
            row(("Natural attack",a.name),("To hit",f"{a.attack_bonus:+}"),("Damage",a.damage))
        for i in range(0,len(stats.skills),5):
            row(*[(a.name,a.total) for a in stats.skills[i:i+5]])
        training = [
            f"Feats ({len(feats)}/{stats.progression.feats}): " + ", ".join(feats),
            "Tricks: " + ", ".join(saved(record.tricks_json, [])),
            ", ".join([*stats.progression.special, *saved(record.special_abilities_json, [])]),
            stats.special_qualities, record.notes,
        ]
        if owner.level >= 3:
            shared = [a.name for a in s.feats if "teamwork" in a.catalog_category.casefold()]
            training.append("Hunter Tactics   /   Teamwork: " + (", ".join(shared) or "______________________"))
        if owner.level >= 4:
            training.append("Animal Focus   /   Aspect: ________________________" +
                ("     Second aspect: ________________________" if owner.level >= 17 else ""))
        ref.band(0,ref.y,535,"Training & abilities")
        ref.y+=21
        for line in filter(None,training):
            for part in ref.wrapped(line,510,10):
                ref.entry(f"Training{ref.y}",part,0,ref.y,534,16)
                if not ref.nav:
                    ref.text(4,ref.y+12,part,10)
                ref.y+=17
