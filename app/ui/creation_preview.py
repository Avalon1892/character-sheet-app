"""Character builder visual language and live rules projection."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QGridLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout

from app.models import ABILITIES
from app.rules import total_bab
from app.services.advancement import character_advancement_budgets
from app.services.character_calculations import CharacterCalculationService
from app.ui.refined.theme import PALETTES


def creator_style(theme):
    p = PALETTES.get(theme, PALETTES["classic"])
    ink = "#222d3a" if theme == "dark" else "#472637"
    active = "#345677" if theme == "dark" else "#803748"
    return f"""
    QDialog#creator {{background:{p.page};}}
    QFrame#workspace, QFrame#snapshot {{ background:{p.surface}; border:1px solid {p.line}; border-radius:12px; }}
    QFrame#workspace QWidget[class="QWidget"], QFrame#workspace QStackedWidget,
    QFrame#workspace QSplitter, QFrame#workspace QTabWidget {{background:{p.surface};}}
    QFrame#workspace QFrame#empty, QFrame#workspace QFrame#reviewCard {{
        background:{p.page}; border:1px solid {p.line}; border-radius:9px; }}
    QFrame#workspace QTableView QCheckBox::indicator:unchecked, QFrame#workspace QCheckBox::indicator:unchecked {{
        width:14px; height:14px; background:{p.surface}; border:2px solid {p.muted};border-radius:4px; }}
    QFrame#workspace QCheckBox::indicator:unchecked:disabled {{border-color:{p.line};}}
    QFrame#workspace QCheckBox::indicator:checked {{width:14px;height:14px;background:{active};
        border:2px solid {p.accent};border-radius:4px;}}
    QFrame#snapshot QPushButton {{text-align:left;background:transparent;color:{p.text};padding:2px;
        border:0;font:13px 'Segoe UI';}}
    QFrame#snapshot QPushButton:hover:enabled {{background:{p.selection};}}
    QFrame#snapshot QProgressBar {{background:{p.line};border:0;border-radius:3px;}}
    QFrame#snapshot QProgressBar::chunk {{background:{p.accent};border-radius:3px;}}
    QFrame#snapshot QProgressBar[over="true"]::chunk {{background:#c24744;}}
    QFrame#workspace QLabel#guide {{background:{p.page}; color:{p.muted}; border-radius:8px;
        border-left:4px solid {p.accent}; padding:18px; font:14px 'Segoe UI';}}
    QFrame#workspace QLineEdit, QFrame#workspace QComboBox, QFrame#workspace QAbstractSpinBox {{
        background:{p.surface};color:{p.text};padding:6px 9px;border:1px solid {p.line};border-radius:5px;}}
    QFrame#workspace QLineEdit:focus, QFrame#workspace QComboBox:focus,
    QFrame#workspace QAbstractSpinBox:focus {{border:1px solid {p.accent};}}
    QFrame#workspace QTableView, QFrame#workspace QListView {{
        background:{p.surface};color:{p.text};alternate-background-color:{p.page};
        gridline-color:{p.line};selection-background-color:{p.selection};selection-color:{p.text};}}
    QFrame#workspace QHeaderView::section {{background:{p.page};color:{p.text};border:none;padding:6px;}}
    QFrame#workspace QLabel#creationAbilityName {{background:{p.page};color:{p.text};border-radius:6px;}}
    QFrame#workspace QLabel#creationFinalScore {{border:none;color:{p.accent};}}
    QFrame#workspace QPushButton#forgeAction, QFrame#workspace QPushButton#route:checked {{color:white;}}
    QFrame#workspace QCheckBox {{background:transparent; color:{p.text};}}
    QFrame#workspace QLabel#creationRacialAdjustment {{background:{p.page}; color:{p.text};border:none;}}
    QFrame#workspace QTableView QAbstractSpinBox, QFrame#workspace QTableView QLineEdit {{
        padding:2px; min-height:20px;}}
    QLabel#headline {{font: bold 23px Georgia; color:{p.text}; background:transparent;}}
    QLabel#eyebrow {{ font: bold 11px 'Segoe UI'; color:{p.accent}; letter-spacing:1px; background:transparent; }}
    QLabel#footnote {{color:{p.muted}; background:transparent; font: 13px 'Segoe UI';}}
    QLabel#notice {{color:{p.accent}; font:bold 13px 'Segoe UI'; background:transparent;}}
    QLabel#creationAbilityName {{font:600 16px 'Segoe UI'; color:{p.text}; padding:7px;}}
    QLabel#creationFinalScore, QLabel#metric {{font:bold 20px Georgia; color:{p.accent}; background:transparent;}}
    QLabel#creationColumnHeader, QLabel#creationScoreCost {{color:{p.muted}; font:bold 12px 'Segoe UI';}}
    QFrame#banner {{ background:{ink}; border-radius:9px; border-bottom:3px solid #c79959; }}
    QFrame#banner QLabel#hero {{font:bold 23px Georgia; color:#fff9ed; background:transparent;}}
    QFrame#banner QLabel#subhero {{font: 14px 'Segoe UI'; color:#f2d69a; background:transparent;}}
    QListWidget#journey {{background:transparent; border:0;outline:none;}}
    QListWidget#journey::item {{background:transparent; color:{p.muted}; border:none; padding:7px 10px; border-radius:6px;}}
    QListWidget#journey::item:hover {{ background:{p.selection}; color:{p.text}; }}
    QListWidget#journey::item:selected {{background:{ink}; color:white;}}
    QPushButton#forgeAction, QPushButton#route:checked {{
        background:{active}; color:white; border:1px solid {active}; border-radius:6px;
        padding:8px 16px; font:bold 14px 'Segoe UI';
    }}
    QPushButton#forgeAction:hover {{background:{ink};}}
    QPushButton#forgeAction:disabled {{background:{p.selection};color:{p.muted};border-color:{p.line};}}
    QPushButton#route {{background:{p.surface}; color:{p.text}; border:1px solid {p.line};
        border-radius:6px; padding:8px 16px; font:600 14px 'Segoe UI';}}
    QPushButton#route:hover:!checked {{background:{p.selection};}}
    QPushButton#finding {{text-align:left; border:none; border-bottom:1px solid {p.line};
        color:{p.text}; background:{p.surface}; padding:10px;}}
    QPushButton#finding:hover {{background:{p.selection};}}
    QFrame#workspace QTabWidget::pane {{ border:1px solid {p.line}; background:{p.surface}; }}
    QFrame#workspace QTabBar::tab {{background:{p.page}; color:{p.muted}; padding:8px 13px;}}
    QFrame#workspace QTabBar::tab:selected {{color:{p.text};background:{p.surface};border-bottom:3px solid {p.accent};}}
    QFrame#workspace QTextBrowser {{padding:10px; border:1px solid {p.line}; background:{p.surface}; color:{p.text};}}
    QFrame#workspace QScrollArea {{ background:transparent; border:0; }}
    """


def label(text, style="footnote"):
    view = QLabel(text)
    view.setObjectName(style)
    view.setTextFormat(Qt.TextFormat.PlainText)
    view.setWordWrap(True)
    return view


class Snapshot(QFrame):
    allocation = Signal(str)

    def __init__(self):
        super().__init__()
        self.setObjectName("snapshot")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)
        banner = QFrame()
        banner.setObjectName("banner")
        top = QVBoxLayout(banner)
        top.setContentsMargins(12, 12, 12, 12)
        self.portrait = QLabel()
        self.portrait.hide()
        top.addWidget(self.portrait)
        self.name = label("", "hero")
        self.subtitle = label("", "subhero")
        top.addWidget(self.name)
        top.addWidget(self.subtitle)
        layout.addWidget(banner)
        self.build = label("")
        layout.addWidget(self.build)
        layout.addWidget(label("ABILITY SCORES", "eyebrow"))
        self.abilities = {}
        self.scores = {}
        grid = QGridLayout()
        for i, (key, name, short) in enumerate(ABILITIES):
            cell = label("", "metric")
            cell.setTextFormat(Qt.TextFormat.RichText)
            cell.setToolTip(name)
            grid.addWidget(label(short), i // 3 * 2, i % 3)
            grid.addWidget(cell, i // 3 * 2 + 1, i % 3)
            self.abilities[key] = cell
        layout.addLayout(grid)
        self.combat = label("", "notice")
        layout.addWidget(self.combat)
        self.heading = label("ALLOCATION   /   USED", "eyebrow")
        layout.addWidget(self.heading)
        self.budgets = {}
        self.allocations = QVBoxLayout()
        self.allocations.setSpacing(4)
        layout.addLayout(self.allocations)
        self.hint = label("")
        layout.addWidget(self.hint)
        layout.addStretch()

    def update_stats(self, draft, names, adjustments, session=None):
        self.name.setText(draft.name or "New character")
        self.subtitle.setText("   /   ".join(filter(None, (draft.race, draft.alignment, draft.character_type))))
        values = draft.class_values or {}
        self.build.setText("  ·  ".join(filter(None, (
            f"{values['class_name']} {values['level']}" if values else "", *names))))
        scores = {key: base + adjustments.get(key, 0) for key, base in draft.abilities.items()}
        combat = ""
        budgets = []
        if session and draft.class_values:
            repo, cid = session.repository, session.character_id
            calc = CharacterCalculationService(repo, cid)
            scores = {key: result.total for key, result in calc.ability_results().items()}
            stats = calc.combat_results()
            combat = (f"HP  {calc.hit_point_maximum()}     AC  {stats['ac'].total}     "
                      f"BAB  {total_bab(calc.resolved_classes()):+d}\n"
                      f"Fort  {stats['fortitude'].total:+d}    Ref  {stats['reflex'].total:+d}    Will  {stats['will'].total:+d}")
            if calc.resolved_casting_profile().auto_spell_points:
                casting = calc.casting_statistics()
                combat += f"\nCL  {casting.caster_level}      SP  {casting.spell_points_maximum}"
            for item in character_advancement_budgets(repo, cid):
                if item.used or item.total:
                    budgets.append(item)
        self.scores = scores
        for key, cell in self.abilities.items():
            value = scores.get(key, 10)
            cell.setText(f'{value} <span style="font: 13px Segoe UI;">{(value - 10) // 2:+d}</span>')
        self.combat.setText(combat)
        self.heading.setVisible(bool(budgets))
        for control, bar in self.budgets.values():
            control.hide()
            bar.hide()
        for item in budgets:
            if item.key not in self.budgets:
                control = QPushButton()
                control.setAutoDefault(False)
                control.clicked.connect(lambda _, k=item.key: self.allocation.emit(k))
                bar = QProgressBar()
                bar.setFixedHeight(6)
                bar.setTextVisible(False)
                self.allocations.addWidget(control)
                self.allocations.addWidget(bar)
                self.budgets[item.key] = control, bar
            control, bar = self.budgets[item.key]
            title = {"ability_score_increases": "Ability increases", "spells": "Spells"}.get(item.key, item.name)
            suffix = f"   ·   {-item.remaining} over" if item.remaining < 0 else ""
            control.setText(f"{title}     {item.used} / {item.total}{suffix}")
            control.setToolTip(item.explanation)
            bar.setRange(0, max(1, item.used, item.total))
            bar.setValue(item.used)
            if bar.property("over") != (item.remaining < 0):
                bar.setProperty("over", item.remaining < 0)
                bar.style().polish(bar)
            control.show()
            bar.show()
        for view in (self.build, self.combat):
            view.setVisible(bool(view.text()))
