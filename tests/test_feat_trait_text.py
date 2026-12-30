import os
import re
import unittest
from dataclasses import replace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from app.catalogs import DEFAULT_CATALOG
from app.content import feat_entries, feat_entry, trait_entries, trait_entry
from app.models import Trait
from app.presentation import feature_details_html
from app.trait_automation import trait_automation
from app.ui.dialogs import FeatCatalogDialog, TraitCatalogDialog, TraitDialog
from app.ui.main_window import CodexDialog
from app.ui.stats_pdf import description


class FeatTraitTextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_catalog_cleanup_does_not_reinterpret_trait_effects(self):
        bad = re.compile(r"[\x80-\x9f\ufffd]|Requirement\(s\)|Spheres of Power by Drop Dead Studios|^See text\.?$")
        for entry in (*feat_entries(), *trait_entries()):
            self.assertTrue(entry["description"].strip(), entry["key"])
            self.assertFalse(entry["description"].startswith("Open the source page"), entry["key"])
            for field in ("description", "name", "prerequisites", "requirement"):
                self.assertNotRegex(entry.get(field, ""), bad, entry["key"])
        for raw in DEFAULT_CATALOG.trait_document["entries"]:
            entry = trait_entry(raw["key"])
            self.assertEqual(trait_automation(raw["name"], raw["description"]), entry["automation"], raw["key"])
            if raw["description"].startswith("Requirement(s) "):
                self.assertTrue(entry["requirement"], raw["key"])

    def test_tables_and_structured_rules(self):
        text = trait_entry("aon:arcane-malignancies")["description"]
        self.assertIn("\n1–2: ", text)
        self.assertIn("\n99–100: ", text)
        self.assertIn("Gelatinous cube  |  1,600 gp  |  16", feat_entry("aon:craft-ooze")["description"])
        self.assertIn("Completion:", feat_entry("aon:city-locked")["description"])
        entry = feat_entry("spheres:ability-channel")
        html = CodexDialog._feature_collection_html({"family": "feat"}, (entry,))
        self.assertEqual(1, html.count(entry["prerequisites"]))
        self.assertIn("<b>Benefit:</b>", html)

    def test_existing_character_and_custom_notes(self):
        entry = trait_entry("aon:a-shining-beacon")
        trait = Trait(1, entry["name"], catalog_key=entry["key"], notes=entry["original_description"])
        self.assertEqual("Iomedae", entry["requirement"])
        self.assertEqual(1, feature_details_html("Trait", trait).count("Iomedae"))
        self.assertIn("Requirement: Iomedae", list(description(trait, trait_entry)))
        edited = replace(trait, notes="Personal <details>\nMy second line.")
        self.assertIn("Personal &lt;details&gt;", feature_details_html("Trait", edited))
        editor = TraitDialog(None, edited)
        self.addCleanup(editor.deleteLater)
        self.assertEqual(edited.notes, editor.values["notes"])
        self.assertIn("My second line.", list(description(edited, trait_entry)))

    def test_related_and_back_preserve_queue(self):
        dialog = FeatCatalogDialog([])
        self.addCleanup(dialog.deleteLater)
        dialog.search.setText("Power Attack")
        dialog.results.setCurrentCell(0, 1)
        self.assertEqual("Power Attack", dialog._current_entry()["name"])
        dialog._queue_current_entry()
        dialog.related_button.click()
        self.assertIn("Cleave", self.names(dialog))
        self.assertIsNone(dialog._current_entry())
        dialog.related_button.click()
        self.assertEqual("Power Attack", dialog.search.text())
        self.assertEqual("Power Attack", dialog._current_entry()["name"])
        self.assertEqual(["Power Attack"], [e["name"] for e in dialog.selection_basket.entries])

    @staticmethod
    def names(dialog):
        return [dialog.results.item(row, 1).text() for row in range(dialog.results.rowCount())]

    def test_requirement_search_and_ownership_filter(self):
        trait = Trait(1, "A Shining Beacon", catalog_key="aon:a-shining-beacon")
        dialog = TraitCatalogDialog([trait])
        self.addCleanup(dialog.deleteLater)
        dialog.search_scope.setCurrentIndex(dialog.search_scope.findData("description"))
        dialog.search.setText("Iomedae")
        self.assertIn(trait.name, self.names(dialog))
        dialog.not_owned.setChecked(True)
        self.assertNotIn(trait.name, self.names(dialog))
        dialog.not_owned.setChecked(False)
        dialog.search_scope.setCurrentIndex(dialog.search_scope.findData("name"))
        self.assertNotIn(trait.name, self.names(dialog))
