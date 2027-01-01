"""Import rectangular tables without changing source order or guessing cell types."""

import json
from io import BytesIO
from zipfile import ZipFile

from openpyxl import load_workbook

from . import engine


def _unique(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError
    return record


def _json(raw):
    records = json.loads(
        raw.decode("utf-8-sig"),
        object_pairs_hook=_unique,
        parse_int=str,
        parse_float=str,
        parse_constant=_reject,
    )
    if not isinstance(records, list) or not records or not isinstance(records[0], dict):
        raise ValueError
    names = list(records[0])
    keys = records[0].keys()
    if len(records) > 100_000 or not 1 <= len(names) <= 100:
        raise ValueError
    rows = []
    for item in records:
        if not isinstance(item, dict) or item.keys() != keys:
            raise ValueError
        rows.append([item[name] for name in names])
    return names, rows


def _reject(_):
    raise ValueError


def _cell(cell):
    if cell.value is None:
        return ""
    if cell.data_type == "s":
        return cell.value
    if (
        type(cell.value) is int
        and cell.number_format == "General"
        and abs(cell.value) < 10**15
    ):
        return str(cell.value)
    raise ValueError


def _xlsx(raw):
    stream = BytesIO(raw)
    with ZipFile(stream) as archive:
        if sum(entry.file_size for entry in archive.infolist()) > 25_000_000:
            raise ValueError
    book = load_workbook(stream, read_only=True, keep_links=False)
    try:
        if len(book.sheetnames) != 1:
            raise ValueError
        sheet = book.worksheets[0]
        sheet.reset_dimensions()
        source = sheet.iter_rows()
        names = [_cell(c) for c in next(source)]
        if not 1 <= len(names) <= 100:
            raise ValueError
        rows = []
        size = 0
        for cells in source:
            if len(cells) > len(names) or len(rows) >= 100_000:
                raise ValueError
            row = [_cell(c) for c in cells] + [""] * (len(names) - len(cells))
            # Shared strings can expand far beyond the XML size.
            size += len(names) + sum(len(value.encode()) for value in row)
            if size > 25_000_000:
                raise ValueError
            rows.append(row)
        return names, rows
    finally:
        book.close()


def parse(raw, fmt):
    if fmt == "csv":
        return engine.parse(raw)
    try:
        names, rows = {"json": _json, "xlsx": _xlsx}[fmt](raw)
        if not 1 <= len(rows) <= 100_000 or not 1 <= len(names) <= 100:
            raise ValueError
        if len(set(names)) != len(names) or any(
            not n.strip() or len(n) > 256 for n in names
        ):
            raise ValueError
        for row in [names, *rows]:
            for value in row:
                if not isinstance(value, str) or "\x00" in value or len(value) > 131072:
                    raise ValueError
                value.encode("utf-8")
        return names, rows
    except Exception:
        # Parser exceptions can contain private source values.
        raise ValueError(
            "Use a single text worksheet or a JSON array of uniform records with strings or numbers"
        ) from None
