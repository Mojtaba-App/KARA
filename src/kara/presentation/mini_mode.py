"""Compact mini-mode window with clock, counts, and restore actions."""

from PySide6.QtCore import QByteArray, QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QCloseEvent, QResizeEvent
from PySide6.QtWidgets import QBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from kara.presentation.branding import apply_widget_icon
from kara.presentation.dashboard.clock import ClockPreferences, DashboardClockService


class MiniModeWindow(QWidget):
    """Small always-available shell for clock, due reminders, and restore."""

    restore_requested = Signal()
    quick_note_requested = Signal()
    floating_clock_requested = Signal()

    def __init__(
        self,
        settings: QSettings,
        parent: QWidget | None = None,
        *,
        preferences: ClockPreferences | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("MiniModeWindow")
        self.setWindowTitle("کارا کوچک")
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        apply_widget_icon(self)
        self._settings = settings
        self._service = DashboardClockService()
        self._preferences = preferences or ClockPreferences()
        self._restore_on_close = True

        self.time_label = QLabel()
        self.time_label.setObjectName("MiniClockTime")
        self.time_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.time_label.setWordWrap(True)
        self.summary_label = QLabel("آماده")
        self.summary_label.setObjectName("MutedText")
        self.summary_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.summary_label.setWordWrap(True)
        self.restore_button = QPushButton("بازگشت به پنجره اصلی")
        self.restore_button.setObjectName("PrimaryAction")
        self.note_button = QPushButton("یادداشت سریع")
        self.note_button.setObjectName("SecondaryAction")
        self.clock_button = QPushButton("ساعت شناور")
        self.clock_button.setObjectName("SecondaryAction")
        self.restore_button.clicked.connect(self.restore_requested.emit)
        self.note_button.clicked.connect(self.quick_note_requested.emit)
        self.clock_button.clicked.connect(self.floating_clock_requested.emit)

        self._actions = QBoxLayout(QBoxLayout.Direction.RightToLeft)
        self._actions.addWidget(self.restore_button)
        self._actions.addWidget(self.note_button)
        self._actions.addWidget(self.clock_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)
        layout.addWidget(self.time_label)
        layout.addWidget(self.summary_label)
        layout.addLayout(self._actions)
        self.setMinimumSize(300, 200)
        self.resize(420, 220)
        self._sync_action_direction()

        geometry = settings.value("mini_mode/geometry")
        if isinstance(geometry, QByteArray) and not geometry.isEmpty():
            self.restoreGeometry(geometry)

        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self.refresh)
        self.refresh()
        self._timer.start()

    def set_preferences(self, preferences: ClockPreferences) -> None:
        """Replace clock display options."""
        self._preferences = preferences
        self.refresh()

    def set_summary(self, text: str) -> None:
        """Show a short non-sensitive status line."""
        self.summary_label.setText(text)

    def prepare_shutdown(self) -> None:
        """Skip restoring the main window when the application is exiting."""
        self._restore_on_close = False

    def refresh(self) -> None:
        """Update the compact clock."""
        self.time_label.setText(self._service.display(self._preferences).time_text)

    def resizeEvent(self, event: QResizeEvent) -> None:
        """Stack action buttons when the mini window is narrow."""
        super().resizeEvent(event)
        self._sync_action_direction()

    def _sync_action_direction(self) -> None:
        direction = (
            QBoxLayout.Direction.TopToBottom
            if self.width() < 400
            else QBoxLayout.Direction.RightToLeft
        )
        if self._actions.direction() != direction:
            self._actions.setDirection(direction)

    def closeEvent(self, event: QCloseEvent) -> None:
        """Persist mini-mode geometry and return to the main window."""
        self._settings.setValue("mini_mode/geometry", self.saveGeometry())
        self._settings.sync()
        if self._restore_on_close:
            self.restore_requested.emit()
        super().closeEvent(event)
