"""Shared search controls and table navigation."""
from PySide6.QtCore import Qt, QPersistentModelIndex
from PySide6.QtGui import QKeySequence, QShortcut

SEARCH_FIELDS = Qt.ItemDataRole.UserRole + 35


def install_search_shortcut(owner, field):
    shortcut = QShortcut(QKeySequence.StandardKey.Find, owner)
    shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
    def focus_search():
        target = field() if callable(field) else field
        if target is not None and target.isVisible():
            target.setFocus(Qt.FocusReason.ShortcutFocusReason)
            target.selectAll()
    shortcut.activated.connect(focus_search)
    return shortcut


def add_query_filters(field, keys, *, spheres=()):
    """Make expressions discoverable without taking another row of dialog space."""
    from PySide6.QtWidgets import QLineEdit, QMenu, QStyle
    from app.catalog_search import _PART
    choices = {
        "level": range(10), "sphere": spheres, "cost": range(6),
        "action": ("swift","standard","move","immediate","free","full-round"),
        "focus": ("maintain","expend","none"),
        "school": ("abjuration","conjuration","divination","enchantment","evocation",
                   "illusion","necromancy","transmutation","universal"),
        "price": ("<100","<500","<1000","1000-5000",">5000"),
        "cr": ("0-1","1-4","5-8","9-12","13-16","17-20",">20"),
    }
    menu = QMenu(field)
    action = field.addAction(field.style().standardIcon(QStyle.StandardPixmap.SP_ArrowDown),
                             QLineEdit.ActionPosition.TrailingPosition)
    action.setToolTip("Add or remove search filters")
    field.setClearButtonEnabled(True)

    def set_text(text):
        field.setText(text.strip())
        field.setFocus()

    def rebuild():
        menu.clear()
        parts = _PART.findall(field.text())
        for i, part in enumerate(parts):
            if ":" in part or part.startswith("-"):
                menu.addAction("Remove  " + part, lambda checked=False,i=i: set_text(" ".join(parts[:i]+parts[i+1:])))
        if menu.actions():
            menu.addSeparator()
        for key in keys:
            if key.startswith("-"):
                menu.addAction("Exclude " + key[1:], lambda checked=False,k=key: set_text(field.text()+" "+k))
                continue
            sub = menu.addMenu({"cost":"Spell points","cr":"Challenge rating","price":"Price (gp)",
                                "focus":"Martial focus"}.get(key,key.title()))
            remaining = [p for p in parts if not p.casefold().startswith(key+":")]
            for value in choices[key]:
                token = f'{key}:"{value}"' if " " in str(value) else f"{key}:{value}"
                sub.addAction(str(value), lambda checked=False, t=token, r=remaining: set_text(" ".join([*r,t])))

    menu.aboutToShow.connect(rebuild)
    action.triggered.connect(lambda: menu.popup(field.mapToGlobal(field.rect().bottomLeft())))


def add_filter_tags(field, layout):
    """Keep the text as the only source of truth, including typed filters."""
    from html import escape
    from PySide6.QtWidgets import QLabel
    from app.catalog_search import _PART, FIELDS

    tags = QLabel()
    tags.setWordWrap(True)
    tags.setTextFormat(Qt.TextFormat.RichText)
    layout.addWidget(tags)

    def update(text):
        links = []
        for i, part in enumerate(_PART.findall(text)):
            key, sep, value = part.casefold().partition(":")
            if (sep and value and key in FIELDS) or (part.startswith("-") and len(part)>1):
                links.append(f'<a href="{i}">{escape(part)} ×</a>')
        tags.setText("Filters:  " + " &nbsp; · &nbsp; ".join(links))
        tags.setVisible(bool(links))

    def remove(index):
        parts = _PART.findall(field.text())
        del parts[int(index)]
        field.setText(" ".join(parts))
        field.setFocus()

    tags.linkActivated.connect(remove)
    field.textChanged.connect(update)
    update(field.text())
    return tags


def restore_sorting(table, query):
    """Keep relevance order until the player explicitly sorts a result column."""
    header = table.horizontalHeader()
    if query.strip():
        if not header.property("ranked"):
            header.setProperty("previousSort",header.sortIndicatorSection())
        header.setProperty("ranked",True)
        header.setSortIndicator(-1,header.sortIndicatorOrder())
    elif header.property("ranked"):
        header.setSortIndicator(header.property("previousSort"),header.sortIndicatorOrder())
        header.setProperty("ranked",False)
    table.setSortingEnabled(True)


def selected_key(table):
    cell = table.item(table.currentRow(),0)
    return cell.data(Qt.ItemDataRole.UserRole) if cell else None


def restore_selection(table, key):
    if key is not None:
        for row in range(table.rowCount()):
            cell = table.item(row,0)
            if cell and cell.data(Qt.ItemDataRole.UserRole) == key:
                table.selectRow(row)
                return True
    table.setCurrentCell(-1,-1)
    table.clearSelection()
    table.scrollToTop()
    return False


def table_record(adapter, row):
    t = adapter.table
    cells = [t.item(row,c) for c in range(t.columnCount())]
    name = cells[adapter.name_column] if adapter.name_column < len(cells) else None
    if not name or not name.text().strip():
        name = next((x for x in cells if x and x.text().strip()), None)
    if not name:
        return None
    data = {"name": name.text().strip(), "description": " ".join(x.text() for x in cells if x),
            "index": QPersistentModelIndex(t.indexFromItem(name)), "adapter": adapter}
    data.update(name.data(SEARCH_FIELDS) or {})
    for c, cell in enumerate(cells):
        header = t.horizontalHeaderItem(c)
        if not header or not cell:
            continue
        key = header.text().casefold().strip()
        key = {"spell level":"level", "casting time":"action", "spell cost":"cost"}.get(key,key)
        if key == "cost":
            data["costs"] = tuple(part.strip() for part in cell.text().split("/"))
        elif key in ("sphere","level","action","type","school","category"):
            data[key] = cell.text()
    return data
