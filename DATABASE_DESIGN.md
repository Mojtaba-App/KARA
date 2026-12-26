# KARA Database Design

**Status:** Shared-database/profile-scoped design approved. Migrations `0002_profiles_contacts`, `0003_notes_templates`, `0004_reminders_activity`, `0005_preferences_dashboard`, and `0006_backup_lock` are implemented.  
**Engine:** SQLite with SQLAlchemy 2.x and Alembic.

## 1. Storage rules

- One local SQLite database is proposed for all local profiles. Each user-owned record carries `profile_id`; all repository methods require an explicit active profile. No default unscoped user-data query is permitted.
- `users` is the table name required for local profiles; it does not represent OS accounts. Profile-scoped uniqueness and foreign keys prevent cross-profile relationships.
- Enable SQLite foreign keys on every connection. Migrations are additive when practical and include backup/recovery guidance for destructive transformations.
- All persisted instants are UTC. The current profile/contact schema stores Unix epoch seconds in integer columns; a single conversion layer handles timezone-aware local presentation and input.
- Soft deletion uses nullable `deleted_at_utc`; permanent deletion is a separate confirmed workflow. FTS indexes are derived and rebuildable.
- Use bound parameters and SQLAlchemy expressions. User-provided sort/column identifiers must be mapped through allowlists, never interpolated into SQL.

## 2. Proposed entities

| Table | Important columns and constraints |
|---|---|
| `users` | **Implemented in migration 0002.** `id` PK, unique normalized `name`, `created_at_utc`, `last_used_at_utc`, `is_active`. Represents a local profile. Runtime idempotently creates a default local profile. Prevent hard deletion while owned data exists without an explicit profile-removal workflow. |
| `user_preferences` | **Implemented in migration 0005.** PK (`profile_id`, `key`), FK to `users`, validated JSON value, `updated_at_utc`. Only non-secret preferences; secrets are not stored here. Invalid stored values recover to defaults and keep a copy in `application_metadata`. |
| `dashboard_layouts` | **Implemented in migration 0005.** `id` PK, `profile_id`, name, validated layout JSON, `is_default`, timestamps; unique profile/name. JSON is schema-validated before load/save. Current widget keys are `search`, `clock`, `statistics`, `quick_actions`, `reminders`, `pinned_notes`, `favorites`, and `recent`. Legacy three-key layouts upgrade by appending missing widgets. |
| `contact_categories` | **Implemented.** `id`, `profile_id`, `name`, optional color, timestamps, unique (`profile_id`, normalized name), unique (`profile_id`, `id`) for composite references. |
| `contacts` | **Implemented.** `id`, `profile_id`, at least one non-empty first/last-name component, organization/department/title/email/landline/extension/address/description, original and derived phone values, `category_id`, `is_favorite`, created/updated/last-viewed/deleted UTC timestamps stored as integer epoch seconds. Profile/deletion/name/favorite/normalized-match indexes are present. `full_name` is derived rather than duplicated. |
| `contact_custom_fields` | **Implemented.** `id`, `profile_id`, `contact_id`, field key/label, text value, `value_kind`, timestamps; composite FK to contact and uniqueness on (`profile_id`, `contact_id`, normalized key). Supported kinds are validated by the domain; values are stored as text. |
| `contact_tags` | **Implemented.** `id`, `profile_id`, normalized/display name, optional color; unique profile/name. |
| `contact_tag_relations` | **Implemented.** PK (`profile_id`, `contact_id`, `tag_id`), composite FKs to contact and tag with cascade limited to relationship rows. |
| `note_categories` | **Implemented in migration 0003.** `id`, `profile_id`, name, optional color, timestamps; unique profile/name and profile/id. |
| `notes` | **Implemented.** `id`, `profile_id`, title, constrained HTML body, plain-text projection, category, color, favorite/pinned/archived flags, created/updated/deleted UTC timestamps. Index profile, state flags, title, and updated time. Trashed state is distinct from archived state. |
| `note_tags` | **Implemented.** `id`, `profile_id`, normalized/display name; unique profile/name. |
| `note_tag_relations` | **Implemented.** PK (`profile_id`, `note_id`, `tag_id`), composite FKs to note and tag. |
| `note_recovery` | **Implemented.** One unsaved editor snapshot per profile for interrupted-save recovery. |
| `reminders` | **Implemented in migration 0004.** `id`, `profile_id`, title, description, due UTC instant, IANA timezone ID, local wall-time fields, versioned recurrence JSON, notification flag, completion/snooze/last-notified state, created/updated/deleted UTC timestamps. Indexes cover profile/due, profile/completion, profile/deletion, and profile/title. |
| `note_templates` | **Implemented.** `id`, `profile_id` nullable only for immutable built-ins (global rows), title, body, template kind, created/updated UTC timestamps, built-in flag. Built-in rows cannot be edited/deleted; user templates are profile-scoped. |
| `activity_logs` | **Implemented in migration 0004.** `id`, `profile_id`, event type, entity type/id, UTC timestamp, minimal non-sensitive metadata JSON. Index profile/time and profile/entity. Retention is configurable; titles, descriptions, note bodies, passwords, and full contact records are never stored. |
| `application_metadata` | Global key/value and schema/app metadata only; not a substitute for Alembic's `alembic_version`. No personal content. Backup folder, retention, and schedule live here. |
| `backup_history` | **Implemented in migration 0006.** Installation-wide backup/restore events with kind, status, path, schema revision, size, and UTC timestamp. No personal record contents. |
| `app_lock` | **Implemented in migration 0006.** Singleton row with enabled flag, Argon2id password and recovery hashes, failed-attempt counters, and lockout timestamp. Plaintext secrets are never stored. |

Use composite unique constraints such as `UNIQUE(profile_id, id)` on parent tables where required by composite foreign keys. A relation row must not connect records owned by different profiles.

## 3. Contact normalization and duplicates

The Phase 4 implementation stores user-entered phone strings unchanged for display and derives a comparison string that normalizes Unicode decimal digits (including Persian and Arabic numerals), removes presentation punctuation, and retains a leading plus. It does not add a country prefix or claim E.164 validity without country context. Derived values are recomputed from validated drafts on create/update.

Duplicate candidates may match configurable normalized phone, email, or name/organization combinations. Candidate matching is an application service and must be profile-scoped. It returns evidence to the user; it does not merge or update automatically.

## 4. Search indexes

**Current status:** Contact search in Phase 4 uses profile-scoped, parameterized SQLAlchemy `contains` comparisons with literal wildcard escaping and bounded pagination. FTS5 virtual tables are not implemented yet.

When SQLite FTS5 is introduced, use versioned `contacts_fts` and `notes_fts` virtual tables containing only searchable projections, with controlled synchronization/rebuild behavior. Contact projection may include names, organization, department, title, email, phones, and tags. Note projection includes title and text extracted from rich content, never HTML markup. All queries remain parameterized and profile filters are mandatory.

If FTS5 is unavailable, use a tested bounded fallback with escaped literal matching and appropriate ordinary indexes where possible. FTS tables are not canonical data and can be rebuilt after migration/restore.

## 5. Transactions and operation boundaries

- One user action that changes multiple related records commits as one transaction.
- Import validates and stages parsed records before opening the write transaction. Duplicate policy is applied explicitly within the transaction. Cancellation before commit performs no writes; a failed commit rolls back all imported rows.
- Activity events are inserted in the same transaction as the successful user-data change when practical.
- Restore validates the source, creates a recovery backup, and only then performs a controlled replacement/reopen. The normal application must not keep stale connections to a replaced DB.
- Backup uses SQLite's online backup API (or equivalent SQLite-supported consistent mechanism) so WAL contents are included correctly.

## 6. Migration policy

Alembic owns schema versioning from the first schema. Each migration declares upgrade/downgrade behavior, tests against a temporary database, and has a recovery note when data transformation is involved. Before destructive or large transformations, create/verify a backup. Do not depend on ORM `create_all()` as a production migration path. FTS indexes may be recreated from canonical rows after upgrade.

## 7. Open schema decisions

1. **Profile deletion:** proposed default is deactivate/archive profile and require a separately confirmed, backed-up purge workflow.
2. **Timezone identifiers:** **Settled in Phase 7.** Store IANA IDs via Python `zoneinfo` plus the `tzdata` package on Windows. If a stored timezone is unavailable, conversion falls back to UTC and the UI warns without rewriting the stored ID.
3. **Reminder recurrence:** **Settled in Phase 7.** Schema version 1 supports `none`, `daily`, `weekly`, and `monthly` with a positive interval. DST gaps shift forward to the first valid instant; DST overlaps use the earlier occurrence (`fold=0`). Repeating reminders preserve local wall time.
4. **Application lock/encryption:** **Settled in Phase 10.** Optional lock stores Argon2id hashes only. At-rest encryption is deferred; the SQLite file is not encrypted.
