"""Main-window layout, navigation, and theme-persistence tests."""

from pathlib import Path

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QApplication, QLabel, QLineEdit, QWidget

from kara.infrastructure.platform.tray import TrayAdapter
from kara.presentation.contacts.form import ContactFormDialog
from kara.presentation.design_system import ThemeMode
from kara.presentation.main_window import MainWindow


def _settings(tmp_path: Path) -> QSettings:
    return QSettings(str(tmp_path / "window-settings.ini"), QSettings.Format.IniFormat)


def test_main_window_initializes_with_rtl_layout(qtbot, tmp_path: Path) -> None:
    window = MainWindow(settings=_settings(tmp_path))
    qtbot.addWidget(window)

    assert window.windowTitle() == "کارا"
    assert window.centralWidget() is not None
    assert window.minimumWidth() >= 900
    assert window.layoutDirection() is Qt.LayoutDirection.RightToLeft
    assert window.sidebar.layoutDirection() is Qt.LayoutDirection.RightToLeft
    window.show()
    qtbot.waitExposed(window)
    assert window.findChild(QLabel, "ThemeLabel") is window.dashboard_page.theme_label
    assert window.theme_selector is window.dashboard_page.theme_selector
    assert window.section_title.alignment() & Qt.AlignmentFlag.AlignRight
    content = window.findChild(QWidget, "ContentArea")
    assert content is not None
    title_right = window.section_title.mapTo(content, window.section_title.rect().topRight()).x()
    assert title_right >= content.width() - 40
    greeting = window.dashboard_page.greeting_label
    greeting_right = greeting.mapTo(window.dashboard_page, greeting.rect().topRight()).x()
    assert greeting_right >= window.dashboard_page.width() - 24
    assert window.dashboard_page.refresh_button.x() < greeting.x()
    assert window.sidebar.x() > window.width() // 2
    assert window.sidebar.geometry().right() >= window.width() - 2
    brand = window.sidebar.findChild(QLabel, "AppBrand")
    assert brand is not None
    assert brand.text() == "دستیار رومیزی"
    assert brand.alignment() & Qt.AlignmentFlag.AlignRight
    brand_icon = window.sidebar.findChild(QLabel, "AppBrandIcon")
    assert brand_icon is not None
    assert brand_icon.pixmap() is not None
    assert not brand_icon.pixmap().isNull()
    assert brand_icon.x() > brand.x()
    contacts_button = window.sidebar.button_for("contacts")
    assert contacts_button.text_label.text() == "مخاطبین"
    assert contacts_button.text_label.alignment() & Qt.AlignmentFlag.AlignRight
    assert contacts_button.icon_label.pixmap() is not None
    assert not contacts_button.icon_label.pixmap().isNull()
    assert not window.windowIcon().isNull()
    for section in ("dashboard", "contacts", "notes", "reminders", "settings"):
        button = window.sidebar.button_for(section)
        assert button.text_label.alignment() & Qt.AlignmentFlag.AlignRight
        assert button.icon_label.pixmap() is not None
        assert not button.icon_label.pixmap().isNull()
        assert button.icon_label.x() > button.text_label.x()
        assert button.text_label.text() == button.accessibleName()
        needed = button.text_label.fontMetrics().horizontalAdvance(button.text_label.text())
        assert button.text_label.width() >= needed
    exit_button = window.sidebar.exit_button
    assert exit_button.text_label.text() == "خروج"
    assert exit_button.objectName() == "ExitAction"
    assert exit_button.icon_label.pixmap() is not None
    assert not exit_button.icon_label.pixmap().isNull()
    settings_button = window.sidebar.button_for("settings")
    assert exit_button.y() > settings_button.y()
    launcher = window.sidebar.assistant_launcher
    assert launcher.objectName() == "AssistantLauncher"
    assert not launcher.icon().isNull()
    assert window.sidebar.assistant_host.objectName() == "AssistantLauncherHost"
    assert window.sidebar.assistant_host.y() > exit_button.y()
    assert window.sidebar.assistant_host.is_floating()
    window.sidebar.set_animations_enabled(False)
    assert not window.sidebar.assistant_host.is_floating()
    window.sidebar.set_animations_enabled(True)
    assert window.sidebar.assistant_host.is_floating()


def test_sidebar_navigation_changes_active_page(qtbot, tmp_path: Path) -> None:
    window = MainWindow(settings=_settings(tmp_path))
    qtbot.addWidget(window)

    qtbot.mouseClick(window.sidebar.button_for("contacts"), Qt.MouseButton.LeftButton)

    assert window.current_section == "contacts"
    assert window.section_title.text() == "مخاطبین"
    assert window.section_title.alignment() & Qt.AlignmentFlag.AlignRight
    assert window.page_stack.currentIndex() == window.page_index("contacts")


def test_theme_selector_applies_and_persists_mode(qtbot, tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    window = MainWindow(settings=settings)
    qtbot.addWidget(window)

    dark_index = window.theme_selector.findData(ThemeMode.DARK.value)
    window.theme_selector.setCurrentIndex(dark_index)

    assert window.theme_manager.mode is ThemeMode.DARK
    assert settings.value("appearance/theme") == ThemeMode.DARK.value
    application = QApplication.instance()
    assert isinstance(application, QApplication)
    assert "#0B1220" in application.styleSheet()


def test_focused_persian_inputs_keep_a_right_side_caret(qtbot) -> None:
    dialog = ContactFormDialog([])
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)

    first_name = dialog.first_name_input
    qtbot.mouseClick(first_name, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(first_name.hasFocus)
    assert first_name.layoutDirection() is Qt.LayoutDirection.RightToLeft
    assert first_name.alignment() & Qt.AlignmentFlag.AlignRight
    assert first_name.alignment() & Qt.AlignmentFlag.AlignAbsolute
    assert first_name.cursorPosition() == 0

    email = dialog.email_input
    qtbot.mouseClick(email, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(email.hasFocus)
    assert email.layoutDirection() is Qt.LayoutDirection.LeftToRight
    assert email.alignment() & Qt.AlignmentFlag.AlignLeft
    assert isinstance(email, QLineEdit)


def test_sidebar_exit_asks_for_confirmation_before_quitting(
    qtbot, tmp_path: Path, monkeypatch
) -> None:
    window = MainWindow(settings=_settings(tmp_path))
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)
    answers = iter((False, True))
    monkeypatch.setattr(
        "kara.presentation.main_window.ask_confirm",
        lambda *_args, **_kwargs: next(answers),
    )

    window.sidebar.exit_button.click()
    assert window.isVisible()

    window.sidebar.exit_button.click()
    assert not window.isVisible()


def test_tray_quit_uses_the_same_exit_confirmation(qtbot, tmp_path: Path) -> None:
    captured: dict[str, object] = {}

    class CaptureTray(TrayAdapter):
        def start(self, **callbacks: object) -> bool:
            captured.update(callbacks)
            return False

    window = MainWindow(settings=_settings(tmp_path), tray_adapter=CaptureTray())
    qtbot.addWidget(window)
    try:
        assert captured.get("on_quit") == window._confirm_exit
    finally:
        window.close()
