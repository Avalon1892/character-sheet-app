"""Display-only supplements for omissions in the sphere page imports.

Sources: each entry's source_url (spheresofpower.wikidot.com/<sphere slug>).
Match the original paragraph so revised catalogs do not acquire duplicate rules.
"""

SKILLS = {
    "Alchemy": "Craft (alchemy)", "Athletics": "the skill associated with your package",
    "Gladiator": "Intimidate", "Scout": "Stealth", "Scoundrel": "Sleight of Hand",
    "Trap": "Craft (traps)", "Warleader": "Diplomacy",
}

ASSOCIATED = {
    "Open Hand": "Improved Unarmed Strike", "Boxing": "Improved Unarmed Strike",
    "Brute": "Improved Unarmed Strike", "Wrestling": "Improved Unarmed Strike",
    "Sniper": "Precise Shot",
}


def introduction(sphere, text):
    if sphere in SKILLS and "5 ranks per additional talent" not in text:
        yield (f"Skill training: Gain 5 ranks in {SKILLS[sphere]}, plus 5 per additional {sphere} talent, "
               "up to your Hit Dice. You may retrain existing ranks immediately unless the grant is temporary.")
        if sphere == "Athletics":
            yield ("Leap and Run: With both packages, add half your BAB as a competence bonus "
                   "to Acrobatics instead of retraining those ranks twice.")
    if sphere == "Sniper" and text.startswith("Associated Feat:\n"):
        yield "Precise Shot: Ignore the usual –4 penalty for shooting or throwing into melee."
    if sphere == "Equipment" and text.startswith("Some talents are marked"):
        yield "Training: When you gain this sphere, choose one Equipment talent for free."


RESTORE = {
    "If restoring mind, this accomplishes all of the following:":
        "Mind: Remove dazzled and staggered. Reduce fear by one step: panicked → frightened → shaken → clear.",
    "If restoring body, this accomplishes all of the following:":
        "Body: Remove battered. Reduce exhaustion to fatigue or clear fatigue. Reduce nausea to sickened or clear sickened.",
    "If restoring soul, this:":
        "Soul: Heal 1d4 ability damage to a single ability of your choice.",
}


def supplement(sphere, line):
    """Fill missing list items and lookup tables immediately after their introductions."""
    if sphere == "Conjuration" and line == "Companion Features":
        yield "Companion progression"
        yield ("CL", "HD", "BAB", "Skills", "Feats", "Natural AC", "Good", "Poor", "Special")
        for level in range(1, 41):
            hd = (3 * level + 3) // 4
            special = {2: "Evasion", 6: "Devotion", 9: "Multiattack", 14: "Improved evasion"}.get(level, "—")
            if level in (5, 10, 15, 21, 26, 31, 37):
                special = "+1 ability"
            yield (str(level), str(hd), f"+{hd}", str(hd), str((hd+1)//2), f"+{hd//2}",
                   f"+{2 + hd//2}", f"+{hd//3}", special)
    if sphere == "Mana" and line.startswith("Choose one of the following effects to apply to the area"):
        yield ("Chaotic Rewiring: Randomize targeted sphere effects among eligible allies or enemies in the area, "
               "keeping the original side but ignoring range for allies. At CL 10, targets can switch sides. "
               "Area centers within Shuffle move in a random direction (1d8) by 10 ft. + 5 ft. per 4 CL.")
        yield ("Elemental Rewiring: Convert one energy damage type into another. Choose from acid, cold, "
               "electricity and fire; add sonic at CL 7 and force at CL 12.")
    if sphere == "Destruction" and line == "Blast Type Groups":
        yield "An unmodified blast is its own group. Modified blasts use the groups indicated by their blast types."
        from app.content import magic_entries
        from app.drawback_rules import blast_group_label
        groups = {}
        for entry in magic_entries("Destruction"):
            name, marker, tags = entry["name"].partition(" (blast type, ")
            if marker:
                for tag in tags.partition(")")[0].split(","):
                    groups.setdefault(blast_group_label(tag), []).append(name)
        yield ("Group", "Catalog blasts")
        for group, names in sorted(groups.items()):
            yield (group, ", ".join(sorted(set(names))))
    for prefix, rows in CHARTS.get(sphere, {}).items():
        if line.startswith(prefix):
            for row in rows.strip().splitlines():
                yield tuple(row.strip().split("|"))


# Numeric lookups and short examples from the corresponding sphere's base ability.
CHARTS = {
    "Mind": {
        "Note: Some Mind sphere abilities allow": """
        Example request|Paladin|Bear
        Very simple|Heal an injured traveler|Catch a fish
        Basic|Guard a bystander|Stand down
        Unusual|Overlook petty theft|Tolerate a stranger in the den
        Against nature|Betray allies|Allow cubs to be taken""",
    },
    "Divination": {
        "A magical aura lingers": """
        CL|Aura|Dim aura lasts
        1–5|Faint|1d6 rounds
        6–11|Moderate|1d6 minutes
        12–20|Strong|1d6 × 10 minutes
        21+|Overwhelming|1d6 days""",
        "Divine Shapechanger:": """
        HD or state|Aura|Lingers
        Polymorphed|Dim|1 round
        ≤ 1|Faint|1d6 rounds
        2–4|Moderate|1d6 minutes
        5–10|Strong|1d6 × 10 minutes
        11+|Overwhelming|1d6 days""",
        "Divine Alignment:": """
        Aligned source|None|Faint|Moderate|Strong|Overwhelming
        Creature (HD)^|≤4|5–10|11–25|26–50|51+
        Undead (HD)|—|≤2|3–8|9–20|21+
        Outsider (HD)|—|≤1|2–4|5–10|11+
        Cleric^^ or paladin (level)|—|1|2–4|5–10|11+
        Spell or item (CL)|≤5|6–10|11–15|16–20|21+""",
        "Divine Fate:": """
        Colors|Result
        Red + blue|Purple
        Yellow + blue|Green
        Yellow + red|Orange
        All three|White""",
        "Divine Density:": """
        Density|Example|Aura
        Weightless|Feathers|Faint
        Light|Snow|Moderate
        Dense|Iron|Strong
        Superdense|Lead|Overwhelming""",
        "Divine Life:": """
        HP remaining|Wounds|Aura
        Dead|Dead|None
        0 or less|Disabled|Dim
        Below 25%|Critical|Faint
        25–50%|Wounded|Moderate
        50–75%|Grazed|Strong
        75% or more|Healthy|Overwhelming""",
    },
    "Creation": {
        "A DC 15 Appraise check reveals the object": """
        Material|Hardness|HP per inch
        Paper, rope, cloth|0|2
        Ice|0|3
        Glass|1|1
        Hide or leather|2|5
        Wood|5|10
        Stone|8|15
        Steel or iron|10|30
        Mithral|15|30
        Adamantine|20|40""",
        "Falling Weapons": """
        Weapon|Size relative to wielder
        Needle or shuriken|−4 categories
        Dagger or ammunition|−3 categories
        Light|−2 categories
        One-handed|−1 category
        Two-handed|Same size""",
        "As a standard action, you may spend a spell point to create a non-magical": """
        Size|Min CL|Max lb.|Fall damage
        Small|1|25|1d6
        Medium|2|125|1d8
        Large|4|625|2d6
        Huge|8|3,125|3d6
        Gargantuan|16|15,625|4d6
        Colossal|32|78,125|5d6
        Colossal+|64|390,625|6d6""",
    },
    "Telekinesis": {
        "As a standard action, you can use telekinesis": """
        CL|Lift size|Average weight
        1|Diminutive|1 lb.
        3|Tiny|5 lb.
        5|Small|25 lb.
        8|Medium|125 lb.
        11|Large|625 lb.
        15|Huge|3,125 lb.
        20|Gargantuan|8 tons
        25|Colossal|39 tons
        30|Colossal+|195 tons
        40|Colossal++|977 tons
        50|Colossal+++|4,883 tons""",
        "On a successful hit, the target and the Bludgeon": """
        Size|Bludgeon damage
        Fine|1
        Diminutive|1d2
        Tiny|1d3
        Small|1d4
        Medium|1d6
        Large|1d8
        Huge|2d6
        Gargantuan|3d6
        Colossal|4d6""",
    },
    "Illusion": {
        "The more complex an illusion is": """
        Example|Additional talents
        A solid-feeling wall|Illusionary Touch
        A grove|Complex Illusion
        A fighting guard|Illusionary Sound and Illusionary Touch
        A meal someone eats|Illusionary Odor and Illusionary Touch
        Attacking horde|Complex Illusion, Illusionary Sound and Illusionary Touch""",
        "As a standard action, you may spend a spell point to create an illusion": """
        CL|Max size|Cube side
        1|Medium|5 ft.
        3|Large|10 ft.
        5|Huge|15 ft.
        8|Gargantuan|20 ft.
        11|Colossal|30 ft.
        15|Colossal+|45 ft.
        20|Colossal++|70 ft.
        25|Colossal+++|100 ft.
        30|Colossal++++|150 ft.
        40|Colossal+++++|225 ft.
        50|Colossal++++++|340 ft.
        60|Colossal+++++++|500 ft.""",
    },
    "Nature": {
        "The branch has a Strength score equal": """
        Branch (hardness 5)|Size mod|Slam|Reach|AC / HP
        Small|−1|1d4|5 ft.|8 / 2
        Medium|0|1d6|5 ft.|7 / 5
        Large|+1|1d8|10 ft.|6 / 15
        Huge|+2|2d6|15 ft.|5 / 50
        Gargantuan|+4|3d6|20 ft.|4 / 150
        Colossal|+8|4d6|30 ft.|3 / 500""",
        "In place of animating a branch": """
        Tree|Medium branches|Large branches|Huge branches
        Huge|1d4|—|—
        Gargantuan|3d4|1d4|—
        Colossal|9d4|3d4|1d4""",
        "Affect Fire:": """
        Min CL|Fire size|Damage/round|Square
        1|Fine|1|½ ft.
        1|Diminutive|1d3|1 ft.
        1|Tiny|1d6|2.5 ft.
        3|Small|2d6|5 ft.
        5|Medium|3d6|5 ft.
        8|Large|4d6|10 ft.
        11|Huge|5d6|15 ft.
        15|Gargantuan|6d6|20 ft.
        20|Colossal|7d6|30 ft.
        25|Colossal+|8d6|50 ft.
        30|Colossal++|9d6|70 ft.
        35|Colossal+++|10d6|100 ft.""",
        "While this effect is instantaneous and thus cannot be dispelled, ore": """
        Min CL|Earth cube|Ore size|Damage|Max weight
        1|1 ft.|Fine|1|0.8 lb.
        1|5 ft.|Diminutive|1d2|1 lb.
        1|10 ft.|Tiny|1d3|8 lb.
        2|25 ft.|Small|1d4|60 lb.
        4|50 ft.|Medium|1d6|500 lb.
        8|75 ft.|Large|1d8|4,000 lb.
        16|125 ft.|Huge|2d6|16 tons
        32|350 ft.|Gargantuan|3d6|125 tons
        64|500 ft.|Colossal|4d6|2,500 tons""",
    },
    "Weather": {
        "Other Weather Effects": """
        Severity|Aridity|Ash / Vog|Fallout
        1|None|None|None
        2|Dry|Light|Light
        3|Very dry|Moderate|Moderate
        4|Parched|Heavy|Heavy
        5|Drought|Very heavy|Very heavy
        6|Sere|Suffocating|Withering
        7|Desiccating|Smothering|Irradiating""",
        "The following is a description of all the different effects": """
        Severity|Wind|Cold|Heat|Precipitation
        1|Light|Cool|Cool|None
        2|Moderate|Chilled|Warm|Mist
        3|Strong|Cold|Hot|Light / fog
        4|Severe|Severe|Severe|Moderate
        5|Windstorm|Extreme|Extreme|Heavy
        6|Hurricane|Arctic|Burning|Flash flood
        7|Tornado|Killing|Boiling|Great flood""",
    },
    "Alteration": {
        "While assuming a creature’s form with": """
        Creature|Relevant talents
        Aberration|Aberrant Body, Tentacles
        Aquatic animal or magical beast|Aquan Transformation
        Avian animal or magical beast|Avian Transformation
        Burrowing animal or magical beast|Subterranean Transformation
        Four-legged animal or magical beast|Animalistic Transformation
        Serpentine animal or magical beast|Serpentine Transformation
        Swarm|Swarm Shape
        Construct|Object Transformation
        Dragon|Dragon Transformation
        Humanoid|Anthropomorphic Transformation
        Fey|Fey Body
        Aligned outsider|Outsider Body
        Elemental outsider|Elemental Transformation
        Ooze|Ooze Transformation
        Plant|Plant Transformation
        Undead|Undead Body
        Vermin or similar magical beast|Vermin Transformation""",
    },
}
