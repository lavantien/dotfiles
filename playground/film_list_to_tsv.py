import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

TITLE_TOKEN = "title"
ANCHOR_KINDS = ("season", "season_word", TITLE_TOKEN)
BACKSLASH_REPLACE = "backslashreplace"
BULLET_START = "* **"
CELL_MARKS = ("\t", "\n", "\r")
COLUMNS = (
    "title",
    "season",
    "group",
    "released",
    "outlet",
    "tag",
    "wiki",
    "imdb",
    "rt",
    "source",
    "status",
    "note",
)
DEFAULT_SEASON = "1"
ENTRY = "entry"
ESCAPE = re.compile(r"\\(?P<mark>[^A-Za-z0-9\s])")
EXIT = "exit"
EXIT_FAIL = 1
EXIT_OK = 0
FAIL = "fail"
FILES = {
    "film": "live_action_films.tsv",
    "animated_film": "animated_films.tsv",
    "anime_film": "anime_films.tsv",
    "series": "live_action_series.tsv",
    "animated_series": "animated_series.tsv",
}
FILM_GROUPS = ("film", "animated_film", "anime_film")
FORMER_NAME = "fka"
GROUPS = {
    (1, ""): ("film", ""),
    (2, ""): ("animated_film", ""),
    (3, ""): ("series", ""),
    (4, ""): ("animated_series", ""),
    (5, ""): ("anime_film", ""),
    (5, "Standalone Original"): ("animated_series", "anime series, check"),
}
LONG_DASH = "—"
MONTHS = (
    ("Jan", "January"),
    ("Feb", "February"),
    ("Mar", "March"),
    ("Apr", "April"),
    ("May",),
    ("Jun", "June"),
    ("Jul", "July"),
    ("Aug", "August"),
    ("Sep", "Sept", "September"),
    ("Oct", "October"),
    ("Nov", "November"),
    ("Dec", "December"),
)
MONTH_NUMBERS = {
    spelling: number
    for number, spellings in enumerate(MONTHS, start=1)
    for spelling in spellings
}
MONTH = "|".join(sorted(MONTH_NUMBERS, key=len, reverse=True))
NAME = "film_list_to_tsv"
NEWLINE = "\n"
SKIP = "skip"
STATUS = "ok"
UTF8 = "utf-8"
WIKI_FILM = "{title} ({year} film)"
WIKI_FILM_YEARLESS = "{title} (film)"
WIKI_SERIES = "{title} (TV series)"
WINDOW = "window"
YEAR = re.compile(r"\b\d{4}\b")
YEAR_LENGTH = 4

BULLET = re.compile(
    r"^\* \*\*(?P<title>(?:\\.|[^*\\])+?)\*\*(?: \*\((?P<mark>[^()]+)\)\*)?(?P<rest>.*)$"
)
DATE_PATTERNS = (
    re.compile(
        rf"\b(?P<month>{MONTH})\b\.? (?P<day>\d{{1,2}})\b(?:[/–-]\d{{1,2}}\b)?,? ?(?P<year>\d{{4}})?"
    ),
    re.compile(rf"\b(?P<month>{MONTH})\b\.? (?P<year>\d{{4}})\b"),
    re.compile(rf"\b(?P<month>{MONTH})\b"),
    re.compile(r"\b(?P<year>\d{4})\b"),
)
RANGE_DASH = re.compile(r"–| - ")
SECTION_HEADING = re.compile(r"^## (?P<number>\d+)\. (?P<text>.+)$")
SEASON_IN_WINDOW = re.compile(r"^ \(S(?P<number>\d+)(?: anthology)?, ")
SPECIAL = re.compile(r"\bspecial\b", re.IGNORECASE)
SUBSECTION_HEADING = re.compile(r"^### (?P<text>.+)$")
TAG = re.compile(r" — \*(?P<tag>[^*]+)\*$")
THEATRICAL = re.compile(r"\btheaters?\b / ")
TOKENS = (
    ("season", re.compile(r" S(?P<number>\d+)\b")),
    (
        "season_word",
        re.compile(
            r" Season (?P<number>\d+)(?: / Series \d+)?| Vol\. (?P<volume>\d+)| Series Finale Special"
        ),
    ),
    (TITLE_TOKEN, re.compile(r" \+ \*\*(?P<title>(?:\\.|[^*\\])+?)\*\*")),
    (WINDOW, re.compile(r" \((?P<window>[^()]*)\)")),
    ("amp", re.compile(r" &(?= )")),
)


@dataclass
class Release:
    title: str
    season: str
    film: bool
    start: int


@dataclass
class SectionStats:
    bullets: int = 0
    rows: int = 0
    unparsed: list[int] = field(default_factory=list)


def trace(phase: str, name: str, detail: str) -> None:
    print(f"[{NAME}] {phase} name={name} {detail}", file=sys.stderr, flush=True)


def find_date(text: str, number: int) -> re.Match[str] | None:
    trace(ENTRY, "find_date", f"line={number} text={text!r}")
    found = [match for pattern in DATE_PATTERNS if (match := pattern.search(text))]
    best = (
        min(found, key=lambda match: (match.start(), -match.end())) if found else None
    )
    trace(EXIT, "find_date", f"line={number} match={best[0] if best else None}")
    return best


def find_year(text: str, start: int, number: int) -> str:
    trace(ENTRY, "find_year", f"line={number} start={start} text={text!r}")
    match = YEAR.search(text, start)
    year = match[0] if match else ""
    trace(EXIT, "find_year", f"line={number} year={year}")
    return year


def parse_date(text: str, fallback_year: str, number: int) -> str:
    trace(ENTRY, "parse_date", f"line={number} text={text!r}")
    match = find_date(RANGE_DASH.split(text, maxsplit=1)[0], number)
    released = ""
    if match:
        fields = match.groupdict()
        year = (
            fields.get("year") or find_year(text, match.end(), number) or fallback_year
        )
        if fields.get("month"):
            released = f"{year}-{MONTH_NUMBERS[fields['month']]:02d}" if year else ""
            if fields.get("day"):
                released += f"-{int(fields['day']):02d}"
        else:
            released = year
    trace(EXIT, "parse_date", f"line={number} released={released}")
    return released


def streaming_platform(text: str, number: int) -> str:
    trace(ENTRY, "streaming_platform", f"line={number} text={text!r}")
    streaming = THEATRICAL.split(text, maxsplit=1)[1]
    match = find_date(streaming, number)
    platform = streaming[match.end() :].strip() if match else streaming.strip()
    trace(EXIT, "streaming_platform", f"line={number} platform={platform!r}")
    return platform


def parse_window(text: str, fallback_year: str, number: int) -> tuple[str, str]:
    trace(ENTRY, "parse_window", f"line={number} window={text!r}")
    before, dash, after = text.partition(LONG_DASH)
    released = parse_date(before, fallback_year, number)
    if THEATRICAL.search(before):
        window = released, streaming_platform(before, number)
    elif released:
        window = released, after.strip() if dash else ""
    else:
        window = "", before.strip()
    trace(EXIT, "parse_window", f"line={number} window={window!r}")
    return window


def find_outlet(parsed: list[tuple[str, str]], number: int) -> str:
    trace(ENTRY, "find_outlet", f"line={number} windows={len(parsed)}")
    dated = [index for index, (released, _) in enumerate(parsed) if released]
    start = dated[0] if dated else 0
    for _, value in parsed[:start]:
        trace(
            SKIP,
            "find_outlet",
            f"line={number} reason=window before the first date value={value!r}",
        )
    outlet = next((value for _, value in parsed[start:] if value), "")
    trace(EXIT, "find_outlet", f"line={number} outlet={outlet!r}")
    return outlet


def scan_tokens(body: str, number: int) -> list[tuple[str, str, int]]:
    trace(ENTRY, "scan_tokens", f"line={number} body={body!r}")
    tokens: list[tuple[str, str, int]] = []
    position = 0
    while position < len(body):
        for kind, pattern in TOKENS:
            match = pattern.match(body, position)
            if match:
                value = next((group for group in match.groups() if group), "")
                tokens.append((kind, value, position))
                position = match.end()
                break
        else:
            trace(
                FAIL,
                "scan_tokens",
                f"line={number} position={position} text={body[position:]!r}",
            )
            return []
    trace(EXIT, "scan_tokens", f"line={number} tokens={len(tokens)}")
    return tokens


def split_tag(rest: str, number: int) -> tuple[str, str]:
    trace(ENTRY, "split_tag", f"line={number} rest={rest!r}")
    match = TAG.search(rest)
    body, tag = (rest, "") if match is None else (rest[: match.start()], match["tag"])
    trace(EXIT, "split_tag", f"line={number} tag={tag!r}")
    return body, tag


def releases_from(
    tokens: list[tuple[str, str, int]], title: str, group: str, number: int, body: str
) -> list[Release]:
    trace(ENTRY, "releases_from", f"line={number} tokens={len(tokens)}")
    anchors = [
        index for index, (kind, _, _) in enumerate(tokens) if kind in ANCHOR_KINDS
    ]
    if anchors:
        releases = []
        for index in anchors:
            kind, value, _ = tokens[index]
            film = kind == TITLE_TOKEN
            releases.append(
                Release(
                    title=ESCAPE.sub(r"\g<mark>", value) if film else title,
                    season="" if film else value,
                    film=film,
                    start=sum(
                        token_kind == WINDOW for token_kind, _, _ in tokens[: index + 1]
                    ),
                )
            )
    else:
        film = group in FILM_GROUPS
        season = "" if film or SPECIAL.search(body) else DEFAULT_SEASON
        releases = [Release(title=title, season=season, film=film, start=0)]
    trace(EXIT, "releases_from", f"line={number} releases={len(releases)}")
    return releases


def released_for(parsed: list[tuple[str, str]], start: int, number: int) -> str:
    trace(ENTRY, "released_for", f"line={number} start={start}")
    released = next((value for value, _ in parsed[start:] if value), "")
    trace(EXIT, "released_for", f"line={number} released={released}")
    return released


def wiki_title(title: str, film: bool, released: str, former: bool, number: int) -> str:
    trace(
        ENTRY,
        "wiki_title",
        f"line={number} title={title!r} film={film} released={released}",
    )
    year = released[:YEAR_LENGTH] if YEAR.fullmatch(released[:YEAR_LENGTH]) else ""
    if former:
        wiki = ""
    elif not film:
        wiki = WIKI_SERIES.format(title=title)
    elif year:
        wiki = WIKI_FILM.format(title=title, year=year)
    else:
        wiki = WIKI_FILM_YEARLESS.format(title=title)
    trace(EXIT, "wiki_title", f"line={number} wiki={wiki!r}")
    return wiki


def parse_bullet(
    line: str, number: int, group: str, note: str, fallback_year: str
) -> list[dict[str, str]]:
    trace(ENTRY, "parse_bullet", f"line={number} group={group}")
    match = BULLET.match(line)
    if match is None:
        trace(FAIL, "parse_bullet", f"line={number} reason=no bold title text={line!r}")
        return []
    title = ESCAPE.sub(r"\g<mark>", match["title"])
    former = (match["mark"] or "").startswith(FORMER_NAME)
    body, tag = split_tag(match["rest"], number)
    tokens = scan_tokens(SEASON_IN_WINDOW.sub(r" S\g<number> (", body), number)
    windows = [value for kind, value, _ in tokens if kind == WINDOW]
    if not windows:
        trace(FAIL, "parse_bullet", f"line={number} reason=no window text={line!r}")
        return []
    parsed = [parse_window(window, fallback_year, number) for window in windows]
    outlet = find_outlet(parsed, number)
    rows: list[dict[str, str]] = []
    for release in releases_from(tokens, title, group, number, body):
        released = released_for(parsed, release.start, number) or fallback_year
        rows.append(
            {
                "title": release.title,
                "season": release.season,
                "group": group,
                "released": released,
                "outlet": outlet,
                "tag": tag,
                "wiki": wiki_title(
                    release.title, release.film, released, former, number
                ),
                "imdb": "",
                "rt": "",
                "source": "",
                "status": STATUS,
                "note": note,
            }
        )
    trace(EXIT, "parse_bullet", f"line={number} rows={len(rows)}")
    return rows


def group_for(section: int, subsection: str, number: int) -> tuple[str, str] | None:
    trace(
        ENTRY, "group_for", f"line={number} section={section} subsection={subsection!r}"
    )
    found = [
        (len(prefix), value)
        for (owner, prefix), value in GROUPS.items()
        if owner == section and subsection.startswith(prefix)
    ]
    best = max(found)[1] if found else None
    trace(EXIT, "group_for", f"line={number} group={best[0] if best else None}")
    return best


def parse_document(
    lines: list[str],
) -> tuple[dict[str, list[dict[str, str]]], dict[int, SectionStats]]:
    trace(ENTRY, "parse_document", f"lines={len(lines)}")
    catalog = {group: [] for group in FILES}
    stats: dict[int, SectionStats] = {}
    section = 0
    subsection = ""
    for number, line in enumerate(lines, start=1):
        heading = SECTION_HEADING.match(line)
        if heading:
            section = int(heading["number"])
            subsection = ""
            continue
        heading = SUBSECTION_HEADING.match(line)
        if heading:
            subsection = heading["text"]
            continue
        if not line.startswith(BULLET_START):
            continue
        if section == 0:
            trace(
                SKIP,
                "parse_document",
                f"line={number} reason=bullet before the first section",
            )
            continue
        entry = stats.setdefault(section, SectionStats())
        entry.bullets += 1
        found = group_for(section, subsection, number)
        if found is None:
            trace(
                FAIL,
                "parse_document",
                f"line={number} reason=no group for section {section}",
            )
            entry.unparsed.append(number)
            continue
        group, note = found
        rows = parse_bullet(line, number, group, note, find_year(subsection, 0, number))
        if rows:
            catalog[group].extend(rows)
            entry.rows += len(rows)
        else:
            entry.unparsed.append(number)
    unparsed = sum(len(entry.unparsed) for entry in stats.values())
    written = sum(len(rows) for rows in catalog.values())
    trace(EXIT, "parse_document", f"rows={written} unparsed={unparsed}")
    return catalog, stats


def print_summary(stats: dict[int, SectionStats]) -> None:
    trace(ENTRY, "print_summary", f"sections={len(stats)}")
    for section, entry in stats.items():
        groups = "+".join(
            group for (owner, _), (group, _) in GROUPS.items() if owner == section
        )
        lines = ", ".join(map(str, entry.unparsed)) or "none"
        summary = (
            f"section {section} {groups}: bullets read {entry.bullets}, "
            f"rows written {entry.rows}, unparsed {len(entry.unparsed)} at lines {lines}"
        )
        print(summary, flush=True)
    trace(EXIT, "print_summary", f"sections={len(stats)}")


def read_lines(path: Path) -> list[str]:
    trace(ENTRY, "read_lines", f"path={path}")
    lines = path.read_text(encoding=UTF8).splitlines()
    trace(EXIT, "read_lines", f"path={path} lines={len(lines)}")
    return lines


def write_catalog(path: Path, rows: list[dict[str, str]]) -> None:
    trace(ENTRY, "write_catalog", f"path={path} rows={len(rows)}")
    lines = ["\t".join(COLUMNS)]
    for row in rows:
        cells = [row[column] for column in COLUMNS]
        for cell in cells:
            if any(mark in cell for mark in CELL_MARKS):
                raise ValueError(
                    f"cell {cell!r} in {path.name} holds a tab or a line break"
                )
        lines.append("\t".join(cells))
    path.write_text(f"{NEWLINE.join(lines)}{NEWLINE}", encoding=UTF8, newline=NEWLINE)
    trace(EXIT, "write_catalog", f"path={path} lines={len(lines)}")


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding=UTF8, errors=BACKSLASH_REPLACE)
    parser = argparse.ArgumentParser(prog=NAME)
    parser.add_argument("markdown_path", type=Path)
    parser.add_argument("output_folder", type=Path)
    options = parser.parse_args()
    trace(
        ENTRY,
        "main",
        f"markdown_path={options.markdown_path} output_folder={options.output_folder}",
    )
    try:
        lines = read_lines(options.markdown_path)
        catalog, stats = parse_document(lines)
        options.output_folder.mkdir(parents=True, exist_ok=True)
        for group, rows in catalog.items():
            write_catalog(options.output_folder / FILES[group], rows)
    except (OSError, UnicodeDecodeError) as error:
        trace(FAIL, "main", f"error={type(error).__name__}: {error}")
        trace(EXIT, "main", f"code={EXIT_FAIL}")
        return EXIT_FAIL
    print_summary(stats)
    unparsed = sum(len(entry.unparsed) for entry in stats.values())
    code = EXIT_FAIL if unparsed else EXIT_OK
    trace(EXIT, "main", f"code={code} unparsed={unparsed}")
    return code


if __name__ == "__main__":
    sys.exit(main())
