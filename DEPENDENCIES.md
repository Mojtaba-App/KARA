# KARA Dependencies and Support Notes

**Runtime:** CPython 3.12 on Windows 10/11. The project pins `requires-python = ">=3.12,<3.13"`.  
**Environment:** repository-local `.venv`. Do not install into the global interpreter for development work.  
**Lock file:** `requirements.lock.txt` is the validated Windows CPython 3.12.10 closure.

## Direct runtime dependencies

| Package | Pin | Role |
|---|---|---|
| PySide6 | 6.8.2.1 | Qt 6 desktop UI |
| SQLAlchemy | 2.0.38 | Persistence API |
| alembic | 1.14.1 | Schema migrations |
| jdatetime | 5.2.0 | Persian calendar conversion |
| openpyxl | 3.1.5 | XLSX import/export |
| defusedxml | 0.7.1 | Safer XML parsing for workbooks |
| tzdata | 2025.2 | IANA zones on Windows `zoneinfo` |
| argon2-cffi | 25.1.0 | Argon2id application-lock hashes |

Setuptools 75.8.0 is the build backend pin.

## Development tools

| Package | Pin |
|---|---|
| pytest | 8.3.5 |
| pytest-qt | 4.4.0 |
| pytest-cov | 6.0.0 |
| ruff | 0.9.10 |
| mypy | 1.15.0 |
| PyInstaller | 6.22.3 |

## Support boundaries

- No network service, telemetry, or cloud sync is required.
- Fonts are bundled locally (`Vazirmatn`) with the SIL Open Font License notice. The app does not download fonts.
- The packaged `KARA.webp` / `KARA.png` logo is the window, tray, and sidebar brand. `KARA_ai.png` is the assistant launcher.
- Windows startup writes a current-user Run value. Other platforms report startup as unsupported.
- Tray, tray notifications, close-to-tray, and minimize-to-tray follow Qt capability and degrade to a normal window lifecycle.
- OS-global shortcuts are not registered.
- `.xls` import is unsupported.
- Ordinary SQLite files are not encrypted. The optional app lock is UI access control only.
- Native OS file dialogs keep the host language.
- Windows delivery uses PyInstaller 6.22.3 and Inno Setup 6. The installer is a per-user setup program. Portable builds are out of scope.
- PyInstaller is a packaging tool, not a runtime dependency of the installed application.

## Upgrade notes

Update `pyproject.toml` pins and `requirements.lock.txt` together, then re-run pytest, Ruff, mypy, `pip check`, and `python -m kara --check` with the repository `.venv`.
