import argparse
import csv
import gzip
import time
import zlib
from dataclasses import dataclass
from pathlib import Path

from pipelines.config import READ_ENCODING
from pipelines.config import films as config
from pipelines.films import catalog, facts

DAMAGED = (EOFError, OSError, ValueError, zlib.error)


@dataclass
class Report:
    purged: int = 0
    downloaded: bool = False
    rated: int = 0
    unknown: int = 0
    without_id: int = 0


def dataset(cache: Path, fetch: facts.Fetch, now: float) -> tuple[Path, bool]:
    path = cache / config.IMDB_DATASET_FILE
    if facts.fresh(path, now):
        return path, False
    facts.store(path, fetch(config.IMDB_DATASET_URL))
    return path, True


def read_ratings(path: Path, ids: set[str]) -> dict[str, tuple[str, str]]:
    ratings: dict[str, tuple[str, str]] = {}
    with gzip.open(path, mode="rt", encoding=READ_ENCODING, newline="") as stream:
        reader = csv.reader(stream, delimiter=config.TAB, quoting=csv.QUOTE_NONE)
        header = next(reader, None) or []
        if tuple(header) != config.IMDB_DATASET_HEADER:
            found = config.TAB.join(header)
            raise ValueError(
                config.CAUSE_DATASET_HEADER.format(found=found, expected=config.TAB.join(config.IMDB_DATASET_HEADER))
            )
        for cells in reader:
            if len(cells) == config.DATASET_COLUMNS and cells[0] in ids and cells[0] not in ratings:
                ratings[cells[0]] = (cells[1], cells[2])
                if len(ratings) == len(ids):
                    break
    return ratings


def damaged_cause(path: Path, error: Exception) -> Exception:
    if isinstance(error, ValueError):
        return error
    return ValueError(f"{config.CAUSE_DATASET_DAMAGED} file={path.as_posix()} error={type(error).__name__}: {error}")


def dataset_step(path: Path, downloaded: bool) -> None:
    source = config.DATASET_DOWNLOADED if downloaded else config.SOURCE_CACHED
    catalog.step(config.STEP_DATASET, f"file={path.as_posix()} {source} bytes={path.stat().st_size}")


def read_dataset(
    path: Path, cache: Path, wanted: set[str], downloaded: bool, fetch: facts.Fetch, now: float
) -> tuple[dict[str, tuple[str, str]], bool]:
    try:
        return read_ratings(path, wanted), downloaded
    except DAMAGED as error:
        if downloaded:
            raise damaged_cause(path, error) from error
        catalog.step(config.STEP_RETRY, f"file={path.as_posix()} error={type(error).__name__}: {error}")
    path.unlink()
    path, _ = dataset(cache, fetch, now)
    dataset_step(path, True)
    try:
        return read_ratings(path, wanted), True
    except DAMAGED as again:
        raise damaged_cause(path, again) from again


def rated_row(row: dict[str, str], ratings: dict[str, tuple[str, str]]) -> dict[str, str]:
    rating = ratings.get(row[config.COLUMN_IMDB], ("", ""))
    return row | dict(zip(config.IMDB_EXTRA, rating, strict=True))


def rate(
    rows: list[dict[str, str]], cache: Path, fetch: facts.Fetch, now: float
) -> tuple[list[dict[str, str]], Report]:
    cache.mkdir(parents=True, exist_ok=True)
    report = Report(purged=facts.purge(cache, now))
    catalog.step(config.STEP_CACHE, f"folder={cache.as_posix()} purged={report.purged}")
    path, report.downloaded = dataset(cache, fetch, now)
    dataset_step(path, report.downloaded)
    live = [row for row in rows if row[config.COLUMN_STATUS] == config.Status.OK]
    wanted = {row[config.COLUMN_IMDB] for row in live if row[config.COLUMN_IMDB]}
    report.without_id = sum(not row[config.COLUMN_IMDB] for row in live)
    ratings, report.downloaded = read_dataset(path, cache, wanted, report.downloaded, fetch, now)
    output = [rated_row(row, ratings) for row in rows]
    report.rated = sum(bool(row[config.COLUMN_IMDB_RATING]) for row in output)
    report.unknown = len(wanted) - len(ratings)
    catalog.step(
        config.STEP_RATINGS,
        f"rows={len(rows)} rated={report.rated} unknown={report.unknown} no_id={report.without_id}",
    )
    return output, report


def write_ratings(options: argparse.Namespace) -> str:
    rows = catalog.read_table(options.facts, config.FACTS_HEADER)
    rated, report = rate(rows, options.cache, facts.fetch, time.time())
    written = catalog.write_table(options.out, rated, config.IMDB_HEADER)
    catalog.step(config.STEP_WRITE, f"file={options.out.as_posix()} rows={written}")
    return (
        f"{config.OUTCOME_OK} rows={written} rated={report.rated} unknown={report.unknown}"
        f" file={options.out.as_posix()}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog=config.NAME_IMDB, usage=config.USAGE_IMDB)
    parser.add_argument(config.OPTION_FACTS, type=Path, default=config.DEFAULT_FACTS_OUT, help=config.HELP_FACTS)
    parser.add_argument(config.OPTION_OUT, type=Path, default=config.DEFAULT_IMDB_OUT, help=config.HELP_OUT)
    parser.add_argument(config.OPTION_CACHE, type=Path, default=config.DEFAULT_CACHE, help=config.HELP_CACHE)
    return catalog.run(config.NAME_IMDB, parser, write_ratings, argv)
