"""Character and form artwork, stored with the existing portable sheet preferences."""
from PySide6.QtCore import QByteArray, QBuffer, QIODevice, Qt
from PySide6.QtGui import QImage, QImageReader, QPixmap
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout,
                               QLabel, QListWidget, QMessageBox, QPushButton, QVBoxLayout)
from PySide6.QtWidgets import QCheckBox, QFormLayout, QLineEdit, QSpinBox
from app.presentation_storage import SheetStyleStore
from app.models import ABILITIES


def pick_image(parent):
    path, _ = QFileDialog.getOpenFileName(parent, "Choose portrait", "", "Images (*.jpg *.jpeg *.png *.webp)")
    if not path:
        return None
    reader = QImageReader(path)
    reader.setAutoTransform(True)
    image = reader.read()
    if image.isNull():
        QMessageBox.warning(parent, "Portrait", reader.errorString())
        return None
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.scaled(320, 320, Qt.AspectRatioMode.KeepAspectRatio,
                 Qt.TransformationMode.SmoothTransformation).save(buffer, "PNG")
    return bytes(buffer.data().toBase64()).decode("ascii")


def image_from(data):
    if not isinstance(data, str) or len(data) > 800000:
        return QImage()
    return QImage.fromData(QByteArray.fromBase64(data.encode("ascii", "ignore")), "PNG")


class CustomForm(QDialog):
    def __init__(self, item, parent):
        super().__init__(parent)
        self.setWindowTitle("Custom transformation")
        layout = QFormLayout(self)
        self.name = QLineEdit(item.get("name", ""))
        self.name.setMaxLength(26)
        layout.addRow("Form name", self.name)
        self.numbers = {}
        for key, label, low, high in [
            ("speed", "Land speed (ft)", 0, 999), ("armor", "Natural armor", 0, 999),
            *((k, label+" adjustment", -99, 99) for k,label,_ in ABILITIES)
        ]:
            box = QSpinBox()
            box.setRange(low, high)
            box.setValue(item.get(key, 30 if key=="speed" else 0))
            self.numbers[key] = box
            layout.addRow(label, box)
        self.meld = QCheckBox("Meld worn armor, shields and weapons")
        self.meld.setChecked(item.get("meld", True))
        layout.addRow(self.meld)
        self.actions = []
        for i in range(4):
            line = QLineEdit((item.get("actions", []) + [""]*4)[i])
            line.setMaxLength(42)
            line.setPlaceholderText("Bite   +7   1d6+4")
            self.actions.append(line)
            layout.addRow(f"Attack / action {i+1}", line)
        footer = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        footer.accepted.connect(self.accept)
        footer.rejected.connect(self.reject)
        layout.addRow(footer)

    def values(self):
        return dict(name=self.name.text().strip(), meld=self.meld.isChecked(),
                    actions=[line.text().strip() for line in self.actions if line.text().strip()],
                    **{k: box.value() for k,box in self.numbers.items()})


class PortraitDialog(QDialog):
    def __init__(self, repo, cid, parent=None):
        super().__init__(parent)
        from app.alteration import available_forms
        from app.services.character_state import CharacterStateSnapshot
        self.setWindowTitle("Character & form portraits")
        self.resize(540, 360)
        self.store = SheetStyleStore(repo)
        self.repo = repo
        self.custom = repo.export_forms(cid)
        self.cid = cid
        self.art = self.store.get(cid, "portrait")
        self.forms = self.store.get(cid, "form_portraits")
        self.keys = [""] + available_forms(CharacterStateSnapshot.load(repo, cid).magic_talents) + list(self.custom)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Choose a portrait or add a custom form for the PDF and HTML sheets."))
        body = QHBoxLayout()
        layout.addLayout(body, 1)
        self.list = QListWidget()
        self.list.addItems(["Character"] + [self.custom.get(k, {}).get("name", k) for k in self.keys[1:]])
        column = QVBoxLayout()
        body.addLayout(column, 1)
        column.addWidget(self.list)
        actions = QHBoxLayout()
        column.addLayout(actions)
        new = QPushButton("+ Custom form")
        self.edit = QPushButton("Edit")
        self.delete = QPushButton("Delete")
        for button in (new,self.edit,self.delete):
            actions.addWidget(button)
        new.clicked.connect(lambda: self.configure(""))
        self.edit.clicked.connect(lambda: self.configure(self.keys[self.list.currentRow()]))
        self.delete.clicked.connect(self.remove_form)
        panel = QVBoxLayout()
        body.addLayout(panel)
        self.preview = QLabel()
        self.preview.setFixedSize(220, 220)
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        panel.addWidget(self.preview)
        buttons = QHBoxLayout()
        panel.addLayout(buttons)
        choose = QPushButton("Choose image…")
        self.remove = QPushButton("Remove")
        buttons.addWidget(choose)
        buttons.addWidget(self.remove)
        choose.clicked.connect(lambda: self.set_image(pick_image(self)))
        self.remove.clicked.connect(lambda: self.set_image(""))
        self.list.currentRowChanged.connect(self.refresh)
        self.list.setCurrentRow(0)
        footer = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        footer.accepted.connect(self.accept)
        footer.rejected.connect(self.reject)
        layout.addWidget(footer)

    def configure(self, key):
        from uuid import uuid4
        dialog = CustomForm(self.custom.get(key, {}), self)
        while dialog.exec() == QDialog.DialogCode.Accepted:
            item = dialog.values()
            taken = {self.list.item(i).text().casefold() for i,k in enumerate(self.keys) if k != key}
            if item["name"].casefold() in taken | {"", "blank", "blank transformation", "original"}:
                QMessageBox.warning(self, "Name", "Choose a unique, non-blank form name.")
                continue
            if not key:
                key = "custom:" + uuid4().hex
                self.keys.append(key)
                self.list.addItem(item["name"])
            self.custom[key] = item
            self.list.item(self.keys.index(key)).setText(item["name"])
            self.list.setCurrentRow(self.keys.index(key))
            self.refresh()
            break

    def remove_form(self):
        index = self.list.currentRow()
        self.list.setCurrentRow(0)
        key = self.keys.pop(index)
        self.list.takeItem(index)
        del self.custom[key]
        self.forms.pop(key, None)

    def set_image(self, data):
        if data is None:
            return
        key = self.keys[self.list.currentRow()]
        target = self.forms if key else self.art
        if data:
            target[key or "png"] = data
        else:
            target.pop(key or "png", None)
        self.refresh()

    def refresh(self):
        key = self.keys[self.list.currentRow()]
        self.edit.setEnabled(key in self.custom)
        self.delete.setEnabled(key in self.custom)
        image = image_from(self.forms.get(key) if key else self.art.get("png"))
        self.remove.setEnabled(not image.isNull())
        if image.isNull():
            self.preview.setText("Uses character portrait" if key else "No portrait")
        else:
            self.preview.setPixmap(QPixmap.fromImage(image).scaled(
                216, 216, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))

    def accept(self):
        self.repo.save_export_forms(self.cid, self.custom)
        self.store.save(self.cid, "portrait", self.art)
        self.store.save(self.cid, "form_portraits", self.forms)
        super().accept()
