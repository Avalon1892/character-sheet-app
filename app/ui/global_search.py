"""Search the live character graph first; never mutate it while browsing results."""
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

from PySide6.QtCore import Qt, QEvent, QTimer
from PySide6.QtWidgets import (QDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QVBoxLayout, QTabWidget, QScrollArea, QFrame, QTableWidget)
from app.catalog_search import CatalogSearchIndex
from app.ui.search_navigation import table_record

_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="codex-search")


@lru_cache(maxsize=1)
def codex_index():
    from app.ui.main_window import build_search_index
    return build_search_index()


def _rules(text):
    index = codex_index()
    names = index.search(text, "name", limit=12).records
    return names or index.search(text, "both", limit=12).records


def sheet_records(sheet):
    tabs = sheet.page_tabs
    for i in range(tabs.count()):
        if not tabs.isTabVisible(i):
            continue
        page = tabs.widget(i)
        caption = tabs.tabText(i).replace("&&","&")
        yield dict(name=caption, category="Page", page=page)
        for key, section in sheet.custom_sections.items():
            if not page.isAncestorOf(section) or not section.isVisibleTo(page):
                continue
            definition = sheet.session.registry.get("builtin:"+key)
            title = section.findChild(QLabel, "refinedSectionTitle")
            name = definition.name if definition else title.text() if title else key.replace("_"," ").title()
            if key.startswith("block-instance:"):
                name = section.title.text()
            yield dict(name=name, category=caption, page=page, widget=section)
            if section.isAncestorOf(sheet.level_summary):
                yield dict(name="Base Attack Bonus (BAB)", category=caption, page=page, widget=sheet.level_summary)
            if key == "classic_statistics":
                yield dict(name="Hit Points", category=caption, page=page, widget=section)
            if key in ("classic_statistics", "movement", "load", "currency", "base_abilities"):
                for label in section.findChildren(QLabel):
                    text = label.text().strip().replace("&", "")
                    if (text and text[0].isalpha() and len(text)<40 and text != name
                            and label.isVisibleTo(page) and not label.pixmap()):
                        yield dict(name=text, category=name, page=page, widget=label)
        for adapter in sheet.table_presentations:
            table = adapter.table
            if not page.isAncestorOf(table):
                continue
            section = sheet.session.controller._section_for(table)
            if section is None or not section.isVisibleTo(page):
                continue
            definition = sheet.session.registry.get("builtin:"+str(section.property("customizationId")))
            for row in range(table.rowCount()):
                if adapter.row_visible and not adapter.row_visible(table,row):
                    continue
                record = table_record(adapter, row)
                if record:
                    yield dict(record, page=page, category=definition.name if definition else caption)


def reveal(sheet, result):
    page = result["page"]
    sheet.page_tabs.setCurrentWidget(page)
    widget = result.get("widget")
    if "index" in result:
        adapter = result["adapter"]
        for bar in sheet.refined_page_searches.values():
            if adapter in bar.current_controllers() and (adapter.query or adapter.row_filters):
                bar.clear()
        if adapter.preview_rows:
            adapter.expanded = True
        adapter.fit()
        index = result["index"]
        if not index.isValid():
            return
        widget = adapter.table
        parent = widget.parentWidget()
        while parent and parent is not page:
            if isinstance(parent, QTabWidget):
                for i in range(parent.count()):
                    if parent.widget(i).isAncestorOf(widget) or parent.widget(i) is widget:
                        parent.setCurrentIndex(i)
                        break
            parent = parent.parentWidget()
        widget.setCurrentCell(index.row(), index.column())
        widget.selectRow(index.row())
        sheet.details_button.setChecked(True)
        sheet._show_table_row_details(widget,index.row())
    if not widget:
        if isinstance(page, QScrollArea):
            page.verticalScrollBar().setValue(0)
        return
    def focus():
        if isinstance(widget, QTableWidget):
            widget.scrollToItem(widget.currentItem())
            rect = widget.visualItemRect(widget.currentItem())
            target = widget.viewport()
            rect.setLeft(0)
            rect.setWidth(target.width())
        else:
            target, rect = widget, widget.rect()
        if isinstance(page,QScrollArea):
            point = target.mapTo(page.widget(),rect.topLeft())
            page.ensureVisible(point.x(),point.y(),12,70)
        frame = QFrame(target)
        frame.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        frame.setStyleSheet("border:2px solid #d59b44;background:rgba(222,170,75,35);border-radius:4px")
        frame.setGeometry(rect)
        frame.show()
        QTimer.singleShot(1100,frame.deleteLater)
    QTimer.singleShot(0,widget,focus)

class GlobalSearch(QDialog):
    def __init__(self, sheet, recent):
        super().__init__(sheet)
        self.sheet = sheet
        self.recent = recent
        self.choice = None
        self.pending = None
        self.index = CatalogSearchIndex(sheet_records(sheet))
        _pool.submit(codex_index)
        self.setWindowTitle("Find anything")
        self.resize(710, 510)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16,16,16,12)
        self.field = QLineEdit()
        self.field.setPlaceholderText("Search character, pages and Codex…")
        self.field.setClearButtonEnabled(True)
        from app.ui.search_navigation import add_filter_tags, add_query_filters
        add_query_filters(self.field, ("level","action","focus","price","cost","school","cr","-legendary"))
        layout.addWidget(self.field)
        add_filter_tags(self.field, layout)
        self.list = QListWidget()
        self.list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.list)
        self.hint = QLabel()
        self.hint.setObjectName("mutedText")
        layout.addWidget(self.hint)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.update_results)
        self.poll = QTimer(self)
        self.poll.setInterval(45)
        self.poll.timeout.connect(self.collect)
        self.field.installEventFilter(self)
        self.field.textChanged.connect(self.schedule)
        self.field.returnPressed.connect(self.choose)
        self.list.itemClicked.connect(self.choose)
        self.update_results()
        self.field.setFocus()

    def schedule(self):
        self.timer.start(140)
        self.poll.stop()
        self.list.setEnabled(False)
        if self.pending:
            self.pending.cancel()
        self.hint.setText("Searching…")

    def add_group(self, title, records):
        if not records:
            return
        header = QListWidgetItem(title.upper())
        header.setFlags(Qt.ItemFlag.NoItemFlags)
        font = header.font()
        font.setBold(True)
        header.setFont(font)
        self.list.addItem(header)
        for record in records:
            item = QListWidgetItem(f"{record['name']}    ·    {record.get('category','')}")
            item.setData(Qt.ItemDataRole.UserRole, record)
            self.list.addItem(item)
            if self.list.currentRow() < 0:
                self.list.setCurrentItem(item)

    def update_results(self):
        self.timer.stop()
        self.list.setEnabled(True)
        self.list.clear()
        text = self.field.text().strip()
        if not text:
            self.add_group("Recent searches", [dict(name=t,category="Search again",recent=True) for t in self.recent])
            self.add_group("Pages", [d.record for d in self.index.documents if d.record["category"]=="Page"])
        else:
            results = self.index.search(text,"both",limit=len(self.index.documents)).records
            rows = [r for r in results if "index" in r]
            blocks = [r for r in results if "index" not in r]
            groups = {"On your character":rows[:10],"Sheet pages and blocks":blocks[:7]}
            if results and "index" not in results[0]:
                groups = dict(reversed(groups.items()))
            for heading, records in groups.items():
                self.add_group(heading, records)
        self.hint.setText("↑ ↓  Navigate     Enter  Open     Esc  Close")
        if len(text) >= 2:
            self.pending = _pool.submit(_rules,text)
            self.poll.start()
            self.hint.setText("Searching the Codex…")

    def collect(self):
        if not self.pending.done():
            return
        self.poll.stop()
        try:
            self.add_group("Codex",self.pending.result())
        except Exception as error:
            self.hint.setText(f"Codex unavailable: {error}")
            return
        if not self.list.count():
            from difflib import get_close_matches
            query = self.field.text().strip().casefold()
            names = (d.name for d in self.index.documents)
            if 3 <= len(query) <= 48 and ":" not in query:
                suggestions = get_close_matches(query, names, n=3, cutoff=.55)
                self.add_group("Try instead", [dict(name=t,category="Search again",recent=True)
                                               for t in suggestions])
        self.hint.setText("↑ ↓  Navigate     Enter  Open     Esc  Close" if self.list.count()
                          else "No matches. Try fewer words or remove a filter.")

    def eventFilter(self, obj, event):
        if obj is self.field and event.type()==QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Up,Qt.Key.Key_Down):
            if self.timer.isActive():
                self.update_results()
            step = 1 if event.key()==Qt.Key.Key_Down else -1
            row = self.list.currentRow()+step
            while 0 <= row < self.list.count():
                if self.list.item(row).data(Qt.ItemDataRole.UserRole):
                    self.list.setCurrentRow(row)
                    break
                row += step
            return True
        return super().eventFilter(obj,event)

    def choose(self, clicked=None):
        if self.timer.isActive():
            self.update_results()
            if clicked is not None:
                return
        item = self.list.currentItem()
        data = item.data(Qt.ItemDataRole.UserRole) if item else None
        if not data:
            return
        if data.get("recent"):
            self.field.setText(data["name"])
            self.field.selectAll()
            return
        text = self.field.text().strip()
        if text:
            self.recent[:] = [text]+[old for old in self.recent if old != text][:4]
        self.choice = data
        self.accept()


def open_search(window):
    sheet = window.sheet
    recent = window.search_history.setdefault(sheet.character_id, [])
    dialog = GlobalSearch(sheet, recent)
    if dialog.exec():
        target = dialog.choice
        if "page" in target:
            reveal(sheet,target)
        else:
            window._open_codex(target["target"])
    dialog.poll.stop()
    dialog.timer.stop()
    dialog.deleteLater()
