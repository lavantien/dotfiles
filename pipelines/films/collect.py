import argparse
import time
from collections import Counter
from pathlib import Path

from pipelines.config import films as config
from pipelines.films import catalog, facts, imdb, rt


def both(row: dict[str, str]) -> bool:
    rated = bool(row.get(config.COLUMN_IMDB_RATING))
    scored = bool(row.get(config.COLUMN_RT_CRITICS) or row.get(config.COLUMN_RT_AUDIENCE))
    return rated and scored


def count_both(rows: list[dict[str, str]]) -> int:
    return sum(both(row) for row in rows)


def gaps_of(row: dict[str, str], page_failed: bool) -> list[str]:
    gaps = []
    for code, column in config.GAP_COLUMNS:
        if (column is None and page_failed) or (column is not None and not row[column]):
            gaps.append(code)
    return gaps


def collect(folder: Path, cache: Path, fetch: facts.Fetch, now: float) -> tuple[list[dict[str, str]], dict[str, int]]:
    rows = catalog.load_catalog(folder)
    files = len(catalog.catalog_files(folder))
    outs = sum(row[config.COLUMN_STATUS] == config.Status.OUT for row in rows)
    catalog.step(config.STEP_CATALOG, f"files={files} rows={len(rows)} out={outs}")
    resolved, found = facts.resolve(rows, fetch)
    catalog.step(config.STEP_FACTS, f"rows={len(resolved)} both={count_both(resolved)} missing={found.missing}")
    rated, ratings = imdb.rate(resolved, cache, fetch, now)
    catalog.step(
        config.STEP_IMDB,
        f"rows={len(rated)} both={count_both(rated)} rated={ratings.rated} unknown={ratings.unknown}",
    )
    scored, scores = rt.score(rated, cache, config.RT_WORKERS, fetch, now)
    catalog.step(
        config.STEP_RT,
        f"rows={len(scored)} both={count_both(scored)} scored={scores.scored} empty={scores.empty}",
    )
    output: list[dict[str, str]] = []
    gaps: list[str] = []
    for index, row in enumerate(scored):
        live = row[config.COLUMN_STATUS] == config.Status.OK
        found_gaps = gaps_of(row, index in scores.failed) if live else []
        output.append(row | {config.COLUMN_GAPS: config.COMMA.join(found_gaps)})
        gaps.extend(found_gaps)
    counts = Counter(gaps)
    catalog.step(config.STEP_GAPS, config.SPACE.join(f"{code}={counts[code]}" for code in config.GAP_CODES))
    return output, counts


def write_output(options: argparse.Namespace) -> str:
    rows, _ = collect(options.catalog, options.cache, facts.fetch, time.time())
    written = catalog.write_table(options.out, rows, config.OUTPUT_HEADER)
    catalog.step(config.STEP_WRITE, f"file={options.out.as_posix()} rows={written}")
    return f"{config.OUTCOME_OK} rows={written} both={count_both(rows)} file={options.out.as_posix()}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog=config.NAME_COLLECT, usage=config.USAGE_COLLECT)
    parser.add_argument(config.OPTION_CATALOG, type=Path, default=config.DEFAULT_CATALOG, help=config.HELP_CATALOG)
    parser.add_argument(config.OPTION_OUT, type=Path, default=config.DEFAULT_OUTPUT, help=config.HELP_OUT)
    parser.add_argument(config.OPTION_CACHE, type=Path, default=config.DEFAULT_CACHE, help=config.HELP_CACHE)
    return catalog.run(config.NAME_COLLECT, parser, write_output, argv)
