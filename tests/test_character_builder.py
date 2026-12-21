"""Cross-system checks for the creator using only disposable repositories."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QApplication, QCheckBox

from app.class_granted_spells import GRANTED_CATEGORY, GRANT_PREFIX
from app.creation_session import CreationSession
from app.database import CharacterRepository
from app.ui.character_creation_dialog import GuidedCharacterCreationDialog
from app.ui.dialogs import ClassLevelDialog
from app.ui.dialog_theme import dialog_stylesheet


class BuilderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.d = GuidedCharacterCreationDialog()
        self.addCleanup(self.close_dialog, self.d)
        self.d.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)

    def close_dialog(self, dialog):
        dialog.dispose()
        dialog.deleteLater()
        self.app.sendPostedEvents(dialog, QEvent.Type.DeferredDelete)

    def foundation(self, key):
        d = self.d
        d.name.setText("Kaia")
        d.race_browser._select_key("human")
        d.race_browser.ability.setCurrentIndex(2)
        d.classes.choose(key)
        return d

    def test_guided_navigation_visits_every_panel_in_both_directions(self):
        d = self.foundation("prodigy")
        d._navigate(3)
        d._go_next()
        panels = tuple(d.training.targets.values())
        for group, panel in panels:
            self.assertEqual(group, d.current)
            self.assertIs(d.training.tabs[group].currentWidget(), panel)
            d._go_next()
        self.assertEqual("Review", d.current)
        for group, panel in reversed(panels):
            d._go_back()
            self.assertEqual(group, d.current)
            self.assertIs(d.training.tabs[group].currentWidget(), panel)
        d.skip.click()
        self.assertEqual("Spheres", d.current)

    def test_return_to_skill_allocation_and_resume_on_same_panel(self):
        d = self.foundation("rogue")
        d.classes.editor.level.setValue(5)
        d._navigate(3)
        d._go_next()
        self.assertIn("powers", d.training.targets)
        d.snapshot.budgets["skill_points"][0].click()
        self.assertEqual("Training", d.current)
        table = d.editors.skill_table
        d.training.class_only.click()
        self.assertTrue(any(table.isRowHidden(i) for i in range(table.rowCount())))
        self.assertTrue(any(not table.isRowHidden(i) for i in range(table.rowCount())))
        path = d.session.path / "hero.json"
        d.save_draft(path)
        session = CreationSession()
        settings = session.resume(path)
        other = GuidedCharacterCreationDialog(session=session, settings=settings)
        self.addCleanup(self.close_dialog, other)
        self.assertEqual("Training", other.current)
        self.assertIs(other.training.tabs["Training"].currentWidget(), other.training.targets["skills"][1])

    def test_changing_race_and_score_methods_preserves_assignments(self):
        d = self.foundation("wizard")
        d.race_browser._select_key("elf")
        d.race_browser._select_key("human")
        self.assertEqual("dexterity", d.draft.race_ability_choice)
        a = d.ability_assignment
        a._swap("strength", "charisma")
        original = a.scores()
        a.method.setCurrentIndex(a.method.findData("manual"))
        self.assertEqual(original, a.scores())
        a._manual["strength"].setValue(23)
        a.method.setCurrentIndex(a.method.findData("buy"))
        a.method.setCurrentIndex(a.method.findData("standard"))
        self.assertEqual(original, a.scores())
        a.method.setCurrentIndex(a.method.findData("manual"))
        self.assertEqual(23, a.scores()["strength"])

    def test_spiritualist_unlocks_phantom(self):
        d = self.foundation("spiritualist")
        d._navigate(3)
        d._go_next()
        self.assertIn("phantom", d.training.targets)

    def test_allocator_does_not_spend_granted_ranks_and_cancel_keeps_draft(self):
        from unittest.mock import patch
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QTableWidget
        from app.advancement_rules import AdvancementBudget

        d = self.foundation("fighter")
        d.classes.editor.level.setValue(3)
        d._navigate(3)
        d._go_next()
        budget = AdvancementBudget("skill_points", "Skill points", 5, 0, None, 3, "Three free ranks")

        def inspect(dialog):
            table = dialog.findChild(QTableWidget)
            ok = dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok)
            control = table.cellWidget(0, 2)
            self.assertEqual(3, control.maximum())
            control.setValue(2)
            self.assertTrue(ok.isEnabled())
            control.setValue(3)
            self.assertFalse(ok.isEnabled())
            return QDialog.DialogCode.Rejected

        with patch("app.ui.character_sheet.character_advancement_budgets", return_value=[budget]), \
                patch.object(QDialog, "exec", inspect):
            self.assertFalse(d.editors._resolve_audit_skill_ranks().changed)

    def test_animal_identity_fits_narrow_workspace(self):
        d = self.foundation("hunter")
        d.resize(1050, 730)
        d.show()
        d._navigate(3)
        d._go_next()
        d._jump("animal_identity")
        self.app.processEvents()
        panel = d.training.targets["animal_identity"][1]
        self.assertEqual(0, panel.horizontalScrollBar().maximum())
        self.assertTrue(d.editors.companion_species.isVisible())

    def test_validation_cannot_be_bypassed_by_clicking_review(self):
        d = self.d
        self.assertFalse(d.back.isEnabled())
        self.assertFalse(d.next.isEnabled())
        d.name.setText("A")
        d.steps.setCurrentRow(4)
        self.assertEqual("Race", d.current)
        d.race_browser._select_key("human")
        d.steps.setCurrentRow(4)
        self.assertEqual("Race", d.current)
        d.race_browser.ability.setCurrentIndex(2)
        d.race_browser.search.setText("dwarf")
        d.race_browser.search.clear()
        self.assertEqual("dexterity", d.draft.race_ability_choice)
        d.steps.setCurrentRow(4)
        self.assertEqual("Class", d.current)
        self.assertTrue(d.race.isReadOnly())

    def test_class_search_and_known_custom_name(self):
        catalog = self.d.classes.catalog
        for name in ("Fighter", "Oracle", "Fighter"):
            catalog.search.setText(name)
            self.assertEqual(name, catalog._current_entry()["name"])
            self.assertTrue(catalog.details.toPlainText().startswith(name))
        dialog = ClassLevelDialog()
        dialog.class_name.setText("oracle")
        self.assertIn("catalog", dialog.validation_message())
        self.assertEqual("3/4", dialog.values["bab_progression"])
        self.assertTrue(dialog.values["preset_key"])
        self.assertEqual("", dialog.validation_message())

    def test_oracle_review_routes_and_preserves_choice_and_scores(self):
        d = self.foundation("pathfinder-class:oracle")
        d._navigate(3)
        d.ability_assignment._suggest()
        self.assertEqual(15, d.draft.abilities["charisma"])
        d._go_next()
        self.assertIn("Spells", d._route)
        self.assertNotIn("Spheres", d._route)
        d._navigate(len(d._route) - 1)
        self.assertEqual("Review", d.current)
        finding = next(f for f in d.editors._audit_report.active_findings
                       if f.resolver_key == "class-choice" and "Mystery" in f.title)
        d._jump(d._destination(finding), finding)
        self.assertEqual("Growth", d.current)
        self.assertEqual(finding.subject.key, d.editors._selected_class_choice_slot().key)
        d._navigate(2)
        self.assertEqual("Oracle", d.classes.editor.class_name.text())

    def test_champion_converts_and_round_trips_greater_training(self):
        d = self.foundation("inquisitor")
        d.classes.editor.level.setValue(5)
        arch = d.classes.archetypes
        arch.search.setText("Champion")
        arch.results.cellWidget(0, 0).findChild(QCheckBox).click()
        next(iter(d.classes.editor.optional_exchange_checkboxes.values())).click()
        d._navigate(3)
        d._go_next()
        self.assertIn("Spheres", d._route)
        self.assertNotIn("Spells", d._route)
        self.assertTrue(d.draft.optional_feature_keys)
        path = d.session.path / "hero.json"
        d.save_draft(path)
        session = CreationSession()
        settings = session.resume(path)
        other = GuidedCharacterCreationDialog(session=session, settings=settings)
        self.addCleanup(self.close_dialog, other)
        self.assertEqual(d.draft, other.draft)

    def test_prodigy_commit_to_populated_library(self):
        d = self.foundation("prodigy")
        d.character_type.setCurrentIndex(1)
        d._navigate(3)
        d._go_next()
        self.assertIn("Spheres", d._route)
        self.assertIn("martial_talents", d.training.targets)
        self.assertIn("magic_talents", d.training.targets)
        repo, cid = d.session.repository, d.session.character_id
        repo.add_feat(cid, "Example feat")
        d._navigate(len(d._route) - 1)
        owner = repo.list_class_levels(cid)[0].id
        repo.add_spell(cid, "Granted", catalog_category=GRANTED_CATEGORY,
                       choice=f"{GRANT_PREFIX}{owner}:source:option:1:0:granted")
        with TemporaryDirectory() as root:
            target = CharacterRepository(Path(root) / "library.db")
            try:
                existing = target.create_character("Someone else", "Pathfinder 1e")
                target.add_class_level(existing, **d.draft.class_values)
                d.accept()
                new = d.commit(target)
                new_owner = target.list_class_levels(new)[0].id
                self.assertNotEqual(owner, new_owner)
                self.assertTrue(target.list_spells(new)[0].choice.startswith(f"{GRANT_PREFIX}{new_owner}:"))
                self.assertEqual("Example feat", target.list_feats(new)[0].name)
                self.assertEqual("dexterity", target.get_character_details(new).race_ability_choice)
                hp = target.get_hit_points(new)
                self.assertEqual(hp.current, hp.maximum)
                self.assertGreater(hp.current, 0)
            finally:
                target.close()

    def test_point_buy_rolled_scores_and_cancel(self):
        d = self.foundation("fighter")
        d._navigate(3)
        scores = d.ability_assignment
        scores.method.setCurrentIndex(scores.method.findData("buy"))
        scores._manual["strength"].setValue(18)
        scores._manual["constitution"].setValue(18)
        d._go_next()
        self.assertEqual("Abilities", d.current)
        scores.method.setCurrentIndex(scores.method.findData("roll"))
        original = scores.scores()
        scores._swap("strength", "dexterity")
        self.assertEqual(original["dexterity"], scores.scores()["strength"])
        self.assertCountEqual(original.values(), scores.scores().values())
        path = d.session.path
        d.reject()
        self.assertFalse(path.exists())

    def test_quick_and_blank_are_explicit(self):
        d = self.d
        d.name.setText("Blank")
        d._select_mode("blank")
        d._go_next()
        self.assertEqual("Review", d.current)
        self.assertEqual({10}, set(d.draft.abilities.values()))
        self.assertIsNone(d.editors)
        d._go_back()
        d._select_mode("quick")
        self.foundation("fighter")
        d._navigate(3)
        d._go_next()
        self.assertEqual("Review", d.current)
        self.assertEqual(5, d.pages.count())

    def test_training_fits_laptop_and_skill_allocation_is_scrollable(self):
        d = self.foundation("wizard")
        d.setStyleSheet(dialog_stylesheet("classic") + d.styleSheet())
        d.resize(1200, 745)
        d.show()
        d._navigate(3)
        d._go_next()
        self.app.processEvents()
        self.assertIn("spells_prepared", d.training.targets)
        self.assertLessEqual(d.height(), 745)
        d._jump("skills")
        self.app.processEvents()
        self.assertTrue(d.editors.skill_table.isVisible())
        self.assertTrue(d.editors.skill_table.verticalScrollBar().maximum() > 0)

    def test_change_class_after_training_rebuilds_route_and_preview(self):
        from unittest.mock import patch
        from PySide6.QtWidgets import QMessageBox, QPushButton
        d = self.foundation("prodigy")
        d._navigate(3)
        d._go_next()
        self.assertIn("SP  ", d.snapshot.combat.text())
        actions = {b.text(): b for b in d.training.tabs["Spheres"].findChildren(QPushButton)}
        self.assertTrue(actions["Martial tradition"].isEnabled())
        self.assertTrue(actions["Casting tradition"].isEnabled())
        d._navigate(2)
        d.classes.choose("fighter")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            d._go_next()
            d._go_next()
        self.assertNotIn("Spheres", d._route)
        self.assertNotIn("Spells", d._route)
        self.assertNotIn("SP  ", d.snapshot.combat.text())
        self.assertEqual(["Fighter"], [level.class_name for level in
                         d.session.repository.list_class_levels(d.session.character_id)])
