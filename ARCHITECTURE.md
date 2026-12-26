# KARA Architecture

**Status:** Phases 1–12 validated; Windows installer packaging is available  
**Repository folder:** `KARA`  
**Product:** KARA (کارا)  
**Target runtime:** Python 3.12+ and PySide6 / Qt 6

## 1. Goals and constraints

KARA is an offline-first desktop productivity application for Windows 10/11, with a cross-platform core. The first implementation must prioritize reliable local data, Persian/RTL usability, and testable boundaries. Linux and macOS support must not require platform-specific behavior in domain or application code.

No mandatory network service, portable package, or cloud dependency is required for daily use. A Windows installer is a delivery artifact, not a runtime service. An optional user-configured assistant may call a chosen AI provider after the user enables it and stores a key. The assistant receives a profile-owned guide and a non-sensitive snapshot of the active section and local record counts so it can help across the app without reading private records by itself. Platform-specific functions (tray behavior, startup integration, OS notifications, and system theme detection) belong behind infrastructure adapters and may report unsupported capability rather than silently pretending to work. Frozen builds resolve Alembic files from the bundle root and register the installed executable for Windows startup.

## 2. Layered architecture

Dependency direction is inward: presentation and infrastructure depend on application contracts; application logic depends on domain types and ports; the domain has no GUI, ORM, filesystem, or operating-system dependency.

```text
Presentation (PySide6 widgets, pages, dialogs)
        -> Application (use cases, DTOs, validation, ports)
                -> Domain (entities, value objects, rules)

Infrastructure (SQLAlchemy/SQLite, files, backup, OS adapters)
        -> Application ports and Domain types

Core composition root wires implementations, configuration, lifecycle,
error reporting, theme, and event delivery.
```

### Domain

Owns business concepts and rules: contact and note invariants, normalized phone comparison values, duplicate-match candidates, reminder recurrence semantics, and validation errors. It does not import PySide6 or SQLAlchemy.

### Application

Owns explicit use cases and transaction workflows, for example `CreateContact`, `ImportContacts`, `SaveNote`, `SearchAll`, and `RestoreBackup`. Use cases receive repositories/services through small ports and return typed results or actionable errors. UI code does not perform queries or decide business policy.

### Infrastructure

Implements persistence repositories with SQLAlchemy 2.x, Alembic migrations, import/export readers and writers, SQLite backup, rotating logs, and operating-system adapters. File parsing and bulk database work are cancellable worker jobs; writes are committed through explicit transactions.

### Presentation

Contains the main window, navigation, dashboard, contact/note/reminder pages, settings, and reusable widgets. Widgets invoke application services and render state; they do not contain SQL or business rules. Long work uses a worker/service boundary and returns results through Qt signals on the GUI thread.

### Core

The composition root creates application paths, validated configuration, database session factory, repositories, services, theme and localization services, and the main window. Configuration failure falls back to safe defaults and preserves the invalid file for recovery rather than blocking startup.

## 3. Runtime and data ownership

- Use Qt `QStandardPaths` for platform-appropriate application data/config/log locations; never hardcode an absolute user path.
- Application-wide settings (for example, last active profile and window behavior) use `QSettings` and are not part of a database backup.
- A local profile table and profile-scoped contact data were introduced in Phase 4. Phase 8 moved dashboard, clock, theme, and other non-secret preferences into profile-owned SQLite rows. Application-level `QSettings` still stores window geometry and the last active profile id.
- Exports and manually chosen backup destinations are user-selected filesystem paths. Contact exports stream bounded repository pages into temporary files in the destination directory, then atomically install or replace the result. Existing files are never replaced without explicit confirmation; cancellation and failed writes clean up the temporary file.
- Persist UTC instants consistently and convert at presentation boundaries using an explicit IANA/system timezone. Persian calendar conversion is presentation/input logic backed by `jdatetime`, not a second stored calendar.
- Rich note content is stored as a constrained Qt-compatible HTML representation. Remote resources are not loaded; search uses a plain-text projection.

## 4. Approved profile storage decision

### Proposed: one SQLite database with profile-scoped rows

A `users`/profile table represents local KARA profiles and is distinct from operating-system accounts. Every user-owned row has a non-null `profile_id`; repositories require an explicit active-profile context. Foreign keys and unique constraints are profile-scoped, and no UI query may bypass that context. Application-level metadata is explicitly global.

This supports a single migration stream, one consistent database transaction boundary, and a future path to organizational identities. Migration `0002_profiles_contacts` creates profiles plus contact, category, tag, relation, and custom-field tables. Contact repositories require a profile id and composite foreign keys prevent cross-profile category/tag/custom-field relationships. Profile isolation is logical within a local database, not cryptographic isolation between profiles.

### Alternative: one database per profile

This provides stronger separation of data files and independent backup/restore, but requires profile discovery, migration coordination, and cross-profile/application metadata rules. Future organizational multi-user migration would need consolidation.

**Decision:** the shared SQLite database with profile-scoped rows is approved. Phase 1 created global `application_metadata`; Phase 4 added profile-owned contact tables and repository-level isolation. Phase 6 added profile-owned notes, note categories/tags, user templates, and a per-profile recovery snapshot. Phase 7 added profile-owned reminders and non-sensitive activity logs. Phase 8 added profile-owned preferences and dashboard layouts, plus profile create/rename/switch/deactivate. Built-in templates are global immutable rows. Other profile-owned features are added in their respective phases.

## 5. Persistence and search

SQLAlchemy 2.x is the application-facing persistence API. Repositories own queries and enforce profile scope, soft-delete behavior, pagination, sorting allowlists, and transaction boundaries. Alembic is the only schema migration mechanism. SQLite foreign-key enforcement is enabled on each connection.

FTS5 is a planned optional acceleration for contacts and notes. The current contact implementation uses profile-scoped SQLAlchemy literal matching with escaped input and bounded pagination; no FTS virtual table is present yet. A future FTS implementation must have a tested fallback and derived/rebuildable indexes that are not the source of truth.

SQLite access is serialized through short-lived sessions. Contact imports parse bounded CSV/XLSX/TXT inputs off the GUI thread, preview and map before commit, validate rows, review duplicate candidates, and write through one profile-scoped transaction. A mapped update preserves database fields, category, and tags not selected in the mapping; explicitly mapped empty category/tag fields can clear those values. Cancellation before commit leaves no partial import. Contact exports stream bounded pages off the GUI thread and support all, selected, filtered, and category scopes. UI reads are paginated and search is debounced. Note bodies are stored as sanitized HTML plus a plain-text projection; autosave, listing, and recovery writes run off the GUI thread. Reminders persist UTC due instants plus IANA timezone and local wall-time recurrence intent; a GUI-thread scheduler polls due rows and delivers notices through a platform adapter.

## 6. UI, RTL, and resources

The UI uses shared design tokens and reusable Qt widgets; themes are represented by validated tokens rather than unrelated hardcoded styles. RTL is applied at the application/window boundary, with explicit handling for mixed-direction email, phone, and Latin text. Keyboard focus and accessible contrast are requirements, not polish items. The dashboard composes profile-scoped application services for live counts, favorites, recent contacts, pinned notes, upcoming reminders, and bounded global search; it does not query SQLite directly.

The font manager loads the project-local variable font `src/kara/presentation/resources/fonts/Vazirmatn[wght].ttf` and selects the bundled Vazirmatn family; a system font remains the fallback if Qt cannot load the asset. The matching `OFL.txt` contains the SIL Open Font License 1.1 notice. The asset was obtained from the upstream `rastikerdar/vazirmatn` repository at commit `83629f877e8f084cc07b47030b5d3a0ff06c76ec`. There is no runtime font download. The packaged logo `src/kara/presentation/resources/icons/KARA.webp` is the source brand image; `KARA.png` is the processed window, tray, and sidebar icon. The assistant mascot `src/kara/presentation/resources/icons/KARA_ai.png` is the bottom-sidebar chat launcher.

Platform tray, notification, and startup behavior lives in `infrastructure/platform` adapters. Each adapter reports whether the current session supports the feature. The presentation shell owns mini mode, quick note, floating clock, close/minimize-to-tray policy, and the periodic care-notice timer, and it never registers OS-global shortcuts. Care notices reuse the notification adapter, carry no personal content, and pause while the shell is locked.

## 7. Error and event handling

Application errors are typed and translated into user-safe messages at the presentation boundary. Unexpected failures are logged with a correlation/context identifier, without note bodies, reminder descriptions, credentials, or full contact details. User-visible destructive or ambiguous operations require confirmation. Meaningful activity events are written in the same transaction as the successful reminder change and store identifiers rather than titles or descriptions.

## 8. Proposed directory structure

```text
KARA/
├── pyproject.toml
├── README.md
├── ARCHITECTURE.md
├── REQUIREMENTS.md
├── DATABASE_DESIGN.md
├── SECURITY.md
├── ROADMAP.md
├── USER_GUIDE.md
├── DEPENDENCIES.md
├── TEST_REPORT.md
├── RELEASE_NOTES.md
├── PERFORMANCE.md
├── alembic.ini
├── src/
│   └── kara/
│       ├── __init__.py
│       ├── __main__.py
│       ├── core/                 # composition, config, lifecycle, errors, events
│       ├── domain/               # entities, value objects, rules, domain services
│       ├── application/          # DTOs, ports, use cases, validation workflows
│       ├── infrastructure/
│       │   ├── database/         # engine, SQLAlchemy models, repositories
│       │   ├── import_export/    # CSV/XLSX/TXT workflows
│       │   ├── backup/           # SQLite backup and restore
│       │   ├── logging/          # redaction and rotating handlers
│       │   ├── security/         # lock/hash policy when approved
│       │   └── platform/         # OS-specific adapters
│       └── presentation/
│           ├── main_window.py
│           ├── pages/
│           ├── dialogs/
│           ├── widgets/
│           ├── themes/
│           └── resources/        # icons and license-cleared assets
├── migrations/
│   └── versions/
├── packaging/                    # Windows PyInstaller spec and Inno Setup sources
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── gui/
│   └── performance/
└── docs/                         # user and technical documentation as it matures
```

The structure is a boundary guide, not a requirement to create empty packages in Phase 0. Modules should be added when they have real responsibilities.

## 9. Dependency policy

Use the requested stack where it solves a real need: PySide6, SQLAlchemy 2.x, Alembic, `jdatetime`, `openpyxl`, and `tzdata`; use Python's standard `csv`, `json`, `datetime`, `zoneinfo`, and logging modules. Current direct and development pins are in `pyproject.toml`; the validated Windows CPython 3.12 development closure is in `requirements.lock.txt`. Add feature-specific dependencies only in the phase that needs them. Phase 7 added `tzdata` so Windows can resolve IANA timezone IDs.

Phase 10 added `argon2-cffi` for Argon2id application-lock hashes after a Windows CPython 3.12 compatibility check. At-rest encryption remains deferred; no SQLCipher or other encryption dependency was added. Do not add an `.xls` reader unless an actively maintained compatible library is justified. Windows packaging added PyInstaller as a build-only tool; the installed application does not depend on it at runtime.
