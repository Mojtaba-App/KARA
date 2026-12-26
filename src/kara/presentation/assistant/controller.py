"""Shared assistant actions for the workspace and input fields."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, QThreadPool, Signal
from PySide6.QtWidgets import QWidget

from kara.application.assistant.service import AssistantService
from kara.domain.assistant import TASK_LABELS
from kara.presentation.assistant.workers import AssistantTaskWorker
from kara.presentation.messages import ask_confirm, show_warning


class AssistantController(QObject):
    """Own the active assistant service and serialize in-flight requests."""

    finished = Signal(str)
    failed = Signal(str)
    busy_changed = Signal(bool)

    def __init__(
        self,
        service: AssistantService,
        profile_id: str,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._service = service
        self._profile_id = profile_id
        self._busy = False
        self._worker: AssistantTaskWorker | None = None
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._send_confirmed = False
        self._context_provider: Callable[[], str] = lambda: ""

    @property
    def service(self) -> AssistantService:
        return self._service

    @property
    def profile_id(self) -> str:
        return self._profile_id

    @property
    def busy(self) -> bool:
        return self._busy

    def set_context_provider(self, provider: Callable[[], str]) -> None:
        """Supply a non-sensitive snapshot of the current app state."""
        self._context_provider = provider

    def bind_profile(self, profile_id: str) -> None:
        self._profile_id = profile_id
        self._send_confirmed = False

    def shutdown(self) -> None:
        """Wait for any in-flight assistant request before the window closes."""
        self._pool.waitForDone(5_000)
        self._worker = None

    def confirm_send(self, parent: QWidget, preview: str) -> bool:
        prefs = self._service.snapshot(self._profile_id)
        if not prefs.assistant_confirm_send:
            return True
        if self._send_confirmed:
            return True
        snippet = preview.strip().replace("\n", " ")
        if len(snippet) > 180:
            snippet = f"{snippet[:177]}…"
        accepted = ask_confirm(
            parent,
            "ارسال به دستیار",
            f"در این ورود به برنامه، متن به ارائه‌کننده فرستاده می‌شود. ادامه می‌دهید؟\n\n{snippet}",
            accept_text="ارسال",
            reject_text="انصراف",
        )
        if accepted:
            self._send_confirmed = True
        return accepted

    def run_task(
        self,
        parent: QWidget,
        task: str,
        text: str,
        *,
        section: str = "",
        connection_test: bool = False,
    ) -> bool:
        if self._busy:
            show_warning(parent, "دستیار مشغول است", "صبر کنید تا درخواست فعلی تمام شود.")
            return False
        if not connection_test and not self.confirm_send(parent, text):
            return False
        self._set_busy(True)
        worker = AssistantTaskWorker(
            self._service,
            self._profile_id,
            task,
            text,
            section=section,
            app_context=self._context_provider(),
            connection_test=connection_test,
        )
        worker.signals.succeeded.connect(self.finished.emit)
        worker.signals.failed.connect(self.failed.emit)
        worker.signals.finished.connect(lambda: self._set_busy(False))
        self._worker = worker
        self._pool.start(worker)
        return True

    def task_label(self, task: str) -> str:
        return TASK_LABELS.get(task, "دستیار")

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        self.busy_changed.emit(busy)
