import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")

from app.catalog_search import CatalogSearchIndex, matches


def test_relevance_is_applied_before_truncation():
    names = ["Firebal", "Ball", "Delayed Fireball", "Fireball Trap", "Fireball"]
    index = CatalogSearchIndex([{"name":n,"description":"mentions fireball" if n=="Ball" else ""} for n in names])
    hits = index.search("fireball","both",limit=4)
    assert hits.total == 5 and hits.limited
    assert [r["name"] for r in hits.records] == ["Fireball","Fireball Trap","Delayed Fireball","Ball"]


def test_flexible_name_matching_and_aliases():
    for text in ("dex belt", "belt dex", "incredible dex", "dex +2 belt", "belt of dexterity"):
        assert matches(text,"Belt of Incredible Dexterity +2")
    assert not matches("dex +2 belt","Belt of Incredible Dexterity +20")
    assert matches("swift movmeent", "Swift Movement")
    assert matches("souls edge","Soul’s Edge")
    assert matches("hp","Hit points")
    assert matches("bab","Base Attack Bonus")
    assert not matches("ac","Acrobatics")
    assert matches("pet","Animal Companion")
    assert matches("money","Currency")
    assert matches("healing","Cure Light Wounds")


def test_field_filters_use_structured_values_and_negation():
    records = [
        dict(name="Fist",category="Talent",sphere="Open Hand",focus_usage="expend"),
        dict(name="Storm",category="Legendary Talent",sphere="Weather",costs=(0,2)),
        dict(name="Cure",casting_time="1 swift action",level=3,price_gp=499,cr_value=5),
    ]
    index = CatalogSearchIndex(records)
    for query, n in [('sphere:"open hand" focus:expend',0),('sphere:weather cost:0',1),
                     ('level:3 action:swift price:<500 cr:5-8',2)]:
        assert index.search(query).records == (records[n],)
    assert index.search("-legendary").total == 2
    assert not index.search("price:<499").total
    assert not index.search("cr:6-8").total
    assert index.search("cost:2 -sphere:weather").total == 0
    assert not index.search("weather -legendary", "name").total
    assert not index.search("open hand -legendary", "name").total


def test_removing_filter_preserves_quoted_names_and_other_filters():
    from PySide6.QtWidgets import QApplication, QLineEdit, QVBoxLayout, QWidget
    from app.ui.search_navigation import add_filter_tags
    app = QApplication.instance() or QApplication([])
    root = QWidget()
    layout = QVBoxLayout(root)
    field = QLineEdit()
    layout.addWidget(field)
    tags = add_filter_tags(field, layout)
    assert tags.isHidden()
    field.setText('fist sphere:"Open Hand" price:<500 -legendary')
    assert not tags.isHidden() and "&lt;500" in tags.text()
    tags.linkActivated.emit("2")
    assert field.text() == 'fist sphere:"Open Hand" -legendary'
    field.clear()
    assert tags.isHidden()
    root.deleteLater()


def test_find_navigates_without_filtering_and_uses_multiple_columns():
    from PySide6.QtWidgets import QApplication,QTableWidget,QTableWidgetItem,QWidget,QVBoxLayout
    from app.ui.refined.table_tools import PageSearchBar
    from app.ui.refined.components import TablePresentation
    app = QApplication.instance() or QApplication([])
    root = QWidget()
    layout = QVBoxLayout(root)
    table = QTableWidget(2,2)
    for row, name in enumerate(("Climb","Acrobatics")):
        table.setItem(row,0,QTableWidgetItem(name))
        table.setItem(row,1,QTableWidgetItem(("STR","DEX")[row]))
    adapter = TablePresentation(table,root)
    bar = PageSearchBar([adapter])
    layout.addWidget(bar)
    layout.addWidget(table)
    root.show()
    app.processEvents()
    bar.mode.setCurrentText("Find")
    bar.field.setText("dex acrobatics")
    bar.apply()
    assert table.currentRow()==1 and not table.isRowHidden(0)
    bar.mode.setCurrentText("Filter")
    adapter.fit()
    assert table.isRowHidden(0)
    root.close()
    root.deleteLater()


def test_sheet_field_filters_and_spellbook_level_zero():
    from types import SimpleNamespace
    from PySide6.QtWidgets import QApplication, QTableWidget, QTableWidgetItem
    from app.ui.search_navigation import table_record
    from app.ui.spellbook_dialog import SpellBookDialog
    from app.spellbook import SpellBookEntry
    app = QApplication.instance() or QApplication([])
    table = QTableWidget(1, 3)
    table.setHorizontalHeaderLabels(["Name", "Spell Cost", "Casting Time"])
    for column, value in enumerate(("Teleport", "0 / 1", "Standard action")):
        table.setItem(0, column, QTableWidgetItem(value))
    record = table_record(SimpleNamespace(table=table, name_column=0), 0)
    index = CatalogSearchIndex([record])
    assert index.search("cost:0 action:standard").total == 1
    assert index.search("cost:1").total == 1
    assert index.search("cost:2").total == 0
    sphere = SpellBookEntry("warp", "Teleport", 0, "Warp", "Warp", "", "sphere", costs=(0,1))
    spell = SpellBookEntry("light", "Light", 0, "Level 0", "Evocation", "", "at_will")
    assert not SpellBookDialog._matches(sphere, "level:0")
    assert SpellBookDialog._matches(spell, "level:0")
    assert SpellBookDialog._matches(sphere, "sphere:warp cost:0")
    table.deleteLater()
