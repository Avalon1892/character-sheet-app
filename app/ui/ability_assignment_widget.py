"""Reusable ability assignment control for guided character creation."""
from __future__ import annotations

from collections.abc import Mapping
from random import randint

from PySide6.QtCore import QMimeData, Qt, Signal
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import (
    QComboBox, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSpinBox,
    QStackedWidget, QVBoxLayout, QWidget,
)

from app.ability_score_generation import (
    ABILITY_ARRAY_PRESETS,
    ABILITY_ARRAYS_BY_KEY,
    ability_point_buy_cost,
)
from app.models import ABILITIES


class _ScoreHandle(QLabel):
    """Drag the ability label to exchange two scores without cloning a die."""
    swap = Signal(str, str)

    def __init__(self, key, name):
        super().__init__("⠿  " + name)
        self.key = key
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setToolTip("Drag onto another ability name to swap scores")

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            drag = QDrag(self)
            mime = QMimeData()
            mime.setText(self.key)
            drag.setMimeData(mime)
            drag.setPixmap(self.grab())
            drag.exec(Qt.DropAction.MoveAction)

    def dragEnterEvent(self, event):
        if isinstance(event.source(), _ScoreHandle) and event.source().parent() is self.parent():
            event.acceptProposedAction()

    def dropEvent(self, event):
        self.swap.emit(self.key, event.source().key)
        event.acceptProposedAction()


class AbilityAssignmentWidget(QWidget):
    """Assign manual scores or distribute one registered score array."""

    scoresChanged = Signal(dict)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._swapping = False
        self._racial_adjustments: dict[str, int] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        method_row = QHBoxLayout()
        method_row.addWidget(QLabel("Score method"))
        self.method = QComboBox()
        self.method.addItem("Enter scores manually", "manual")
        self.method.addItem("Point buy", "buy")
        self.method.addItem("Roll 4d6, drop lowest", "roll")
        self.rolls = ()
        self.priority = ()
        for preset in ABILITY_ARRAY_PRESETS:
            self.method.addItem(preset.name, preset.key)
            self.method.setItemData(self.method.count() - 1, preset.description, 3)
        method_row.addWidget(self.method, 1)
        self.budget = QSpinBox()
        self.budget.setRange(1, 100)
        self.budget.setValue(20)
        self.budget.setSuffix(" points")
        self.budget.valueChanged.connect(self._emit_scores)
        method_row.addWidget(self.budget)
        self.reroll = QPushButton("Roll again")
        self.reroll.clicked.connect(self._roll)
        method_row.addWidget(self.reroll)
        self.assign = QPushButton("Suggest order")
        self.assign.clicked.connect(self._suggest)
        method_row.addWidget(self.assign)
        self.edit_manually = QPushButton("Unlock")
        self.edit_manually.setToolTip(
            "Keep the current assignment, then unlock every score for free editing."
        )
        self.edit_manually.clicked.connect(self._convert_to_manual)
        self.edit_manually.hide()
        method_row.addWidget(self.edit_manually)
        layout.addLayout(method_row)

        self.help = QLabel(
            "Enter base scores before racial adjustments. Preset arrays can be reassigned "
            "freely; choosing a used value swaps the two assignments."
        )
        self.help.setObjectName("mutedText")
        self.help.setWordWrap(True)
        layout.addWidget(self.help)

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(6)
        for column, text in enumerate(("ABILITY", "BASE", "RACE", "STARTING", "MODIFIER")):
            label = QLabel(text)
            label.setObjectName("creationColumnHeader")
            grid.addWidget(label, 0, column)

        self._editors: dict[str, QStackedWidget] = {}
        self._manual: dict[str, QSpinBox] = {}
        self._array: dict[str, QComboBox] = {}
        self._racial_labels: dict[str, QLabel] = {}
        self._final_labels: dict[str, QLabel] = {}
        self._modifiers = {}
        for row, (key, name, _short) in enumerate(ABILITIES, 1):
            ability = _ScoreHandle(key, name)
            ability.swap.connect(self._swap)
            ability.setObjectName("creationAbilityName")
            grid.addWidget(ability, row, 0)

            stack = QStackedWidget()
            manual = QSpinBox()
            manual.setRange(1, 99)
            manual.setValue(10)
            manual.valueChanged.connect(self._emit_scores)
            array = QComboBox()
            array.currentIndexChanged.connect(
                lambda _index, ability_key=key: self._array_assignment_changed(ability_key)
            )
            stack.addWidget(manual)
            stack.addWidget(array)
            grid.addWidget(stack, row, 1)
            self._editors[key] = stack
            self._manual[key] = manual
            self._array[key] = array

            racial = QLabel("+0")
            racial.setObjectName("creationRacialAdjustment")
            final = QLabel("10")
            final.setObjectName("creationFinalScore")
            grid.addWidget(racial, row, 2)
            grid.addWidget(final, row, 3)
            self._modifiers[key] = QLabel()
            grid.addWidget(self._modifiers[key], row, 4)
            self._racial_labels[key] = racial
            self._final_labels[key] = final
        for column, stretch in enumerate((5, 4, 3, 3, 3)):
            grid.setColumnStretch(column, stretch)
        layout.addLayout(grid)

        self.cost = QLabel("Point-buy total: 0")
        self.cost.setObjectName("creationScoreCost")
        layout.addWidget(self.cost)
        layout.addStretch()

        self._assignments = {}
        self._last_method = None
        self.method.currentIndexChanged.connect(self._method_changed)
        self.method.setCurrentIndex(self.method.findData("standard"))

    def scores(self) -> dict[str, int]:
        if self.method.currentData() in ("manual", "buy"):
            return {key: field.value() for key, field in self._manual.items()}
        return {
            key: int(field.currentData()[1])
            for key, field in self._array.items()
            if isinstance(field.currentData(), tuple)
        }

    def set_scores(self, scores: Mapping[str, int]) -> None:
        self.method.setCurrentIndex(self.method.findData("manual"))
        for key, field in self._manual.items():
            field.blockSignals(True)
            field.setValue(int(scores.get(key, 10)))
            field.blockSignals(False)
        self._emit_scores()

    def set_racial_adjustments(self, adjustments: Mapping[str, int]) -> None:
        self._racial_adjustments = {str(key): int(value) for key, value in adjustments.items()}
        self._update_totals()

    def _method_changed(self, *_args) -> None:
        key = str(self.method.currentData() or "manual")
        previous = self._last_method
        if previous:
            if previous in ("manual", "buy"):
                self._assignments[previous] = [f.value() for f in self._manual.values()]
            else:
                self._assignments[previous] = [f.currentIndex() for f in self._array.values()]
        self._last_method = key
        manual = key in ("manual", "buy")
        self.reroll.setVisible(key == "roll")
        self.budget.setVisible(key == "buy")
        for i, field in enumerate(self._manual.values()):
            field.blockSignals(True)
            if key == "buy":
                field.setRange(7, 18)
            else:
                field.setRange(1, 99)
            if manual and key in self._assignments:
                field.setValue(self._assignments[key][i])
            elif key == "manual" and previous and previous != "buy":
                field.setValue(list(self._array.values())[i].currentData()[1])
            field.blockSignals(False)
        self.help.setText("Drag an ability name onto another to swap scores. " + (
            "Buy base scores from 7 to 18." if key == "buy" else
            "Racial bonuses are applied after assignment."
        ))
        for stack in self._editors.values():
            stack.setCurrentIndex(0 if manual else 1)
        self.edit_manually.setVisible(key != "manual")
        if key == "roll" and not self.rolls:
            self._roll()
        elif not manual:
            self._load_array(key)
        self._emit_scores()

    def _roll(self):
        self._assignments.pop("roll", None)
        self.rolls = tuple(sum(sorted(randint(1, 6) for _ in range(4))[1:]) for _ in ABILITIES)
        self._load_array("roll")
        self._emit_scores()

    def _swap(self, first, second):
        if self.method.currentData() in ("manual", "buy"):
            a, b = self._manual[first], self._manual[second]
            old = a.value()
            a.setValue(b.value())
            b.setValue(old)
        else:
            self._array[first].setCurrentIndex(self._array[second].currentIndex())

    def _suggest(self):
        keys = list(dict.fromkeys((*self.priority, *self._manual)))
        for i, key in enumerate(keys):
            scores = self.scores()
            self._swap(key, max(keys[i:], key=scores.get))

    def restore(self, scores, method, budget):
        self._assignments.clear()
        self._last_method = None
        self.set_scores(scores)
        self._last_method = "manual"
        self.budget.setValue(budget)
        if method == "roll":
            self.rolls = tuple(scores[key] for key in self._manual)
        index = self.method.findData(method)
        if index < 0:
            return
        self.method.setCurrentIndex(index)
        if method in ABILITY_ARRAYS_BY_KEY:
            remaining = list(self._manual)
            for key, value in scores.items():
                match = next(k for k in remaining if self.scores()[k] == value)
                self._swap(key, match)
                remaining.remove(key)

    def _load_array(self, key: str) -> None:
        preset = ABILITY_ARRAYS_BY_KEY.get(key)
        tokens = tuple(enumerate(self.rolls if key == "roll" else preset.scores))
        for assignment, (ability_key, field) in enumerate(self._array.items()):
            field.blockSignals(True)
            field.clear()
            for token, value in tokens:
                field.addItem(str(value), (token, value))
            index = self._assignments[key][assignment] if key in self._assignments else assignment
            field.setCurrentIndex(index)
            field._previous_token = tokens[index]
            field.blockSignals(False)

    def _array_assignment_changed(self, changed_key: str) -> None:
        if self._swapping:
            return
        changed = self._array[changed_key]
        token = changed.currentData()
        if not isinstance(token, tuple):
            return
        previous_token = getattr(changed, "_previous_token", None)
        if previous_token is None:
            previous_token = token
        duplicate = next(
            (
                field for key, field in self._array.items()
                if key != changed_key and field.currentData() == token
            ),
            None,
        )
        if duplicate is not None:
            self._swapping = True
            try:
                index = next(
                    (
                        item_index for item_index in range(duplicate.count())
                        if duplicate.itemData(item_index) == previous_token
                    ),
                    -1,
                )
                if index >= 0:
                    duplicate.setCurrentIndex(index)
                    duplicate._previous_token = previous_token
            finally:
                self._swapping = False
        changed._previous_token = token
        self._emit_scores()

    def _convert_to_manual(self) -> None:
        current = self.scores()
        self.method.setCurrentIndex(self.method.findData("manual"))
        for key, value in current.items():
            self._manual[key].blockSignals(True)
            self._manual[key].setValue(value)
            self._manual[key].blockSignals(False)
        self._emit_scores()

    def _emit_scores(self, *_args) -> None:
        self._update_totals()
        self.scoresChanged.emit(self.scores())

    def _update_totals(self) -> None:
        scores = self.scores()
        for key, base in scores.items():
            adjustment = self._racial_adjustments.get(key, 0)
            self._racial_labels[key].setText(f"{adjustment:+d}")
            self._final_labels[key].setText(str(base + adjustment))
            self._modifiers[key].setText(f"{(base + adjustment - 10) // 2:+d}")
        point_cost = ability_point_buy_cost(scores)
        if self.method.currentData() == "buy":
            self.cost.setText(f"{point_cost} / {self.budget.value()} points   ·   {self.budget.value() - point_cost} remaining")
            return
        self.cost.setText(
            "Point-buy total: outside the 7–18 purchase range"
            if point_cost is None
            else f"Point-buy total: {point_cost}"
        )
