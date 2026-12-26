"""Contact table mapping, validation, duplicate decisions, and atomic import."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker

from kara.domain.contacts import ContactDraft, ContactValidationError, normalize_label
from kara.infrastructure.database.models.contact import Contact
from kara.infrastructure.database.repositories.contacts import (
    ContactRepository,
    DuplicateCandidate,
)
from kara.infrastructure.import_export.contacts import (
    ContactExportRow,
    ContactFileFormat,
    ContactTablePreview,
    export_contact_table,
)


class ContactImportError(ValueError):
    """Raised when an import cannot be safely staged or committed."""


class DuplicatePolicy(StrEnum):
    """User-selected behavior for duplicate candidates found during import."""

    SKIP = "skip"
    UPDATE = "update"
    IMPORT_ALL = "import_all"
    ASK_EACH = "ask_each"


class DuplicateChoice(StrEnum):
    """Per-row answer for the ask-each duplicate policy."""

    SKIP = "skip"
    UPDATE = "update"
    IMPORT_NEW = "import_new"


@dataclass(frozen=True, slots=True)
class MappedContactRow:
    """One validated row and the source fields explicitly mapped by the user."""

    source_row: int
    draft: ContactDraft
    category_name: str = ""
    tags: tuple[str, ...] = ()
    mapped_fields: frozenset[str] = frozenset()


@dataclass(frozen=True, slots=True)
class ImportValidationIssue:
    """A safe row-level reason that a source record cannot be imported."""

    source_row: int
    message: str


@dataclass(frozen=True, slots=True)
class ContactImportValidation:
    """Mapped valid rows and all row-level validation issues."""

    valid_rows: tuple[MappedContactRow, ...]
    issues: tuple[ImportValidationIssue, ...]

    @property
    def source_count(self) -> int:
        """Return the number of source records reviewed."""
        return len(self.valid_rows) + len(self.issues)


@dataclass(frozen=True, slots=True)
class DuplicateRow:
    """One source row and profile-scoped duplicate evidence."""

    source_row: int
    candidates: tuple[DuplicateCandidate, ...]


@dataclass(frozen=True, slots=True)
class ContactImportAnalysis:
    """Validated mapped rows and duplicate candidates ready for user review."""

    validation: ContactImportValidation
    duplicates: tuple[DuplicateRow, ...]


@dataclass(frozen=True, slots=True)
class ContactImportReport:
    """Committed import counts and non-sensitive row-level outcomes."""

    created: int
    updated: int
    skipped_duplicates: int
    ambiguous_duplicates: int
    categories_created: int
    invalid_rows: tuple[ImportValidationIssue, ...]

    @property
    def imported(self) -> int:
        """Return the number of records created or updated."""
        return self.created + self.updated


CONTACT_IMPORT_FIELDS: tuple[tuple[str, str], ...] = (
    ("first_name", "نام"),
    ("last_name", "نام خانوادگی"),
    ("mobile_number", "شماره همراه"),
    ("landline_number", "تلفن ثابت"),
    ("extension", "داخلی"),
    ("organization", "سازمان"),
    ("department", "واحد"),
    ("job_title", "عنوان شغلی"),
    ("email", "رایانامه"),
    ("address", "نشانی"),
    ("description", "توضیحات"),
    ("category", "دسته‌بندی"),
    ("tags", "برچسب‌ها"),
)

_CONTACT_HEADER_TARGETS = {
    "name": "first_name",
    "full name": "first_name",
    "first name": "first_name",
    "firstname": "first_name",
    "given name": "first_name",
    "نام": "first_name",
    "نام کامل": "first_name",
    "last name": "last_name",
    "lastname": "last_name",
    "surname": "last_name",
    "نام خانوادگی": "last_name",
    "mobile": "mobile_number",
    "mobile number": "mobile_number",
    "cell phone": "mobile_number",
    "phone": "mobile_number",
    "phone number": "mobile_number",
    "شماره همراه": "mobile_number",
    "موبایل": "mobile_number",
    "landline": "landline_number",
    "landline number": "landline_number",
    "telephone": "landline_number",
    "تلفن": "landline_number",
    "تلفن ثابت": "landline_number",
    "extension": "extension",
    "داخلی": "extension",
    "organization": "organization",
    "company": "organization",
    "سازمان": "organization",
    "شرکت": "organization",
    "department": "department",
    "واحد": "department",
    "دپارتمان": "department",
    "job title": "job_title",
    "title": "job_title",
    "سمت": "job_title",
    "عنوان شغلی": "job_title",
    "email": "email",
    "e-mail": "email",
    "ایمیل": "email",
    "رایانامه": "email",
    "address": "address",
    "نشانی": "address",
    "آدرس": "address",
    "description": "description",
    "notes": "description",
    "توضیحات": "description",
    "category": "category",
    "group": "category",
    "دسته": "category",
    "دسته بندی": "category",
    "دسته‌بندی": "category",
    "tag": "tags",
    "tags": "tags",
    "برچسب": "tags",
    "برچسب ها": "tags",
    "برچسب‌ها": "tags",
}


def suggest_contact_mapping(columns: Sequence[str]) -> dict[int, str]:
    """Suggest destinations by normalized English or Persian source header."""
    result: dict[int, str] = {}
    used_targets: set[str] = set()
    for index, column in enumerate(columns):
        target = _CONTACT_HEADER_TARGETS.get(normalize_label(column))
        if target is not None and target not in used_targets:
            result[index] = target
            used_targets.add(target)
    return result


def validate_contact_mapping(
    preview: ContactTablePreview,
    mapping: Mapping[int, str],
) -> ContactImportValidation:
    """Map source columns to contact fields and validate every row independently."""
    allowed_targets = {field for field, _label in CONTACT_IMPORT_FIELDS}
    mapped_targets = [target for target in mapping.values() if target]
    if any(target not in allowed_targets for target in mapped_targets):
        raise ContactImportError("The mapping contains an unsupported contact field.")
    if len(mapped_targets) != len(set(mapped_targets)):
        raise ContactImportError("Each contact field can be mapped from only one source column.")
    required_targets = {"first_name", "last_name", "mobile_number"}
    if not required_targets <= set(mapped_targets):
        raise ContactImportError("Map first name, last name, and mobile number columns.")
    if any(index < 0 or index >= len(preview.columns) for index in mapping):
        raise ContactImportError("The mapping references a source column that does not exist.")

    field_values = {target: index for index, target in mapping.items() if target}
    valid_rows: list[MappedContactRow] = []
    issues: list[ImportValidationIssue] = []
    for row_number, source_values in zip(
        preview.source_row_numbers,
        preview.rows,
        strict=True,
    ):
        if len(source_values) > len(preview.columns):
            issues.append(
                ImportValidationIssue(row_number, "The row contains more values than the header.")
            )
            continue
        values = {
            field: source_values[index].strip() if index < len(source_values) else ""
            for field, index in field_values.items()
        }
        tags = tuple(
            dict.fromkeys(
                part.strip()
                for part in re.split(r"[,;|؛\n]", values.get("tags", ""))
                if part.strip()
            )
        )
        category_name = values.get("category", "")
        if category_name and len(category_name) > 100:
            issues.append(ImportValidationIssue(row_number, "Category exceeds 100 characters."))
            continue
        if any(len(tag) > 100 for tag in tags):
            issues.append(ImportValidationIssue(row_number, "A tag exceeds 100 characters."))
            continue
        try:
            draft = ContactDraft(
                first_name=values.get("first_name", ""),
                last_name=values.get("last_name", ""),
                mobile_number=values.get("mobile_number", ""),
                landline_number=values.get("landline_number", ""),
                extension=values.get("extension", ""),
                organization=values.get("organization", ""),
                department=values.get("department", ""),
                job_title=values.get("job_title", ""),
                email=values.get("email", ""),
                address=values.get("address", ""),
                description=values.get("description", ""),
            )
        except ContactValidationError as exc:
            issues.append(ImportValidationIssue(row_number, str(exc)))
        else:
            valid_rows.append(
                MappedContactRow(
                    source_row=row_number,
                    draft=draft,
                    category_name=category_name,
                    tags=tags,
                    mapped_fields=frozenset(field_values),
                )
            )
    return ContactImportValidation(tuple(valid_rows), tuple(issues))


class ContactImportService:
    """Preview duplicates and commit a contact import in one profile-scoped transaction."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        repository: ContactRepository | None = None,
    ) -> None:
        self._sessions = sessions
        self._repository = repository or ContactRepository()

    def find_duplicates(
        self,
        profile_id: str,
        rows: Iterable[MappedContactRow],
        *,
        cancelled: Callable[[], bool] | None = None,
    ) -> tuple[DuplicateRow, ...]:
        """Return duplicate evidence for valid rows without changing persistent data."""
        matches: list[DuplicateRow] = []
        with self._sessions() as session:
            for row in rows:
                if cancelled is not None and cancelled():
                    raise ContactImportError(
                        "Import analysis cancelled before any data was changed."
                    )
                candidates = self._repository.find_duplicate_candidates(
                    session,
                    profile_id,
                    row.draft,
                )
                if candidates:
                    matches.append(DuplicateRow(row.source_row, tuple(candidates)))
        return tuple(matches)

    def import_contacts(
        self,
        profile_id: str,
        rows: Sequence[MappedContactRow],
        *,
        policy: DuplicatePolicy,
        invalid_rows: Sequence[ImportValidationIssue] = (),
        decisions: Mapping[int, DuplicateChoice] | None = None,
        cancelled: Callable[[], bool] | None = None,
    ) -> ContactImportReport:
        """Apply a selected duplicate policy atomically; cancellation rolls back the batch."""
        decision_map = decisions or {}
        created = updated = skipped = ambiguous = categories_created = 0

        def check_cancelled() -> None:
            if cancelled is not None and cancelled():
                raise ContactImportError("Import cancelled before commit; no records were saved.")

        with self._sessions.begin() as session:
            duplicate_rows: dict[int, list[DuplicateCandidate]] = {}
            for row in rows:
                check_cancelled()
                candidates = self._repository.find_duplicate_candidates(
                    session,
                    profile_id,
                    row.draft,
                )
                if candidates:
                    duplicate_rows[row.source_row] = candidates
            if policy is DuplicatePolicy.ASK_EACH:
                missing = set(duplicate_rows).difference(decision_map)
                if missing:
                    raise ContactImportError("Choose an action for every duplicate row first.")

            categories = {
                category.normalized_name: category
                for category in self._repository.list_categories(session, profile_id)
            }
            for row in rows:
                check_cancelled()
                candidates = duplicate_rows.get(row.source_row, [])
                choice: DuplicateChoice | None = None
                if candidates:
                    if policy is DuplicatePolicy.SKIP:
                        skipped += 1
                        continue
                    if policy is DuplicatePolicy.UPDATE:
                        choice = DuplicateChoice.UPDATE if len(candidates) == 1 else None
                    elif policy is DuplicatePolicy.IMPORT_ALL:
                        choice = DuplicateChoice.IMPORT_NEW
                    else:
                        choice = decision_map[row.source_row]
                    if policy is DuplicatePolicy.UPDATE and len(candidates) > 1:
                        ambiguous += 1
                        continue
                    if choice is DuplicateChoice.SKIP:
                        skipped += 1
                        continue
                    if choice is DuplicateChoice.UPDATE and len(candidates) != 1:
                        ambiguous += 1
                        continue

                category_id = None
                if row.category_name:
                    normalized = normalize_label(row.category_name)
                    category = categories.get(normalized)
                    if category is None:
                        category = self._repository.create_category(
                            session,
                            profile_id,
                            row.category_name,
                        )
                        categories[normalized] = category
                        categories_created += 1
                    category_id = category.id
                draft = replace(row.draft, category_id=category_id)

                contact = None
                updating_existing = candidates and choice is DuplicateChoice.UPDATE
                if updating_existing:
                    existing = self._repository.get(
                        session,
                        profile_id,
                        candidates[0].contact_id,
                    )
                    if existing is not None:
                        if row.mapped_fields:
                            draft = replace(
                                draft,
                                first_name=(
                                    draft.first_name
                                    if "first_name" in row.mapped_fields
                                    else existing.first_name
                                ),
                                last_name=(
                                    draft.last_name
                                    if "last_name" in row.mapped_fields
                                    else existing.last_name
                                ),
                                mobile_number=(
                                    draft.mobile_number
                                    if "mobile_number" in row.mapped_fields
                                    else existing.mobile_number
                                ),
                                landline_number=(
                                    draft.landline_number
                                    if "landline_number" in row.mapped_fields
                                    else existing.landline_number
                                ),
                                extension=(
                                    draft.extension
                                    if "extension" in row.mapped_fields
                                    else existing.extension
                                ),
                                organization=(
                                    draft.organization
                                    if "organization" in row.mapped_fields
                                    else existing.organization
                                ),
                                department=(
                                    draft.department
                                    if "department" in row.mapped_fields
                                    else existing.department
                                ),
                                job_title=(
                                    draft.job_title
                                    if "job_title" in row.mapped_fields
                                    else existing.job_title
                                ),
                                email=(
                                    draft.email if "email" in row.mapped_fields else existing.email
                                ),
                                address=(
                                    draft.address
                                    if "address" in row.mapped_fields
                                    else existing.address
                                ),
                                description=(
                                    draft.description
                                    if "description" in row.mapped_fields
                                    else existing.description
                                ),
                                category_id=(
                                    draft.category_id
                                    if "category" in row.mapped_fields
                                    else existing.category_id
                                ),
                            )
                        contact = self._repository.update(
                            session,
                            profile_id,
                            existing.id,
                            draft,
                        )
                        if contact is not None:
                            updated += 1
                if contact is None:
                    contact = self._repository.create(session, profile_id, draft)
                    created += 1
                if not updating_existing or not row.mapped_fields or "tags" in row.mapped_fields:
                    self._repository.set_contact_tags(
                        session,
                        profile_id,
                        contact.id,
                        row.tags,
                    )
            check_cancelled()
        return ContactImportReport(
            created=created,
            updated=updated,
            skipped_duplicates=skipped,
            ambiguous_duplicates=ambiguous,
            categories_created=categories_created,
            invalid_rows=tuple(invalid_rows),
        )


CONTACT_EXPORT_FIELDS: tuple[tuple[str, str], ...] = (
    ("full_name", "نام کامل"),
    ("first_name", "نام"),
    ("last_name", "نام خانوادگی"),
    ("mobile_number", "شماره همراه"),
    ("landline_number", "تلفن ثابت"),
    ("extension", "داخلی"),
    ("organization", "سازمان"),
    ("department", "واحد"),
    ("job_title", "عنوان شغلی"),
    ("email", "رایانامه"),
    ("address", "نشانی"),
    ("description", "توضیحات"),
    ("category", "دسته‌بندی"),
    ("tags", "برچسب‌ها"),
    ("is_favorite", "علاقه‌مندی"),
    ("created_at_utc", "زمان ایجاد (UTC)"),
    ("updated_at_utc", "زمان ویرایش (UTC)"),
)


class ContactExportCancelled(RuntimeError):
    """Raised when export is cancelled before the atomic output replacement."""


@dataclass(frozen=True, slots=True)
class ContactExportReport:
    """Summary of one completed file export."""

    rows_written: int
    file_format: ContactFileFormat


class ContactExportService:
    """Export selected, filtered, or all contacts in bounded profile-scoped pages."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        repository: ContactRepository | None = None,
    ) -> None:
        self._sessions = sessions
        self._repository = repository or ContactRepository()

    def export_contacts(
        self,
        profile_id: str,
        destination: Path,
        file_format: ContactFileFormat,
        fields: Sequence[str],
        *,
        query: str = "",
        category_id: int | None = None,
        contact_ids: Sequence[int] | None = None,
        overwrite: bool = False,
        cancelled: Callable[[], bool] | None = None,
    ) -> ContactExportReport:
        """Write a chosen projection without loading the complete contact set into memory."""
        allowed_fields = {field for field, _label in CONTACT_EXPORT_FIELDS}
        if not fields or any(field not in allowed_fields for field in fields):
            raise ContactImportError("Choose one or more supported contact export columns.")
        if len(fields) != len(set(fields)):
            raise ContactImportError("A contact export column can be selected only once.")
        if contact_ids is not None and not contact_ids:
            raise ContactImportError("Select at least one contact for selected-contact export.")
        field_labels = dict(CONTACT_EXPORT_FIELDS)
        column_labels = tuple(field_labels[field] for field in fields)

        def check_cancelled() -> None:
            if cancelled is not None and cancelled():
                raise ContactExportCancelled("Export cancelled; the destination was not replaced.")

        with self._sessions() as session:
            categories = {
                category.id: category.name
                for category in self._repository.list_categories(session, profile_id)
            }

            def iter_export_rows() -> Iterable[ContactExportRow]:
                if contact_ids is None:
                    offset = 0
                    while True:
                        check_cancelled()
                        page = self._repository.list_contacts(
                            session,
                            profile_id,
                            query=query,
                            category_id=category_id,
                            offset=offset,
                            limit=200,
                        )
                        if not page:
                            break
                        yield from project_page(page)
                        offset += len(page)
                        if len(page) < 200:
                            break
                else:
                    selected = self._repository.list_selected_contacts(
                        session,
                        profile_id,
                        contact_ids,
                    )
                    for start in range(0, len(selected), 200):
                        check_cancelled()
                        yield from project_page(selected[start : start + 200])

            def project_page(contacts: Sequence[Contact]) -> Iterable[ContactExportRow]:
                tag_names = self._repository.list_tag_names_for_contacts(
                    session,
                    profile_id,
                    [contact.id for contact in contacts],
                )
                for contact in contacts:
                    check_cancelled()
                    values = {
                        "full_name": contact.full_name,
                        "first_name": contact.first_name,
                        "last_name": contact.last_name,
                        "mobile_number": contact.mobile_number,
                        "landline_number": contact.landline_number,
                        "extension": contact.extension,
                        "organization": contact.organization,
                        "department": contact.department,
                        "job_title": contact.job_title,
                        "email": contact.email,
                        "address": contact.address,
                        "description": contact.description,
                        "category": (
                            categories.get(contact.category_id, "")
                            if contact.category_id is not None
                            else ""
                        ),
                        "tags": "، ".join(tag_names.get(contact.id, ())),
                        "is_favorite": "بله" if contact.is_favorite else "خیر",
                        "created_at_utc": datetime.fromtimestamp(
                            contact.created_at_utc,
                            UTC,
                        ).isoformat(timespec="seconds"),
                        "updated_at_utc": datetime.fromtimestamp(
                            contact.updated_at_utc,
                            UTC,
                        ).isoformat(timespec="seconds"),
                    }
                    yield ContactExportRow(tuple(values[field] for field in fields))

            check_cancelled()
            rows_written = export_contact_table(
                destination,
                file_format,
                column_labels,
                iter_export_rows(),
                overwrite=overwrite,
                cancelled=(
                    (lambda: cancelled is not None and cancelled())
                    if cancelled is not None
                    else None
                ),
            )
        return ContactExportReport(rows_written, file_format)
