# KARA Requirements Baseline

**Status:** Living product baseline. Phases 1–12 are implemented and validated. Implementation status and approved deferrals are tracked in `ROADMAP.md`.  
**Product:** KARA (کارا), an offline-first professional desktop assistant.

## 1. Product and platform

- Primary platform: Windows 10/11. Future targets: Linux distributions and macOS.
- Runtime: Python 3.12 or newer when supported by pinned dependencies; PySide6 / Qt 6.
- Persistence: local SQLite through SQLAlchemy 2.x and Alembic migrations.
- Primary experience: Persian language, correct RTL layout and mixed-direction text; international contacts and explicit timezone behavior must also work.
- No mandatory network, cloud service, or portable package. Daily use stays offline. A Windows installer may be published for download; installing it must not require a cloud account. An optional assistant may use a user-supplied provider key and must leave the offline workflow intact when disabled. The assistant uses a profile-owned guide and a non-sensitive app snapshot; it does not receive private records unless the user sends that text.
- Application profiles are local KARA identities, not aliases for OS user accounts.

## 2. Functional baseline by module

### Dashboard and calendar

Provide a welcome/dashboard view with live digital clock, Persian and Gregorian date, weekday, configurable numerals/12- or 24-hour time/seconds, statistics, favorites, recent items, pinned notes, reminders, quick actions, and global search entry. Widgets can be hidden and reordered, with layout persistence and reset. Date conversion uses `jdatetime`; timezone is explicit and not hardcoded. Optional holidays require a reliable offline data source and licensing review.

### Contacts

CRUD, details, favorites, recently viewed, search, allowlisted sort/filter, categories, tags, configurable columns, custom fields, copying, and bulk deletion. First name, last name, and mobile number are required. Preserve entered phone formatting while deriving a country-neutral comparison form. Duplicate detection uses configurable criteria and presents candidates; never merge or overwrite silently.

### Import and export

Import CSV, XLSX, and TXT with encoding/format validation, preview, header detection, mapping, per-row validation, duplicate policy selection, detailed report, cancellation before commit, and one atomic database transaction. Mapping must include first name, last name, and mobile number. Support UTF-8/BOM, Persian/Arabic numerals, Persian text, and empty values. `.xls` is excluded unless a maintained reader is justified. Export all/selected/filtered/category results to CSV, XLSX, or TXT with selected columns, Persian-safe output, meaningful names, and overwrite confirmation.

### Notes and templates

Create/edit/search notes with title, constrained rich-text content, category, color, tags, favorite/pin/archive/trash state, and timestamps. Support standard formatting, lists, alignment, font/size/color, and links, with Vazirmatn default. Implement autosave with debounce, asynchronous persistence, shutdown handling, and recovery. Provide list/card views, sorting/filtering, duplicate/archive/trash/restore/permanent delete, and predefined plus user-managed templates.

### Reminders and activity

Create/edit/delete/complete/snooze reminders with due date/time, repeat, and notification preferences. Persian date input maps to a consistent UTC/local-time model and reminders survive restart. Record meaningful non-sensitive activity events with configurable retention.

### Search and navigation

Unified grouped search across contacts, notes, categories, and tags with keyboard navigation, matching highlights, result opening, and clear action. Use FTS5 when available and a correct fallback otherwise. Expensive work never runs on the GUI thread. Implement the specified shortcuts, conflict detection, reset, and keyboard navigation. OS-global shortcuts are out of scope unless provided by a platform adapter and explicitly enabled.

### Personalization and profiles

Settings center: general, appearance, dashboard, clock/calendar, contacts, notes, reminders, notifications, shortcuts, profiles, data, backup, security, and about. About shows the version, public repository, issue tracker, and contact email. Settings are validated, searchable, section-resettable, exportable/importable, and recover to defaults when invalid. Support light/dark/system themes, accent and background colors, font, size, density, radius, sidebar width, animations, dashboard layout, view/column choices, autosave, startup/tray behavior, and confirmations. Notification settings include an optional in-app preference and a profile-owned care-notice cadence of one to four Windows notices per hour while the app is running. Care notices stay non-sensitive, rotate among currently relevant prompts, and pause while the app is locked. Each profile has isolated preferences/layout/theme/shortcuts/display settings and clearly defined data ownership.

### Quick access and system integration

Quick note/contact/search, mini mode, floating clock, and system tray with configurable position/size/always-on-top/transparency where supported. Platform adapters must expose unsupported capabilities clearly. Startup integration and close/minimize-to-tray behavior are configurable and must not prevent a normal exit.

### Backup, recovery, security

Manual and scheduled backups, location, retention, history, validation, restore confirmation, recovery backup, and detailed reports. Use SQLite's backup API or equivalent consistent method, not an unsafe copy of a live WAL database. Optional app lock uses a modern password hash, never plaintext. Treat local lock as UI access control, not database encryption. Evaluate optional at-rest encryption separately; never claim ordinary SQLite is encrypted.

## 3. Cross-cutting quality requirements

- Presentation must not query the database or contain business rules.
- Persisted user data is never silently overwritten or irreversibly deleted.
- All filesystem paths are handled with `pathlib`; imported/exported content is validated; SQL is parameterized.
- Large imports, backups, and expensive searches are cancellable/off-thread; lists are paginated; searches are debounced.
- Database writes use transactions and maintain foreign keys.
- Logs rotate, have bounded retention, and omit note content, passwords, and unnecessary personal data.
- Theme tokens, visible keyboard focus, readable contrast, and appropriate empty/loading/error states are consistent.
- Public interfaces have type hints and docstrings. Ruff is required; mypy is applied where practical.
- Windows packaging produces one per-user installer. A later installer with the same identity upgrades the previous program files and keeps user data.

## 4. Acceptance evidence

A module is not complete based on appearance alone. Each phase must include relevant automated tests, a manual workflow check, and updated documentation. Required test families include domain/unit, SQLite repository/integration, GUI with pytest-qt, import/export, security, migration, backup/restore, calendar boundary, and performance tests. Test data must include Persian, Arabic and Persian numerals, empty/invalid values, duplicate candidates, and mixed Persian/Latin content.

Required performance dataset checks are 1,000, 10,000, and 50,000 contacts and 1,000 notes. Record timings and environment; do not claim a target without measurement. Tests must cover restart persistence, transaction interruption, database failure, malformed configuration, invalid backup, and recovery.

## 5. Out of scope until later approval

- Cloud synchronization, remote services, telemetry, and mandatory network use.
- Portable distribution, automatic in-app updates, and signed installer certificates.
- Automatic contact merge or silent replacement.
- Global OS shortcuts without a dedicated supported adapter.
- `.xls` import without a maintained reader.
- Database encryption until threat model, dependency, compatibility, and migration implications are approved.
