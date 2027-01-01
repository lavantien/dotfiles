import argparse
import json
import os
import re
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from pipelines.config import READ_ENCODING
from pipelines.config import films as config
from pipelines.films import catalog

Fetch = Callable[[str], bytes]


class ApiError(ValueError):
    def __init__(self, url: str, code: str, info: str, identifier: str = "") -> None:
        super().__init__(f"{config.CAUSE_API_ERROR.format(code=code, info=info)} url={url}")
        self.code = code
        self.info = info
        self.id = identifier


@dataclass
class Report:
    requests: int = 0
    resolved: int = 0
    missing: int = 0
    label_requests: int = 0
    items: int = 0
    unlabeled: int = 0


def retry_wait(error: urllib.error.HTTPError) -> int | None:
    if error.code not in config.FETCH_RETRY_STATUS:
        return None
    try:
        asked = int(error.headers.get(config.HEADER_RETRY_AFTER, config.RETRY_WAIT_SECONDS))
    except AttributeError, TypeError, ValueError:
        asked = config.RETRY_WAIT_SECONDS
    return asked if 0 <= asked <= config.RETRY_WAIT_MAX_SECONDS else None


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={config.USER_AGENT_HEADER: config.USER_AGENT})
    left = config.FETCH_ATTEMPTS
    while True:
        try:
            with urllib.request.urlopen(request, timeout=config.REQUEST_TIMEOUT_SECONDS) as answer:
                return answer.read()
        except urllib.error.HTTPError as error:
            wait = retry_wait(error)
            error.close()
            left -= 1
            if wait is None or left == 0:
                raise
            catalog.step(
                config.STEP_RETRY,
                f"attempt={config.FETCH_ATTEMPTS - left} wait={wait} status={error.code}"
                f" host={urllib.parse.urlsplit(url).hostname}",
            )
            time.sleep(wait)


def fresh(path: Path, now: float) -> bool:
    try:
        return now - path.stat().st_mtime < config.CACHE_LIFETIME_SECONDS
    except OSError:
        return False


def purge(folder: Path, now: float) -> int:
    expired = [path for path in folder.iterdir() if path.is_file() and not fresh(path, now)]
    for path in expired:
        path.unlink()
    return len(expired)


def store(path: Path, content: bytes) -> None:
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=config.TEMP_PREFIX, delete=False) as handle:
        handle.write(content)
    os.replace(handle.name, path)


def batches(items: list[str], size: int) -> list[list[str]]:
    return [items[start : start + size] for start in range(0, len(items), size)]


def entities_url(titles: list[str]) -> str:
    query = dict(config.WIKIDATA_ENTITY_QUERY, titles=config.PIPE.join(titles))
    return f"{config.WIKIDATA_API}?{urllib.parse.urlencode(query)}"


def labels_url(ids: list[str]) -> str:
    query = dict(config.WIKIDATA_LABEL_QUERY, ids=config.PIPE.join(ids))
    return f"{config.WIKIDATA_API}?{urllib.parse.urlencode(query)}"


def answer(url: str, fetch: Fetch) -> dict:
    data = json.loads(fetch(url).decode(READ_ENCODING))
    if config.KEY_ERROR in data:
        error = data[config.KEY_ERROR]
        raise ApiError(
            url,
            error.get(config.KEY_CODE, ""),
            error.get(config.KEY_INFO, ""),
            error.get(config.KEY_ID, ""),
        )
    if config.KEY_ENTITIES not in data:
        raise ValueError(f"{config.CAUSE_API_SHAPE} url={url}")
    return data


def follow(title: str, aliases: dict[str, str]) -> str:
    seen: set[str] = set()
    while title in aliases and title not in seen:
        seen.add(title)
        title = aliases[title]
    return title


def request_entities(titles: list[str], fetch: Fetch) -> tuple[dict[str, dict], int]:
    found: dict[str, dict] = {}
    grouped = batches(list(dict.fromkeys(titles)), config.WIKIDATA_VALUES_PER_REQUEST)
    for batch in grouped:
        data = answer(entities_url(batch), fetch)
        moves = [step for key in (config.KEY_NORMALIZED, config.KEY_REDIRECTS) for step in data.get(key) or []]
        aliases = {step[config.KEY_FROM]: step[config.KEY_TO] for step in moves}
        by_title: dict[str, dict] = {}
        for entity in data[config.KEY_ENTITIES].values():
            link = entity.get(config.KEY_SITELINKS, {}).get(config.WIKIDATA_SITE, {})
            if config.KEY_TITLE in link:
                by_title[link[config.KEY_TITLE]] = entity
        for title in batch:
            entity = by_title.get(follow(title, aliases))
            if entity is not None:
                found[title] = entity
    return found, len(grouped)


def request_labels(ids: list[str], fetch: Fetch) -> tuple[dict[str, str], int, int]:
    labels: dict[str, str] = {}
    unlabeled = 0
    requests = 0
    for batch in batches(list(dict.fromkeys(ids)), config.WIKIDATA_VALUES_PER_REQUEST):
        pending = batch
        while pending:
            requests += 1
            try:
                data = answer(labels_url(pending), fetch)
            except ApiError as error:
                if error.code != config.API_ERROR_NO_ENTITY or error.id not in pending:
                    raise
                catalog.skip(config.STEP_LABELS, f"id={error.id} cause={error.info}")
                pending = [item for item in pending if item != error.id]
                unlabeled += 1
                continue
            entities = data[config.KEY_ENTITIES]
            for qid in pending:
                labels_of = entities.get(qid, {}).get(config.KEY_LABELS, {}).get(config.WIKIDATA_LANGUAGE, {})
                label = labels_of.get(config.KEY_VALUE, "")
                labels[qid] = label or qid
                unlabeled += not label
            pending = []
    return labels, unlabeled, requests


def values(entity: dict, prop: str) -> list[object]:
    claims = entity.get(config.KEY_CLAIMS, {}).get(prop, [])
    snaks = [claim.get(config.KEY_MANSNAK, {}) for claim in claims]
    return [
        snak[config.KEY_DATAVALUE][config.KEY_VALUE]
        for snak in snaks
        if snak.get(config.KEY_SNAKTYPE) == config.SNAK_VALUE
    ]


def first_text(entity: dict, prop: str) -> str:
    return next((value for value in values(entity, prop) if isinstance(value, str)), "")


def item_ids(entity: dict, prop: str) -> list[str]:
    return [
        value[config.KEY_ID] for value in values(entity, prop) if isinstance(value, dict) and config.KEY_ID in value
    ]


def dates(entity: dict) -> tuple[list[str], int]:
    found: list[str] = []
    dropped = 0
    for value in values(entity, config.PROP_RELEASE):
        time = value.get(config.KEY_TIME, "") if isinstance(value, dict) else ""
        where = f"qid={entity.get(config.KEY_ID, '')} value={time}"
        match = re.fullmatch(config.WIKIDATA_TIME_PATTERN, time)
        if match is None:
            dropped += 1
            catalog.skip(config.STEP_RELEASE, f"{where} cause={config.CAUSE_DATE_SHAPE}")
        elif "00" in match.groups()[1:]:
            dropped += 1
            catalog.skip(config.STEP_RELEASE, f"{where} cause={config.CAUSE_DATE_PARTS}")
        else:
            found.append("-".join(match.groups()))
    return found, dropped


def first_amount(entity: dict, prop: str, unit: str) -> str:
    for value in values(entity, prop):
        if isinstance(value, dict) and str(value.get(config.KEY_UNIT, "")).rpartition("/")[2] == unit:
            return str(value.get(config.KEY_AMOUNT, "")).removeprefix("+")
    return ""


def rt_id(value: str) -> str:
    for prefix in config.RT_PATH_PREFIXES:
        if value.startswith(prefix):
            return value.removeprefix(prefix).partition("/")[0]
    return value


def joined_labels(ids: list[str], labels: dict[str, str]) -> str:
    return config.COMMA.join(dict.fromkeys(labels.get(qid, qid) for qid in ids))


def resolved_row(row: dict[str, str], entity: dict | None, labels: dict[str, str]) -> dict[str, str]:
    out = row | dict.fromkeys(config.FACTS_EXTRA, "")
    if entity is None:
        return out
    releases, _ = dates(entity)
    companies = [qid for prop in config.COMPANY_PROPS for qid in item_ids(entity, prop)]
    out[config.COLUMN_QID] = entity.get(config.KEY_ID, "")
    out[config.COLUMN_WIKI_DATES] = config.COMMA.join(releases)
    out[config.COLUMN_COUNTRIES] = joined_labels(item_ids(entity, config.PROP_COUNTRY), labels)
    out[config.COLUMN_LANGUAGES] = joined_labels(item_ids(entity, config.PROP_LANGUAGE), labels)
    out[config.COLUMN_MINUTES] = first_amount(entity, config.PROP_MINUTES, config.UNIT_MINUTE)
    out[config.COLUMN_COST] = first_amount(entity, config.PROP_COST, config.UNIT_US_DOLLAR)
    out[config.COLUMN_COMPANIES] = joined_labels(companies, labels)
    out[config.COLUMN_IMDB] = row[config.COLUMN_IMDB] or first_text(entity, config.PROP_IMDB)
    out[config.COLUMN_RT] = row[config.COLUMN_RT] or rt_id(first_text(entity, config.PROP_RT))
    return out


def resolve(rows: list[dict[str, str]], fetch: Fetch) -> tuple[list[dict[str, str]], Report]:
    report = Report()
    active = [row for row in rows if row[config.COLUMN_STATUS] == config.Status.OK]
    titled = [row for row in active if row[config.COLUMN_WIKI]]
    for row in active:
        if not row[config.COLUMN_WIKI]:
            catalog.skip(config.STEP_ENTITIES, f"title={row[config.COLUMN_TITLE]} cause={config.CAUSE_NO_WIKI}")
    entities, report.requests = request_entities([row[config.COLUMN_WIKI] for row in titled], fetch)
    resolved = [row for row in titled if row[config.COLUMN_WIKI] in entities]
    for row in titled:
        if row[config.COLUMN_WIKI] not in entities:
            catalog.skip(config.STEP_ENTITIES, f"title={row[config.COLUMN_WIKI]} cause={config.CAUSE_NO_ITEM}")
    report.resolved = len(resolved)
    report.missing = len(active) - len(resolved)
    found = [entities[row[config.COLUMN_WIKI]] for row in resolved]
    ids = sorted({qid for entity in found for prop in config.ITEM_PROPS for qid in item_ids(entity, prop)})
    labels, report.unlabeled, report.label_requests = request_labels(ids, fetch)
    report.items = len(ids)
    live = [row[config.COLUMN_STATUS] == config.Status.OK for row in rows]
    output = [
        resolved_row(row, entities.get(row[config.COLUMN_WIKI]) if ok else None, labels)
        for row, ok in zip(rows, live, strict=True)
    ]
    catalog.step(
        config.STEP_ENTITIES,
        f"requests={report.requests} rows={len(rows)} resolved={report.resolved} missing={report.missing}",
    )
    catalog.step(
        config.STEP_LABELS,
        f"requests={report.label_requests} items={report.items} unlabeled={report.unlabeled}",
    )
    return output, report


def write_facts(options: argparse.Namespace) -> str:
    rows = catalog.load_catalog(options.catalog)
    outs = sum(row[config.COLUMN_STATUS] == config.Status.OUT for row in rows)
    files = len(catalog.catalog_files(options.catalog))
    catalog.step(config.STEP_CATALOG, f"files={files} rows={len(rows)} out={outs}")
    resolved, report = resolve(rows, fetch)
    written = catalog.write_table(options.out, resolved, config.FACTS_HEADER)
    catalog.step(config.STEP_WRITE, f"file={options.out.as_posix()} rows={written}")
    return (
        f"{config.OUTCOME_OK} rows={written} resolved={report.resolved} missing={report.missing}"
        f" file={options.out.as_posix()}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog=config.NAME_FACTS, usage=config.USAGE_FACTS)
    parser.add_argument(config.OPTION_CATALOG, type=Path, default=config.DEFAULT_CATALOG, help=config.HELP_CATALOG)
    parser.add_argument(config.OPTION_OUT, type=Path, default=config.DEFAULT_FACTS_OUT, help=config.HELP_OUT)
    return catalog.run(config.NAME_FACTS, parser, write_facts, argv)
