"""In-app assistant workspace with chat, tasks, and section shortcuts."""

from __future__ import annotations

from time import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from kara.domain.assistant import (
    TASK_CHAT,
    TASK_EXTRACT,
    TASK_REWRITE,
    TASK_SORT,
    TASK_SUGGEST,
    TASK_SUMMARIZE,
)
from kara.domain.reminders import format_local_due, system_timezone_id
from kara.presentation.action_icons import apply_action_icon, current_action_colors
from kara.presentation.assistant.controller import AssistantController
from kara.presentation.design_system import ThemeTokens
from kara.presentation.flow_layout import FlowLayout, wrap_button
from kara.presentation.input_limits import limit_plain_text
from kara.presentation.messages import set_status
from kara.presentation.rtl import apply_rtl_inputs

_SECTION_BUTTONS = (
    ("dashboard", "داشبورد"),
    ("contacts", "مخاطبین"),
    ("notes", "یادداشت‌ها"),
    ("reminders", "یادآوری‌ها"),
    ("settings", "تنظیمات"),
)


class AssistantPage(QWidget):
    """RTL assistant page that can chat and jump to every main section."""

    section_requested = Signal(str)

    def __init__(
        self,
        controller: AssistantController,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("AssistantPage")
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self._controller = controller
        self._icon_text, self._icon_muted, self._icon_surface = current_action_colors()
        self._pending_prompt = ""
        self._turns: list[str] = []

        self.status_label = QLabel()
        self.status_label.setObjectName("MutedText")
        self.status_label.setWordWrap(True)
        self.history = QScrollArea()
        self.history.setObjectName("AssistantHistory")
        self.history.setWidgetResizable(True)
        self.history.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.history.setAccessibleName("گفت‌وگوی دستیار")
        self._transcript = QWidget()
        self._transcript.setObjectName("AssistantTranscript")
        self._transcript_layout = QVBoxLayout(self._transcript)
        self._transcript_layout.setContentsMargins(8, 8, 8, 8)
        self._transcript_layout.setSpacing(10)
        self._transcript_layout.addStretch(1)
        self.history.setWidget(self._transcript)
        self.input = QPlainTextEdit()
        self.input.setObjectName("AssistantInput")
        self.input.setPlaceholderText("پرسش یا متن را بنویسید…")
        self.input.setAccessibleName("ورودی دستیار")
        self.input.setFixedHeight(88)
        limit_plain_text(self.input, 8_000)
        self.task_selector = QComboBox()
        for task in (
            TASK_CHAT,
            TASK_SUGGEST,
            TASK_REWRITE,
            TASK_SORT,
            TASK_SUMMARIZE,
            TASK_EXTRACT,
        ):
            self.task_selector.addItem(controller.task_label(task), task)
        self.send_button = QPushButton()
        self.send_button.setObjectName("AssistantSendButton")
        self.send_button.setAccessibleName("ارسال")
        self.send_button.setToolTip("ارسال")
        self.send_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.send_button.setFixedSize(42, 42)
        self.clear_button = QPushButton("پاک کردن گفت‌وگو")
        self.clear_button.setObjectName("SecondaryAction")
        wrap_button(self.clear_button)
        self.settings_button = QPushButton("تنظیم اتصال")
        self.settings_button.setObjectName("SecondaryAction")
        wrap_button(self.settings_button)

        nav = FlowLayout(spacing=8)
        self._section_buttons: dict[str, QPushButton] = {}
        for key, label in _SECTION_BUTTONS:
            button = QPushButton(label)
            button.setObjectName("SecondaryAction")
            wrap_button(button)
            button.clicked.connect(
                lambda _checked=False, section=key: self.section_requested.emit(section)
            )
            nav.addWidget(button)
            self._section_buttons[key] = button

        actions = QHBoxLayout()
        actions.addWidget(self.task_selector)
        actions.addWidget(self.send_button)
        actions.addWidget(self.clear_button)
        actions.addWidget(self.settings_button)
        actions.addStretch(1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        hint = QLabel(
            "دستیار به همه بخش‌ها دسترسی دارد. ارسال متن در هر ورود به برنامه یک‌بار تأیید می‌شود."
        )
        hint.setWordWrap(True)
        hint.setObjectName("MutedText")
        hint.setAlignment(
            Qt.AlignmentFlag.AlignRight
            | Qt.AlignmentFlag.AlignAbsolute
            | Qt.AlignmentFlag.AlignVCenter
        )
        layout.addWidget(hint)
        layout.addLayout(nav)
        layout.addWidget(self.history, 1)
        layout.addLayout(actions)
        layout.addWidget(self.input)
        layout.addWidget(self.status_label)
        apply_rtl_inputs(self)
        self.send_button.clicked.connect(self._send)
        self.clear_button.clicked.connect(self.clear_transcript)
        self.settings_button.clicked.connect(lambda: self.section_requested.emit("settings"))
        self._controller.finished.connect(self._on_finished)
        self._controller.failed.connect(self._on_failed)
        self._controller.busy_changed.connect(self._on_busy)
        self.refresh_action_icons()
        self.refresh_status()

    def transcript_text(self) -> str:
        """Return the visible conversation as plain text for tests and copy."""
        return "\n".join(self._turns)

    def clear_transcript(self) -> None:
        """Remove every conversation turn from the scrollable history."""
        self._turns.clear()
        while self._transcript_layout.count() > 1:
            item = self._transcript_layout.takeAt(0)
            widget = item.widget() if item is not None else None
            if widget is not None:
                widget.deleteLater()

    def refresh_status(self) -> None:
        """Show whether the assistant is configured for the active profile."""
        if self._controller.service.is_ready(self._controller.profile_id):
            set_status(self.status_label, "دستیار آماده است.", "success")
            return
        set_status(
            self.status_label,
            "برای استفاده، اتصال را در تنظیمات دستیار کامل کنید.",
            "warning",
        )

    def refresh_action_icons(self, tokens: ThemeTokens | None = None) -> None:
        if tokens is not None:
            self._icon_text = tokens.text
            self._icon_muted = tokens.muted
            self._icon_surface = tokens.surface
        apply_action_icon(
            self.send_button,
            "send",
            text=self._icon_text,
            muted=self._icon_muted,
            surface=self._icon_surface,
            size=18,
        )
        for button, icon_name in (
            (self.clear_button, "trash"),
            (self.settings_button, "settings"),
        ):
            apply_action_icon(
                button,
                icon_name,
                text=self._icon_text,
                muted=self._icon_muted,
                surface=self._icon_surface,
            )
        for button in self._section_buttons.values():
            apply_action_icon(
                button,
                "view",
                text=self._icon_text,
                muted=self._icon_muted,
                surface=self._icon_surface,
            )

    def _send(self) -> None:
        text = self.input.toPlainText().strip()
        if not text:
            set_status(self.status_label, "متنی برای ارسال نیست.", "warning")
            return
        task = str(self.task_selector.currentData() or TASK_CHAT)
        if self._controller.run_task(self, task, text, section="دستیار"):
            self._pending_prompt = text

    def _on_finished(self, result: str) -> None:
        prompt = self._pending_prompt
        if prompt:
            self._append_turn(prompt, result)
            self.input.clear()
            self._pending_prompt = ""
        self.refresh_status()

    def _on_failed(self, message: str) -> None:
        self._pending_prompt = ""
        set_status(self.status_label, message, "error")

    def _on_busy(self, busy: bool) -> None:
        self.send_button.setEnabled(not busy)
        if busy:
            set_status(self.status_label, "در حال دریافت پاسخ…", "warning")

    def _append_turn(self, prompt: str, result: str) -> None:
        stamp = self._stamp()
        turn = QFrame()
        turn.setObjectName("AssistantTurn")
        layout = QVBoxLayout(turn)
        layout.setContentsMargins(0, 0, 0, 8)
        layout.setSpacing(8)
        layout.addWidget(self._bubble("شما", prompt, stamp, "question"))
        layout.addWidget(self._bubble("دستیار", result, stamp, "answer"))
        divider = QFrame()
        divider.setObjectName("AssistantTurnDivider")
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setFixedHeight(1)
        layout.addWidget(divider)
        index = max(self._transcript_layout.count() - 1, 0)
        self._transcript_layout.insertWidget(index, turn)
        self._turns.append(f"شما: {prompt}")
        self._turns.append(f"دستیار: {result}")
        self._turns.append(stamp)
        QTimer.singleShot(0, self._scroll_to_end)

    def _bubble(self, role: str, text: str, stamp: str, kind: str) -> QFrame:
        bubble = QFrame()
        bubble.setObjectName("AssistantBubble")
        bubble.setProperty("kind", kind)
        bubble.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        layout = QVBoxLayout(bubble)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(4)
        header = QHBoxLayout()
        title = QLabel(role)
        title.setObjectName("AssistantBubbleRole")
        time_label = QLabel(stamp)
        time_label.setObjectName("MutedText")
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(time_label)
        body = QLabel(text)
        body.setObjectName("AssistantBubbleBody")
        body.setWordWrap(True)
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addLayout(header)
        layout.addWidget(body)
        return bubble

    def _stamp(self) -> str:
        prefs = self._controller.service.snapshot(self._controller.profile_id)
        timezone_id = prefs.clock_timezone.strip() or system_timezone_id()
        return format_local_due(
            int(time()),
            timezone_id,
            persian_calendar=True,
            persian_numerals=prefs.clock_persian_numerals,
        )

    def _scroll_to_end(self) -> None:
        bar = self.history.verticalScrollBar()
        bar.setValue(bar.maximum())
