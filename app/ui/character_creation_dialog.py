"""Responsive character builder. Only the final confirmation writes to the library."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFrame, QGridLayout,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QMessageBox, QPushButton, QStackedWidget,
    QVBoxLayout, QWidget,
)

from app.ability_score_generation import ability_point_buy_cost, validate_ability_scores
from app.archetype_rules import archetype_choice_selections_from_records
from app.character_creation import CharacterCreationDraft
from app.content import archetype_entry, class_entry
from app.creation_session import CreationSession
from app.models import ABILITIES, ALIGNMENTS, CHARACTER_TYPES, SIZES, CharacterDetails
from app.presentation_storage import SheetStyleStore
from app.race_rules import race_modifier_map, resolved_race
from app.traditional_spellcasting import traditional_casting_classes
from app.ui.ability_assignment_widget import AbilityAssignmentWidget
from app.ui.creation_catalogs import ClassBrowser, RaceBrowser, button, pane, row
from app.ui.creation_preview import Snapshot, creator_style, label
from app.ui.creation_training import CreationEditors, TrainingPages, scrollable


class GuidedCharacterCreationDialog(QDialog):
    def __init__(self, parent=None, *, session=None, settings=None):
        super().__init__(parent)
        self.setWindowTitle("Create character")
        self.setObjectName("creator")
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint)
        area = self.screen().availableGeometry()
        self.resize(min(1380, area.width() - 36), min(890, area.height() - 66))
        self.setStyleSheet(creator_style(getattr(parent, "theme", "classic")))
        self.session = session
        self.editors = None
        self.training = None
        self._race_selection = {}
        self._route = []
        self._mode = "guided"
        self._unresolved = False
        self._portrait = ""
        self._disposed = False
        self._loaded = None
        self._ready = False
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.timeout.connect(self._preview)
        self._watch = QTimer(self)
        self._watch.setInterval(300)
        self._watch.timeout.connect(self._check_updates)
        self._changes = -1
        root = QVBoxLayout(self)
        root.setContentsMargins(21, 15, 21, 14)
        root.setSpacing(10)
        root.addLayout(row(label("Create character", "headline"), None,
                           button("Resume draft", self._resume), button("Save draft", self._save)))
        self.steps = QListWidget()
        self.steps.setObjectName("journey")
        self.steps.setFlow(QListWidget.Flow.LeftToRight)
        self.steps.setHorizontalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.steps.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.steps.setSpacing(2)
        self.steps.setFixedHeight(57)
        root.addWidget(self.steps)
        body = QHBoxLayout()
        body.setSpacing(14)
        card = QFrame()
        card.setObjectName("workspace")
        panel = QVBoxLayout(card)
        panel.setContentsMargins(20, 16, 20, 16)
        panel.setSpacing(12)
        self.title = label("", "headline")
        panel.addWidget(self.title)
        self.pages = QStackedWidget()
        panel.addWidget(self.pages, 1)
        body.addWidget(card, 1)
        self.snapshot = Snapshot()
        self.snapshot.allocation.connect(self._allocate)
        self.sidebar = scrollable(self.snapshot)
        self.sidebar.setFixedWidth(285)
        body.addWidget(self.sidebar)
        root.addLayout(body, 1)
        self.back = button("Back", self._go_back)
        self.next = button("Continue", self._go_next, True)
        self.notice = label("", "notice")
        self.skip = button("Next section", lambda: self._advance(1, whole=True))
        self.skip.setToolTip("Skip the remaining tabs in this section. You can return before creating.")
        footer = row(button("Cancel", self.reject), self.notice, None, self.skip, self.back, self.next)
        footer.setStretch(1, 1)
        root.addLayout(footer)
        self.ability_assignment = AbilityAssignmentWidget()
        self.classes = ClassBrowser(self)
        self.review, self.review_layout = pane()
        self.base = {
            "Identity": scrollable(self._identity_page()),
            "Race": self._race_page(),
            "Class": self.classes,
            "Abilities": scrollable(self.ability_assignment),
            "Review": scrollable(self.review),
        }
        self.classes.changed.connect(self._changed)
        self.ability_assignment.scoresChanged.connect(self._changed)
        self.steps.currentRowChanged.connect(self._navigate)
        self._ready = True
        if session:
            self._restore(settings)
        self._compose()
        self._show_step("Identity")
        if settings:
            page = settings.get("page")
            if page in self._route:
                self._navigate(self._route.index(page))
            elif settings.get("panel") and self._mode == "guided":
                self._navigate(4)
                if self.training and settings["panel"] in self.training.targets:
                    self._jump(settings["panel"])

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "sidebar"):
            self.sidebar.setFixedWidth(max(224, min(300, self.width() // 4)))
            self.sidebar.setVisible(self.width() >= 930)

    def _identity_page(self):
        page, layout = pane()
        self.mode_buttons = {}
        self.mode_group = QButtonGroup(self)
        buttons = QHBoxLayout()
        for key, title in (("guided", "Guided"), ("quick", "Quick build"), ("blank", "Blank sheet")):
            control = button(title, lambda _, k=key: self._select_mode(k))
            control.setObjectName("route")
            control.setCheckable(True)
            self.mode_group.addButton(control)
            self.mode_buttons[key] = control
            buttons.addWidget(control)
        self.mode_help = label("")
        layout.addLayout(buttons)
        layout.addWidget(self.mode_help)
        layout.addSpacing(14)
        self.name = QLineEdit()
        self.name.setPlaceholderText("Character name")
        self.player_name = QLineEdit()
        self.player_name.setPlaceholderText("Optional")
        self.character_type = QComboBox()
        self.character_type.addItems(CHARACTER_TYPES)
        self.character_type.currentIndexChanged.connect(self._foundation)
        self.alignment = QComboBox()
        self.alignment.addItems(ALIGNMENTS)
        self.deity = QLineEdit()
        self.deity.setPlaceholderText("Optional")
        fields = QGridLayout()
        fields.setColumnStretch(0, 1)
        fields.setColumnStretch(1, 1)
        fields.setHorizontalSpacing(18)
        fields.setVerticalSpacing(9)
        for i, (text, control) in enumerate((
            ("CHARACTER NAME", self.name), ("RULES FOUNDATION", self.character_type),
            ("PLAYER", self.player_name), ("ALIGNMENT", self.alignment), ("DEITY", self.deity),
        )):
            r, c = divmod(i, 2)
            fields.addWidget(label(text, "eyebrow"), 2*r, c)
            fields.addWidget(control, 2*r+1, c)
            signal = control.textChanged if isinstance(control, QLineEdit) else control.currentTextChanged
            signal.connect(self._changed)
        fields.addWidget(label("PORTRAIT", "eyebrow"), 4, 1)
        self.remove_portrait = button("Remove", lambda: self._set_portrait(""))
        self.remove_portrait.hide()
        fields.addLayout(row(button("Choose image…", self._pick_portrait), self.remove_portrait), 5, 1)
        layout.addLayout(fields)
        layout.addSpacing(15)
        self.guide = label("", "footnote")
        self.guide.setObjectName("guide")
        layout.addWidget(self.guide)
        layout.addStretch()
        self._select_mode("guided")
        self._foundation()
        return page

    def _foundation(self):
        source = self.classes.catalog.source
        source.setCurrentIndex(source.findData("Spheres" if self.character_type.currentIndex() else "Pathfinder"))
        self.guide.setText(
            "SPHERES    /    Start with a class, then choose traditions, base spheres and talents. "
            "For a converted class, switch the class library to Pathfinder and choose its Spheres archetype."
            if self.character_type.currentIndex() else
            "PATHFINDER    /    Choose your class and archetypes, then allocate ranks and feats. "
            "Spell lists, preparation and companions appear when your build grants them."
        )

    def _select_mode(self, key):
        if key == "blank" and (self.classes.editor or self._race_selection or
                              getattr(self, "race", None) and self.race.text()):
            self.mode_buttons[self._mode].setChecked(True)
            self.notice.setText("Save your build first. Start a new character for a blank sheet.")
            return
        self._mode = key
        self.mode_buttons[key].setChecked(True)
        self.mode_help.setText({
            "guided": "Choose a race, class and scores. Your class unlocks the rest of the build.",
            "quick": "Set race, class and scores now. Finish training on your sheet.",
            "blank": "Create a named sheet without a race or class.",
        }[key])
        self.guide.setVisible(key == "guided")
        if self._ready:
            self._compose()
            self._show_step("Identity")

    def _pick_portrait(self):
        path, _ = QFileDialog.getOpenFileName(self, "Portrait", "", "Images (*.jpg *.jpeg *.png *.webp)")
        if not path:
            return
        image = QPixmap(path)
        if image.isNull():
            self.notice.setText("This image could not be opened.")
            return
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        image.scaled(320, 320, Qt.AspectRatioMode.KeepAspectRatio,
                     Qt.TransformationMode.SmoothTransformation).save(buffer, "PNG")
        self._set_portrait(bytes(buffer.data().toBase64()).decode("ascii"))

    def _set_portrait(self, data):
        from PySide6.QtCore import QByteArray
        self._portrait = data
        pic = QPixmap()
        if data and pic.loadFromData(QByteArray.fromBase64(data.encode("ascii"))):
            self.snapshot.portrait.setPixmap(pic.scaled(112, 112, Qt.AspectRatioMode.KeepAspectRatio,
                                                       Qt.TransformationMode.SmoothTransformation))
        self.snapshot.portrait.setVisible(not pic.isNull())
        self.remove_portrait.setVisible(bool(data))

    def _race_page(self):
        page, layout = pane()
        self.race = QLineEdit()
        self.race.setPlaceholderText("Custom race name")
        self.race.textChanged.connect(self._changed)
        self.size = QComboBox()
        self.size.addItems(SIZES)
        self.size.setCurrentText("Medium")
        self.custom = button("Use custom race", self._switch_race)
        self.custom.setCheckable(True)
        layout.addLayout(row(self.race, self.size, self.custom))
        self.race_browser = RaceBrowser(self._race_details(), self)
        self.race_distribution = self.race_browser.build()
        layout.addWidget(self.race_distribution, 1)
        self.race_browser.changed.connect(self._race_changed)
        self._switch_race(False)
        return page

    def _switch_race(self, custom):
        self.race.setReadOnly(not custom)
        self.size.setEnabled(custom)
        self.custom.setText("Browse catalog" if custom else "Use custom race")
        self.race_distribution.setVisible(not custom)
        if custom:
            self._race_selection = {}
            self.race.clear()
            self.race.setPlaceholderText("Custom race name")
            self._refresh_racial_adjustments()
            self.race.setFocus()
        else:
            self._race_changed()

    def _rebuild_race_distribution(self):
        b = self.race_browser
        b._initial = self._race_details()
        b._select_key(b._initial.race_key)
        self._race_changed()

    def _race_changed(self):
        b = self.race_browser
        self._race_selection = b.selection()
        self._base_racial_ability = b.ability
        self._race_trait_ability_controls = b._choice_widgets
        self.race.setText(self._race_selection.get("race_name", ""))
        self.race.setPlaceholderText("Select a race below")
        self.size.setCurrentText(self._race_selection.get("size", "Medium"))
        self._refresh_racial_adjustments()
        self._changed()

    def _race_details(self) -> CharacterDetails:
        selection = self._race_selection
        return CharacterDetails(
            -1,
            player_name=self.player_name.text().strip(),
            race=self.race.text().strip(),
            alignment=self.alignment.currentText(),
            deity=self.deity.text().strip(),
            size=self.size.currentText(),
            race_key=str(selection.get("race_key") or ""),
            race_ability_choice=str(selection.get("ability_choice") or ""),
            race_variant_key=str(selection.get("variant_key") or ""),
            race_alternate_trait_keys=tuple(selection.get("alternate_trait_keys") or ()),
            race_trait_choices=tuple(selection.get("trait_choices") or ()),
        )

    def _refresh_racial_adjustments(self) -> None:
        modifiers = race_modifier_map(self._race_details())
        adjustments = {
            ability: sum(modifier.value for modifier in values if modifier.enabled)
            for ability, values in modifiers.items()
        }
        self.ability_assignment.set_racial_adjustments(adjustments)

    def _compose(self):
        order = ["Identity"]
        if self._mode != "blank":
            order += ["Race", "Class", "Abilities"]
        pages = dict(self.base)
        if self._mode == "guided" and self.training and self.editors.character_id is not None:
            extra = self.training.available()
            pages.update(extra)
            order.extend(extra)
        order.append("Review")
        if order == self._route:
            return
        previous = self.current if self._route else "Identity"
        self.steps.blockSignals(True)
        self.steps.clear()
        while self.pages.count():
            self.pages.removeWidget(self.pages.widget(0))
        self._route = order
        for i, key in enumerate(order, 1):
            self.steps.addItem(f"{i}   {key}")
            self.pages.addWidget(pages[key])
        self.steps.setCurrentRow(order.index(previous) if previous in order else 0)
        self.pages.setCurrentIndex(self.steps.currentRow())
        self.steps.blockSignals(False)

    @property
    def current(self):
        return self._route[self.pages.currentIndex()]

    def _show_step(self, key):
        self.notice.clear()
        idx = self._route.index(key)
        self.steps.blockSignals(True)
        self.steps.setCurrentRow(idx)
        self.steps.scrollToItem(self.steps.currentItem())
        self.steps.blockSignals(False)
        self.pages.setCurrentIndex(idx)
        self.back.setEnabled(idx > 0)
        self.title.setText({
            "Identity": "Who are you building?",
            "Race": "Race & heritage",
            "Class": "Class & archetypes",
            "Abilities": "Assign ability scores",
            "Growth": "Class features & advancement",
            "Training": "Feats, traits & skills",
            "Spheres": "Traditions, spheres & talents",
            "Spells": "Traditional spellcasting",
            "Gear": "Starting equipment",
            "Review": "Review your character",
        }.get(key, key))
        if key == "Class":
            self.classes._fit()
        self._changed()
        self._preview_timer.stop()
        self._preview()
        if key == "Review":
            self._review()

    def _error(self, key):
        if key == "Identity" and not self.name.text().strip():
            return "Enter a character name."
        if key == "Race":
            if not self.race.text().strip():
                return "Select a race or choose a custom race."
            if not self.custom.isChecked():
                b = self.race_browser
                if b.ability.isEnabled() and not b.ability.currentData():
                    return "Assign the flexible racial bonus."
                if not b.buttons.button(QDialogButtonBox.StandardButton.Ok).isEnabled():
                    b.tabs.setCurrentIndex(1)
                    return b.validation.text()
        if key == "Class":
            return self.classes.validate()
        if key == "Abilities":
            editor = self.ability_assignment
            errors = validate_ability_scores(editor.scores())
            if errors:
                return " ".join(errors)
            if editor.method.currentData() == "buy" and ability_point_buy_cost(editor.scores()) > editor.budget.value():
                return "Your base scores exceed the point-buy budget."
        return ""

    def _navigate(self, index):
        if index < 0:
            return
        target = self._route[index]
        if index > self.pages.currentIndex() or target == "Review":
            for key in self._route[:index]:
                error = self._error(key)
                if error:
                    self._show_step(key)
                    self.notice.setText(error)
                    return
            if target == "Abilities" or index > 3 or target == "Review":
                if not self._sync(build=target != "Abilities" and self._mode != "blank"):
                    self._show_step("Class")
                    self.notice.setText("Your previous choices are still saved. Confirm the change to proceed.")
                    return
                before = self.current
                self._compose()
                if target not in self._route or (before == "Abilities" and target == "Review"
                                                  and self._mode == "guided" and index == 4):
                    target = self._route[4]
        if self.editors:
            self.editors.flush()
        self._show_step(target)

    def _go_next(self):
        if self.current == "Review":
            self._accept()
        else:
            self._advance(1)

    def _go_back(self):
        self._advance(-1)

    def _advance(self, direction, whole=False):
        previous = self.current
        tabs = self.training.tabs.get(previous) if self.training else None
        if tabs and not whole:
            index = tabs.currentIndex() + direction
            if 0 <= index < tabs.count():
                self.editors.flush()
                tabs.setCurrentIndex(index)
                return
        self._navigate(self.pages.currentIndex() + direction)
        if self.training and self.current != previous and self.current in self.training.tabs:
            tabs = self.training.tabs[self.current]
            tabs.setCurrentIndex(0 if direction > 0 else tabs.count() - 1)

    def _update_navigation(self, *_):
        if self._disposed or self.pages.currentIndex() < 0:
            return
        tabs = self.training.tabs.get(self.current) if self.training else None
        following = self._route[self.pages.currentIndex() + 1:]
        more = tabs and 0 <= tabs.currentIndex() < tabs.count() - 1
        self.skip.setVisible(bool(more))
        if more:
            destination = tabs.tabText(tabs.currentIndex() + 1)
        elif self.current == "Abilities" and self._mode == "guided":
            destination = "Growth"
        else:
            destination = following[0] if following else ""
        self.next.setText(f"Next: {destination}  →" if destination else "Create character")

    def _sync(self, *, build=False):
        if not self.session:
            self.session = CreationSession()
        session, draft = self.session, self.draft
        old = session.last
        if old and old.class_values and (
            old.class_values["preset_key"] != draft.class_values["preset_key"]
            or old.class_values["level"] > draft.class_values["level"]
            or set(old.archetype_keys) - set(draft.archetype_keys)
        ):
            if QMessageBox.question(self, "Change progression?",
                "This can remove previous class choices and reduce allocated bonuses. "
                "Other selections will be checked again at review. Continue?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                return False
        session.sync(draft)
        repo, cid = session.repository, session.character_id
        if draft.class_values:
            hp = repo.get_hit_points(cid)
            if not hp.auto_calculate:
                repo.update_hit_points(replace(hp, auto_calculate=True))
            self._priority()
        if build:
            if not self.editors:
                self.editors = CreationEditors(repo, self)
                self.editors.hide()
                self.training = TrainingPages(self.editors)
                for tabs in self.training.tabs.values():
                    tabs.currentChanged.connect(self._update_navigation)
                self.editors.refreshed.connect(self._changed)
                self._watch.start()
            if self.editors.character_id != cid or self._loaded != draft:
                self.editors.load_character(cid)
                if self.editors._class_capabilities.magic:
                    profile = repo.get_casting_profile(cid)
                    if not profile.auto_spell_points:
                        repo.update_casting_profile(replace(profile, auto_spell_points=True))
                        self.editors._refresh_casting_profile()
                self._loaded = draft
            self.training.progression.refresh()
        return True

    def _priority(self):
        casting = traditional_casting_classes(self.session.repository, self.session.character_id)
        keys = {short.casefold(): key for key, name, short in ABILITIES}
        keys.update({key: key for key, name, short in ABILITIES})
        ability = keys.get(str(casting[0][1].get("ability", "")).casefold()) if casting else None
        values = self.classes.editor.values
        if not ability and self.session.capabilities.magic:
            ability = self.session.repository.get_casting_profile(self.session.character_id).casting_ability
        if not ability:
            ability = "dexterity" if values["reflex_progression"] == "Good" else "strength"
        self.ability_assignment.priority = (ability, "constitution", "dexterity")
        self.ability_assignment.assign.setToolTip(f"Prioritize {ability.title()}, then Constitution and Dexterity.")

    def _changed(self, *_):
        if not self._ready or not self._route or self._disposed:
            return
        self.notice.clear()
        self._update_navigation()
        self.next.setEnabled(bool(self.name.text().strip()))
        self._preview_timer.start(100)

    def _check_updates(self):
        if self.session and self.session.repository.sqlite_connection.total_changes != self._changes:
            self._preview()

    def _preview(self):
        if self._disposed:
            return
        draft = self.draft
        names = [(archetype_entry(k) or {}).get("name", k) for k in draft.archetype_keys]
        live = self.session if self.session and draft == self.session.last else None
        if self.session:
            changes = self.session.repository.sqlite_connection.total_changes
            if changes != self._changes and self.current not in self.base:
                self._compose()
                self._update_navigation()
            self._changes = changes
        if (self.current == "Abilities" and not live and self.session and self.session.last
                and replace(self.session.last, abilities=draft.abilities) == draft):
            self.session.sync(draft)
            live = self.session
        if live and self.editors:
            self.training.fit()
        self.snapshot.update_stats(draft, names, self.ability_assignment._racial_adjustments, live)
        self.snapshot.hint.setText({
            "Identity": "Your draft stays separate from saved characters until you create it.",
            "Class": "Browse both rulesets. Your class and archetypes determine the next steps.",
            "Abilities": self.ability_assignment.assign.toolTip(),
        }.get(self.current, ""))

        for key, (control, _) in self.snapshot.budgets.items():
            control.setEnabled(bool(self._allocation_target(key)))

    def _allocation_target(self, key):
        if self._mode != "guided" or self.current in ("Identity", "Race", "Class", "Abilities"):
            return None
        targets = self.training.targets
        if key == "talents":
            for step in ("magic_spheres", "martial_spheres"):
                if step in targets:
                    return step
        target = {"ability_score_increases": "favored_class", "skill_points": "skills"}.get(key, key)
        return target if target in targets else None

    def _allocate(self, key):
        target = self._allocation_target(key)
        if target:
            self.editors.flush()
            self._jump(target)

    def _review(self):
        while self.review_layout.count():
            w = self.review_layout.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()
        add = self.review_layout.addWidget
        draft = self.draft
        add(label("   /   ".join(filter(None, (draft.name, draft.race,
                                                draft.character_type, draft.alignment))), "notice"))
        if self._mode == "blank":
            add(label("Blank sheet. You can add a race, class and scores later."))
            self.review_layout.addStretch()
            return
        add(label(self.classes.chosen.text()))
        race = self.race_browser
        if draft.race_key:
            traits = [t["name"] for t in race._entry.get("alternate_racial_traits", ())
                      if t["key"] in draft.race_alternate_trait_keys]
            add(label("  ·  ".join(filter(None, (race.variant.currentText(), *traits,
                race.ability.currentText() if draft.race_ability_choice else "")))))
        add(label("BASE  →  FINAL", "eyebrow"))
        add(label("     ".join(f"{short}  {draft.abilities[k]} → {self.snapshot.scores[k]}"
                              for k, _, short in ABILITIES)))
        repo, cid = self.session.repository, self.session.character_id
        choices = [item.name for item in repo.list_class_feature_selections(cid) if item.name]
        spells = repo.list_spells(cid)
        for title, items in (
            ("Class options", choices),
            ("Traditions", [item.name for item in repo.list_character_traditions(cid)]),
            ("Martial", [item.name for item in repo.list_martial_talents(cid)]),
            ("Magic", [item.name for item in spells if item.system == "Sphere"]),
            ("Spells", [item.name for item in spells if item.system != "Sphere"]),
            ("Feats", [item.name for item in repo.list_feats(cid)]),
            ("Traits", [item.name for item in repo.list_traits(cid)]),
            ("Equipment", [item.name for item in repo.list_equipment(cid)]),
        ):
            if items:
                add(label(f"{title}    /    " + "   ·   ".join(items)))
        self.editors._refresh_character_audit()
        report = self.editors._audit_report
        add(label(report.status_text, "headline"))
        self._unresolved = bool(report.errors or report.choices)
        for finding in report.active_findings:
            target = self._destination(finding)
            card = QFrame(objectName="reviewCard")
            body = QGridLayout(card)
            body.setColumnStretch(0, 1)
            body.addWidget(label(f"{finding.severity.upper()}    /    {finding.title}", "notice"), 0, 0)
            if finding.summary:
                body.addWidget(label(finding.summary), 1, 0)
            if target:
                action = button("Resolve   →", lambda _, t=target, f=finding: self._jump(t, f))
                action.setToolTip(finding.details or finding.summary)
                body.addWidget(action, 0, 1, 2, 1)
            add(card)
        self.review_layout.addStretch()

    def _destination(self, f):
        key = {"talents": "magic_talents" if self.editors._class_capabilities.magic else "martial_talents",
               "ability_score_increases": "favored_class", "casting_profile": "traditions",
               "class_choices": "powers" if f.resolver_key == "class-power" else "class_choices",
               "martial-sphere-choice": "martial_spheres", "magic-sphere-choice": "magic_spheres"}
        if f.resolver_key == "race-choice":
            return "Race"
        if f.resolver_key == "archetype-choice":
            return "Class"
        target = key.get(f.resolver_key, key.get(f.action_key, f.action_key))
        if self._mode == "guided" and target in self.training.targets:
            return target
        return None

    def _jump(self, target, finding=None):
        if target in self.base:
            self._show_step(target)
        else:
            group, widget = self.training.targets[target]
            self.training.tabs[group].setCurrentWidget(widget)
            self._show_step(group)
            if target in {"class_choices", "powers"} and finding:
                table = (self.editors.class_power_table if target == "powers" else
                         self.editors.inquisitor_choice_table)
                for i in range(table.rowCount()):
                    identity = table.item(i, 0).data(Qt.ItemDataRole.UserRole)
                    if tuple(identity) == (finding.subject.class_level_id, finding.subject.key):
                        table.selectRow(i)
                        break

    def _save(self):
        if not self.name.text().strip():
            self.notice.setText("Name the draft before saving.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save draft", "Character.draft.json", "Draft (*.json)")
        if not path:
            return
        try:
            self.save_draft(Path(path))
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Cannot save draft", str(exc))

    def save_draft(self, path):
        if self.editors:
            self.editors.flush()
        if self.classes.editor and not self.classes.editor.class_name.text().strip():
            raise ValueError("Name your custom class first.")
        if self._sync():
            self._store_portrait()
            panel = ""
            if self.training and self.current in self.training.tabs:
                active = self.training.tabs[self.current].currentWidget()
                panel = next((k for k, (_, w) in self.training.targets.items() if w is active), "")
            self.session.save(path, {
                "page": self.current, "panel": panel, "mode": self._mode,
                "method": self.ability_assignment.method.currentData(),
                "budget": self.ability_assignment.budget.value(),
            })
            self.notice.setText("Draft saved.")

    def _store_portrait(self):
        SheetStyleStore(self.session.repository).save(self.session.character_id, "portrait",
                                                      {"png": self._portrait} if self._portrait else {})

    def _resume(self):
        path, _ = QFileDialog.getOpenFileName(self, "Resume draft", "", "Draft (*.json)")
        if not path:
            return
        loaded = CreationSession()
        try:
            settings = loaded.resume(Path(path))
            resumed = GuidedCharacterCreationDialog(self.parentWidget(), session=loaded, settings=settings)
        except (ValueError, KeyError, TypeError, OSError, StopIteration, IndexError) as exc:
            loaded.close()
            QMessageBox.warning(self, "Cannot resume draft", str(exc))
            return
        if resumed.exec() == QDialog.DialogCode.Accepted:
            self._resumed = resumed
            self.accept()
        else:
            resumed.dispose()
            resumed.deleteLater()

    def _restore(self, settings):
        repo, cid = self.session.repository, self.session.character_id
        summary = repo.list_characters()[0]
        self.name.setText(summary.name)
        self.character_type.setCurrentText(summary.character_type)
        self._select_mode(settings.get("mode", "guided"))
        self._set_portrait(SheetStyleStore(repo).get(cid, "portrait").get("png", ""))
        details = repo.get_character_details(cid)
        self.player_name.setText(details.player_name)
        self.alignment.setCurrentText(details.alignment)
        self.deity.setText(details.deity)
        if details.race_key:
            self.race_browser._initial = details
            self.race_browser._select_key(details.race_key)
        elif details.race:
            self.custom.click()
            self.race.setText(details.race)
            self.size.setCurrentText(details.size)
        levels = repo.list_class_levels(cid)
        if levels:
            level = levels[0]
            selections = repo.list_class_feature_selections(cid)
            self.classes.choose(level.preset_key, level=level,
                selected=repo.list_class_archetype_keys(cid).get(level.id, ()),
                optional=tuple(r.feature_key for r in selections if r.option_type == "Archetype exchange"),
                choices=archetype_choice_selections_from_records(selections))
        self.ability_assignment.restore(repo.get_ability_scores(cid),
                                        settings.get("method", "manual"), settings.get("budget", 20))
        self.session.sync(self.draft)

    def _accept(self):
        if self.current != "Review":
            return
        for key in self._route[:-1]:
            error = self._error(key)
            if error:
                self._show_step(key)
                self.notice.setText(error)
                return
        if self._mode != "blank" and self._unresolved:
            if QMessageBox.question(self, "Finish later?",
                "There are unresolved choices or conflicts. Create the character and finish on the sheet?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                return
        self.accept()

    def commit(self, repository):
        if hasattr(self, "_resumed"):
            return self._resumed.commit(repository)
        if self.result() != QDialog.DialogCode.Accepted:
            raise ValueError("Confirm the character before creating it.")
        self._store_portrait()
        if self.editors:
            repo, cid = self.session.repository, self.session.character_id
            hp = repo.get_hit_points(cid)
            calc = self.editors._calculator()
            maximum = calc.hit_point_maximum()
            repo.update_hit_points(replace(hp, current=maximum, maximum=maximum))
            if self.editors._class_capabilities.magic:
                profile = repo.get_casting_profile(cid)
                repo.update_casting_profile(replace(profile,
                    spell_points_current=calc.casting_statistics().spell_points_maximum))
        return self.session.commit(repository)

    def dispose(self):
        if self._disposed:
            return
        self._disposed = True
        self._preview_timer.stop()
        self._watch.stop()
        if hasattr(self, "_resumed"):
            self._resumed.dispose()
            self._resumed.deleteLater()
        if self.editors:
            self.editors.dispose()
        if self.session:
            self.session.close()

    def reject(self):
        self.dispose()
        super().reject()

    @property
    def draft(self) -> CharacterCreationDraft:
        dialog = self.classes.editor
        race = self._race_selection
        values = dict(dialog.values) if dialog else None
        if values and values["preset_key"]:
            entry = class_entry(values["preset_key"])
            if entry:
                values["preset_key"] = entry["key"]
        return CharacterCreationDraft(
            name=self.name.text().strip(),
            character_type=self.character_type.currentText(),
            player_name=self.player_name.text().strip(),
            race=self.race.text().strip(),
            alignment=self.alignment.currentText(),
            deity=self.deity.text().strip(),
            size=self.size.currentText(),
            race_key=str(race.get("race_key") or ""),
            race_ability_choice=str(race.get("ability_choice") or ""),
            race_variant_key=str(race.get("variant_key") or ""),
            race_alternate_trait_keys=tuple(race.get("alternate_trait_keys") or ()),
            race_trait_choices=tuple(race.get("trait_choices") or ()),
            abilities=(self.ability_assignment.scores() if self._mode != "blank" else {k: 10 for k, _, _ in ABILITIES}),
            class_values=values,
            archetype_keys=(dialog.archetype_keys if dialog else ()),
            optional_feature_keys=(dialog.selected_optional_feature_keys if dialog else ()),
            archetype_choice_values=(dialog.archetype_choice_values if dialog else {}),
        )
