import argparse
import re
import sys
import unicodedata
from calendar import monthrange
from collections import Counter
from collections.abc import Callable
from datetime import date
from itertools import zip_longest
from pathlib import Path

from pipelines import trace
from pipelines.config import EXIT_FAIL, EXIT_OK, READ_ENCODING, WRITE_ENCODING
from pipelines.config import films as config

CAUSE_FORMAT = "the {column} cell holds a format character such as a byte order mark or a zero width space"
FORMAT_CATEGORY = "Cf"
UNICODE_FORM = "NFC"


class TableError(Exception):
    def __init__(self, file: str, rows: list[int | None], causes: list[str]) -> None:
        super().__init__(file, rows, causes)
        self.file = file
        self.rows = rows
        self.causes = causes


class CatalogError(TableError):
    pass


def step(name: str, detail: str) -> None:
    trace.emit(config.PREFIX, config.STEP, name, detail)


def skip(name: str, detail: str) -> None:
    trace.emit(config.PREFIX, trace.SKIP, name, detail)


def fail(name: str, detail: str) -> None:
    trace.emit(config.PREFIX, trace.FAIL, name, detail, sys.stderr)


def run(
    name: str, parser: argparse.ArgumentParser, work: Callable[[argparse.Namespace], str], argv: list[str] | None = None
) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    options = parser.parse_args(args)
    trace.emit(config.PREFIX, trace.ENTRY, name, f"argv={config.SPACE.join(args)}")
    try:
        detail = work(options)
    except TableError as error:
        for number, cause in zip(error.rows, error.causes, strict=True):
            where = "" if number is None else f" row={number}"
            fail(name, f"file={error.file}{where} cause={cause}")
    except config.FETCH_ERRORS as error:
        fail(name, f"{type(error).__name__}: {error}")
    except Exception as error:
        fail(name, f"error={type(error).__name__}: {error}")
    else:
        trace.emit(config.PREFIX, trace.EXIT, name, detail)
        return EXIT_OK
    trace.emit(config.PREFIX, trace.EXIT, name, f"{config.OUTCOME_FAIL} code={EXIT_FAIL}", sys.stderr)
    return EXIT_FAIL


def header_cause(cells: list[str], header: tuple[str, ...]) -> str:
    pairs = zip_longest(cells, header, fillvalue="")
    for number, (found, expected) in enumerate(pairs, start=1):
        if found != expected:
            return config.CAUSE_HEADER.format(number=number, found=found, expected=expected)
    return ""


def parse_table(path: Path, header: tuple[str, ...]) -> list[tuple[int, list[str]]]:
    file = path.as_posix()
    try:
        raw = path.read_bytes()
    except OSError as error:
        raise TableError(file, [None], [config.CAUSE_FILE_UNREADABLE.format(error=error)]) from error
    line_end = config.NEWLINE.encode(config.ASCII)
    carriage = config.CARRIAGE_RETURN.encode(config.ASCII)
    rows: list[tuple[int, list[str]]] = []
    numbers: list[int] = []
    causes: list[str] = []
    started = False
    for number, chunk in enumerate(raw.split(line_end), start=1):
        line = chunk.removesuffix(carriage)
        if not line:
            continue
        try:
            cells = line.decode(READ_ENCODING if not started else WRITE_ENCODING).split(config.TAB)
        except UnicodeDecodeError:
            numbers.append(number)
            causes.append(config.CAUSE_LINE_UTF8)
            continue
        if not started:
            started = True
            cause = header_cause(cells, header)
            if cause:
                raise TableError(file, [number], [cause])
            continue
        if len(cells) > len(header):
            numbers.append(number)
            causes.append(config.CAUSE_CELLS.format(count=len(cells), expected=len(header)))
            continue
        rows.append((number, cells + [""] * (len(header) - len(cells))))
    if numbers:
        raise TableError(file, numbers, causes)
    return rows


def write_table(path: Path, rows: list[dict[str, str]], header: tuple[str, ...]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [config.TAB.join(header), *(config.TAB.join(row[column] for column in header) for row in rows)]
    path.write_text(config.NEWLINE.join(lines) + config.NEWLINE, encoding=WRITE_ENCODING, newline=config.NEWLINE)
    return len(rows)


def read_table(path: Path, header: tuple[str, ...]) -> list[dict[str, str]]:
    return [dict(zip(header, cells, strict=True)) for _, cells in parse_table(path, header)]


def split_rt(cell: str) -> tuple[str, tuple[str, ...]]:
    identifier, separator, mapping = cell.partition(config.PIPE)
    if not separator:
        return identifier, ()
    return identifier, tuple(mapping.split(config.COMMA))


def season_numbers(season: str) -> list[int]:
    return [int(number) for number in season.split(config.COMMA)]


def group_of(text: str) -> config.Group | None:
    try:
        return config.Group(text)
    except ValueError:
        return None


def title_key(text: str) -> str:
    folded = unicodedata.normalize(UNICODE_FORM, text).casefold()
    return folded.replace(config.TYPOGRAPHIC_APOSTROPHE, config.STRAIGHT_APOSTROPHE)


def released_cause(text: str) -> str:
    match = re.fullmatch(config.RELEASED_PATTERN, text)
    if match is None:
        return config.CAUSE_RELEASED_FORM.format(text=text)
    year_text, month_text, day_text = match.groups()
    year = int(year_text)
    if month_text is None:
        if year in config.YEAR_ONLY_YEARS:
            return ""
        return config.CAUSE_RELEASED_YEAR.format(text=text)
    month = int(month_text)
    day = int(day_text) if day_text is not None else 1
    try:
        first = date(year, month, day)
    except ValueError:
        return config.CAUSE_RELEASED_CALENDAR.format(text=text)
    last = date(year, month, day) if day_text is not None else date(year, month, monthrange(year, month)[1])
    if first < config.WINDOW_START or last > config.WINDOW_END:
        return config.CAUSE_RELEASED_WINDOW.format(text=text)
    return ""


def season_causes(season: str, group: str) -> list[str]:
    if not season:
        return [config.CAUSE_SEASON_EMPTY.format(group=group)]
    if re.fullmatch(config.SEASON_PATTERN, season) is None:
        return [config.CAUSE_SEASON_SHAPE.format(text=season)]
    seen: set[str] = set()
    for number in season.split(config.COMMA):
        if number in seen:
            return [config.CAUSE_SEASON_REPEAT.format(number=number)]
        seen.add(number)
    return []


def rt_causes(cell: str, kind: config.Group | None, seasons: int) -> list[str]:
    if not cell or kind is None:
        return []
    identifier, mapping = split_rt(cell)
    shaped = re.fullmatch(config.RT_ID_PATTERN, identifier) is not None
    if not shaped or not all(re.fullmatch(config.RT_SEASON_PATTERN, part) for part in mapping):
        return [config.CAUSE_RT.format(text=cell)]
    if not mapping:
        return []
    if kind in config.SERIES_GROUPS:
        if len(mapping) == seasons:
            return []
        return [config.CAUSE_RT_MAPPING_COUNT.format(mapped=len(mapping), seasons=seasons)]
    return [config.CAUSE_RT_MAPPING_GROUP.format(group=kind)]


def cell_causes(column: str, cell: str) -> list[str]:
    if cell != cell.strip():
        return [config.CAUSE_SPACE.format(column=column)]
    if config.CARRIAGE_RETURN in cell:
        return [config.CAUSE_LINE_BREAK.format(column=column)]
    if any(unicodedata.category(char) == FORMAT_CATEGORY for char in cell):
        return [CAUSE_FORMAT.format(column=column)]
    return []


def value_causes(row: dict[str, str]) -> list[str]:
    group = row[config.COLUMN_GROUP]
    season = row[config.COLUMN_SEASON]
    kind = group_of(group)
    causes = []
    if not title_key(row[config.COLUMN_TITLE]):
        causes.append(config.CAUSE_TITLE_EMPTY)
    if kind in config.SERIES_GROUPS:
        causes.extend(season_causes(season, group))
    elif kind is not None and season:
        causes.append(config.CAUSE_SEASON_FILLED.format(text=season, group=group))
    if kind is None:
        causes.append(config.CAUSE_GROUP.format(text=group, groups=config.COMMA_SPACE.join(config.Group)))
    released = released_cause(row[config.COLUMN_RELEASED])
    if released:
        causes.append(released)
    if not row[config.COLUMN_OUTLET] and row[config.COLUMN_STATUS] != config.Status.OUT:
        causes.append(config.CAUSE_OUTLET_EMPTY)
    imdb = row[config.COLUMN_IMDB]
    if imdb and re.fullmatch(config.IMDB_ID_PATTERN, imdb) is None:
        causes.append(config.CAUSE_IMDB.format(text=imdb))
    seasons = len(season.split(config.COMMA)) if kind in config.SERIES_GROUPS else 0
    causes.extend(rt_causes(row[config.COLUMN_RT], kind, seasons))
    source = row[config.COLUMN_SOURCE]
    if source and not source.startswith(config.SOURCE_SCHEMES):
        causes.append(config.CAUSE_SOURCE.format(text=source))
    status = row[config.COLUMN_STATUS]
    if not any(status == value for value in config.Status):
        causes.append(config.CAUSE_STATUS.format(text=status))
    return causes


def validate_row(row: dict[str, str]) -> list[str]:
    causes = [cause for column, cell in row.items() for cause in cell_causes(column, cell)]
    causes.extend(value_causes(row))
    return causes


def catalog_files(folder: Path) -> list[Path]:
    try:
        found = [path for path in folder.iterdir() if path.is_file() and path.suffix.lower() == config.TSV_SUFFIX]
    except OSError as error:
        raise CatalogError(folder.as_posix(), [None], [config.CAUSE_FILE_UNREADABLE.format(error=error)]) from error
    return sorted(found, key=lambda path: path.name)


def load_catalog(folder: Path) -> list[dict[str, str]]:
    files = catalog_files(folder)
    if not files:
        raise CatalogError(folder.as_posix(), [None], [config.CAUSE_FOLDER_NO_FILES])
    rows: list[dict[str, str]] = []
    first_seen: dict[tuple[str, str], tuple[str, int]] = {}
    for path in files:
        try:
            lines = parse_table(path, config.CATALOG_HEADER)
        except TableError as error:
            raise CatalogError(error.file, error.rows, error.causes) from error
        numbers: list[int] = []
        causes: list[str] = []
        for number, cells in lines:
            row = dict(zip(config.CATALOG_HEADER, cells, strict=True))
            row_causes = validate_row(row)
            title = row[config.COLUMN_TITLE]
            key = (title_key(title), row[config.COLUMN_SEASON])
            earlier = first_seen.get(key)
            if earlier is not None:
                row_causes.append(
                    config.CAUSE_DUPLICATE.format(title=title, season=key[1], file=earlier[0], number=earlier[1])
                )
            if row_causes:
                numbers.extend([number] * len(row_causes))
                causes.extend(row_causes)
            else:
                rows.append(row)
                first_seen.setdefault(key, (path.name, number))
        if numbers:
            raise CatalogError(path.as_posix(), numbers, causes)
    return rows


def check(options: argparse.Namespace) -> str:
    rows = load_catalog(options.catalog)
    live = [row for row in rows if row[config.COLUMN_STATUS] == config.Status.OK]
    counts = Counter(row[config.COLUMN_GROUP] for row in rows)
    for group in config.Group:
        step(config.STEP_GROUP, f"group={group} rows={counts[group]}")
    return f"{config.OUTCOME_OK} rows={len(rows)} ok={len(live)} out={len(rows) - len(live)}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog=config.NAME_CATALOG, usage=config.USAGE_CATALOG)
    parser.add_argument(config.OPTION_CATALOG, type=Path, default=config.DEFAULT_CATALOG, help=config.HELP_CATALOG)
    return run(config.NAME_CATALOG, parser, check, argv)
