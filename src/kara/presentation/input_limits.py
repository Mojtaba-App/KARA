"""Apply domain length limits to Qt text inputs."""

from PySide6.QtWidgets import QLineEdit, QPlainTextEdit, QTextEdit


def limit_line_edit(edit: QLineEdit, maximum: int) -> None:
    """Cap a single-line field at the domain maximum length."""
    edit.setMaxLength(maximum)


def limit_plain_text(edit: QPlainTextEdit | QTextEdit, maximum: int) -> None:
    """Trim a multi-line field when it exceeds the domain maximum length."""

    def _trim() -> None:
        text = edit.toPlainText()
        if len(text) <= maximum:
            return
        cursor = edit.textCursor()
        position = min(cursor.position(), maximum)
        edit.blockSignals(True)
        edit.setPlainText(text[:maximum])
        cursor = edit.textCursor()
        cursor.setPosition(position)
        edit.setTextCursor(cursor)
        edit.blockSignals(False)

    edit.textChanged.connect(_trim)
