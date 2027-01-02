import argparse
import hashlib
import json
import re
import time
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from pipelines.config import READ_ENCODING
from pipelines.config import films as config
from pipelines.films import catalog, facts

CAUSE_SEASON_SCORE = "the season page holds no score block"


@dataclass
class Page:
    url: str
    html: str = ""
    source: str = config.SOURCE_MISSING
    cause: str = ""
    cache_error: str = ""


@dataclass
class Report:
    purged: int = 0
    pages: int = 0
    fetched: int = 0
    cached: int = 0
    missing: int = 0
    cache_errors: int = 0
    scored: int = 0
    empty: int = 0
    without_id: int = 0
    failed: set[int] = field(default_factory=set)


def page_url(identifier: str, season: int | None) -> str:
    if season is None:
        return config.RT_BASE_URL + config.RT_FILM_PATH.format(identifier=identifier)
    return config.RT_BASE_URL + config.RT_SEASON_PATH.format(identifier=identifier, season=season)


def page_path(cache: Path, url: str) -> Path:
    digest = hashlib.sha256(url.encode(config.ASCII)).hexdigest()
    return cache / (digest + config.RT_PAGE_SUFFIX)


def percent(score: object) -> str:
    if not isinstance(score, dict):
        return ""
    value = score.get(config.RT_PERCENT_KEY)
    if not isinstance(value, int | str):
        return ""
    text = str(value).strip().removesuffix(config.PERCENT)
    if re.fullmatch(config.PERCENT_PATTERN, text) is None or int(text) > config.PERCENT_MAX:
        return ""
    return str(int(text))


def parse_scores(html: str) -> tuple[str, str] | None:
    start = html.find(config.RT_BLOCK_OPEN)
    if start < 0:
        return None
    start += len(config.RT_BLOCK_OPEN)
    end = html.find(config.RT_BLOCK_CLOSE, start)
    if end < 0:
        return None
    try:
        block = json.loads(html[start:end])
    except ValueError:
        return None
    if not isinstance(block, dict):
        return None
    return percent(block.get(config.RT_CRITICS_KEY)), percent(block.get(config.RT_AUDIENCE_KEY))


def cached_page(path: Path, now: float) -> str | None:
    if not facts.fresh(path, now):
        return None
    try:
        return path.read_bytes().decode(READ_ENCODING, errors=config.REPLACE)
    except OSError:
        return None


def load_page(url: str, cache: Path, fetch: facts.Fetch, now: float) -> Page:
    path = page_path(cache, url)
    cached = cached_page(path, now)
    if cached is not None:
        return Page(url, cached, config.SOURCE_CACHED)
    try:
        raw = fetch(url)
    except config.FETCH_ERRORS as error:
        return Page(url, cause=f"{type(error).__name__}: {error}")
    page = Page(url, raw.decode(READ_ENCODING, errors=config.REPLACE), config.SOURCE_FETCHED)
    try:
        facts.store(path, raw)
    except OSError as error:
        page.cache_error = f"{type(error).__name__}: {error}"
    return page


def pages(urls: Iterable[str], cache: Path, workers: int, fetch: facts.Fetch, now: float) -> list[Page]:
    unique = list(dict.fromkeys(urls))
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix=config.RT_THREAD_PREFIX) as pool:
        futures = [pool.submit(load_page, url, cache, fetch, now) for url in unique]
        return [future.result() for future in futures]


def targets(season: str, mapping: tuple[str, ...]) -> list[int]:
    planned = []
    for position, number in enumerate(catalog.season_numbers(season)):
        if position < len(mapping):
            planned.append(int(mapping[position].removeprefix(config.RT_SEASON_PREFIX)))
        else:
            planned.append(number)
    return planned


def mean(values: list[int]) -> str:
    if not values:
        return ""
    return str((2 * sum(values) + len(values)) // (2 * len(values)))


def row_scores(scores: list[tuple[int | None, tuple[str, str] | None]]) -> tuple[str, str, str, bool]:
    found = [(season, pair) for season, pair in scores if pair is not None]
    critics = [int(pair[0]) for _, pair in found if pair[0]]
    audience = [int(pair[1]) for _, pair in found if pair[1]]
    seasons = config.COMMA.join(f"{season}:{pair[0]}" for season, pair in found if season is not None and pair[0])
    failed = len(found) != len(scores)
    if failed and any(season is not None for season, _ in scores):
        return "", "", seasons, True
    return mean(critics), mean(audience), seasons, failed


def page_jobs(row: dict[str, str]) -> list[tuple[int | None, str]]:
    identifier, mapping = catalog.split_rt(row[config.COLUMN_RT])
    if catalog.group_of(row[config.COLUMN_GROUP]) in config.SERIES_GROUPS:
        seasons = catalog.season_numbers(row[config.COLUMN_SEASON])
        planned = [
            (number, page_url(identifier, target))
            for number, target in zip(seasons, targets(row[config.COLUMN_SEASON], mapping), strict=True)
        ]
        return planned
    return [(None, page_url(identifier, None))]


def score(
    rows: list[dict[str, str]], cache: Path, workers: int, fetch: facts.Fetch, now: float
) -> tuple[list[dict[str, str]], Report]:
    cache.mkdir(parents=True, exist_ok=True)
    report = Report(purged=facts.purge(cache, now))
    catalog.step(config.STEP_CACHE, f"folder={cache.as_posix()} purged={report.purged}")
    live = [row for row in rows if row[config.COLUMN_STATUS] == config.Status.OK]
    report.without_id = sum(not row[config.COLUMN_RT] for row in live)
    jobs: dict[int, list[tuple[int | None, str]]] = {}
    for index, row in enumerate(rows):
        if row[config.COLUMN_STATUS] == config.Status.OK and row[config.COLUMN_RT]:
            jobs[index] = page_jobs(row)
    urls = [url for entries in jobs.values() for _, url in entries]
    loaded = {page.url: page for page in pages(urls, cache, workers, fetch, now)}
    report.pages = len(loaded)
    for page in loaded.values():
        report.fetched += page.source == config.SOURCE_FETCHED
        report.cached += page.source == config.SOURCE_CACHED
        report.missing += page.source == config.SOURCE_MISSING
        if page.cache_error:
            report.cache_errors += 1
            catalog.fail(config.STEP_CACHE, f"url={page.url} cause={page.cache_error}")
        if page.source == config.SOURCE_MISSING:
            catalog.fail(config.STEP_PAGES, f"url={page.url} cause={page.cause}")
    output: list[dict[str, str]] = []
    for index, row in enumerate(rows):
        extra = dict.fromkeys(config.RT_EXTRA, "")
        if index in jobs:
            scores = [(season, parse_scores(loaded[url].html)) for season, url in jobs[index]]
            for season, pair in scores:
                if season is not None and pair is None:
                    catalog.fail(
                        config.STEP_PAGES,
                        f"title={row[config.COLUMN_TITLE]} season={season} cause={CAUSE_SEASON_SCORE}",
                    )
            critics, audience, seasons, failed = row_scores(scores)
            extra = dict(zip(config.RT_EXTRA, (critics, audience, seasons), strict=True))
            if failed:
                report.failed.add(index)
        output.append(row | extra)
    report.scored = sum(bool(row[config.COLUMN_RT_CRITICS] or row[config.COLUMN_RT_AUDIENCE]) for row in output)
    report.empty = len(jobs) - report.scored
    catalog.step(
        config.STEP_PAGES,
        f"rows={len(rows)} pages={report.pages} fetched={report.fetched} cached={report.cached}"
        f" missing={report.missing} empty={report.empty} no_id={report.without_id}",
    )
    return output, report


def write_scores(options: argparse.Namespace) -> str:
    rows = catalog.read_table(options.ratings, config.IMDB_HEADER)
    scored, report = score(rows, options.cache, options.workers, facts.fetch, time.time())
    written = catalog.write_table(options.out, scored, config.RATINGS_HEADER)
    catalog.step(config.STEP_WRITE, f"file={options.out.as_posix()} rows={written}")
    return (
        f"{config.OUTCOME_OK} rows={written} scored={report.scored} empty={report.empty} file={options.out.as_posix()}"
    )


def worker_count(text: str) -> int:
    try:
        count = int(text)
    except ValueError:
        count = 0
    if count < config.WORKERS_MIN:
        raise argparse.ArgumentTypeError(config.CAUSE_WORKERS.format(minimum=config.WORKERS_MIN))
    return count


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog=config.NAME_RT, usage=config.USAGE_RT)
    parser.add_argument(config.OPTION_RATINGS, type=Path, default=config.DEFAULT_IMDB_OUT, help=config.HELP_RATINGS)
    parser.add_argument(config.OPTION_OUT, type=Path, default=config.DEFAULT_RT_OUT, help=config.HELP_OUT)
    parser.add_argument(config.OPTION_CACHE, type=Path, default=config.DEFAULT_CACHE, help=config.HELP_CACHE)
    parser.add_argument(config.OPTION_WORKERS, type=worker_count, default=config.RT_WORKERS, help=config.HELP_WORKERS)
    return catalog.run(config.NAME_RT, parser, write_scores, argv)
