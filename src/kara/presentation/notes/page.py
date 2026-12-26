"""Profile-scoped notes workspace with list/card views and autosave."""

from __future__ import annotations

import logging
from typing import cast

from PySide6.QtCore import Qt, QThreadPool, QTimer
from PySide6.QtGui import QResizeEvent, QShowEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QVBoxLayout,
    QWidget,
)
from sqlalchemy.exc import SQLAlchemyError

from kara.application.notes.service import NoteService
from kara.domain.notes import NoteDraft, NoteValidationError
from kara.domain.preferences import PreferenceSet
from kara.infrastructure.database.models.note import Note
from kara.presentation.action_icons import apply_action_icon, current_action_colors
from kara.presentation.design_system import ThemeTokens
from kara.presentation.flow_layout import FlowLayout, wrap_button
from kara.presentation.messages import ask_confirm, ask_delete, ask_text, set_status
from kara.presentation.notes.editor import NoteEditorWidget
from kara.presentation.notes.templates_dialog import NoteTemplatesDialog
from kara.presentation.notes.workers import NoteLoadWorker, NoteRecoveryWorker, NoteSaveWorker
from kara.presentation.user_errors import persian_user_error

_logger = logging.getLogger(__name__)
_PAGE_SIZE = 50
_NOTE_COLORS = (
    ("بدون رنگ", None),
    ("آبی", "#2563EB"),
    ("سبز", "#14B8A6"),
    ("زرد", "#EAB308"),
    ("قرمز", "#EF4444"),
    ("بنفش", "#8B5CF6"),
)


class NotesPage(QWidget):
    """RTL notes manager with search, templates, autosave, and trash recovery."""

    def __init__(
        self,
        service: NoteService,
        profile_id: str,
        parent: QWidget | None = None,
        *,
        preferences: PreferenceSet | None = None,
    ) -> None:
        super().__init__(parent)
        if not profile_id:
            raise ValueError("NotesPage requires an explicit active profile id.")
        self.setObjectName("NotesPage")
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self._service = service
        self._profile_id = profile_id
        self._offset = 0
        self._request_id = 0
        self._save_id = 0
        self._recovery_id = 0
        self._notes_by_id: dict[int, Note] = {}
        self._current_note_id: int | None = None
        self._pending_select_id: int | None = None
        self._dirty = False
        self._loading_note = False
        self._pending_create_feedback = False
        self._confirm_destructive = True
        self._autosave_enabled = True
        self._thread_pool = QThreadPool(self)
        self._thread_pool.setMaxThreadCount(1)
        self._icon_text, self._icon_muted, self._icon_surface = current_action_colors()

        self.page_hint = QLabel("جست‌وجو، ویرایش و مدیریت یادداشت‌های این پروفایل")
        self.page_hint.setObjectName("NotesPageHint")
        self.page_hint.setWordWrap(True)
        self.page_hint.setAlignment(
            Qt.AlignmentFlag.AlignRight
            | Qt.AlignmentFlag.AlignAbsolute
            | Qt.AlignmentFlag.AlignVCenter
        )

        self.search_input = QLineEdit()
        self.search_input.setObjectName("NoteSearch")
        self.search_input.setAccessibleName("جست‌وجو در یادداشت‌ها")
        self.search_input.setPlaceholderText("جست‌وجوی عنوان یا متن…")
        self.view_selector = QComboBox()
        self.view_selector.setObjectName("NoteViewFilter")
        self.view_selector.addItem("فعال", "active")
        self.view_selector.addItem("بایگانی", "archived")
        self.view_selector.addItem("زباله‌دان", "trash")
        self.layout_selector = QComboBox()
        self.layout_selector.setObjectName("NoteLayoutMode")
        self.layout_selector.addItem("فهرست", "list")
        self.layout_selector.addItem("کارت", "card")
        self.sort_selector = QComboBox()
        self.sort_selector.setObjectName("NoteSort")
        self.sort_selector.addItem("آخرین تغییر", "updated")
        self.sort_selector.addItem("عنوان", "title")
        self.sort_selector.addItem("تاریخ ایجاد", "created")
        self.category_filter = QComboBox()
        self.category_filter.setObjectName("NoteCategoryFilter")
        self.category_filter.addItem("همه دسته‌ها", None)
        self.favorites_checkbox = QCheckBox("علاقه‌مندی")
        self.pinned_checkbox = QCheckBox("سنجاق‌شده")

        self.new_button = self._button("یادداشت جدید", "PrimaryAction", "ایجاد یادداشت")
        self.template_button = self._button("قالب‌ها", "SecondaryAction", "انتخاب یا مدیریت قالب")
        self.duplicate_button = self._button("رونوشت", "SecondaryAction", "ایجاد رونوشت یادداشت")
        self.favorite_button = self._button("علاقه‌مندی", "SecondaryAction", "تغییر علاقه‌مندی")
        self.pin_button = self._button("سنجاق", "SecondaryAction", "سنجاق کردن یادداشت")
        self.archive_button = self._button("بایگانی", "SecondaryAction", "بایگانی یادداشت")
        self.delete_button = self._button("حذف", "DangerAction", "حذف یادداشت انتخاب‌شده")
        self.restore_button = self._button("بازیابی", "SecondaryAction", "بازیابی از زباله‌دان")
        self.purge_button = self._button("حذف دائم", "DangerAction", "حذف دائمی یادداشت")
        self.category_button = self._button("دسته جدید", "SecondaryAction", "افزودن دسته یادداشت")
        self.previous_button = self._button("قبلی", "SecondaryAction", "صفحه قبل")
        self.next_button = self._button("بعدی", "SecondaryAction", "صفحه بعد")

        self.note_list = QListWidget()
        self.note_list.setObjectName("NoteList")
        self.note_list.setAccessibleName("فهرست یادداشت‌ها")
        self.note_list.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.empty_label = QLabel("هنوز یادداشتی در این نما نیست.")
        self.empty_label.setObjectName("MutedText")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_label = QLabel()
        self.status_label.setObjectName("MutedText")
        self.page_label = QLabel()
        self.page_label.setObjectName("MutedText")
        self.save_label = QLabel("آماده")
        self.save_label.setObjectName("MutedText")

        self.editor = NoteEditorWidget()
        self.category_selector = QComboBox()
        self.category_selector.setObjectName("NoteCategorySelector")
        self.category_selector.addItem("بدون دسته", None)
        self.color_selector = QComboBox()
        self.color_selector.setObjectName("NoteColorSelector")
        for label, value in _NOTE_COLORS:
            self.color_selector.addItem(label, value)
        self.tags_input = QLineEdit()
        self.tags_input.setObjectName("NoteTags")
        self.tags_input.setPlaceholderText("برچسب‌ها با ویرگول")
        self.tags_input.setAccessibleName("برچسب‌های یادداشت")

        self._build_layout()
        self._connect_signals()
        self.refresh_action_icons()
        self._autosave_timer = QTimer(self)
        self._autosave_timer.setSingleShot(True)
        self._autosave_timer.setInterval(700)
        self._autosave_timer.timeout.connect(self._start_autosave)
        self._recovery_timer = QTimer(self)
        self._recovery_timer.setSingleShot(True)
        self._recovery_timer.setInterval(300)
        self._recovery_timer.timeout.connect(self._start_recovery_write)
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(250)
        self._search_timer.timeout.connect(self.refresh)
        self._sync_categories()
        if preferences is not None:
            self.apply_preferences(preferences)
        self.refresh()
        self._offer_recovery()

    def bind_profile(self, profile_id: str, preferences: PreferenceSet | None = None) -> None:
        """Switch notes to another local profile after flushing pending edits."""
        if not profile_id:
            raise ValueError("NotesPage requires an explicit active profile id.")
        self.shutdown()
        self._profile_id = profile_id
        self._current_note_id = None
        self._offset = 0
        self.editor.set_content("", "")
        if preferences is not None:
            self.apply_preferences(preferences)
        self._sync_categories()
        self.refresh()
        self._offer_recovery()

    def refresh_action_icons(self, tokens: ThemeTokens | None = None) -> None:
        """Reapply related notes-action icons for the current theme."""
        if tokens is not None:
            self._icon_text = tokens.text
            self._icon_muted = tokens.muted
            self._icon_surface = tokens.surface
        else:
            self._icon_text, self._icon_muted, self._icon_surface = current_action_colors()
        mapping = (
            (self.new_button, "plus"),
            (self.template_button, "template"),
            (self.duplicate_button, "copy"),
            (self.favorite_button, "star"),
            (self.pin_button, "pin"),
            (self.archive_button, "archive"),
            (self.delete_button, "trash"),
            (self.restore_button, "restore"),
            (self.purge_button, "trash"),
            (self.category_button, "folder_plus"),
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
        self.editor.refresh_action_icons(
            text=self._icon_text,
            muted=self._icon_muted,
            surface=self._icon_surface,
        )
        self.editor.apply_theme_colors(
            text=self._icon_text,
            surface=self._icon_surface,
            link=tokens.primary if tokens is not None else None,
        )

    def has_unsaved_changes(self) -> bool:
        """Return whether the open note still has unsaved edits."""
        return self._dirty

    def apply_preferences(self, preferences: PreferenceSet) -> None:
        """Apply list/card mode, autosave timing, and confirmation policy."""
        self._confirm_destructive = preferences.confirm_destructive
        self._autosave_enabled = preferences.notes_autosave_enabled
        self._autosave_timer.setInterval(preferences.notes_autosave_ms)
        index = self.layout_selector.findData(preferences.notes_layout_mode)
        self.layout_selector.setCurrentIndex(max(index, 0))

    def refresh(self) -> None:
        """Request a fresh note page without blocking the GUI thread."""
        self._search_timer.stop()
        self._start_load()

    def reveal_note(self, note_id: int) -> None:
        """Open the notes list focused on one profile-owned note."""
        note = self._service.get(self._profile_id, note_id)
        if note is None:
            return
        self.view_selector.blockSignals(True)
        self.favorites_checkbox.blockSignals(True)
        self.pinned_checkbox.blockSignals(True)
        self.category_filter.blockSignals(True)
        self.view_selector.setCurrentIndex(self.view_selector.findData("active"))
        self.favorites_checkbox.setChecked(False)
        self.pinned_checkbox.setChecked(False)
        self.category_filter.setCurrentIndex(0)
        self.view_selector.blockSignals(False)
        self.favorites_checkbox.blockSignals(False)
        self.pinned_checkbox.blockSignals(False)
        self.category_filter.blockSignals(False)
        self.search_input.blockSignals(True)
        self.search_input.setText(note.title)
        self.search_input.blockSignals(False)
        self._offset = 0
        self._pending_select_id = note_id
        self.refresh()

    def shutdown(self) -> None:
        """Flush pending edits, then stop background note work."""
        self._autosave_timer.stop()
        self._recovery_timer.stop()
        self._search_timer.stop()
        if self._dirty:
            self._save_now()
        self._thread_pool.clear()
        self._thread_pool.waitForDone(5_000)

    def _button(self, text: str, object_name: str, accessible_name: str) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName(object_name)
        button.setAccessibleName(accessible_name)
        wrap_button(button)
        return button

    def _build_layout(self) -> None:
        filter_card = QFrame()
        filter_card.setObjectName("NotesFilterBar")
        filter_layout = QVBoxLayout(filter_card)
        filter_layout.setContentsMargins(10, 8, 10, 8)
        filter_layout.setSpacing(8)
        self.search_input.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        filter_layout.addWidget(self.search_input)
        secondary_filters = FlowLayout(spacing=8)
        for filter_widget in (
            self.view_selector,
            self.layout_selector,
            self.sort_selector,
            self.category_filter,
            self.favorites_checkbox,
            self.pinned_checkbox,
        ):
            secondary_filters.addWidget(filter_widget)
        filter_layout.addLayout(secondary_filters)

        toolbar_card = QFrame()
        toolbar_card.setObjectName("NotesToolbar")
        toolbar_layout = QVBoxLayout(toolbar_card)
        toolbar_layout.setContentsMargins(10, 8, 10, 8)
        toolbar_layout.setSpacing(8)
        toolbar = FlowLayout(spacing=8)
        for action_button in (
            self.new_button,
            self.template_button,
            self.duplicate_button,
            self.favorite_button,
            self.pin_button,
            self.archive_button,
            self.delete_button,
            self.restore_button,
            self.purge_button,
            self.category_button,
        ):
            wrap_button(action_button)
            toolbar.addWidget(action_button)
        toolbar_layout.addLayout(toolbar)

        list_panel = QFrame()
        list_panel.setObjectName("NotesListCard")
        list_panel.setMinimumHeight(140)
        list_panel.setMinimumWidth(180)
        list_layout = QVBoxLayout(list_panel)
        list_layout.setContentsMargins(8, 8, 8, 8)
        list_layout.addWidget(self.note_list, 1)
        list_layout.addWidget(self.empty_label)
        pagination = QHBoxLayout()
        pagination.addWidget(self.previous_button)
        pagination.addWidget(self.page_label)
        pagination.addWidget(self.next_button)
        pagination.addStretch(1)
        pagination.addWidget(self.status_label)
        list_layout.addLayout(pagination)

        meta = QHBoxLayout()
        meta.setDirection(QHBoxLayout.Direction.RightToLeft)
        meta.setSpacing(8)
        meta.addWidget(QLabel("دسته"))
        meta.addWidget(self.category_selector)
        meta.addWidget(QLabel("رنگ"))
        meta.addWidget(self.color_selector)
        self.tags_input.setMinimumWidth(96)
        meta.addWidget(self.tags_input, 1)
        meta.addWidget(self.save_label)

        editor_panel = QFrame()
        editor_panel.setObjectName("NotesEditorCard")
        editor_panel.setMinimumHeight(160)
        editor_panel.setMinimumWidth(280)
        editor_layout = QVBoxLayout(editor_panel)
        editor_layout.setContentsMargins(8, 8, 8, 8)
        editor_layout.addLayout(meta)
        editor_layout.addWidget(self.editor, 1)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setObjectName("NotesSplitter")
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(editor_panel)
        self.splitter.addWidget(list_panel)
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 2)

        host = QWidget()
        host.setObjectName("NotesPageHost")
        host_layout = QVBoxLayout(host)
        host_layout.setContentsMargins(0, 0, 0, 0)
        host_layout.setSpacing(8)
        host_layout.addWidget(self.page_hint)
        host_layout.addWidget(filter_card)
        host_layout.addWidget(toolbar_card)
        self.splitter.setMinimumHeight(220)
        host_layout.addWidget(self.splitter, 1)

        self._page_host = host
        self._page_scroll = QScrollArea()
        self._page_scroll.setObjectName("NotesPageScroll")
        self._page_scroll.setWidgetResizable(True)
        self._page_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._page_scroll.setWidget(host)
        self._page_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._page_scroll)
        self._update_action_state()

    def showEvent(self, event: QShowEvent) -> None:
        """Fit the notes workspace to the visible page area."""
        super().showEvent(event)
        self._fit_page_host()

    def resizeEvent(self, event: QResizeEvent) -> None:
        """Stack the editor and list on narrow windows."""
        super().resizeEvent(event)
        self._fit_page_host()

    def _fit_page_host(self) -> None:
        """Keep the notes workspace inside the viewport on short windows."""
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
        orientation = Qt.Orientation.Vertical if self.width() < 560 else Qt.Orientation.Horizontal
        if self.splitter.orientation() != orientation:
            self.splitter.setOrientation(orientation)
            if orientation is Qt.Orientation.Vertical:
                self.splitter.setSizes([max(280, self.height() // 2), max(180, self.height() // 3)])
            else:
                self.splitter.setSizes(
                    [max(280, int(self.width() * 0.62)), max(180, int(self.width() * 0.34))]
                )
        elif orientation is Qt.Orientation.Horizontal and self.width() < 760:
            self.splitter.setSizes(
                [max(280, int(self.width() * 0.62)), max(180, int(self.width() * 0.34))]
            )

    def _connect_signals(self) -> None:
        self.search_input.textChanged.connect(self._search_changed)
        self.view_selector.currentIndexChanged.connect(self._filters_changed)
        self.layout_selector.currentIndexChanged.connect(self._apply_layout_mode)
        self.sort_selector.currentIndexChanged.connect(self._filters_changed)
        self.category_filter.currentIndexChanged.connect(self._filters_changed)
        self.favorites_checkbox.toggled.connect(self._filters_changed)
        self.pinned_checkbox.toggled.connect(self._filters_changed)
        self.note_list.currentItemChanged.connect(self._on_note_selected)
        self.new_button.clicked.connect(self._create_note)
        self.template_button.clicked.connect(self._open_templates)
        self.duplicate_button.clicked.connect(self._duplicate_note)
        self.favorite_button.clicked.connect(self._toggle_favorite)
        self.pin_button.clicked.connect(self._toggle_pin)
        self.archive_button.clicked.connect(self._toggle_archive)
        self.delete_button.clicked.connect(self._trash_note)
        self.restore_button.clicked.connect(self._restore_note)
        self.purge_button.clicked.connect(self._purge_note)
        self.category_button.clicked.connect(self._add_category)
        self.previous_button.clicked.connect(self._previous_page)
        self.next_button.clicked.connect(self._next_page)
        self.editor.content_changed.connect(self._mark_dirty)
        self.category_selector.currentIndexChanged.connect(self._mark_dirty)
        self.color_selector.currentIndexChanged.connect(self._mark_dirty)
        self.tags_input.textChanged.connect(self._mark_dirty)

    def _search_changed(self, _text: str) -> None:
        self._offset = 0
        self._search_timer.start()

    def _filters_changed(self, *_arguments: object) -> None:
        self._offset = 0
        self.refresh()

    def _apply_layout_mode(self, _index: int = 0) -> None:
        if self.layout_selector.currentData() == "card":
            self.note_list.setViewMode(QListWidget.ViewMode.IconMode)
            self.note_list.setResizeMode(QListWidget.ResizeMode.Adjust)
            self.note_list.setMovement(QListWidget.Movement.Static)
            self.note_list.setGridSize(self.note_list.gridSize())
            self.note_list.setWordWrap(True)
            self.note_list.setSpacing(8)
        else:
            self.note_list.setViewMode(QListWidget.ViewMode.ListMode)
            self.note_list.setWordWrap(False)
        self.refresh()

    def _start_load(self) -> None:
        self._request_id += 1
        request_id = self._request_id
        set_status(self.status_label, "در حال بارگذاری…", "info")
        worker = NoteLoadWorker(
            request_id,
            self._service,
            self._profile_id,
            query=self.search_input.text(),
            category_id=(
                self.category_filter.currentData()
                if isinstance(self.category_filter.currentData(), int)
                else None
            ),
            favorites_only=self.favorites_checkbox.isChecked(),
            pinned_only=self.pinned_checkbox.isChecked(),
            view=str(self.view_selector.currentData()),
            sort_by=str(self.sort_selector.currentData()),
            descending=self.sort_selector.currentData() != "title",
            offset=self._offset,
            limit=_PAGE_SIZE,
        )
        worker.signals.loaded.connect(self._apply_loaded)
        worker.signals.failed.connect(self._apply_failed)
        self._thread_pool.start(worker)

    def _apply_loaded(self, request_id: int, payload: object) -> None:
        if request_id != self._request_id:
            return
        if not isinstance(payload, list) or not all(isinstance(item, Note) for item in payload):
            self._apply_failed(request_id)
            return
        notes = cast(list[Note], payload)
        selected_id = (
            self._pending_select_id
            if self._pending_select_id is not None
            else self._current_note_id
        )
        self._pending_select_id = None
        self._notes_by_id = {note.id: note for note in notes}
        self.note_list.blockSignals(True)
        self.note_list.clear()
        card_mode = self.layout_selector.currentData() == "card"
        for note in notes:
            preview = note.body_plain[:80]
            flags = []
            if note.is_pinned:
                flags.append("سنجاق")
            if note.is_favorite:
                flags.append("علاقه‌مندی")
            suffix = f" · {'، '.join(flags)}" if flags else ""
            text = f"{note.title}{suffix}"
            if card_mode and preview:
                text = f"{text}\n{preview}"
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, note.id)
            if note.color:
                item.setToolTip(note.color)
            self.note_list.addItem(item)
        self.note_list.blockSignals(False)
        if notes:
            self.empty_label.hide()
        else:
            if self.search_input.text().strip():
                self.empty_label.setText("نتیجه‌ای برای این جست‌وجو یافت نشد.")
            else:
                self.empty_label.setText("هنوز یادداشتی در این نما نیست.")
            self.empty_label.show()
        self.note_list.setVisible(bool(notes))
        page = (self._offset // _PAGE_SIZE) + 1
        self.page_label.setText(f"صفحه {page}")
        set_status(self.status_label, f"{len(notes)} یادداشت")
        self.previous_button.setEnabled(self._offset > 0)
        self.next_button.setEnabled(len(notes) == _PAGE_SIZE)
        if selected_id is not None:
            self._select_note_id(selected_id)
        self._update_action_state()

    def _apply_failed(self, request_id: int) -> None:
        if request_id != self._request_id:
            return
        self.note_list.clear()
        self.note_list.hide()
        self.empty_label.setText("بارگذاری یادداشت‌ها انجام نشد. دوباره تلاش کنید.")
        self.empty_label.show()
        set_status(self.status_label, "بارگذاری یادداشت‌ها انجام نشد.", "error")

    def _select_note_id(self, note_id: int) -> None:
        for index in range(self.note_list.count()):
            item = self.note_list.item(index)
            if item is not None and item.data(Qt.ItemDataRole.UserRole) == note_id:
                self.note_list.setCurrentItem(item)
                return

    def _on_note_selected(
        self,
        current: QListWidgetItem | None,
        _previous: QListWidgetItem | None,
    ) -> None:
        if self._dirty:
            self._save_now()
        if current is None:
            self._current_note_id = None
            self._update_action_state()
            return
        note_id = current.data(Qt.ItemDataRole.UserRole)
        if not isinstance(note_id, int):
            return
        note = self._service.get(
            self._profile_id,
            note_id,
            include_deleted=self.view_selector.currentData() == "trash",
        )
        if note is None:
            return
        self._load_note(note)

    def _load_note(self, note: Note) -> None:
        self._loading_note = True
        try:
            self._current_note_id = note.id
            self.editor.set_content(note.title, note.body_html)
            self._set_combo_data(self.category_selector, note.category_id)
            self._set_combo_data(self.color_selector, note.color)
            tags = [tag.name for tag in self._service.list_note_tags(self._profile_id, note.id)]
            self.tags_input.setText("، ".join(tags))
            in_trash = note.deleted_at_utc is not None
            self.editor.set_read_only(in_trash)
            self.category_selector.setEnabled(not in_trash)
            self.color_selector.setEnabled(not in_trash)
            self.tags_input.setEnabled(not in_trash)
            self._dirty = False
            if self._pending_create_feedback:
                set_status(self.save_label, "یادداشت جدید آماده نوشتن است.", "success")
            else:
                self.save_label.setText("ذخیره شده")
        finally:
            self._loading_note = False
        self._update_action_state()

    def _set_combo_data(self, combo: QComboBox, value: object) -> None:
        index = combo.findData(value)
        combo.setCurrentIndex(index if index >= 0 else 0)

    def _current_tags(self) -> tuple[str, ...]:
        raw = self.tags_input.text().replace(",", "،")
        return tuple(part.strip() for part in raw.split("،") if part.strip())

    def _current_draft(self) -> NoteDraft:
        category_id = self.category_selector.currentData()
        color = self.color_selector.currentData()
        return NoteDraft(
            title=self.editor.title(),
            body_html=self.editor.body_html(),
            category_id=category_id if isinstance(category_id, int) else None,
            color=color if isinstance(color, str) else None,
            is_favorite=self._current_flag("is_favorite"),
            is_pinned=self._current_flag("is_pinned"),
            is_archived=self._current_flag("is_archived"),
        )

    def _current_flag(self, name: str) -> bool:
        if self._current_note_id is None:
            return False
        note = self._notes_by_id.get(self._current_note_id)
        if note is None:
            loaded = self._service.get(
                self._profile_id,
                self._current_note_id,
                include_deleted=True,
            )
            return bool(getattr(loaded, name, False)) if loaded is not None else False
        return bool(getattr(note, name))

    def _mark_dirty(self, *_arguments: object) -> None:
        if self._loading_note or self.view_selector.currentData() == "trash":
            return
        if (
            self._current_note_id is None
            and not self.editor.title()
            and not self.editor.body_html()
        ):
            return
        self._pending_create_feedback = False
        self._dirty = True
        self.save_label.setText("در حال ویرایش…")
        self._recovery_timer.start()
        if self._autosave_enabled:
            self._autosave_timer.start()

    def _start_recovery_write(self) -> None:
        if not self._dirty:
            return
        self._recovery_id += 1
        worker = NoteRecoveryWorker(
            self._recovery_id,
            self._service,
            self._profile_id,
            note_id=self._current_note_id,
            title=self.editor.title(),
            body_html=self.editor.body_html(),
            category_id=(
                self.category_selector.currentData()
                if isinstance(self.category_selector.currentData(), int)
                else None
            ),
            color=(
                self.color_selector.currentData()
                if isinstance(self.color_selector.currentData(), str)
                else None
            ),
            tags=self._current_tags(),
            is_favorite=self._current_flag("is_favorite"),
            is_pinned=self._current_flag("is_pinned"),
            is_archived=self._current_flag("is_archived"),
        )
        self._thread_pool.start(worker)

    def _start_autosave(self) -> None:
        if not self._dirty:
            return
        try:
            draft = self._current_draft()
        except NoteValidationError as exc:
            self.save_label.setText(persian_user_error(exc))
            return
        self._save_id += 1
        self.save_label.setText("در حال ذخیره…")
        worker = NoteSaveWorker(
            self._save_id,
            self._service,
            self._profile_id,
            draft,
            note_id=self._current_note_id,
            tags=self._current_tags(),
        )
        worker.signals.saved.connect(self._apply_saved)
        worker.signals.failed.connect(self._apply_save_failed)
        self._thread_pool.start(worker)

    def _save_now(self) -> None:
        self._autosave_timer.stop()
        self._recovery_timer.stop()
        if not self._dirty:
            return
        try:
            draft = self._current_draft()
            note = self._service.save_note(
                self._profile_id,
                draft,
                note_id=self._current_note_id,
                tags=self._current_tags(),
            )
        except (NoteValidationError, SQLAlchemyError, LookupError, ValueError) as exc:
            self._report_failure("ذخیره یادداشت", exc)
            return
        if note is None:
            self.save_label.setText("یادداشت برای ذخیره پیدا نشد.")
            return
        self._current_note_id = note.id
        self._dirty = False
        self.save_label.setText("ذخیره شد")

    def _apply_saved(self, request_id: int, payload: object) -> None:
        if request_id != self._save_id:
            return
        if not isinstance(payload, Note):
            self._apply_save_failed(request_id)
            return
        self._current_note_id = payload.id
        self._dirty = False
        self.save_label.setText("ذخیره شد")
        self.refresh()

    def _apply_save_failed(self, request_id: int) -> None:
        if request_id != self._save_id:
            return
        self.save_label.setText("ذخیره انجام نشد؛ نسخه بازیابی نگه داشته شد.")

    def _create_note(
        self,
        _checked: bool = False,
        *,
        body_html: str = "",
        title: str = "یادداشت جدید",
    ) -> None:
        if self._dirty:
            self._save_now()
        try:
            note = self._service.save_note(
                self._profile_id,
                NoteDraft(title=title, body_html=body_html),
            )
        except (NoteValidationError, SQLAlchemyError, LookupError, ValueError) as exc:
            self._report_failure("ایجاد یادداشت", exc)
            return
        if note is None:
            return
        self.view_selector.setCurrentIndex(self.view_selector.findData("active"))
        self._current_note_id = note.id
        self._pending_create_feedback = True
        self.refresh()
        self._load_note(note)
        self.editor.title_input.setFocus()
        self.editor.title_input.selectAll()
        set_status(self.save_label, "یادداشت جدید آماده نوشتن است.", "success")
        set_status(self.status_label, "یادداشت جدید ایجاد شد.", "success")
        self._flash_new_note()

    def _open_templates(self) -> None:
        dialog = NoteTemplatesDialog(
            self._service,
            self._profile_id,
            self,
            current_title=self.editor.title(),
            current_body_html=self.editor.body_html(),
        )
        if dialog.exec() and dialog.selected_template is not None:
            template = dialog.selected_template
            self._create_note(body_html=template.body_html, title=template.title)

    def _duplicate_note(self) -> None:
        if self._current_note_id is None:
            return
        if self._dirty:
            self._save_now()
        try:
            copy = self._service.duplicate(self._profile_id, self._current_note_id)
        except (SQLAlchemyError, LookupError, ValueError) as exc:
            self._report_failure("رونوشت یادداشت", exc)
            return
        if copy is None:
            return
        self._current_note_id = copy.id
        self.refresh()

    def _toggle_favorite(self) -> None:
        self._toggle_flag("favorite")

    def _toggle_pin(self) -> None:
        self._toggle_flag("pin")

    def _toggle_archive(self) -> None:
        self._toggle_flag("archive")

    def _toggle_flag(self, kind: str) -> None:
        if self._current_note_id is None:
            return
        if self._dirty:
            self._save_now()
        note = self._service.get(self._profile_id, self._current_note_id)
        if note is None:
            return
        try:
            if kind == "favorite":
                self._service.set_favorite(self._profile_id, note.id, not note.is_favorite)
            elif kind == "pin":
                self._service.set_pinned(self._profile_id, note.id, not note.is_pinned)
            else:
                self._service.set_archived(self._profile_id, note.id, not note.is_archived)
        except (SQLAlchemyError, LookupError, ValueError) as exc:
            self._report_failure("به‌روزرسانی یادداشت", exc)
            return
        self.refresh()

    def _confirm_action(self, title: str, text: str) -> bool:
        if not self._confirm_destructive:
            return True
        return ask_delete(self, title, text)

    def _trash_note(self) -> None:
        if self._current_note_id is None:
            return
        if not self._confirm_action(
            "حذف یادداشت",
            "این یادداشت حذف شود؟ مورد حذف‌شده به زباله‌دان می‌رود.",
        ):
            return
        try:
            self._service.soft_delete_many(self._profile_id, [self._current_note_id])
        except (SQLAlchemyError, LookupError, ValueError) as exc:
            self._report_failure("حذف یادداشت", exc)
            return
        self._current_note_id = None
        self.editor.set_content("", "")
        self.refresh()

    def _restore_note(self) -> None:
        if self._current_note_id is None:
            return
        try:
            self._service.restore(self._profile_id, self._current_note_id)
        except (SQLAlchemyError, LookupError, ValueError) as exc:
            self._report_failure("بازیابی یادداشت", exc)
            return
        self.view_selector.setCurrentIndex(self.view_selector.findData("active"))
        self.refresh()

    def _purge_note(self) -> None:
        if self._current_note_id is None:
            return
        if not self._confirm_action(
            "حذف دائم",
            "این یادداشت برای همیشه حذف شود؟ این کار قابل بازگشت نیست.",
        ):
            return
        try:
            self._service.permanently_delete(self._profile_id, self._current_note_id)
        except (SQLAlchemyError, LookupError, ValueError) as exc:
            self._report_failure("حذف دائم یادداشت", exc)
            return
        self._current_note_id = None
        self.editor.set_content("", "")
        self.refresh()

    def _add_category(self) -> None:
        name, accepted = ask_text(self, "دسته جدید", "نام دسته:")
        if not accepted:
            return
        try:
            self._service.create_category(self._profile_id, name)
        except (SQLAlchemyError, LookupError, ValueError) as exc:
            self._report_failure("ایجاد دسته", exc)
            return
        self._sync_categories()

    def _sync_categories(self) -> None:
        selected_filter = self.category_filter.currentData()
        selected_editor = self.category_selector.currentData()
        categories = self._service.list_categories(self._profile_id)
        self.category_filter.blockSignals(True)
        self.category_selector.blockSignals(True)
        self.category_filter.clear()
        self.category_selector.clear()
        self.category_filter.addItem("همه دسته‌ها", None)
        self.category_selector.addItem("بدون دسته", None)
        for category in categories:
            self.category_filter.addItem(category.name, category.id)
            self.category_selector.addItem(category.name, category.id)
        self._set_combo_data(self.category_filter, selected_filter)
        self._set_combo_data(self.category_selector, selected_editor)
        self.category_filter.blockSignals(False)
        self.category_selector.blockSignals(False)

    def _previous_page(self) -> None:
        self._offset = max(0, self._offset - _PAGE_SIZE)
        self.refresh()

    def _next_page(self) -> None:
        self._offset += _PAGE_SIZE
        self.refresh()

    def _offer_recovery(self) -> None:
        snapshot = self._service.get_recovery(self._profile_id)
        if snapshot is None:
            return
        if not ask_confirm(
            self,
            "بازیابی یادداشت",
            "یک ویرایش ذخیره‌نشده پیدا شد. بازیابی شود؟",
        ):
            self._service.clear_recovery(self._profile_id)
            return
        try:
            note = self._service.save_note(
                self._profile_id,
                NoteDraft(
                    title=snapshot.title,
                    body_html=snapshot.body_html,
                    category_id=snapshot.category_id,
                    color=snapshot.color,
                    is_favorite=snapshot.is_favorite,
                    is_pinned=snapshot.is_pinned,
                    is_archived=snapshot.is_archived,
                ),
                note_id=snapshot.note_id,
                tags=snapshot.tags,
            )
        except (NoteValidationError, SQLAlchemyError, LookupError, ValueError) as exc:
            self._report_failure("بازیابی ویرایش", exc)
            return
        if note is not None:
            self._current_note_id = note.id
            self.refresh()
            self._load_note(note)

    def _update_action_state(self) -> None:
        has_note = self._current_note_id is not None
        in_trash = self.view_selector.currentData() == "trash"
        self.duplicate_button.setEnabled(has_note and not in_trash)
        self.favorite_button.setEnabled(has_note and not in_trash)
        self.pin_button.setEnabled(has_note and not in_trash)
        self.archive_button.setEnabled(has_note and not in_trash)
        self.delete_button.setEnabled(has_note and not in_trash)
        self.restore_button.setEnabled(has_note and in_trash)
        self.purge_button.setEnabled(has_note and in_trash)
        self.refresh_action_icons()

    def _flash_new_note(self) -> None:
        self.new_button.setProperty("justCreated", True)
        self.editor.setProperty("fresh", True)
        self._repolish(self.new_button)
        self._repolish(self.editor)
        QTimer.singleShot(900, self._clear_new_note_flash)

    def _clear_new_note_flash(self) -> None:
        self.new_button.setProperty("justCreated", False)
        self.editor.setProperty("fresh", False)
        self._repolish(self.new_button)
        self._repolish(self.editor)

    @staticmethod
    def _repolish(widget: QWidget) -> None:
        style = widget.style()
        style.unpolish(widget)
        style.polish(widget)
        widget.update()

    def _report_failure(self, action: str, error: Exception) -> None:
        _logger.error("Note action failed during %s (%s).", action, type(error).__name__)
        set_status(self.status_label, "عملیات انجام نشد؛ اطلاعات یادداشت تغییر نکرد.", "error")
        self.save_label.setText("ذخیره انجام نشد")
