"""Character-aware options shared by PDF and HTML exports."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QGridLayout, QHBoxLayout, QLabel,
    QPushButton, QTabWidget, QVBoxLayout, QWidget,
)

from app.exploitant_rules import MOLDABLE_SOURCE_KEY, moldable_talent_capacity, moldable_talent_kinds
from app.rules import prodigy_level
from app.services.character_calculations import CharacterCalculationService
from app.traditional_spellcasting import traditional_spellbook_blocked_by_archetype


RULE_SECTIONS = {
    "Classes": "Class features",
    "Attacks": "Attacks",
    "Feat": "Feats",
    "Trait": "Traits",
    "Skills": "Skills and DC tables (long)",
    "Spell": "Traditional spells",
    "Martial": "Martial spheres and talents",
    "Magic": "Magic spheres, talents and drawbacks",
    "Moldable": "Moldable talents",
    "Sequence": "Prodigy sequence and imbues",
}


def available_sections(repository, cid):
    calc = CharacterCalculationService(repository, cid)
    state = calc.state
    sections = {"Skills"}
    if calc.attacks():
        sections.add("Attacks")
    if state.classes:
        sections.add("Classes")
    if state.feats:
        sections.add("Feat")
    if state.traits:
        sections.add("Trait")
    if state.martial_talents:
        sections.add("Martial")
    if any(s.system == "Sphere" for s in state.magic_talents):
        sections.add("Magic")
    if (any(s.system != "Sphere" and s.notes for s in state.magic_talents)
            and not traditional_spellbook_blocked_by_archetype(repository, cid)):
        sections.add("Spell")
    if prodigy_level(state.classes):
        sections.add("Sequence")
    capacity = moldable_talent_capacity(repository, cid)
    if capacity and moldable_slots(repository, cid, capacity, moldable_talent_kinds(repository, cid)):
        sections.add("Moldable")
    return sections


def moldable_slots(repository, cid, capacity, kinds):
    return {a.slot_index: a for a in repository.list_flexible_talent_selections(cid, MOLDABLE_SOURCE_KEY)
            if a.talent_kind in kinds and a.slot_index < capacity}


def choose_rules(parent, *, mobile=False, blank_only=False, character=None):
    from app.ui.blank_sheet import BlankSheet
    from app.ui.refined.theme import PALETTES

    dialog = QDialog(parent)
    colors = PALETTES.get(getattr(parent, "theme", "classic"), PALETTES["classic"])
    fmt = "HTML" if mobile else "PDF"
    dialog.setWindowTitle(f"Export as {fmt}")
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(22, 18, 22, 18)
    layout.setSpacing(14)
    tabs = QTabWidget()
    boxes = {}
    if not blank_only:
        sections = (available_sections(parent.repository, character.id)
                    if character else set(RULE_SECTIONS) - {"Sequence", "Moldable"})
        page = QWidget()
        page.setStyleSheet(f"""
            QCheckBox {{ padding: 7px; spacing: 7px; font: 10pt 'Segoe UI';
                background: {colors.surface}; border: 1px solid {colors.line}; border-radius: 5px; }}
            QCheckBox:hover, QCheckBox:focus {{ border-color: {colors.accent}; }}
            QCheckBox::indicator:unchecked {{ border: 1px solid {colors.muted}; border-radius: 3px; }}
        """)
        tabs.addTab(page, "Character sheet")
        body = QVBoxLayout(page)
        body.setContentsMargins(18, 16, 18, 18)
        body.setSpacing(12)
        name = QLabel(character.name if character else "Character sheet")
        name.setTextFormat(Qt.TextFormat.PlainText)
        name.setWordWrap(True)
        name.setObjectName("heroTitle")
        body.addWidget(name)
        body.addWidget(QLabel("Your sheet is included. Choose which rules to append."))
        bar = QHBoxLayout()
        counter = QLabel()
        counter.setObjectName("catalogBasketTitle")
        bar.addWidget(counter, 1)
        body.addLayout(bar)

        def recount():
            count = sum(box.isChecked() for box in boxes.values())
            counter.setText(f"References   {count} / {len(boxes)}")

        def select_all(value):
            for box in boxes.values():
                box.setChecked(value)

        for title, value in (("Select all", True), ("Clear all", False)):
            button = QPushButton(title)
            button.setAutoDefault(False)
            button.clicked.connect(lambda checked=False, value=value: select_all(value))
            bar.addWidget(button)
        for label, keys in (
            ("Character & combat", ("Classes", "Attacks", "Feat", "Trait", "Skills")),
            ("Spells & spheres", ("Spell", "Magic", "Martial", "Moldable", "Sequence")),
        ):
            visible = [key for key in keys if key in sections]
            if not visible:
                continue
            heading = QLabel(label.upper())
            heading.setObjectName("mutedText")
            body.addWidget(heading)
            grid = QGridLayout()
            grid.setHorizontalSpacing(10)
            grid.setVerticalSpacing(10)
            for col in (0, 1):
                grid.setColumnStretch(col, 1)
            for index, key in enumerate(visible):
                box = QCheckBox(RULE_SECTIONS[key])
                box.setObjectName("reference" + key)
                box.setChecked(key != "Skills")
                box.toggled.connect(recount)
                boxes[key] = box
                grid.addWidget(box, index // 2, index % 2)
            body.addLayout(grid)
        recount()
    blank = QWidget()
    tabs.addTab(blank, "Blank sheet")
    form = QVBoxLayout(blank)
    form.setContentsMargins(18, 16, 18, 18)
    form.setSpacing(14)
    form.addWidget(QLabel("A fillable template without character data."))
    companion = QCheckBox("Include a blank Animal Companion page")
    form.addWidget(companion)
    form.addStretch()
    layout.addWidget(tabs)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
    save = buttons.button(QDialogButtonBox.StandardButton.Save)
    save.setObjectName("primaryButton")
    save.setText(f"Save {fmt} as…")
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return None
    if tabs.currentWidget() is blank:
        return BlankSheet(companion.isChecked())
    return {key for key, box in boxes.items() if box.isChecked()}
