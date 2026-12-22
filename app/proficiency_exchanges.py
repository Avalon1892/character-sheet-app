"""Reviewed fallback exchanges for imported features without class_modifications.

Keys include the owning class because archetype names are not unique.
Only the specified categories change; None means retain the inherited list.
"""
S = ("Simple weapons",)
M = S + ("Martial weapons",)
L = ("Light armor",)
LM = L + ("Medium armor",)
B = L + ("Bucklers",)
SH = "Shields (except tower shields)"
FAVORED = "Deity's favored weapon"
DIVINE = S + (FAVORED,)

PACKAGES = {
    "alchemist:gun-chemist": (S + ("Firearms",), L),
    "barbarian:true-primitive": (("Battleaxe", "Blowgun", "Club", "Greatclub", "Handaxe",
                                  "Longspear", "Shortspear", "Sling", "Spear"),
                                 ("Hide armor", "Bone armor", "Bone shields")),
    "barbarian:wildborn": (("Simple weapons craftable from bone, stone or wood",), ("Leather armor", "Hide armor")),
    "bard:dragon-herald": (S, L),
    "bard:filidh": (None, ("Light nonmetal armor", "Wooden shields (except tower shields)")),
    "bard:geisha": (S + ("One monk weapon of choice",), ()),
    "bard:juggler": (S + ("Martial thrown weapons",), L),
    "bard:lotus-geisha": (S + ("Butterfly sword", "Fighting fan", "Iron brush", "Sai", "Shortbow", "Shuriken"), None),
    "brawler:shield-champion": (S + ("Shields as weapons",), L + (SH,)),
    "cavalier:daring-champion": (M, LM + ("Bucklers",)),
    "cavalier:first-mother-s-fang": (M + ("One exotic melee and one exotic ranged weapon of choice",), None),
    "cavalier:spellscar-drifter": (M + ("Whip", "Firearms"), L),
    "cleric:ecclesitheurge": (("Club", "Dagger", "Heavy crossbow", "Light crossbow", "Quarterstaff"), ()),
    "cleric:mendevian-priest": (DIVINE, LM + ("Heavy armor", SH)),
    "fighter:child-of-acavna-and-amaznen": (S + ("Martial weapons except two-handed",), LM + ("Heavy armor", SH)),
    "fighter:unarmed-fighter": (M + ("All monk weapons",), L),
    "gunslinger:clockstopper": (S + ("Firearm chosen through Gunsmith",), L),
    "magus:spire-defender": (("Light and one-handed simple and martial weapons",
                              "One light or one-handed exotic melee weapon with disarm or trip"), None),
    "monk:harrow-warden": (S + ("Klar", "Rapier", "Short sword", "Starknife"), None),
    "monk:menhir-guardian": (("Club", "Dagger", "Dart", "Quarterstaff", "Sickle", "Shortspear", "Sling", "Spear"), None),
    "monk:monk-of-the-empty-hand": (("Shuriken",), None),
    "monk:softstrike-monk": (("Aklys", "Bolas", "Club", "Light flail", "Light mace", "Nunchaku",
                              "Quarterstaff", "Sap", "Sling", "Monk weapons dealing bludgeoning damage"), None),
    "paladin:holy-gun": (M + ("Firearms",), L),
    "paladin:virtuous-bravo": (None, LM + ("Bucklers",)),
    "prodigy:chromamancer": (S, L + (SH,)),
    "eliciter:proclaimer-cs": (S, L),
    "rogue:gun-smuggler": (S + ("One-handed firearms", "Rapier", "Sap", "Short sword", "Sword cane"), None),
    "samurai:brawling-blademaster": (M + ("Katana", "Wakizashi"), L),
    "slayer:bounty-hunter": (M + ("Aklys", "Bolas", "Dan bong", "Lasso", "Net"), B + ("Light shields",)),
    "slayer:toxic-sniper": (S + ("Firearms",), L),
    "warpriest:mantis-zealot": (M + ("Sawtooth sabre",), L),
    "warpriest:proselytizer": (DIVINE, LM + (SH,)),
    "armorist:lingchi-warrior": (("Simple and martial melee weapons", "One exotic melee weapon of choice"), L + (SH,)),
    "armorist:warden": (None, ("Light and medium nonmetal armor", "Nonmetal shields (except tower shields)")),
    "hedgewitch:entropic-sage": (S + ("Two monk weapons of choice",), ()),
    "mageknight:divine-lariat": (M + ("Lasso",), LM),
    "mageknight:dustbringer": (S + ("Monk weapons",), L),
}
for keys, package in (
    ("paladin:time-knight ranger:temporal-trapper agent:cutthroat courser:wildspeaker envoy:officer-cs "
     "mageknight:marshal-controller mastermind:ambuscader theorist:tactical-innovator", (S, B)),
    ("cleric:tech-priest inquisitor:soldier-of-the-gods warpriest:bastion-of-conviction", (DIVINE, B)),
    ("cavalier:beast-rider cavalier:oceanrider cavalier:qadiran-horselord fighter:sensate fighter:ustalavic-duelist", (M, LM + (SH,))),
    ("cavalier:wave-rider fighter:swarm-fighter", (M, LM)),
    ("fighter:aquanaut paladin:pearl-seeker", (None, LM)),
    ("cavalier:hussar cleric:cardinal slayer:stygian-slayer", (None, L)),
    ("occultist:extemporaneous-channeler rogue:makeshift-scrapper", (S, None)),
    ("monk:sohei ranger:nirmathi-irregular armorist:soaring-blade mageknight:kinetic-scourge", (M, L)),
):
    PACKAGES.update(dict.fromkeys(keys.split(), package))


ADJUSTMENTS = {
    "alchemist:fire-bomber": dict(add_weapons=["Torches (simple)"]),
    "barbarian:feral-gnasher": dict(remove_weapons=["martial"], add_weapons=["Greatclub"], remove_armor=["Medium armor"]),
    "bard:dawnflower-dervish": dict(remove_weapons=["Rapier", "Whip"], add_weapons=["Scimitar"]),
    "bard:dervish-dancer": dict(remove_weapons=["Rapier", "Whip"], add_weapons=["Scimitar", "Kukri"]),
    "cavalier:musketeer": dict(remove_armor=["Heavy armor"], add_weapons=["Firearms"]),
    "cavalier:saurian-champion": dict(remove_armor=["Medium armor", "Heavy armor"]),
    "cleric:separatist": dict(remove_weapons=["Favored Weapon"]),
    "druid:aerie-protector": dict(remove_weapons=["Scimitar", "Scythe"], add_weapons=["Javelin", "Shortbow"], remove_armor=["Medium armor"]),
    "druid:supernaturalist": dict(remove_armor=LM),
    "druid:tempest-druid": dict(add_weapons=["Trident"]),
    "bloodrager:hag-riven": dict(remove_weapons=["martial"]),
    "rogue:toxic-talon": dict(remove_weapons=["Hand Crossbow"], add_weapons=["Blowgun"]),
    "fighter:cad": dict(remove_armor=["Medium armor", "Heavy armor", "Tower shields"]),
    "gunslinger:musket-master": dict(remove_weapons=["Firearms"], add_weapons=["Two-handed firearms"]),
    "gunslinger:pistolero": dict(remove_weapons=["Firearms"], add_weapons=["One-handed firearms"]),
    "magus:iron-ring-striker": dict(remove_weapons=["martial"]),
    "monk:far-strike-monk": dict(add_weapons=["Thrown weapons"]),
    "monk:zen-archer": dict(add_weapons=["Longbow", "Shortbow", "Composite longbow", "Composite shortbow"]),
    "ninja:mask-of-the-living-god": dict(add_weapons=["Bolas", "Sap", "Whip"]),
    "ranger:abendego-diver": dict(remove_armor=["Shields"], add_weapons=["Harpoon", "Net"]),
    "slayer:deliverer": dict(add_weapons=[FAVORED]),
    "slayer:time-stalker": dict(remove_armor=["Shields", "Bucklers"]),
    "warpriest:sixth-wing-bulwark": dict(add_armor=["Tower shields"]),
    "witch:tatterdemalion": dict(add_weapons=["Bolas", "Net", "Whip"]),
    "agent:blackpowder-slayer": dict(add_weapons=["Firearms except siege weapons"]),
    "agent:erudite-pugilist": dict(remove_armor=L),
}
for keys, change in (
    ("barbarian:armored-hulk bloodrager:steelblood", dict(add_armor=["Heavy armor"])),
    ("barbarian:sea-reaver barbarian:urban-barbarian cleric:angelfire-apostle druid:sky-druid mageknight:resizer",
     dict(remove_armor=["Medium armor"])),
    ("cavalier:emissary cavalier:qabarat-outrider", dict(remove_armor=["Heavy armor"])),
    ("fighter:dragoon fighter:unbreakable", dict(remove_armor=["Tower shields"])),
    ("fighter:gladiator fighter:tactician fighter:viking fighter:fracture", dict(remove_armor=["Tower shields", "Heavy armor"])),
):
    ADJUSTMENTS.update(dict.fromkeys(keys.split(), change))


PACKAGES.update({
    "druid:ancient-guardian": (("Club", "Dart", "Quarterstaff", "Shortspear", "Sling", "Spear",
                                "Wild shape natural attacks", "No primarily metal weapons"), None),
    "occultist:silksworn": (S, ()),
})
for key in ("cleric:evangelist", "cleric:herald-caller", "cleric:roaming-exorcist"):
    ADJUSTMENTS[key] = dict(remove_armor=["Medium armor", "Shields"])


def proficiency_exchange(archetype, weapons, armor):
    key = ":".join(archetype.get("key", "").split(":")[-2:]).replace("barbarian-unchained:", "barbarian:")
    if key in PACKAGES:
        w, a = PACKAGES[key]
        return dict(mode="replace", weapons=weapons if w is None else w, armor=armor if a is None else a)
    return ADJUSTMENTS.get(key)
