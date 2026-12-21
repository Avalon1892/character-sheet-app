import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QDialog
from pypdf import PdfReader
from app.ui.blank_sheet import BlankSheet, export_blank
from app.ui.stats_pdf import choose_rules


def test_blank_exports(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(QDialog, "exec", lambda self: QDialog.DialogCode.Accepted)
    assert choose_rules(None, blank_only=True) == BlankSheet()
    for companion in (True, False):
        options = BlankSheet(companion)
        path = tmp_path / "blank.pdf"
        assert export_blank(path, options) == 4 + companion
        pdf = PdfReader(path)
        fields = pdf.get_fields()
        assert all(not field.get("/V") for field in fields.values())
        assert any(k.startswith("Animal Companion") for k in fields) == companion
        for page in pdf.pages:
            assert all(a.get_object()["/Rect"][1] > 45 for a in page["/Annots"])
        html = tmp_path / "blank.html"
        assert export_blank(html, options, mobile=True) == len(pdf.pages)
        markup = html.read_text(encoding="utf-8")
        assert markup.count("<input ") == len(fields) > 200
        assert ("Animal Companion" in markup) == companion
