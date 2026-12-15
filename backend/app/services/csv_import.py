import csv
import io
from dataclasses import dataclass
from datetime import date, datetime

MAX_CHARS = 1_000_000
MAX_ROWS = 5000
DELIMITERS = (",", ";", "\t")


class CsvError(ValueError):
    pass


@dataclass
class RowError:
    row: int
    message: str


def _delimiter(header_line: str) -> str:
    return max(DELIMITERS, key=header_line.count) if any(d in header_line for d in DELIMITERS) else ","


def read_rows(content: str, columns: tuple[str, ...], required: tuple[str, ...]) -> list[tuple[int, dict[str, str]]]:
    if len(content) > MAX_CHARS:
        raise CsvError("The file is too large")
    text = content.lstrip("﻿")
    if not text.strip():
        raise CsvError("The file is empty")
    delimiter = _delimiter(text.splitlines()[0])
    rows: list[tuple[int, dict[str, str]]] = []
    try:
        reader = csv.reader(io.StringIO(text), delimiter=delimiter)
        header = [name.strip().lower() for name in next(reader)]
        missing = [name for name in required if name not in header]
        if missing:
            raise CsvError(f"Missing columns: {', '.join(missing)}")
        for values in reader:
            if not any(value.strip() for value in values):
                continue
            if len(rows) >= MAX_ROWS:
                raise CsvError(f"Too many rows, the limit is {MAX_ROWS}")
            record = {name: values[index].strip() if index < len(values) else "" for index, name in enumerate(header)}
            rows.append((reader.line_num, {name: record.get(name, "") for name in columns}))
    except csv.Error:
        raise CsvError("The file is not valid CSV") from None
    return rows


def parse_date(value: str) -> date | None:
    for pattern in ("%Y-%m-%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(value.strip(), pattern).date()
        except ValueError:
            continue
    return None
