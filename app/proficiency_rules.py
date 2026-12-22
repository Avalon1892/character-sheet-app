"""Character proficiency ledger. Grants belong to their source, never to inventory."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
import re

from app.archetype_rules import archetype_choice_selections_from_records
from app.class_proficiencies import resolved_proficiencies
from app.content import archetype_entry, class_entry, martial_entries


@dataclass(frozen=True)
class Grant:
    source: str
    weapons: str = ""
    armor: str = ""
    notes: str = ""
    class_id: int | None = None
    original: tuple[str, str] | None = None


def _key(name):
    return name.casefold().replace("’", "'").split(" [")[0].strip()


def _lists(weapons="", armor=""):
    return weapons, armor


_FEATS = {
    "simple weapon proficiency": _lists("Simple weapons"),
    "shield proficiency": _lists(armor="Shields (except tower shields)"),
    "tower shield proficiency": _lists(armor="Tower shields"),
    "improvisational focus": _lists("Improvised weapons"),
    "improvised weapon proficiency": _lists("Improvised weapons"),
    "siege engineer": _lists("Siege engines"),
    "firearm proficiency": _lists("Firearms (except siege weapons)"),
}
for weight in ("light", "medium", "heavy"):
    for label in (f"armor proficiency, {weight}", f"{weight} armor proficiency", f"armor proficiency ({weight})"):
        _FEATS[label] = _lists(armor=weight.title() + " armor")

_TRAITS = {
    "arodenite sword training": "Longsword",
    "shoanti tattoo": "Earth breaker, klar, Shoanti bolas",
    "varisian tattoo": "Bladed scarf, starknife",
}

# A weapon treated as martial is NOT itself a proficiency.
_RACE = {
    "spirit of the waters": "Longspear, trident, net",
    "jininese weapon mastery": "Fighting fan, tonfa",
    "master tinker": "Personally crafted weapons",
    "body thorns": "Armor spikes",
    "princely": "Rapier",
    "drow-trained": "Hand crossbow, rapier, shortsword",
    "chain fighter": "Flail, heavy flail",
    "city-raised": "Whip, longsword",
    "deep jungle": "Blowgun",
    "pit boss": "Whip",
    "swordtrained": "Swordlike weapons",
    "lashvine": "Whip, scorpion whip",
}

_DISCIPLINES = {
    "archery bash": _lists("Bow, crossbow or firearm as an improvised melee weapon"),
    "caber toss": _lists("Thrown cabers"),
    "double weapon training": _lists("Melee double weapons (except firearms)"),
    "firearm proficiency": _FEATS["firearm proficiency"],
    "mechanical training": _lists("Battle wrench, all crossbows (including exotic)"),
    "monk weapon training": _lists("All monk weapons"),
    "rock toss": _lists("Thrown rocks"),
    "shield training": _lists("All shield bashes", "Shields, tower shields"),
}

# Only direct grants, not prerequisites, descriptions of targets or possible options.
_DIRECT = re.compile(
    r"(?:^|[.\n;]\s*|additionally, |benefit: |at \d+(?:st|nd|rd|th) level, )"
    r"(?:you (?:also )?(?:gain proficiency|are (?:considered )?proficient)"
    r"|(?:he|she|the [\w-]+|a [\w-]+|an [\w-]+) gains proficiency)"
    r" (?:in|with) ([^.\n;]+)", re.I)
_ARMOR = re.compile(r"^(?:(?:light|medium|heavy) (?:armor|armour|shields?)|bucklers?|(?:tower )?shields?)(?:$| \()", re.I)


def _grant_text(text):
    """Bounded adapter for published grants that only have a rules paragraph."""
    weapons, armor = [], []
    for clause in _DIRECT.findall(text):
        clause = re.split(r", and (?:may|can|gain|receive|are) ", clause, flags=re.I)[0]
        if re.search(r"\b(?:if|while|unless|until|your|chosen|this|that|one of|selected|intricacies|or)\b", clause, re.I):
            continue
        clause = clause.replace("as well as the ", "").replace("light and medium armor", "light armor and medium armor")
        clause = clause.replace("all simple and martial weapons", "simple weapons, martial weapons")
        for value in re.split(r",\s*(?:and )?|\s+and ", clause):
            value = re.sub(r"^(?:with )?(?:(?:the|all) )+", "", value.strip(), flags=re.I)
            if value.casefold() in {"it", "its use", "weapon"}:
                continue
            if value and len(value) < 70 and " feat" not in value:
                destination = armor if _ARMOR.match(value) else weapons
                destination.append(value if destination else value[:1].upper() + value[1:])
    return ", ".join(dict.fromkeys(weapons)), ", ".join(dict.fromkeys(armor))


@lru_cache(maxsize=1)
def _discipline_rules():
    return {_key(e["name"]).split(" (discipline)")[0]: e["description"]
            for e in martial_entries("Equipment") if "(discipline)" in e["name"]}


def _discipline(name, choice, count):
    if name == "custom training":
        return _lists(choice or "Choose weapons in the talent editor")
    if name in _DISCIPLINES:
        return _DISCIPLINES[name]
    rules = _discipline_rules()[name]
    if count > 1 and name in ("gladiator training", "dwarven heritage", "ninjutsu training"):
        rules = "You gain proficiency with " + rules.rsplit("gain proficiency with ", 1)[-1]
    weapons, armor = _grant_text(rules)
    if name == "ninjutsu training" and count > 1:
        weapons += ", katana (one-handed)"
    else:
        restriction = re.search(r"may wield the (.+?) (?:as a two-handed|,?but only as two-handed)", rules.replace(", but", " but"))
        if restriction:
            weapons += f", {restriction[1]} (two-handed only)"
    return weapons, armor


def _feat(name, choice):
    if name == "ancestral weapon mastery" and choice == "Proficiency":
        return _lists("Racial weapons")
    match = re.fullmatch(r"(exotic|martial|modified) weapon proficiency(?:\s*[\(:]\s*([^)]+)\)?)?", name)
    if match:
        weapon = choice or match[2] or "Choose a weapon in the feat editor"
        return _lists(f"Modified {weapon}" if match[1] == "modified" else weapon)
    return _FEATS.get(name)


def _trait(name, choice):
    if name == "well-balanced blade":
        return _lists(f"{choice} (one-handed)" if choice else "Choose a weapon in the trait editor")
    if name == "regional recluse" and choice.casefold() == "ilsurian":
        return _lists(armor="Light shields")
    if name == "heirloom weapon" and choice.lower().startswith("proficiency:"):
        weapon = choice.partition(":")[2].strip()
        return _lists(f"{weapon} (heirloom only)" if weapon else "")
    if name in _TRAITS:
        return _lists(_TRAITS[name])


def _feature(name, description, racial):
    key = _key(name)
    if racial:
        if key == "weapon familiarity":
            match = re.search(r"proficient with (.+?)(?:,? and treat |\.|$)", description, re.I)
            return _lists(match[1]) if match else None
        if key in _RACE:
            return _lists(_RACE[key])
        if "weaponplay" in key:
            return _lists("Simple weapons, martial weapons")
        return None
    if key in ("weapon and armor proficiency", "proficiencies", "weapon and armor proficiencies",
               "weapon proficiency", "armor proficiency"):
        return None  # The resolved class row already accounts for exchanges.
    if key == "armored marauder":
        return _lists(armor="Heavy armor")
    if key in ("medium armor", "heavy armor") and "gains proficiency with" in description.casefold():
        return _lists(armor=key.capitalize())
    if key == "sword bond" and "gains proficiency" in description.casefold():
        return _lists("Bonded blade (simple or martial only)")
    if key == "arcane bond" and "sword binder" in description.casefold():
        return _lists("Bonded sword")
    if key == "arcane gun" and "exotic weapon proficiency" in description.casefold():
        return _lists("Firearms")
    if key in ("favored weapon", "faithful") and "proficient with" in description.casefold():
        return _lists("Deity's favored weapon")
    if key == "constructed limb":
        return _lists("Constructed limb")
    if key == "vajra":
        return _lists("Personal vajras")
    if key == "shield of truth":
        return _lists(armor="Shield created by Shield of Truth")
    if key == "skill at arms":
        return _lists("Martial weapons", "Heavy armor")
    if key == "wooden weapon":
        return _lists("Wooden weapon created by this revelation")
    if key == "martial weapon proficiency":
        return _lists("One martial weapon (record choice manually)")
    if key in ("combat specializations", "smithing insight", "prowess"):
        return None  # Catalog of options, not an actual selection.
    return _feat(key, "") or _grant_text(description[:600])


def proficiency_grants(repository, state, features):
    """features: active, level-gated (name, description, source, racial) tuples."""
    cid = state.character_id
    archetypes = repository.list_class_archetype_keys(cid)
    selections = repository.list_class_feature_selections(cid)
    overrides = {x.class_level_id: x for x in repository.list_proficiency_adjustments(cid)}
    rows = []
    for level in state.classes:
        selected = [a for k in archetypes.get(level.id, ()) if (a := archetype_entry(k))]
        weapons, armor = resolved_proficiencies(
            class_entry(level.preset_key) or {}, selected,
            archetype_choice_selections_from_records(selections, level.id))
        original = (", ".join(weapons) or "None", ", ".join(armor) or "None")
        override = overrides.get(level.id)
        title = level.class_name + "".join(f" · {a['name']}" for a in selected)
        if level.class_name == "Aeronaut Captain":
            original = (_FEATS["firearm proficiency"][0], original[1])
        elif level.class_name == "Forest Lord":
            original = (_discipline("tribal training", "", 1)[0], original[1])
        if override:
            rows.append(Grant(title + " · Edited", override.weapons, override.armor,
                              override.notes, level.id, original))
        else:
            rows.append(Grant(title, *original, class_id=level.id, original=original))
    manual = repository.manual_proficiencies(cid)
    if manual.weapons or manual.armor or manual.notes:
        rows.append(Grant("Manual", manual.weapons, manual.armor, manual.notes))

    def add(source, grant):
        if grant and any(grant):
            rows.append(Grant(source, *grant))

    for name, description, source, racial in features:
        grant = _feature(name, description, racial)
        key = _key(name)
        if key in ("costume proficiency", "arcane armor") and "armor proficiency" in description.casefold():
            threshold = 11 if key == "costume proficiency" else 16
            heavy = any(c.preset_key.split(":")[-1] == "bard" and c.level >= threshold for c in state.classes)
            grant = _lists(armor="Medium armor, Heavy armor" if heavy else "Medium armor")
        elif key == "celestial armor" and "heavy armor proficiency" in description.casefold():
            if any(c.preset_key.split(":")[-1] == "oracle" and c.level >= 11 for c in state.classes):
                grant = _lists(armor="Heavy armor")
        add(f"{source} · {name}", grant)
    for label, records, lookup in (("Feat", state.feats, _feat), ("Trait", state.traits, _trait)):
        for record in records:
            if record.enabled:
                grant = lookup(_key(record.name), record.choice)
                add(f"{label} · {record.name}", grant or _grant_text(record.notes))

    counts = Counter()
    training = []
    for talent in (*state.martial_talents, *state.magic_talents):
        if not talent.enabled or getattr(talent, "system", "Sphere") != "Sphere":
            continue
        name = _key(talent.name).split(" (discipline)")[0]
        sphere = getattr(talent, "sphere", "") or getattr(talent, "school_or_sphere", "")
        source = f"{sphere or 'Talent'} · {talent.name}"
        if talent.id < 0:
            source += " · Temporary"
        if name == "armor training" and sphere.casefold() in ("", "equipment"):
            training.append(source)
        elif name in _discipline_rules() and sphere.casefold() in ("", "equipment"):
            counts[name] += 1
            add(source, _discipline(name, talent.choice, counts[name]))
        elif name == "tech sphere":
            add(source, _lists("Gadgets you create"))
        elif name == "throw bash":
            add(source, _lists(armor="Throwing shields"))
        elif talent.catalog_category not in ("Base Sphere", "Drawback"):
            add(source, _grant_text(talent.notes))
    for source in training:
        light = any(re.search(r"\blight armou?r\b", row.armor, re.I) for row in rows)
        add(source, _lists(armor="Medium armor, Heavy armor" if light else "Light armor, Medium armor"))
    return tuple(dict.fromkeys(rows))
