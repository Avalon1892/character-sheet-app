from __future__ import annotations

from app.catalog_search import matches as search_matches
import html
from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QButtonGroup,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from app.building_blocks.designer import BlockDesignerDialog
from app.building_blocks.persistence import BuildingBlockRepository
from app.building_blocks.registry import BlockRegistry
from app.building_blocks.schemas import BlockDefinition, SheetTab
from app.database import CharacterRepository


class AddPageDialog(QDialog):
    def __init__(self, tabs, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Add page")
        self.setMinimumWidth(440)
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(12)
        title = QLabel("Add a sheet page")
        title.setObjectName("heroTitle")
        root.addWidget(title)
        options = QHBoxLayout()
        group = QButtonGroup(self)
        self.blank = QPushButton("Custom page")
        self.companion = QPushButton("Animal Companion")
        for choice in (self.blank, self.companion):
            choice.setCheckable(True)
            choice.setAutoDefault(False)
            choice.setStyleSheet("QPushButton:checked {background:#25665f;color:white;border:1px solid #25665f;}")
            group.addButton(choice)
            options.addWidget(choice, 1)
        self.blank.setChecked(True)
        root.addLayout(options)
        self.name = QLineEdit()
        self.name.setPlaceholderText("Page name")
        root.addWidget(self.name)
        note = QLabel()
        note.setWordWrap(True)
        note.setObjectName("catalogBehaviorNote")
        root.addWidget(note)
        self.warning = QLabel()
        self.warning.setObjectName("mutedText")
        root.addWidget(self.warning)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.confirm = buttons.addButton("Create page", QDialogButtonBox.ButtonRole.AcceptRole)
        self.confirm.setObjectName("primaryButton")
        self.confirm.setDefault(True)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)
        names = {tab.name.casefold() for tab in tabs}

        def update():
            animal = self.companion.isChecked()
            self.name.setVisible(not animal)
            note.setText("Bring identity, statistics and training to one page. "
                         "Keeps your companion data and requires no class feature."
                         if animal else "Start with an empty page, then choose blocks to put on it.")
            note.setMinimumHeight(4 * note.fontMetrics().lineSpacing() + 16)
            name = self.name.text().strip().casefold()
            duplicate = name in names
            self.warning.setText("That page already exists. Choose another name or restore it.")
            self.warning.setVisible(duplicate and not animal)
            self.confirm.setEnabled(animal or (bool(name) and not duplicate))
            self.confirm.setText("Open companion page" if animal else "Create page")

        self.name.textChanged.connect(update)
        self.companion.toggled.connect(update)
        update()
        self.name.setFocus()


class BuildingBlocksDialog(QDialog):
    def __init__(
        self, character_repository: CharacterRepository, presentation: BuildingBlockRepository,
        registry: BlockRegistry, character_id: int, tabs: tuple[SheetTab, ...], add_block,
        parent=None, *, remove_block=None, current_tab_key: str = "", new_page=None,
        destinations=None, unavailable=None, show_page=None, open_companion=None,
    ) -> None:
        super().__init__(parent)
        self.character_repository = character_repository
        self.presentation = presentation
        self.registry = registry
        self.character_id = character_id
        self.add_block_callback = add_block
        self.remove_block_callback = remove_block
        self.unavailable = unavailable or (lambda definition: "")
        self.show_page = show_page
        self.setWindowTitle("Building Blocks")
        self.resize(990, 650)
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(12)
        header = QHBoxLayout()
        heading = QLabel("Building Blocks")
        heading.setObjectName("heroTitle")
        header.addWidget(heading, 1)
        header.addWidget(QLabel("Page"))
        self.destination = QComboBox()
        self.destination.setMinimumWidth(185)
        header.addWidget(self.destination)
        self._set_pages(tabs, current_tab_key)
        if new_page:
            create_page = QPushButton("+ Add page…")
            def create():
                key = new_page(self)
                if key:
                    self._set_pages(destinations(), key)
                    self._refresh()
                    if key == "companion":
                        self.accept()
            create_page.clicked.connect(create)
            header.addWidget(create_page)
        root.addLayout(header)

        filters = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText("Find a block by name or category…")
        self.category = QComboBox()
        self.source = QComboBox()
        for title, key in (("All blocks", ""), ("On this page", "placed"),
                           ("Built-in", "builtin"), ("My blocks", "custom")):
            self.source.addItem(title, key)
        filters.addWidget(self.search, 1)
        filters.addWidget(self.category)
        filters.addWidget(self.source)
        root.addLayout(filters)

        splitter = QSplitter()
        splitter.setChildrenCollapsible(False)
        self.results = QListWidget()
        self.results.setMinimumWidth(265)
        self.results.setWordWrap(True)
        splitter.addWidget(self.results)
        card = QFrame()
        card.setObjectName("catalogSelectionBasket")
        detail = QVBoxLayout(card)
        detail.setContentsMargins(16, 14, 16, 16)
        detail.setSpacing(10)
        self.title = QLabel()
        self.title.setWordWrap(True)
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setObjectName("catalogTalentTitle")
        detail.addWidget(self.title)
        self.location = QLabel()
        self.location.setTextFormat(Qt.TextFormat.PlainText)
        self.location.setWordWrap(True)
        self.location.setObjectName("catalogBehaviorNote")
        detail.addWidget(self.location)
        self.preview = QTextBrowser()
        detail.addWidget(self.preview, 1)
        self.full_page = QPushButton("Open full Animal Companion page")
        if open_companion:
            def open_full():
                open_companion()
                self.accept()
            self.full_page.clicked.connect(open_full)
        else:
            self.full_page.setEnabled(False)
        detail.addWidget(self.full_page)
        self.add = QPushButton()
        self.add.setObjectName("primaryButton")
        self.add.clicked.connect(self._add)
        detail.addWidget(self.add)
        self.remove_from_page = QPushButton("Remove from page")
        self.remove_from_page.clicked.connect(self._remove_from_page)
        detail.addWidget(self.remove_from_page)
        splitter.addWidget(card)
        splitter.setSizes([415, 535])
        root.addWidget(splitter, 1)
        actions = QHBoxLayout()
        self.template_actions = []
        for label, callback in (("+ New block…", self._create), ("Edit…", self._edit),
                                ("Duplicate…", self._duplicate), ("Delete template", self._delete)):
            button = QPushButton(label)
            button.clicked.connect(callback)
            actions.addWidget(button)
            self.template_actions.append(button)
        actions.addStretch()
        close = QPushButton("Done")
        close.clicked.connect(self.accept)
        actions.addWidget(close)
        root.addLayout(actions)
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)
        self.search.textChanged.connect(self._refresh)
        self.category.currentIndexChanged.connect(self._refresh)
        self.source.currentIndexChanged.connect(self._refresh)
        self.destination.currentIndexChanged.connect(self._refresh)
        self.results.currentItemChanged.connect(self._preview)
        self._reload_categories()
        self._refresh()
        self.search.setFocus()

    def _set_pages(self, tabs, current):
        self.destination.blockSignals(True)
        self.destination.clear()
        for tab in tabs:
            if tab.visible:
                self.destination.addItem(tab.name, tab.key)
        self.destination.setCurrentIndex(max(0, self.destination.findData(current)))
        self.destination.blockSignals(False)


    def _definitions(self) -> tuple[BlockDefinition, ...]:
        return (*self.registry.all(), *self.presentation.list_user_templates())

    def _reload_categories(self) -> None:
        current = str(self.category.currentData() or "")
        categories = sorted({item.category for item in self._definitions()}, key=str.casefold)
        self.category.blockSignals(True); self.category.clear(); self.category.addItem("All categories", "")
        for value in categories: self.category.addItem(value, value)
        self.category.setCurrentIndex(max(0, self.category.findData(current)))
        self.category.blockSignals(False)

    def _refresh(self) -> None:
        query = self.search.text().strip().casefold()
        category = self.category.currentData()
        source = self.source.currentData()
        previous = self._selected()
        self.names = {t.key: t.name + (" (hidden)" if self.destination.findData(t.key) < 0 else "")
                      for t in self.presentation.list_tabs(self.character_id)}
        self.placements = {}
        for instance in self.presentation.list_instances(self.character_id):
            if instance.visible:
                self.placements.setdefault(instance.template_key, []).append(instance.tab_key)
        self.results.clear()
        selected = 0
        for definition in sorted(self._definitions(), key=lambda d: d.name.casefold()):
            if category and definition.category != category: continue
            if source == "builtin" and not definition.builtin: continue
            if source == "custom" and definition.builtin: continue
            pages = self.placements.get(definition.key, [])
            here = self.destination.currentData() in pages
            if source == "placed" and not here: continue
            haystack = f"{definition.name} {definition.description} {definition.category} {definition.default_tab}".casefold()
            if not search_matches(query, haystack, category=definition.category): continue
            if self.unavailable(definition):
                status = "Requires feature"
            elif here:
                status = "On this page"
            elif pages:
                status = self.names.get(pages[0], "Placed")
            else:
                status = "Not placed"
            item = QListWidgetItem(f"{definition.name}\n{definition.category}   ·   {status}")
            item.setData(Qt.ItemDataRole.UserRole, definition)
            if previous and definition.key == previous.key:
                selected = self.results.count()
            self.results.addItem(item)
        if self.results.count():
            self.results.setCurrentRow(selected)
        else:
            self._preview(None)

    def _selected(self) -> BlockDefinition | None:
        item = self.results.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _preview(self, item, _previous=None):
        d = self._selected()
        _, edit, duplicate, delete = self.template_actions
        edit.setVisible(bool(d and not d.builtin))
        delete.setVisible(bool(d and not d.builtin))
        duplicate.setVisible(bool(d and (not d.builtin or d.cells)))
        pages = self.placements.get(d.key, []) if d else []
        here = self.destination.currentData() in pages
        reason = self.unavailable(d) if d else ""
        self.remove_from_page.setEnabled(here and not reason)
        self.remove_from_page.setVisible(here and not reason)
        self.full_page.setVisible(bool(d and d.default_tab == "companion" and self.full_page.isEnabled()))
        self.title.setText(d.name if d else "No matching blocks")
        self.add.setEnabled(bool(d and self.destination.currentData() and not reason))
        if not d:
            self.location.setText("Try a different search or clear the filters.")
            self.add.setText("Add to page")
            self.preview.clear()
            return
        if d.builtin and here:
            action = "View on page"
        elif d.builtin and pages:
            action = "Move to page"
        else:
            action = "Add another copy" if here else "Add to page"
        self.add.setText("Requires feature" if reason else action)
        locations = ", ".join(dict.fromkeys(self.names[k] for k in pages if k in self.names))
        self.location.setText(reason or ("Placed on: " + locations if locations else "Not placed on a page"))
        if d.builtin:
            descriptions = {
                "animal_identity": "Name, species, effective level, movement and hit points.",
                "animal_statistics": "Ability scores, defenses, combat and natural attacks.",
                "animal_training": "Skill ranks, feats, tricks and special abilities.",
                "classic_statistics": "Ability scores, hit points, armor, saving throws and combat maneuvers.",
            }
            text = descriptions.get(d.section_key, "")
            if d.default_tab == "companion":
                text += "\n\nOpen the full page to bring all three companion blocks together, or place this block individually."
            if reason:
                text = "This block is automatic. You can place it once its required feature is available."
            elif pages and not here:
                text += "\n\nMove to " + self.destination.currentText() + " instead of its previous page. Character data stays intact."
            elif here:
                text += " Removing this block hides it from the page without deleting character data."
            else:
                text += " This block uses the current character’s live sheet values."
            self.preview.setPlainText(f"{d.category}  ·  Built-in\n\n{text.strip()}")
        else:
            cells = "".join(f"<li>{html.escape(c.label or c.key)} · {html.escape(c.cell_type)}</li>" for c in d.cells)
            self.preview.setHtml(f"<b>{html.escape(d.category)} · My block</b><p>{html.escape(d.description)}</p>"
                                 f"{d.width} × {d.height}<ul>{cells}</ul>")

    def _placed_on_selected_page(self):
        definition = self._selected()
        if definition is None:
            return ()
        return tuple(i for i in self.presentation.list_instances(self.character_id, self.destination.currentData())
                     if i.template_key == definition.key and i.visible)

    def _add(self):
        definition = self._selected()
        if not definition or not self.add.isEnabled():
            return
        key = self.destination.currentData()
        if self.show_page:
            self.show_page(key)
        if definition.builtin and self._placed_on_selected_page():
            section = getattr(self.parent(), "custom_sections", {}).get(definition.section_key)
            if section:
                self.parent().page_tabs.currentWidget().ensureWidgetVisible(section)
            self.accept()
            return
        try:
            self.add_block_callback(definition, key)
        except ValueError as error:
            QMessageBox.warning(self, "Cannot add block", str(error))
            return
        self._refresh()


    def _remove_from_page(self) -> None:
        definition = self._selected()
        if definition is None:
            return
        tab_key = str(self.destination.currentData() or "")
        try:
            if self.remove_block_callback is not None:
                self.remove_block_callback(definition, tab_key)
            else:
                placed = self._placed_on_selected_page()
                if not placed:
                    raise ValueError("This block is not on the selected tab.")
                self.presentation.set_instance_visible(placed[-1].id, False)
        except ValueError as error:
            QMessageBox.warning(self, "Cannot remove block", str(error))
            return
        self._refresh()

    def _create(self) -> None:
        dialog = BlockDesignerDialog(self.character_repository, self.character_id, parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted: return
        key = self.presentation.unique_template_key(dialog.name.text())
        self.presentation.save_user_template(dialog.definition(key))
        self._reload_categories(); self._refresh()

    def _edit(self) -> None:
        definition = self._selected()
        if definition is None: return
        if definition.builtin:
            QMessageBox.information(self, "Built-in template", "Duplicate this built-in block to create an editable custom template.")
            return
        dialog = BlockDesignerDialog(self.character_repository, self.character_id, definition, self)
        if dialog.exec() != QDialog.DialogCode.Accepted: return
        self.presentation.save_user_template(dialog.definition(definition.key))
        self._reload_categories(); self._refresh()

    def _duplicate(self) -> None:
        definition = self._selected()
        if definition is None: return
        dialog = BlockDesignerDialog(self.character_repository, self.character_id, replace(definition, builtin=False, name=f"{definition.name} Copy", section_key=""), self)
        if dialog.exec() != QDialog.DialogCode.Accepted: return
        key = self.presentation.unique_template_key(dialog.name.text())
        self.presentation.save_user_template(dialog.definition(key))
        self._reload_categories(); self._refresh()

    def _delete(self) -> None:
        definition = self._selected()
        if definition is None: return
        if definition.builtin:
            QMessageBox.information(self, "Built-in template", "Built-in templates cannot be deleted from the catalogue.")
            return
        answer = QMessageBox.question(self, "Delete template?", "Remove this reusable template from the catalogue? Existing placed blocks keep an embedded copy and character data is never deleted.")
        if answer != QMessageBox.StandardButton.Yes: return
        self.presentation.delete_user_template(definition.key)
        self._reload_categories(); self._refresh()
