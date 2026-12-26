"""Validated dashboard widget layout state and its QSettings-backed editor."""

import json
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from kara.domain.preferences import DASHBOARD_WIDGET_KEYS, normalize_dashboard_layout
from kara.presentation.messages import localize_button_box

DEFAULT_WIDGET_ORDER = DASHBOARD_WIDGET_KEYS
WIDGET_LABELS = {
    "search": "جست‌وجوی سراسری",
    "clock": "ساعت و تاریخ",
    "statistics": "آمار",
    "quick_actions": "دسترسی سریع",
    "reminders": "یادآوری‌های نزدیک",
    "pinned_notes": "یادداشت‌های سنجاق‌شده",
    "favorites": "مخاطبین علاقه‌مند",
    "recent": "مخاطبین اخیر",
}


@dataclass(frozen=True, slots=True)
class DashboardLayout:
    """Widget order and visible keys for one dashboard layout."""

    order: tuple[str, ...] = DEFAULT_WIDGET_ORDER
    visible: tuple[str, ...] = DEFAULT_WIDGET_ORDER

    def __post_init__(self) -> None:
        order, visible = normalize_dashboard_layout(self.order, self.visible)
        object.__setattr__(self, "order", order)
        object.__setattr__(self, "visible", visible)
        known = set(DEFAULT_WIDGET_ORDER)
        if len(self.order) != len(known) or set(self.order) != known:
            raise ValueError("Dashboard layout order must contain each known widget once.")
        if not self.visible or not set(self.visible).issubset(known):
            raise ValueError("Dashboard layout must show at least one known widget.")
        if len(self.visible) != len(set(self.visible)):
            raise ValueError("Dashboard layout cannot repeat visible widgets.")


DEFAULT_LAYOUT = DashboardLayout()


class DashboardLayoutStore:
    """Persist dashboard layout JSON through the supplied settings interface."""

    _KEY = "dashboard/layout"

    def __init__(self, settings: QSettings) -> None:
        self._settings = settings

    def load(self) -> DashboardLayout:
        """Return a validated layout or the safe default for malformed settings."""
        raw_value = self._settings.value(self._KEY)
        if not isinstance(raw_value, str):
            return DEFAULT_LAYOUT
        try:
            document: Any = json.loads(raw_value)
            if not isinstance(document, dict) or set(document) != {"order", "visible"}:
                return DEFAULT_LAYOUT
            order = document["order"]
            visible = document["visible"]
            if not isinstance(order, list) or not isinstance(visible, list):
                return DEFAULT_LAYOUT
            if not all(isinstance(item, str) for item in order + visible):
                return DEFAULT_LAYOUT
            upgraded_order, upgraded_visible = normalize_dashboard_layout(
                tuple(order), tuple(visible)
            )
            return DashboardLayout(upgraded_order, upgraded_visible)
        except (json.JSONDecodeError, TypeError, ValueError):
            return DEFAULT_LAYOUT

    def save(self, layout: DashboardLayout) -> None:
        """Validate and store the layout as a compact JSON string."""
        validated = DashboardLayout(layout.order, layout.visible)
        self._settings.setValue(
            self._KEY,
            json.dumps(
                {"order": validated.order, "visible": validated.visible},
                ensure_ascii=False,
                separators=(",", ":"),
            ),
        )
        self._settings.sync()

    def reset(self) -> DashboardLayout:
        """Persist and return the default dashboard layout."""
        self.save(DEFAULT_LAYOUT)
        return DEFAULT_LAYOUT


class DashboardLayoutDialog(QDialog):
    """Accessible checkable widget list with explicit up/down and reset actions."""

    def __init__(self, layout: DashboardLayout, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("تنظیم چیدمان داشبورد")
        self.setMinimumWidth(460)
        self.setMinimumHeight(420)
        self._list = QListWidget()
        self._list.setAccessibleName("ترتیب و نمایش ابزارهای داشبورد")

        self.move_up_button = QPushButton("بالا")
        self.move_up_button.setAccessibleName("انتقال ابزار به بالا")
        self.move_up_button.setObjectName("SecondaryAction")
        self.move_down_button = QPushButton("پایین")
        self.move_down_button.setAccessibleName("انتقال ابزار به پایین")
        self.move_down_button.setObjectName("SecondaryAction")
        self.restore_button = QPushButton("بازگردانی پیش‌فرض")
        self.restore_button.setAccessibleName("بازگردانی چیدمان پیش‌فرض")
        self.restore_button.setObjectName("SecondaryAction")

        controls = QVBoxLayout()
        controls.addWidget(self.move_up_button)
        controls.addWidget(self.move_down_button)
        controls.addStretch(1)
        controls.addWidget(self.restore_button)

        row = QHBoxLayout()
        row.addWidget(self._list, 1)
        row.addLayout(controls)

        self._buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self._buttons.accepted.connect(self.accept)
        self._buttons.rejected.connect(self.reject)
        localize_button_box(self._buttons, accept_text="اعمال")
        self._list.itemChanged.connect(self._update_accept_state)
        self.move_up_button.clicked.connect(lambda: self._move_current(-1))
        self.move_down_button.clicked.connect(lambda: self._move_current(1))
        self.restore_button.clicked.connect(lambda: self._populate(DEFAULT_LAYOUT))

        root = QVBoxLayout(self)
        root.addLayout(row)
        root.addWidget(self._buttons)
        self._populate(layout)

    @property
    def widget_list(self) -> QListWidget:
        """Return the accessible widget list used by this dialog."""
        return self._list

    def selected_layout(self) -> DashboardLayout:
        """Build a validated layout from the current visible order in the dialog."""
        order: list[str] = []
        visible: list[str] = []
        for index in range(self._list.count()):
            item = self._list.item(index)
            key = item.data(Qt.ItemDataRole.UserRole)
            if not isinstance(key, str):
                continue
            order.append(key)
            if item.checkState() == Qt.CheckState.Checked:
                visible.append(key)
        return DashboardLayout(tuple(order), tuple(visible))

    def _populate(self, layout: DashboardLayout) -> None:
        self._list.clear()
        visible = set(layout.visible)
        for key in layout.order:
            item = QListWidgetItem(WIDGET_LABELS[key])
            item.setData(Qt.ItemDataRole.UserRole, key)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if key in visible else Qt.CheckState.Unchecked)
            self._list.addItem(item)
        self._update_accept_state()

    def _move_current(self, offset: int) -> None:
        current_row = self._list.currentRow()
        target_row = current_row + offset
        if current_row < 0 or not 0 <= target_row < self._list.count():
            return
        item = self._list.takeItem(current_row)
        self._list.insertItem(target_row, item)
        self._list.setCurrentRow(target_row)

    def _update_accept_state(self, *_arguments: object) -> None:
        has_visible_item = any(
            self._list.item(index).checkState() == Qt.CheckState.Checked
            for index in range(self._list.count())
        )
        accept_button = self._buttons.button(QDialogButtonBox.StandardButton.Ok)
        if accept_button is not None:
            accept_button.setEnabled(has_visible_item)
