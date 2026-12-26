# KARA Test Report

**Date:** 2026-12-26  
**Environment:** Windows 11, CPython 3.12.10, repository-local `.venv`  
**Product version:** 0.1.0

## Commands

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m mypy
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m kara --check
```

## Results

| Check | Result |
|---|---|
| pytest | 203 passed, 0 failed, 0 skipped |
| Line coverage | 82% (`kara`) |
| Ruff | passed |
| mypy | passed (`src`, 130 files) |
| pip check | no broken requirements |
| `python -m kara --check` | exit 0 |
| Frozen `KARA.exe --check` | exit 0 |
| Silent install, installed `--check`, uninstall | exit 0 |

Collected tests by suite:

| Suite | Tests |
|---|---:|
| unit | 76 |
| gui | 81 |
| integration | 45 |
| performance | 1 |
| **Total** | **203** |

## What the suites cover

- Domain validation for contacts, notes, reminders, preferences, shortcuts, backup, and lock policy.
- SQLite repositories, profile isolation, migrations, import/export transactions, backup/restore, and preference recovery.
- GUI workflows for the RTL shell, dashboard, contacts, notes, reminders, settings, messages, tray/mini/quick-note/floating-clock, and backup/security pages.
- Required dataset timings recorded in `PERFORMANCE.md`.

## Checks added with this delivery

- Lock cancel keeps the dialog rejected without requesting exit; a locked session hides the quick-note window and disables shortcuts.
- Recovery unlock is one-time, rotates the code, and cannot change or disable the lock.
- Backup inspection rejects a SQLite file that lacks the required KARA tables.
- Contact create/import requires first name, last name, and mobile; import mapping and duplicate reasons are shown in Persian.
- Notes and reminders distinguish an empty list from a search miss.
- Light-theme success, warning, and danger text meet 4.5:1 contrast on the surface color.
- Settings lock fields are split, and leaving unsaved settings asks first.
- Theme selection lives on the dashboard, applies app-wide, and is absent from settings appearance. Section titles sit on the right. Tray menu text stays dark with related icons. Sidebar labels remain complete. The assistant launcher can float in place, and the send icon is drawn as an upward paper plane.
- Reminder edit reopens the Persian calendar, and due text can use Persian numerals.
- Tray quit uses the same confirmation as the sidebar exit action.
- Closing a quick note with unsaved text asks to save, discard, or keep editing.
- Settings search matches section keywords such as «قفل», backup history shows local Persian labels, and settings export is atomic.
- Reminder search treats `%` as a literal character.
- A scheduled backup failure shows a short status without a file path.
- Periodic care notices rotate among non-sensitive prompts, skip irrelevant lock or reminder messages, pause while locked, and save an enable flag with a one-to-four hourly cadence.
- Settings sections show related icons. Assistant provider URLs and keys are validated, keys stay out of settings export, a fake transport covers connection test and chat, and the assistant page can open other sections.
- The packaged KARA logo and assistant mascot load. The sidebar launcher opens chat. Chat turns keep question/answer text, timestamps, and a divider. Send confirmation is asked once per app entry. Contact form assistant buttons sit beside fields as compact icon controls. The assistant guide saves with settings and stays out of secrets.
- Dashboard-only theme control, right-aligned section titles, readable tray menu icons, complete sidebar labels, floating assistant launcher, and the upward send icon are covered by GUI and icon tests.
- Reminder timezone and repeat fields skip assistant buttons. Note titles use a single-line field tall enough for the full text. The dashboard summary stays on one line. Backup history rows are selectable before settings are saved, and restore can use the selected row.
- About shows the repository, issues, and contact email.
- Source and frozen Alembic paths resolve, frozen startup launches the executable, and the Windows packaging sources keep a stable installer identity.
- The local Windows build produced `dist/windows/KARA-Setup-0.1.0.exe`. The frozen executable, a silent per-user install, and the installed `--check` command all exited 0. Uninstall removed the temporary program folder.

## Known gaps in test evidence

- Native desktop verification in this session used offscreen Qt rendering because `QT_QPA_PLATFORM=offscreen` was set. Automated GUI tests ran in that environment.
- Holiday calendars, FTS5, OS-global shortcuts, `.xls`, portable packaging, signed installers, and at-rest encryption are unimplemented and untested as product features.
