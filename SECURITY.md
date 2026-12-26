# KARA Security Architecture

**Status:** Phase 10 backup/restore and optional application lock are implemented. At-rest database encryption is deferred.

## 1. Security objectives and limits

Protect local data from accidental corruption, unsafe file handling, unintended disclosure in logs, and cross-profile application mistakes. KARA is offline-first and has no network access requirement. A local application lock is an access-control feature; it does **not** encrypt an ordinary SQLite database or protect data from a user/process with access to the database file. The SQLite database is not encrypted by default.

The initial product does not claim protection against a compromised OS account, malware running as the same user, or physical access to an unlocked device. OS account protections and full-disk encryption remain the practical controls while the database stays unencrypted. Profiles share one SQLite file; profile scope is an application boundary, not a separate encrypted store.

## 2. Data classification and handling

- **Sensitive personal data:** contact details, note bodies, reminder descriptions. Persist locally; never log content or include it in crash messages/telemetry.
- **Credentials:** no plaintext password storage, logs, exports, or preferences. If app lock is implemented, store only a modern one-way password hash and its algorithm parameters/salt. Optional assistant API keys stay out of preferences and settings export; on Windows they are stored with DPAPI under the app config directory. The assistant guide is a non-secret preference. Chat requests send the user text, the guide, and a non-sensitive app snapshot such as the active section and record counts; they do not attach private note bodies or contact records unless the user included that text.
- **Preferences:** validated non-secret values in profile-scoped SQLite storage. Unknown or malformed settings recover to defaults and retain a recoverable copy. Settings export/import never includes secrets or personal records.
- **Startup and tray:** Windows startup writes only a current-user Run value named `KARA`. Source runs launch `python -m kara`; the installed build launches `KARA.exe`. The tray menu and mini-mode summary do not display note bodies, reminder descriptions, or contact details. OS-global shortcuts are not installed.
- **Installer:** the Windows setup program installs per user, upgrades a previous install with the same identity, and leaves Qt application data in place on uninstall. The installer does not encrypt the database.
- **Derived indexes:** FTS content is personal data too; keep it in the same local DB and include it in profile scoping/retention.
- **Exports/backups:** user-selected sensitive files. Confirm overwrite, report actual destination, and avoid leaking their contents through logs.
- **Source control:** `.gitignore` excludes the local virtual environment, caches, SQLite files, secrets, and AI session folders such as `.cursor/`. Packaged UI images required at runtime remain in the repository.

## 3. Profile isolation

The shared SQLite database now has a local profile table and profile-scoped contact, note, reminder, activity, preference, and dashboard-layout records. Contact, note, reminder, and preference repository operations require an active `profile_id`; composite foreign keys and scoped uniqueness prevent cross-profile relationships. Tests cover cross-profile contact, note, reminder, preference, search, and export isolation, invalid category ownership, profile-scoped duplicate candidates, and attempted SQL-like search input. Logical profile isolation is not a security boundary against someone who can inspect the database file. Stronger file-level separation would require a separately reviewed architecture change.

## 4. Authentication and encryption

- Never implement custom cryptography.
- Application lock hashes use Argon2id through `argon2-cffi` 25.1.0, with per-secret salt encoded in the hash, failed-attempt throttling, and a one-time recovery code whose hash is stored. The password cannot be reversed from the stored hash.
- Cancel on the lock screen keeps the application locked. Leaving requires the explicit «خروج از برنامه» action and confirmation. While locked, secondary windows stay hidden, in-app shortcuts are disabled, reminder notices omit titles, and periodic care notices pause. Care notices never include note bodies, reminder titles, or contact details.
- A recovery code unlocks once, then rotates. Changing or disabling the lock requires the current password.
- Keep lock secrets out of source, QSettings, logs, and ordinary preferences. Logs redact `password=` / recovery-code assignments.
- A lock screen does not encrypt data at rest. Phase 10 reviewed at-rest encryption and deferred it: SQLCipher would add native packaging, key storage, migration, and recovery requirements without an approved encryption rollout. Ordinary SQLite files remain unencrypted. If encryption is required later, use a maintained established implementation such as a supported SQLCipher integration; never write a cipher.
- Do not silently downgrade an encrypted database to plaintext or claim successful encryption when unavailable.

## 5. Database and query safety

- Use SQLAlchemy bound parameters and ORM expressions. Dynamic columns, sort direction, and table identifiers are selected from fixed allowlists.
- Enable SQLite foreign keys for each connection and use explicit transaction boundaries.
- Keep schema migrations versioned and tested; validate backups before restore.
- Do not expose raw SQL/database exceptions to users. Log a safe error context without sensitive bound values.
- Apply profile scope before contact search, count, sort, duplicate matching, and pagination. Avoid accidental unscoped repository methods. Current contact search uses SQLAlchemy literal matching rather than FTS5.

## 6. File and import safety

- Use `pathlib`, explicit encodings, bounded file/row/cell sizes, and safe temporary files. Do not execute imported content or trust file names as paths.
- Treat CSV, TXT, and workbook input as untrusted. Validate extensions/content and provide row-level errors without silently truncating data.
- XLSX is a ZIP-based container; impose reasonable compressed/uncompressed and worksheet limits and use read-only parsing where appropriate. Do not extract workbook paths into arbitrary filesystem locations.
- Preview before import, validate all rows before commit, and use one profile-scoped transaction so malformed/cancelled imports cannot partially corrupt data. Updates apply only explicitly mapped fields; unmapped contact details, category, and tags are preserved.
- Export to a temporary file in the destination directory, flush and sync it, then atomically install it only after successful writing. Confirm before replacing an existing target. Cancellation or write failure removes the temporary file and leaves the previous destination intact. CSV/TXT formula-like values receive a safe text prefix; XLSX values are explicitly written as strings, not formulas.
- Rich text is a constrained document format. Disable remote resource loading and unsafe external content; validate links and never auto-fetch them.

## 7. Logging and errors

Use Python logging with bounded `RotatingFileHandler` files. Redact secrets and omit note bodies, reminder descriptions, passwords, raw imports, and unnecessary full contact fields. Log structured event type, safe entity identifier where justified, timestamp, and exception class/context. Activity logs and diagnostic logs are distinct stores with distinct retention. Activity rows store event type, entity id, and non-sensitive metadata only. Unexpected exceptions are reported without crashing the app where recovery is safe; database/restore failures must be visible and actionable.

## 8. Backup and restore safety

Use SQLite's backup API or equivalent supported consistent snapshot method; an ordinary file copy of an active WAL database is not sufficient. Before restore: read only the 16-byte SQLite header, validate SQLite integrity and the required KARA tables (`alembic_version`, `application_metadata`, `users`, `contacts`, `notes`, `reminders`, `app_lock`, `backup_history`), create and verify a recovery backup, ask explicit confirmation, stop database work, and reopen clean connections after replacement. Never overwrite the only valid copy. Restrict backup reports to paths/status/counts, not contents.

## 9. Security validation

Required tests/reviews include:

- SQL input with quotes/wildcards and profile-scoped search.
- Cross-profile access and relationship attempts.
- Malformed/oversized CSV and XLSX, unsafe file names, cancellation, and rollback.
- CSV/XLSX/TXT import mapping, Persian digits/text, duplicate decisions, profile-scoped selected/filtered/category exports, overwrite confirmation, and formula-injection-safe atomic output.
- CSV formula-like values and rich-text external links/resources.
- Invalid preferences and backup files; failed restore leaves recoverable data.
- Logs contain no seeded passwords, note text, or full sensitive fixture values.
- Password hash verify/change/reset paths if application lock is approved.

Security review is repeated in Phase 11. Phase 12 delivery documentation does not add a new security control. Dashboard search and lists remain profile-scoped through application services and do not log note bodies, reminder descriptions, or full contact records. No security property should be claimed without implementation and test evidence.
