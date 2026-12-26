"""Quick-note window that saves into the active profile when notes are wired."""

from html import escape

from PySide6.QtCore import QByteArray, QSettings, Qt, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from kara.application.notes.service import NoteService
from kara.domain.notes import (
    MAX_BODY_PLAIN_LENGTH,
    MAX_TITLE_LENGTH,
    NoteDraft,
    NoteValidationError,
)
from kara.presentation.assistant.fields import install_field_assist
from kara.presentation.assistant.runtime import current_assistant_controller
from kara.presentation.branding import apply_widget_icon
from kara.presentation.input_limits import limit_line_edit, limit_plain_text
from kara.presentation.messages import ask_unsaved_close, set_status
from kara.presentation.rtl import apply_rtl_inputs
from kara.presentation.user_errors import persian_user_error


class QuickNoteWindow(QWidget):
    """Small RTL note composer with persisted geometry."""

    saved = Signal()

    def __init__(
        self,
        settings: QSettings,
        parent: QWidget | None = None,
        *,
        note_service: NoteService | None = None,
        profile_id: str | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("QuickNoteWindow")
        self.setWindowTitle("یادداشت سریع")
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        apply_widget_icon(self)
        self._settings = settings
        self._note_service = note_service
        self._profile_id = profile_id
        self._force_close = False

        self.title_input = QLineEdit()
        self.title_input.setPlaceholderText("عنوان")
        limit_line_edit(self.title_input, MAX_TITLE_LENGTH)
        self.body_input = QPlainTextEdit()
        self.body_input.setPlaceholderText("متن یادداشت…")
        limit_plain_text(self.body_input, MAX_BODY_PLAIN_LENGTH)
        self.status_label = QLabel()
        self.status_label.setObjectName("MutedText")
        self.status_label.setWordWrap(True)
        self.save_button = QPushButton("ذخیره")
        self.save_button.setObjectName("PrimaryAction")
        self.save_button.clicked.connect(self.save_note)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)
        layout.addWidget(self.title_input)
        layout.addWidget(self.body_input, 1)
        layout.addWidget(self.save_button)
        layout.addWidget(self.status_label)
        self.setMinimumSize(280, 220)
        self.resize(360, 280)
        apply_rtl_inputs(self)
        controller = current_assistant_controller()
        if controller is not None:
            install_field_assist(self, controller, "یادداشت سریع")

        geometry = settings.value("quick_note/geometry")
        if isinstance(geometry, QByteArray) and not geometry.isEmpty():
            self.restoreGeometry(geometry)

    def bind_profile(self, profile_id: str | None) -> None:
        """Point subsequent saves at another local profile."""
        self._profile_id = profile_id

    def save_note(self) -> bool:
        """Persist the current draft when a note service and profile are available."""
        if self._note_service is None or not self._profile_id:
            set_status(self.status_label, "ذخیره یادداشت در این نشست در دسترس نیست.", "warning")
            return False
        try:
            escaped = escape(self.body_input.toPlainText()).replace("\n", "<br>")
            self._note_service.save_note(
                self._profile_id,
                NoteDraft(
                    title=self.title_input.text().strip() or "یادداشت سریع",
                    body_html=f"<p>{escaped}</p>" if escaped else "",
                ),
            )
        except (NoteValidationError, ValueError) as exc:
            set_status(self.status_label, persian_user_error(exc), "error")
            return False
        set_status(self.status_label, "یادداشت ذخیره شد.", "success")
        self.title_input.clear()
        self.body_input.clear()
        self.saved.emit()
        return True

    def prepare_shutdown(self) -> None:
        """Allow the window to close during application shutdown."""
        self._force_close = True

    def has_unsaved_text(self) -> bool:
        """Return whether the composer still holds unsaved title or body text."""
        return bool(self.title_input.text().strip() or self.body_input.toPlainText().strip())

    def closeEvent(self, event: QCloseEvent) -> None:
        """Persist geometry and confirm before discarding unsaved text."""
        if not self._force_close and self.has_unsaved_text():
            choice = ask_unsaved_close(
                self,
                "یادداشت ذخیره‌نشده",
                "متن این یادداشت سریع ذخیره نشده است.",
            )
            if choice == "accept":
                if not self.save_note():
                    event.ignore()
                    return
            elif choice != "discard":
                event.ignore()
                return
        self._settings.setValue("quick_note/geometry", self.saveGeometry())
        self._settings.sync()
        super().closeEvent(event)
