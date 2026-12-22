"""Alteration options projected from effective learned talents, not from rules prose."""
import re
from app.rules import SIZE_AC_MODIFIERS, total_bab
from app.models import ABILITIES
from app.attack_profiles import scale_damage_dice

# Land speed, natural armor before CL scaling, default attack, physical limbs, qualities.
FORMS = {
    "Animalistic": (40, 2, "Bite", "HLLLL", "Scent"),
    "Anthropomorphic": (30, 0, "", "HAALL", "Hands, speech, Int 6 minimum"),
    "Aquan": (5, 2, "Bite", "HT", "Darkvision 60 ft, aquatic"),
    "Avian": (20, 2, "Talons", "HLLWW", "Darkvision 60 ft"),
    "Dragon": (40, 2, "Bite", "HLLLLT", "Darkvision 60 ft, speech"),
    "Elemental": (20, 2, "Slams", "HAALL", "Darkvision 60 ft, mutable limbs"),
    "Object": (20, 2, "Slam", "", "Darkvision 60 ft"),
    "Ooze": (20, 4, "Acid slam", "", "Amorphous, no extra attacks"),
    "Orb": (5, 0, "Slam", "H", "Speech, float, smaller for Stealth"),
    "Plant": (20, 4, "Slams", "AA", "Darkvision 60 ft, plant"),
    "Serpentine": (40, 2, "Bite", "HT", "Low-light vision"),
    "Subterranean": (30, 2, "Bite", "HLLLL", "Darkvision 60 ft, tremorsense 20 ft"),
    "Vermin": (30, 2, "Bite", "HLLLLLL", "Darkvision 60 ft"),
}
PACKAGES = {"Elemental": ("Air", "Earth", "Fire", "Water"),
            "Ooze": ("Amoeba", "Gelatinous Cube", "Jelly", "Pudding"),
            "Serpentine": ("Constrictor", "Poisonous")}

# Separate the selectable traits from the transformation itself. Non-numeric
# abilities remain named reminders; they are not attack or save modifiers.
TRAITS = {
    "Alteration Sphere": "Darkvision 60 ft|Low-light vision|Claws|Bite|Gore|Slams|Pincers",
    "Animalistic": "Land speed|Scent|Hooves|Sprint|Sticky Tongue",
    "Anthropomorphic": "Gift of Hands|Gift of Mind|Gift of Speech",
    "Aquan": "Amphibious|Aquatic Tail|Blindsense (water)|Ink Jet|Jet|Keen Scent|Shock",
    "Avian": "Talons|Wings|Wing attacks|Hover|Improved Maneuverability|Wingover",
    "Dragon": "Affinity for Treasure|Breath Weapon|Double breath range|Draconic Resistances|Warding Scales",
    "Elemental": "Air Mastery|Burn|Earth Mastery|Elemental Empowerment|Air movement|Earth movement|Fire movement|Water movement|Elemental Resistance|Water Mastery|Whirlwind",
    "Object": "Construct Plating|Freeze|Luminescence|Material Weapons|Spell Resistance",
    "Ooze": "Acidic Body|Acidic Nature|Engulf|Fluid Body",
    "Orb": "Aura of Fascination|Beam|Float",
    "Plant": "Barkskin|Pollen|Rigid Body|Sporepod|Strong Roots|Thorn Spray",
    "Serpentine": "Death Roll|Serpentine Tail|Strangle|Swallow Whole",
    "Subterranean": "Burrow|Tremorsense 20 ft|Armor Shredder|Burrowing Charge|Tunneling",
    "Vermin": "Climb|Poison|Web",
    "Agile": "Dodge|Evasion|Initiative|Uncanny Dodge",
    "Animal Mind": "Bestial Mind",
    "Adaptive Physicality": "Appealing Visage|Assimilate Tool|Hyperexpressive Biology",
    "Additional Limbs": "Extra arm|Secondary arms|Prehensile tail|Tail slap|Stinger|Extra legs|Extra head",
    "Bestial Reflexes": "Lunge|Leaping Attack|Pounce|Trample",
    "Bestial Spirit": "Ferocity|Rend|Roar|Speak with Animals|Trip",
    "Bully": "Powerful Charge|Push/Pull",
    "Extreme Adaptation": "Altitude Immunity|Breathless|Endure Weather|Pressure Immunity",
    "Giant Traits": "Giant Fortitude|Rock Catching|Rock Throwing",
    "Odiferous": "Inured|Nauseating Spray",
    "Perfect Imitation": "Camouflage|Vocal Mimicry",
    "Powerful Limbs": "Powerful Arms|Powerful Claws|Powerful Legs",
    "Prickly": "Piercing Tail|Razor Claws|Spines|Launch spines",
    "Tentacles": "Constrict|Grab|Tentacle Attack",
    "Vitality": "Fast Healing|Glow of Health|Sleepless",
    "Aberrant Body": "Acid Spit|Gibbering|Many Eyes|Mucus|Roper Strands",
    "Cosmic Body": "Cosmic Form|Spirit's Reach|Shadow Blend|Spiritual Touch|Ethereal",
    "Fey Body": "Fey Skin|Wild Empathy|Woodland Stride",
    "Muensterous Traits": "Cheese Body|Dangerously Cheesy|Spray Fondue|Holey",
    "Outsider Body": "Anarchic Form|Axiomatic Form|Celestial Form|Fiendish Form|Angel Body|Daemon Body|Inevitable Body|Protean Body",
    "Protean Mastery": "Belated Shift|Close Wounds|Lycanthropic Hide|Shift Organs",
    "Undead Body": "Undead Form|Undead Resistances|Undead Skin|Blood Drain|Fear Aura|Incorporeal",
    "Star-Spawn Body": "Impossible Geometries|Unspeakable Presence|Overwhelming Mind|Starflight",
}
# Number, Medium damage die, secondary.
ATTACKS = {"Bite": (1, 6, False), "Gore": (1, 6, False), "Claws": (2, 4, False),
           "Slam": (1, 6, False), "Acid slam": (1, 6, False), "Talons": (2, 4, False),
           "Slams": (2, 4, False), "Pincers": (2, 6, True), "Hooves": (2, 4, True),
           "Wing attacks": (2, 4, True), "Tail slap": (1, 6, True), "Stinger": (1, 4, False),
           "Tentacle Attack": (1, 4, True), "Spines": (1, 6, True)}


def _learned(spells):
    names = {}
    for spell in spells:
        if not spell.enabled or spell.system != "Sphere" or spell.school_or_sphere.casefold() != "alteration":
            continue
        name = spell.name.split(" [")[0].split(" (")[0].removesuffix(" Transformation")
        names[name] = spell.id
    return names


def available_forms(spells):
    known = _learned(spells)
    return [name for name in FORMS if name in known]


def validate_forms(forms):
    if not isinstance(forms, dict):
        raise ValueError("Invalid transformation list.")
    for key, form in forms.items():
        if (not isinstance(key, str) or not key.startswith("custom:") or not isinstance(form, dict)
                or not isinstance(form.get("name"), str) or not 1 <= len(form["name"].strip()) <= 26
                or form["name"].casefold().strip() in {"blank", "blank transformation"}
                or type(form.get("meld")) is not bool
                or not isinstance(form.get("actions"), list) or len(form["actions"]) > 4
                or any(not isinstance(a,str) or len(a)>42 for a in form["actions"])
                or any(type(form.get(k)) is not int or not -99 <= form[k] <= 99 for k, _, _ in ABILITIES)
                or any(type(form.get(k)) is not int or not 0 <= form[k] <= 999 for k in ("speed","armor"))):
            raise ValueError("Invalid transformation profile.")


def weapon_dice(profile, states):
    """The exported damage already accounts for the character's original size."""
    sizes = profile["sizes"]
    medium = sizes.index("Medium")
    targets = [sizes[max(0, min(len(sizes)-1, medium+i-profile["size"]))] for i in range(len(sizes))]
    dice = {match[0] for row in states for key, value in row.items()
            if key.startswith("Damage") and (match := re.match(r"\d+d\d+", str(value)))}
    return {d: [scale_damage_dice(d, target) for target in targets] for d in dice}


def alteration_model(s, calc):
    known = _learned(s.spells)
    if "Fleshwarper" in known:
        known = {}
    forms = {name: FORMS[name] for name in FORMS if name in known}
    custom = calc.repository.export_forms(calc.character_id)
    if not known and not custom:
        return None
    stats = s.sphere_statistics.get("Alteration", s.casting)
    size = s.details.size
    sizes = list(SIZE_AC_MODIFIERS)
    groups = {}
    options = {}

    def add(group, label, **data):
        key = "Shift" + str(len(options))
        options[key] = dict(label=label, **data)
        groups.setdefault(group, []).append(key)

    for name in forms:
        for variant in PACKAGES.get(name, ("",)):
            add("Forms", f"{name} / {variant}" if variant else name, form=name, variant=variant)
    for key, item in custom.items():
        forms[key] = (item["speed"], item["armor"], "", "HAALL", "Custom form")
        add("Forms", item["name"], form=key, variant="")
    for name in TRAITS:
        if known and (name == "Alteration Sphere" or name in known):
            for label in TRAITS[name].split("|"):
                add(name, label)
    if "Size Change" in known:
        for target in sizes:
            if target != size and (target not in ("Fine", "Gargantuan", "Colossal") or "Size Mastery" in known):
                add("Size Change", target, size=sizes.index(target))
    ac = s.combat["ac"].contributions
    def bonus(kind):
        return sum(c.value for c in ac if c.applied and c.bonus_type == kind)
    return dict(options=options, groups=groups, known=known, forms=forms, custom=custom,
                dice={d: [scale_damage_dice(d, target) for target in sizes] for d in ("1d4","1d6","2d6")},
                attacks=ATTACKS, size=sizes.index(size), sizes=sizes, modifiers=list(SIZE_AC_MODIFIERS.values()),
                extra=sum(k in known for k in ("Greater Changes","Extreme Changes")), requiresForm="Beast Soul" in known,
                cl=stats.caster_level-s.casting.caster_level, dc=stats.save_dc-s.casting.save_dc,
                bab=total_bab(calc.resolved_classes()), natural=bonus("natural armor"),
                initiative=max([0]+[c.value for c in s.combat["initiative"].contributions
                                    if c.applied and c.bonus_type == "competence"]),
                meld=sum(c.value for c in ac if c.applied and c.source.startswith("Equipped:")
                         and c.bonus_type in ("armor", "shield")),
                encCap=calc.encumbrance().maximum_dexterity,
                finesse=any(f.enabled and f.name == "Weapon Finesse" for f in calc.state.feats))
