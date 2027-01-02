import argparse
import datetime
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path

from pipelines import config, trace
from pipelines.config.films import (
    COLUMN_GAPS,
    COLUMN_GROUP,
    COLUMN_IMDB_RATING,
    COLUMN_IMDB_VOTES,
    COLUMN_OUTLET,
    COLUMN_RELEASED,
    COLUMN_RT_AUDIENCE,
    COLUMN_RT_CRITICS,
    COLUMN_SEASON,
    COLUMN_STATUS,
    COLUMN_TITLE,
    COMMA,
    COMMA_SPACE,
    Status,
)
from pipelines.config.render import (
    ASTERISK,
    AUDIENCE_TEXT,
    BACKSLASH,
    CAUSE_VERDICT,
    CELL_SEPARATOR,
    COLUMNS,
    COMMAND,
    COUNTS,
    DASH,
    DOCUMENT_FILE,
    ESCAPED_ASTERISK,
    ESCAPED_BACKSLASH,
    ESCAPED_PIPE,
    ESCAPED_UNDERSCORE,
    FEW_MARK,
    GAP_TEXT,
    HEADING,
    HELP_OUT,
    HELP_SCORES,
    KIND_LABELS,
    LINE_BREAKS,
    MANY_UNSCORED,
    MINIMUM_WIDTH,
    NUMBER_FORMAT,
    ONE_UNSCORED,
    OPTION_OUT,
    OPTION_SCORES,
    PERCENT_SIGN,
    PIPE,
    RATING_DECIMALS,
    REQUIRED_COLUMNS,
    ROW_END,
    ROW_START,
    SCOPE,
    SCORE,
    SEASON_PREFIX,
    SEASON_SEPARATOR,
    SPACE,
    UNDERSCORE_RUNS,
    UNSCORED_COLUMNS,
    USAGE,
)
from pipelines.config.score import (
    BASIS_AUDIENCE,
    EMPTY,
    LINE_END,
    LISTED_VERDICTS,
    LOW_VOTES,
    NAME_MAIN,
    NAME_READ,
    NAME_WRITE,
    ONE,
    SCORE_BASIS,
    SCORED_VERDICTS,
    SCORES_FILE,
    STEP,
    TORRENT_SCORE,
    UNSCORED,
    VERDICT,
    VERDICTS,
    ZERO,
)
from pipelines.films.score import FAILURES, Parser, TsvError, number, read_tsv


def escaped_underscores(match: re.Match[str]) -> str:
    return ESCAPED_UNDERSCORE * len(match[1] or match[2])


def text_cell(value: str) -> str:
    for line_break in LINE_BREAKS:
        value = value.replace(line_break, SPACE)
    marked = value.replace(BACKSLASH, ESCAPED_BACKSLASH).replace(PIPE, ESCAPED_PIPE)
    return re.sub(UNDERSCORE_RUNS, escaped_underscores, marked.replace(ASTERISK, ESCAPED_ASTERISK))


def season_suffix(season: str) -> str:
    numbers = [part.strip() for part in season.split(SEASON_SEPARATOR) if part.strip()]
    if not numbers:
        return EMPTY
    return SEASON_PREFIX + (SEASON_SEPARATOR + SEASON_PREFIX).join(numbers)


def percent(cell: str) -> str:
    value = number(cell)
    return EMPTY if value is None else f"{value:{NUMBER_FORMAT}}{PERCENT_SIGN}"


def votes_text(row: Mapping[str, str]) -> str:
    value = number(row.get(COLUMN_IMDB_VOTES, EMPTY))
    text = f"{int(ZERO if value is None else value):,}"
    return text + FEW_MARK if row.get(VERDICT, EMPTY) == LOW_VOTES else text


def critics_text(row: Mapping[str, str]) -> str:
    if row.get(SCORE_BASIS, EMPTY).strip() == BASIS_AUDIENCE:
        return AUDIENCE_TEXT
    return percent(row.get(COLUMN_RT_CRITICS, EMPTY))


def shared_cells(index: int, row: Mapping[str, str]) -> tuple[str, ...]:
    group = row.get(COLUMN_GROUP, EMPTY).strip()
    return (
        str(index),
        row.get(COLUMN_TITLE, EMPTY) + season_suffix(row.get(COLUMN_SEASON, EMPTY)),
        KIND_LABELS.get(group, group),
        row.get(COLUMN_RELEASED, EMPTY),
        row.get(COLUMN_OUTLET, EMPTY),
    )


def scored_cells(index: int, row: Mapping[str, str]) -> tuple[str, ...]:
    rating = number(row.get(COLUMN_IMDB_RATING, EMPTY))
    return (
        *shared_cells(index, row),
        EMPTY if rating is None else f"{rating:.{RATING_DECIMALS}f}",
        votes_text(row),
        critics_text(row),
        percent(row.get(COLUMN_RT_AUDIENCE, EMPTY)),
        row.get(TORRENT_SCORE, EMPTY),
    )


def missing_text(row: Mapping[str, str]) -> str:
    codes = row.get(COLUMN_GAPS, EMPTY).split(COMMA)
    return COMMA_SPACE.join(GAP_TEXT.get(code, code) for code in codes if code)


def unscored_cells(index: int, row: Mapping[str, str]) -> tuple[str, ...]:
    return (*shared_cells(index, row), missing_text(row))


def table(columns: Sequence[str], rows: Sequence[Sequence[str]]) -> list[str]:
    lines = (columns, *(tuple(text_cell(cell) for cell in row) for row in rows))
    widths = [max(MINIMUM_WIDTH, *(len(line[column]) for line in lines)) for column in range(len(columns))]
    padded = [tuple(cell.ljust(width) for cell, width in zip(line, widths, strict=True)) for line in lines]
    alignment = tuple(DASH * width for width in widths)
    return [ROW_START + CELL_SEPARATOR.join(line) + ROW_END for line in (padded[0], alignment, *padded[1:])]


def verdict_counts(rows: Sequence[Mapping[str, str]]) -> Counter[str]:
    return Counter(row.get(VERDICT, EMPTY) for row in rows)


def counts_text(counts: Counter[str]) -> str:
    unscored = counts[UNSCORED]
    return COUNTS.format(
        sum(counts[name] for name in LISTED_VERDICTS),
        sum(counts[name] for name in SCORED_VERDICTS),
        ONE_UNSCORED if unscored == ONE else MANY_UNSCORED.format(unscored),
    )


def live_rows(rows: Sequence[Mapping[str, str]]) -> list[Mapping[str, str]]:
    kept = []
    for index, row in enumerate(rows, ONE):
        verdict = row.get(VERDICT, EMPTY)
        if verdict not in VERDICTS:
            raise TsvError(
                CAUSE_VERDICT.format(
                    number=index,
                    title=row.get(COLUMN_TITLE, EMPTY),
                    verdict=verdict,
                    verdicts=COMMA_SPACE.join(VERDICTS),
                )
            )
        if row.get(COLUMN_STATUS, EMPTY).strip() == Status.OK:
            kept.append(row)
    return kept


def document(rows: Sequence[Mapping[str, str]], today: datetime.date) -> str:
    rows = live_rows(rows)
    listed = [row for row in rows if row.get(VERDICT, EMPTY) in LISTED_VERDICTS]
    unscored = [row for row in rows if row.get(VERDICT, EMPTY) == UNSCORED]
    lines = [
        HEADING,
        EMPTY,
        SCOPE,
        EMPTY,
        SCORE.format(date=today.isoformat()),
        EMPTY,
        counts_text(verdict_counts(rows)),
        EMPTY,
        *table(COLUMNS, [scored_cells(index, row) for index, row in enumerate(listed, ONE)]),
    ]
    if unscored:
        lines.append(EMPTY)
        lines.extend(table(UNSCORED_COLUMNS, [unscored_cells(index, row) for index, row in enumerate(unscored, ONE)]))
    return LINE_END.join(lines) + LINE_END


def write_document(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding=config.WRITE_ENCODING, newline=LINE_END)


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(prog=COMMAND, usage=USAGE, allow_abbrev=False)
    parser.add_argument(OPTION_SCORES, type=Path, default=SCORES_FILE, help=HELP_SCORES)
    parser.add_argument(OPTION_OUT, type=Path, default=DOCUMENT_FILE, help=HELP_OUT)
    return parser


def main(argv: list[str] | None = None, today: datetime.date | None = None) -> int:
    arguments = build_parser().parse_args(argv)
    trace.emit(trace.PREFIX, trace.ENTRY, NAME_MAIN, f"scores={arguments.scores} document={arguments.out}")
    step = NAME_READ
    try:
        _, rows = read_tsv(arguments.scores, REQUIRED_COLUMNS)
        live = live_rows(rows)
        trace.emit(trace.PREFIX, STEP, step, f"rows={len(rows)}")
        step = NAME_WRITE
        text = document(live, datetime.date.today() if today is None else today)
        write_document(arguments.out, text)
        trace.emit(trace.PREFIX, STEP, step, f"document={arguments.out} bytes={len(text)}")
    except FAILURES as error:
        trace.emit(trace.PREFIX, trace.FAIL, step, f"error={error}")
        return config.EXIT_FAIL
    counts = verdict_counts(live)
    detail = (
        f"document={arguments.out} rows={len(rows)} listed={sum(counts[name] for name in LISTED_VERDICTS)}"
        f" scored={sum(counts[name] for name in SCORED_VERDICTS)} unscored={counts[UNSCORED]}"
        f" out={len(rows) - len(live)}"
    )
    trace.emit(trace.PREFIX, trace.EXIT, NAME_MAIN, detail)
    return config.EXIT_OK
