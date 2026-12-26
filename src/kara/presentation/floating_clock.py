"""Always-available floating Persian clock window."""

from PySide6.QtCore import QByteArray, QSettings, Qt, QTimer
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from kara.presentation.branding import apply_widget_icon
from kara.presentation.dashboard.clock import ClockPreferences, DashboardClockService


class FloatingClockWindow(QWidget):
    """Compact clock surface with persisted position and optional always-on-top."""

    def __init__(
        self,
        settings: QSettings,
        parent: QWidget | None = None,
        *,
        preferences: ClockPreferences | None = None,
        always_on_top: bool = True,
        opacity: float = 0.96,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("FloatingClockWindow")
        self.setWindowTitle("ساعت کارا")
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        apply_widget_icon(self)
        self._settings = settings
        self._service = DashboardClockService()
        self._preferences = preferences or ClockPreferences()
        self.apply_window_options(always_on_top=always_on_top, opacity=opacity)

        self.time_label = QLabel()
        self.time_label.setObjectName("FloatingClockTime")
        self.time_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.date_label = QLabel()
        self.date_label.setObjectName("DashboardDate")
        self.date_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.addWidget(self.time_label)
        layout.addWidget(self.date_label)
        self.setMinimumSize(220, 120)
        self.resize(280, 150)

        geometry = settings.value("floating_clock/geometry")
        if isinstance(geometry, QByteArray) and not geometry.isEmpty():
            self.restoreGeometry(geometry)

        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self.refresh)
        self.refresh()
        self._timer.start()

    def apply_window_options(self, *, always_on_top: bool, opacity: float) -> None:
        """Apply always-on-top and transparency within a safe opacity range."""
        flags = Qt.WindowType.Tool | Qt.WindowType.WindowTitleHint
        flags |= Qt.WindowType.WindowCloseButtonHint
        if always_on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        was_visible = self.isVisible()
        self.setWindowFlags(flags)
        self.setWindowOpacity(min(1.0, max(0.45, opacity)))
        if was_visible:
            self.show()

    def set_preferences(self, preferences: ClockPreferences) -> None:
        """Replace clock display options and refresh immediately."""
        self._preferences = preferences
        self.refresh()

    def refresh(self) -> None:
        """Render the current local clock snapshot."""
        display = self._service.display(self._preferences)
        self.time_label.setText(display.time_text)
        self.date_label.setText(f"{display.weekday_text}  {display.persian_date_text}")

    def closeEvent(self, event: QCloseEvent) -> None:
        """Persist the floating clock position without quitting the application."""
        self._settings.setValue("floating_clock/geometry", self.saveGeometry())
        self._settings.sync()
        super().closeEvent(event)
