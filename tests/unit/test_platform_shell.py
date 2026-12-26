"""Tray, startup, branding, and shortcut capability tests for Phase 9."""

from kara.domain.shortcuts import default_shortcut_map, validate_shortcut_map
from kara.infrastructure.platform.startup import (
    MemoryStartupStore,
    UnsupportedStartupAdapter,
    WindowsStartupAdapter,
    default_startup_command,
)
from kara.infrastructure.platform.tray import TrayAdapter
from kara.presentation.branding import (
    app_icon_path,
    assistant_icon_path,
    load_app_icon,
    load_assistant_pixmap,
    load_brand_pixmap,
)
from kara.presentation.icons import action_icon, navigation_icon


def test_windows_startup_adapter_round_trips_through_memory_store() -> None:
    store = MemoryStartupStore()
    adapter = WindowsStartupAdapter(store)
    command = default_startup_command()

    adapter.set_enabled(True, command)
    assert adapter.is_enabled()
    assert store.read() == command

    adapter.set_enabled(False, command)
    assert not adapter.is_enabled()


def test_unsupported_startup_adapter_reports_capability() -> None:
    adapter = UnsupportedStartupAdapter("unsupported")

    assert not adapter.capability().supported
    assert not adapter.is_enabled()


def test_startup_command_launches_the_kara_module() -> None:
    command = default_startup_command()

    assert command.endswith(" -m kara")
    assert command.startswith('"')
    assert "KARA.exe" not in command


def test_tray_adapter_reports_qt_capability(qapp) -> None:
    del qapp
    adapter = TrayAdapter()
    capability = adapter.capability()

    assert capability.supported in {True, False}
    if not capability.supported:
        assert capability.reason


def test_shell_shortcuts_are_part_of_the_default_registry() -> None:
    mapping = default_shortcut_map()

    assert mapping["shell.mini_mode"] == "Ctrl+Shift+M"
    assert mapping["shell.quick_note"] == "Ctrl+Shift+N"
    assert mapping["shell.floating_clock"] == "Ctrl+Shift+K"
    assert validate_shortcut_map(mapping) == mapping


def test_packaged_kara_logo_loads_for_window_and_sidebar(qapp) -> None:
    del qapp
    assert app_icon_path().is_file()
    assert app_icon_path().name in {"KARA.png", "KARA.webp"}
    assert not load_app_icon().isNull()
    pixmap = load_brand_pixmap(36)
    assert not pixmap.isNull()
    assert pixmap.width() > 0
    assert pixmap.height() > 0
    assert assistant_icon_path().is_file()
    mascot = load_assistant_pixmap(84)
    assert not mascot.isNull()
    assert mascot.width() > 0


def test_tray_menu_stays_readable_and_shows_related_icons(qapp) -> None:
    del qapp
    from PySide6.QtWidgets import QMenu

    from kara.presentation.tray_menu import apply_tray_menu_style

    menu = QMenu()
    for label in ("نمایش کارا", "حالت کوچک", "یادداشت سریع", "ساعت شناور", "خروج"):
        menu.addAction(label)
    apply_tray_menu_style(menu)
    assert menu.objectName() == "TrayMenu"
    assert "#1E293B" in menu.styleSheet()
    assert "#FFFFFF" in menu.styleSheet()
    assert menu.palette().color(menu.foregroundRole()).name().upper() == "#1E293B"
    for action in menu.actions():
        assert not action.icon().isNull()


def test_navigation_icons_render_for_every_section(qapp) -> None:
    del qapp
    for name in ("dashboard", "contacts", "notes", "reminders", "assistant", "settings"):
        pixmap = navigation_icon(name, "#1E293B")
        assert not pixmap.isNull()
        assert pixmap.width() > 0


def test_contact_action_icons_render_for_toolbar_actions(qapp) -> None:
    del qapp
    for name in (
        "plus",
        "import",
        "export",
        "view",
        "edit",
        "star",
        "trash",
        "folder",
        "folder_plus",
        "folder_edit",
        "more",
        "less",
        "prev",
        "next",
        "send",
        "copy",
        "pin",
        "archive",
        "restore",
        "template",
        "bold",
        "italic",
        "underline",
        "list",
        "numbered",
        "align_right",
        "align_center",
        "align_left",
        "link",
        "palette",
        "check",
        "snooze",
        "logout",
        "lock",
        "unlock",
        "backup",
        "user",
    ):
        pixmap = action_icon(name, "#1E293B")
        assert not pixmap.isNull()
        assert pixmap.width() > 0
