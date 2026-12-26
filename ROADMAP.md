# KARA Development Roadmap

**Status:** Phases 1–12 are implemented and validated. Packaging remains deferred until explicitly requested.  
**Initial inspection:** `KARA` was empty; Python 3.12.10 and pip 25.0 were available. The folder was not a Git repository.  
**Development environment:** repository-local `.venv` using CPython 3.12.10; `.venv/` is ignored. Dependencies and tools are pinned in `pyproject.toml` and `requirements.lock.txt`.

## Phase gates

Each phase is a gate, not a promise that the next phase starts automatically. At phase end: run targeted static analysis/tests, run the app where applicable, manually verify user workflows, fix regressions, update docs, and report actual test counts and known issues. Do not mark unfinished behavior complete.

## Phase 0 — Requirements and architecture (complete)

**Deliverables:** `REQUIREMENTS.md`, `ARCHITECTURE.md`, `DATABASE_DESIGN.md`, `SECURITY.md`, and this roadmap. The user approved proceeding with the shared profile-scoped SQLite architecture.  
**Dependencies added:** None.

## Phase 1 — Project foundation (complete)

Implemented the `src/kara` package, pinned project/dev dependencies, local virtual environment guidance, Ruff/pytest/mypy configuration, Qt entry point, startup check, structured JSON configuration and non-destructive recovery, Qt app paths, bounded rotating logs, typed startup errors, SQLAlchemy SQLite engine/session factory, and Alembic migration infrastructure with the first global metadata migration. The Phase 1 window is a small startup shell; the real navigation/design foundation is Phase 2. Profile-owned tables are intentionally not present yet.

**Validation commands (all executed with `.venv`):**

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m mypy
.\.venv\Scripts\python.exe -m kara --check
```

**Latest results:** 10 tests passed, 0 failed, 0 skipped; line coverage is 73%. Ruff and mypy passed. The startup health check exited successfully.

## Phase 2 — UI foundation (complete)

Implemented the RTL main window, working sidebar navigation, responsive content layout, shared light/dark/system design tokens, Qt palette/stylesheet theme manager, keyboard-focus styling, reusable card/empty-state components, theme selection persistence, and Vazirmatn-first font discovery with a system fallback. Section pages clearly identify which later phase provides their functionality; no dashboard/contact/notes behavior is claimed here.

**Phase 2 note:** At that phase boundary no local Vazirmatn asset was present, so the font manager used the installed fallback. Phase 3 resolved this by bundling the upstream font with its OFL notice; see the Phase 3 report below. The theme preference remains in application-level `QSettings` and is scheduled for migration to profile-owned preferences in Phase 8.

**Validation commands (all executed with `.venv`):**

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m mypy
.\.venv\Scripts\python.exe -m kara --check
```

**Latest results:** 17 tests passed, 0 failed, 0 skipped; line coverage is 82%. Ruff and mypy passed, project diagnostics reported no issues, dependency check passed, and the window was opened and closed in a controlled GUI smoke test. No dependencies were added in Phase 2.

## Phase 3 — Dashboard and Persian clock (implemented)

Implemented the timezone-aware clock/date service with `jdatetime`, Persian/Gregorian date and weekday display, 12/24-hour formatting, optional seconds, and Persian/Latin numerals. Added dashboard clock, statistics placeholders, quick navigation actions, persisted widget visibility/order, restore defaults, and an accessible layout editor. Dashboard layout and clock preferences currently use `QSettings`; migration to profile-owned SQLite preferences is explicitly deferred to Phase 8, when profiles and their storage model exist. Statistics remain placeholders until their contact, notes, and reminder modules are delivered. Quick actions navigate to current section pages and do not claim unfinished CRUD behavior.

Vazirmatn is bundled locally at `src/kara/presentation/resources/fonts/Vazirmatn[wght].ttf`, with its SIL Open Font License 1.1 notice in `OFL.txt`. Qt loaded the font as the `Vazirmatn` family in the GUI tests. No runtime download is used.

**Dependencies added:** `jdatetime==5.2.0`; its `jalali_core==1.0.1` dependency is included in `requirements.lock.txt`.

**Validation (all Python commands used the repository-local `.venv`):**

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m mypy
.\.venv\Scripts\python.exe -m kara --check
```

**Results:** 29 tests passed, 0 failed, 0 skipped; total line coverage 88%. Ruff passed; mypy passed for 26 source files; startup/migration check exited successfully. GUI tests exercised dashboard rendering, font load, quick-action navigation, and layout persistence/editor behavior. No separate interactive/manual window session was performed.

**Known limitations:** Dashboard preferences are application-level until Phase 8 profile migration. Statistics cannot show real counts until their data modules exist. Calendar holidays/occasions and widget resizing are not included in this phase.

## Phase 4 — Contact management (complete)

Implemented migration `0002_profiles_contacts`, a local default profile bootstrap, profile-scoped contact/category/tag/custom-field persistence, transactional services, phone and label normalization, configurable duplicate signals, bounded search/sort/filter/pagination, favorites, recent-view tracking, soft deletion/restoration, and RTL contact form/list/detail UI. The UI supports category management, tags/custom fields on contacts, confirmed duplicate candidates, bulk soft-delete, and copy-to-clipboard for phone numbers or full details. Search reads are debounced and run in a worker; writes use short transactions.

**Known limitations:** The contact table uses a fixed column set. Tags are assigned/removed through contact editing rather than a standalone tag-management screen. Trash restoration exists in the service but not yet in a dedicated UI. Recent views are recorded but are not yet shown as a dashboard widget. 1k/10k/50k performance benchmarks are scheduled for Phase 11; Phase 4 tests bounded pagination with more than one page. No `.xls` or import/export workflow is included; those belong to Phase 5.

**Dependencies added:** None.

**Validation commands (repository-local `.venv`):**

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m mypy
.\.venv\Scripts\python.exe -m kara --check
```

**Results:** 48 tests passed, 0 failed, 0 skipped; total line coverage 85%. Ruff passed; mypy passed for 41 source files; startup/migration check exited successfully. A controlled offscreen GUI startup opened and closed the real main window using temporary app paths. GUI tests exercised form validation, contact detail/copy, profile scope, search, category filtering, favorite state, and recent-view recording. The offscreen Qt plugin emitted non-fatal environment notices about its font search path and size hints. No dependencies were added. Large 1k/10k/50k benchmark results are intentionally deferred to Phase 11.

## Phase 5 — Import and export (complete)

Implemented bounded CSV/XLSX/TXT parsing with UTF-8/BOM/UTF-16/Windows-1256 handling, delimiter/header detection, Persian and Arabic digit support, manual column mapping, row validation, duplicate candidate review, skip/update/import-all/per-row policies, cancellable atomic transaction, and row-level reports. The contacts page now exposes asynchronous import and export dialogs. Export supports all contacts, selected contacts on the current page, the active search/category filter, or a chosen category; users can select columns and formats, and must confirm before a destination is replaced. Exports use temporary files in the destination folder, atomic installation, and formula-injection-safe text output. Import updates preserve fields/category/tags omitted from the user's mapping. `.xls` remains excluded because no additional reader was justified.

**Dependencies added:** `openpyxl==3.1.5` for XLSX, `defusedxml==0.7.1` to harden openpyxl XML parsing, and transitive `et-xmlfile==2.0.0`. These pins are recorded in `pyproject.toml` and `requirements.lock.txt`; no `.xls` or other transfer dependency was added.

**Validation commands (repository-local `.venv`):**

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m mypy
.\.venv\Scripts\python.exe -m pip check
```

**Results:** 73 tests passed, 0 failed, 0 skipped; total line coverage is 84%. Ruff and mypy passed. GUI tests exercised import preview/mapping/duplicate decisions/commit/cancellation, headerless files, selected and filtered export, column selection, overwrite confirmation, and main-window service wiring. Integration tests exercised all/selected/filter/category exports, Persian data, atomic cancellation, rollback, profile scoping, and preservation of unmapped values. An offscreen runtime/window smoke test initialized migrations and opened/closed the wired contacts page against temporary application paths; no user database was used.

## Phase 6 — Notes manager and templates (complete)

Implemented migration `0003_notes_templates`, profile-scoped notes/categories/tags, constrained HTML sanitizing with a plain-text search projection, a rich-text editor that never loads remote resources, debounced asynchronous autosave, shutdown flush, interrupted-save recovery, built-in plus user templates, search/sort/filter, favorites/pinning/archive/trash/restore/permanent delete, duplicate, and list/card views. Dashboard contact and note counts now show live profile totals; reminder statistics remain a Phase 7 placeholder.

**Known limitations:** Note search uses escaped literal matching rather than FTS5. Category deletion is blocked while notes still reference the category; there is no dedicated category-rename screen beyond creating categories. User-template editing is limited to creating or deleting templates. Note view/layout preferences stay in the current session rather than profile-owned settings. Performance benchmarks for 1k notes remain scheduled for Phase 11.

**Dependencies added:** None.

**Validation commands (repository-local `.venv`):**

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m mypy
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m kara --check
```

**Results:** 90 tests passed, 0 failed, 0 skipped; total line coverage is 82%. Ruff and mypy passed. GUI tests exercised note creation, autosave, card view, template selection, remote-resource refusal, and main-window/dashboard wiring. Integration tests exercised CRUD, flags, trash/restore/permanent delete, templates, recovery snapshots, and cross-profile isolation. An offscreen runtime/window smoke test initialized migrations and opened the wired notes page against temporary application paths.

## Phase 7 — Reminders and productivity (complete)

Implemented migration `0004_reminders_activity`, profile-scoped reminders, versioned recurrence JSON (`none`/`daily`/`weekly`/`monthly`), IANA timezone storage via `zoneinfo`, Persian or Gregorian local due input mapped to UTC, DST gap/overlap policy, complete/snooze, notification adapters with in-app fallback, a due-time scheduler, dashboard due-today counts, reminders quick action, and non-sensitive recent activity with configurable retention.

**Timezone and DST policy:** IANA IDs are stored with each reminder. If a stored ID is unavailable, conversion falls back to UTC and the UI shows a warning. A missing local time in a DST gap is shifted forward to the first valid instant. An overlapping local time uses the earlier occurrence (`fold=0`). Repeating reminders keep local wall time and recompute the next UTC instant after completion.

**Known limitations:** Recurrence is limited to daily/weekly/monthly intervals; there is no yearly, weekday-set, or end-date grammar. Notification delivery uses a Qt tray adapter when the platform supports messages, otherwise an in-app fallback. Reminder search uses escaped title matching rather than FTS5.

**Dependencies added:** `tzdata==2025.2`, required so Windows CPython can resolve IANA zones through `zoneinfo`.

**Validation commands (repository-local `.venv`):**

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m mypy
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m kara --check
```

**Results:** 108 tests passed, 0 failed, 0 skipped; total line coverage is 81%. Ruff and mypy passed. GUI tests exercised Persian-digit reminder form input, reminder listing, due-notification fallback, unsupported notification adapters, and main-window/dashboard wiring. Integration tests exercised restart persistence, due-time transitions, snooze/complete, repeating advancement, activity retention, and cross-profile isolation. Unit tests covered Persian date mapping, unavailable timezones, DST gaps/overlaps, and monthly clamping. An offscreen runtime/window smoke test initialized migrations and opened the wired reminders page against temporary application paths.

## Phase 8 — Personalization and profiles (complete)

Implemented migration `0005_preferences_dashboard` with profile-owned `user_preferences` and `dashboard_layouts`. Added a searchable settings center for general, appearance, dashboard, clock, contacts, notes, reminders, notifications, shortcuts, profiles, data, backup, security, and about. Preferences are validated, section-resettable, exportable/importable, and recover to defaults when invalid while retaining a recoverable copy. Appearance covers light/dark/system theme, accent and background colors, font size, density, radius, sidebar width, and animation preference. Profiles can be created, renamed, switched, and deactivated without deleting owned rows. In-app shortcuts have conflict detection and reset. Pre-profile `QSettings` theme, clock, dashboard layout, and activity retention migrate once into the active profile.

**Known limitations:** OS-global shortcuts are out of scope. Backup/restore and application lock were completed in Phase 10. The new-contact form requires first name, last name, and mobile; file import still accepts a row with at least one name component. Preferring in-app notifications takes effect on the next window start. Animation preference is stored; the current Qt stylesheet has no additional motion to disable. Startup-with-Windows and tray lifecycle were completed in Phase 9.

**Dependencies added:** None.

**Validation commands (repository-local `.venv`):**

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m mypy
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m kara --check
```

**Results:** 120 tests passed, 0 failed, 0 skipped; total line coverage is 81%. Ruff and mypy passed. Integration tests covered invalid preference recovery, rejected settings import, QSettings migration, and profile isolation across persistence, search, and export. GUI tests covered the right-side RTL sidebar, right-side input caret, required contact-form stars, settings save/search, and profile switching. An offscreen smoke test opened the wired settings window against temporary application paths.

## Phase 9 — System integration (complete)

Implemented a capability-based system tray adapter, close-to-tray and minimize-to-tray preferences, compact mini mode, quick note, floating clock, persisted shell-window geometry, a Windows current-user startup adapter, and in-app shell shortcuts. The packaged KARA logo is the application, tray, and sidebar brand icon. Sidebar section labels are right-aligned and paired with theme-aware icons.

Tray menu actions: show KARA, mini mode, quick note, floating clock, and quit. Closing or minimizing hides to the tray only when the matching preference is enabled and a live tray icon exists; otherwise the window closes normally. Mini mode, quick note, and floating clock persist position in `QSettings`. Quick note writes into the active profile through `NoteService`. Floating clock honors always-on-top and opacity preferences. Startup registration writes only the current-user Windows Run value `KARA` and reports unsupported on other platforms. Shell shortcuts are application-scoped (`Ctrl+Shift+M/N/K`) and are not OS-global.

**Platform capability:**
- Windows: tray, tray notifications, close/minimize-to-tray, and HKCU Run startup are implemented when Qt reports the tray as available.
- Other platforms: tray and notifications follow Qt capability; startup registration reports unsupported and does not pretend to install a login item.
- Offscreen or tray-less sessions: adapters report the tray as unavailable; close and minimize keep the normal window lifecycle.
- OS-global shortcuts are not registered.

**Known limitations:** Startup uses the current interpreter with `python -m kara`, so a console window can appear when launched from the Run key. Tray balloons depend on Qt `supportsMessages()`. Mini-mode reminder counts use due-today totals and omit reminder titles. Backup/restore and application lock were completed in Phase 10. The sidebar brand label is «دستیار رومیزی».

**Dependencies added:** None.

**Validation commands (repository-local `.venv`):**

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m mypy
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m kara --check
```

**Results:** 132 tests passed, 0 failed, 0 skipped; total line coverage is 81%. Ruff and mypy passed. Unit tests covered the packaged logo, navigation icon rendering, Windows startup round-trip through an in-memory store, unsupported startup reporting, tray capability, and shell shortcut defaults. GUI tests covered right-aligned sidebar labels, section icons, brand placement, mini mode, quick note, floating clock, geometry persistence, and close-to-tray fallback when the tray is unavailable. An offscreen smoke test initialized a temporary runtime, opened the main window, exercised mini mode/quick note/floating clock, and exited cleanly.

## Phase 10 — Backup and security (complete)

Implemented SQLite backup/restore through the SQLite backup API, backup validation, history, retention, scheduled backups, recovery snapshots, and an optional application lock. Migration `0006_backup_lock` adds global `backup_history` and `app_lock` tables. Settings backup/security pages can choose a backup folder, retention, and schedule; create a manual backup; and restore after confirmation. Restore validates integrity and schema, writes a recovery backup, closes live connections, replaces the database, and restarts the application. Application lock stores only Argon2id hashes, shows a one-time recovery code, throttles failed unlocks, and can lock after idle minutes. Logs redact password-like assignments.

**Encryption decision:** At-rest database encryption is deferred. SQLCipher or another native cipher would add packaging, key-storage, migration, and recovery risk without a completed threat-model/licensing review. The lock is UI access control only; ordinary SQLite files remain unencrypted. OS account protection and full-disk encryption remain the at-rest controls.

**Known limitations:** Backup history lives in the database, so a restore also restores the history contained in that snapshot; recovery files remain on disk. Scheduled backups run while the window is open. Forgotten lock passwords cannot be reversed; the recovery code or an OS-level copy of the database is required. Idle lock checks every 30 seconds.

**Dependencies added:** `argon2-cffi==25.1.0` with Windows wheels `argon2-cffi-bindings==26.2.0`, `cffi==2.1.1`, and `pycparser==3.12`. No SQLCipher or other encryption library was added.

**Validation commands (repository-local `.venv`):**

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m mypy
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m kara --check
```

**Results:** 144 tests passed, 0 failed, 0 skipped; total line coverage is 80%. Ruff and mypy passed. Integration tests covered SQLite API backups, corrupt-file rejection, restore with recovery copy, interrupted restore, retention pruning, Argon2id lock enable/unlock/change/recovery, and log redaction. GUI tests covered the backup/security settings pages, unlock dialog, and the sidebar label «دستیار رومیزی». An offscreen smoke test opened a temporary runtime with backup and lock services.

## Phase 11 — Quality assurance (complete)

Ran the full regression, GUI, migration, security, and performance suites. In-app messages are Persian, RTL, and color-coded by type, with distinct delete/cancel actions and confirmation before dismissing an in-app reminder notice. Mini and main windows use shared button fonts, wrapping action rows, and smaller clock type in compact windows. Resource cleanup still stops page thread pools, reminder polling, tray adapters, and shell windows on exit.

**Known limitations:** Bulk contact insert remains the slowest measured path because each repository create flushes to obtain an id. Search still uses bounded contains queries rather than FTS5. Native OS file dialogs keep the host language.

**Dependencies added:** None.

**Validation commands (repository-local `.venv`):**

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m mypy
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m kara --check
```

**Results:** 150 tests passed, 0 failed, 0 skipped; total line coverage is 80%. Ruff and mypy passed. `pip check` reported no broken requirements, and `python -m kara --check` exited 0. Performance measurements for 1,000/10,000/50,000 contacts and 1,000 notes are recorded in `PERFORMANCE.md` on Windows 11, Python 3.12.10. GUI tests covered typed Persian message dialogs, transfer overwrite confirmation, and existing module workflows.

## Phase 12 — Final delivery preparation (complete)

Completed the user guide, technical/database/security documentation updates, dependency and support notes, test report with actual counts and coverage, known limitations, and release notes. The dashboard was redesigned before this phase to include global search, live statistics, favorites, recent contacts, pinned notes, upcoming reminders, and quick actions, with hide/reorder/reset persistence and legacy layout upgrade. No portable build or installer was created.

**Known limitations:** Calendar holidays, FTS5, `.xls`, OS-global shortcuts, at-rest encryption, and packaging remain deferred. Dashboard search is bounded literal matching on the GUI thread. Native OS file dialogs keep the host language.

**Dependencies added:** None.

**Validation commands (repository-local `.venv`):**

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m mypy
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m kara --check
```

**Results:** 153 tests passed, 0 failed, 0 skipped; total line coverage is 80%. Ruff and mypy passed. `pip check` reported no broken requirements, and `python -m kara --check` exited 0. GUI tests covered dashboard rendering, layout persistence, quick actions, global search, and opening a contact from search. Offscreen dashboard renders were reviewed at desktop and minimum window sizes.


## Technical risks and mitigations

| Risk | Mitigation / decision point |
|---|---|
| Shared DB profile leakage | Require profile context in repositories, composite FKs, and adversarial cross-profile tests; approve profile-storage model before Phase 1. |
| SQLAlchemy/SQLite timezone behavior | Define UTC persistence at one boundary and test round-trips; do not rely on SQLite preserving timezone metadata. |
| Persian calendar edge cases | Use `jdatetime`; test leap years and conversion boundaries; keep Gregorian UTC storage canonical. |
| Timezone/DST recurrence | Store timezone identity and recurrence intent; settle gap/overlap rules before Phase 7. |
| FTS5 may be unavailable in a Python SQLite build | Detect capability and test equivalent fallback search; treat indexes as rebuildable. |
| Rich text, imported workbooks, and formula injection | Constrain rich content, disable remote fetch, bound XLSX parsing, and test safe export behavior. |
| SQLite/WAL backup and restore failure | Use SQLite backup API, validate snapshots, create recovery backup, and test interruption. |
| App lock mistaken for at-rest encryption | State security limit in UI/docs; evaluate encryption separately with no custom crypto. |
| Cross-platform tray/notification/startup differences | Keep adapters capability-based; deliver Windows behavior first and document unsupported targets. |
| Font licensing/resource availability | Review Vazirmatn license before bundling and provide a safe system-font fallback. |
| Dependency/native packaging compatibility | Pin and test dependencies on Python 3.12/Windows before implementation; do not add `.xls` or crypto libraries without review. |
| Scope and performance creep | Follow phase gates; paginate/debounce/offload work; measure required dataset sizes before optimizing. |

## Windows installer delivery (complete)

Added a per-user Windows installer. Frozen builds resolve Alembic files from the bundle root, ship migrations, fonts, and icons, and register `KARA.exe` for optional login startup. `packaging/build_windows.ps1` writes `dist/windows/KARA-Setup-<version>.exe`. A later installer with the same AppId upgrades the previous program files and keeps Qt user data. Tagging `v<version>` publishes that installer through `.github/workflows/release.yml`. Portable zip builds and automatic in-app updates remain deferred.

**Known limitations:** Calendar holidays, FTS5, `.xls`, OS-global shortcuts, and at-rest encryption remain deferred. The installer is unsigned, so Windows SmartScreen may warn until a code-signing certificate is added.

**Dependencies added:** PyInstaller 6.22.3 as a packaging tool. Inno Setup 6 is an external compiler, not a Python package.

## Phase report template

For each completed phase, report: phase name; implemented features; files created/modified; architectural decisions; dependencies added; exact tests/commands and actual totals (passed/failed/skipped/coverage); manual workflow checks; known issues; security/performance considerations; remaining tasks. If a suite cannot run, state the reason and do not invent counts.

## Commands after Phase 1 scaffolding exists

The exact project commands will be recorded after `pyproject.toml` and scripts are created. Expected project-level interfaces are `python -m kara` to run and `python -m pytest` for tests; these commands are not currently runnable because no application or test package exists.
