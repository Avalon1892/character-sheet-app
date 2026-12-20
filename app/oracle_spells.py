"""Oracle bonus spells, keyed by archetype and Oracle class level."""

# Fixed substitutions from the bundled archetype entries. Unlisted levels
# retain the chosen mystery. Player-selected lists are not fixed grants.
REPLACEMENTS = {
    "community-guardian": {2:"Bless Water", 4:"Consecrate", 6:"Remove Disease", 10:"Hallow", 12:"Heroes' Feast"},
    "divine-numerologist": {10:"Prying Eyes", 12:"Numerological Evocation", 14:"Arcane Sight, Greater", 16:"Moment of Prescience", 18:"Foresight"},
    "dual-cursed-oracle": {2:"Ill Omen", 4:"Oracle's Burden", 6:"Bestow Curse"},
    "elementalist-oracle": {4:"Elemental Touch", 6:"Protection from Energy", 8:"Elemental Body I", 10:"Summon Monster V (elementals only)", 12:"Elemental Body III", 18:"Elemental Swarm"},
    "enlightened-philosopher": {4:"Owl's Wisdom", 6:"Water Walk", 8:"Discern Lies", 10:"True Seeing", 12:"Wind Walk", 14:"Ethereal Jaunt", 16:"Moment of Prescience", 18:"Astral Projection"},
    "hermit": {4:"Blindness/Deafness", 8:"Crushing Despair", 12:"Wall of Force", 16:"Maze"},
    "inerrant-voice": {2:"Shield Other", 4:"Augury", 8:"Divination", 14:"Vision"},
    "keleshite-prophet": {6:"Clairaudience/Clairvoyance", 10:"Prying Eyes", 12:"True Seeing", 16:"Prediction of Failure", 18:"Foresight"},
    "ocean-s-echo": {4:"Sound Burst", 8:"Shout", 10:"Song of Discord", 12:"Shout, Greater", 14:"Pied Piping"},
    "planar-oracle": {2:"Endure Elements", 4:"Elemental Speech", 6:"Tongues", 8:"Planar Adaptation", 10:"Plane Shift", 12:"Planar Adaptation, Mass", 14:"Shadow Walk", 16:"Etherealness", 18:"Gate"},
    "possessed-oracle": {1:"Ventriloquism", 4:"Spider Climb", 6:"Screech", 8:"Sleepwalk", 10:"Telekinesis", 12:"Animate Objects", 16:"Divine Vessel"},
    "psychic-searcher": {4:"Augury", 6:"Locate Object", 8:"Divination", 12:"Find the Path", 16:"Discern Location", 18:"Foresight"},
    "purifier": {2:"Veil of Heaven", 4:"Confess", 6:"Cast Out", 8:"Denounce", 10:"Dispel Evil", 12:"Banishment", 14:"Holy Word", 16:"Mind Blank", 18:"Freedom"},
    "reincarnated-oracle": {2:"See Alignment", 4:"Detect Thoughts", 10:"Contact Other Plane", 16:"Moment of Prescience", 18:"Overwhelming Presence"},
    "river-soul": {2:"Hydraulic Push", 6:"Hydraulic Torrent", 8:"Control Water", 10:"Cone of Cold", 18:"World Wave"},
    "seer": {4:"Detect Thoughts", 6:"Clairaudience/Clairvoyance", 8:"Scrying", 10:"True Seeing", 12:"Legend Lore", 14:"Scrying, Greater", 16:"Vision", 18:"Foresight"},
    "shigenjo": {2:"True Strike", 4:"Alter Self", 8:"Divine Power", 12:"Magic Jar", 14:"Ki Shout", 16:"Moment of Prescience"},
    "stargazer": {2:"Faerie Fire", 4:"Glitterdust", 6:"Guiding Star", 8:"Wandering Star Motes", 18:"Meteor Swarm"},
    "tree-soul": {2:"Warp Wood", 10:"Tree Stride", 12:"Ironwood", 14:"Changestaff", 16:"Repel Metal or Stone", 18:"Siege of Trees, Greater"},
}


def mystery_grants(grants, archetypes):
    changes = {level: name for key in archetypes
               for level, name in REPLACEMENTS.get(key.split(":")[-1], {}).items()}
    replaced = set(changes)
    if 1 in changes:
        replaced.add(2)
    yield from (grant for grant in grants if int(grant["class_level"]) not in replaced)
    for level, name in changes.items():
        yield {"name": name, "class_level": level, "spell_level": max(1, level // 2)}
