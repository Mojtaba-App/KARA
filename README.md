# KARA (کارا)

KARA (کارا) is an offline-first desktop productivity assistant. The project foundation, RTL UI, redesigned Persian dashboard, profile-scoped contact manager, contact CSV/XLSX/TXT transfer workflows, the notes manager with templates, reminders with activity history, the settings/profile center, system integration, backup/security, quality assurance, and Phase 12 delivery documentation are implemented.

## Development environment (Windows)

All project commands below explicitly use the repository-local `.venv` interpreter, so they do not depend on shell activation or install into the global Python environment.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock.txt
.\.venv\Scripts\python.exe -m pip install --no-deps -e .
```

Run the application:

```powershell
.\.venv\Scripts\python.exe -m kara
```

Run the foundation check (configuration, database creation, and migrations; no window):

```powershell
.\.venv\Scripts\python.exe -m kara --check
```

Run tests and static checks:

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m mypy
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m kara --check
```

GitHub Actions runs the same quality gates on every push and pull request: Ruff, mypy, `pip check`, the full pytest suite, and `python -m kara --check`. GUI tests use the Qt offscreen platform on the Windows runner.

The application stores data and logs under Qt's platform-specific application locations. It does not use a database file in the repository. The local virtual environment is excluded from version control. Vazirmatn is bundled locally under `src/kara/presentation/resources/fonts/` with its SIL Open Font License notice; the application does not download fonts at runtime.

`.gitignore` keeps caches, local databases, secrets, editor leftovers, build output, and AI session folders such as `.cursor/` off GitHub. Packaged product images, including `KARA_ai.png` under `src/kara/presentation/resources/icons/`, stay in the repository because the app loads them at runtime.

## Windows installer

Build the per-user Windows installer from the repository-local environment after PyInstaller is installed from the lock file and Inno Setup 6 is available:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.lock.txt
powershell -NoProfile -ExecutionPolicy Bypass -File .\packaging\build_windows.ps1
```

The installer is written to `dist/windows/KARA-Setup-<version>.exe`. A later version with the same installer identity upgrades the previous install and keeps user data in the Qt application folders. Pushing a tag such as `v0.1.0` that matches the package version publishes that installer on GitHub Releases.

## Current dashboard functionality

The dashboard shows a time-of-day greeting, debounced global search across contacts, notes, and reminders, a timezone-aware Persian/Gregorian clock, live profile statistics, quick create/navigation actions, upcoming reminders, pinned notes, favorite contacts, and recently viewed contacts. Widgets can be hidden, reordered, persisted per profile, and restored to the default layout. Theme selection lives only on this page and applies to the whole app. Selecting a dashboard row opens that record in its module. Legacy three-widget layouts upgrade automatically.

## Current personalization functionality

The settings center stores validated, profile-owned preferences for appearance, dashboard layout, clock, contacts, notes, reminders, notifications, assistant connection, and in-app shortcuts. Settings sections show related icons. About shows the version, GitHub repository, issue tracker, and contact email for user reports and suggestions. The optional assistant can connect to OpenAI, Claude, Google, GapGPT, or an OpenAI-compatible endpoint after a connection test, and it can suggest, rewrite, sort, summarize, or chat without putting API keys in settings export. Settings keep a profile-owned assistant guide, chat turns show distinct colors and local timestamps, and outbound text is confirmed once per app entry. While KARA is running, optional Windows care notices can appear a few times per hour with short non-sensitive prompts such as saving notes, finishing reminders, or setting a lock password. The cadence is profile-owned, pauses while the app is locked, and stays off when in-app notifications are preferred so a modal dialog is not repeated. The settings workspace uses related action icons, a searchable section list, and a responsive layout that stacks on narrow windows. Settings can be searched, reset by section, exported, imported, and recovered to defaults when a stored value is invalid. Local profiles isolate contacts, notes, reminders, activity, layouts, and preferences. Pre-profile `QSettings` values for theme, clock, dashboard layout, and activity retention are migrated once into the active profile.

## Current messages and window layout

In-app notices, warnings, errors, and confirmations use Persian RTL dialogs with a color accent for each message type. Delete and destructive confirmations use a distinct حذف action and a separate انصراف action. Closing an in-app reminder notice asks for confirmation. Status lines on the main pages change color for loading, success, warning, and error. Shared button fonts, wrapping toolbars, and compact clock sizes keep the main window and mini mode readable at smaller sizes.

## Current backup and security functionality

Backups use the SQLite backup API, not a raw copy of a live WAL database. Manual and scheduled backups can be stored in a chosen folder with retention and history. History rows can be selected before settings are saved, and restore can use the selected backup. Restore validates the file, creates a recovery backup, then replaces the live database after confirmation. The optional application lock stores Argon2id hashes only and can unlock with the password or a one-time recovery code. The lock is not database encryption; at-rest encryption remains deferred.

## Current system integration

The packaged `KARA.webp` logo, stored with a processed `KARA.png` fallback, is used for the window, tray, and sidebar brand. The assistant mascot `KARA_ai.png` sits at the bottom of the sidebar and opens assistant chat. The sidebar brand label next to the logo is «دستیار رومیزی». The right-hand sidebar shows complete right-aligned Persian section labels with a related icon. The assistant launcher at the bottom of the sidebar floats gently in place. Theme selection lives on the dashboard and applies to the whole app. A distinctly colored خروج button sits below تنظیمات and asks for confirmation before quitting. When Qt reports a system tray, KARA can keep a tray icon with show, mini mode, quick note, floating clock, and quit actions. Close-to-tray and minimize-to-tray are optional and never block a normal exit when the tray is unavailable. Mini mode, quick note, and the floating clock remember their positions. Quick note saves into the active profile. On Windows, startup-with-login writes a current-user Run entry; other platforms report startup as unsupported. In-app shortcuts open mini mode (`Ctrl+Shift+M`), quick note (`Ctrl+Shift+N`), and the floating clock (`Ctrl+Shift+K`). OS-global shortcuts are not registered.

## Current reminder functionality

Reminders support profile-scoped create/edit, Persian or Gregorian due dates, explicit IANA timezones, daily/weekly/monthly repeat, notification preference, complete, snooze, trash/restore/permanent delete, search, and pagination. The reminders workspace uses related action icons, a responsive filter/toolbar layout, and a «حذف» action. Due times are stored as UTC and survive restart. If a stored timezone is unavailable, conversion falls back to UTC and the page shows a warning. DST gaps shift forward to the first valid local time; overlapping local times use the earlier occurrence. Due reminders are polled while the window is open and delivered through a Qt tray adapter when available, otherwise through an in-app notice. Recent activity lists non-sensitive event types with configurable retention.

## Current notes functionality

Notes support profile-scoped create/edit, constrained rich text, Vazirmatn editing, categories, tags, colors, favorites, pinning, archive, trash/restore/permanent delete, duplicate, search, sort, pagination, and list/card views. The notes workspace uses related action icons, a responsive filter/toolbar layout, and a «حذف» action. Default note text follows the active theme, while a user-chosen color is preserved. Creating a note focuses the title and shows a ready-to-write status. Autosave is debounced and runs off the GUI thread; closing the window flushes pending edits. Interrupted edits are stored in a per-profile recovery snapshot and offered on the next notes-page open. Built-in templates are immutable; user templates are profile-scoped. The editor sanitizes HTML and does not load remote images or other external resources. Search uses a plain-text projection rather than FTS5.

## Current contact functionality

Contacts support profile-scoped create/edit, detail viewing, copy-to-clipboard, duplicate warnings, favorites, category filtering/management, tags, custom fields, search, sort, pagination, and confirmed soft deletion. The contacts toolbar uses related action icons, the delete action is labeled حذف, and the create/edit form shows the primary half of the fields until مشاهده بیشتر is selected. The new-contact dialog is fitted to the usable screen area so Save and Cancel stay visible above the taskbar. The contacts page also provides background CSV/XLSX/TXT import and export. The transfer dialogs use related action icons, wrap on narrow widths, and keep their main actions above the taskbar. Import previews and maps columns, validates rows, reviews duplicate candidates, and commits atomically; partial updates preserve fields and tags that were not mapped. Exports support all, selected, current-filter, and category scopes with selectable columns and explicit overwrite confirmation. CSV/TXT files preserve Persian text, and spreadsheet formula-like values are emitted as text. `.xls` is not supported. Contact storage and schema upgrades are managed by SQLAlchemy/Alembic. This is logical profile isolation inside one local SQLite database, not encryption. Remaining limitations and phase gates are tracked in `ROADMAP.md`.

## Scope

See `USER_GUIDE.md`, `REQUIREMENTS.md`, `ARCHITECTURE.md`, `DATABASE_DESIGN.md`, `SECURITY.md`, `PERFORMANCE.md`, `DEPENDENCIES.md`, `TEST_REPORT.md`, `RELEASE_NOTES.md`, and `ROADMAP.md`. Portable zip builds and automatic in-app updates remain out of scope.
