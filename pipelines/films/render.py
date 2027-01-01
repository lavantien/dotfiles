import argparse
import datetime
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path

from pipelines import config, trace
from pipelines.config.films import COLUMN_GAPS, COMMA, COMMA_SPACE
from pipelines.config.render import (
    ALIGNMENT_CELL,
    AUDIENCE_TEXT,
    CELL_SEPARATOR,
    COLUMNS,
    COMMAND,
    COUNTS,
    DOCUMENT_FILE,
    ESCAPED_PIPE,
    FEW_MARK,
    GAP_TEXT,
    HEADING,
    HELP_OUT,
    HELP_SCORES,
    KIND_LABELS,
    LINE_BREAKS,
    NUMBER_FORMAT,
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
    UNSCORED_COLUMNS,
    USAGE,
)
from pipelines.config.score import (
    BASIS_AUDIENCE,
    EMPTY,
    GROUP,
    IMDB_RATING,
    IMDB_VOTES,
    LINE_END,
    LISTED_VERDICTS,
    LOW_VOTES,
    NAME_MAIN,
    NAME_READ,
    NAME_WRITE,
    ONE,
    OUT,
    OUTLET,
    PASS,
    RELEASED,
    RT_AUDIENCE,
    RT_CRITICS,
    SCORE_BASIS,
    SCORED_VERDICTS,
    SCORES_FILE,
    SEASON,
    STEP,
    TITLE,
    TORRENT_SCORE,
    UNSCORED,
    VERDICT,
    ZERO,
)
from pipelines.films.score import FAILURES, Parser, number, read_tsv


def text_cell(value: str) -> str:
    for line_break in LINE_BREAKS:
        value = value.replace(line_break, SPACE)
    return value.replace(PIPE, ESCAPED_PIPE)


def season_suffix(season: str) -> str:
    numbers = [part.strip() for part in season.split(SEASON_SEPARATOR) if part.strip()]
    if not numbers:
        return EMPTY
    return SEASON_PREFIX + (SEASON_SEPARATOR + SEASON_PREFIX).join(numbers)


def percent(cell: str) -> str:
    value = number(cell)
    return EMPTY if value is None else f"{value:{NUMBER_FORMAT}}{PERCENT_SIGN}"


def votes_text(row: Mapping[str, str]) -> str:
    value = number(row.get(IMDB_VOTES, EMPTY))
    text = f"{int(ZERO if value is None else value):,}"
    return text + FEW_MARK if row.get(VERDICT, EMPTY) == LOW_VOTES else text


def critics_text(row: Mapping[str, str]) -> str:
    if row.get(SCORE_BASIS, EMPTY).strip() == BASIS_AUDIENCE:
        return AUDIENCE_TEXT
    return percent(row.get(RT_CRITICS, EMPTY))


def shared_cells(index: int, row: Mapping[str, str]) -> tuple[str, ...]:
    group = row.get(GROUP, EMPTY).strip()
    return (
        str(index),
        text_cell(row.get(TITLE, EMPTY)) + season_suffix(row.get(SEASON, EMPTY)),
        text_cell(KIND_LABELS.get(group, group)),
        text_cell(row.get(RELEASED, EMPTY)),
        text_cell(row.get(OUTLET, EMPTY)),
    )


def table_row(index: int, row: Mapping[str, str]) -> str:
    rating = number(row.get(IMDB_RATING, EMPTY))
    cells = (
        *shared_cells(index, row),
        EMPTY if rating is None else f"{rating:.{RATING_DECIMALS}f}",
        votes_text(row),
        critics_text(row),
        percent(row.get(RT_AUDIENCE, EMPTY)),
        row.get(TORRENT_SCORE, EMPTY),
    )
    return ROW_START + CELL_SEPARATOR.join(cells) + ROW_END


def missing_text(row: Mapping[str, str]) -> str:
    codes = row.get(COLUMN_GAPS, EMPTY).split(COMMA)
    return COMMA_SPACE.join(GAP_TEXT.get(code, code) for code in codes if code)


def unscored_row(index: int, row: Mapping[str, str]) -> str:
    cells = (*shared_cells(index, row), text_cell(missing_text(row)))
    return ROW_START + CELL_SEPARATOR.join(cells) + ROW_END


def table_head(columns: Sequence[str]) -> list[str]:
    alignment = PIPE + PIPE.join([ALIGNMENT_CELL] * len(columns)) + PIPE
    return [ROW_START + CELL_SEPARATOR.join(columns) + ROW_END, alignment]


def verdict_counts(rows: Sequence[Mapping[str, str]]) -> Counter[str]:
    return Counter(row.get(VERDICT, EMPTY) for row in rows)


def counts_text(counts: Counter[str]) -> str:
    return COUNTS.format(counts[PASS], sum(counts[name] for name in SCORED_VERDICTS), counts[UNSCORED])


def document(rows: Sequence[Mapping[str, str]], today: datetime.date) -> str:
    listed = [row for row in rows if row.get(VERDICT, EMPTY) in LISTED_VERDICTS]
    unscored = [row for row in rows if row.get(VERDICT, EMPTY) == UNSCORED]
    counts = verdict_counts(rows)
    lines = [
        HEADING,
        EMPTY,
        SCOPE,
        EMPTY,
        SCORE.format(date=today.isoformat()),
        EMPTY,
        counts_text(counts),
        EMPTY,
        *table_head(COLUMNS),
    ]
    lines.extend(table_row(index, row) for index, row in enumerate(listed, ONE))
    if unscored:
        lines.append(EMPTY)
        lines.extend(table_head(UNSCORED_COLUMNS))
        lines.extend(unscored_row(index, row) for index, row in enumerate(unscored, ONE))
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
        trace.emit(trace.PREFIX, STEP, step, f"rows={len(rows)}")
        step = NAME_WRITE
        text = document(rows, datetime.date.today() if today is None else today)
        write_document(arguments.out, text)
        trace.emit(trace.PREFIX, STEP, step, f"document={arguments.out} bytes={len(text)}")
    except FAILURES as error:
        trace.emit(trace.PREFIX, trace.FAIL, step, f"error={error}")
        return config.EXIT_FAIL
    counts = verdict_counts(rows)
    detail = (
        f"document={arguments.out} rows={len(rows)} listed={sum(counts[name] for name in LISTED_VERDICTS)}"
        f" scored={sum(counts[name] for name in SCORED_VERDICTS)} unscored={counts[UNSCORED]} out={counts[OUT]}"
    )
    trace.emit(trace.PREFIX, trace.EXIT, NAME_MAIN, detail)
    return config.EXIT_OK
