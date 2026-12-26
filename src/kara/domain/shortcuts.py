"""In-application shortcut registry and conflict detection."""

from __future__ import annotations

import re
from dataclasses import dataclass

_SEQUENCE_PATTERN = re.compile(
    r"^(?:(?:Ctrl|Alt|Shift|Meta)\+)*"
    r"(?:[A-Z0-9]|F(?:[1-9]|1[0-2])|Space|Tab|Escape|Delete|Return|Comma|Period|,|\.)$"
)


class ShortcutValidationError(ValueError):
    """Raised when a shortcut sequence or assignment is invalid."""


@dataclass(frozen=True, slots=True)
class ShortcutAction:
    """One named in-app action and its default key sequence."""

    key: str
    label: str
    default_sequence: str


DEFAULT_SHORTCUTS: tuple[ShortcutAction, ...] = (
    ShortcutAction("nav.dashboard", "رفتن به داشبورد", "Ctrl+1"),
    ShortcutAction("nav.contacts", "رفتن به مخاطبین", "Ctrl+2"),
    ShortcutAction("nav.notes", "رفتن به یادداشت‌ها", "Ctrl+3"),
    ShortcutAction("nav.reminders", "رفتن به یادآوری‌ها", "Ctrl+4"),
    ShortcutAction("nav.assistant", "رفتن به دستیار", "Ctrl+6"),
    ShortcutAction("nav.settings", "رفتن به تنظیمات", "Ctrl+5"),
    ShortcutAction("search.focus", "تمرکز روی جست‌وجو", "Ctrl+F"),
    ShortcutAction("item.new", "ایجاد مورد جدید در بخش جاری", "Ctrl+N"),
    ShortcutAction("notes.save", "ذخیره یادداشت", "Ctrl+S"),
    ShortcutAction("shell.mini_mode", "حالت کوچک", "Ctrl+Shift+M"),
    ShortcutAction("shell.quick_note", "یادداشت سریع", "Ctrl+Shift+N"),
    ShortcutAction("shell.floating_clock", "ساعت شناور", "Ctrl+Shift+K"),
)

_ACTIONS_BY_KEY = {action.key: action for action in DEFAULT_SHORTCUTS}


def default_shortcut_map() -> dict[str, str]:
    """Return a copy of the default action-to-sequence mapping."""
    return {action.key: action.default_sequence for action in DEFAULT_SHORTCUTS}


def validate_sequence(sequence: str) -> str:
    """Normalize and validate one Qt-compatible key sequence."""
    cleaned = sequence.strip()
    if cleaned == ",":
        cleaned = "Comma"
    parts = [part.strip() for part in cleaned.replace(" ", "").split("+") if part.strip()]
    if not parts:
        raise ShortcutValidationError("میانبر نمی‌تواند خالی باشد.")
    modifiers = {"Ctrl", "Alt", "Shift", "Meta"}
    normalized: list[str] = []
    seen_modifiers: set[str] = set()
    for index, part in enumerate(parts):
        token = part[:1].upper() + part[1:] if len(part) > 1 else part.upper()
        aliases = {
            "CONTROL": "Ctrl",
            "CTRL": "Ctrl",
            "ALT": "Alt",
            "SHIFT": "Shift",
            "META": "Meta",
            "WIN": "Meta",
            "ESC": "Escape",
            "ESCAPE": "Escape",
            "DEL": "Delete",
            "ENTER": "Return",
            "RETURN": "Return",
            "SPACE": "Space",
            "TAB": "Tab",
            "COMMA": "Comma",
            "PERIOD": "Period",
        }
        token = aliases.get(token.upper(), token)
        if token.upper().startswith("F") and token[1:].isdigit():
            token = f"F{int(token[1:])}"
        if index < len(parts) - 1:
            if token not in modifiers:
                raise ShortcutValidationError("ترتیب اصلاح‌کننده‌های میانبر نامعتبر است.")
            if token in seen_modifiers:
                raise ShortcutValidationError("اصلاح‌کننده میانبر تکراری است.")
            seen_modifiers.add(token)
            normalized.append(token)
            continue
        if token in modifiers:
            raise ShortcutValidationError("میانبر باید یک کلید اصلی داشته باشد.")
        normalized.append(token)
    result = "+".join(normalized)
    if _SEQUENCE_PATTERN.fullmatch(result) is None:
        raise ShortcutValidationError("میانبر واردشده پشتیبانی نمی‌شود.")
    return result


def validate_shortcut_map(raw: object) -> dict[str, str]:
    """Return a complete shortcut map, rejecting unknown actions and conflicts."""
    if not isinstance(raw, dict):
        raise ShortcutValidationError("نقشه میانبرها باید یک شیء باشد.")
    assigned = default_shortcut_map()
    for key, value in raw.items():
        if key not in _ACTIONS_BY_KEY:
            raise ShortcutValidationError("میانبر ناشناخته است.")
        if not isinstance(value, str):
            raise ShortcutValidationError("مقدار میانبر باید متن باشد.")
        assigned[key] = validate_sequence(value)
    detect_conflicts(assigned)
    return assigned


def detect_conflicts(shortcuts: dict[str, str]) -> None:
    """Raise when two actions share the same normalized sequence."""
    seen: dict[str, str] = {}
    for action_key, sequence in shortcuts.items():
        normalized = validate_sequence(sequence)
        owner = seen.get(normalized)
        if owner is not None:
            raise ShortcutValidationError("دو فرمان نمی‌توانند میانبر یکسان داشته باشند.")
        seen[normalized] = action_key


def shortcut_label(action_key: str) -> str:
    """Return the Persian label for a known shortcut action."""
    action = _ACTIONS_BY_KEY.get(action_key)
    if action is None:
        raise ShortcutValidationError("میانبر ناشناخته است.")
    return action.label
