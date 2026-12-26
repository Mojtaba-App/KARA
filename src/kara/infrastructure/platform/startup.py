"""Startup-at-login adapter with explicit unsupported-platform reporting."""

from __future__ import annotations

import sys
from dataclasses import dataclass
from typing import Protocol

from kara.core.resources import is_frozen

STARTUP_VALUE_NAME = "KARA"


@dataclass(frozen=True, slots=True)
class StartupCapability:
    """Whether the current platform can register a login startup entry."""

    supported: bool
    reason: str | None = None


class StartupAdapter(Protocol):
    """Port for enabling or disabling application startup with the OS session."""

    def capability(self) -> StartupCapability:
        """Report whether startup registration is available."""

    def is_enabled(self) -> bool:
        """Return whether a startup entry currently exists."""

    def set_enabled(self, enabled: bool, command: str) -> None:
        """Create or remove the startup entry."""


class MemoryStartupStore:
    """In-memory startup store used by tests and unsupported platforms."""

    def __init__(self) -> None:
        self.command: str | None = None

    def read(self) -> str | None:
        return self.command

    def write(self, command: str) -> None:
        self.command = command

    def clear(self) -> None:
        self.command = None


class UnsupportedStartupAdapter:
    """Adapter that reports startup integration as unavailable."""

    def __init__(self, reason: str) -> None:
        self._reason = reason

    def capability(self) -> StartupCapability:
        return StartupCapability(supported=False, reason=self._reason)

    def is_enabled(self) -> bool:
        return False

    def set_enabled(self, enabled: bool, command: str) -> None:
        del enabled, command
        raise RuntimeError(self._reason)


class WindowsStartupAdapter:
    """Register KARA in the current-user Windows Run key."""

    def __init__(self, store: MemoryStartupStore | None = None) -> None:
        self._store = store

    def capability(self) -> StartupCapability:
        if sys.platform != "win32" and self._store is None:
            return StartupCapability(
                supported=False,
                reason="Startup registration is implemented for Windows.",
            )
        return StartupCapability(supported=True)

    def is_enabled(self) -> bool:
        if not self.capability().supported:
            return False
        return self._read() is not None

    def set_enabled(self, enabled: bool, command: str) -> None:
        capability = self.capability()
        if not capability.supported:
            raise RuntimeError(capability.reason or "Startup registration is unavailable.")
        if enabled:
            if not command.strip():
                raise ValueError("Startup command must not be empty.")
            self._write(command)
            return
        self._clear()

    def _read(self) -> str | None:
        if self._store is not None:
            return self._store.read()
        import winreg

        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Run",
            ) as key:
                value, _kind = winreg.QueryValueEx(key, STARTUP_VALUE_NAME)
        except FileNotFoundError:
            return None
        except OSError:
            return None
        return value if isinstance(value, str) and value else None

    def _write(self, command: str) -> None:
        if self._store is not None:
            self._store.write(command)
            return
        import winreg

        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0,
            winreg.KEY_SET_VALUE,
        ) as key:
            winreg.SetValueEx(key, STARTUP_VALUE_NAME, 0, winreg.REG_SZ, command)

    def _clear(self) -> None:
        if self._store is not None:
            self._store.clear()
            return
        import winreg

        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Run",
                0,
                winreg.KEY_SET_VALUE,
            ) as key:
                winreg.DeleteValue(key, STARTUP_VALUE_NAME)
        except FileNotFoundError:
            return
        except OSError:
            return


def create_startup_adapter() -> StartupAdapter:
    """Return the Windows adapter or an unsupported reporter."""
    if sys.platform == "win32":
        return WindowsStartupAdapter()
    return UnsupportedStartupAdapter("Startup registration is implemented for Windows.")


def default_startup_command() -> str:
    """Return a quoted launch command for the installed app or the source interpreter."""
    executable = sys.executable
    if is_frozen():
        return f'"{executable}"'
    return f'"{executable}" -m kara'
