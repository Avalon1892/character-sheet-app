"""Card-based startup library for opening and creating characters.

The page deliberately consumes small immutable view models instead of reaching into
the repository itself.  That keeps it reusable if the application later gains a
different persistence layer or additional launcher metadata.
"""

from __future__ import annotations

from app.catalog_search import matches as search_matches
from dataclasses import dataclass

from PySide6.QtCore import QByteArray, Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QStyle,
    QStyleOptionButton,
    QStylePainter,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from app.models import CharacterSummary, ClassLevel


@dataclass(frozen=True, slots=True)
class CharacterLibraryEntry:
    """The display-only character information required by the startup page."""

    character_id: int
    name: str
    class_names: tuple[str, ...]
    total_level: int
    character_type: str
    portrait: str = ""

    @property
    def class_label(self) -> str:
        return " / ".join(self.class_names) if self.class_names else "No class selected"

    @property
    def level_label(self) -> str:
        return f"Level {self.total_level}" if self.total_level else "Level not selected"

    @classmethod
    def from_character(
        cls,
        character: CharacterSummary,
        class_levels: list[ClassLevel] | tuple[ClassLevel, ...],
        portrait: str = "",
    ) -> "CharacterLibraryEntry":
        names: list[str] = []
        for row in class_levels:
            clean_name = row.class_name.strip()
            if clean_name and clean_name not in names:
                names.append(clean_name)
        return cls(
            character_id=character.id,
            name=character.name,
            class_names=tuple(names),
            total_level=sum(max(0, int(row.level)) for row in class_levels),
            character_type=character.character_type,
            portrait=portrait,
        )


class _CardText(QLabel):
    def __init__(self, text):
        super().__init__(text)
        self.full_text = text

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.full_text:
            self.setText(self.fontMetrics().elidedText(
                self.full_text, Qt.TextElideMode.ElideRight, self.contentsRect().width()))


class LibraryCard(QPushButton):
    """Keep button activation and accessibility, lay out the contents separately."""

    def __init__(self, entry=None):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(6)

        def caption(text, role):
            label = _CardText(text)
            label.setObjectName(role)
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            return label

        if entry is None:
            self.setObjectName("createCharacterCard")
            self.setText("＋\n\nCreate New Character")
            layout.addStretch()
            for text, role in (("+", "libraryPlus"), ("Create new character", "libraryName")):
                label = caption(text, role)
                label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                layout.addWidget(label)
            layout.addStretch()
            return
        self.setObjectName("characterLibraryCard")
        self.setText(f"{entry.name}\n\n{entry.class_label}\n{entry.level_label}")
        meta = QHBoxLayout()
        meta.addWidget(caption(entry.character_type.upper(), "libraryType"), 1)
        level = caption(entry.level_label if entry.total_level else "Unleveled", "libraryLevel")
        level.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        meta.addWidget(level)
        layout.addLayout(meta)
        layout.addStretch()
        row = QHBoxLayout()
        row.setSpacing(12)
        if entry.portrait:
            portrait = QPixmap()
            if portrait.loadFromData(QByteArray.fromBase64(entry.portrait.encode("ascii", "ignore"))):
                avatar = QLabel()
                avatar.setObjectName("libraryPortrait")
                avatar.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
                avatar.setPixmap(portrait.scaled(54, 68, Qt.AspectRatioMode.KeepAspectRatio,
                                                 Qt.TransformationMode.SmoothTransformation))
                avatar.setFixedSize(54, 68)
                row.addWidget(avatar)
        info = QVBoxLayout()
        info.addWidget(caption(entry.name, "libraryName"))
        info.addWidget(caption(entry.class_label, "libraryClass"))
        row.addLayout(info, 1)
        layout.addLayout(row)
        layout.addStretch()

    def paintEvent(self, event):
        option = QStyleOptionButton()
        self.initStyleOption(option)
        option.text = ""
        painter = QStylePainter(self)
        painter.drawControl(QStyle.ControlElement.CE_PushButton, option)


class CharacterLibraryPage(QWidget):
    """Responsive startup screen containing character cards and a create card."""

    open_requested = Signal(int)
    create_requested = Signal()

    _MIN_CARD_WIDTH = 270

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("characterLibraryPage")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._entries: tuple[CharacterLibraryEntry, ...] = ()
        self._cards: list[QPushButton] = []
        self._column_count = 0

        outer = QVBoxLayout(self)
        outer.setContentsMargins(34, 28, 34, 28)
        outer.setSpacing(18)

        header = QHBoxLayout()
        titles = QVBoxLayout()
        title = QLabel("Character library")
        title.setObjectName("libraryTitle")
        self.summary = subtitle = QLabel()
        subtitle.setObjectName("librarySubtitle")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        header.addLayout(titles)
        header.addStretch(1)
        self.search = QLineEdit()
        self.search.setObjectName("librarySearch")
        self.search.setPlaceholderText("Find by name, class or ruleset…")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(255)
        self.search.textChanged.connect(lambda: self._reflow(force=True))
        header.addWidget(self.search, 1)
        outer.addLayout(header)

        self.scroll = QScrollArea()
        self.scroll.setObjectName("characterLibraryScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.card_host = QWidget()
        self.card_host.setObjectName("characterLibraryCards")
        self.card_grid = QGridLayout(self.card_host)
        self.card_grid.setContentsMargins(2, 2, 14, 14)
        self.card_grid.setHorizontalSpacing(18)
        self.card_grid.setVerticalSpacing(18)
        self.card_grid.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.scroll.setWidget(self.card_host)
        outer.addWidget(self.scroll, 1)

        self.create_card = LibraryCard()
        self.create_card.setAccessibleName("Create New Character")
        self.create_card.clicked.connect(self.create_requested.emit)
        self._prepare_card(self.create_card)
        self.set_entries(())

    def set_entries(self, entries: list[CharacterLibraryEntry] | tuple[CharacterLibraryEntry, ...]) -> None:
        """Replace the page contents while retaining a deterministic card order."""

        self._entries = tuple(entries)
        for card in self.character_cards():
            card.hide()
            card.deleteLater()
        self._cards.clear()

        for entry in self._entries:
            card = LibraryCard(entry)
            card.setProperty("characterId", entry.character_id)
            card.setProperty("characterType", entry.character_type)
            card.setAccessibleName(
                f"Open {entry.name}, {entry.class_label}, {entry.level_label}"
            )
            card.setToolTip(f"{entry.name}\n{entry.character_type} · {entry.class_label} · {entry.level_label}")
            card.clicked.connect(
                lambda _checked=False, character_id=entry.character_id:
                self.open_requested.emit(character_id)
            )
            self._prepare_card(card)
            self._cards.append(card)

        self._cards.append(self.create_card)
        self.search.clear()
        self._reflow(force=True)

    def character_cards(self) -> tuple[QPushButton, ...]:
        """Return only existing-character cards (primarily useful for UI automation)."""

        return tuple(
            card
            for card in self._cards
            if card.property("characterId") is not None
        )

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt virtual method
        super().resizeEvent(event)
        self._reflow()

    @staticmethod
    def _prepare_card(card: QPushButton) -> None:
        card.setMinimumWidth(238)
        card.setMaximumHeight(180)
        card.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        card.setCursor(Qt.CursorShape.PointingHandCursor)

    def _reflow(self, *, force: bool = False) -> None:
        available = max(self._MIN_CARD_WIDTH, self.width() - 90)
        columns = max(1, min(4, available // (self._MIN_CARD_WIDTH + 18)))
        if not force and columns == self._column_count:
            return
        for column in range(self._column_count):
            self.card_grid.setColumnStretch(column, 0)
        self._column_count = columns
        while self.card_grid.count():
            self.card_grid.takeAt(0)
        query = self.search.text().strip().casefold()
        visible = []
        for card in self._cards:
            match = card.property("characterId") is None or search_matches(query, card.toolTip())
            card.setVisible(match)
            if match:
                visible.append(card)
        count = len(visible) - 1
        self.summary.setText(f"{count} of {len(self._entries)} characters" if query else
                             ("Start your first character" if not count else
                              f"{count} saved character" + ("s" if count != 1 else "")))
        for index, card in enumerate(visible):
            self.card_grid.addWidget(card, index // columns, index % columns)
        for column in range(columns):
            self.card_grid.setColumnStretch(column, 1)

