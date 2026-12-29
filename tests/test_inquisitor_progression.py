"""Cross-check the Inquisitor progression against the live sheet systems."""
from dataclasses import replace
import json
from pathlib import Path
import unittest

from app.class_feature_context import resolved_class_features_for_level
from app.class_feature_systems import (
    class_feature_effect_summary, class_feature_extra_damage,
    class_feature_modifier_map, resolve_class_feature_modules,
)
from app.content import archetype_entries
from app.database import CharacterRepository
from app.models import ClassFeatureState
from app.services.character_calculations import CharacterCalculationService
from app.traditional_spellcasting import traditional_casting_classes


KEY = "pathfinder-class:inquisitor"


class InquisitorProgressionTests(unittest.TestCase):
    def setUp(self):
        self.repo = CharacterRepository(Path(":memory:"))
        self.addCleanup(self.repo.close)
        self.cid = self.repo.create_character("Judge", "Pathfinder 1e")
        self.repo.update_ability_score(self.cid, "wisdom", 18)
        self.args = ("3/4", "Good", "Poor", "Good", KEY, 8, 36)
        self.row = self.repo.add_class_level(self.cid, "Inquisitor", 1, *self.args)
        self.keys = {entry["name"]: entry["key"] for entry in archetype_entries(KEY)}

    def select(self, level, *names):
        self.repo.update_class_level(self.cid, self.row, "Inquisitor", level, *self.args)
        self.repo.set_class_archetype_keys(self.cid, self.row, tuple(self.keys[n] for n in names))
        modules = resolve_class_feature_modules(self.repo, self.cid)
        self.module = next(m for m in modules if m.key == "inquisitor")
        return {r.key: r for m in modules for r in m.resources}

    def activate(self, key, *choices):
        self.repo.save_class_feature_state(ClassFeatureState(
            self.cid, self.row, key, active=True, choices_json=json.dumps(choices)
        ))

    def test_all_archetypes_have_real_features_at_their_declared_levels(self):
        self.assertGreaterEqual(len(self.keys), 45)
        for name in self.keys:
            parent = ("Champion Inquisitor",) if name in {
                "Sincrafter", "Ordained Hunter", "Shield of the Gods"
            } else ()
            for level in (1, 20):
                with self.subTest(name=name, level=level):
                    resources = self.select(level, *parent, name)
                    row = self.repo.list_class_levels(self.cid)[0]
                    features = resolved_class_features_for_level(self.repo, self.cid, row)
                    self.assertTrue(features)
                    for feature in features:
                        self.assertLessEqual(feature.level, level)
                        self.assertNotRegex(feature.description, r"^Source |@UUID|@Embed")
                    if level == 1:
                        for later in ("bane", "true_judgment", "sneak_attack", "animal_focus",
                                      "favored_enemy", "escape_corruptions_grasp"):
                            self.assertNotIn(later, resources)

    def test_judgment_bonuses_and_slayer_focus(self):
        self.select(20)
        details = self.repo.get_character_details(self.cid)
        self.repo.update_character_details(replace(details, alignment="LE"))
        self.activate("judgment", "Justice", "Protection", "Purity")
        self.activate("slayer_judgment", "Protection")
        resources = self.select(20)
        self.assertEqual(resources["judgment"].choices, resources["slayer_judgment"].choice_options)
        summary = class_feature_effect_summary(resources["judgment"], self.module)
        self.assertIn("AC +6", summary)
        self.assertIn("attacks +5", summary)
        combat = CharacterCalculationService(self.repo, self.cid).combat_results()
        for key in ("ac", "touch_ac", "flat_footed_ac"):
            self.assertEqual(16, combat[key].total)
        self.assertEqual(17, combat["fortitude"].total)
        self.assertEqual("profane", class_feature_modifier_map(self.repo, self.cid)["ac"][0].bonus_type)
        self.assertIn("DC 24", resources["true_judgment"].description)
        self.assertNotIn("slayer_judgment", self.select(20, "Sacred Huntsmaster"))

    def test_huntsmaster_and_slayer_unlocks(self):
        self.assertNotIn("animal_focus", self.select(3, "Sacred Huntsmaster"))
        for level, count in ((4, 1), (8, 1), (16, 1), (17, 2)):
            resources = self.select(level, "Sacred Huntsmaster")
            self.assertEqual(count, resources["animal_focus"].maximum_choices)
            self.assertNotIn("judgment", resources)
        self.assertNotIn("sneak_attack", self.select(3, "Sanctified Slayer"))
        self.activate("sneak_attack")
        for level, dice in ((4, "1d6"), (6, "1d6"), (7, "2d6"), (19, "6d6")):
            self.select(level, "Sanctified Slayer")
            self.assertEqual([dice], [d.dice for d in class_feature_extra_damage(self.repo, self.cid)])
            self.assertEqual(level >= 8, "talented-slayer" in self.module.feature_tokens)

    def test_tracker_progressions_and_teamwork_slots(self):
        for level, count in ((3, 1), (6, 2), (9, 3), (14, 3), (15, 4), (18, 5)):
            resources = self.select(level, "Tactical Leader")
            pool = resources["tactician"]
            self.assertEqual((count,) * 3, (pool.maximum, pool.current, pool.recovery_value))
            self.assertEqual(sum(level >= n for n in (3, 9, 18)), self.module.teamwork_feat_slots)
        for name in ("Ravener Hunter", "Sin Eater"):
            self.select(6, name)
            self.assertEqual(1, self.module.teamwork_feat_slots)
        self.assertEqual(7, self.select(3, "Monster Tactician")["summon_monster"].maximum)
        self.assertEqual(3, self.select(3, "Expulsionist")["expel_spirit"].maximum)
        self.assertEqual(2, self.select(9, "Royal Accuser")["favored_enemy"].maximum_choices)
        self.assertEqual(2, self.select(9, "Spellwarper")["resist_magic"].maximum)
        self.assertEqual(3, self.select(10, "Spellwarper")["resist_magic"].maximum)

    def test_replacing_passives_and_judgments_removes_old_bonuses(self):
        self.activate("judgment", "Destruction", "Justice")
        resources = self.select(12, "Faith Hunter")
        self.assertFalse(resources["judgment"].choices)
        self.assertNotIn("Justice", resources["judgment"].choice_options)
        self.assertNotIn("attack", class_feature_modifier_map(self.repo, self.cid))
        self.select(12, "Infiltrator")
        bonuses = class_feature_modifier_map(self.repo, self.cid)
        self.assertEqual(4, bonuses["skill:bluff"][0].value)
        self.assertNotIn("skill:intimidate", bonuses)
        self.select(12, "Tactical Leader")
        bonuses = class_feature_modifier_map(self.repo, self.cid)
        self.assertEqual(6, bonuses["skill:diplomacy"][0].value)
        self.assertNotIn("skill:bluff", bonuses)

    def test_situational_bonuses_require_an_active_context(self):
        for name, key, skill, value in (
            ("Witch Hunter", "spell_sage", "spellcraft", 4),
            ("Reaper of Secrets", "soul_piercing_gaze", "perception", 6),
            ("Keeper of Construct", "construct_lore", "knowledge_arcana", 8),
            ("Urban Infiltrator", "gifted_detective", "diplomacy", 4),
        ):
            self.select(12, name)
            target = "skill:" + skill
            self.assertNotIn(target, class_feature_modifier_map(self.repo, self.cid))
            self.activate(key)
            self.assertEqual(value, class_feature_modifier_map(self.repo, self.cid)[target][0].value)

    def test_casting_replacements(self):
        self.select(5, "Living Grimoire")
        profile = traditional_casting_classes(self.repo, self.cid)[0][1]
        self.assertEqual("intelligence", profile["ability"])
        self.assertEqual("prepared", profile["type"])
        self.assertNotIn("exchange-spell", self.module.feature_tokens)
        for name in ("Champion Inquisitor", "Sphere Inquisitor"):
            self.select(5, name, "Sacred Huntsmaster")
            self.assertFalse(traditional_casting_classes(self.repo, self.cid))
            self.assertNotIn("inquisitor-spells", self.module.feature_tokens)
