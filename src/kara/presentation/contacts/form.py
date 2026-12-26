"""Validated contact create/edit dialog."""

from collections.abc import Sequence

from PySide6.QtCore import Qt
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from kara.domain.contacts import (
    MAX_ADDRESS_LENGTH,
    MAX_DEPARTMENT_LENGTH,
    MAX_DESCRIPTION_LENGTH,
    MAX_EMAIL_LENGTH,
    MAX_EXTENSION_LENGTH,
    MAX_JOB_TITLE_LENGTH,
    MAX_NAME_LENGTH,
    MAX_ORGANIZATION_LENGTH,
    MAX_PHONE_LENGTH,
    ContactDraft,
    ContactValidationError,
    CustomFieldDraft,
)
from kara.infrastructure.database.models.contact import (
    Contact,
    ContactCategory,
    ContactCustomField,
)
from kara.presentation.action_icons import apply_action_icon
from kara.presentation.assistant.fields import install_field_assist, mark_skip_assistant
from kara.presentation.assistant.runtime import current_assistant_controller
from kara.presentation.input_limits import limit_line_edit, limit_plain_text
from kara.presentation.messages import localize_button_box
from kara.presentation.rtl import apply_rtl_inputs, mark_latin_input
from kara.presentation.user_errors import persian_user_error
from kara.presentation.window_fit import fit_dialog_to_available_screen

_PRIMARY_LABELS = (
    "نام *",
    "نام خانوادگی *",
    "شماره همراه *",
    "تلفن ثابت",
    "سازمان",
    "رایانامه",
    "دسته‌بندی",
)
_MORE_LABELS = (
    "داخلی",
    "واحد",
    "عنوان شغلی",
    "برچسب‌ها",
    "نشانی",
    "توضیحات",
)


class ContactFormDialog(QDialog):
    """Right-to-left contact editor that accepts only a validated domain draft."""

    def __init__(
        self,
        categories: list[ContactCategory],
        contact: Contact | None = None,
        parent: QWidget | None = None,
        *,
        tags: Sequence[str] = (),
        custom_fields: Sequence[ContactCustomField] = (),
    ) -> None:
        super().__init__(parent)
        self.setObjectName("ContactFormDialog")
        self.setWindowTitle("ویرایش مخاطب" if contact is not None else "مخاطب جدید")
        self.setMinimumSize(480, 360)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self._draft: ContactDraft | None = None
        self._custom_fields: tuple[CustomFieldDraft, ...] = ()
        self._more_visible = False

        self.first_name_input = QLineEdit()
        self.first_name_input.setObjectName("ContactFirstName")
        self.first_name_input.setAccessibleName("نام")
        self.last_name_input = QLineEdit()
        self.last_name_input.setObjectName("ContactLastName")
        self.last_name_input.setAccessibleName("نام خانوادگی")
        self.mobile_input = QLineEdit()
        self.mobile_input.setObjectName("ContactMobile")
        self.mobile_input.setAccessibleName("شماره همراه")
        self.landline_input = QLineEdit()
        self.landline_input.setObjectName("ContactLandline")
        self.landline_input.setAccessibleName("تلفن ثابت")
        self.extension_input = QLineEdit()
        self.extension_input.setObjectName("ContactExtension")
        self.extension_input.setAccessibleName("داخلی")
        self.organization_input = QLineEdit()
        self.organization_input.setObjectName("ContactOrganization")
        self.organization_input.setAccessibleName("سازمان")
        self.department_input = QLineEdit()
        self.department_input.setObjectName("ContactDepartment")
        self.department_input.setAccessibleName("واحد")
        self.job_title_input = QLineEdit()
        self.job_title_input.setObjectName("ContactJobTitle")
        self.job_title_input.setAccessibleName("عنوان شغلی")
        self.email_input = QLineEdit()
        self.email_input.setObjectName("ContactEmail")
        self.email_input.setAccessibleName("رایانامه")
        mark_latin_input(self.email_input)
        mark_latin_input(self.mobile_input)
        mark_latin_input(self.landline_input)
        mark_latin_input(self.extension_input)
        limit_line_edit(self.first_name_input, MAX_NAME_LENGTH)
        limit_line_edit(self.last_name_input, MAX_NAME_LENGTH)
        limit_line_edit(self.mobile_input, MAX_PHONE_LENGTH)
        limit_line_edit(self.landline_input, MAX_PHONE_LENGTH)
        limit_line_edit(self.extension_input, MAX_EXTENSION_LENGTH)
        limit_line_edit(self.organization_input, MAX_ORGANIZATION_LENGTH)
        limit_line_edit(self.department_input, MAX_DEPARTMENT_LENGTH)
        limit_line_edit(self.job_title_input, MAX_JOB_TITLE_LENGTH)
        limit_line_edit(self.email_input, MAX_EMAIL_LENGTH)
        self.address_input = QPlainTextEdit()
        self.address_input.setObjectName("ContactAddress")
        self.address_input.setAccessibleName("نشانی")
        self.address_input.setMaximumHeight(72)
        limit_plain_text(self.address_input, MAX_ADDRESS_LENGTH)
        self.description_input = QPlainTextEdit()
        self.description_input.setObjectName("ContactDescription")
        self.description_input.setAccessibleName("توضیحات")
        self.description_input.setMaximumHeight(72)
        limit_plain_text(self.description_input, MAX_DESCRIPTION_LENGTH)
        self.category_selector = QComboBox()
        self.category_selector.setObjectName("ContactCategory")
        self.category_selector.setAccessibleName("دسته‌بندی مخاطب")
        self.category_selector.addItem("بدون دسته‌بندی", None)
        for category in categories:
            self.category_selector.addItem(category.name, category.id)
        self.tags_input = QPlainTextEdit()
        self.tags_input.setObjectName("ContactTags")
        self.tags_input.setAccessibleName("برچسب‌های مخاطب، هر برچسب در یک خط")
        self.tags_input.setPlaceholderText("هر برچسب را در یک خط وارد کنید")
        self.tags_input.setMaximumHeight(72)

        self.custom_fields_table = QTableWidget(0, 3)
        self.custom_fields_table.setObjectName("ContactCustomFields")
        self.custom_fields_table.setAccessibleName("فیلدهای سفارشی مخاطب")
        self.custom_fields_table.setHorizontalHeaderLabels(["کلید", "عنوان", "مقدار"])
        self.custom_fields_table.verticalHeader().setVisible(False)
        self.custom_fields_table.horizontalHeader().setStretchLastSection(True)
        self.custom_fields_table.setMaximumHeight(112)
        self.custom_fields_table.setMinimumHeight(88)
        self.add_custom_field_button = QPushButton("افزودن فیلد")
        self.add_custom_field_button.setAccessibleName("افزودن فیلد سفارشی")
        self.add_custom_field_button.setObjectName("SecondaryAction")
        self.remove_custom_field_button = QPushButton("حذف فیلد")
        self.remove_custom_field_button.setAccessibleName("حذف فیلد سفارشی انتخاب‌شده")
        self.remove_custom_field_button.setObjectName("DangerAction")
        custom_field_actions = QHBoxLayout()
        custom_field_actions.addWidget(self.add_custom_field_button)
        custom_field_actions.addWidget(self.remove_custom_field_button)
        custom_field_actions.addStretch(1)
        custom_fields_layout = QVBoxLayout()
        custom_fields_layout.setContentsMargins(0, 0, 0, 0)
        custom_fields_layout.addWidget(self.custom_fields_table)
        custom_fields_layout.addLayout(custom_field_actions)
        self.add_custom_field_button.clicked.connect(self._append_custom_field_row)
        self.remove_custom_field_button.clicked.connect(self._remove_custom_field_rows)

        self._field_map: dict[str, QWidget] = {
            "نام *": self.first_name_input,
            "نام خانوادگی *": self.last_name_input,
            "شماره همراه *": self.mobile_input,
            "تلفن ثابت": self.landline_input,
            "داخلی": self.extension_input,
            "سازمان": self.organization_input,
            "واحد": self.department_input,
            "عنوان شغلی": self.job_title_input,
            "رایانامه": self.email_input,
            "دسته‌بندی": self.category_selector,
            "برچسب‌ها": self.tags_input,
            "نشانی": self.address_input,
            "توضیحات": self.description_input,
        }
        self._fields: list[tuple[str, QWidget]] = [
            (label, self._field_map[label])
            for label in (
                "نام *",
                "نام خانوادگی *",
                "شماره همراه *",
                "تلفن ثابت",
                "داخلی",
                "سازمان",
                "واحد",
                "عنوان شغلی",
                "رایانامه",
                "دسته‌بندی",
                "برچسب‌ها",
                "نشانی",
                "توضیحات",
            )
        ]

        primary_form = self._build_form(_PRIMARY_LABELS)
        more_form = self._build_form(_MORE_LABELS)
        more_form.addRow("فیلدهای سفارشی", custom_fields_layout)

        self.more_panel = QWidget()
        self.more_panel.setObjectName("ContactMorePanel")
        more_panel_layout = QVBoxLayout(self.more_panel)
        more_panel_layout.setContentsMargins(0, 8, 0, 0)
        more_panel_layout.addLayout(more_form)
        self.more_panel.hide()

        self.more_button = QPushButton("مشاهده بیشتر")
        self.more_button.setObjectName("SecondaryAction")
        self.more_button.setAccessibleName("نمایش فیلدهای بیشتر مخاطب")
        self.more_button.setCheckable(True)
        self.more_button.toggled.connect(self._toggle_more_fields)

        form_host = QWidget()
        form_host.setObjectName("ContactFormHost")
        form_host_layout = QVBoxLayout(form_host)
        form_host_layout.setContentsMargins(0, 0, 0, 0)
        form_host_layout.setSpacing(10)
        form_host_layout.addLayout(primary_form)
        form_host_layout.addWidget(self.more_button)
        form_host_layout.addWidget(self.more_panel)
        form_host_layout.addStretch(1)

        self._scroll = QScrollArea()
        self._scroll.setObjectName("ContactFormScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setWidget(form_host)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self.error_label = QLabel()
        self.error_label.setObjectName("FormError")
        self.error_label.setWordWrap(True)
        self.error_label.setAccessibleName("خطای اعتبارسنجی مخاطب")
        self.error_label.hide()

        self.button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        localize_button_box(self.button_box)
        self.button_box.accepted.connect(self._validate_and_accept)
        self.button_box.rejected.connect(self.reject)

        root = QVBoxLayout(self)
        root.setSpacing(12)
        root.addWidget(self._scroll, 1)
        root.addWidget(self.error_label)
        root.addWidget(self.button_box)

        if contact is not None:
            self._populate(contact, tags, custom_fields)
            if self._has_more_values():
                self.more_button.setChecked(True)
        apply_rtl_inputs(self)
        for field in (
            self.mobile_input,
            self.landline_input,
            self.extension_input,
            self.email_input,
        ):
            mark_skip_assistant(field)
        controller = current_assistant_controller()
        if controller is not None:
            install_field_assist(self, controller, "مخاطبین")
        self.refresh_action_icons()
        self._sync_form_size()

    @property
    def more_visible(self) -> bool:
        """Return whether the extra contact fields are currently expanded."""
        return self._more_visible

    @property
    def draft(self) -> ContactDraft:
        """Return the validated contact draft after an accepted dialog."""
        if self._draft is None:
            raise RuntimeError("Contact form has not been validated and accepted.")
        return self._draft

    @property
    def tags(self) -> tuple[str, ...]:
        """Return validated tag names entered one per line."""
        if self._draft is None:
            raise RuntimeError("Contact form has not been validated and accepted.")
        return tuple(
            line.strip() for line in self.tags_input.toPlainText().splitlines() if line.strip()
        )

    @property
    def custom_fields(self) -> tuple[CustomFieldDraft, ...]:
        """Return the validated custom field rows after form acceptance."""
        if self._draft is None:
            raise RuntimeError("Contact form has not been validated and accepted.")
        return self._custom_fields

    def show_more_fields(self) -> None:
        """Expand the secondary half of the contact form."""
        self.more_button.setChecked(True)

    def refresh_action_icons(self) -> None:
        """Reapply related icons after theme or expand-state changes."""
        apply_action_icon(self.add_custom_field_button, "plus")
        apply_action_icon(self.remove_custom_field_button, "trash")
        apply_action_icon(self.more_button, "less" if self._more_visible else "more")

    def _build_form(self, labels: Sequence[str]) -> QFormLayout:
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(10)
        form.setLabelAlignment(
            Qt.AlignmentFlag.AlignRight
            | Qt.AlignmentFlag.AlignAbsolute
            | Qt.AlignmentFlag.AlignVCenter
        )
        form.setFormAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignAbsolute | Qt.AlignmentFlag.AlignTop
        )
        for label in labels:
            form.addRow(label, self._field_map[label])
        return form

    def _toggle_more_fields(self, checked: bool) -> None:
        self._more_visible = checked
        self.more_panel.setVisible(checked)
        self.more_button.setText("بستن جزئیات بیشتر" if checked else "مشاهده بیشتر")
        self.more_button.setAccessibleName(
            "بستن فیلدهای بیشتر مخاطب" if checked else "نمایش فیلدهای بیشتر مخاطب"
        )
        self.refresh_action_icons()
        self._sync_form_size()

    def showEvent(self, event: QShowEvent) -> None:
        """Raise the dialog into the usable screen area when it first opens."""
        super().showEvent(event)
        self._sync_form_size()

    def _sync_form_size(self) -> None:
        target_height = 860 if self._more_visible else 520
        fit_dialog_to_available_screen(
            self,
            preferred_width=560,
            preferred_height=target_height,
        )
        if self._more_visible:
            self._scroll.ensureWidgetVisible(self.add_custom_field_button)
            self._scroll.ensureWidgetVisible(self.extension_input)

    def _has_more_values(self) -> bool:
        return any(
            (
                self.extension_input.text().strip(),
                self.department_input.text().strip(),
                self.job_title_input.text().strip(),
                self.tags_input.toPlainText().strip(),
                self.address_input.toPlainText().strip(),
                self.description_input.toPlainText().strip(),
                self.custom_fields_table.rowCount() > 0,
            )
        )

    def _populate(
        self,
        contact: Contact,
        tags: Sequence[str],
        custom_fields: Sequence[ContactCustomField],
    ) -> None:
        self.first_name_input.setText(contact.first_name)
        self.last_name_input.setText(contact.last_name)
        self.mobile_input.setText(contact.mobile_number)
        self.landline_input.setText(contact.landline_number)
        self.extension_input.setText(contact.extension)
        self.organization_input.setText(contact.organization)
        self.department_input.setText(contact.department)
        self.job_title_input.setText(contact.job_title)
        self.email_input.setText(contact.email)
        self.address_input.setPlainText(contact.address)
        self.description_input.setPlainText(contact.description)
        index = self.category_selector.findData(contact.category_id)
        self.category_selector.setCurrentIndex(max(index, 0))
        self.tags_input.setPlainText("\n".join(tags))
        for field in custom_fields:
            self._append_custom_field_row(
                field_key=field.field_key,
                label=field.label,
                value=field.value,
            )

    def _append_custom_field_row(
        self,
        _checked: bool = False,
        *,
        field_key: str = "",
        label: str = "",
        value: str = "",
    ) -> None:
        row = self.custom_fields_table.rowCount()
        self.custom_fields_table.insertRow(row)
        for column, text in enumerate((field_key, label, value)):
            self.custom_fields_table.setItem(row, column, QTableWidgetItem(text))

    def _remove_custom_field_rows(self, _checked: bool = False) -> None:
        selected_rows = sorted(
            {index.row() for index in self.custom_fields_table.selectedIndexes()},
            reverse=True,
        )
        for row in selected_rows:
            self.custom_fields_table.removeRow(row)

    def _read_custom_fields(self) -> tuple[CustomFieldDraft, ...]:
        fields: list[CustomFieldDraft] = []
        for row in range(self.custom_fields_table.rowCount()):
            values: list[str] = []
            for column in range(3):
                item = self.custom_fields_table.item(row, column)
                values.append(item.text() if item is not None else "")
            if not any(value.strip() for value in values):
                continue
            fields.append(CustomFieldDraft(values[0], values[1], values[2]))
        return tuple(fields)

    def _validate_and_accept(self) -> None:
        category_id = self.category_selector.currentData()
        selected_category = category_id if isinstance(category_id, int) else None
        try:
            if not self.first_name_input.text().strip():
                self.first_name_input.setFocus()
                raise ContactValidationError("نام را وارد کنید.")
            if not self.last_name_input.text().strip():
                self.last_name_input.setFocus()
                raise ContactValidationError("نام خانوادگی را وارد کنید.")
            if not self.mobile_input.text().strip():
                self.mobile_input.setFocus()
                raise ContactValidationError("شماره همراه را وارد کنید.")
            draft = ContactDraft(
                first_name=self.first_name_input.text(),
                last_name=self.last_name_input.text(),
                mobile_number=self.mobile_input.text(),
                landline_number=self.landline_input.text(),
                extension=self.extension_input.text(),
                organization=self.organization_input.text(),
                department=self.department_input.text(),
                job_title=self.job_title_input.text(),
                email=self.email_input.text(),
                address=self.address_input.toPlainText(),
                description=self.description_input.toPlainText(),
                category_id=selected_category,
            )
            custom_fields = self._read_custom_fields()
            normalized_tags = tuple(
                line.strip() for line in self.tags_input.toPlainText().splitlines() if line.strip()
            )
            if len(normalized_tags) > 50:
                self.show_more_fields()
                self.tags_input.setFocus()
                raise ContactValidationError("یک مخاطب حداکثر ۵۰ برچسب می‌تواند داشته باشد.")
        except ContactValidationError as exc:
            self._draft = None
            self._custom_fields = ()
            message = persian_user_error(exc)
            if "برچسب" in message or "توضیح" in message or "نشانی" in message:
                self.show_more_fields()
            self._focus_invalid_field(message)
            self.error_label.setText(message)
            self.error_label.show()
            return
        self._draft = draft
        self._custom_fields = custom_fields
        self.error_label.clear()
        self.error_label.hide()
        self.accept()

    def _focus_invalid_field(self, message: str) -> None:
        mapping = (
            ("نام خانوادگی", self.last_name_input),
            ("شماره همراه", self.mobile_input),
            ("تلفن ثابت", self.landline_input),
            ("رایانامه", self.email_input),
            ("سازمان", self.organization_input),
            ("واحد", self.department_input),
            ("عنوان شغلی", self.job_title_input),
            ("داخلی", self.extension_input),
            ("نشانی", self.address_input),
            ("توضیح", self.description_input),
            ("نام", self.first_name_input),
        )
        for needle, widget in mapping:
            if needle in message:
                if widget in {
                    self.landline_input,
                    self.email_input,
                    self.organization_input,
                    self.department_input,
                    self.job_title_input,
                    self.extension_input,
                    self.address_input,
                    self.description_input,
                }:
                    self.show_more_fields()
                widget.setFocus()
                return
