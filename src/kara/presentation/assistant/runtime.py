"""Process-wide assistant controller used by dialogs created after startup."""

from __future__ import annotations

from kara.presentation.assistant.controller import AssistantController

_CONTROLLER: AssistantController | None = None


def set_assistant_controller(controller: AssistantController | None) -> None:
    """Register the active assistant controller for later dialogs."""
    global _CONTROLLER
    _CONTROLLER = controller


def current_assistant_controller() -> AssistantController | None:
    """Return the registered assistant controller, if the shell created one."""
    return _CONTROLLER
