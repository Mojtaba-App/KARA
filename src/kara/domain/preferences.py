"""Validated profile-owned preference keys, defaults, and recovery rules."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from typing import Any

from kara.domain.activity import (
    DEFAULT_ACTIVITY_RETENTION_DAYS,
    ActivityValidationError,
    validate_retention_days,
)
from kara.domain.assistant import (
    DEFAULT_ASSISTANT_GUIDE,
    DEFAULT_MODELS,
    OFFICIAL_BASE_URLS,
    PROVIDER_GAPGPT,
    AssistantValidationError,
    validate_base_url,
    validate_guide,
    validate_model,
    validate_provider,
)
from kara.domain.shortcuts import (
    ShortcutValidationError,
    default_shortcut_map,
    validate_shortcut_map,
)

PREFERENCE_SCHEMA_VERSION = 1
CONTACT_COLUMNS = ("name", "mobile", "organization", "department", "job_title", "email")
DASHBOARD_WIDGET_KEYS = (
    "search",
    "clock",
    "statistics",
    "quick_actions",
    "reminders",
    "pinned_notes",
    "favorites",
    "recent",
)
LEGACY_DASHBOARD_WIDGET_KEYS = ("clock", "statistics", "quick_actions")
DENSITY_VALUES = frozenset({"compact", "comfortable"})
THEME_VALUES = frozenset({"light", "dark", "system"})
NOTE_LAYOUT_VALUES = frozenset({"list", "card"})
_HEX_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")
_TIMEZONE_ID = re.compile(r"^[A-Za-z0-9_+\-/]{0,64}$")

SECTION_KEYS: dict[str, tuple[str, ...]] = {
    "general": (
        "general.confirm_destructive",
        "general.startup_enabled",
        "general.close_to_tray",
        "general.minimize_to_tray",
    ),
    "appearance": (
        "appearance.theme",
        "appearance.accent",
        "appearance.background",
        "appearance.font_size",
        "appearance.density",
        "appearance.radius",
        "appearance.sidebar_width",
        "appearance.animations",
    ),
    "dashboard": ("dashboard.layout",),
    "clock": (
        "clock.use_24_hour",
        "clock.show_seconds",
        "clock.persian_numerals",
        "clock.timezone",
        "shell.floating_clock_always_on_top",
        "shell.floating_clock_opacity",
    ),
    "contacts": (
        "contacts.page_size",
        "contacts.visible_columns",
        "contacts.match_phone",
        "contacts.match_email",
        "contacts.match_name_organization",
    ),
    "notes": (
        "notes.layout_mode",
        "notes.autosave_enabled",
        "notes.autosave_ms",
    ),
    "reminders": (
        "reminders.notify_default",
        "reminders.activity_retention_days",
    ),
    "notifications": (
        "notifications.prefer_in_app",
        "notifications.engagement_enabled",
        "notifications.engagement_per_hour",
    ),
    "shortcuts": ("shortcuts.bindings",),
    "assistant": (
        "assistant.enabled",
        "assistant.provider",
        "assistant.model",
        "assistant.gapgpt_base_url",
        "assistant.compatible_base_url",
        "assistant.confirm_send",
        "assistant.field_assist",
        "assistant.guide",
    ),
}


class PreferenceValidationError(ValueError):
    """Raised when a preference document or value violates the schema."""


def normalize_dashboard_layout(
    order: tuple[str, ...],
    visible: tuple[str, ...],
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Upgrade legacy three-widget layouts and drop unknown or duplicate keys."""
    known = DASHBOARD_WIDGET_KEYS
    known_set = set(known)
    cleaned_order: list[str] = []
    for key in order:
        if key in known_set and key not in cleaned_order:
            cleaned_order.append(key)
    missing = [key for key in known if key not in cleaned_order]
    cleaned_order.extend(missing)
    cleaned_visible: list[str] = []
    for key in visible:
        if key in cleaned_order and key not in cleaned_visible:
            cleaned_visible.append(key)
    if not cleaned_visible:
        cleaned_visible = list(cleaned_order)
    else:
        for key in missing:
            if key not in cleaned_visible:
                cleaned_visible.append(key)
    return tuple(cleaned_order), tuple(cleaned_visible)


@dataclass(frozen=True, slots=True)
class DashboardLayoutPreference:
    """Validated dashboard widget order and visibility."""

    order: tuple[str, ...] = DASHBOARD_WIDGET_KEYS
    visible: tuple[str, ...] = DASHBOARD_WIDGET_KEYS

    def __post_init__(self) -> None:
        order, visible = normalize_dashboard_layout(self.order, self.visible)
        object.__setattr__(self, "order", order)
        object.__setattr__(self, "visible", visible)
        known = set(DASHBOARD_WIDGET_KEYS)
        if len(self.order) != len(known) or set(self.order) != known:
            raise PreferenceValidationError("Dashboard layout order must list each widget once.")
        if not self.visible or not set(self.visible).issubset(known):
            raise PreferenceValidationError("Dashboard layout must show at least one known widget.")
        if len(self.visible) != len(set(self.visible)):
            raise PreferenceValidationError("Dashboard layout cannot repeat visible widgets.")

    def to_json(self) -> dict[str, list[str]]:
        """Return a JSON-ready layout document."""
        return {"order": list(self.order), "visible": list(self.visible)}


@dataclass(frozen=True, slots=True)
class PreferenceSet:
    """Complete validated preference snapshot for one local profile."""

    confirm_destructive: bool = True
    startup_enabled: bool = False
    close_to_tray: bool = False
    minimize_to_tray: bool = False
    theme: str = "system"
    accent: str = "#2563EB"
    background: str = ""
    font_size: int = 10
    density: str = "comfortable"
    radius: int = 8
    sidebar_width: int = 232
    animations: bool = True
    dashboard_layout: DashboardLayoutPreference = field(default_factory=DashboardLayoutPreference)
    clock_use_24_hour: bool = True
    clock_show_seconds: bool = False
    clock_persian_numerals: bool = True
    clock_timezone: str = ""
    contacts_page_size: int = 50
    contacts_visible_columns: tuple[str, ...] = CONTACT_COLUMNS
    contacts_match_phone: bool = True
    contacts_match_email: bool = True
    contacts_match_name_organization: bool = True
    notes_layout_mode: str = "list"
    notes_autosave_enabled: bool = True
    notes_autosave_ms: int = 700
    reminders_notify_default: bool = True
    activity_retention_days: int = DEFAULT_ACTIVITY_RETENTION_DAYS
    prefer_in_app_notifications: bool = False
    engagement_notifications_enabled: bool = True
    engagement_notifications_per_hour: int = 3
    assistant_enabled: bool = False
    assistant_provider: str = "openai"
    assistant_model: str = DEFAULT_MODELS["openai"]
    assistant_gapgpt_base_url: str = OFFICIAL_BASE_URLS[PROVIDER_GAPGPT]
    assistant_compatible_base_url: str = "https://api.openai.com/v1"
    assistant_confirm_send: bool = True
    assistant_field_assist: bool = True
    assistant_guide: str = DEFAULT_ASSISTANT_GUIDE
    floating_clock_always_on_top: bool = True
    floating_clock_opacity: int = 96
    shortcuts: dict[str, str] = field(default_factory=default_shortcut_map)

    def to_mapping(self) -> dict[str, Any]:
        """Return a key/value mapping suitable for persistence and export."""
        return {
            "general.confirm_destructive": self.confirm_destructive,
            "general.startup_enabled": self.startup_enabled,
            "general.close_to_tray": self.close_to_tray,
            "general.minimize_to_tray": self.minimize_to_tray,
            "appearance.theme": self.theme,
            "appearance.accent": self.accent,
            "appearance.background": self.background,
            "appearance.font_size": self.font_size,
            "appearance.density": self.density,
            "appearance.radius": self.radius,
            "appearance.sidebar_width": self.sidebar_width,
            "appearance.animations": self.animations,
            "dashboard.layout": self.dashboard_layout.to_json(),
            "clock.use_24_hour": self.clock_use_24_hour,
            "clock.show_seconds": self.clock_show_seconds,
            "clock.persian_numerals": self.clock_persian_numerals,
            "clock.timezone": self.clock_timezone,
            "contacts.page_size": self.contacts_page_size,
            "contacts.visible_columns": list(self.contacts_visible_columns),
            "contacts.match_phone": self.contacts_match_phone,
            "contacts.match_email": self.contacts_match_email,
            "contacts.match_name_organization": self.contacts_match_name_organization,
            "notes.layout_mode": self.notes_layout_mode,
            "notes.autosave_enabled": self.notes_autosave_enabled,
            "notes.autosave_ms": self.notes_autosave_ms,
            "reminders.notify_default": self.reminders_notify_default,
            "reminders.activity_retention_days": self.activity_retention_days,
            "notifications.prefer_in_app": self.prefer_in_app_notifications,
            "notifications.engagement_enabled": self.engagement_notifications_enabled,
            "notifications.engagement_per_hour": self.engagement_notifications_per_hour,
            "assistant.enabled": self.assistant_enabled,
            "assistant.provider": self.assistant_provider,
            "assistant.model": self.assistant_model,
            "assistant.gapgpt_base_url": self.assistant_gapgpt_base_url,
            "assistant.compatible_base_url": self.assistant_compatible_base_url,
            "assistant.confirm_send": self.assistant_confirm_send,
            "assistant.field_assist": self.assistant_field_assist,
            "assistant.guide": self.assistant_guide,
            "shell.floating_clock_always_on_top": self.floating_clock_always_on_top,
            "shell.floating_clock_opacity": self.floating_clock_opacity,
            "shortcuts.bindings": dict(self.shortcuts),
        }

    def section_mapping(self, section: str) -> dict[str, Any]:
        """Return the persisted keys that belong to one settings section."""
        keys = SECTION_KEYS.get(section)
        if keys is None:
            raise PreferenceValidationError("بخش تنظیمات ناشناخته است.")
        mapping = self.to_mapping()
        return {key: mapping[key] for key in keys}


DEFAULT_PREFERENCES = PreferenceSet()
KNOWN_KEYS = frozenset(DEFAULT_PREFERENCES.to_mapping())


def dumps_preference(value: Any) -> str:
    """Serialize one preference value as compact JSON."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def loads_preference(raw: str) -> Any:
    """Parse one stored JSON preference value."""
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise PreferenceValidationError("مقدار تنظیمات JSON معتبر نیست.") from exc


def validate_preference_value(key: str, value: Any) -> Any:
    """Validate one known preference key and return a normalized value."""
    if key not in KNOWN_KEYS:
        raise PreferenceValidationError("کلید تنظیمات ناشناخته است.")
    if key in {
        "general.confirm_destructive",
        "general.startup_enabled",
        "general.close_to_tray",
        "general.minimize_to_tray",
        "appearance.animations",
        "clock.use_24_hour",
        "clock.show_seconds",
        "clock.persian_numerals",
        "contacts.match_phone",
        "contacts.match_email",
        "contacts.match_name_organization",
        "notes.autosave_enabled",
        "reminders.notify_default",
        "notifications.prefer_in_app",
        "notifications.engagement_enabled",
        "assistant.enabled",
        "assistant.confirm_send",
        "assistant.field_assist",
        "shell.floating_clock_always_on_top",
    }:
        if type(value) is not bool:
            raise PreferenceValidationError("این تنظیم باید درست یا نادرست باشد.")
        return value
    if key == "appearance.theme":
        if value not in THEME_VALUES:
            raise PreferenceValidationError("پوسته باید روشن، تیره یا همگام با سیستم باشد.")
        return value
    if key in {"appearance.accent", "appearance.background"}:
        if key == "appearance.background" and value == "":
            return ""
        if not isinstance(value, str) or _HEX_COLOR.fullmatch(value) is None:
            raise PreferenceValidationError("رنگ باید به شکل ‎#RRGGBB باشد.")
        return value.upper()
    if key == "appearance.font_size":
        return _bounded_int(value, 9, 18, "اندازه قلم")
    if key == "appearance.density":
        if value not in DENSITY_VALUES:
            raise PreferenceValidationError("تراکم نمایش باید فشرده یا راحت باشد.")
        return value
    if key == "appearance.radius":
        return _bounded_int(value, 0, 20, "شعاع گوشه")
    if key == "appearance.sidebar_width":
        return _bounded_int(value, 180, 320, "عرض نوار کناری")
    if key == "dashboard.layout":
        return _validate_layout(value).to_json()
    if key == "clock.timezone":
        if not isinstance(value, str) or _TIMEZONE_ID.fullmatch(value) is None:
            raise PreferenceValidationError("شناسه منطقه زمانی نامعتبر است.")
        return value
    if key == "contacts.page_size":
        return _bounded_int(value, 10, 200, "اندازه صفحه مخاطبین")
    if key == "contacts.visible_columns":
        return list(_validate_columns(value))
    if key == "notes.layout_mode":
        if value not in NOTE_LAYOUT_VALUES:
            raise PreferenceValidationError("نمای یادداشت باید فهرست یا کارت باشد.")
        return value
    if key == "notes.autosave_ms":
        return _bounded_int(value, 300, 5000, "فاصله ذخیره خودکار")
    if key == "reminders.activity_retention_days":
        if type(value) is not int:
            raise PreferenceValidationError("مدت نگهداری فعالیت باید عدد صحیح باشد.")
        try:
            return validate_retention_days(value)
        except ActivityValidationError as exc:
            raise PreferenceValidationError(str(exc)) from exc
    if key == "notifications.engagement_per_hour":
        return _bounded_int(value, 1, 4, "تعداد اعلان دوره‌ای در ساعت")
    if key == "assistant.provider":
        try:
            return validate_provider(value)
        except AssistantValidationError as exc:
            raise PreferenceValidationError(str(exc)) from exc
    if key == "assistant.model":
        try:
            return validate_model(value)
        except AssistantValidationError as exc:
            raise PreferenceValidationError(str(exc)) from exc
    if key in {"assistant.gapgpt_base_url", "assistant.compatible_base_url"}:
        try:
            return validate_base_url(value, allow_local_http=True)
        except AssistantValidationError as exc:
            raise PreferenceValidationError(str(exc)) from exc
    if key == "assistant.guide":
        try:
            return validate_guide(value)
        except AssistantValidationError as exc:
            raise PreferenceValidationError(str(exc)) from exc
    if key == "shell.floating_clock_opacity":
        return _bounded_int(value, 45, 100, "شفافیت ساعت شناور")
    if key == "shortcuts.bindings":
        try:
            return validate_shortcut_map(value)
        except ShortcutValidationError as exc:
            raise PreferenceValidationError(str(exc)) from exc
    raise PreferenceValidationError("کلید تنظیمات ناشناخته است.")


def preference_set_from_mapping(raw: dict[str, Any]) -> PreferenceSet:
    """Build a complete snapshot, filling missing keys with defaults."""
    mapping = DEFAULT_PREFERENCES.to_mapping()
    unknown = set(raw) - KNOWN_KEYS
    if unknown:
        raise PreferenceValidationError("سند تنظیمات شامل کلید ناشناخته است.")
    for key, value in raw.items():
        mapping[key] = validate_preference_value(key, value)
    layout = _validate_layout(mapping["dashboard.layout"])
    return PreferenceSet(
        confirm_destructive=mapping["general.confirm_destructive"],
        startup_enabled=mapping["general.startup_enabled"],
        close_to_tray=mapping["general.close_to_tray"],
        minimize_to_tray=mapping["general.minimize_to_tray"],
        theme=mapping["appearance.theme"],
        accent=mapping["appearance.accent"],
        background=mapping["appearance.background"],
        font_size=mapping["appearance.font_size"],
        density=mapping["appearance.density"],
        radius=mapping["appearance.radius"],
        sidebar_width=mapping["appearance.sidebar_width"],
        animations=mapping["appearance.animations"],
        dashboard_layout=layout,
        clock_use_24_hour=mapping["clock.use_24_hour"],
        clock_show_seconds=mapping["clock.show_seconds"],
        clock_persian_numerals=mapping["clock.persian_numerals"],
        clock_timezone=mapping["clock.timezone"],
        contacts_page_size=mapping["contacts.page_size"],
        contacts_visible_columns=tuple(mapping["contacts.visible_columns"]),
        contacts_match_phone=mapping["contacts.match_phone"],
        contacts_match_email=mapping["contacts.match_email"],
        contacts_match_name_organization=mapping["contacts.match_name_organization"],
        notes_layout_mode=mapping["notes.layout_mode"],
        notes_autosave_enabled=mapping["notes.autosave_enabled"],
        notes_autosave_ms=mapping["notes.autosave_ms"],
        reminders_notify_default=mapping["reminders.notify_default"],
        activity_retention_days=mapping["reminders.activity_retention_days"],
        prefer_in_app_notifications=mapping["notifications.prefer_in_app"],
        engagement_notifications_enabled=mapping["notifications.engagement_enabled"],
        engagement_notifications_per_hour=mapping["notifications.engagement_per_hour"],
        assistant_enabled=mapping["assistant.enabled"],
        assistant_provider=mapping["assistant.provider"],
        assistant_model=mapping["assistant.model"],
        assistant_gapgpt_base_url=mapping["assistant.gapgpt_base_url"],
        assistant_compatible_base_url=mapping["assistant.compatible_base_url"],
        assistant_confirm_send=mapping["assistant.confirm_send"],
        assistant_field_assist=mapping["assistant.field_assist"],
        assistant_guide=mapping["assistant.guide"],
        floating_clock_always_on_top=mapping["shell.floating_clock_always_on_top"],
        floating_clock_opacity=mapping["shell.floating_clock_opacity"],
        shortcuts=dict(mapping["shortcuts.bindings"]),
    )


def export_document(preferences: PreferenceSet) -> dict[str, Any]:
    """Return a versioned export document with no secrets."""
    return {
        "schema_version": PREFERENCE_SCHEMA_VERSION,
        "preferences": preferences.to_mapping(),
    }


def import_document(document: object) -> PreferenceSet:
    """Validate an imported settings document before any write occurs."""
    if not isinstance(document, dict):
        raise PreferenceValidationError("فایل تنظیمات باید یک شیء JSON باشد.")
    if document.get("schema_version") != PREFERENCE_SCHEMA_VERSION:
        raise PreferenceValidationError("نسخه فایل تنظیمات پشتیبانی نمی‌شود.")
    preferences = document.get("preferences")
    if not isinstance(preferences, dict):
        raise PreferenceValidationError("بخش preferences در فایل تنظیمات موجود نیست.")
    extra = set(document) - {"schema_version", "preferences"}
    if extra:
        raise PreferenceValidationError("فایل تنظیمات شامل فیلد ناشناخته است.")
    return preference_set_from_mapping(preferences)


def as_plain_dict(preferences: PreferenceSet) -> dict[str, Any]:
    """Return a dataclass dictionary for debugging without secrets."""
    payload = asdict(preferences)
    payload["dashboard_layout"] = preferences.dashboard_layout.to_json()
    return payload


def _bounded_int(value: Any, minimum: int, maximum: int, label: str) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise PreferenceValidationError(f"{label} باید بین {minimum} و {maximum} باشد.")
    return value


def _validate_layout(value: Any) -> DashboardLayoutPreference:
    if not isinstance(value, dict) or set(value) != {"order", "visible"}:
        raise PreferenceValidationError("چیدمان داشبورد نامعتبر است.")
    order = value["order"]
    visible = value["visible"]
    if not isinstance(order, list) or not isinstance(visible, list):
        raise PreferenceValidationError("چیدمان داشبورد نامعتبر است.")
    if not all(isinstance(item, str) for item in order + visible):
        raise PreferenceValidationError("چیدمان داشبورد نامعتبر است.")
    return DashboardLayoutPreference(tuple(order), tuple(visible))


def _validate_columns(value: Any) -> tuple[str, ...]:
    if not isinstance(value, list) or not value:
        raise PreferenceValidationError("حداقل یک ستون مخاطب باید نمایش داده شود.")
    if not all(isinstance(item, str) for item in value):
        raise PreferenceValidationError("ستون‌های مخاطب نامعتبر است.")
    if len(value) != len(set(value)) or not set(value).issubset(CONTACT_COLUMNS):
        raise PreferenceValidationError("ستون‌های مخاطب نامعتبر است.")
    return tuple(value)
