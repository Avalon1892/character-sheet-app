import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication, QDialog, QDoubleSpinBox, QSpinBox, QStyle, QStyleOptionSpinBox, QVBoxLayout,
)

from app.ui.dialog_theme import dialog_stylesheet
from app.ui.refined.theme import stylesheet
from app.ui.theme import style_sheet


def test_stepper_artwork_and_mouse_targets():
    app = QApplication.instance() or QApplication([])
    for theme in ("classic", "dark"):
        for style in (style_sheet, stylesheet, dialog_stylesheet):
            dialog = QDialog()
            dialog.setStyleSheet(style(theme))
            layout = QVBoxLayout(dialog)
            fields = (QSpinBox(), QDoubleSpinBox())
            for field in fields:
                field.setValue(5)
                layout.addWidget(field)
            dialog.show()
            app.processEvents()
            for field in fields:
                option = QStyleOptionSpinBox()
                field.initStyleOption(option)
                for part, result in ((QStyle.SC_SpinBoxUp, 6), (QStyle.SC_SpinBoxDown, 5)):
                    rect = field.style().subControlRect(QStyle.CC_SpinBox, option, part, field)
                    assert field.lineEdit().geometry().right() < rect.left()
                    assert rect.width() >= 20
                    # Check actual ink, not just the clickable blank rectangles.
                    pixels = field.grab(rect.adjusted(4, 2, -4, -2)).toImage()
                    light = [pixels.pixelColor(x, y).lightness() for x in range(pixels.width())
                             for y in range(pixels.height())]
                    assert max(light) - min(light) > 60
                    QTest.mouseClick(field, Qt.LeftButton, pos=rect.center())
                    assert field.value() == result
            dialog.close()
