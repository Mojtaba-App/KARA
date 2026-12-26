"""RTL input helpers so Persian fields keep a right-side caret."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QTextOption
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QLineEdit,
    QPlainTextEdit,
    QTextEdit,
    QWidget,
)

LATIN_INPUT_PROPERTY = "karaLatinInput"
_INSTALLED_FILTER: RtlInputFilter | None = None


class RtlInputFilter(QObject):
    """Keep focused text inputs right-aligned unless they are marked Latin."""

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() in {QEvent.Type.FocusIn, QEvent.Type.Show, QEvent.Type.Polish}:
            apply_rtl_input(watched)
        return super().eventFilter(watched, event)


def install_rtl_input_filter(application: QApplication) -> RtlInputFilter:
    """Install one application-wide filter for text-entry widgets."""
    global _INSTALLED_FILTER
    if _INSTALLED_FILTER is None:
        _INSTALLED_FILTER = RtlInputFilter(application)
        application.installEventFilter(_INSTALLED_FILTER)
    return _INSTALLED_FILTER


def mark_latin_input(widget: QWidget) -> None:
    """Keep emails and other Latin identifiers left-to-right."""
    widget.setProperty(LATIN_INPUT_PROPERTY, True)
    widget.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
    if isinstance(widget, QLineEdit):
        widget.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        widget.setCursorMoveStyle(Qt.CursorMoveStyle.LogicalMoveStyle)


def apply_rtl_input(widget: QObject) -> None:
    """Right-align a text input and place an empty caret on the right edge."""
    if not isinstance(widget, QWidget):
        return
    if widget.property(LATIN_INPUT_PROPERTY) is True:
        return
    if isinstance(widget, QLineEdit):
        _apply_line_edit(widget)
        return
    if isinstance(widget, QPlainTextEdit | QTextEdit):
        _apply_text_edit(widget)
        return
    if isinstance(widget, QComboBox) and widget.isEditable():
        line_edit = widget.lineEdit()
        if line_edit is not None:
            _apply_line_edit(line_edit)


def apply_rtl_inputs(root: QWidget) -> None:
    """Apply RTL caret behavior to a widget tree after construction."""
    apply_rtl_input(root)
    children: list[QWidget] = list(root.findChildren(QWidget))
    for child in children:
        apply_rtl_input(child)


def _apply_line_edit(edit: QLineEdit) -> None:
    edit.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    edit.setAlignment(
        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignAbsolute | Qt.AlignmentFlag.AlignVCenter
    )
    edit.setCursorMoveStyle(Qt.CursorMoveStyle.VisualMoveStyle)
    if not edit.text():
        edit.setCursorPosition(0)


def _apply_text_edit(edit: QPlainTextEdit | QTextEdit) -> None:
    edit.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    option = QTextOption(edit.document().defaultTextOption())
    option.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignAbsolute)
    option.setTextDirection(Qt.LayoutDirection.RightToLeft)
    edit.document().setDefaultTextOption(option)
    if isinstance(edit, QPlainTextEdit):
        edit.setPlaceholderText(edit.placeholderText())
