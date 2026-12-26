"""Template picker and user-template management dialog."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from kara.application.notes.service import NoteService
from kara.domain.notes import NoteTemplateDraft, NoteValidationError
from kara.infrastructure.database.models.note import NoteTemplate
from kara.presentation.action_icons import apply_action_icon
from kara.presentation.flow_layout import FlowLayout
from kara.presentation.messages import ask_delete, ask_text, localize_button_box, show_warning
from kara.presentation.user_errors import persian_user_error
from kara.presentation.window_fit import fit_dialog_to_available_screen


class NoteTemplatesDialog(QDialog):
    """Choose a template or manage profile-owned templates."""

    def __init__(
        self,
        service: NoteService,
        profile_id: str,
        parent: QWidget | None = None,
        *,
        current_title: str = "",
        current_body_html: str = "",
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("قالب‌های یادداشت")
        self.setMinimumSize(460, 420)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self._service = service
        self._profile_id = profile_id
        self._current_title = current_title
        self._current_body_html = current_body_html
        self.selected_template: NoteTemplate | None = None

        self.list_widget = QListWidget()
        self.list_widget.setObjectName("NoteTemplateList")
        self.list_widget.setAccessibleName("فهرست قالب‌های یادداشت")
        self.status_label = QLabel()
        self.status_label.setObjectName("MutedText")

        self.use_button = QPushButton("استفاده از قالب")
        self.use_button.setObjectName("PrimaryAction")
        self.save_button = QPushButton("ذخیره یادداشت فعلی به‌عنوان قالب")
        self.save_button.setObjectName("SecondaryAction")
        self.delete_button = QPushButton("حذف قالب کاربر")
        self.delete_button.setObjectName("DangerAction")

        apply_action_icon(self.use_button, "template")
        apply_action_icon(self.save_button, "plus")
        apply_action_icon(self.delete_button, "trash")
        buttons = FlowLayout(spacing=8)
        buttons.addWidget(self.use_button)
        buttons.addWidget(self.save_button)
        buttons.addWidget(self.delete_button)

        close_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close_box.rejected.connect(self.reject)
        localize_button_box(close_box, accept_text="بستن", reject_text="بستن")

        layout = QVBoxLayout(self)
        layout.addWidget(self.list_widget, 1)
        layout.addLayout(buttons)
        layout.addWidget(self.status_label)
        layout.addWidget(close_box)

        self.use_button.clicked.connect(self._use_selected)
        self.save_button.clicked.connect(self._save_current_as_template)
        self.delete_button.clicked.connect(self._delete_selected)
        self.list_widget.itemDoubleClicked.connect(lambda _item: self._use_selected())
        self.refresh()

    def showEvent(self, event: QShowEvent) -> None:
        """Keep the templates dialog fully visible above the taskbar."""
        super().showEvent(event)
        fit_dialog_to_available_screen(self, preferred_width=520, preferred_height=480)

    def refresh(self) -> None:
        """Reload built-in and profile-owned templates."""
        self.list_widget.clear()
        for template in self._service.list_templates(self._profile_id):
            label = template.title if not template.is_builtin else f"{template.title} (پیش‌فرض)"
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, template.id)
            self.list_widget.addItem(item)
        self.status_label.setText(f"{self.list_widget.count()} قالب")

    def _selected_template(self) -> NoteTemplate | None:
        item = self.list_widget.currentItem()
        if item is None:
            return None
        template_id = item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(template_id, int):
            return None
        return self._service.get_template(self._profile_id, template_id)

    def _use_selected(self) -> None:
        template = self._selected_template()
        if template is None:
            self.status_label.setText("یک قالب را انتخاب کنید.")
            return
        self.selected_template = template
        self.accept()

    def _save_current_as_template(self) -> None:
        title, accepted = ask_text(
            self,
            "قالب جدید",
            "نام قالب:",
            text=self._current_title,
        )
        if not accepted:
            return
        try:
            draft = NoteTemplateDraft(title=title, body_html=self._current_body_html, kind="user")
            self._service.create_template(self._profile_id, draft)
        except (NoteValidationError, ValueError) as exc:
            show_warning(self, "قالب ذخیره نشد", persian_user_error(exc))
            return
        self.refresh()

    def _delete_selected(self) -> None:
        template = self._selected_template()
        if template is None:
            return
        if template.is_builtin:
            show_warning(self, "قالب پیش‌فرض", "قالب‌های پیش‌فرض حذف نمی‌شوند.")
            return
        if not ask_delete(self, "حذف قالب", f"قالب «{template.title}» حذف شود؟"):
            return
        try:
            self._service.delete_template(self._profile_id, template.id)
        except NoteValidationError as exc:
            show_warning(self, "حذف انجام نشد", persian_user_error(exc))
            return
        self.refresh()
