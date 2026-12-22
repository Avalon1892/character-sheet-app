"""Shared weapon and trait choices for catalog picks and existing records."""
from PySide6.QtWidgets import QComboBox, QFormLayout, QWidget
from app.content import item_entries


class ProficiencyChoice(QWidget):
    def __init__(self, kind, current="", parent=None):
        super().__init__(parent)
        self.kind = kind
        self.fields = []
        form = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        self.excluded = set()
        if kind in ("recluse", "weapon_ancestral"):
            box = QComboBox()
            if kind == "recluse":
                box.addItems(["", "Arsmeril", "Crying Leaf", "Ilsurian", "Sanos Forest",
                              "Whistledown", "Turtleback Ferry", "Urglin"])
            else:
                box.addItems(["", "Proficiency", "Weapon Focus"])
            box.setCurrentText(current)
            form.addRow("Settlement" if kind == "recluse" else "Benefit", box)
            self.fields.append(box)
            return
        if kind == "weapon_heirloom":
            self.benefit = QComboBox()
            self.benefit.addItems(["", "Proficiency", "Attacks of opportunity", "Combat maneuver"])
            label, sep, value = current.partition(": ")
            if sep:
                self.benefit.setCurrentText(label)
                current = value
            form.addRow("Benefit", self.benefit)
        categories = {
            "weapon_martial": ("Martial",), "weapon_exotic": ("Exotic",),
            "weapon_blade": ("Exotic",),
            "weapon_heirloom": ("Simple", "Martial"),
        }.get(kind, ("Simple", "Martial", "Exotic"))
        catalog = {e["name"]: e["subcategory"] for e in item_entries()
                   if e.get("subcategory") in ("Simple", "Martial", "Exotic") and "Weapon" in e["family"]}
        self.weapons = {n: c for n, c in catalog.items() if c in categories}
        self.excluded = {n.casefold() for n in catalog} - {n.casefold() for n in self.weapons}
        custom = kind == "weapon_custom"
        values = current.split(" / ") if custom else [current]
        for i in range(5 if custom else 1):
            box = QComboBox()
            box.setEditable(True)
            box.addItems(sorted(self.weapons, key=str.casefold))
            box.setCurrentIndex(-1)
            box.lineEdit().setPlaceholderText("Select or type a weapon")
            if i < len(values):
                box.setEditText(values[i])
            form.addRow(f"Weapon {i + 1}" if custom else "Weapon", box)
            self.fields.append(box)

    def value(self):
        names = [b.currentText().strip() for b in self.fields if b.currentText().strip()]
        if not names:
            return ""
        if self.kind == "weapon_heirloom":
            benefit = self.benefit.currentText()
            return f"{benefit}: {names[0]}" if benefit else ""
        return " / ".join(names)

    def error(self):
        if not self.value():
            return "Complete the selection before saving."
        if self.fields[0].currentText().strip().casefold() in self.excluded:
            return "This weapon is outside the permitted weapon categories."
        if self.kind == "weapon_custom":
            names = self.value().casefold().split(" / ")
            if len(set(names)) != len(names):
                return "Choose different weapons."
            exotic = {n.casefold() for n, category in self.weapons.items() if category == "Exotic"}
            if sum(2 if n in exotic else 1 for n in names) > 5:
                return "Custom Training allows five picks. Exotic weapons count twice."
        return ""


def edit_choice(owner, record, automation):
    kind = automation.get("choice_type", "")
    if not (kind.startswith("weapon_") or kind == "recluse"):
        return
    from PySide6.QtWidgets import QPushButton, QDialog
    from app.ui.dialogs import FeatChoiceDialog
    button = QPushButton(record.choice or "Choose proficiency…")
    owner.layout().insertWidget(1, button)

    def choose():
        dialog = FeatChoiceDialog(kind, automation["choice_label"], [], [], owner, current=owner.choice)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            owner.choice = dialog.choice
            button.setText(dialog.choice)
    button.clicked.connect(choose)
