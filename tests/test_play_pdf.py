import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pypdf import PdfReader
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFontDatabase

from app.database import CharacterRepository
from app.ui.play_pdf import export_play_pdf


def test_play_pdf_transitions_preserve_focus_and_links(tmp_path):
    app = QApplication.instance() or QApplication([])
    for font in ("segoeui", "segoeuib"):
        QFontDatabase.addApplicationFont(f"C:/Windows/Fonts/{font}.ttf")
    repo = CharacterRepository(tmp_path / "test.db")
    cid = repo.create_character("Iris", "Spheres")
    repo.add_class_level(cid, "Prodigy", 4, "3/4", "Poor", "Good", "Good",
                         preset_key="prodigy", hit_die=8, hp_gained=30)
    before = repo.get_martial_focus(cid), repo.get_prodigy_sequence(cid)
    path = tmp_path / "Play.pdf"
    count = export_play_pdf(repo, cid, path)
    assert before == (repo.get_martial_focus(cid), repo.get_prodigy_sequence(cid))
    reader = PdfReader(path)
    assert count == len(reader.pages) == 2*(before[1].maximum+1)

    def tap(page, x, y):
        for ref in reader.pages[page]["/Annots"]:
            link = ref.get_object()
            left, bottom, right, top = link["/Rect"]
            if left < x < right and bottom < 720-y < top:
                return reader.get_page_number(link["/Dest"][0].get_object())
        raise AssertionError("Missing control")

    first = tap(0, 320, 150)
    spent = tap(first, 150, 100)
    assert spent != first
    assert tap(spent, 150, 100) == first
    assert tap(first, 35, 150) == 0
    assert tap(spent, 60, 680) == tap(0, 150, 100)
    assert tap(spent, 270, 680) == 0
    repo.close()
