"""Modal unlock dialog for the optional application lock."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from kara.application.security.service import LockService
from kara.domain.security import MAX_PASSWORD_LENGTH, LockoutError
from kara.presentation.branding import apply_widget_icon
from kara.presentation.input_limits import limit_line_edit
from kara.presentation.messages import ask_confirm, localize_button_box, set_status, show_info
from kara.presentation.rtl import apply_rtl_inputs, mark_latin_input


class LockDialog(QDialog):
    """Ask for the lock password or recovery code before showing the shell."""

    def __init__(self, lock_service: LockService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("LockDialog")
        self.setWindowTitle("قفل کارا")
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.setModal(True)
        apply_widget_icon(self)
        self._lock_service = lock_service
        self.exit_requested = False
        self.rotated_recovery: str | None = None

        prompt = QLabel("برای ادامه، گذرواژه یا کد بازیابی را وارد کنید.")
        prompt.setWordWrap(True)
        note = QLabel("قفل برنامه فقط دسترسی رابط را محدود می‌کند و پایگاه را رمز نمی‌کند.")
        note.setObjectName("MutedText")
        note.setWordWrap(True)
        self.password_input = QLineEdit()
        self.password_input.setObjectName("LockPassword")
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_input.setPlaceholderText("گذرواژه یا کد بازیابی")
        self.password_input.setAccessibleName("گذرواژه یا کد بازیابی")
        limit_line_edit(self.password_input, MAX_PASSWORD_LENGTH)
        mark_latin_input(self.password_input)
        self.status_label = QLabel()
        self.status_label.setObjectName("MutedText")
        self.status_label.setWordWrap(True)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        localize_button_box(buttons, accept_text="ورود", reject_text="ماندن در قفل")
        buttons.accepted.connect(self._try_unlock)
        buttons.rejected.connect(self.reject)
        self.exit_button = QPushButton("خروج از برنامه")
        self.exit_button.setObjectName("DangerAction")
        self.exit_button.setAccessibleName("خروج از برنامه")
        self.exit_button.clicked.connect(self._request_exit)

        form = QFormLayout()
        form.addRow("گذرواژه یا کد بازیابی", self.password_input)

        layout = QVBoxLayout(self)
        layout.addWidget(prompt)
        layout.addWidget(note)
        layout.addLayout(form)
        layout.addWidget(self.status_label)
        layout.addWidget(buttons)
        layout.addWidget(self.exit_button)
        apply_rtl_inputs(self)
        mark_latin_input(self.password_input)
        self.password_input.setFocus()
        self.resize(460, 280)

    def _try_unlock(self) -> None:
        try:
            outcome = self._lock_service.unlock_outcome(self.password_input.text())
        except LockoutError as exc:
            set_status(self.status_label, str(exc), "warning")
            self.password_input.clear()
            return
        if outcome.unlocked:
            self.rotated_recovery = outcome.rotated_recovery
            self.accept()
            return
        set_status(self.status_label, "گذرواژه نادرست است.", "error")
        self.password_input.clear()

    def _request_exit(self) -> None:
        if not ask_confirm(
            self,
            "خروج از برنامه",
            "از کارا خارج می‌شوید؟ کارهای ذخیره‌نشده ممکن است از دست بروند.",
            accept_text="خروج",
            reject_text="انصراف",
        ):
            return
        self.exit_requested = True
        self.reject()


def prompt_unlock(lock_service: LockService, parent: QWidget | None = None) -> bool:
    """Keep asking until the lock opens or the user confirms leaving the app."""
    while True:
        dialog = LockDialog(lock_service, parent)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        rotated = dialog.rotated_recovery
        exit_requested = dialog.exit_requested
        dialog.deleteLater()
        if accepted:
            if rotated:
                show_info(
                    parent,
                    "کد بازیابی جدید",
                    "کد قبلی باطل شد. این کد جدید را در جای امن نگه دارید. "
                    "فقط همین یک بار نمایش داده می‌شود:\n" + rotated,
                )
            return True
        if exit_requested:
            return False
