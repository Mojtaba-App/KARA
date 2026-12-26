"""Persian RTL message dialogs with type colors and distinct action buttons."""

from __future__ import annotations

from enum import StrEnum

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from kara.presentation.branding import apply_widget_icon
from kara.presentation.rtl import apply_rtl_inputs


class MessageKind(StrEnum):
    """Semantic message types used for color, badge, and default actions."""

    INFO = "info"
    SUCCESS = "success"
    WARNING = "warning"
    ERROR = "error"
    QUESTION = "question"
    DANGER = "danger"


_KIND_LABELS = {
    MessageKind.INFO: "اطلاع",
    MessageKind.SUCCESS: "موفق",
    MessageKind.WARNING: "هشدار",
    MessageKind.ERROR: "خطا",
    MessageKind.QUESTION: "تأیید",
    MessageKind.DANGER: "حذف",
}


class AppMessageDialog(QDialog):
    """RTL message dialog with a colored accent, Persian actions, and optional dismiss confirm."""

    def __init__(
        self,
        parent: QWidget | None,
        *,
        title: str,
        text: str,
        kind: MessageKind,
        accept_text: str,
        reject_text: str | None = None,
        discard_text: str | None = None,
        accept_danger: bool = False,
        confirm_dismiss: bool = False,
        dismiss_title: str = "بستن پیغام",
        dismiss_text: str = "این پیغام بسته شود؟",
    ) -> None:
        super().__init__(parent)
        self.setObjectName("AppMessageDialog")
        self.setProperty("kind", kind.value)
        self.setWindowTitle(title)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.setModal(True)
        self.setMinimumWidth(360)
        self.setMaximumWidth(560)
        apply_widget_icon(self)
        self._confirm_dismiss = confirm_dismiss
        self._dismiss_title = dismiss_title
        self._dismiss_text = dismiss_text
        self._allow_close = False
        self._accepted_action = False
        self.choice = "cancel"

        accent = QFrame()
        accent.setObjectName("MessageAccent")
        accent.setProperty("kind", kind.value)
        accent.style().unpolish(accent)
        accent.style().polish(accent)
        accent.setFixedWidth(6)
        accent.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)

        badge = QLabel(_KIND_LABELS[kind])
        badge.setObjectName("MessageBadge")
        badge.setProperty("kind", kind.value)
        badge.style().unpolish(badge)
        badge.style().polish(badge)
        badge.setAlignment(
            Qt.AlignmentFlag.AlignAbsolute
            | Qt.AlignmentFlag.AlignRight
            | Qt.AlignmentFlag.AlignVCenter
        )

        title_label = QLabel(title)
        title_label.setObjectName("MessageTitle")
        title_label.setWordWrap(True)
        title_label.setAlignment(
            Qt.AlignmentFlag.AlignAbsolute
            | Qt.AlignmentFlag.AlignRight
            | Qt.AlignmentFlag.AlignVCenter
        )

        body = QLabel(text)
        body.setObjectName("MessageBody")
        body.setWordWrap(True)
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        body.setAlignment(
            Qt.AlignmentFlag.AlignAbsolute | Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop
        )

        self.accept_button = QPushButton(accept_text)
        self.accept_button.setObjectName("DangerAction" if accept_danger else "PrimaryAction")
        self.accept_button.setDefault(True)
        self.accept_button.setAutoDefault(True)
        self.accept_button.clicked.connect(self._accept_action)

        self.reject_button: QPushButton | None = None
        self.discard_button: QPushButton | None = None
        actions = QHBoxLayout()
        actions.setDirection(QHBoxLayout.Direction.RightToLeft)
        actions.addWidget(self.accept_button)
        if discard_text:
            self.discard_button = QPushButton(discard_text)
            self.discard_button.setObjectName("DangerAction")
            self.discard_button.setAutoDefault(False)
            self.discard_button.clicked.connect(self._discard_action)
            actions.addWidget(self.discard_button)
        if reject_text:
            self.reject_button = QPushButton(reject_text)
            self.reject_button.setObjectName("CancelAction")
            self.reject_button.setAutoDefault(False)
            self.reject_button.clicked.connect(self._reject_action)
            actions.addWidget(self.reject_button)
        actions.addStretch(1)

        content = QVBoxLayout()
        content.setContentsMargins(18, 16, 18, 16)
        content.setSpacing(10)
        content.addWidget(badge)
        content.addWidget(title_label)
        content.addWidget(body, 1)
        content.addLayout(actions)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.setDirection(QHBoxLayout.Direction.LeftToRight)
        root.addWidget(accent)
        root.addLayout(content, 1)
        self.resize(440, 220)

    def _accept_action(self) -> None:
        self._accepted_action = True
        self._allow_close = True
        self.choice = "accept"
        self.accept()

    def _discard_action(self) -> None:
        self._allow_close = True
        self.choice = "discard"
        self.reject()

    def _reject_action(self) -> None:
        if self._confirm_dismiss and not self._confirm_close():
            return
        self._allow_close = True
        self.choice = "cancel"
        self.reject()

    def _confirm_close(self) -> bool:
        confirmed = ask_confirm(
            self,
            self._dismiss_title,
            self._dismiss_text,
            accept_text="بستن",
            reject_text="انصراف",
        )
        return confirmed

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._allow_close or self._accepted_action:
            super().closeEvent(event)
            return
        if self._confirm_dismiss and not self._confirm_close():
            event.ignore()
            return
        self._allow_close = True
        super().closeEvent(event)


def _run_dialog(dialog: AppMessageDialog) -> bool:
    result = dialog.exec()
    return result == QDialog.DialogCode.Accepted


def show_message(
    parent: QWidget | None,
    title: str,
    text: str,
    *,
    kind: MessageKind = MessageKind.INFO,
    button_text: str = "باشه",
    confirm_dismiss: bool = False,
) -> None:
    """Show a single-action informational dialog."""
    dialog = AppMessageDialog(
        parent,
        title=title,
        text=text,
        kind=kind,
        accept_text=button_text,
        confirm_dismiss=confirm_dismiss,
    )
    dialog.exec()


def show_info(parent: QWidget | None, title: str, text: str) -> None:
    """Show an informational message."""
    show_message(parent, title, text, kind=MessageKind.INFO)


def show_success(parent: QWidget | None, title: str, text: str) -> None:
    """Show a success message."""
    show_message(parent, title, text, kind=MessageKind.SUCCESS)


def show_warning(parent: QWidget | None, title: str, text: str) -> None:
    """Show a warning message."""
    show_message(parent, title, text, kind=MessageKind.WARNING)


def show_error(parent: QWidget | None, title: str, text: str) -> None:
    """Show an error message."""
    show_message(parent, title, text, kind=MessageKind.ERROR)


def ask_confirm(
    parent: QWidget | None,
    title: str,
    text: str,
    *,
    accept_text: str = "تأیید",
    reject_text: str = "انصراف",
    kind: MessageKind = MessageKind.QUESTION,
) -> bool:
    """Ask for a yes/no confirmation with distinct accept and cancel buttons."""
    dialog = AppMessageDialog(
        parent,
        title=title,
        text=text,
        kind=kind,
        accept_text=accept_text,
        reject_text=reject_text,
    )
    return _run_dialog(dialog)


def ask_unsaved_close(parent: QWidget | None, title: str, text: str) -> str:
    """Ask whether to save, discard, or keep editing unsaved text."""
    dialog = AppMessageDialog(
        parent,
        title=title,
        text=text,
        kind=MessageKind.WARNING,
        accept_text="ذخیره",
        discard_text="دور ریختن",
        reject_text="انصراف",
    )
    dialog.exec()
    return dialog.choice


def ask_delete(
    parent: QWidget | None,
    title: str,
    text: str,
    *,
    accept_text: str = "حذف",
    reject_text: str = "انصراف",
) -> bool:
    """Ask to confirm a destructive delete with a distinct delete button."""
    dialog = AppMessageDialog(
        parent,
        title=title,
        text=text,
        kind=MessageKind.DANGER,
        accept_text=accept_text,
        reject_text=reject_text,
        accept_danger=True,
    )
    return _run_dialog(dialog)


def present_in_app_notice(parent: QWidget | None, title: str, text: str) -> None:
    """Show an in-app reminder notice and confirm before dismissing it."""
    show_message(
        parent,
        title,
        text,
        kind=MessageKind.INFO,
        button_text="متوجه شدم",
        confirm_dismiss=True,
    )


def ask_text(
    parent: QWidget | None,
    title: str,
    label: str,
    *,
    text: str = "",
    echo: QLineEdit.EchoMode = QLineEdit.EchoMode.Normal,
) -> tuple[str, bool]:
    """Prompt for a line of text with Persian accept and cancel buttons."""
    dialog = QInputDialog(parent)
    dialog.setWindowTitle(title)
    dialog.setLabelText(label)
    dialog.setTextValue(text)
    dialog.setTextEchoMode(echo)
    dialog.setOkButtonText("تأیید")
    dialog.setCancelButtonText("انصراف")
    dialog.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    apply_rtl_inputs(dialog)
    accepted = dialog.exec() == QDialog.DialogCode.Accepted
    return dialog.textValue(), accepted


def ask_item(
    parent: QWidget | None,
    title: str,
    label: str,
    items: list[str],
    current: int = 0,
) -> tuple[str, bool]:
    """Prompt for one item from a list with Persian accept and cancel buttons."""
    dialog = QInputDialog(parent)
    dialog.setWindowTitle(title)
    dialog.setLabelText(label)
    dialog.setComboBoxItems(items)
    dialog.setComboBoxEditable(False)
    if items:
        dialog.setTextValue(items[max(0, min(current, len(items) - 1))])
    dialog.setOkButtonText("تأیید")
    dialog.setCancelButtonText("انصراف")
    dialog.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    accepted = dialog.exec() == QDialog.DialogCode.Accepted
    return dialog.textValue(), accepted


def localize_button_box(
    box: QDialogButtonBox,
    *,
    accept_text: str = "تأیید",
    reject_text: str = "انصراف",
) -> None:
    """Replace Qt standard button captions with Persian labels."""
    mapping = {
        QDialogButtonBox.StandardButton.Ok: accept_text,
        QDialogButtonBox.StandardButton.Cancel: reject_text,
        QDialogButtonBox.StandardButton.Save: "ذخیره",
        QDialogButtonBox.StandardButton.Close: "بستن",
        QDialogButtonBox.StandardButton.Yes: "بله",
        QDialogButtonBox.StandardButton.No: "خیر",
    }
    for standard, caption in mapping.items():
        button = box.button(standard)
        if button is None:
            continue
        button.setText(caption)
        if standard in {
            QDialogButtonBox.StandardButton.Cancel,
            QDialogButtonBox.StandardButton.Close,
            QDialogButtonBox.StandardButton.No,
        }:
            button.setObjectName("CancelAction")
        elif standard in {
            QDialogButtonBox.StandardButton.Ok,
            QDialogButtonBox.StandardButton.Save,
            QDialogButtonBox.StandardButton.Yes,
        }:
            button.setObjectName("PrimaryAction")


def set_status(label: QLabel, text: str, kind: str = "muted") -> None:
    """Color an in-page status label according to the message kind."""
    names = {
        "info": "StatusInfo",
        "success": "StatusSuccess",
        "warning": "StatusWarning",
        "error": "StatusError",
        "muted": "MutedText",
    }
    label.setText(text)
    label.setObjectName(names.get(kind, "MutedText"))
    label.setWordWrap(True)
    style = label.style()
    if style is not None:
        style.unpolish(label)
        style.polish(label)
    application = QApplication.instance()
    if application is not None:
        label.update()
