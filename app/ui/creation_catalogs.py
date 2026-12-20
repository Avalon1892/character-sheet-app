"""Inline views of the shared race, class and archetype catalogs."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFormLayout, QHBoxLayout, QHeaderView, QLabel, QPushButton, QSplitter,
    QTabWidget, QVBoxLayout, QWidget,
)

from app.ui.dialogs import ArchetypeSelectionDialog, ClassCatalogDialog, ClassLevelDialog
from app.ui.race_dialog import RaceCatalogDialog
from app.ui.creation_training import scrollable


def button(text, callback, primary=False):
    control = QPushButton(text)
    control.setAutoDefault(False)
    if primary:
        control.setObjectName("forgeAction")
    control.clicked.connect(callback)
    return control


def pane():
    w = QWidget()
    layout = QVBoxLayout(w)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(10)
    return w, layout


def row(*widgets):
    layout = QHBoxLayout()
    for widget in widgets:
        if widget is None:
            layout.addStretch()
        else:
            layout.addWidget(widget)
    return layout


class RaceBrowser(RaceCatalogDialog):
    changed = Signal()

    def _validate(self):
        super()._validate()
        self.changed.emit()

    def build(self):
        self.ability.currentIndexChanged.connect(self._notify)
        self.variant.currentIndexChanged.connect(self._notify)
        left, column = pane()
        self.races.setMinimumWidth(140)
        self.search.setPlaceholderText("Search races…")
        column.addWidget(self.search)
        column.addWidget(self.races)
        right, content = pane()
        self.details.setMinimumWidth(170)
        self.variant.setMinimumContentsLength(12)
        self.variant.setSizeAdjustPolicy(self.variant.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        content.addLayout(row(QLabel("Heritage"), self.variant, None, QLabel("Racial bonus"), self.ability))
        self.tabs = QTabWidget()
        self.tabs.addTab(self.details, "Base traits")
        options, layout = pane()
        self.alternates.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.alternates.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.alternates.setMinimumHeight(155)
        layout.addWidget(self.alternates, 1)
        self.preview = QLabel()
        self.preview.setWordWrap(True)
        self.preview.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.preview)
        layout.addWidget(self.trait_choices_group)
        layout.addWidget(self.choice_details)
        self.tabs.addTab(scrollable(options), "Alternate traits")
        self.tabs.currentChanged.connect(lambda i: self._show_race() if i == 0 else self.alternates.resizeRowsToContents())
        content.addWidget(self.tabs, 1)
        content.addWidget(self.validation)
        self.split = QSplitter()
        self.split.setChildrenCollapsible(False)
        self.split.addWidget(left)
        self.split.addWidget(right)
        self.split.setSizes([230, 620])
        self.details.setPlaceholderText("Select a race to compare its abilities and traits.")
        self._validate()
        return self.split

    def _notify(self):
        if not self._loading:
            self.changed.emit()

    def _alternate_preview(self, row, *args):
        if not hasattr(self, "preview"):
            return
        item = self.alternates.item(row, 0) if row >= 0 else None
        self.preview.setText(item.toolTip() if item else "")

    def _race_changed(self, *args):
        super()._race_changed(*args)
        if hasattr(self, "tabs"):
            self.tabs.setCurrentIndex(0)
            self.preview.clear()


class _Catalog(ClassCatalogDialog):
    chosen = Signal(str)

    def _accept(self):
        entry = self._current_entry()
        if entry:
            self.chosen.emit(str(entry["key"]))


class _Archetypes(ArchetypeSelectionDialog):
    changed = Signal()

    def _archetype_toggled(self, *args):
        super()._archetype_toggled(*args)
        if not self._updating:
            self.changed.emit()

    def _refresh(self):
        super()._refresh()
        if self.results.isVisible():
            self.results.resizeRowsToContents()


class ClassBrowser(QWidget):
    changed = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.editor = None
        self.catalog = c = _Catalog(parent=self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)
        catalog, panel = pane()
        panel.setContentsMargins(10, 10, 10, 10)
        panel.addLayout(row(c.search, c.source, c.category))
        c.results.verticalHeader().hide()
        c.details.setMinimumWidth(240)
        split = c.results.parentWidget()
        split.setSizes([410, 410])
        panel.addWidget(split, 1)
        c.chosen.connect(self.choose)
        panel.addLayout(row(button("Custom class", lambda: self.choose("")), None,
                            button("Choose this class", c._accept, True)))
        self.tabs.addTab(catalog, "Class library")
        self.chosen = QLabel("Choose a class to set its level and archetypes.")
        self.chosen.setTextFormat(Qt.TextFormat.PlainText)
        self.chosen.setWordWrap(True)
        layout.addWidget(self.chosen)
        self.tabs.currentChanged.connect(self._fit)

    def _fit(self):
        if self.editor and self.archetypes:
            self.archetypes.results.resizeRowsToContents()

    def choose(self, key, *, level=None, selected=(), optional=(), choices=None):
        if self.editor and key and key.removeprefix("pathfinder-class:") == str(
            self.editor.preset.currentData()).removeprefix("pathfinder-class:"):
            self.tabs.setCurrentIndex(1)
            return
        if self.editor:
            old = self.tabs.widget(1)
            self.tabs.removeTab(1)
            old.deleteLater()
            self.editor.deleteLater()
        self.editor = d = ClassLevelDialog(self, level, selected_archetype_keys=selected,
                                           selected_optional_feature_keys=optional,
                                           selected_archetype_choices=choices)
        if not level and key:
            d.select_catalog_class(key)
        elif level:
            d._selected_optional_feature_keys = set(optional)
            d._selected_archetype_choices = {k: set(v) for k, v in (choices or {}).items()}
            d._refresh_archetypes()
        page, layout = pane()
        layout.setContentsMargins(10, 10, 10, 10)
        self.archetypes = None
        d.auto_hp.setText("Automatic HP")
        layout.addLayout(row(d.class_name, QLabel("Level"), d.level, None, d.auto_hp, d.hp_gained))
        if not d.preset.currentData():
            custom, form_panel = pane()
            form = QFormLayout()
            for title, field in (("Hit die", d.hit_die), ("Base attack", d.bab), ("Fortitude", d.fort),
                                 ("Reflex", d.reflex), ("Will", d.will)):
                form.addRow(title, field)
            form_panel.addLayout(form)
            form_panel.addStretch()
            layout.addWidget(custom)
        else:
            self.archetypes = a = _Archetypes(d.preset.currentData(), d.archetype_keys, d)
            if a._entries:
                layout.addLayout(row(a.search, a.source))
                a.results.verticalHeader().hide()
                a.details.setMinimumWidth(220)
                splitter = a.results.parentWidget()
                splitter.setSizes([480, 360])
                layout.addWidget(splitter, 1)
                layout.addWidget(a.compatibility_status)
                a.changed.connect(self._archetypes_changed)
            else:
                layout.addWidget(QLabel("This class has no cataloged archetypes."))
                layout.addStretch()
        layout.addWidget(d.optional_exchange_container)
        self.tabs.addTab(scrollable(page), "Level && archetypes" if key else "Custom progression")
        self.tabs.setCurrentIndex(1)
        d.bab.currentIndexChanged.connect(self._update)
        d.fort.currentIndexChanged.connect(self._update)
        d.reflex.currentIndexChanged.connect(self._update)
        d.will.currentIndexChanged.connect(self._update)
        d.level.valueChanged.connect(self._update)
        d.class_name.textChanged.connect(self._update)
        d.hp_gained.valueChanged.connect(self._update)
        self._update()

    def _archetypes_changed(self):
        d = self.editor
        d._selected_archetype_keys = set(self.archetypes.selected_keys)
        d._refresh_archetypes()
        d._apply_archetype_profile()
        self._update()

    def _update(self):
        d = self.editor
        names = [str(self.archetypes._by_key[k]["name"]) for k in d.archetype_keys]
        selection = [d.class_name.text() or "Custom", f"Level {d.level.value()}", *names]
        self.chosen.setText("   /   ".join(selection))
        self.changed.emit()

    def validate(self):
        if not self.editor:
            return "Choose a class from the library or specify a custom progression."
        preset = self.editor.preset.currentData()
        error = self.editor.validation_message()
        if preset != self.editor.preset.currentData():
            key = self.editor.preset.currentData()
            level = self.editor.level.value()
            self.editor.preset.setCurrentIndex(0)
            self.choose(key)
            self.editor.level.setValue(level)
        return error
