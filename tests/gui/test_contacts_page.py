"""Contact editor and asynchronous list GUI tests."""

from pathlib import Path

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QScrollArea,
    QTableWidgetItem,
)
from sqlalchemy import Engine

from kara.application.contacts.service import ContactService
from kara.domain.contacts import ContactDraft, CustomFieldDraft
from kara.infrastructure.database.engine import create_database_engine, create_session_factory
from kara.infrastructure.database.migrations import upgrade_database
from kara.infrastructure.database.repositories.profiles import ProfileRepository
from kara.presentation.contacts import page as contacts_page_module
from kara.presentation.contacts.details import ContactDetailsDialog
from kara.presentation.contacts.form import ContactFormDialog
from kara.presentation.contacts.page import ContactsPage
from kara.presentation.main_window import MainWindow


def _contact_service(tmp_path: Path) -> tuple[Engine, ContactService, str]:
    engine = create_database_engine(tmp_path / "contacts-gui.sqlite3")
    upgrade_database(engine)
    sessions = create_session_factory(engine)
    with sessions.begin() as session:
        profile = ProfileRepository.ensure_default_profile(session)
    return (engine, ContactService(sessions), profile.id)


def test_contact_form_rejects_invalid_name_then_returns_validated_draft(qtbot) -> None:
    dialog = ContactFormDialog([])
    qtbot.addWidget(dialog)
    save = dialog.button_box.button(QDialogButtonBox.StandardButton.Save)
    assert save is not None
    dialog.show()
    save.click()
    assert dialog.result() != QDialog.DialogCode.Accepted
    assert not dialog.error_label.isHidden()
    assert dialog.focusWidget() is dialog.first_name_input
    assert dialog._fields[0][0] == "نام *"
    assert dialog._fields[1][0] == "نام خانوادگی *"
    assert dialog._fields[2][0] == "شماره همراه *"
    assert all(("*" not in label for label, _field in dialog._fields[3:]))
    dialog.first_name_input.setText("سارا")
    dialog.last_name_input.setText("احمدی")
    dialog.mobile_input.setText("۰۹۱۲-۱۲۳-۴۵۶۷")
    assert dialog.more_visible is False
    assert dialog.more_panel.isHidden()
    dialog.show_more_fields()
    assert dialog.more_visible is True
    assert not dialog.more_panel.isHidden()
    dialog.tags_input.setPlainText("دفتر\nمشتری")
    dialog.add_custom_field_button.click()
    dialog.custom_fields_table.setItem(0, 0, QTableWidgetItem("room"))
    dialog.custom_fields_table.setItem(0, 1, QTableWidgetItem("اتاق"))
    dialog.custom_fields_table.setItem(0, 2, QTableWidgetItem("۴۲"))
    save.click()
    assert dialog.result() == QDialog.DialogCode.Accepted
    assert dialog.draft.full_name == "سارا احمدی"
    assert dialog.draft.mobile_number == "۰۹۱۲-۱۲۳-۴۵۶۷"
    assert dialog.draft.mobile_normalized == "09121234567"
    assert dialog.tags == ("دفتر", "مشتری")
    assert dialog.custom_fields[0].normalized_key == "room"


def test_main_window_wires_contact_page_to_active_profile(qtbot, tmp_path: Path) -> None:
    engine, service, profile_id = _contact_service(tmp_path)
    service.create(
        profile_id,
        ContactDraft(first_name="Roya", last_name="خانوادگی", mobile_number="09120000000"),
    )
    settings = QSettings(str(tmp_path / "contact-window.ini"), QSettings.Format.IniFormat)
    window = MainWindow(settings=settings, contact_service=service, active_profile_id=profile_id)
    qtbot.addWidget(window)
    try:
        qtbot.mouseClick(window.sidebar.button_for("contacts"), Qt.MouseButton.LeftButton)
        contacts_page = window.contacts_page
        assert contacts_page is not None
        qtbot.waitUntil(lambda: contacts_page.table.rowCount() == 1, timeout=3000)
        first_item = contacts_page.table.item(0, 0)
        assert first_item is not None
        assert first_item.text() == "Roya خانوادگی"
    finally:
        window.close()
        engine.dispose()


def test_contact_details_copy_phone_and_all_plain_text_data(qtbot, tmp_path: Path) -> None:
    engine, service, profile_id = _contact_service(tmp_path)
    try:
        contact = service.save_contact(
            profile_id,
            ContactDraft(
                first_name="سارا",
                last_name="احمدی",
                mobile_number="۰۹۱۲-۱۲۳-۴۵۶۷",
                landline_number="+1 202 555 0140",
                organization="KARA",
                address="تهران",
            ),
            tags=["مشتری"],
            custom_fields=[CustomFieldDraft("room", "اتاق", "۴۲")],
        )
        assert contact is not None
        dialog = ContactDetailsDialog(
            contact,
            category_name="مشتریان",
            tags=("مشتری",),
            custom_fields=service.list_custom_fields(profile_id, contact.id),
        )
        qtbot.addWidget(dialog)
        details = dialog.details_view.toPlainText()
        assert "نام: سارا احمدی" in details
        assert "دسته\u200cبندی: مشتریان" in details
        assert "اتاق: ۴۲" in details
        assert dialog.copy_mobile_button.isEnabled()
        assert dialog.copy_landline_button.isEnabled()
        dialog.copy_mobile_button.click()
        assert QGuiApplication.clipboard().text() == "۰۹۱۲-۱۲۳-۴۵۶۷"
        dialog.copy_landline_button.click()
        assert QGuiApplication.clipboard().text() == "+1 202 555 0140"
        dialog.copy_details_button.click()
        assert "نشانی: تهران" in QGuiApplication.clipboard().text()
        assert "اتاق: ۴۲" in QGuiApplication.clipboard().text()
    finally:
        engine.dispose()


def test_contact_page_opens_details_and_records_recent_view(
    qtbot, tmp_path: Path, monkeypatch
) -> None:
    engine, service, profile_id = _contact_service(tmp_path)
    category = service.create_category(profile_id, "مشتریان")
    contact = service.save_contact(
        profile_id,
        ContactDraft(
            first_name="سارا",
            category_id=category.id,
            last_name="خانوادگی",
            mobile_number="09120000000",
        ),
        tags=["مهم"],
    )
    assert contact is not None
    page = ContactsPage(service, profile_id)
    qtbot.addWidget(page)
    page.show()
    shown: dict[str, object] = {}

    class DetailsDialogStub:
        def __init__(self, selected_contact, **kwargs) -> None:
            shown["contact_id"] = selected_contact.id
            shown["category_name"] = kwargs["category_name"]
            shown["tags"] = kwargs["tags"]

        def exec(self) -> int:
            shown["opened"] = True
            return 0

    monkeypatch.setattr(contacts_page_module, "ContactDetailsDialog", DetailsDialogStub)
    try:
        qtbot.waitUntil(lambda: page.table.rowCount() == 1, timeout=3000)
        page.table.setCurrentCell(0, 0)
        assert page.view_button.isEnabled()
        page.view_button.click()
        assert shown == {
            "contact_id": contact.id,
            "category_name": "مشتریان",
            "tags": ("مهم",),
            "opened": True,
        }
        assert [item.id for item in service.recent_contacts(profile_id)] == [contact.id]
    finally:
        page.shutdown()
        engine.dispose()


def test_contact_page_debounces_search_and_changes_favorite(qtbot, tmp_path: Path) -> None:
    engine, service, profile_id = _contact_service(tmp_path)
    category = service.create_category(profile_id, "Clients")
    service.create(
        profile_id,
        ContactDraft(first_name="Alpha", last_name="خانوادگی", mobile_number="09120000000"),
    )
    service.create(
        profile_id,
        ContactDraft(
            first_name="Beta",
            category_id=category.id,
            last_name="خانوادگی",
            mobile_number="09120000000",
        ),
    )
    page = ContactsPage(service, profile_id)
    qtbot.addWidget(page)
    page.show()
    try:
        page.refresh()
        qtbot.waitUntil(lambda: page.table.rowCount() == 2, timeout=3000)
        page.search_input.setText("Beta")
        qtbot.waitUntil(lambda: page.table.rowCount() == 1, timeout=3000)
        search_result = page.table.item(0, 0)
        assert search_result is not None
        assert search_result.text() == "Beta خانوادگی"
        assert page.layoutDirection() is Qt.LayoutDirection.RightToLeft
        page.search_input.clear()
        qtbot.waitUntil(lambda: page.table.rowCount() == 2, timeout=3000)
        page.category_filter.setCurrentIndex(page.category_filter.findData(category.id))

        def category_result_visible() -> bool:
            item = page.table.item(0, 0)
            return (
                page.table.rowCount() == 1 and item is not None and item.text() == "Beta خانوادگی"
            )

        qtbot.waitUntil(category_result_visible, timeout=3000)
        assert page.edit_category_button.isEnabled()
        page.table.setCurrentCell(0, 0)
        assert page.favorite_button.isEnabled()
        qtbot.mouseClick(page.favorite_button, Qt.MouseButton.LeftButton)
        assert service.count(profile_id, favorites_only=True) == 1
        assert page.delete_button.text() == "حذف"
        assert not page.delete_button.icon().isNull()
        for button in (
            page.add_button,
            page.import_button,
            page.export_button,
            page.view_button,
            page.edit_button,
            page.favorite_button,
            page.delete_button,
            page.add_category_button,
            page.edit_category_button,
            page.delete_category_button,
            page.previous_button,
            page.next_button,
        ):
            assert not button.icon().isNull()
        page.resize(640, 520)
        assert page.search_input.isVisible()
        assert page.add_button.isVisible()
        scroll = page.findChild(QScrollArea, "ContactsPageScroll")
        assert scroll is not None
    finally:
        page.shutdown()
        engine.dispose()


def test_new_contact_dialog_stays_above_the_taskbar(qtbot) -> None:
    dialog = ContactFormDialog([])
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    screen = dialog.screen()
    assert screen is not None
    available = screen.availableGeometry()
    frame = dialog.frameGeometry()
    assert frame.top() >= available.top()
    assert frame.bottom() <= available.bottom()
    save = dialog.button_box.button(QDialogButtonBox.StandardButton.Save)
    cancel = dialog.button_box.button(QDialogButtonBox.StandardButton.Cancel)
    assert save is not None and cancel is not None
    assert save.isVisible()
    assert cancel.isVisible()
    save_bottom = save.mapToGlobal(save.rect().bottomLeft()).y()
    assert save_bottom <= available.bottom()
    dialog.show_more_fields()
    QApplication.processEvents()
    expanded = dialog.frameGeometry()
    assert expanded.bottom() <= available.bottom()
    assert save.mapToGlobal(save.rect().bottomLeft()).y() <= available.bottom()


def test_contact_form_keeps_extra_fields_collapsed_until_see_more(qtbot) -> None:
    dialog = ContactFormDialog([])
    qtbot.addWidget(dialog)
    dialog.show()
    assert dialog.more_button.text() == "مشاهده بیشتر"
    assert dialog.more_panel.isHidden()
    assert dialog.first_name_input.isVisible()
    assert dialog.email_input.isVisible()
    assert dialog.tags_input.isVisible() is False
    qtbot.mouseClick(dialog.more_button, Qt.MouseButton.LeftButton)
    assert dialog.more_visible is True
    assert dialog.more_button.text() == "بستن جزئیات بیشتر"
    assert dialog.tags_input.isVisible()
    assert dialog.address_input.isVisible()
    assert not dialog.add_custom_field_button.icon().isNull()
    qtbot.mouseClick(dialog.more_button, Qt.MouseButton.LeftButton)
    assert dialog.more_visible is False
    assert dialog.more_panel.isHidden()


def test_contact_form_expands_extra_fields_when_editing(qtbot, tmp_path: Path) -> None:
    engine, service, profile_id = _contact_service(tmp_path)
    try:
        contact = service.save_contact(
            profile_id,
            ContactDraft(
                first_name="سارا", last_name="احمدی", mobile_number="09121234567", address="تهران"
            ),
            tags=["مشتری"],
        )
        assert contact is not None
        dialog = ContactFormDialog([], contact, tags=("مشتری",))
        qtbot.addWidget(dialog)
        assert dialog.more_visible is True
        assert not dialog.more_panel.isHidden()
        assert dialog.address_input.toPlainText() == "تهران"
    finally:
        engine.dispose()
