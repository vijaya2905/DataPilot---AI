"""Read tabular values only. Keep original strings for preview and export."""
import csv
from io import BytesIO, TextIOWrapper
from zipfile import ZipFile

import pandas as pd
from openpyxl import load_workbook

MAX_BYTES = 20 * 1024 * 1024
MAX_CELLS = 2_000_000
MAX_COLUMNS = 500


class InvalidDataset(ValueError):
    pass


def table(rows):
    header = next(rows, None)
    if not header or len(header) > MAX_COLUMNS:
        raise InvalidDataset("Provide a header with 1 to 500 columns.")
    names = [str(v).strip() if v is not None else "" for v in header]
    if not all(names) or len(set(names)) != len(names):
        raise InvalidDataset("Column names must be nonempty and unique.")
    records = []
    for row in rows:
        if not row:
            continue
        if len(row) != len(names):
            raise InvalidDataset("Each row must have the same width as the header.")
        if (len(records) + 1) * len(names) > MAX_CELLS:
            raise InvalidDataset("This local version supports up to two million cells.")
        records.append([None if isinstance(v, str) and not v.strip() else v for v in row])
    return pd.DataFrame(records, columns=names, dtype=object)


def read_table(data, extension):
    if not data:
        raise InvalidDataset("The file is empty. Choose a file with a header row.")
    stream = BytesIO(data)
    if extension == "csv":
        if b"\0" in data:
            raise InvalidDataset("Use a UTF-8 CSV file without binary content.")
        reader = csv.reader(TextIOWrapper(stream, encoding="utf-8-sig", newline=""), strict=True)
        return table(reader)

    if extension != "xlsx":
        raise InvalidDataset("Only CSV and XLSX files are supported.")
    with ZipFile(stream) as archive:
        members = archive.infolist()
        if len(members) > 2000 or sum(m.file_size for m in members) > 80 * 1024**2:
            raise InvalidDataset("Workbook is too large when expanded.")
        if any(m.filename.lower().endswith("vbaproject.bin") for m in members):
            raise InvalidDataset("Macro-enabled workbooks are unsupported.")
        if "xl/workbook.xml" not in archive.namelist():
            raise InvalidDataset("Choose a valid Excel workbook saved as XLSX.")
    book = load_workbook(stream, read_only=True, data_only=True, keep_links=False)
    try:
        sheet = book.worksheets[0]
        if not sheet.max_column or not sheet.max_row:
            sheet.calculate_dimension(force=True)
        width, height = sheet.max_column, sheet.max_row
        if not width or not height or width > MAX_COLUMNS or width * (height - 1) > MAX_CELLS:
            raise InvalidDataset("Check the worksheet dimensions or export it to CSV.")
        return table(sheet.values)
    finally:
        book.close()


def export_csv(frame):
    # Spreadsheet programs can interpret strings beginning with operators as formulas.
    def safe(value):
        if isinstance(value, str) and value.replace("\ufeff","").lstrip().startswith(("=", "+", "-", "@")):
            if value.startswith("-"):
                try:
                    float(value)
                    return value
                except ValueError:
                    pass
            return "'" + value
        return value

    output = frame.map(safe)
    output.columns = [safe(name) for name in frame.columns]
    return output.to_csv(index=False, quoting=csv.QUOTE_ALL).encode("utf-8-sig")
