"""Read-only contact details and explicit clipboard actions."""

from collections.abc import Sequence

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from kara.infrastructure.database.models.contact import Contact, ContactCustomField
from kara.presentation.action_icons import apply_action_icon
from kara.presentation.messages import localize_button_box, set_status


def format_contact_details(
    contact: Contact,
    *,
    category_name: str | None = None,
    tags: Sequence[str] = (),
    custom_fields: Sequence[ContactCustomField] = (),
) -> str:
    """Format non-empty contact data as plain text without rich-text interpretation."""
    lines: list[str] = []
    entries = (
        ("نام", contact.full_name),
        ("شماره همراه", contact.mobile_number),
        ("تلفن ثابت", contact.landline_number),
        ("داخلی", contact.extension),
        ("سازمان", contact.organization),
        ("واحد", contact.department),
        ("عنوان شغلی", contact.job_title),
        ("رایانامه", contact.email),
        ("نشانی", contact.address),
        ("توضیحات", contact.description),
        ("دسته‌بندی", category_name or ""),
        ("برچسب‌ها", "، ".join(tags)),
        ("علاقه‌مندی", "بله" if contact.is_favorite else "خیر"),
    )
    lines.extend(f"{label}: {value}" for label, value in entries if value)
    lines.extend(
        f"{field.label}: {field.value}" for field in custom_fields if field.label or field.value
    )
    return "\n".join(lines)


class ContactDetailsDialog(QDialog):
    """Display one contact and copy selected phone values or all plain-text data."""

    def __init__(
        self,
        contact: Contact,
        *,
        category_name: str | None = None,
        tags: Sequence[str] = (),
        custom_fields: Sequence[ContactCustomField] = (),
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("ContactDetailsDialog")
        self.setWindowTitle("جزئیات مخاطب")
        self.setMinimumSize(520, 400)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self._details_text = format_contact_details(
            contact,
            category_name=category_name,
            tags=tags,
            custom_fields=custom_fields,
        )

        self.details_view = QPlainTextEdit(self._details_text)
        self.details_view.setObjectName("ContactDetailsText")
        self.details_view.setAccessibleName("جزئیات کامل مخاطب")
        self.details_view.setReadOnly(True)
        self.details_view.setLayoutDirection(Qt.LayoutDirection.RightToLeft)

        self.copy_mobile_button = QPushButton("کپی شماره همراه")
        self.copy_mobile_button.setObjectName("SecondaryAction")
        self.copy_mobile_button.setEnabled(bool(contact.mobile_number))
        self.copy_mobile_button.clicked.connect(
            lambda: self._copy(contact.mobile_number, "شماره همراه کپی شد.")
        )
        self.copy_landline_button = QPushButton("کپی تلفن ثابت")
        self.copy_landline_button.setObjectName("SecondaryAction")
        self.copy_landline_button.setEnabled(bool(contact.landline_number))
        self.copy_landline_button.clicked.connect(
            lambda: self._copy(contact.landline_number, "تلفن ثابت کپی شد.")
        )
        self.copy_details_button = QPushButton("کپی همه اطلاعات")
        self.copy_details_button.setObjectName("SecondaryAction")
        self.copy_details_button.clicked.connect(
            lambda: self._copy(self._details_text, "اطلاعات مخاطب کپی شد.")
        )
        apply_action_icon(self.copy_mobile_button, "copy")
        apply_action_icon(self.copy_landline_button, "copy")
        apply_action_icon(self.copy_details_button, "copy")
        copy_actions = QHBoxLayout()
        copy_actions.addWidget(self.copy_mobile_button)
        copy_actions.addWidget(self.copy_landline_button)
        copy_actions.addWidget(self.copy_details_button)

        self.status_label = QLabel()
        self.status_label.setObjectName("ContactDetailsStatus")
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        localize_button_box(buttons, accept_text="بستن", reject_text="بستن")
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(self.details_view, 1)
        layout.addLayout(copy_actions)
        layout.addWidget(self.status_label)
        layout.addWidget(buttons)

    def _copy(self, text: str, message: str) -> None:
        if not text:
            return
        QGuiApplication.clipboard().setText(text)
        set_status(self.status_label, message, "success")
