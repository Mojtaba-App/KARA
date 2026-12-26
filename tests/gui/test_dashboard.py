"""Dashboard widget, layout persistence, and quick-action GUI tests."""

from datetime import UTC, datetime
from pathlib import Path

from PySide6.QtCore import QSettings, Qt

from kara.application.contacts.service import ContactService
from kara.application.notes.service import NoteService
from kara.application.reminders.service import ReminderService
from kara.domain.contacts import ContactDraft
from kara.domain.notes import NoteDraft
from kara.domain.reminders import LocalDueInput, RecurrenceRule, ReminderDraft
from kara.infrastructure.database.engine import create_database_engine, create_session_factory
from kara.infrastructure.database.migrations import upgrade_database
from kara.infrastructure.database.repositories.profiles import ProfileRepository
from kara.presentation.dashboard.layout import DashboardLayout
from kara.presentation.dashboard.page import DashboardPage
from kara.presentation.main_window import MainWindow


def _settings(tmp_path: Path) -> QSettings:
    return QSettings(str(tmp_path / "dashboard-window.ini"), QSettings.Format.IniFormat)


def test_dashboard_renders_live_clock_statistics_and_quick_actions(qtbot, tmp_path: Path) -> None:
    window = MainWindow(settings=_settings(tmp_path))
    qtbot.addWidget(window)
    page = window.dashboard_page
    assert isinstance(page, DashboardPage)
    assert page.clock_widget.time_label.text()
    assert page.clock_widget.persian_date_label.text()
    assert page.clock_widget.gregorian_date_label.text()
    assert page.statistics_widget is not None
    assert page.search_widget.search_input.placeholderText()
    assert page.favorites_widget.open_button.text() == "مشاهده همه"
    assert page.quick_actions_widget.contacts_button.text() == "رفتن به مخاطبین"
    assert window.font_selection.family == "Vazirmatn"
    assert window.font_selection.source == "bundled"
    window.show()
    qtbot.waitExposed(window)
    assert page.subtitle_label.wordWrap() is False
    needed = page.subtitle_label.fontMetrics().horizontalAdvance(page.subtitle_label.text())
    assert page.subtitle_label.width() >= needed
    assert page.subtitle_label.height() <= page.subtitle_label.fontMetrics().height() + 10


def test_dashboard_layout_order_and_visibility_persist_across_windows(
    qtbot, tmp_path: Path
) -> None:
    settings = _settings(tmp_path)
    first_window = MainWindow(settings=settings)
    qtbot.addWidget(first_window)
    custom_layout = DashboardLayout(
        order=("statistics", "quick_actions", "clock"), visible=("statistics", "quick_actions")
    )
    first_window.dashboard_page.set_dashboard_layout(custom_layout)
    assert first_window.dashboard_page.clock_widget.isHidden()
    assert (
        first_window.dashboard_page.widgets_layout.itemAt(0).widget()
        is first_window.dashboard_page.statistics_widget
    )
    assert first_window.dashboard_page.dashboard_layout == custom_layout
    second_window = MainWindow(settings=settings)
    qtbot.addWidget(second_window)
    assert second_window.dashboard_page.dashboard_layout == custom_layout
    assert second_window.dashboard_page.clock_widget.isHidden()


def test_quick_action_navigates_to_the_requested_section(qtbot, tmp_path: Path) -> None:
    window = MainWindow(settings=_settings(tmp_path))
    qtbot.addWidget(window)
    qtbot.mouseClick(
        window.dashboard_page.quick_actions_widget.notes_button, Qt.MouseButton.LeftButton
    )
    assert window.current_section == "notes"
    assert window.section_title.text() == "یادداشت\u200cها"


def test_dashboard_lists_search_and_item_activation(qtbot, tmp_path: Path) -> None:
    engine = create_database_engine(tmp_path / "dashboard-gui.sqlite3")
    upgrade_database(engine)
    sessions = create_session_factory(engine)
    with sessions.begin() as session:
        profile = ProfileRepository.ensure_default_profile(session)
    contacts = ContactService(sessions)
    notes = NoteService(sessions)
    notes.ensure_builtin_templates()
    reminders = ReminderService(sessions)
    favorite = contacts.create(
        profile.id, ContactDraft(first_name="سارا", last_name="احمدی", mobile_number="09121234567")
    )
    contacts.set_favorite(profile.id, favorite.id, True)
    contacts.record_view(profile.id, favorite.id)
    notes.create(
        profile.id, NoteDraft(title="یادداشت سنجاق", body_html="<p>متن</p>", is_pinned=True)
    )
    local = datetime.now(UTC)
    reminders.save_reminder(
        profile.id,
        ReminderDraft(
            title="جلسه داشبورد",
            description="",
            due=LocalDueInput(
                "gregorian", local.year, local.month, local.day, local.hour, local.minute, "UTC"
            ),
            recurrence=RecurrenceRule(),
            notify_enabled=False,
        ),
    )
    settings = _settings(tmp_path)
    window = MainWindow(
        settings=settings,
        contact_service=contacts,
        note_service=notes,
        reminder_service=reminders,
        active_profile_id=profile.id,
    )
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)
    try:
        page = window.dashboard_page
        page.refresh_statistics()
        assert page.favorites_widget.list_widget.count() == 1
        assert "سارا احمدی" in page.favorites_widget.list_widget.item(0).text()
        assert page.recent_widget.list_widget.count() == 1
        assert page.pinned_notes_widget.list_widget.count() == 1
        assert page.reminders_widget.list_widget.count() == 1
        assert page.statistics_widget.contacts_value.text() in {"1", "۱"}
        page.search_widget.search_input.setText("سارا")
        qtbot.waitUntil(
            lambda: page.search_widget.results_list.isVisible()
            and page.search_widget.results_list.count() >= 1,
            timeout=2000,
        )
        page.search_widget.results_list.itemActivated.emit(page.search_widget.results_list.item(0))
        qtbot.waitUntil(lambda: window.current_section == "contacts", timeout=2000)
        contacts_page = window.contacts_page
        assert contacts_page is not None
        qtbot.waitUntil(lambda: contacts_page.table.currentRow() >= 0, timeout=3000)
        selected = contacts_page.table.item(contacts_page.table.currentRow(), 0)
        assert selected is not None
        assert selected.text() == "سارا احمدی"
    finally:
        window.close()
        engine.dispose()
