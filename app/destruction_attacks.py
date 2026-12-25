"""Standalone touch blasts. Weapon strikes and area shapes are not touch attacks."""
from dataclasses import dataclass

from app.drawback_rules import _single_blast_group, blast_group_label
from app.marvelous_base_powers import DESTRUCTION_BLAST_TYPES


@dataclass(frozen=True)
class Blast:
    key: str
    name: str
    mode: str
    dice: str
    notes: str


def blast_options(spells, level, *, strike=False):
    rows = [s for s in spells if s.school_or_sphere == "Destruction" and s.enabled]
    if not any(s.catalog_category == "Base Sphere" for s in rows):
        return {}, ""
    drawbacks = {s.name.split(" [")[0]: s.choice for s in rows if s.catalog_category == "Drawback"}
    if strike and not any(s.name.split(" (")[0] == "Energy Strike" and s.catalog_category != "Drawback" for s in rows):
        return {}, ""
    if "Soft Blaster" in drawbacks:
        return {}, "Soft Blaster prevents damaging blasts."
    if "Shape Focus" in drawbacks:
        shape = drawbacks["Shape Focus"] or "your chosen blast shape"
        if not strike or shape != "your chosen blast shape" and "energy strike" not in shape.casefold():
            return {}, f"Shape Focus requires {shape}; a standalone touch blast is unavailable."
    if "Uncontrolled Blaster" in drawbacks:
        return {}, "Uncontrolled Blaster requires rolling the blast type with Erratic Blast."
    if level < 1:
        return {}, "A damaging blast requires a positive Destruction caster level."
    focus = drawbacks.get("Energy Focus")
    types = [] if focus is not None else [("base", "Destructive Blast", "bludgeoning", 6, 0)]
    for spell in rows:
        if "(blast type" not in spell.name.casefold():
            continue
        if focus is not None and (not focus or _single_blast_group(spell.name) != blast_group_label(focus)):
            continue
        name = spell.name.split(" (")[0]
        if name in {"Erratic Blast", "Magnifying Blast"}:
            continue
        profile = DESTRUCTION_BLAST_TYPES.get(spell.catalog_key)
        if profile:
            types.append((spell.catalog_key, *profile))
        else:
            sides = 4 if name in {"Incandescent Blast", "Invigorating Blast", "Mana Siphon",
                                  "Radiant Blast", "Razor Blast", "Shattering Blast", "Shock Blast",
                                  "Shrapnel Blast"} else 8 if name == "Searing Blast" else 6
            cost = 2 if name == "Radiation Blast" else int(name in {
                "Blinding Blast", "Disintegrate", "Hurricane Blast", "Invigorating Blast",
                "Paradigm Blast", "Reverberating Blast", "Shock Blast", "Smiting Blast", "Static Blast"})
            types.append((spell.catalog_key or name, name, "", sides, cost))
    if not types:
        return {}, "Energy Focus requires an enabled blast type from the chosen group."
    distance = ("Close", "Medium", "Long")[min(2, sum(s.name.startswith("Extended Range") for s in rows))]
    modes = ["Melee"] if "Destructive Touch" in drawbacks else ["Ranged", "Melee"]
    options = {}
    for key, name, damage, sides, cost in types:
        for mode in modes:
            for boost, count in enumerate(((level+1)//2, max(2, level))):
                ident = f"blast:{mode}:{boost}:{key}"
                label = f"{name} · {mode} · {cost+boost} SP"
                notes = [mode + " touch", "Reach" if mode == "Melee" else distance + " range", damage]
                if strike:
                    notes = ["Energy Strike", "Weapon attack vs. AC", damage]
                if "Aligned Combatant" in drawbacks:
                    alignment = drawbacks["Aligned Combatant"] or "chosen alignment"
                    notes.append(f"No damage to {alignment}; half to neutral; full to opposite")
                options[ident] = Blast(ident, label, mode, f"{count}d{sides}", " · ".join(filter(None, notes)))
    return options, ""


def strike_parts(attack):
    """Keep the original weapon profile and equipment link on the same attack record."""
    from dataclasses import replace
    if not attack.profile_key.startswith("strike:"):
        return attack, ""
    weapon, _, blast = attack.profile_key[7:].partition("|")
    return replace(attack, profile_key=weapon), blast
