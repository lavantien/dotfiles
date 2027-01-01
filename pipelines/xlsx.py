import argparse
import math
import re
import sys
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from itertools import chain
from pathlib import Path

from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from pipelines.config import EXIT_FAIL, EXIT_OK, NAME
from pipelines.config.docx import DECODE_STRICT, LIST_SEPARATOR, NO_LINE, OK, OUTPUT_ARGUMENT
from pipelines.config.xlsx import (
    CELL_LIMIT,
    COMMAND,
    EMPTY_SHEET_NAME,
    FIRST_SHEET_NUMBER,
    FORBIDDEN_SHEET_CHARACTERS,
    FROZEN_HEADER,
    HEADER_FILL,
    HEADER_FONT,
    HEADER_ROW,
    LONG_CELL_ERROR,
    NUMBER_DIGITS,
    NUMBER_PATTERN,
    OUT_HELP,
    OUTPUT_NAME,
    READ_WORKERS,
    SHEET_NAME_LIMIT,
    SHEET_NUMBER_SEPARATOR,
    SHEET_REPLACEMENT,
    STEP_READ,
    STEP_XLSX,
    TABLES_ARGUMENT,
    TABLES_HELP,
    USAGE,
    WIDTH_CAP,
    WIDTH_PADDING,
)
from pipelines.source import Rows, SourceError, read_table
from pipelines.trace import ENTRY, EXIT, FAIL, PREFIX, emit

NUMBER = re.compile(NUMBER_PATTERN)
FLOAT_MARKS = (".", "e", "E")


@dataclass(frozen=True)
class TableFile:
    path: Path
    header: tuple[str, ...]
    rows: Rows


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=f"python -m {NAME} {COMMAND}", usage=USAGE)
    parser.add_argument(TABLES_ARGUMENT, nargs="+", type=Path, required=True, help=TABLES_HELP)
    parser.add_argument(OUTPUT_ARGUMENT, type=Path, help=OUT_HELP)
    return parser


def entry_detail(options: argparse.Namespace) -> str:
    tables = LIST_SEPARATOR.join(str(path) for path in options.tables)
    return f"tables=[{tables}] out={output_path(options.tables, options.out)}"


def output_path(tables: Sequence[Path], out: Path | None) -> Path:
    if out is not None:
        return out
    return tables[0].parent / OUTPUT_NAME


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    try:
        options = build_parser().parse_args(arguments)
    except SystemExit as error:
        return EXIT_OK if error.code is None else int(error.code)
    emit(PREFIX, ENTRY, COMMAND, entry_detail(options))
    code = EXIT_FAIL
    detail = ""
    try:
        code, detail = run(options)
    except (SourceError, OSError, ValueError) as error:
        emit(PREFIX, FAIL, COMMAND, failure(error))
    emit(PREFIX, EXIT, COMMAND, " ".join(part for part in (f"code={code}", detail) if part))
    return code


def failure(error: Exception) -> str:
    text = error.cause if isinstance(error, SourceError) else str(error)
    return f"error={type(error).__name__}: {' '.join(text.splitlines())}"


def run(options: argparse.Namespace) -> tuple[int, str]:
    tables = read_tables(options.tables)
    for table in tables:
        detail = f"file={table.path} rows={len(table.rows)} columns={len(table.header)}"
        emit(PREFIX, OK, COMMAND, f"step={STEP_READ} {detail}")
    target = output_path(options.tables, options.out)
    target.parent.mkdir(parents=True, exist_ok=True)
    workbook = compose(tables)
    workbook.save(target)
    emit(PREFIX, OK, COMMAND, f"step={STEP_XLSX} file={target} sheets=[{LIST_SEPARATOR.join(workbook.sheetnames)}]")
    return EXIT_OK, f"file={target}"


def read_tables(paths: Sequence[Path]) -> list[TableFile]:
    with ThreadPoolExecutor(max_workers=min(len(paths), READ_WORKERS)) as pool:
        return list(pool.map(read_one, paths))


def read_one(path: Path) -> TableFile:
    header, rows = read_table(path, path, NO_LINE, DECODE_STRICT)
    check_cells(path, header, rows)
    return TableFile(path, header, rows)


def check_cells(path: Path, header: tuple[str, ...], rows: Rows) -> None:
    for number, row in enumerate(chain((header,), rows), start=1):
        for column, text in enumerate(row, start=1):
            if len(text) > CELL_LIMIT:
                raise SourceError(
                    path,
                    NO_LINE,
                    LONG_CELL_ERROR.format(path=path, row=number, column=column, length=len(text), limit=CELL_LIMIT),
                )


def compose(tables: Sequence[TableFile]) -> Workbook:
    workbook = Workbook()
    workbook.remove(workbook.active)
    taken: set[str] = set()
    for table in tables:
        title = sheet_title(table.path, taken)
        taken.add(title.casefold())
        write_sheet(workbook.create_sheet(title), table)
    blank_properties(workbook)
    return workbook


def sheet_title(path: Path, taken: set[str]) -> str:
    stem = "".join(SHEET_REPLACEMENT if char in FORBIDDEN_SHEET_CHARACTERS else char for char in path.stem)
    base = stem[:SHEET_NAME_LIMIT]
    if not base.strip():
        base = EMPTY_SHEET_NAME
    title = base
    number = FIRST_SHEET_NUMBER
    while title.casefold() in taken:
        suffix = f"{SHEET_NUMBER_SEPARATOR}{number}"
        title = f"{base[: SHEET_NAME_LIMIT - len(suffix)]}{suffix}"
        number += 1
    return title


def write_sheet(sheet: Worksheet, table: TableFile) -> None:
    lengths = [0] * len(table.header)
    for number, row in enumerate(chain((table.header,), table.rows), start=1):
        values = list(row) if number == HEADER_ROW else [cell_value(text) for text in row]
        sheet.append(values)
        for column, value in enumerate(values):
            lengths[column] = max(lengths[column], 0 if value is None else len(str(value)))
    for cell in sheet[HEADER_ROW]:
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
    sheet.freeze_panes = FROZEN_HEADER
    for column, length in enumerate(lengths, start=1):
        sheet.column_dimensions[get_column_letter(column)].width = min(length, WIDTH_CAP) + WIDTH_PADDING


def cell_value(text: str) -> str | int | float | None:
    if NUMBER.fullmatch(text) is None:
        return text or None
    if any(mark in text for mark in FLOAT_MARKS):
        number = float(text)
        return number if math.isfinite(number) else text
    whole = text.lstrip("+-").lstrip("0")
    return text if len(whole) > NUMBER_DIGITS else int(text)


def blank_properties(workbook: Workbook) -> None:
    workbook.properties.creator = ""
    workbook.properties.lastModifiedBy = ""
