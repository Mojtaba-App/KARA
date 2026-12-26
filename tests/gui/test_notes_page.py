"""Notes page editor, autosave, views, and resource-safety GUI tests."""

from pathlib import Path

from PySide6.QtCore import QSettings, Qt

from kara.application.notes.service import NoteService
from kara.domain.notes import NoteDraft
from kara.infrastructure.database.engine import (
    create_database_engine,
    create_session_factory,
)
from kara.infrastructure.database.migrations import upgrade_database
from kara.infrastructure.database.repositories.profiles import ProfileRepository
from kara.presentation.design_system import DARK_TOKENS, LIGHT_TOKENS
from kara.presentation.main_window import MainWindow
from kara.presentation.notes.colors import neutralize_default_text_colors
from kara.presentation.notes.editor import NoteEditorWidget, SafeNoteTextEdit
from kara.presentation.notes.page import NotesPage
from kara.presentation.notes.templates_dialog import NoteTemplatesDialog


def _note_service(tmp_path: Path) -> tuple[object, NoteService, str]:
    engine = create_database_engine(tmp_path / "notes-gui.sqlite3")
    upgrade_database(engine)
    sessions = create_session_factory(engine)
    with sessions.begin() as session:
        profile = ProfileRepository.ensure_default_profile(session)
    service = NoteService(sessions)
    service.ensure_builtin_templates()
    return engine, service, profile.id


def test_note_text_colors_follow_the_theme_and_keep_user_colors(qtbot) -> None:
    editor = NoteEditorWidget()
    qtbot.addWidget(editor)
    editor.set_content(
        "عنوان",
        '<p><span style="color: #000000;">متن پیش‌فرض</span>'
        '<span style="color: #112233;">رنگ کاربر</span></p>',
    )
    editor.apply_theme_colors(text=DARK_TOKENS.text, surface=DARK_TOKENS.surface)

    default_color = None
    user_color = None
    block = editor.body_edit.document().begin()
    while block.isValid():
        iterator = block.begin()
        while not iterator.atEnd():
            fragment = iterator.fragment()
            if fragment.isValid() and "متن پیش‌فرض" in fragment.text():
                default_color = fragment.charFormat().foreground().color().name().upper()
            if fragment.isValid() and "رنگ کاربر" in fragment.text():
                user_color = fragment.charFormat().foreground().color().name().upper()
            iterator += 1
        block = block.next()

    assert default_color == DARK_TOKENS.text.upper()
    assert user_color == "#112233"
    stored = neutralize_default_text_colors(
        '<span style="color: #000000;">متن</span><span style="color: #112233;">رنگ</span>'
    )
    assert "color: #000000" not in stored.casefold()
    assert "#112233" in stored
    editor.apply_theme_colors(text=LIGHT_TOKENS.text, surface=LIGHT_TOKENS.surface)
    remapped = None
    block = editor.body_edit.document().begin()
    while block.isValid():
        iterator = block.begin()
        while not iterator.atEnd():
            fragment = iterator.fragment()
            if fragment.isValid() and "متن پیش‌فرض" in fragment.text():
                remapped = fragment.charFormat().foreground().color().name().upper()
            iterator += 1
        block = block.next()
    assert remapped == LIGHT_TOKENS.text.upper()


def test_safe_editor_does_not_load_remote_resources(qtbot) -> None:
    editor = SafeNoteTextEdit()
    qtbot.addWidget(editor)

    assert editor.loadResource(1, "https://example.test/image.png") is None
    editor.setHtml('<p>متن</p><img src="https://example.test/image.png" />')
    assert "متن" in editor.toPlainText()


def test_notes_page_creates_autosaves_and_switches_card_view(qtbot, tmp_path: Path) -> None:
    engine, service, profile_id = _note_service(tmp_path)
    page = NotesPage(service, profile_id)
    qtbot.addWidget(page)
    page.show()
    try:
        page.new_button.click()
        qtbot.waitUntil(lambda: page.note_list.count() == 1, timeout=3000)
        assert page.delete_button.text() == "حذف"
        assert not page.new_button.icon().isNull()
        assert "آماده نوشتن" in page.save_label.text()
        assert page.editor.title_input.text() == "یادداشت جدید"
        assert (
            page.editor.title_input.height() >= page.editor.title_input.fontMetrics().height() + 12
        )
        page.editor.title_input.setText("یادداشت آزمایشی")
        page.editor.body_edit.setPlainText("متن ذخیره‌شونده")
        qtbot.waitUntil(lambda: service.count(profile_id) == 1, timeout=4000)
        qtbot.waitUntil(
            lambda: any(note.title == "یادداشت آزمایشی" for note in service.list_notes(profile_id)),
            timeout=4000,
        )
        stored = service.list_notes(profile_id)[0]
        assert "متن ذخیره‌شونده" in stored.body_plain

        page.layout_selector.setCurrentIndex(page.layout_selector.findData("card"))
        qtbot.waitUntil(lambda: page.note_list.count() == 1, timeout=3000)
        assert page.layoutDirection() is Qt.LayoutDirection.RightToLeft
        assert not page.delete_button.icon().isNull()
        assert not page.editor.bold_button.icon().isNull()
        page.resize(640, 520)
        assert page.search_input.isVisible()
        assert page.new_button.isVisible()
    finally:
        page.shutdown()
        engine.dispose()


def test_notes_search_miss_uses_a_distinct_empty_message(qtbot, tmp_path: Path) -> None:
    engine, service, profile_id = _note_service(tmp_path)
    page = NotesPage(service, profile_id)
    qtbot.addWidget(page)
    page.show()
    try:
        qtbot.waitUntil(lambda: page.empty_label.isVisible(), timeout=3000)
        assert page.empty_label.text() == "هنوز یادداشتی در این نما نیست."
        page.search_input.setText("عبارت ناموجود")
        qtbot.waitUntil(
            lambda: page.empty_label.text() == "نتیجه‌ای برای این جست‌وجو یافت نشد.",
            timeout=3000,
        )
    finally:
        page.shutdown()
        engine.dispose()


def test_templates_dialog_lists_builtins_and_creates_from_meeting_template(
    qtbot, tmp_path: Path
) -> None:
    engine, service, profile_id = _note_service(tmp_path)
    dialog = NoteTemplatesDialog(service, profile_id)
    qtbot.addWidget(dialog)
    try:
        assert dialog.list_widget.count() >= 4
        meeting_row = next(
            index
            for index in range(dialog.list_widget.count())
            if (item := dialog.list_widget.item(index)) is not None and "صورتجلسه" in item.text()
        )
        dialog.list_widget.setCurrentRow(meeting_row)
        dialog.use_button.click()
        assert dialog.selected_template is not None
        assert dialog.selected_template.kind == "meeting"
        page = NotesPage(service, profile_id)
        qtbot.addWidget(page)
        page._create_note(
            body_html=dialog.selected_template.body_html,
            title=dialog.selected_template.title,
        )
        qtbot.waitUntil(lambda: page.note_list.count() == 1, timeout=3000)
        stored = service.list_notes(profile_id)[0]
        assert stored.title == "صورتجلسه"
        page.shutdown()
    finally:
        engine.dispose()


def test_main_window_wires_notes_page_and_dashboard_count(qtbot, tmp_path: Path) -> None:
    engine, service, profile_id = _note_service(tmp_path)
    service.create(profile_id, NoteDraft(title="آماده"))
    settings = QSettings(str(tmp_path / "notes-window.ini"), QSettings.Format.IniFormat)
    window = MainWindow(
        settings=settings,
        active_profile_id=profile_id,
        note_service=service,
    )
    qtbot.addWidget(window)
    try:
        assert window.dashboard_page.statistics_widget.notes_value.text() in {"1", "۱"}
        qtbot.mouseClick(window.sidebar.button_for("notes"), Qt.MouseButton.LeftButton)
        notes_page = window.notes_page
        assert notes_page is not None
        qtbot.waitUntil(lambda: notes_page.note_list.count() == 1, timeout=3000)
        item = notes_page.note_list.item(0)
        assert item is not None
        assert "آماده" in item.text()
    finally:
        window.close()
        engine.dispose()
