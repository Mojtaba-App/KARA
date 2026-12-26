"""Bounded contact table parsing and atomic CSV/XLSX/TXT export."""

from __future__ import annotations

import codecs
import csv
import io
import os
import tempfile
import zipfile
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.cell import WriteOnlyCell

MAX_IMPORT_BYTES = 32 * 1024 * 1024
MAX_IMPORT_ROWS = 100_000
MAX_IMPORT_COLUMNS = 128
MAX_CELL_CHARACTERS = 50_000
MAX_XLSX_UNCOMPRESSED_BYTES = 128 * 1024 * 1024
MAX_XLSX_MEMBERS = 512
MAX_XLSX_MEMBER_RATIO = 1_000


class ContactFileFormat(StrEnum):
    """Supported contact table formats."""

    CSV = "csv"
    XLSX = "xlsx"
    TXT = "txt"


class ContactFileError(ValueError):
    """Raised when a transfer file is invalid, unsupported, or exceeds safety limits."""


@dataclass(frozen=True, slots=True)
class ContactTablePreview:
    """Raw bounded rows and detected file settings, before field mapping."""

    path: Path
    columns: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]
    source_row_numbers: tuple[int, ...]
    encoding: str
    delimiter: str
    has_header: bool


@dataclass(frozen=True, slots=True)
class ContactExportRow:
    """One plain-text projection whose column order matches the export selection."""

    values: tuple[str, ...]


_HEADER_ALIASES = frozenset(
    {
        "name",
        "full name",
        "first name",
        "firstname",
        "last name",
        "lastname",
        "surname",
        "mobile",
        "mobile number",
        "cell phone",
        "phone",
        "phone number",
        "landline",
        "landline number",
        "telephone",
        "extension",
        "organization",
        "company",
        "department",
        "job title",
        "title",
        "email",
        "e-mail",
        "address",
        "description",
        "notes",
        "category",
        "group",
        "tag",
        "tags",
        "نام",
        "نام کامل",
        "نام خانوادگی",
        "شماره همراه",
        "موبایل",
        "تلفن",
        "تلفن ثابت",
        "داخلی",
        "سازمان",
        "شرکت",
        "واحد",
        "دپارتمان",
        "سمت",
        "عنوان شغلی",
        "ایمیل",
        "رایانامه",
        "نشانی",
        "آدرس",
        "توضیحات",
        "دسته",
        "دسته بندی",
        "دسته‌بندی",
        "برچسب",
        "برچسب ها",
        "برچسب‌ها",
    }
)


def _clean_cell(value: object) -> str:
    if value is None:
        return ""
    isoformat = getattr(value, "isoformat", None)
    if callable(isoformat):
        text = str(isoformat())
    else:
        text = str(value)
    if len(text) > MAX_CELL_CHARACTERS:
        raise ContactFileError("A cell exceeds the 50,000-character safety limit.")
    if any(ord(character) < 32 and character not in "\t\r\n" for character in text):
        raise ContactFileError("The file contains unsupported control characters.")
    return text


def _decode_text(data: bytes) -> tuple[str, str]:
    candidates: list[str] = []
    if data.startswith(codecs.BOM_UTF8):
        candidates.append("utf-8-sig")
    elif data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        candidates.append("utf-16")
    else:
        candidates.extend(("utf-8", "utf-16"))
    candidates.append("cp1256")
    for encoding in candidates:
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError:
            continue
        if any(ord(character) < 32 and character not in "\t\r\n" for character in text):
            continue
        return text, encoding
    raise ContactFileError("Text encoding is not supported or the file is malformed.")


def _detect_delimiter(text: str, suffix: str) -> str:
    sample = text[:8192]
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        return "\t" if suffix == ".txt" else ","


def _is_header_row(row: Sequence[str]) -> bool:
    return any(" ".join(value.casefold().split()) in _HEADER_ALIASES for value in row)


def _read_text_rows(path: Path) -> tuple[list[list[str]], str, str]:
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise ContactFileError("The selected file could not be read.") from exc
    if len(data) > MAX_IMPORT_BYTES:
        raise ContactFileError("The selected file exceeds the 32 MiB import limit.")
    text, encoding = _decode_text(data)
    delimiter = _detect_delimiter(text, path.suffix.casefold())
    rows: list[list[str]] = []
    try:
        reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
        for row_number, row in enumerate(reader, start=1):
            if row_number > MAX_IMPORT_ROWS + 1:
                raise ContactFileError("The selected file exceeds the 100,000-row import limit.")
            if not row or not any(value.strip() for value in row):
                continue
            if len(row) > MAX_IMPORT_COLUMNS:
                raise ContactFileError("The selected file exceeds the 128-column import limit.")
            rows.append([_clean_cell(value) for value in row])
    except csv.Error as exc:
        raise ContactFileError("The delimited text file is malformed.") from exc
    return rows, encoding, delimiter


def _validate_xlsx_container(path: Path) -> None:
    try:
        with zipfile.ZipFile(path) as archive:
            members = archive.infolist()
            if len(members) > MAX_XLSX_MEMBERS:
                raise ContactFileError("The workbook contains too many internal components.")
            if sum(member.file_size for member in members) > MAX_XLSX_UNCOMPRESSED_BYTES:
                raise ContactFileError("The workbook expands beyond the 128 MiB safety limit.")
            if "xl/workbook.xml" not in archive.namelist():
                raise ContactFileError("The selected file is not a valid XLSX workbook.")
            for member in members:
                if (
                    member.file_size > 1_048_576
                    and member.file_size / max(member.compress_size, 1) > MAX_XLSX_MEMBER_RATIO
                ):
                    raise ContactFileError("The workbook has an unsafe compression ratio.")
    except ContactFileError:
        raise
    except (OSError, zipfile.BadZipFile) as exc:
        raise ContactFileError("The selected XLSX file is invalid or damaged.") from exc


def _read_xlsx_rows(path: Path) -> tuple[list[list[str]], str, str]:
    if path.stat().st_size > MAX_IMPORT_BYTES:
        raise ContactFileError("The selected file exceeds the 32 MiB import limit.")
    _validate_xlsx_container(path)
    workbook = None
    try:
        workbook = load_workbook(path, read_only=True, data_only=True, keep_links=False)
        if not workbook.worksheets:
            raise ContactFileError("The workbook does not contain a worksheet.")
        worksheet = workbook.worksheets[0]
        rows: list[list[str]] = []
        for row_number, values in enumerate(worksheet.iter_rows(values_only=True), start=1):
            if row_number > MAX_IMPORT_ROWS + 1:
                raise ContactFileError("The workbook exceeds the 100,000-row import limit.")
            if len(values) > MAX_IMPORT_COLUMNS:
                raise ContactFileError("The workbook exceeds the 128-column import limit.")
            row = [_clean_cell(value) for value in values]
            if any(value.strip() for value in row):
                rows.append(row)
        return rows, "xlsx", ""
    except ContactFileError:
        raise
    except Exception as exc:
        raise ContactFileError("The workbook could not be parsed safely.") from exc
    finally:
        if workbook is not None:
            workbook.close()


def read_contact_table(
    source: Path,
    *,
    first_row_is_header: bool | None = None,
) -> ContactTablePreview:
    """Read a bounded CSV, XLSX, or delimited TXT file without changing the database."""
    path = Path(source)
    suffix = path.suffix.casefold()
    if suffix not in {".csv", ".xlsx", ".txt"}:
        raise ContactFileError("Supported import formats are CSV, XLSX, and delimited TXT.")
    try:
        if not path.is_file():
            raise ContactFileError("The selected path is not a regular file.")
        if path.stat().st_size > MAX_IMPORT_BYTES:
            raise ContactFileError("The selected file exceeds the 32 MiB import limit.")
        if suffix == ".xlsx":
            rows, encoding, delimiter = _read_xlsx_rows(path)
        else:
            rows, encoding, delimiter = _read_text_rows(path)
    except OSError as exc:
        raise ContactFileError("The selected file could not be accessed.") from exc
    if not rows:
        raise ContactFileError("The selected file does not contain any non-empty rows.")

    detected_header = _is_header_row(rows[0])
    has_header = detected_header if first_row_is_header is None else first_row_is_header
    if has_header:
        first_row = rows[0]
        columns = tuple(
            value.strip() or f"ستون {index + 1}" for index, value in enumerate(first_row)
        )
        data_rows = rows[1:]
        row_numbers = tuple(range(2, len(rows) + 1))
    else:
        width = max(len(row) for row in rows)
        columns = tuple(f"ستون {index + 1}" for index in range(width))
        data_rows = rows
        row_numbers = tuple(range(1, len(rows) + 1))
    return ContactTablePreview(
        path=path,
        columns=columns,
        rows=tuple(tuple(row) for row in data_rows),
        source_row_numbers=row_numbers,
        encoding=encoding,
        delimiter=delimiter,
        has_header=has_header,
    )


def _safe_spreadsheet_text(value: str) -> str:
    if value.lstrip(" \t\r\n").startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠")):
        value = f"'{value}"
    elif value.startswith(("\t", "\r", "\n")):
        value = f"'{value}"
    if len(value) > 32_767:
        raise ContactFileError("An XLSX cell exceeds Excel's 32,767-character limit.")
    return value


def export_contact_table(
    destination: Path,
    file_format: ContactFileFormat,
    columns: Sequence[str],
    rows: Iterable[ContactExportRow],
    *,
    overwrite: bool = False,
    cancelled: Callable[[], bool] | None = None,
) -> int:
    """Write selected contact columns safely, then atomically replace the destination."""
    target = Path(destination)
    if not columns:
        raise ContactFileError("Choose at least one column to export.")
    if target.suffix.casefold() != f".{file_format.value}":
        raise ContactFileError("The destination extension does not match the selected format.")
    if not target.parent.is_dir():
        raise ContactFileError("The destination folder does not exist.")
    if target.exists() and not overwrite:
        raise FileExistsError(target)

    temporary_path: Path | None = None
    exported_count = 0

    def check_cancelled() -> None:
        if cancelled is not None and cancelled():
            raise ContactFileError("Export cancelled; the destination was not replaced.")

    try:
        check_cancelled()
        with tempfile.NamedTemporaryFile(
            mode="wb",
            prefix=f".{target.name}.",
            suffix=".tmp",
            dir=target.parent,
            delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)
        if file_format is ContactFileFormat.XLSX:
            workbook = Workbook(write_only=True)
            worksheet = workbook.create_sheet("Contacts")
            worksheet.append([_safe_spreadsheet_text(value) for value in columns])
            for row in rows:
                if len(row.values) != len(columns):
                    raise ContactFileError("An export row does not match the chosen columns.")
                cells = []
                for value in row.values:
                    cell = WriteOnlyCell(worksheet, value=_safe_spreadsheet_text(value))
                    cell.data_type = "s"
                    cells.append(cell)
                worksheet.append(cells)
                exported_count += 1
            workbook.save(temporary_path)
        else:
            delimiter = "," if file_format is ContactFileFormat.CSV else "\t"
            encoding = "utf-8-sig" if file_format is ContactFileFormat.CSV else "utf-8"
            with temporary_path.open("w", encoding=encoding, newline="") as stream:
                writer = csv.writer(stream, delimiter=delimiter, lineterminator="\n")
                writer.writerow([_safe_spreadsheet_text(value) for value in columns])
                for row in rows:
                    if len(row.values) != len(columns):
                        raise ContactFileError("An export row does not match the chosen columns.")
                    writer.writerow([_safe_spreadsheet_text(value) for value in row.values])
                    exported_count += 1
                stream.flush()
                os.fsync(stream.fileno())
        check_cancelled()
        with temporary_path.open("r+b") as sync_stream:
            sync_stream.flush()
            os.fsync(sync_stream.fileno())
        check_cancelled()
        if overwrite:
            os.replace(temporary_path, target)
        else:
            os.link(temporary_path, target)
            temporary_path.unlink()
        temporary_path = None
    except Exception:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
        raise
    return exported_count
