"""Persian RTL typed message dialogs and distinct action buttons."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel

from kara.presentation.design_system import ThemeManager, ThemeMode
from kara.presentation.messages import AppMessageDialog, MessageKind, ask_delete
from kara.presentation.user_errors import persian_user_error


def test_message_dialog_is_rtl_and_color_coded_by_kind(qtbot) -> None:
    application = QApplication.instance()
    assert isinstance(application, QApplication)
    ThemeManager(application, "Segoe UI").apply(ThemeMode.LIGHT)

    dialog = AppMessageDialog(
        None,
        title="حذف مخاطب",
        text="این مخاطب حذف شود؟",
        kind=MessageKind.DANGER,
        accept_text="حذف",
        reject_text="انصراف",
        accept_danger=True,
    )
    qtbot.addWidget(dialog)
    dialog.show()

    assert dialog.layoutDirection() is Qt.LayoutDirection.RightToLeft
    assert dialog.property("kind") == "danger"
    badge = dialog.findChild(QLabel, "MessageBadge")
    assert badge is not None
    assert badge.text() == "حذف"
    assert dialog.accept_button.objectName() == "DangerAction"
    assert dialog.reject_button is not None
    assert dialog.reject_button.objectName() == "CancelAction"
    assert dialog.accept_button.text() == "حذف"
    assert dialog.reject_button.text() == "انصراف"


def test_ask_delete_returns_false_when_cancelled(qtbot, monkeypatch) -> None:
    def fake_exec(self: AppMessageDialog) -> int:
        self.reject_button.click() if self.reject_button is not None else self.reject()
        return 0

    monkeypatch.setattr(AppMessageDialog, "exec", fake_exec)
    assert ask_delete(None, "حذف قالب", "قالب حذف شود؟") is False


def test_persian_user_error_translates_known_english_validation() -> None:
    assert "رایانامه" in persian_user_error(
        "Email must contain one non-empty local and domain part."
    )
    assert persian_user_error("Title cannot be empty.") == "عنوان نمی‌تواند خالی باشد."
