"""Secondary views share the live feature models rather than copying character data."""
from html import escape
from app.talent_text import record_blocks, talent_html
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QTableView, QHeaderView, QPushButton, QVBoxLayout, QWidget,
                               QTableWidget, QTableWidgetItem)
from .components import ResponsiveRow


def add_character_references(sheet):
    layout = sheet.refined_pages["build"][2]
    toggle = QPushButton("▸  Class progression  ·  Levels 1–20")
    toggle.setCheckable(True)
    toggle.setObjectName("refinedDisclosure")
    page = sheet.class_progression_page
    page.hide()

    def expand(opened):
        toggle.setText(("▾" if opened else "▸") + "  Class progression  ·  Levels 1–20")
        if opened:
            page.refresh()
        page.setVisible(opened)
        sheet._schedule_table_reflow(sheet.class_table)

    toggle.toggled.connect(expand)
    sheet.progression_toggle = toggle
    layout.insertWidget(2, toggle)
    layout.insertWidget(3, page)

    def panel(kind, source, add, edit):
        box = QWidget()
        box.setObjectName("sheetSection")
        body = QVBoxLayout(box)
        body.addWidget(sheet._section_title(kind + "s"))
        view = QTableView()
        view.setObjectName("character" + kind + "s")
        view.setModel(source.model())
        view.setEditTriggers(QTableView.EditTrigger.NoEditTriggers)
        view.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        view.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        view.verticalHeader().hide()
        view.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        view.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        view.setShowGrid(False)
        view.setFixedHeight(155)

        def select(index):
            source.setCurrentCell(index.row(), 0)
            sheet._show_feature_details(kind)

        view.clicked.connect(select)
        def edit_selected(index):
            select(index)
            edit()

        view.doubleClicked.connect(edit_selected)
        body.addWidget(view)
        button = QPushButton("+ Browse " + kind.lower() + "s")
        button.clicked.connect(add)
        body.addWidget(button)
        return box

    layout.insertWidget(6, ResponsiveRow(
        panel("Feat", sheet.feat_table, sheet._add_feat, sheet._edit_feat),
        panel("Trait", sheet.trait_table, sheet._add_trait, sheet._edit_trait),
        breakpoint=950,
    ))


class DrawbackPanel(QWidget):
    def __init__(self, sheet, kind):
        super().__init__()
        self.setObjectName("sheetSection")
        self.sheet = sheet
        layout = QVBoxLayout(self)
        layout.addWidget(sheet._section_title(kind + " drawbacks"))
        table = self.table = QTableWidget(0, 2)
        table.setHorizontalHeaderLabels(("Sphere", "Drawback & choice"))
        table.setEditTriggers(QTableView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        table.verticalHeader().hide()
        table.cellClicked.connect(lambda row, _: sheet._show_table_row_details(table, row))
        layout.addWidget(table)
        self.hide()

    def refresh(self, records):
        rows = sorted(((getattr(r, "sphere", "") or getattr(r, "school_or_sphere", ""), r)
                       for r in records if r.catalog_category == "Drawback"),
                      key=lambda pair: (pair[0].casefold(), pair[1].name.casefold()))
        self.setVisible(bool(rows))
        table = self.table
        table.setRowCount(len(rows))
        for i, (sphere, record) in enumerate(rows):
            name = record.name + (f" — {record.choice}" if record.choice else "")
            for col, value in enumerate((sphere, name)):
                cell = QTableWidgetItem(value)
                cell.setToolTip(f"<h3>{escape(name)}</h3>" + talent_html(record_blocks(record)))
                table.setItem(i, col, cell)
        self.apply_theme()
        table.setFixedHeight(table.horizontalHeader().sizeHint().height()
                             + min(len(rows), 6) * table.verticalHeader().defaultSectionSize() + 4)

    def apply_theme(self):
        color = QColor("#ffb4aa" if self.sheet.theme == "dark" else "#a12e35")
        for row in range(self.table.rowCount()):
            for col in range(self.table.columnCount()):
                self.table.item(row, col).setForeground(color)
