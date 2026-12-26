"""Contact transfer dialogs: safe preview, duplicate choices, and export UI."""

from pathlib import Path
from threading import Event

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QComboBox, QDialog
from sqlalchemy import Engine

from kara.application.contacts.import_export import (
    ContactExportService,
    ContactImportService,
    DuplicateChoice,
    DuplicatePolicy,
)
from kara.application.contacts.service import ContactService
from kara.domain.contacts import ContactDraft
from kara.infrastructure.database.engine import create_database_engine, create_session_factory
from kara.infrastructure.database.migrations import upgrade_database
from kara.infrastructure.database.repositories.profiles import ProfileRepository
from kara.infrastructure.import_export.contacts import read_contact_table
from kara.presentation.contacts import import_dialog as import_dialog_module
from kara.presentation.contacts.export_dialog import ContactExportDialog
from kara.presentation.contacts.import_dialog import ContactImportDialog
from kara.presentation.main_window import MainWindow
from kara.presentation.window_fit import available_screen_rect


def _services_for(
    tmp_path: Path,
) -> tuple[Engine, ContactService, ContactImportService, ContactExportService, str]:
    engine = create_database_engine(tmp_path / "contact-transfer-gui.sqlite3")
    upgrade_database(engine)
    sessions = create_session_factory(engine)
    with sessions.begin() as session:
        profile = ProfileRepository.ensure_default_profile(session)
    return (
        engine,
        ContactService(sessions),
        ContactImportService(sessions),
        ContactExportService(sessions),
        profile.id,
    )


def test_main_window_wires_contact_transfer_services(qtbot, tmp_path: Path) -> None:
    engine, contacts, importer, exporter, profile_id = _services_for(tmp_path)
    settings = QSettings(str(tmp_path / "window.ini"), QSettings.Format.IniFormat)
    window = MainWindow(
        settings=settings,
        contact_service=contacts,
        active_profile_id=profile_id,
        contact_import_service=importer,
        contact_export_service=exporter,
    )
    qtbot.addWidget(window)
    try:
        page = window.contacts_page
        assert page is not None
        assert page.import_button.isEnabled()
        assert page.export_button.isEnabled()
    finally:
        window.close()
        engine.dispose()


def test_import_dialog_previews_maps_reviews_duplicates_and_commits(
    qtbot, tmp_path: Path, monkeypatch
) -> None:
    engine, contacts, importer, _exporter, profile_id = _services_for(tmp_path)
    source = tmp_path / "import.csv"
    source.write_text(
        "name,last name,mobile,email\n"
        "Sara,Karimi,09121111111,sara@example.test\n"
        "Neda,Ahmadi,09122222222,neda@example.test\n",
        encoding="utf-8",
        newline="",
    )
    contacts.create(
        profile_id,
        ContactDraft(
            first_name="Old Sara",
            email="sara@example.test",
            last_name="خانوادگی",
            mobile_number="09120000000",
        ),
    )
    monkeypatch.setattr(import_dialog_module, "show_success", lambda *_args, **_kwargs: None)
    dialog = ContactImportDialog(importer, profile_id)
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.set_source_file(source)
    try:
        assert not dialog.browse_button.icon().isNull()
        assert not dialog.import_button.icon().isNull()
        assert dialog.import_button.isVisible()
        assert dialog.cancel_button.isVisible()
        dialog.preview_button.click()
        qtbot.waitUntil(lambda: dialog._preview is not None, timeout=3000)
        assert dialog.preview_table.rowCount() == 2
        assert dialog.mapping_table.rowCount() == 4
        dialog.analyze_button.click()
        qtbot.waitUntil(lambda: dialog._analysis is not None, timeout=3000)
        analysis = dialog._analysis
        assert analysis is not None
        assert len(analysis.duplicates) == 1
        dialog.policy_selector.setCurrentIndex(
            dialog.policy_selector.findData(DuplicatePolicy.ASK_EACH)
        )
        decision = dialog.duplicate_table.cellWidget(0, 2)
        assert isinstance(decision, QComboBox)
        decision.setCurrentIndex(decision.findData(DuplicateChoice.UPDATE))
        dialog.import_button.click()
        qtbot.waitUntil(lambda: dialog.report is not None, timeout=3000)
        assert dialog.report is not None
        assert dialog.report.updated == 1
        assert dialog.report.created == 1
        assert contacts.count(profile_id) == 2
        assert dialog.result() == QDialog.DialogCode.Accepted
    finally:
        dialog.close()
        engine.dispose()


def test_import_and_export_dialogs_stay_above_the_taskbar(qtbot, tmp_path: Path) -> None:
    engine, _contacts, importer, exporter, profile_id = _services_for(tmp_path)
    import_dialog = ContactImportDialog(importer, profile_id)
    export_dialog = ContactExportDialog(exporter, profile_id, ())
    qtbot.addWidget(import_dialog)
    qtbot.addWidget(export_dialog)
    try:
        import_dialog.show()
        export_dialog.show()
        qtbot.waitExposed(import_dialog)
        qtbot.waitExposed(export_dialog)
        for dialog, action in (
            (import_dialog, import_dialog.import_button),
            (export_dialog, export_dialog.export_button),
        ):
            available = available_screen_rect(dialog)
            frame = dialog.frameGeometry()
            assert frame.top() >= available.top()
            assert frame.bottom() <= available.bottom()
            assert action.isVisible()
            assert action.mapToGlobal(action.rect().bottomLeft()).y() <= available.bottom()
    finally:
        import_dialog.close()
        export_dialog.close()
        engine.dispose()


def test_import_dialog_cancel_reenables_close_after_worker_rolls_back(
    qtbot, tmp_path: Path
) -> None:
    engine, contacts, importer, _exporter, profile_id = _services_for(tmp_path)
    source = tmp_path / "cancel.csv"
    source.write_text("name,last name,mobile\nNew Contact,Family,09123333333\n", encoding="utf-8")
    started = Event()
    release = Event()

    class DelayedImportService:
        def find_duplicates(self, *args, **kwargs):
            return importer.find_duplicates(*args, **kwargs)

        def import_contacts(self, *args, **kwargs):
            started.set()
            release.wait(timeout=3)
            return importer.import_contacts(*args, **kwargs)

    dialog = ContactImportDialog(DelayedImportService(), profile_id)
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.set_source_file(source)
    try:
        dialog.preview_button.click()
        qtbot.waitUntil(lambda: dialog._preview is not None, timeout=3000)
        dialog.analyze_button.click()
        qtbot.waitUntil(lambda: dialog._analysis is not None, timeout=3000)
        dialog.policy_selector.setCurrentIndex(
            dialog.policy_selector.findData(DuplicatePolicy.IMPORT_ALL)
        )
        dialog.import_button.click()
        qtbot.waitUntil(started.is_set, timeout=3000)
        dialog.cancel_button.click()
        assert not dialog.cancel_button.isEnabled()
        release.set()
        qtbot.waitUntil(lambda: dialog._work_kind is None, timeout=3000)
        assert dialog.cancel_button.isEnabled()
        assert contacts.count(profile_id) == 0
    finally:
        release.set()
        dialog.close()
        engine.dispose()


def test_import_dialog_honors_explicit_headerless_first_row(qtbot, tmp_path: Path) -> None:
    engine, _contacts, importer, _exporter, profile_id = _services_for(tmp_path)
    source = tmp_path / "headerless.txt"
    source.write_text("Neda|Karimi|09121111111\n", encoding="utf-8")
    dialog = ContactImportDialog(importer, profile_id)
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.set_source_file(source)
    dialog.header_checkbox.setChecked(False)
    try:
        dialog.preview_button.click()
        qtbot.waitUntil(lambda: dialog._preview is not None, timeout=3000)
        preview = dialog._preview
        assert preview is not None
        assert preview.has_header is False
        first_cell = dialog.preview_table.item(0, 0)
        assert first_cell is not None
        assert first_cell.text() == "Neda"
    finally:
        dialog.close()
        engine.dispose()


def test_export_dialog_confirms_overwrite_and_exports_selected_columns(
    qtbot, tmp_path: Path, monkeypatch
) -> None:
    engine, contacts, _importer, exporter, profile_id = _services_for(tmp_path)
    selected = contacts.create(
        profile_id,
        ContactDraft(first_name="سارا", mobile_number="۰۹۱۲۱۲۳۴۵۶۷", last_name="خانوادگی"),
    )
    contacts.create(
        profile_id,
        ContactDraft(first_name="دیگری", last_name="خانوادگی", mobile_number="09120000000"),
    )
    destination = tmp_path / "selected.csv"
    destination.write_text("previous data", encoding="utf-8")
    answers = iter((False, True))
    monkeypatch.setattr(
        "kara.presentation.contacts.export_dialog.ask_confirm",
        lambda *_args, **_kwargs: next(answers),
    )
    dialog = ContactExportDialog(exporter, profile_id, (), (selected.id,))
    qtbot.addWidget(dialog)
    dialog.show()
    assert not dialog.browse_button.icon().isNull()
    assert not dialog.export_button.icon().isNull()
    assert dialog.export_button.isVisible()
    assert dialog.cancel_button.isVisible()
    dialog.resize(480, 420)
    assert dialog.field_checks["first_name"].isVisible()
    dialog.scope_selector.setCurrentIndex(dialog.scope_selector.findData("selected"))
    dialog.select_all_checkbox.setChecked(False)
    dialog.field_checks["first_name"].setChecked(True)
    dialog.field_checks["mobile_number"].setChecked(True)
    dialog.destination_input.setText(str(destination))
    try:
        dialog.export_button.click()
        assert destination.read_text(encoding="utf-8") == "previous data"
        assert dialog.report is None
        dialog.export_button.click()
        qtbot.waitUntil(lambda: dialog.report is not None, timeout=3000)
        preview = read_contact_table(destination)
        assert preview.columns == ("نام", "شماره همراه")
        assert preview.rows == (("سارا", "۰۹۱۲۱۲۳۴۵۶۷"),)
        assert dialog.report is not None and dialog.report.rows_written == 1
    finally:
        dialog.close()
        engine.dispose()


def test_export_dialog_can_choose_a_single_category(qtbot, tmp_path: Path) -> None:
    engine, contacts, _importer, exporter, profile_id = _services_for(tmp_path)
    category = contacts.create_category(profile_id, "مشتریان")
    contacts.create(
        profile_id,
        ContactDraft(
            first_name="Client",
            category_id=category.id,
            last_name="خانوادگی",
            mobile_number="09120000000",
        ),
    )
    contacts.create(
        profile_id,
        ContactDraft(first_name="Internal", last_name="خانوادگی", mobile_number="09120000000"),
    )
    destination = tmp_path / "category.csv"
    dialog = ContactExportDialog(exporter, profile_id, ((category.id, category.name),))
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.scope_selector.setCurrentIndex(dialog.scope_selector.findData("category"))
    dialog.select_all_checkbox.setChecked(False)
    dialog.field_checks["full_name"].setChecked(True)
    dialog.destination_input.setText(str(destination))
    try:
        assert dialog.category_selector.isEnabled()
        assert dialog.category_selector.currentData() == category.id
        dialog.export_button.click()
        qtbot.waitUntil(lambda: dialog.report is not None, timeout=3000)
        assert read_contact_table(destination).rows == (("Client خانوادگی",),)
    finally:
        dialog.close()
        engine.dispose()


def test_export_dialog_cancel_reenables_controls_and_preserves_destination(
    qtbot, tmp_path: Path, monkeypatch
) -> None:
    engine, _contacts, _importer, exporter, profile_id = _services_for(tmp_path)
    destination = tmp_path / "cancelled.csv"
    destination.write_text("previous data", encoding="utf-8")
    started = Event()
    release = Event()

    class DelayedExportService:
        def export_contacts(self, *args, **kwargs):
            started.set()
            release.wait(timeout=3)
            return exporter.export_contacts(*args, **kwargs)

    monkeypatch.setattr(
        "kara.presentation.contacts.export_dialog.ask_confirm", lambda *_args, **_kwargs: True
    )
    dialog = ContactExportDialog(DelayedExportService(), profile_id, ())
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.select_all_checkbox.setChecked(False)
    dialog.field_checks["first_name"].setChecked(True)
    dialog.destination_input.setText(str(destination))
    try:
        dialog.export_button.click()
        qtbot.waitUntil(started.is_set, timeout=3000)
        dialog.cancel_button.click()
        assert not dialog.cancel_button.isEnabled()
        release.set()
        qtbot.waitUntil(lambda: dialog._worker is None, timeout=3000)
        assert dialog.cancel_button.isEnabled()
        assert destination.read_text(encoding="utf-8") == "previous data"
        assert dialog.report is None
    finally:
        release.set()
        dialog.close()
        engine.dispose()


def test_export_dialog_can_export_current_category_filter(qtbot, tmp_path: Path) -> None:
    engine, contacts, _importer, exporter, profile_id = _services_for(tmp_path)
    category = contacts.create_category(profile_id, "مشتریان")
    contacts.create(
        profile_id,
        ContactDraft(
            first_name="Sara",
            category_id=category.id,
            last_name="خانوادگی",
            mobile_number="09120000000",
        ),
    )
    contacts.create(
        profile_id,
        ContactDraft(first_name="Other", last_name="خانوادگی", mobile_number="09120000000"),
    )
    destination = tmp_path / "filtered.csv"
    dialog = ContactExportDialog(
        exporter,
        profile_id,
        ((category.id, category.name),),
        query="Sara",
        current_category_id=category.id,
    )
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.scope_selector.setCurrentIndex(dialog.scope_selector.findData("filtered"))
    dialog.select_all_checkbox.setChecked(False)
    dialog.field_checks["full_name"].setChecked(True)
    dialog.destination_input.setText(str(destination))
    try:
        dialog.export_button.click()
        qtbot.waitUntil(lambda: dialog.report is not None, timeout=3000)
        preview = read_contact_table(destination)
        assert preview.rows == (("Sara خانوادگی",),)
        assert dialog.report is not None and dialog.report.rows_written == 1
    finally:
        dialog.close()
        engine.dispose()
