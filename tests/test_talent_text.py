import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from app.content import magic_entries, magic_entry, martial_entries, martial_entry
from app.models import MartialTalent
from app.presentation import feature_details_html
from app.talent_text import catalog_text, entry_blocks, talent_entry_html
from app.ui.dialogs import MagicTalentCatalogDialog, SphereAcquisitionDialog
from app.ui.main_window import CodexDialog
from app.ui.stats_pdf import description


class TalentTextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_all_entries_render_without_mutating_rules(self):
        for entry in martial_entries() + magic_entries():
            original = entry.copy()
            text = catalog_text(entry)
            self.assertTrue(text.strip(), entry["key"])
            self.assertNotRegex(text, r"[\x80-\x9f\ufffd]|Drop Dead Studios|See its entry above\.|Sphere Class Options")
            self.assertNotIn("Associated Feat:\n", text)
            self.assertTrue(talent_entry_html(entry), entry["key"])
            self.assertEqual(original, entry)
            if entry["prerequisites"]:
                self.assertNotRegex(text, r"(?m)^Prerequisites?: ")
            for line in entry["description"].splitlines():
                if line.startswith("Table: "):
                    self.assertIn("<table", talent_entry_html(entry), entry["key"])

    def test_unarmed_table_shared_across_views(self):
        entry = martial_entry("open-hand:base")
        record = MartialTalent(1, entry["name"], "Open Hand", notes=entry["description"],
                               catalog_key=entry["key"], catalog_category="Base Sphere")
        for view in (feature_details_html("Martial Talent", record),
                     CodexDialog._feature_collection_html({"family": "martial"}, (entry,))):
            self.assertIn("<th>Medium</th>", view)
            self.assertIn("<td>4-7 talents</td><td>1d4</td><td>1d6</td><td>1d8</td>", view)
            self.assertIn("Improved Unarmed Strike", view)
        self.assertIn("4-7 talents  |  1d4  |  1d6  |  1d8", list(description(record, martial_entry)))

    def test_merged_cells_do_not_consume_adjacent_text(self):
        leadership = entry_blocks(martial_entry("leadership:base"))
        self.assertIn(("1", "1", "+1", "1", "+2", "+0", "0", "Martial tradition"), leadership)
        self.assertIn("Building A Cohort", leadership)
        size = entry_blocks(magic_entry("alteration:talent:size-change"))
        self.assertIn(("Huge", "15 ft.", "15 ft."), size)
        self.assertTrue(any(str(line).startswith("Note: Unless") for line in size))
        self.assertIn(("Fence", "Yes", "No", "No"), entry_blocks(martial_entry("tinker:gizmo-talent:table-portable-wall")))

    def test_missing_sections_and_custom_text(self):
        self.assertIn("Soul: Heal 1d4", catalog_text(magic_entry("life:base")))
        self.assertIn("Elemental Rewiring:", catalog_text(magic_entry("mana:base")))
        self.assertIn("Acid Blast", catalog_text(magic_entry("destruction:base")))
        self.assertIn(("14", "11", "+11", "11", "6", "+5", "+7", "+3", "Improved evasion"),
                      entry_blocks(magic_entry("conjuration:base")))
        self.assertIn("Precise Shot", catalog_text(martial_entry("sniper:base")))
        self.assertIn("auto-retracting", catalog_text(martial_entry("tech:gadget-talent:hookshot-accessory-gadget")))
        record = MartialTalent(1, "Athletics Sphere", "Athletics", notes="<My own rules>", catalog_category="Base Sphere")
        markup = feature_details_html("Martial Talent", record)
        self.assertIn("&lt;My own rules&gt;", markup)
        self.assertNotIn("Skill training", markup)

    def test_gain_sphere_shows_and_navigates_selected_package(self):
        dialog = SphereAcquisitionDialog(set(), fixed_sphere="Athletics", sphere_kind="martial")
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()
        dialog.base_choice.setCurrentText("Run")
        self.app.processEvents()
        self.assertEqual("Run", dialog.guide.sections.currentText())
        self.assertIn("Run · Selected", dialog.guide.reader.toPlainText())
        self.assertGreater(dialog.guide.reader.verticalScrollBar().value(), 0)
        self.assertEqual((), dialog.drawback_selections)
        dialog.close()

    def test_related_and_back_keep_selection_basket(self):
        dialog = MagicTalentCatalogDialog([])
        self.addCleanup(dialog.deleteLater)
        dialog.search.setText("Size Change")
        dialog.search_debounce.flush()
        dialog.results.setCurrentCell(0, 1)
        self.assertEqual("Size Change", dialog._current_entry()["name"])
        dialog._queue_current_entry()
        dialog.related_button.click()
        self.assertIn("Size Mastery", [dialog.results.item(r, 1).text() for r in range(dialog.results.rowCount())])
        dialog.related_button.click()
        self.assertEqual("Size Change", dialog._current_entry()["name"])
        self.assertEqual(1, dialog.selection_basket.count)
