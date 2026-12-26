"""Dashboard layout validation and QSettings persistence tests."""

from pathlib import Path

from PySide6.QtCore import QSettings

from kara.domain.preferences import DASHBOARD_WIDGET_KEYS, normalize_dashboard_layout
from kara.presentation.dashboard.layout import (
    DEFAULT_LAYOUT,
    DEFAULT_WIDGET_ORDER,
    DashboardLayout,
    DashboardLayoutStore,
)


def _store(tmp_path: Path) -> DashboardLayoutStore:
    settings = QSettings(str(tmp_path / "dashboard.ini"), QSettings.Format.IniFormat)
    return DashboardLayoutStore(settings)


def test_dashboard_layout_round_trips_order_and_visibility(tmp_path: Path) -> None:
    store = _store(tmp_path)
    expected = DashboardLayout(
        order=("statistics", "clock", "quick_actions", "search"),
        visible=("clock", "quick_actions"),
    )

    store.save(expected)

    assert store.load() == expected
    assert store.load().order[:4] == ("statistics", "clock", "quick_actions", "search")
    assert "search" in store.load().order
    assert set(store.load().order) == set(DASHBOARD_WIDGET_KEYS)


def test_invalid_saved_layout_falls_back_to_default(tmp_path: Path) -> None:
    settings = QSettings(str(tmp_path / "invalid-dashboard.ini"), QSettings.Format.IniFormat)
    store = DashboardLayoutStore(settings)
    settings.setValue("dashboard/layout", "not-json")

    assert store.load() == DEFAULT_LAYOUT


def test_legacy_three_widget_layout_upgrades_and_shows_new_widgets() -> None:
    layout = DashboardLayout(
        order=("statistics", "clock", "quick_actions"),
        visible=("statistics", "clock"),
    )

    assert layout.order[0] == "statistics"
    assert set(layout.order) == set(DEFAULT_WIDGET_ORDER)
    assert "quick_actions" not in layout.visible
    assert "search" in layout.visible
    assert "favorites" in layout.visible


def test_layout_drops_unknown_keys_and_keeps_at_least_one_visible_widget() -> None:
    layout = DashboardLayout(order=("clock", "clock", "missing"), visible=())

    assert layout.order[0] == "clock"
    assert set(layout.order) == set(DASHBOARD_WIDGET_KEYS)
    assert layout.visible == layout.order


def test_normalize_dashboard_layout_preserves_hidden_legacy_widgets() -> None:
    order, visible = normalize_dashboard_layout(
        ("clock", "statistics", "quick_actions"),
        ("clock",),
    )

    assert order[:3] == ("clock", "statistics", "quick_actions")
    assert "clock" in visible
    assert "statistics" not in visible
    assert "reminders" in visible
