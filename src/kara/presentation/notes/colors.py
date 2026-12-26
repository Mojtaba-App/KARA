"""Keep note text readable across light and dark themes."""

from __future__ import annotations

import re

from PySide6.QtGui import QColor, QPalette, QTextCharFormat, QTextCursor, QTextDocument
from PySide6.QtWidgets import QLineEdit, QTextEdit

from kara.presentation.action_icons import current_action_colors
from kara.presentation.design_system import DARK_TOKENS, LIGHT_TOKENS

_DEFAULT_TEXT_HEX = frozenset(
    {
        "#000000",
        "#111111",
        "#1E293B",
        "#FFFFFF",
        "#F8FAFC",
        "#E2E8F0",
        LIGHT_TOKENS.text.upper(),
        DARK_TOKENS.text.upper(),
    }
)
_DEFAULT_LINK_HEX = frozenset({"#2563EB", "#1D4ED8", "#60A5FA", "#0000FF", "#0000EE"})
_STYLE_COLOR = re.compile(r"(?:^|;)\s*color\s*:\s*([^;]+)", re.IGNORECASE)
_FONT_COLOR = re.compile(r'\scolor="([^"]+)"', re.IGNORECASE)


def current_note_text_colors() -> tuple[str, str, str]:
    """Return body text, surface, and link colors for the active theme."""
    text, muted, surface = current_action_colors()
    del muted
    link = LIGHT_TOKENS.primary if _is_dark_surface(surface) is False else DARK_TOKENS.primary
    application_link = _palette_link_color()
    return text, surface, application_link or link


def apply_note_title_colors(
    editor: QLineEdit,
    *,
    text: str | None = None,
    surface: str | None = None,
) -> None:
    """Apply theme-aware text and surface colors to the single-line note title."""
    resolved_text, resolved_surface, _resolved_link = current_note_text_colors()
    text_color = text or resolved_text
    surface_color = surface or resolved_surface
    palette = editor.palette()
    palette.setColor(QPalette.ColorRole.Text, QColor(text_color))
    palette.setColor(QPalette.ColorRole.Base, QColor(surface_color))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(text_color))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(_muted_for(text_color)))
    editor.setPalette(palette)


def apply_note_editor_colors(
    editor: QTextEdit,
    *,
    text: str | None = None,
    surface: str | None = None,
    link: str | None = None,
) -> None:
    """Apply theme-aware default text, surface, and link colors to one editor."""
    resolved_text, resolved_surface, resolved_link = current_note_text_colors()
    text_color = text or resolved_text
    surface_color = surface or resolved_surface
    link_color = link or resolved_link
    palette = editor.palette()
    palette.setColor(QPalette.ColorRole.Text, QColor(text_color))
    palette.setColor(QPalette.ColorRole.Base, QColor(surface_color))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(text_color))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(_muted_for(text_color)))
    editor.setPalette(palette)
    editor.document().setDefaultStyleSheet(
        f"body, p, div, li, span {{ color: {text_color}; }} a {{ color: {link_color}; }}"
    )
    current = QTextCharFormat()
    current.setForeground(QColor(text_color))
    editor.setCurrentCharFormat(current)
    remap_document_text_colors(editor.document(), text=text_color, link=link_color)


def remap_document_text_colors(document: QTextDocument, *, text: str, link: str) -> None:
    """Replace default black/white note colors with the active theme colors."""
    text_color = QColor(text)
    link_color = QColor(link)
    updates: list[tuple[int, int, QColor]] = []
    block = document.begin()
    while block.isValid():
        iterator = block.begin()
        while not iterator.atEnd():
            fragment = iterator.fragment()
            if fragment.isValid() and fragment.length() > 0:
                fmt = fragment.charFormat()
                foreground = fmt.foreground().color()
                if fmt.isAnchor() and _is_default_link_color(foreground):
                    updates.append((fragment.position(), fragment.length(), link_color))
                elif not fmt.isAnchor() and _is_default_text_color(foreground):
                    updates.append((fragment.position(), fragment.length(), text_color))
            iterator += 1
        block = block.next()
    if not updates:
        return
    cursor = QTextCursor(document)
    cursor.beginEditBlock()
    for position, length, color in updates:
        cursor.setPosition(position)
        cursor.setPosition(position + length, QTextCursor.MoveMode.KeepAnchor)
        replacement = QTextCharFormat()
        replacement.setForeground(color)
        cursor.mergeCharFormat(replacement)
    cursor.endEditBlock()


def neutralize_default_text_colors(html: str) -> str:
    """Drop theme-default text colors so stored notes follow the active theme."""
    cleaned = _FONT_COLOR.sub(_strip_font_color, html)
    return re.sub(r'style="([^"]*)"', _strip_style_color, cleaned)


def _strip_font_color(match: re.Match[str]) -> str:
    return "" if _is_default_hex(_normalize_color(match.group(1))) else match.group(0)


def _strip_style_color(match: re.Match[str]) -> str:
    style = match.group(1)
    kept: list[str] = []
    for part in style.split(";"):
        if ":" not in part:
            if part.strip():
                kept.append(part.strip())
            continue
        name, raw = part.split(":", maxsplit=1)
        if name.strip().casefold() == "color" and _is_default_hex(_normalize_color(raw)):
            continue
        kept.append(f"{name.strip()}: {raw.strip()}")
    if not kept:
        return ""
    return f'style="{"; ".join(kept)}"'


def _is_default_text_color(color: QColor) -> bool:
    if not color.isValid():
        return True
    return _is_default_hex(color.name().upper())


def _is_default_link_color(color: QColor) -> bool:
    if not color.isValid():
        return True
    hex_color = color.name().upper()
    return hex_color in _DEFAULT_LINK_HEX or _is_default_text_color(color)


def _is_default_hex(value: str | None) -> bool:
    return value is not None and value.upper() in _DEFAULT_TEXT_HEX


def _normalize_color(value: str) -> str | None:
    cleaned = value.strip()
    color = QColor(cleaned)
    if color.isValid():
        return color.name().upper()
    if cleaned.startswith("#") and len(cleaned) == 4:
        expanded = "#" + "".join(channel * 2 for channel in cleaned[1:])
        color = QColor(expanded)
        if color.isValid():
            return color.name().upper()
    return None


def _is_dark_surface(surface: str) -> bool:
    color = QColor(surface)
    if not color.isValid():
        return False
    luminance = (0.2126 * color.red() + 0.7152 * color.green() + 0.0722 * color.blue()) / 255
    return luminance < 0.5


def _muted_for(text: str) -> str:
    return DARK_TOKENS.muted if _is_dark_surface(text) is False else LIGHT_TOKENS.muted


def _palette_link_color() -> str | None:
    from PySide6.QtWidgets import QApplication

    application = QApplication.instance()
    if not isinstance(application, QApplication):
        return None
    stylesheet = application.styleSheet()
    if DARK_TOKENS.primary in stylesheet:
        return DARK_TOKENS.primary
    if LIGHT_TOKENS.primary in stylesheet:
        return LIGHT_TOKENS.primary
    return None
