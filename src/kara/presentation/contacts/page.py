"""Responsive contact list with transactional dialogs and background reads."""

import logging
from typing import cast

from PySide6.QtCore import Qt, QThreadPool, QTimer
from PySide6.QtGui import QResizeEvent, QShowEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from sqlalchemy.exc import SQLAlchemyError

from kara.application.contacts.import_export import (
    ContactExportService,
    ContactImportService,
)
from kara.application.contacts.service import ContactService
from kara.domain.contacts import ContactDraft, DuplicateMatchRules
from kara.domain.preferences import CONTACT_COLUMNS, PreferenceSet
from kara.infrastructure.database.models.contact import Contact, ContactCategory
from kara.presentation.action_icons import apply_action_icon, current_action_colors
from kara.presentation.contacts.details import ContactDetailsDialog
from kara.presentation.contacts.export_dialog import ContactExportDialog
from kara.presentation.contacts.form import ContactFormDialog
from kara.presentation.contacts.import_dialog import ContactImportDialog
from kara.presentation.contacts.workers import ContactLoadWorker
from kara.presentation.design_system import ThemeTokens
from kara.presentation.flow_layout import FlowLayout, wrap_button
from kara.presentation.messages import ask_confirm, ask_delete, ask_text, set_status
from kara.presentation.user_errors import persian_duplicate_reason

_logger = logging.getLogger(__name__)
_PAGE_SIZE = 50


class ContactsPage(QWidget):
    """Profile-scoped contact CRUD, search, favorites, and paginated listing."""

    def __init__(
        self,
        service: ContactService,
        profile_id: str,
        parent: QWidget | None = None,
        *,
        import_service: ContactImportService | None = None,
        export_service: ContactExportService | None = None,
        preferences: PreferenceSet | None = None,
    ) -> None:
        super().__init__(parent)
        if not profile_id:
            raise ValueError("ContactsPage requires an explicit active profile id.")
        self.setObjectName("ContactsPage")
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self._service = service
        self._profile_id = profile_id
        self._import_service = import_service
        self._export_service = export_service
        self._page_size = 50
        self._confirm_destructive = True
        self._duplicate_rules = DuplicateMatchRules()
        self._visible_columns: tuple[str, ...] = CONTACT_COLUMNS
        self._offset = 0
        self._request_id = 0
        self._contacts_by_id: dict[int, Contact] = {}
        self._pending_select_id: int | None = None
        self._thread_pool = QThreadPool(self)
        self._thread_pool.setMaxThreadCount(1)
        self._icon_text, self._icon_muted, self._icon_surface = current_action_colors()

        self.page_hint = QLabel("جست‌وجو، فیلتر و مدیریت دفترچه مخاطبین این پروفایل")
        self.page_hint.setObjectName("ContactsPageHint")
        self.page_hint.setWordWrap(True)
        self.page_hint.setAlignment(
            Qt.AlignmentFlag.AlignRight
            | Qt.AlignmentFlag.AlignAbsolute
            | Qt.AlignmentFlag.AlignVCenter
        )

        self.search_input = self._create_search_input()
        self.sort_selector = QComboBox()
        self.sort_selector.setObjectName("ContactSort")
        self.sort_selector.setAccessibleName("مرتب‌سازی مخاطبین")
        self.sort_selector.addItem("نام", "name")
        self.sort_selector.addItem("سازمان", "organization")
        self.sort_selector.addItem("آخرین تغییر", "updated")
        self.descending_checkbox = QCheckBox("نزولی")
        self.descending_checkbox.setAccessibleName("مرتب‌سازی نزولی")
        self.category_filter = QComboBox()
        self.category_filter.setObjectName("ContactCategoryFilter")
        self.category_filter.setAccessibleName("فیلتر دسته‌بندی مخاطبین")
        self.category_filter.addItem("همه دسته‌ها", None)
        self.category_filter.setMinimumWidth(140)
        self.sort_selector.setMinimumWidth(120)

        self.add_button = self._button("مخاطب جدید", "PrimaryAction", "افزودن مخاطب")
        self.import_button = self._button("ورود از فایل…", "ImportContacts", "ورود مخاطبین از فایل")
        self.export_button = self._button("خروجی…", "ExportContacts", "گرفتن خروجی از مخاطبین")
        self.import_button.setEnabled(import_service is not None)
        self.export_button.setEnabled(export_service is not None)
        self.view_button = self._button("جزئیات", "ViewContact", "نمایش جزئیات مخاطب انتخاب‌شده")
        self.edit_button = self._button("ویرایش", "EditContact", "ویرایش مخاطب انتخاب‌شده")
        self.favorite_button = self._button(
            "تغییر علاقه‌مندی", "FavoriteContact", "تغییر وضعیت علاقه‌مندی"
        )
        self.delete_button = self._button("حذف", "DangerAction", "حذف مخاطب انتخاب‌شده")
        self.add_category_button = self._button(
            "دسته جدید", "AddContactCategory", "افزودن دسته‌بندی مخاطب"
        )
        self.edit_category_button = self._button(
            "ویرایش دسته", "EditContactCategory", "ویرایش دسته‌بندی انتخاب‌شده"
        )
        self.delete_category_button = self._button(
            "حذف دسته", "DangerAction", "حذف دسته‌بندی انتخاب‌شده"
        )
        self.edit_category_button.setEnabled(False)
        self.delete_category_button.setEnabled(False)
        self.previous_button = self._button("قبلی", "PreviousContactsPage", "صفحه قبل")
        self.next_button = self._button("بعدی", "NextContactsPage", "صفحه بعد")
        self.view_button.setEnabled(False)
        self.edit_button.setEnabled(False)
        self.favorite_button.setEnabled(False)
        self.delete_button.setEnabled(False)

        filter_card = QFrame()
        filter_card.setObjectName("ContactsFilterBar")
        filter_layout = QVBoxLayout(filter_card)
        filter_layout.setContentsMargins(12, 12, 12, 12)
        filter_layout.setSpacing(10)
        self.search_input.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        filter_layout.addWidget(self.search_input)
        secondary_filters = FlowLayout(spacing=8)
        secondary_filters.addWidget(self.category_filter)
        secondary_filters.addWidget(self.sort_selector)
        secondary_filters.addWidget(self.descending_checkbox)
        filter_layout.addLayout(secondary_filters)

        toolbar_card = QFrame()
        toolbar_card.setObjectName("ContactsToolbar")
        toolbar_layout = QVBoxLayout(toolbar_card)
        toolbar_layout.setContentsMargins(12, 10, 12, 10)
        toolbar_layout.setSpacing(8)
        toolbar = FlowLayout(spacing=8)
        for button in (
            self.add_button,
            self.import_button,
            self.export_button,
            self.view_button,
            self.edit_button,
            self.favorite_button,
            self.delete_button,
            self.add_category_button,
            self.edit_category_button,
            self.delete_category_button,
        ):
            wrap_button(button)
            toolbar.addWidget(button)
        toolbar_layout.addLayout(toolbar)

        self.table = QTableWidget(0, 6)
        self.table.setObjectName("ContactsTable")
        self.table.setAccessibleName("فهرست مخاطبین")
        self.table.setHorizontalHeaderLabels(
            ["نام", "شماره همراه", "سازمان", "واحد", "عنوان شغلی", "رایانامه"]
        )
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.horizontalHeader().setDefaultAlignment(
            Qt.AlignmentFlag.AlignRight
            | Qt.AlignmentFlag.AlignAbsolute
            | Qt.AlignmentFlag.AlignVCenter
        )
        self.table.setShowGrid(False)
        self.table.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.table.setMinimumHeight(180)
        self.table.itemSelectionChanged.connect(self._update_selection_actions)
        self.table.cellDoubleClicked.connect(self._on_row_activated)

        self.empty_label = QLabel("هنوز مخاطبی ثبت نشده است.")
        self.empty_label.setObjectName("MutedText")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_label.hide()
        self.status_label = QLabel()
        self.status_label.setObjectName("MutedText")
        self.page_label = QLabel()
        self.page_label.setObjectName("MutedText")
        pagination_host = QWidget()
        pagination_host.setObjectName("ContactsPagination")
        pagination = QHBoxLayout(pagination_host)
        pagination.setContentsMargins(0, 0, 0, 0)
        pagination.setSpacing(8)
        pagination.addWidget(self.previous_button)
        pagination.addWidget(self.page_label)
        pagination.addWidget(self.next_button)
        pagination.addStretch(1)
        pagination.addWidget(self.status_label)

        host = QWidget()
        host.setObjectName("ContactsPageHost")
        host_layout = QVBoxLayout(host)
        host_layout.setContentsMargins(0, 0, 0, 0)
        host_layout.setSpacing(12)
        host_layout.addWidget(self.page_hint)
        host_layout.addWidget(filter_card)
        host_layout.addWidget(toolbar_card)
        host_layout.addWidget(self.table, 1)
        host_layout.addWidget(self.empty_label)
        host_layout.addWidget(pagination_host)

        self._page_host = host
        self._page_scroll = QScrollArea()
        self._page_scroll.setObjectName("ContactsPageScroll")
        self._page_scroll.setWidgetResizable(True)
        self._page_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._page_scroll.setWidget(host)
        self._page_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._page_scroll)

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(250)
        self._debounce.timeout.connect(self._start_load)
        self.search_input.textChanged.connect(self._search_changed)
        self.sort_selector.currentIndexChanged.connect(self._sort_changed)
        self.descending_checkbox.toggled.connect(self._sort_changed)
        self.category_filter.currentIndexChanged.connect(self._category_changed)
        self.add_button.clicked.connect(self._add_contact)
        self.import_button.clicked.connect(self._import_contacts)
        self.export_button.clicked.connect(self._export_contacts)
        self.view_button.clicked.connect(self._view_contact)
        self.edit_button.clicked.connect(self._edit_contact)
        self.favorite_button.clicked.connect(self._toggle_favorite)
        self.delete_button.clicked.connect(self._delete_contact)
        self.add_category_button.clicked.connect(self._add_category)
        self.edit_category_button.clicked.connect(self._edit_category)
        self.delete_category_button.clicked.connect(self._delete_category)
        self.previous_button.clicked.connect(self._previous_page)
        self.next_button.clicked.connect(self._next_page)
        self._sync_category_filter()
        if preferences is not None:
            self.apply_preferences(preferences)
        self.refresh_action_icons()
        self.refresh()

    def showEvent(self, event: QShowEvent) -> None:
        """Fit the contacts workspace to the visible page area."""
        super().showEvent(event)
        self._fit_page_host()

    def resizeEvent(self, event: QResizeEvent) -> None:
        """Keep the contacts workspace usable on short windows."""
        super().resizeEvent(event)
        self._fit_page_host()

    def _fit_page_host(self) -> None:
        """Scroll the contacts page when the window is shorter than the workspace."""
        self.page_hint.setVisible(self.height() >= 520)
        viewport = self._page_scroll.viewport().size()
        min_hint = self._page_host.minimumSizeHint()
        compact = viewport.height() < 540
        if compact:
            target_height = max(viewport.height(), 700)
            self._page_host.setMinimumHeight(target_height)
            self._page_host.setMaximumHeight(16777215)
        elif min_hint.height() <= viewport.height():
            target_height = viewport.height()
            self._page_host.setMinimumHeight(0)
            self._page_host.setMaximumHeight(viewport.height())
        else:
            target_height = min_hint.height()
            self._page_host.setMinimumHeight(0)
            self._page_host.setMaximumHeight(16777215)
        self._page_host.resize(viewport.width(), target_height)

    def bind_profile(self, profile_id: str, preferences: PreferenceSet | None = None) -> None:
        """Switch the page to another local profile and reload its list."""
        if not profile_id:
            raise ValueError("ContactsPage requires an explicit active profile id.")
        self._profile_id = profile_id
        self._offset = 0
        if preferences is not None:
            self.apply_preferences(preferences)
        self._sync_category_filter()
        self.refresh()

    def apply_preferences(self, preferences: PreferenceSet) -> None:
        """Apply page size, columns, duplicate rules, and confirmation policy."""
        self._page_size = preferences.contacts_page_size
        self._visible_columns = preferences.contacts_visible_columns
        self._confirm_destructive = preferences.confirm_destructive
        self._duplicate_rules = DuplicateMatchRules(
            match_phone=preferences.contacts_match_phone,
            match_email=preferences.contacts_match_email,
            match_name_and_organization=preferences.contacts_match_name_organization,
        )
        self._apply_visible_columns()

    def refresh_action_icons(self, tokens: ThemeTokens | None = None) -> None:
        """Reapply related contact-action icons for the current theme and enablement."""
        if tokens is not None:
            self._icon_text = tokens.text
            self._icon_muted = tokens.muted
            self._icon_surface = tokens.surface
        else:
            self._icon_text, self._icon_muted, self._icon_surface = current_action_colors()
        mapping = (
            (self.add_button, "plus"),
            (self.import_button, "import"),
            (self.export_button, "export"),
            (self.view_button, "view"),
            (self.edit_button, "edit"),
            (self.favorite_button, "star"),
            (self.delete_button, "trash"),
            (self.add_category_button, "folder_plus"),
            (self.edit_category_button, "folder_edit"),
            (self.delete_category_button, "trash"),
            (self.previous_button, "next"),
            (self.next_button, "prev"),
        )
        for button, icon_name in mapping:
            apply_action_icon(
                button,
                icon_name,
                text=self._icon_text,
                muted=self._icon_muted,
                surface=self._icon_surface,
            )

    def _apply_visible_columns(self) -> None:
        for index, key in enumerate(CONTACT_COLUMNS):
            self.table.setColumnHidden(index, key not in self._visible_columns)

    def _confirm_action(self, title: str, text: str) -> bool:
        if not self._confirm_destructive:
            return True
        return ask_delete(self, title, text)

    @staticmethod
    def _create_search_input() -> QLineEdit:
        search = QLineEdit()
        search.setObjectName("ContactSearch")
        search.setAccessibleName("جست‌وجو در مخاطبین")
        search.setPlaceholderText("جست‌وجوی نام، تلفن، سازمان…")
        return search

    @staticmethod
    def _button(text: str, object_name: str, accessible_name: str) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName(object_name)
        button.setAccessibleName(accessible_name)
        wrap_button(button)
        return button

    def refresh(self) -> None:
        """Request a fresh page without blocking the GUI thread."""
        self._debounce.stop()
        self._start_load()

    def reveal_contact(self, contact_id: int) -> None:
        """Open the contacts list focused on one profile-owned contact."""
        contact = self._service.get(self._profile_id, contact_id)
        if contact is None:
            return
        self.category_filter.blockSignals(True)
        self.category_filter.setCurrentIndex(0)
        self.category_filter.blockSignals(False)
        query = contact.mobile_number or contact.first_name or contact.last_name
        self.search_input.blockSignals(True)
        self.search_input.setText(query)
        self.search_input.blockSignals(False)
        self._offset = 0
        self._pending_select_id = contact_id
        self.refresh()

    def shutdown(self) -> None:
        """Stop queued refreshes and wait briefly for active reads before teardown."""
        self._debounce.stop()
        self._thread_pool.clear()
        self._thread_pool.waitForDone(5_000)

    def _search_changed(self, _text: str) -> None:
        self._offset = 0
        self._debounce.start()

    def _sort_changed(self, _value: object = None) -> None:
        self._offset = 0
        self._debounce.start()

    def _category_changed(self, _index: int) -> None:
        selected = isinstance(self.category_filter.currentData(), int)
        self.edit_category_button.setEnabled(selected)
        self.delete_category_button.setEnabled(selected)
        self.refresh_action_icons()
        self._offset = 0
        self._debounce.start()

    def _start_load(self) -> None:
        self._request_id += 1
        request_id = self._request_id
        set_status(self.status_label, "در حال بارگذاری…", "info")
        self._thread_pool.clear()
        worker = ContactLoadWorker(
            request_id,
            self._service,
            self._profile_id,
            query=self.search_input.text(),
            category_id=(
                self.category_filter.currentData()
                if isinstance(self.category_filter.currentData(), int)
                else None
            ),
            sort_by=str(self.sort_selector.currentData()),
            descending=self.descending_checkbox.isChecked(),
            offset=self._offset,
            limit=self._page_size,
        )
        worker.signals.loaded.connect(self._apply_loaded)
        worker.signals.failed.connect(self._apply_failed)
        self._thread_pool.start(worker)

    def _apply_loaded(self, request_id: int, payload: object) -> None:
        if request_id != self._request_id:
            return
        if not isinstance(payload, list) or not all(isinstance(item, Contact) for item in payload):
            self._apply_failed(request_id)
            return
        contacts = cast(list[Contact], payload)
        self._contacts_by_id = {contact.id: contact for contact in contacts}
        self.table.clearSelection()
        self.table.setRowCount(len(contacts))
        for row, contact in enumerate(contacts):
            values = (
                contact.full_name,
                contact.mobile_number,
                contact.organization,
                contact.department,
                contact.job_title,
                contact.email,
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                alignment = (
                    Qt.AlignmentFlag.AlignLeft if column in (1, 5) else Qt.AlignmentFlag.AlignRight
                )
                item.setTextAlignment(
                    alignment | Qt.AlignmentFlag.AlignAbsolute | Qt.AlignmentFlag.AlignVCenter
                )
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, contact.id)
                self.table.setItem(row, column, item)
        has_contacts = bool(contacts)
        self.empty_label.setText(
            "نتیجه‌ای یافت نشد." if self.search_input.text().strip() else "هنوز مخاطبی ثبت نشده است."
        )
        self.empty_label.setVisible(not has_contacts)
        self.table.setVisible(has_contacts)
        self.previous_button.setEnabled(self._offset > 0)
        self.next_button.setEnabled(len(contacts) == self._page_size)
        self._apply_visible_columns()
        start = self._offset + 1 if contacts else 0
        end = self._offset + len(contacts)
        self.page_label.setText(f"نمایش {start} تا {end}")
        set_status(self.status_label, f"{len(contacts)} مخاطب در این صفحه")
        pending_id = self._pending_select_id
        self._pending_select_id = None
        if pending_id is not None:
            self._select_contact_id(pending_id)
        self._update_selection_actions()

    def _apply_failed(self, request_id: int) -> None:
        if request_id != self._request_id:
            return
        self.table.setRowCount(0)
        self._contacts_by_id.clear()
        self.empty_label.setText("بارگذاری مخاطبین انجام نشد. دوباره تلاش کنید.")
        self.empty_label.show()
        self.table.hide()
        set_status(self.status_label, "خطا در خواندن مخاطبین", "error")
        self._update_selection_actions()

    def _select_contact_id(self, contact_id: int) -> None:
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item is not None and item.data(Qt.ItemDataRole.UserRole) == contact_id:
                self.table.selectRow(row)
                self.table.setCurrentCell(row, 0)
                return

    def _selected_contacts(self) -> list[Contact]:
        rows = {index.row() for index in self.table.selectionModel().selectedRows()}
        if not rows and self.table.currentRow() >= 0:
            rows.add(self.table.currentRow())
        contacts: list[Contact] = []
        for row in rows:
            item = self.table.item(row, 0)
            contact_id = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
            contact = self._contacts_by_id.get(contact_id) if isinstance(contact_id, int) else None
            if contact is not None:
                contacts.append(contact)
        return contacts

    def _selected_contact(self) -> Contact | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        contact_id = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        return self._contacts_by_id.get(contact_id) if isinstance(contact_id, int) else None

    def _update_selection_actions(self) -> None:
        contact = self._selected_contact()
        selected = contact is not None
        self.view_button.setEnabled(selected)
        self.edit_button.setEnabled(selected)
        self.favorite_button.setEnabled(selected)
        self.delete_button.setEnabled(bool(self._selected_contacts()))
        if contact is not None:
            self.favorite_button.setText(
                "حذف از علاقه‌مندی‌ها" if contact.is_favorite else "افزودن به علاقه‌مندی‌ها"
            )
        self.refresh_action_icons()

    def _categories(self) -> list[ContactCategory]:
        try:
            return self._service.list_categories(self._profile_id)
        except (SQLAlchemyError, LookupError, ValueError) as exc:
            self._report_failure("خواندن دسته‌بندی‌ها", exc)
            return []

    def _selected_category_id(self) -> int | None:
        value = self.category_filter.currentData()
        return value if isinstance(value, int) else None

    def _sync_category_filter(self, selected_id: int | None = None) -> None:
        self.category_filter.blockSignals(True)
        self.category_filter.clear()
        self.category_filter.addItem("همه دسته‌ها", None)
        categories = self._categories()
        selected_index = 0
        for category in categories:
            self.category_filter.addItem(category.name, category.id)
            if category.id == selected_id:
                selected_index = self.category_filter.count() - 1
        self.category_filter.setCurrentIndex(selected_index)
        self.category_filter.blockSignals(False)
        self._category_changed(selected_index)

    def _add_category(self, _checked: bool = False) -> None:
        name, accepted = ask_text(self, "دسته جدید", "نام دسته‌بندی:")
        if not accepted:
            return
        try:
            category = self._service.create_category(self._profile_id, name)
        except (SQLAlchemyError, LookupError, ValueError) as exc:
            self._report_failure("افزودن دسته‌بندی", exc)
            return
        self._sync_category_filter(category.id)
        set_status(self.status_label, "دسته‌بندی افزوده شد.", "success")

    def _edit_category(self, _checked: bool = False) -> None:
        category_id = self._selected_category_id()
        if category_id is None:
            return
        category = next(
            (item for item in self._categories() if item.id == category_id),
            None,
        )
        if category is None:
            self._sync_category_filter()
            return
        name, accepted = ask_text(
            self,
            "ویرایش دسته‌بندی",
            "نام دسته‌بندی:",
            text=category.name,
        )
        if not accepted:
            return
        try:
            updated = self._service.update_category(
                self._profile_id,
                category_id,
                name,
                category.color,
            )
        except (SQLAlchemyError, LookupError, ValueError) as exc:
            self._report_failure("ویرایش دسته‌بندی", exc)
            return
        if updated is not None:
            self._sync_category_filter(category_id)

    def _delete_category(self, _checked: bool = False) -> None:
        category_id = self._selected_category_id()
        if category_id is None:
            return
        if not self._confirm_action(
            "حذف دسته‌بندی",
            "این دسته‌بندی حذف شود؟ مخاطبین دارای دسته باید ابتدا دوباره دسته‌بندی شوند.",
        ):
            return
        try:
            deleted = self._service.delete_category(self._profile_id, category_id)
        except (SQLAlchemyError, LookupError, ValueError) as exc:
            self._report_failure("حذف دسته‌بندی", exc)
            return
        if deleted:
            self._sync_category_filter()

    def _import_contacts(self, _checked: bool = False) -> None:
        if self._import_service is None:
            return
        dialog = ContactImportDialog(self._import_service, self._profile_id, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.refresh()

    def _export_contacts(self, _checked: bool = False) -> None:
        if self._export_service is None:
            return
        selected_ids = tuple(contact.id for contact in self._selected_contacts())
        categories = tuple((category.id, category.name) for category in self._categories())
        dialog = ContactExportDialog(
            self._export_service,
            self._profile_id,
            categories,
            selected_ids,
            query=self.search_input.text(),
            current_category_id=self._selected_category_id(),
            parent=self,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.report is None:
            return
        self.status_label.setText(
            f"{dialog.report.rows_written} مخاطب در خروجی نوشته شد: {dialog.destination}"
        )

    def _add_contact(self, _checked: bool = False) -> None:
        dialog = ContactFormDialog(self._categories(), parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        draft = dialog.draft
        if not self._confirm_duplicates(draft):
            return
        try:
            self._service.save_contact(
                self._profile_id,
                draft,
                tags=dialog.tags,
                custom_fields=dialog.custom_fields,
            )
        except (SQLAlchemyError, LookupError, ValueError) as exc:
            self._report_failure("ذخیره مخاطب", exc)
        else:
            self._offset = 0
            self.refresh()

    def _view_contact(self, _checked: bool = False) -> None:
        contact = self._selected_contact()
        if contact is None:
            return
        try:
            latest = self._service.get(self._profile_id, contact.id)
            if latest is None:
                self.refresh()
                return
            tags = tuple(
                tag.name for tag in self._service.list_contact_tags(self._profile_id, latest.id)
            )
            custom_fields = tuple(self._service.list_custom_fields(self._profile_id, latest.id))
            if not self._service.record_view(self._profile_id, latest.id):
                self.refresh()
                return
        except (SQLAlchemyError, LookupError, ValueError) as exc:
            self._report_failure("خواندن جزئیات مخاطب", exc)
            return
        category_name = next(
            (item.name for item in self._categories() if item.id == latest.category_id),
            None,
        )
        ContactDetailsDialog(
            latest,
            category_name=category_name,
            tags=tags,
            custom_fields=custom_fields,
            parent=self,
        ).exec()

    def _edit_contact(self, _checked: bool = False) -> None:
        contact = self._selected_contact()
        if contact is None:
            return
        try:
            latest = self._service.get(self._profile_id, contact.id)
        except (SQLAlchemyError, LookupError, ValueError) as exc:
            self._report_failure("خواندن مخاطب", exc)
            return
        if latest is None:
            self.refresh()
            return
        try:
            tags = tuple(
                tag.name for tag in self._service.list_contact_tags(self._profile_id, latest.id)
            )
            custom_fields = tuple(self._service.list_custom_fields(self._profile_id, latest.id))
        except (SQLAlchemyError, LookupError, ValueError) as exc:
            self._report_failure("خواندن برچسب‌ها و فیلدهای مخاطب", exc)
            return
        dialog = ContactFormDialog(
            self._categories(),
            latest,
            self,
            tags=tags,
            custom_fields=custom_fields,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        draft = dialog.draft
        if not self._confirm_duplicates(draft, exclude_contact_id=latest.id):
            return
        try:
            self._service.save_contact(
                self._profile_id,
                draft,
                contact_id=latest.id,
                tags=dialog.tags,
                custom_fields=dialog.custom_fields,
            )
        except (SQLAlchemyError, LookupError, ValueError) as exc:
            self._report_failure("ویرایش مخاطب", exc)
        else:
            self.refresh()

    def _confirm_duplicates(
        self,
        draft: ContactDraft,
        *,
        exclude_contact_id: int | None = None,
    ) -> bool:
        try:
            candidates = self._service.find_duplicate_candidates(
                self._profile_id,
                draft,
                exclude_contact_id=exclude_contact_id,
                rules=self._duplicate_rules,
            )
        except (SQLAlchemyError, LookupError, ValueError) as exc:
            self._report_failure("بررسی مخاطب تکراری", exc)
            return False
        if not candidates:
            return True
        details = "\n".join(
            (
                f"• {candidate.full_name} — "
                f"{'، '.join(persian_duplicate_reason(reason) for reason in candidate.reasons)}"
            )
            for candidate in candidates
        )
        return ask_confirm(
            self,
            "احتمال مخاطب تکراری",
            f"موارد مشابه پیدا شد:\n{details}\n\nبا وجود این موارد ثبت شود؟",
        )

    def _toggle_favorite(self, _checked: bool = False) -> None:
        contact = self._selected_contact()
        if contact is None:
            return
        try:
            self._service.set_favorite(self._profile_id, contact.id, not contact.is_favorite)
        except (SQLAlchemyError, LookupError, ValueError) as exc:
            self._report_failure("تغییر علاقه‌مندی", exc)
        else:
            self.refresh()

    def _delete_contact(self, _checked: bool = False) -> None:
        contacts = self._selected_contacts()
        if not contacts:
            return
        question = (
            f"مخاطب «{contacts[0].full_name}» حذف شود؟ مورد حذف‌شده به زباله‌دان می‌رود."
            if len(contacts) == 1
            else f"{len(contacts)} مخاطب انتخاب‌شده حذف شوند؟ موارد حذف‌شده به زباله‌دان می‌روند."
        )
        if not self._confirm_action("حذف مخاطب", question):
            return
        try:
            self._service.soft_delete_many(
                self._profile_id,
                [contact.id for contact in contacts],
            )
        except (SQLAlchemyError, LookupError, ValueError) as exc:
            self._report_failure("حذف مخاطب", exc)
        else:
            self.refresh()

    def _previous_page(self, _checked: bool = False) -> None:
        self._offset = max(0, self._offset - self._page_size)
        self.refresh()

    def _next_page(self, _checked: bool = False) -> None:
        self._offset += self._page_size
        self.refresh()

    def _on_row_activated(self, _row: int, _column: int) -> None:
        self._view_contact()

    def _report_failure(self, action: str, error: Exception) -> None:
        _logger.error("Contact action failed during %s (%s).", action, type(error).__name__)
        set_status(self.status_label, "عملیات انجام نشد؛ اطلاعات مخاطب تغییر نکرد.", "error")
