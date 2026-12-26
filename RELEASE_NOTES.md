# KARA 0.1.0 Release Notes

**Date:** 2026-12-26  
**Status:** First complete local delivery of the approved offline desktop assistant, with a Windows installer. Portable packaging is not included.

## Highlights

KARA (کارا) is a Persian RTL Windows desktop assistant for contacts, notes, reminders, local profiles, backup, and optional app lock.

## Included in 0.1.0

- RTL shell with a right-hand sidebar, section icons, bundled Vazirmatn, and the KARA logo. A distinctly colored خروج button below تنظیمات asks for confirmation before quitting.
- Dashboard with greeting, global search, Persian/Gregorian clock, live statistics, quick actions, upcoming reminders, pinned notes, favorite contacts, and recent contacts. Widgets can be hidden, reordered, persisted, and reset.
- Profile-scoped contacts with search, favorites, categories, tags, custom fields, CSV/XLSX/TXT import/export, and confirmed trash. The contacts page uses related action icons, a responsive filter/toolbar layout, a «حذف» action, and a create/edit form that shows the primary fields until مشاهده بیشتر is selected. Import and export dialogs use related action icons, wrap on narrow widths, and keep their main actions above the taskbar.
- Notes with constrained rich text, templates, autosave, pin/favorite/archive/trash, and recovery. The notes page uses related action icons, a responsive layout, a «حذف» action, and clearer feedback when a new note is created. Default note text follows the active theme. The new-contact dialog stays above the taskbar so its save actions remain visible.
- Reminders with Persian or Gregorian due input, IANA timezones, daily/weekly/monthly repeat, notifications, and activity history. The reminders page uses related action icons, a responsive layout, and a «حذف» action.
- Settings center, profile switching, in-app shortcuts, tray/mini mode/quick note/floating clock, SQLite backup/restore, and optional Argon2id app lock. The settings page uses related action icons, a searchable section list, and a responsive card layout. Lock cancel keeps the app locked; recovery unlocks once and then rotates; restore requires the full KARA table set.
- Persian RTL message dialogs with type colors and distinct delete/cancel actions.
- Optional Windows care notices while KARA is running, a few times per hour, with short prompts to save work, finish reminders, or set a lock password. The cadence is configurable per profile and pauses while the app is locked.
- Settings sections show related icons. An optional assistant can connect to OpenAI, Claude, Google, GapGPT, or an OpenAI-compatible endpoint, test the connection, and help with chat, suggestions, rewriting, sorting, and summaries.
- The window, tray, and sidebar now use the new KARA logo. The assistant mascot at the bottom of the sidebar opens chat. Chat turns are separated, colored, timestamped, and scrollable; send uses an icon button; outbound text is confirmed once per app entry; settings include an assistant guide for the connected model.
- Theme selection is only on the dashboard and applies to the whole app. Section titles sit on the right. The Windows tray menu keeps dark text in dark mode and shows related icons. Sidebar labels stay complete, the assistant launcher floats gently in place, and the assistant send arrow tilts slightly upward.
- Reminder timezone and repeat no longer show assistant buttons. Note titles are fully visible in a single-line field. The dashboard summary stays on one line. Backup history rows can be selected before settings are saved. Short settings labels stay on one line when the width allows it. `.gitignore` excludes local caches, secrets, and AI session folders.
- About shows the version, GitHub repository, issue tracker, and contact email.
- A per-user Windows installer replaces a previous install with the same identity and keeps user data. Frozen startup launches `KARA.exe` without a console.

## Upgrade notes

Schema revisions `0001` through `0006` apply automatically at startup. Legacy three-widget dashboard layouts upgrade in place by appending the new widgets. Pre-profile `QSettings` values migrate once into the active profile.

## Known limitations

- Calendar holidays are not included.
- Search uses bounded literal matching, not FTS5.
- Recurrence has no yearly, weekday-set, or end-date grammar.
- `.xls` is unsupported.
- App lock does not encrypt the database. Profiles share one SQLite file; Windows account protection and disk encryption remain the practical controls.
- Source startup-from-login still launches `python -m kara`. The installed build launches `KARA.exe`.
- Bulk contact insert remains the slowest measured path.
- Portable zip builds, automatic in-app updates, and a signed installer certificate are not included.

## Quality evidence

See `TEST_REPORT.md` and `PERFORMANCE.md`. This release records 203 passed tests, 0 failed, 0 skipped, and 82% line coverage on Windows 11 / Python 3.12.10.
