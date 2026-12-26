"""Right-to-left sidebar navigation for the main window."""

from dataclasses import dataclass

from PySide6.QtCore import QByteArray, QEasingCurve, QPoint, QPropertyAnimation, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPixmap, QResizeEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from kara.presentation.branding import load_assistant_pixmap, load_brand_pixmap
from kara.presentation.design_system import DARK_TOKENS, LIGHT_TOKENS, ThemeTokens
from kara.presentation.icons import action_icon, navigation_icon


@dataclass(frozen=True, slots=True)
class NavigationItem:
    """Stable section identifier and Persian display label."""

    key: str
    label: str


NAVIGATION_ITEMS = (
    NavigationItem("dashboard", "داشبورد"),
    NavigationItem("contacts", "مخاطبین"),
    NavigationItem("notes", "یادداشت‌ها"),
    NavigationItem("reminders", "یادآوری‌ها"),
    NavigationItem("assistant", "دستیار"),
    NavigationItem("settings", "تنظیمات"),
)


class NavItemButton(QPushButton):
    """Checkable RTL navigation row with a trailing icon and right-aligned label."""

    def __init__(self, item: NavigationItem, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.section_key = item.key
        self.setObjectName("NavItem")
        self.setCheckable(True)
        self.setAccessibleName(item.label)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setProperty("active", False)
        self.setMinimumHeight(48)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        layout = QHBoxLayout(self)
        # Physical left-to-right keeps the section icon on the right edge in this
        # RTL shell; Qt mirrors an explicit RightToLeft box on RTL widgets.
        layout.setDirection(QHBoxLayout.Direction.LeftToRight)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(8)

        self.icon_label = QLabel()
        self.icon_label.setObjectName("NavItemIcon")
        self.icon_label.setFixedSize(20, 20)
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.text_label = QLabel(item.label)
        self.text_label.setObjectName("NavItemLabel")
        self.text_label.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.text_label.setAlignment(
            Qt.AlignmentFlag.AlignRight
            | Qt.AlignmentFlag.AlignAbsolute
            | Qt.AlignmentFlag.AlignVCenter
        )
        self.text_label.setWordWrap(False)
        self.text_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.text_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(self.icon_label)
        layout.addWidget(self.text_label, 1)
        self.refresh_label_fit()

    def refresh_label_fit(self) -> None:
        """Keep the full Persian label visible inside the current button width."""
        metrics = self.text_label.fontMetrics()
        needed = metrics.horizontalAdvance(self.text_label.text()) + 12
        available = max(72, self.width() - 50) if self.width() > 0 else needed
        self.text_label.setMinimumWidth(min(needed, available) if self.width() > 0 else needed)
        self.text_label.setMinimumHeight(metrics.height() + 6)

    def set_icon_pixmap(self, pixmap: QPixmap) -> None:
        """Replace the section icon."""
        self.icon_label.setPixmap(pixmap)


class ExitButton(QPushButton):
    """Distinct sidebar action that leaves the application after confirmation."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("ExitAction")
        self.setAccessibleName("خروج از برنامه")
        self.setToolTip("خروج از کارا")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(48)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)

        layout = QHBoxLayout(self)
        layout.setDirection(QHBoxLayout.Direction.LeftToRight)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(8)

        self.icon_label = QLabel()
        self.icon_label.setObjectName("ExitItemIcon")
        self.icon_label.setFixedSize(20, 20)
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.text_label = QLabel("خروج")
        self.text_label.setObjectName("ExitItemLabel")
        self.text_label.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.text_label.setAlignment(
            Qt.AlignmentFlag.AlignRight
            | Qt.AlignmentFlag.AlignAbsolute
            | Qt.AlignmentFlag.AlignVCenter
        )
        self.text_label.setWordWrap(False)
        self.text_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.text_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(self.icon_label)
        layout.addWidget(self.text_label, 1)

    def set_icon_pixmap(self, pixmap: QPixmap) -> None:
        """Replace the exit icon."""
        self.icon_label.setPixmap(pixmap)
        self.setIcon(QIcon())
        self.setIconSize(QSize(0, 0))


class AssistantLauncher(QPushButton):
    """Bottom-right sidebar control that opens the assistant workspace."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("AssistantLauncher")
        self.setAccessibleName("گفت‌وگو با دستیار هوشمند")
        self.setToolTip("گفت‌وگو با دستیار کارا")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(92, 92)
        self.setFlat(True)
        pixmap = load_assistant_pixmap(84)
        if not pixmap.isNull():
            self.setIcon(pixmap)
            self.setIconSize(QSize(84, 84))


class AssistantLauncherHost(QWidget):
    """Hold the assistant launcher and float it gently in place."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("AssistantLauncherHost")
        self.setFixedSize(100, 112)
        self.button = AssistantLauncher(self)
        self.button.move(4, 10)
        self._animation = QPropertyAnimation(self.button, QByteArray(b"pos"), self)
        self._animation.setDuration(1800)
        self._animation.setStartValue(QPoint(4, 14))
        self._animation.setKeyValueAt(0.5, QPoint(4, 4))
        self._animation.setEndValue(QPoint(4, 14))
        self._animation.setEasingCurve(QEasingCurve.Type.InOutSine)
        self._animation.setLoopCount(-1)
        self.set_floating(True)

    def set_floating(self, enabled: bool) -> None:
        """Start or stop the in-place floating motion."""
        if enabled:
            if self._animation.state() != QPropertyAnimation.State.Running:
                self._animation.start()
            return
        self._animation.stop()
        self.button.move(4, 10)

    def is_floating(self) -> bool:
        """Return whether the launcher is currently animating in place."""
        return self._animation.state() == QPropertyAnimation.State.Running


class SidebarWidget(QFrame):
    """Keyboard-accessible navigation buttons with a single active section."""

    section_selected = Signal(str)
    exit_requested = Signal()
    assistant_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Sidebar")
        self.setFixedWidth(232)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self._buttons: dict[str, NavItemButton] = {}
        self._current_section: str | None = None
        self._icon_color = "#1E293B"
        self._icon_active_color = "#2563EB"
        self._exit_icon_color = "#FFFFFF"

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 22, 14, 18)
        layout.setSpacing(8)
        layout.setAlignment(Qt.AlignmentFlag.AlignRight)

        brand_row = QWidget()
        brand_row.setObjectName("BrandRow")
        brand_row.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        brand_layout = QHBoxLayout(brand_row)
        brand_layout.setDirection(QHBoxLayout.Direction.LeftToRight)
        brand_layout.setContentsMargins(4, 0, 4, 0)
        brand_layout.setSpacing(10)

        self.brand_icon = QLabel()
        self.brand_icon.setObjectName("AppBrandIcon")
        self.brand_icon.setFixedSize(36, 36)
        self.brand_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand_pixmap = load_brand_pixmap(36)
        if not brand_pixmap.isNull():
            self.brand_icon.setPixmap(brand_pixmap)
        brand = QLabel("دستیار رومیزی")
        brand.setObjectName("AppBrand")
        brand.setAccessibleName("دستیار رومیزی")
        brand.setWordWrap(True)
        brand.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        brand.setAlignment(
            Qt.AlignmentFlag.AlignRight
            | Qt.AlignmentFlag.AlignAbsolute
            | Qt.AlignmentFlag.AlignVCenter
        )
        brand_layout.addWidget(self.brand_icon)
        brand_layout.addWidget(brand, 1)
        layout.addWidget(brand_row)
        layout.addSpacing(22)

        for item in NAVIGATION_ITEMS:
            button = NavItemButton(item)
            button.clicked.connect(lambda _checked=False, section=item.key: self._select(section))
            self._buttons[item.key] = button
            layout.addWidget(button)

        layout.addSpacing(10)
        self.exit_button = ExitButton()
        self.exit_button.clicked.connect(self.exit_requested.emit)
        layout.addWidget(self.exit_button)
        layout.addStretch(1)
        self.assistant_host = AssistantLauncherHost()
        self.assistant_launcher = self.assistant_host.button
        self.assistant_launcher.clicked.connect(self.assistant_requested.emit)
        layout.addWidget(self.assistant_host, 0, Qt.AlignmentFlag.AlignHCenter)
        self.refresh_icons()
        self.set_active_section("dashboard")

    def set_sidebar_width(self, width: int) -> None:
        """Apply a validated sidebar width in pixels."""
        self.setFixedWidth(width)
        for button in self._buttons.values():
            button.refresh_label_fit()

    def set_animations_enabled(self, enabled: bool) -> None:
        """Enable or pause the floating assistant launcher motion."""
        self.assistant_host.set_floating(enabled)

    def resizeEvent(self, event: QResizeEvent) -> None:
        """Refit navigation labels after the sidebar width changes."""
        super().resizeEvent(event)
        for button in self._buttons.values():
            button.refresh_label_fit()

    def refresh_icons(self, color: str | None = None, active_color: str | None = None) -> None:
        """Redraw section icons for the current theme colors."""
        if color is not None:
            self._icon_color = color
        if active_color is not None:
            self._icon_active_color = active_color
        for key, button in self._buttons.items():
            active = button.property("active") is True
            tint = self._icon_active_color if active else self._icon_color
            button.set_icon_pixmap(navigation_icon(key, tint))
        self.exit_button.set_icon_pixmap(action_icon("logout", self._exit_icon_color, 18))

    def refresh_theme_icons(self, tokens: ThemeTokens, mode: object = None) -> None:
        """Redraw navigation and exit icons for the resolved theme."""
        del mode
        surface = QColor(tokens.surface)
        dark = surface.isValid() and surface.lightness() < 128
        self._exit_icon_color = DARK_TOKENS.background if dark else LIGHT_TOKENS.surface
        self.refresh_icons(tokens.text, tokens.primary)

    @property
    def current_section(self) -> str:
        """Return the active navigation section key."""
        return self._current_section or "dashboard"

    def button_for(self, section: str) -> NavItemButton:
        """Return a section button, raising ``KeyError`` for unknown sections."""
        return self._buttons[section]

    def set_active_section(self, section: str) -> None:
        """Set the checked state and accessible active property for a section."""
        if section not in self._buttons:
            raise KeyError(f"Unknown navigation section: {section}")
        self._current_section = section
        for key, button in self._buttons.items():
            active = key == section
            button.setChecked(active)
            button.setProperty("active", active)
            button.style().unpolish(button)
            button.style().polish(button)
        self.refresh_icons()

    def _select(self, section: str) -> None:
        self.set_active_section(section)
        self.section_selected.emit(section)
