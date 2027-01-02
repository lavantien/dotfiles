import argparse
import csv
import math
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import NamedTuple, Never

from pipelines import config, trace
from pipelines.config.films import (
    COLUMN_GROUP,
    COLUMN_IMDB_RATING,
    COLUMN_IMDB_VOTES,
    COLUMN_MINUTES,
    COLUMN_RELEASED,
    COLUMN_RT_AUDIENCE,
    COLUMN_RT_CRITICS,
    COLUMN_STATUS,
    COLUMN_TITLE,
    COMMA_SPACE,
    OPTION_OUT,
    OPTION_RATINGS,
    SERIES_GROUPS,
    TAB,
    Status,
)
from pipelines.config.score import (
    ALPHA,
    ARGUMENT_NEED,
    AUDIENCE_WEIGHT,
    BASIS_AUDIENCE,
    BASIS_CRITICS,
    CAUSE_ABOVE,
    CAUSE_BELOW,
    CAUSE_EMPTY,
    CAUSE_HEADER,
    CAUSE_NO_FINITE_SCORE,
    CAUSE_NUMBER,
    CAUSE_RANGE,
    CAUSE_TOMATO,
    CELL_DECIMALS,
    COMMAND,
    EMPTY,
    FAIL,
    HELP_ALPHA,
    HELP_AUDIENCE_WEIGHT,
    HELP_MIN_SCORE,
    HELP_MIN_VOTES,
    HELP_OUT,
    HELP_RATINGS,
    HELP_RUNTIME_EXPONENT,
    HOURS,
    LINE_END,
    LOW_VOTES,
    MIN_SCORE,
    MIN_VOTES,
    MINUTES_PER_HOUR,
    NAME_ARGUMENTS,
    NAME_MAIN,
    NAME_RATE,
    NAME_READ,
    NAME_WRITE,
    NEEDS_FINITE,
    NEEDS_NON_NEGATIVE,
    NEEDS_UNIT,
    NEEDS_WHOLE,
    ONE,
    OPTION_ALPHA,
    OPTION_AUDIENCE_WEIGHT,
    OPTION_MIN_SCORE,
    OPTION_MIN_VOTES,
    OPTION_RUNTIME_EXPONENT,
    OUT,
    PASS,
    PERCENT,
    RATING_MAX,
    RATING_MIN,
    RATINGS_FILE,
    REASON,
    REQUIRED_COLUMNS,
    RUNTIME_EXPONENT,
    SCORE_BASIS,
    SCORE_COLUMNS,
    SCORES_FILE,
    STANDARD_HOURS,
    STEP,
    TOMATO_MAX,
    TOMATO_MIN,
    TORRENT_SCORE,
    UNSCORED,
    USAGE,
    VALUE_OPTIONS,
    VERDICT,
    VERDICTS,
    VOTE_MIN,
    ZERO,
)

FAILURES = (OSError, UnicodeError, csv.Error, ValueError)
ARITHMETIC_ERRORS = (OverflowError, ZeroDivisionError)


class TsvError(ValueError):
    pass


class Rated(NamedTuple):
    cells: dict[str, str]
    score: float | None


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> Never:
        trace.emit(trace.PREFIX, trace.FAIL, NAME_ARGUMENTS, f"error={message}")
        super().error(message)


def unit_interval(text: str) -> float:
    value = float(text)
    if not ZERO <= value <= ONE:
        raise argparse.ArgumentTypeError(ARGUMENT_NEED.format(need=NEEDS_UNIT))
    return value


def non_negative(text: str) -> float:
    value = float(text)
    if not math.isfinite(value) or value < ZERO:
        raise argparse.ArgumentTypeError(ARGUMENT_NEED.format(need=NEEDS_NON_NEGATIVE))
    return value


def finite(text: str) -> float:
    value = number(text)
    if value is None:
        raise argparse.ArgumentTypeError(ARGUMENT_NEED.format(need=NEEDS_FINITE))
    return value


def whole(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        value = -ONE
    if value < ZERO:
        raise argparse.ArgumentTypeError(ARGUMENT_NEED.format(need=NEEDS_WHOLE))
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(prog=COMMAND, usage=USAGE, allow_abbrev=False)
    parser.add_argument(OPTION_RATINGS, type=Path, default=RATINGS_FILE, help=HELP_RATINGS)
    parser.add_argument(OPTION_OUT, type=Path, default=SCORES_FILE, help=HELP_OUT)
    parser.add_argument(OPTION_ALPHA, type=unit_interval, default=ALPHA, help=HELP_ALPHA)
    parser.add_argument(OPTION_AUDIENCE_WEIGHT, type=unit_interval, default=AUDIENCE_WEIGHT, help=HELP_AUDIENCE_WEIGHT)
    parser.add_argument(
        OPTION_RUNTIME_EXPONENT, type=non_negative, default=RUNTIME_EXPONENT, help=HELP_RUNTIME_EXPONENT
    )
    parser.add_argument(OPTION_MIN_SCORE, type=finite, default=MIN_SCORE, help=HELP_MIN_SCORE)
    parser.add_argument(OPTION_MIN_VOTES, type=whole, default=MIN_VOTES, help=HELP_MIN_VOTES)
    return parser


def torrent_score(rating: float, rotten: float, hours: float, alpha: float, runtime_exponent: float) -> float:
    return rating * (rotten / PERCENT) ** alpha / (hours / STANDARD_HOURS) ** runtime_exponent


def number(cell: str) -> float | None:
    try:
        value = float(cell)
    except TypeError, ValueError:
        return None
    return value if math.isfinite(value) else None


def finish(
    cells: dict[str, str],
    verdict: str,
    basis: str = EMPTY,
    hours: float | None = None,
    score: float | None = None,
    reason: str = EMPTY,
) -> Rated:
    cells[SCORE_BASIS] = basis
    cells[HOURS] = EMPTY if hours is None else f"{hours:.{CELL_DECIMALS}f}"
    cells[TORRENT_SCORE] = EMPTY if score is None else f"{score:.{CELL_DECIMALS}f}"
    cells[VERDICT] = verdict
    cells[REASON] = reason
    return Rated(cells, score)


def rate(
    row: Mapping[str, str],
    alpha: float = ALPHA,
    audience_weight: float = AUDIENCE_WEIGHT,
    runtime_exponent: float = RUNTIME_EXPONENT,
    min_score: float = MIN_SCORE,
    min_votes: int = MIN_VOTES,
) -> Rated:
    cells = dict(row)
    if row.get(COLUMN_STATUS, EMPTY).strip() != Status.OK:
        return finish(cells, OUT)

    def reject(column: str, cell: str, cause: str = CAUSE_NUMBER, **values: object) -> Rated:
        return finish(cells, UNSCORED, reason=cause.format(column=column, text=cell.strip(), **values))

    rating_cell = row.get(COLUMN_IMDB_RATING, EMPTY)
    rating = number(rating_cell)
    if not rating_cell.strip():
        return reject(COLUMN_IMDB_RATING, rating_cell, CAUSE_EMPTY)
    if rating is None:
        return reject(COLUMN_IMDB_RATING, rating_cell)
    if not RATING_MIN <= rating <= RATING_MAX:
        return reject(COLUMN_IMDB_RATING, rating_cell, CAUSE_RANGE, low=RATING_MIN, high=RATING_MAX)
    critics_cell, audience_cell = row.get(COLUMN_RT_CRITICS, EMPTY), row.get(COLUMN_RT_AUDIENCE, EMPTY)
    critics, audience = number(critics_cell), number(audience_cell)
    for column, cell, value in (
        (COLUMN_RT_CRITICS, critics_cell, critics),
        (COLUMN_RT_AUDIENCE, audience_cell, audience),
    ):
        if cell.strip() and value is None:
            return reject(column, cell)
        if value is not None and not TOMATO_MIN <= value <= TOMATO_MAX:
            return reject(column, cell, CAUSE_RANGE, low=TOMATO_MIN, high=TOMATO_MAX)
    if critics is None and audience is None:
        return finish(cells, UNSCORED, reason=CAUSE_TOMATO)
    votes_cell = row.get(COLUMN_IMDB_VOTES, EMPTY)
    votes = number(votes_cell)
    if votes_cell.strip() and votes is None:
        return reject(COLUMN_IMDB_VOTES, votes_cell)
    if votes is not None and votes < VOTE_MIN:
        return reject(COLUMN_IMDB_VOTES, votes_cell, CAUSE_BELOW, low=VOTE_MIN)
    minutes_cell = row.get(COLUMN_MINUTES, EMPTY)
    minutes = number(minutes_cell)
    if row.get(COLUMN_GROUP, EMPTY).strip() in SERIES_GROUPS:
        hours = STANDARD_HOURS
    else:
        if minutes_cell.strip() and minutes is None:
            return reject(COLUMN_MINUTES, minutes_cell)
        if minutes is not None and minutes <= ZERO:
            return reject(COLUMN_MINUTES, minutes_cell, CAUSE_ABOVE, low=ZERO)
        hours = STANDARD_HOURS if minutes is None else minutes / MINUTES_PER_HOUR
    if critics is None:
        rotten, basis = audience, BASIS_AUDIENCE
    elif audience is None:
        rotten, basis = critics, BASIS_CRITICS
    else:
        rotten = (ONE - audience_weight) * critics + audience_weight * audience
        basis = BASIS_CRITICS
    try:
        score = torrent_score(rating, rotten, hours, alpha, runtime_exponent)
    except ARITHMETIC_ERRORS:
        score = math.nan
    if not math.isfinite(score):
        return reject(COLUMN_MINUTES, minutes_cell, CAUSE_NO_FINITE_SCORE)
    if score < min_score:
        return finish(cells, FAIL, basis, hours, score)
    if (ZERO if votes is None else votes) < min_votes:
        return finish(cells, LOW_VOTES, basis, hours, score)
    return finish(cells, PASS, basis, hours, score)


def sort_rows(rated: Sequence[Rated]) -> list[Rated]:
    def order(item: Rated) -> tuple[float, str, str]:
        return -item.score, item.cells.get(COLUMN_RELEASED, EMPTY), item.cells.get(COLUMN_TITLE, EMPTY)

    scored = [item for item in rated if item.score is not None]
    tail = [item for item in rated if item.score is None]
    return sorted(scored, key=order) + tail


def read_tsv(path: Path, required: Sequence[str] = REQUIRED_COLUMNS) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(encoding=config.READ_ENCODING, newline=EMPTY) as stream:
        reader = csv.DictReader(stream, delimiter=TAB, restval=EMPTY, quoting=csv.QUOTE_NONE)
        columns = list(reader.fieldnames or ())
        missing = [column for column in required if column not in columns]
        if missing:
            raise TsvError(CAUSE_HEADER.format(path=path, columns=COMMA_SPACE.join(missing)))
        return columns, list(reader)


def write_tsv(path: Path, columns: Sequence[str], rows: Iterable[Mapping[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding=config.WRITE_ENCODING, newline=EMPTY) as stream:
        writer = csv.writer(stream, delimiter=TAB, lineterminator=LINE_END, quoting=csv.QUOTE_NONE, quotechar=None)
        writer.writerow(columns)
        for row in rows:
            writer.writerow([row.get(column, EMPTY) for column in columns])


def main(argv: list[str] | None = None) -> int:
    arguments = build_parser().parse_args(argv)
    options = {name: getattr(arguments, name) for name in VALUE_OPTIONS}
    detail = f"ratings={arguments.ratings} scores={arguments.out}"
    trace.emit(
        trace.PREFIX, trace.ENTRY, NAME_MAIN, detail + "".join(f" {name}={value}" for name, value in options.items())
    )
    step = NAME_READ
    try:
        columns, rows = read_tsv(arguments.ratings)
        trace.emit(trace.PREFIX, STEP, step, f"rows={len(rows)}")
        step = NAME_RATE
        rated = sort_rows([rate(row, **options) for row in rows])
        trace.emit(trace.PREFIX, STEP, step, f"rows={len(rated)}")
        step = NAME_WRITE
        write_tsv(arguments.out, [*columns, *SCORE_COLUMNS], (item.cells for item in rated))
        trace.emit(trace.PREFIX, STEP, step, f"scores={arguments.out} rows={len(rated)}")
    except FAILURES as error:
        trace.emit(trace.PREFIX, trace.FAIL, step, f"error={error}")
        return config.EXIT_FAIL
    counts = Counter(item.cells[VERDICT] for item in rated)
    detail = f"scores={arguments.out} rows={len(rated)}" + "".join(f" {name}={counts[name]}" for name in VERDICTS)
    trace.emit(trace.PREFIX, trace.EXIT, NAME_MAIN, detail)
    return config.EXIT_OK
