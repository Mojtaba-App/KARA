"""Background worker for assistant provider calls."""

from __future__ import annotations

from PySide6.QtCore import QObject, QRunnable, Signal

from kara.application.assistant.service import AssistantService
from kara.domain.assistant import AssistantValidationError
from kara.presentation.user_errors import persian_user_error


class AssistantWorkerSignals(QObject):
    """Signals emitted by one assistant request."""

    succeeded = Signal(str)
    failed = Signal(str)
    finished = Signal()


class AssistantTaskWorker(QRunnable):
    """Run one assistant task off the GUI thread."""

    def __init__(
        self,
        service: AssistantService,
        profile_id: str,
        task: str,
        text: str,
        *,
        section: str = "",
        app_context: str = "",
        connection_test: bool = False,
    ) -> None:
        super().__init__()
        self._service = service
        self._profile_id = profile_id
        self._task = task
        self._text = text
        self._section = section
        self._app_context = app_context
        self._connection_test = connection_test
        self.signals = AssistantWorkerSignals()

    def run(self) -> None:
        try:
            if self._connection_test:
                result = self._service.test_connection(self._profile_id)
            else:
                result = self._service.run_task(
                    self._profile_id,
                    self._task,
                    self._text,
                    section=self._section,
                    app_context=self._app_context,
                )
        except (AssistantValidationError, ValueError) as exc:
            self.signals.failed.emit(persian_user_error(exc))
        except Exception:
            self.signals.failed.emit("اجرای دستیار ناموفق بود.")
        else:
            self.signals.succeeded.emit(result)
        finally:
            self.signals.finished.emit()
