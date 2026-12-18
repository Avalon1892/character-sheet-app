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


def render_inquisitor(ref, s, calc):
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
        names = [(archetype_entry(k) or {}).get("name", k) for k in keys]
        ref.start(f"Inquisitor   /   Level {owner.level}")
        ref.band(0, ref.y, 535, "    /    ".join(names))
        ref.y += 23
        trackers = [a for m in modules if m.class_level_id == owner.id for a in m.resources]
        for a in trackers:
            if a.tracks_uses:
                label = a.name + (": " + ", ".join(a.choices) if a.choices else "")
                ref.tracker(label, a.current, a.maximum, 0, 535, "#14665f")
                ref.y += 27
            else:
                ref.section(a.name, ["Active" if a.active else "Inactive"])
            if a.choices and not a.tracks_uses:
                ref.section("Selected", [", ".join(a.choices)])
        if not hunts:
            continue
        record, stats, species, feats = companion_data(repo, cid, owner)
        level = stats.progression.level
        if ref.y > 400:
            ref.start("Animal companion")
        ref.y += 8
        ref.section("Animal companion   /   " + (record.name or "Unnamed"), [
            f"{species}    /    {stats.size}    /    Level {level}    /    {stats.progression.hit_dice} HD",
            f"HP {record.current_hp}/{stats.maximum_hp}    Temp {record.temporary_hp}    /    AC {stats.armor_class}    Touch {stats.touch_ac}    Flat-footed {stats.flat_footed_ac}    Natural armor +{stats.natural_armor}",
            "     ".join(f"{mode.title()} {v} ft" for mode, v in stats.speeds.items() if v),
        ])
        ref.table(tuple(k.upper() for k in stats.ability_scores), (0,89,178,267,356,445,534),
                  [(tuple(f"{v} ({stats.ability_modifiers[k]:+})" for k,v in stats.ability_scores.items()), FOCUS_NONE)])
        ref.combat_panel({**stats.saves, "cmb": stats.cmb, "cmd": stats.cmd}, stats.base_attack_bonus)
        ref.table(("Natural attacks", "To hit", "Damage"), (0,240,340,530),
                  (((a.name, f"{a.attack_bonus:+}", a.damage), FOCUS_NONE) for a in stats.attacks))
        ref.section("Skills", ["    /    ".join(f"{a.name} {a.total:+}" for a in stats.skills)])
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
        ref.section("Training & abilities", training)
