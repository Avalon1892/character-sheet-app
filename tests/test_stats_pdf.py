import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtPdf import QPdfDocument
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication

from app.database import CharacterRepository
from app.ui.stats_pdf import export_stats_pdf


def test_searchable_stats_without_opening_sheet(tmp_path):
    app = QApplication.instance() or QApplication([])
    for font in ("segoeui", "segoeuib", "georgiab"):
        QFontDatabase.addApplicationFont(f"C:/Windows/Fonts/{font}.ttf")
    repo = CharacterRepository(tmp_path / "test.db")
    character = repo.create_character("Iris", "Spheres")
    path = tmp_path / "stats.pdf"
    pages = export_stats_pdf(repo, character, path)
    pdf = QPdfDocument(app)
    assert pdf.load(str(path)) == QPdfDocument.Error.None_
    assert pdf.pageCount() == pages
    text = pdf.getAllText(0).text()
    assert all(value in text for value in ("Iris", "Acrobatics", "STR", "ARMOR"))
    pdf.close()
    repo.sqlite_connection.close()
