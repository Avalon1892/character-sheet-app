"""Adapt existing sheet editors to a single-decision-at-a-time workspace."""
from __future__ import annotations

from app.catalog_search import matches as search_matches
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox, QFrame, QGridLayout, QHeaderView, QLineEdit, QTableWidget,
    QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy,
    QTabWidget, QVBoxLayout, QWidget,
)

from app.bonded_companion_rules import bonded_companion_grants
from app.ui.character_sheet import CharacterSheetWidget
from app.ui.refined.class_progression import ClassProgressionPage
from app.ui.refined.overview import build_statistics


class CreationEditors(CharacterSheetWidget):
    """Own the normal sheet's editors, but not a second sheet layout or session."""
    refreshed = Signal()
    _classic_statistics_section = build_statistics

    def _show_magic_metric(self, key):
        self._show_combat_breakdown("magic_skill_bonus" if key == "msb" else "magic_skill_defense")

    def refresh_all(self):
        super().refresh_all()
        self.refreshed.emit()

    def flush(self):
        for panel in (self.familiar_panel, self.corpse_puppet_panel, self.phantom_panel):
            if panel._save_timer.isActive():
                panel._save_timer.stop()
                panel._save()


def scrollable(widget):
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setWidget(widget)
    scroll.setFrameShape(QScrollArea.Shape.NoFrame)
    return scroll


class CreationProgression(ClassProgressionPage):
    def refresh(self):
        super().refresh()
        for table in self.tabs.findChildren(QTableWidget):
            table.setMinimumHeight(140)
            table.setColumnWidth(5, 335)


class TrainingPages:
    """One registry for editor presentation, conditional routing and audit links."""

    def __init__(self, sheet):
        self.sheet = s = sheet
        self.groups = {}
        self.tabs = {}
        self.views = {}
        self.conditions = []
        sheet.skills_section.setProperty("freeformManaged", True)
        self.progression = CreationProgression(s)
        self._register("Growth", "Bonuses", "favored_class", scrollable(self._bonuses()))
        self._register("Growth", "Class choices", "class_choices", self._table(
            s.inquisitor_choice_table, "Select a feature, then choose its option.",
            ("Choose option", s._choose_class_feature_choice), ("Clear", s._clear_class_feature_choice),
        ), lambda: bool(s._class_choice_slots))
        self._register("Growth", "Powers", "powers", self._table(
            s.class_power_table, "Choose powers granted by your class.",
            ("Choose powers", s._choose_class_powers), ("Clear", s._clear_class_powers),
        ), lambda: bool(s._class_power_sets))
        self._register("Growth", "Progression", "progression", self.progression)

        magic = lambda: s._class_capabilities.magic
        martial = lambda: s._class_capabilities.martial
        self._register("Spheres", "Traditions", "traditions", self._table(
            s.tradition_table, "Traditions can grant spheres and talents. Choose them before spending your own.",
            ("Casting tradition", lambda: s._add_tradition("Casting"), magic),
            ("Martial tradition", lambda: s._add_tradition("Martial"), martial),
            ("Remove", s._remove_selected_tradition), casting=True,
        ), lambda: magic() or martial())
        self._register("Spheres", "Magic spheres", "magic_spheres", self._table(
            s.sphere_build_table, "Choose a base sphere and any drawbacks before learning its talents.",
            ("Gain sphere", s._add_build_sphere), ("Drawbacks", s._edit_build_drawbacks),
            ("Remove", s._remove_build_sphere),
        ), magic)
        self._register("Spheres", "Martial spheres", "martial_spheres", self._table(
            s.martial_sphere_build_table, "Choose a base sphere and its package before learning talents.",
            ("Gain sphere", s._add_martial_build_sphere), ("Drawbacks", s._edit_martial_build_drawbacks),
            ("Remove", s._remove_martial_build_sphere),
        ), martial)
        self._register("Spheres", "Magic talents", "magic_talents", self._table(
            s.spell_table, "Browse talents from your magic spheres.",
            ("Learn talents", lambda: s._add_spell(sphere_only=True)),
            ("Edit", s._edit_spell), ("Remove", s._remove_spell),
        ), magic)
        self._register("Spheres", "Martial talents", "martial_talents", self._table(
            s.martial_talent_table, "Browse talents from your martial spheres.",
            ("Learn talents", s._add_martial_talent), ("Edit", s._edit_martial_talent),
            ("Remove", s._remove_martial_talent),
        ), martial)
        self._register("Spheres", "Moldable", "moldable", self._table(
            s.moldable_talent_table, "Assign your flexible talent slots.",
            ("Choose talents", s._change_moldable_talents),
        ), lambda: bool(s.moldable_talents_section.property("ruleAvailable")))

        self._register("Training", "Feats", "feats", self._table(
            s.feat_table, "Select your starting feats. The catalog checks prerequisites.",
            ("Choose feats", s._add_feat), ("Edit", s._edit_feat), ("Remove", s._remove_feat),
        ))
        self._register("Training", "Traits", "traits", self._table(
            s.trait_table, "Choose campaign traits if your game uses them.",
            ("Choose traits", s._add_trait), ("Edit", s._edit_trait), ("Remove", s._remove_trait),
        ))
        self._register("Training", "Skills", "skills", self._table(
            s.skill_table, "Distribute ranks together or edit a single skill.",
            ("Allocate ranks", s._resolve_audit_skill_ranks), ("Edit skill", s._edit_skill),
        ))
        self._register("Spells", "Known", "spells", self._table(
            s.spells_known_table, "Spells granted by your class appear here automatically.",
            ("Learn spells", s._add_traditional_spell), ("Edit", s._edit_known_spell),
            ("Remove", s._remove_known_spell),
        ), lambda: s._class_capabilities.traditional_spells)
        self._register("Spells", "Prepared", "spells_prepared", self._table(
            s.spells_prepared_table, "Prepare copies of spells from your list.",
            ("Prepare", s._prepare_known_spell), ("Change copies", s._change_prepared_spell_count),
            ("Remove", s._remove_prepared_spell),
        ), lambda: bool(s.spells_prepared_section.property("ruleAvailable")))
        for key, title in (("animal_identity", "Animal"), ("animal_statistics", "Statistics"),
                           ("animal_training", "Training")):
            panel = self._animal_page() if key == "animal_identity" else s.custom_sections[key]
            self._register("Companions", title, key, scrollable(panel),
                           lambda: s._companion_grant.available)
        for key, title in (("familiar", "Familiar"), ("phantom", "Phantom"), ("corpse_puppet", "Puppet")):
            self._register("Companions", title, key, scrollable(getattr(s, key + "_panel")),
                           lambda k=key: k in self.bonds)
        self._register("Gear", "Inventory", "equipment", self._table(
            s.equipment_table, "Add starting equipment, then wear it to include its bonuses.",
            ("Add items", s._add_equipment), ("Wear", s._wear_equipment),
            ("Unequip", s._remove_equipment_from_use), ("Edit", s._edit_equipment),
            ("Remove", s._remove_equipment),
        ))
        self._register("Gear", "Attacks", "attacks", self._table(
            s.attack_table, "Link attacks to your weapons or choose an attack preset.",
            ("Add attack", s._add_attack), ("Edit", s._edit_attack), ("Remove", s._remove_attack),
        ))
        self._register("Gear", "Money", "money", scrollable(s.currency_section))

        self.empty_titles = {
            s.tradition_table: "Choose your traditions",
            s.sphere_build_table: "Gain a magic sphere",
            s.martial_sphere_build_table: "Gain a martial sphere",
            s.spell_table: "Learn your first magic talent",
            s.martial_talent_table: "Learn your first martial talent",
            s.moldable_talent_table: "Shape your flexible talents",
            s.feat_table: "Choose your first feat",
            s.trait_table: "Add campaign traits",
            s.spells_known_table: "Build your spell list",
            s.spells_prepared_table: "Prepare spells for the day",
            s.equipment_table: "Pack your starting gear",
            s.attack_table: "Set up your attacks",
        }

    def _animal_page(self):
        s = self.sheet
        page = QWidget()
        layout = QVBoxLayout(page)
        s.companion_species.setMinimumContentsLength(12)
        s.companion_species.setSizeAdjustPolicy(
            s.companion_species.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)

        def section(title, fields, columns=3):
            layout.addWidget(QLabel(title, objectName="eyebrow"))
            grid = QGridLayout()
            for i, (name, control) in enumerate(fields):
                row, col = divmod(i, columns)
                grid.setColumnStretch(col, 1)
                grid.addWidget(QLabel(name, objectName="footnote"), row * 2, col)
                control.setMaximumWidth(16777215)
                grid.addWidget(control, row * 2 + 1, col)
            layout.addLayout(grid)

        section("COMPANION", [("Species", s.companion_species), ("Name", s.companion_name),
                              ("Sex", s.companion_sex), ("Type", s.companion_type)], 2)
        layout.addWidget(s.companion_description)
        layout.addWidget(s.companion_source)
        section("VITALS", [("Maximum HP", s.companion_max_hp), ("Current HP", s.companion_hp),
                           ("Temporary HP", s.companion_temp_hp)])
        section("PROGRESSION", [(key.replace("_", " ").capitalize(), field)
                                for key, field in s.companion_identity_values.items()] +
                [("Level adjustment", s.companion_level_adjustment), ("Level override", s.companion_level_override)])
        section("MOVEMENT", [(k.title(), v) for k, v in s.companion_speed_labels.items()], 5)
        reset = QPushButton("Reset statistic adjustments")
        reset.setAutoDefault(False)
        reset.clicked.connect(s._reset_companion_stat_adjustments)
        layout.addWidget(reset, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addStretch()
        return page

    def _register(self, group, title, key, widget, available=lambda: True):
        self.groups.setdefault(group, []).append((title, key, widget, available))
        if group not in self.tabs:
            self.tabs[group] = QTabWidget(self.sheet)
        widget.setParent(self.tabs[group])
        widget.hide()

    def _bonuses(self):
        sheet = self.sheet
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.addWidget(QLabel("Favored class", objectName="headline"))
        hint = QLabel("Divide your favored-class levels between hit points, skill points and special bonuses.")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        layout.addWidget(sheet.favored_class_table)
        layout.addWidget(sheet.favored_class_summary)
        self.asi = QPushButton("Assign ability increases")
        self.asi.setObjectName("forgeAction")
        self.asi.setAutoDefault(False)
        self.asi.clicked.connect(lambda: self._invoke(sheet._resolve_audit_ability_increases))
        layout.addWidget(self.asi, 0, Qt.AlignmentFlag.AlignLeft)
        self.next_choice = QPushButton()
        self.next_choice.setAutoDefault(False)
        self.next_choice.clicked.connect(lambda: self._open("class_choices"))
        layout.addWidget(self.next_choice, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addStretch()
        return page

    def _table(self, table, hint, *actions, casting=False):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(14, 14, 14, 14)
        note = QLabel(hint, objectName="footnote")
        if table in (self.sheet.spells_prepared_table, self.sheet.spells_known_table):
            slots = QLabel(objectName="notice")
            slots.setWordWrap(True)
            layout.addWidget(slots)
            if table is self.sheet.spells_prepared_table:
                self.prepared_summary = slots
            else:
                self.daily_summary = slots
        note.setWordWrap(True)
        layout.addWidget(note)
        if casting:
            self.casting = QWidget()
            row = QHBoxLayout(self.casting)
            row.setContentsMargins(0, 0, 0, 0)
            row.addWidget(QLabel("Casting ability"))
            row.addWidget(self.sheet.casting_ability)
            row.addStretch()
            layout.addWidget(self.casting)
        buttons = QHBoxLayout()
        secondary = []
        primary = []
        for index, (label, callback, *conditions) in enumerate(actions):
            button = QPushButton(label)
            button.setAutoDefault(False)
            if not index or conditions:
                primary.append(button)
                button.setObjectName("forgeAction")
            button.clicked.connect(lambda _, fn=callback: self._invoke(fn))
            if conditions:
                self.conditions.append((button, conditions[0]))
            if (index and not conditions) or table in (
                self.sheet.inquisitor_choice_table, self.sheet.class_power_table
            ):
                secondary.append(button)
                button.setEnabled(False)
                table.itemSelectionChanged.connect(
                    lambda b=button, t=table: b.setEnabled(bool(t.selectedIndexes())))
            buttons.addWidget(button)
        buttons.addStretch()
        toolbar = QWidget()
        buttons.setContentsMargins(0, 0, 0, 0)
        toolbar.setLayout(buttons)
        layout.addWidget(toolbar)
        search = QLineEdit()
        search.setClearButtonEnabled(True)
        search.setPlaceholderText("Filter this list…")
        filters = QHBoxLayout()
        filters.addWidget(search)
        layout.addLayout(filters)
        if table is self.sheet.skill_table:
            self.class_only = QCheckBox("Class skills")
            self.ranked = QCheckBox("Ranked")
            for check in (self.class_only, self.ranked):
                filters.addWidget(check)
                check.toggled.connect(lambda: self._filter(table))

        empty = QFrame(objectName="empty")
        stack = QVBoxLayout(empty)
        stack.addStretch()
        title = QLabel(objectName="headline")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setWordWrap(True)
        stack.addWidget(title)
        caption = QLabel(objectName="footnote")
        caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        caption.setWordWrap(True)
        stack.addWidget(caption)
        center = QHBoxLayout()
        center.addStretch()
        center.addStretch()
        stack.addSpacing(10)
        stack.addLayout(center)
        stack.addStretch()
        layout.addWidget(empty, 1)
        if table in (self.sheet.spell_table, self.sheet.martial_talent_table, self.sheet.spells_prepared_table):
            key, text, base = {
                self.sheet.spell_table: ("magic_spheres", "Gain a magic sphere first", self.sheet.sphere_build_table),
                self.sheet.martial_talent_table: ("martial_spheres", "Gain a martial sphere first", self.sheet.martial_sphere_build_table),
                self.sheet.spells_prepared_table: ("spells", "Learn spells first", self.sheet.spells_known_table),
            }[table]
            shortcut = QPushButton(text)
            shortcut.setAutoDefault(False)
            shortcut.clicked.connect(lambda: self._open(key))
            center.insertWidget(1, shortcut)
            self.conditions.append((shortcut, lambda: not table.rowCount() and not base.rowCount()))
        self.views[table] = (search, secondary, empty, title, caption, note, toolbar, center, primary)
        search.textChanged.connect(lambda: self._filter(table))
        # Run after the sort, and cancel pending work when the page is destroyed.
        sorted_rows = QTimer(page)
        sorted_rows.setSingleShot(True)
        sorted_rows.timeout.connect(lambda: self._filter(table))
        table.horizontalHeader().sortIndicatorChanged.connect(lambda: sorted_rows.start(0))
        table.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        layout.addWidget(table, 1)
        return page

    def _open(self, key):
        group, page = self.targets[key]
        self.tabs[group].setCurrentWidget(page)

    def _filter(self, table):
        search, secondary, empty, title, caption, note, toolbar, center, primary = self.views[table]
        count = table.rowCount()
        searching = count >= 8 or bool(search.text())
        search.setVisible(searching)
        query = search.text().strip().casefold()
        matches = 0
        for i in range(count):
            keep = search_matches(query, *(cell.text() for j in range(table.columnCount())
                                           if (cell := table.item(i, j))))
            if table is self.sheet.skill_table:
                if self.class_only.isChecked() and table.item(i, 1).text() != "■":
                    keep = False
                if self.ranked.isChecked() and table.item(i, 4).text() in ("", "0", "—"):
                    keep = False
            table.setRowHidden(i, not keep)
            matches += keep
        if table.currentRow() >= 0 and table.isRowHidden(table.currentRow()):
            table.clearSelection()
        for control in secondary:
            if control not in primary:
                control.setVisible(bool(matches))
            control.setEnabled(bool(table.selectedIndexes()))
        # A single set of actions moves from the welcome panel to the toolbar.
        destination = toolbar.layout() if count else center
        for index, control in enumerate(primary):
            if destination.indexOf(control) < 0:
                visible = not control.isHidden()
                destination.insertWidget(index if count else destination.count() - 1, control)
                control.setVisible(visible)
        toolbar.setVisible(bool(count))
        table.setVisible(bool(matches))
        empty.setVisible(not matches)
        note.setVisible(bool(matches))
        if not matches:
            if count:
                title.setText("No matches")
                caption.setText("Clear your filters to see all entries.")
            else:
                title.setText(self.empty_titles.get(table, "Nothing selected yet"))
                caption.setText(note.text())

    def _spell_summary(self, label, title, table, column):
        items = [f"Lv {table.item(i, 1).text()}: {table.item(i, column).text()}"
                 for i in range(table.rowCount())]
        label.setText(title + "    " + "    ·    ".join(items))
        label.setVisible(bool(items))

    def _invoke(self, fn):
        changes = self.sheet.repository.sqlite_connection.total_changes
        refreshed = self.sheet._audit_report
        outcome = fn()
        if (getattr(outcome, "changed", False)
                or self.sheet.repository.sqlite_connection.total_changes != changes):
            if refreshed is self.sheet._audit_report:
                self.sheet.refresh_all()
            self.progression.refresh()
        self.fit()

    def fit(self):
        for control, test in self.conditions:
            control.setVisible(test())
        favored = self.sheet.favored_class_table
        favored.setFixedHeight(110)
        favored.verticalHeader().setDefaultSectionSize(46)
        favored.show()
        for table in self.views:
            table.setMinimumSize(0, 110)
            table.setMaximumHeight(16777215)
            table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            self._filter(table)
            if table in (self.sheet.inquisitor_choice_table, self.sheet.class_power_table):
                for i in (1, 2):
                    table.horizontalHeader().setSectionResizeMode(i, QHeaderView.ResizeMode.Stretch)
                table.resizeRowsToContents()
        self._spell_summary(self.prepared_summary, "Open slots", self.sheet.spell_slot_table, 4)
        self._spell_summary(self.daily_summary, "Slots per day", self.sheet.spontaneous_slot_table, 2)

    def available(self):
        s = self.sheet
        level = sum(c.level for c in s.repository.list_class_levels(s.character_id))
        self.asi.setVisible(level >= 4)
        self.next_choice.setVisible(bool(s._class_choice_slots))
        pending = sum(not slot.selected_options for slot in s._class_choice_slots)
        self.next_choice.setText(f"Class choices   ·   {pending} unassigned    →")
        self.bonds = {key for key, grant in bonded_companion_grants(
            s.repository, s.character_id).items() if grant.level > 0}
        self.casting.setVisible(s._class_capabilities.magic)
        self.fit()
        pages = {}
        self.targets = {}
        for group, modules in self.groups.items():
            tabs = self.tabs[group]
            current = tabs.currentWidget()
            enabled = [(title, key, widget) for title, key, widget, test in modules if test()]
            if [tabs.widget(i) for i in range(tabs.count())] != [w for _, _, w in enabled]:
                tabs.clear()
                for title, key, widget in enabled:
                    tabs.addTab(widget, title)
                if tabs.indexOf(current) >= 0:
                    tabs.setCurrentWidget(current)
            for title, key, widget in enabled:
                self.targets[key] = (group, widget)
            if enabled:
                pages[group] = tabs
        return pages
