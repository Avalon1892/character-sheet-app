from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QBuffer, QIODevice, QSettings, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication, QLabel, QPushButton

from app.database import CharacterRepository
from app.ui.character_library import CharacterLibraryEntry
from app.ui.main_window import MainWindow


class CharacterLibraryUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.application = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self.root = tempfile.TemporaryDirectory()
        settings_file = str(Path(self.root.name) / "settings.ini")
        self.enterContext(patch("app.ui.main_window.QSettings",
                                side_effect=lambda *_: QSettings(settings_file, QSettings.Format.IniFormat)))
        self.repository = CharacterRepository(Path(self.root.name) / "characters.db")
        self.first = self.repository.create_character("Ari", "Spheres")
        self.repository.add_class_level(
            self.first,
            "Prodigy",
            3,
            "3/4",
            "Poor",
            "Good",
            "Good",
            preset_key="prodigy",
            hit_die=8,
            hp_gained=18,
        )
        self.repository.add_class_level(
            self.first,
            "Fighter",
            2,
            "Full",
            "Good",
            "Poor",
            "Poor",
            preset_key="fighter",
            hit_die=10,
            hp_gained=12,
        )
        self.second = self.repository.create_character("Bex", "Pathfinder 1e")
        self.window = MainWindow(self.repository)

    def tearDown(self) -> None:
        self.window.close()
        self.repository.close()
        self.root.cleanup()

    def test_startup_opens_library_with_class_and_total_level_cards(self) -> None:
        self.assertIs(self.window.pages.currentWidget(), self.window.character_library)
        self.assertIsNone(self.window.active_character_id)
        cards = self.window.character_library.character_cards()
        self.assertEqual(2, len(cards))
        ari = next(card for card in cards if card.property("characterId") == self.first)
        self.assertIn("Ari", ari.text())
        self.assertIn("Prodigy / Fighter", ari.text())
        self.assertIn("Level 5", ari.text())
        bex = next(card for card in cards if card.property("characterId") == self.second)
        self.assertIn("No class selected", bex.text())
        self.assertIsNotNone(
            self.window.character_library.findChild(QPushButton, "createCharacterCard")
        )

    def test_portrait_reserves_space_beside_both_captions(self):
        image = QPixmap(100, 150)
        image.fill(Qt.GlobalColor.red)
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        self.assertTrue(image.save(buffer, "PNG"))
        library = self.window.character_library
        library.set_entries([CharacterLibraryEntry(
            self.first, "Ari", ("Prodigy",), 5, "Spheres",
            bytes(buffer.data().toBase64()).decode("ascii"),
        )])
        self.window.resize(1020, 680)
        self.window.show()
        self.application.processEvents()
        card = library.character_cards()[0]
        portrait = card.findChild(QLabel, "libraryPortrait")
        for role in ("libraryName", "libraryClass"):
            label = card.findChild(QLabel, role)
            self.assertGreater(label.x(), portrait.geometry().right())
            self.assertGreater(label.width(), 0)

    def test_reopen_restores_window_size_and_mode(self):
        # The offscreen test display can be narrower than the app minimum.
        self.window.resize(1020, 720)
        self.window.show()
        for mode in ("showNormal", "showMaximized", "showFullScreen"):
            with self.subTest(mode=mode):
                self.window.showNormal()
                getattr(self.window, mode)()
                self.application.processEvents()
                size = self.window.size()
                self.window.close()
                self.window = MainWindow(self.repository)
                self.window.show()
                self.application.processEvents()
                self.assertEqual(self.window.isMaximized(), mode == "showMaximized")
                self.assertEqual(self.window.isFullScreen(), mode == "showFullScreen")
                if mode == "showNormal":
                    self.assertEqual(self.window.size(), size)

    def test_opening_a_card_transitions_to_the_existing_sheet(self) -> None:
        card = next(
            card
            for card in self.window.character_library.character_cards()
            if card.property("characterId") == self.first
        )
        card.click()
        self.application.processEvents()
        self.assertEqual(self.first, self.window.active_character_id)
        self.assertEqual(self.first, self.window._selected_character().id)
        self.assertIs(self.window.pages.currentWidget(), self.window.pages.widget(1))

        self.window.show_character_library()
        self.assertIs(self.window.pages.currentWidget(), self.window.character_library)
        self.window._select_character(self.first)
        self.assertIs(self.window.pages.currentWidget(), self.window.pages.widget(1))

    def test_library_search_reflows_cards_without_switching_character(self):
        library = self.window.character_library
        self.window.show()
        self.application.processEvents()
        cards = library.character_cards()
        self.assertTrue(all(card.height() >= 150 for card in cards))
        for text, expected in (("fighter", self.first), ("bEx", self.second),
                               ("spheres", self.first), ("unknown", None)):
            library.search.setText(text)
            shown = [c.property("characterId") for c in cards if not c.isHidden()]
            self.assertEqual(shown, [] if expected is None else [expected])
            self.assertTrue(library.findChild(QPushButton, "createCharacterCard").isVisible())
            self.assertIsNone(self.window.active_character_id)
        library.search.clear()
        self.assertTrue(all(card.isVisible() for card in cards))

    def test_explicit_refresh_still_opens_a_character_for_existing_callers(self) -> None:
        self.window.refresh_characters(self.second)
        self.assertEqual(self.second, self.window.active_character_id)
        self.assertEqual(self.second, self.window._selected_character().id)
        self.assertEqual(1, self.window.pages.currentIndex())


if __name__ == "__main__":
    unittest.main()

