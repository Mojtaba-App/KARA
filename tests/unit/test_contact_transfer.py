"""Bounded contact table parsing, mapping, and safe export tests."""

from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook
from openpyxl.xml import DEFUSEDXML

from kara.application.contacts.import_export import (
    CONTACT_IMPORT_FIELDS,
    ContactImportError,
    suggest_contact_mapping,
    validate_contact_mapping,
)
from kara.infrastructure.import_export.contacts import (
    ContactExportRow,
    ContactFileError,
    ContactFileFormat,
    export_contact_table,
    read_contact_table,
)


def test_csv_utf8_bom_persian_mapping_and_persian_phone_digits(tmp_path: Path) -> None:
    source = tmp_path / "contacts.csv"
    source.write_bytes(
        "نام,نام خانوادگی,شماره همراه,برچسب‌ها\n"
        'سارا,احمدی,۰۹۱۲-۱۲۳-۴۵۶۷,"مشتری؛ دفتر,urgent\nfollow-up"\n'.encode("utf-8-sig")
    )

    preview = read_contact_table(source)
    mapping = suggest_contact_mapping(preview.columns)
    validation = validate_contact_mapping(preview, mapping)

    assert preview.encoding == "utf-8-sig"
    assert preview.has_header
    assert preview.delimiter == ","
    assert len(validation.valid_rows) == 1
    assert validation.valid_rows[0].draft.full_name == "سارا احمدی"
    assert validation.valid_rows[0].draft.mobile_number == "۰۹۱۲-۱۲۳-۴۵۶۷"
    assert validation.valid_rows[0].tags == ("مشتری", "دفتر", "urgent", "follow-up")
    assert validation.issues == ()


def test_csv_manual_mapping_reports_bad_rows_and_ignores_blank_rows(tmp_path: Path) -> None:
    source = tmp_path / "mapped.csv"
    source.write_text(
        "نام مستعار,نام خانوادگی,شماره همراه,رایانامه\n"
        "مینا,احمدی,09121111111,mina@example.test\n"
        "نام نامشخص,احمدی,09122222222,broken-email\n\n",
        encoding="utf-8",
        newline="",
    )
    preview = read_contact_table(source, first_row_is_header=True)
    name_field = next(index for index, name in enumerate(preview.columns) if name == "نام مستعار")
    last_field = next(index for index, name in enumerate(preview.columns) if name == "نام خانوادگی")
    mobile_field = next(
        index for index, name in enumerate(preview.columns) if name == "شماره همراه"
    )
    email_field = next(index for index, name in enumerate(preview.columns) if name == "رایانامه")
    validation = validate_contact_mapping(
        preview,
        {
            name_field: "first_name",
            last_field: "last_name",
            mobile_field: "mobile_number",
            email_field: "email",
        },
    )

    assert len(validation.valid_rows) == 1
    assert validation.valid_rows[0].draft.email == "mina@example.test"
    assert len(validation.issues) == 1
    assert validation.issues[0].source_row == 3
    assert "Email" in validation.issues[0].message
    with pytest.raises(ContactImportError, match="only one source column"):
        validate_contact_mapping(
            preview,
            {name_field: "first_name", email_field: "first_name"},
        )


def test_txt_pipe_delimiter_and_headerless_first_row(tmp_path: Path) -> None:
    source = tmp_path / "contacts.txt"
    source.write_text("Neda|Karimi|09121111111\nRoya|Ahmadi|09122222222\n", encoding="utf-8")

    preview = read_contact_table(source, first_row_is_header=False)
    validation = validate_contact_mapping(
        preview, {0: "first_name", 1: "last_name", 2: "mobile_number"}
    )

    assert preview.delimiter == "|"
    assert preview.columns == ("ستون 1", "ستون 2", "ستون 3")
    assert len(validation.valid_rows) == 2
    assert validation.valid_rows[0].source_row == 1


def test_xlsx_preview_uses_first_sheet_and_defused_xml(tmp_path: Path) -> None:
    source = tmp_path / "workbook.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.title = "Contacts"
    sheet.append(["First Name", "Last Name", "Mobile", "Email"])
    sheet.append(["Roya", "Karimi", "09121111111", "roya@example.test"])
    workbook.create_sheet("Ignored")
    workbook.save(source)

    preview = read_contact_table(source)
    mapping = suggest_contact_mapping(preview.columns)
    validation = validate_contact_mapping(preview, mapping)

    assert DEFUSEDXML
    assert preview.encoding == "xlsx"
    assert preview.columns == ("First Name", "Last Name", "Mobile", "Email")
    assert validation.valid_rows[0].draft.email == "roya@example.test"


def test_csv_xlsx_and_txt_export_round_trip_and_formula_injection_safety(
    tmp_path: Path,
) -> None:
    columns = ("نام", "رایانامه")
    rows = (ContactExportRow(("سارا", '=HYPERLINK("https://example.test")')),)

    for file_format in ContactFileFormat:
        destination = tmp_path / f"contacts.{file_format.value}"
        assert export_contact_table(destination, file_format, columns, rows) == 1
        preview = read_contact_table(destination)
        assert preview.rows[0][0] == "سارا"
        assert preview.rows[0][1].startswith("'")

    xlsx_path = tmp_path / "contacts.xlsx"
    workbook = load_workbook(xlsx_path, data_only=False, read_only=False)
    try:
        formula_cell = workbook["Contacts"]["B2"]
        assert formula_cell.data_type == "s"
        assert formula_cell.value.startswith("'=")
    finally:
        workbook.close()


def test_export_requires_overwrite_confirmation_and_keeps_old_file(tmp_path: Path) -> None:
    destination = tmp_path / "contacts.csv"
    destination.write_text("previous data", encoding="utf-8")

    with pytest.raises(FileExistsError):
        export_contact_table(
            destination,
            ContactFileFormat.CSV,
            ("نام",),
            (ContactExportRow(("سارا",)),),
        )

    assert destination.read_text(encoding="utf-8") == "previous data"


def test_malformed_and_oversized_files_fail_before_preview(tmp_path: Path, monkeypatch) -> None:
    malformed = tmp_path / "malformed.csv"
    malformed.write_text('"broken,quote\n', encoding="utf-8")
    with pytest.raises(ContactFileError, match="malformed"):
        read_contact_table(malformed)

    oversized = tmp_path / "large.csv"
    oversized.write_bytes(b"first_name\n" + b"A" * 32)
    monkeypatch.setattr("kara.infrastructure.import_export.contacts.MAX_IMPORT_BYTES", 16)
    with pytest.raises(ContactFileError, match="32 MiB"):
        read_contact_table(oversized)


def test_xlsx_export_has_text_cells_not_formulas(tmp_path: Path) -> None:
    destination = tmp_path / "safe.xlsx"
    export_contact_table(
        destination,
        ContactFileFormat.XLSX,
        ("Name",),
        (ContactExportRow(("=1+1",)),),
    )
    workbook = load_workbook(destination, data_only=False)
    try:
        cell = workbook["Contacts"]["A2"]
        assert cell.data_type == "s"
        assert cell.value == "'=1+1"
    finally:
        workbook.close()


def test_mapping_validation_reports_overlong_categories_and_tags(tmp_path: Path) -> None:
    source = tmp_path / "overlong-labels.csv"
    source.write_text(
        "name,last name,mobile,category,tags\n"
        f"Category,Family,09121111111,{'c' * 101},valid-tag\n"
        f"Tag,Family,09122222222,valid-category,{'t' * 101}\n",
        encoding="utf-8",
    )
    preview = read_contact_table(source)
    validation = validate_contact_mapping(preview, suggest_contact_mapping(preview.columns))

    assert validation.valid_rows == ()
    assert [issue.source_row for issue in validation.issues] == [2, 3]
    assert "Category" in validation.issues[0].message
    assert "tag" in validation.issues[1].message


def test_contact_mapping_field_options_are_unique() -> None:
    fields = [field for field, _label in CONTACT_IMPORT_FIELDS]
    assert len(fields) == len(set(fields))
