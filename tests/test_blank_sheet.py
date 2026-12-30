import os
from html import unescape
import re
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QDialog
from pypdf import PdfReader
from app.ui.blank_sheet import BlankSheet, export_blank
from app.ui.stats_pdf import choose_rules
from tests.test_stats_pdf import pdf_application


def test_blank_exports(tmp_path, monkeypatch):
    app = pdf_application()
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
        widgets = set()
        for page in pdf.pages:
            rects = []
            for ref in page["/Annots"]:
                widget = ref.get_object()
                name = widget["/T"]
                assert name not in widgets and name in fields
                assert not widget.get("/V")
                widgets.add(name)
                x, y, right, top = widget["/Rect"]
                assert 0 < x < right < page.mediabox.width and 45 < y < top < page.mediabox.height
                assert all(right <= l or x >= r or top <= b or y >= t for l,b,r,t in rects)
                rects.append((x, y, right, top))
        assert widgets == fields.keys()
        for index in ([0, 4] if companion else [0]):
            text = " ".join(pdf.pages[index].extract_text().split())
            for label in ("HIT POINTS", "ARMOR CLASS", "SAVING THROWS", "COMBAT MANEUVERS"):
                assert label in text
        assert "Character Abilities • score / modifier 2 0 STR" in fields
        assert "Character Health & defense 1 1 Max-HP" in fields
        html = tmp_path / "blank.html"
        assert export_blank(html, options, mobile=True) == len(pdf.pages)
        markup = html.read_text(encoding="utf-8")
        assert markup.count("<input ") == len(fields) > 200
        assert markup.count("data:image/png;base64,") == len(pdf.pages)
        assert {unescape(name) for name in re.findall(r'input aria-label="([^"]+)"', markup)} == widgets
        assert ("Animal Companion" in markup) == companion
