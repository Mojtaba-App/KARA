"""Theme and font behavior tests for the shared design system."""

from PySide6.QtWidgets import QApplication

from kara.presentation.design_system import (
    DARK_TOKENS,
    LIGHT_TOKENS,
    ThemeManager,
    ThemeMode,
)
from kara.presentation.fonts import FontManager, select_font_family


def test_theme_manager_switches_light_dark_and_system(qtbot) -> None:
    application = QApplication.instance()
    assert isinstance(application, QApplication)
    manager = ThemeManager(application, "Segoe UI")

    manager.apply(ThemeMode.LIGHT)
    assert manager.mode is ThemeMode.LIGHT
    assert "#F5F7FA" in application.styleSheet()

    manager.apply(ThemeMode.DARK)
    assert manager.mode is ThemeMode.DARK
    assert "#0B1220" in application.styleSheet()
    assert "QMenu {" in application.styleSheet()
    assert DARK_TOKENS.surface in application.styleSheet()
    assert DARK_TOKENS.text in application.styleSheet()

    manager.apply(ThemeMode.SYSTEM)
    assert manager.mode is ThemeMode.SYSTEM
    assert manager.active_tokens in (LIGHT_TOKENS, DARK_TOKENS)


def test_theme_manager_rejects_unknown_mode(qtbot) -> None:
    application = QApplication.instance()
    assert isinstance(application, QApplication)
    manager = ThemeManager(application, "Segoe UI")

    try:
        manager.apply("ultraviolet")
    except ValueError as exc:
        assert "Theme mode" in str(exc)
    else:
        raise AssertionError("Expected an unsupported theme mode to be rejected.")


def _relative_luminance(color: str) -> float:
    channels = []
    for start in (1, 3, 5):
        value = int(color[start : start + 2], 16) / 255
        channels.append(value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4)
    red, green, blue = channels
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _contrast(foreground: str, background: str) -> float:
    lighter = max(_relative_luminance(foreground), _relative_luminance(background))
    darker = min(_relative_luminance(foreground), _relative_luminance(background))
    return (lighter + 0.05) / (darker + 0.05)


def test_light_theme_status_text_meets_contrast() -> None:
    for color in (
        LIGHT_TOKENS.status_success,
        LIGHT_TOKENS.status_warning,
        LIGHT_TOKENS.status_danger,
    ):
        assert _contrast(color, LIGHT_TOKENS.surface) >= 4.5


def test_font_selection_prefers_vazirmatn_case_insensitively() -> None:
    family, source = select_font_family(["Arial", "Vazirmatn"])

    assert family == "Vazirmatn"
    assert source == "preferred"


def test_font_selection_uses_a_system_fallback_when_vazirmatn_is_missing() -> None:
    family, source = select_font_family(["Arial", "Segoe UI"])

    assert family == "Segoe UI"
    assert source == "fallback"


def test_font_manager_resolves_an_available_font(qtbot) -> None:
    application = QApplication.instance()
    assert application is not None

    selection = FontManager().load()

    assert selection.preferred_family == "Vazirmatn"
    assert selection.family == "Vazirmatn"
    assert selection.source == "bundled"
