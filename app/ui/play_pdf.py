"""Offline phone combat cards. Native PDF destinations select calculated states."""
from dataclasses import replace
from io import BytesIO

from PySide6.QtCore import QBuffer, QIODevice, QMarginsF, QSaveFile, QSizeF
from PySide6.QtGui import QColor, QFont, QPageSize, QPainter, QPdfWriter
from pypdf import PdfWriter
from pypdf.annotations import Link
from pypdf.generic import Fit

from app.rules import prodigy_level
from app.services.character_calculations import CharacterCalculationService
from app.services.sheet_presentation import build_character_sheet_snapshot
from app.ui.stats_pdf import INK, TEAL, PAPER, GOLD


class Preview:
    """Override only the two resource reads; never update the saved character."""
    def __init__(self, repo, cid, focus, links):
        self.repo = repo
        self.cid = cid
        self.focus = focus
        self.links = links

    def __getattr__(self, key):
        return getattr(self.repo, key)

    def get_martial_focus(self, cid):
        saved = self.repo.get_martial_focus(cid)
        return replace(saved, current=self.focus) if cid == self.cid else saved

    def get_prodigy_sequence(self, cid):
        saved = self.repo.get_prodigy_sequence(cid)
        return replace(saved, active=self.links > 0, current=self.links) if cid == self.cid else saved


def combat_state(repo, cid, focus, links):
    preview = Preview(repo, cid, focus, links)
    snapshot = build_character_sheet_snapshot(preview, cid)
    calc = CharacterCalculationService(preview, cid, sequence_active=links > 0, sequence_links=links)
    attacks = [a for a in snapshot.attacks if calc.attack_is_visible(a.record)]
    return snapshot, attacks


WIDTH, HEIGHT = 360, 720


class Card:
    def __init__(self, painter, destinations, page, state):
        self.p = painter
        self.destinations = destinations
        self.page = page
        self.state = state

    def box(self, x, y, w, h, color, target=None):
        self.p.fillRect(x, y, w, h, QColor(color))
        if target is not None:
            self.destinations.append((self.page, (x, HEIGHT-y-h, x+w, HEIGHT-y), target))

    def label(self, x, y, width, value, size=14, color=INK, bold=True):
        font = QFont("Segoe UI")
        font.setBold(bold)
        text = str(value)
        while True:
            font.setPixelSize(size)
            self.p.setFont(font)
            length = self.p.fontMetrics().horizontalAdvance(text)
            if length <= width or size <= 9:
                break
            size -= 1
        self.p.setPen(QColor(color))
        self.p.save()
        self.p.translate(x+width/2, y)
        self.p.scale(min(1, width/max(1, length)), 1)
        self.p.drawText(-length//2, 0, text)
        self.p.restore()

    def counter(self, y, name, current, maximum, index):
        self.box(12, y, 336, 50, PAPER)
        for step, x, symbol in ((-1, 12, "-"), (1, 296, "+")):
            target = list(self.state)
            target[index] += step
            target[2] = 0
            enabled = 0 <= current+step <= maximum
            self.box(x, y, 52, 50, TEAL if enabled else "#d2dedb", tuple(target) if enabled else None)
            self.label(x, y+33, 52, symbol, 26, "white" if enabled else "#70807d")
        if index == 0:
            self.box(66, y, 228, 50, TEAL if current else "#933f33",
                     (current-1 if current else 1, self.state[1], 0))
        color = "white" if index == 0 else INK
        self.label(66, y+17, 228, name, 12, color)
        self.label(66, y+40, 228, f"{current} / {maximum}", 20, color)

    def draw(self, snapshot, attacks, max_focus, max_links, chunks):
        focus, links, part = self.state
        self.box(0, 0, WIDTH, 66, INK)
        self.label(12, 21, 336, "COMBAT   /   PLAY SHEET", 12, GOLD)
        self.label(12, 51, 336, snapshot.summary.name, 23, "white")
        self.counter(78, "MARTIAL FOCUS", focus, max_focus, 0)
        if max_links:
            self.counter(137, "SEQUENCE LINKS", links, max_links, 1)
        else:
            self.label(12, 169, 336, "No Prodigy sequence", 14)
        for i, (name, value) in enumerate((
            ("CASTER LV", snapshot.casting.caster_level),
            ("SAVE DC", snapshot.casting.save_dc),
            ("SPEED", f"{snapshot.base_speed} ft"),
            ("AC", snapshot.combat["ac"].total),
        )):
            x = 12+85*i
            self.box(x, 201, 81, 60, "#e4eef6" if i < 2 else PAPER)
            self.label(x, 220, 81, name, 11)
            self.label(x, 249, 81, value, 21, TEAL)
        self.box(12, 275, 336, 30, INK)
        self.label(12, 295, 154, "ATTACK", 12, "white")
        self.label(166, 295, 60, "TO HIT", 12, "white")
        self.label(226, 295, 122, "DAMAGE", 12, "white")
        if not attacks:
            self.label(12, 346, 336, "No active attacks", 15)
        for i, attack in enumerate(attacks[part*5:part*5+5]):
            y = 309+55*i
            self.box(12, y, 336, 51, PAPER)
            self.label(15, y+21, 148, attack.record.name, 14)
            self.label(15, y+39, 148, attack.record.attack_type+" / "+attack.record.critical, 11, TEAL)
            self.box(166, y, 60, 51, TEAL)
            self.label(166, y+32, 60, f"{attack.result.attack_bonus:+}", 19, "white")
            self.label(230, y+31, 114, attack.result.damage_display, 16)
        if chunks > 1:
            self.box(12, 586, 336, 44, INK, (focus, links, (part+1)%chunks))
            self.label(12, 614, 336, f"More attacks   /   {part+1} of {chunks}", 14, "white")
        self.label(12, 649, 336, "Tap focus to spend or regain. Use + / - to adjust.", 13, INK, False)
        if max_links:
            self.box(12, 661, 161, 46, PAPER, (focus, 0, 0))
            self.label(12, 690, 161, "End sequence", 14)
        self.box(181, 661, 167, 46, INK, "reset")
        self.label(181, 690, 167, "Reset to export", 14, "white")


def export_play_pdf(repo, cid, filename):
    initial = build_character_sheet_snapshot(repo, cid)
    sequence = repo.get_prodigy_sequence(cid)
    maximum = sequence.maximum if prodigy_level(initial.classes) else 0
    focus = initial.martial_focus
    start = (focus.current, min(sequence.current, maximum) if sequence.active else 0)
    if (maximum+1)*(focus.maximum+1) > 160:
        raise ValueError("Too many focus and sequence combinations for a phone PDF.")
    states = [start] + [(f, n) for f in range(focus.maximum+1)
                        for n in range(maximum+1) if (f, n) != start]
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    writer = QPdfWriter(buffer)
    writer.setResolution(72)
    writer.setPageSize(QPageSize(QSizeF(WIDTH, HEIGHT), QPageSize.Unit.Point))
    writer.setPageMargins(QMarginsF(0, 0, 0, 0))
    painter = QPainter(writer)
    if not painter.isActive():
        raise OSError("Unable to start phone PDF export.")
    pages, links = {"reset": 0}, []
    try:
        for f, n in states:
            snapshot, attacks = combat_state(repo, cid, f, n)
            chunks = max(1, (len(attacks)+4)//5)
            for part in range(chunks):
                page = len(pages)-1
                if page and not writer.newPage():
                    raise OSError("Could not create combat card")
                key = (f, n, part)
                pages[key] = page
                Card(painter, links, page, key).draw(snapshot, attacks, focus.maximum, maximum, chunks)
    finally:
        painter.end()
    del painter, writer
    buffer.close()
    pdf = PdfWriter(clone_from=BytesIO(bytes(buffer.data())))
    for page, rect, target in links:
        pdf.add_annotation(page, Link(rect=rect, target_page_index=pages[target], fit=Fit.fit()))
    result = BytesIO()
    pdf.write(result)
    output = QSaveFile(str(filename))
    if not output.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError(output.errorString())
    data = result.getvalue()
    if output.write(data) != len(data) or not output.commit():
        raise OSError(output.errorString())
    return len(pdf.pages)
