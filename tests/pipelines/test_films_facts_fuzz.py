import contextlib
import io
import json
import random
import string
import tempfile
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

from pipelines.config import films as config
from pipelines.films import facts

SEED = 20270102
DRAWS = 20000
RUNS = 300
ROWS_MAX = 60
TITLE_MAX = 40
TITLE_CELL_MAX = 12
KINDS_MAX = 3
YEARS_MAX = 3
CLAIMS_MAX = 4
CLASS_MAX = 20
PARENTS_MAX = 4
LABEL_MAX = 5
SERIES_CHANCE = 0.5
CLAIM_CHANCE = 0.85
NO_CLAIMS_CHANCE = 0.05
NO_WIKI_CHANCE = 0.1
FOUND_CHANCE = 0.4
UTF8 = "utf-8"
IDS = "ids"
TITLES = "titles"
LONG_ID = "Q" + "9" * 30
ENTITY_IDS = ("Q1", "", LONG_ID)
SETTLED_IDS = ("Q1", LONG_ID)
ALPHABET = string.ascii_letters + string.digits + " .,+-_'\"\\/|:()!?’*\t\n\r\x00中é"
RELEASED = (
    "2025",
    "2026",
    "2025-01",
    "2026-12",
    "2025-01-01",
    "2025-06-20",
    "2026-12-31",
    "0000",
    "9999-12-31",
    "10000-01-01",
)
CELLS = (
    " (2025 film)",
    " (2026 film)",
    " (TV series)",
    " (2025 TV series)",
    " (American TV series)",
    " (miniseries)",
    " (film)",
    " (anime)",
    "",
)
GROUPS = [group.value for group in config.Group] + ["", "movie"]
PROPS = (config.PROP_INSTANCE, config.PROP_RELEASE, config.PROP_IMDB)
SNAK_TYPES = (config.SNAK_VALUE, "somevalue", "novalue")
BAD_TIMES = ({"time": None}, {"time": 5})
HARMLESS = (
    None,
    1,
    "x",
    [],
    {},
    {"id": 5},
    {"id": None},
    {"time": "2025"},
    {"time": "+" * 400},
    {"time": "-0050-01-01T00:00:00Z"},
    *BAD_TIMES,
)
COUNTING = (
    {"id": "Q1"},
    {"time": "+2025-06-20T00:00:00Z"},
    {"time": "+0000-00-00T00:00:00Z"},
    {"time": "+2025-06-20T00:00:00Z", "precision": 9},
)
VALUES = (*HARMLESS, *COUNTING)
YEARS = (0, 1001, 2024, 2025, 2026, 2027, 9999)
POOL = [f"Q{number}" for number in range(1, 30)] + [
    *config.FILM_CLASSES,
    *config.SERIES_CLASSES,
    *config.REFUSED_CLASSES,
]
STOPS = frozenset(config.FILM_CLASSES + config.SERIES_CLASSES + config.REFUSED_CLASSES)
BROKEN = (
    ({config.PROP_INSTANCE: [{config.KEY_MANSNAK: "x"}]}, "str"),
    ([], "list"),
    ({config.PROP_INSTANCE: [None]}, "NoneType"),
)
FACTS_FAIL = (
    "[films] fail name=films.facts error=AttributeError: '{name}' object has no attribute 'get'\n"
    "[films] exit name=films.facts fail code=1\n"
)
FACTS_EXIT_FAIL = 1
FILLED = (config.COLUMN_IMDB, config.COLUMN_RT)


def catalog_bytes(cells: dict[str, str]) -> bytes:
    header = config.TAB.join(config.CATALOG_HEADER)
    row = config.TAB.join(cells[column] for column in config.CATALOG_HEADER)
    return (header + config.NEWLINE + row + config.NEWLINE).encode(UTF8)


def run_facts(cells: dict[str, str], item: dict) -> tuple[int, str, bool]:
    out, errors = io.StringIO(), io.StringIO()
    with tempfile.TemporaryDirectory() as name:
        root = Path(name)
        folder = root / "catalog"
        folder.mkdir()
        (folder / "a.tsv").write_bytes(catalog_bytes(cells))
        target = root / "facts.tsv"
        with (
            mock.patch.object(facts, "fetch", lambda url: answer({"Q1": item})),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(errors),
        ):
            code = facts.main(["--catalog", str(folder), "--out", str(target)])
        return code, errors.getvalue(), target.exists()


def junk(rng: random.Random, top: int) -> str:
    return "".join(rng.choice(ALPHABET) for _ in range(rng.randint(0, top)))


def snak(value: object, kind: str = config.SNAK_VALUE) -> dict:
    return {config.KEY_SNAKTYPE: kind, "datatype": "wikibase-item", config.KEY_DATAVALUE: {config.KEY_VALUE: value}}


def answer(found: dict) -> bytes:
    return json.dumps({config.KEY_ENTITIES: found, "success": 1}).encode(UTF8)


def query(url: str) -> dict[str, list[str]]:
    return urllib.parse.parse_qs(urllib.parse.urlsplit(url).query, keep_blank_values=True)


def subclassed(qid: str, parents: list[str]) -> dict:
    claims = [{config.KEY_MANSNAK: snak({config.KEY_ID: parent})} for parent in parents]
    return {config.KEY_ID: qid, config.KEY_CLAIMS: {config.PROP_SUBCLASS: claims}}


def labelled(qid: str, label: str) -> dict:
    return {config.KEY_ID: qid, config.KEY_LABELS: {"en": {config.WIKIDATA_LANGUAGE: "en", config.KEY_VALUE: label}}}


def entity(rng: random.Random, title: str | None = None, ids: tuple[str, ...] = ENTITY_IDS) -> dict:
    claims: dict[str, list] = {}
    for prop in PROPS:
        if rng.random() < CLAIM_CHANCE:
            claims[prop] = [
                {config.KEY_MANSNAK: snak(rng.choice(VALUES), rng.choice(SNAK_TYPES))}
                for _ in range(rng.randint(0, CLAIMS_MAX))
            ]
    item: dict = {config.KEY_ID: rng.choice(ids), config.KEY_CLAIMS: claims}
    if title is not None:
        item[config.KEY_SITELINKS] = {config.WIKIDATA_SITE: {config.KEY_TITLE: title}}
    if rng.random() < NO_CLAIMS_CHANCE:
        del item[config.KEY_CLAIMS]
    return item


def fitted(rng: random.Random, kinds: list[str], years: list[int]) -> dict:
    claims = {
        config.PROP_INSTANCE: [{config.KEY_MANSNAK: snak({config.KEY_ID: kind})} for kind in kinds],
        config.PROP_RELEASE: [
            {config.KEY_MANSNAK: snak({config.KEY_TIME: f"+{year:04d}-06-20T00:00:00Z"})} for year in years
        ],
    }
    for claims_of in claims.values():
        claims_of.extend(
            {config.KEY_MANSNAK: snak(rng.choice(HARMLESS), rng.choice(SNAK_TYPES))}
            for _ in range(rng.randint(0, CLAIMS_MAX))
        )
    return {config.KEY_ID: rng.choice(ENTITY_IDS), config.KEY_CLAIMS: claims}


def row(rng: random.Random) -> dict[str, str]:
    cells = dict.fromkeys(config.CATALOG_HEADER, "")
    cells.update(
        title=junk(rng, TITLE_CELL_MAX),
        released=rng.choice(RELEASED),
        group=rng.choice(GROUPS),
        status=rng.choice((config.Status.OK, config.Status.OUT)),
        wiki=junk(rng, TITLE_MAX) + rng.choice(CELLS),
    )
    if rng.random() < NO_WIKI_CHANCE:
        cells[config.COLUMN_WIKI] = ""
    return cells


def graph(rng: random.Random) -> dict[str, list[str]]:
    return {qid: rng.sample(POOL, rng.randint(0, PARENTS_MAX)) for qid in POOL}


def parents_fetch(parents: dict[str, list[str]], calls: list[list[str]]) -> facts.Fetch:
    def fetch(url: str) -> bytes:
        ids = query(url)[IDS][0].split(config.PIPE)
        calls.append(ids)
        return answer({qid: subclassed(qid, parents.get(qid, [])) for qid in ids})

    return fetch


def near_and_far(kinds: list[str], parents: dict[str, list[str]]) -> tuple[set[str], set[str]]:
    near = {parent for kind in kinds if kind not in STOPS for parent in parents.get(kind, ())}
    far = {grand for parent in near if parent not in STOPS for grand in parents.get(parent, ())}
    return near, far


def reaches(kinds: list[str], targets: tuple[str, ...], parents: dict[str, list[str]]) -> bool:
    near, far = near_and_far(kinds, parents)
    return bool((set(kinds) | near | far) & set(targets))


def asked_classes(kinds: list[str], parents: dict[str, list[str]]) -> set[str]:
    near, _ = near_and_far(kinds, parents)
    return {kind for kind in kinds if kind not in STOPS} | {parent for parent in near if parent not in STOPS}


def expected_cause(
    item: dict, kinds: list[str], years: list[int], cells: dict[str, str], parents: dict[str, list[str]]
) -> str:
    series = cells[config.COLUMN_GROUP] in config.SERIES_GROUPS
    kind = config.KIND_SERIES if series else config.KIND_FILM
    if not reaches(kinds, config.SERIES_CLASSES if series else config.FILM_CLASSES, parents):
        return config.CAUSE_NO_CLASS.format(qid=item[config.KEY_ID], kind=kind)
    year = int(cells[config.COLUMN_RELEASED][: config.YEAR_DIGITS])
    if not series and all(abs(found - year) > config.YEAR_WINDOW for found in years):
        return config.CAUSE_NO_YEAR.format(
            qid=item[config.KEY_ID], first=year - config.YEAR_WINDOW, last=year + config.YEAR_WINDOW
        )
    return ""


class Api:
    def __init__(self, rng: random.Random) -> None:
        self.rng = rng
        self.offered: set[str] = set()

    def __call__(self, url: str) -> bytes:
        params = query(url)
        if TITLES in params:
            asked = params[TITLES][0]
            if not asked:
                raise facts.ApiError(url, "param-missing", "", "")
            found = {}
            for title in asked.split(config.PIPE):
                if self.rng.random() < FOUND_CHANCE:
                    found[title] = entity(self.rng, title, SETTLED_IDS)
                    self.offered.add(title)
            return answer(found)
        ids = params[IDS][0].split(config.PIPE)
        if "labels" in params["props"][0]:
            return answer({qid: labelled(qid, junk(self.rng, LABEL_MAX)) for qid in ids})
        return answer({qid: subclassed(qid, self.rng.sample(POOL, self.rng.randint(0, PARENTS_MAX))) for qid in ids})


class StagesFuzz(unittest.TestCase):
    def test_every_draw_gives_each_stage_once_without_the_cell_itself(self):
        rng = random.Random(SEED)
        for _ in range(DRAWS):
            wiki, released = junk(rng, TITLE_MAX), rng.choice(RELEASED)
            series = rng.random() < SERIES_CHANCE
            plan = facts.stages(wiki, released, series)
            flat = [title for stage in plan for title in stage]
            self.assertEqual(len(plan), len(config.SERIES_STAGES if series else config.FILM_STAGES), plan)
            self.assertNotIn(wiki, flat)
            self.assertEqual(len(flat), len(set(flat)), plan)
            self.assertNotIn(config.TYPOGRAPHIC_APOSTROPHE, "".join(flat), plan)
            self.assertTrue(all(isinstance(title, str) for title in flat))


class ClassFuzz(unittest.TestCase):
    def cause(self, item: dict, cells: dict[str, str], parents: dict[str, list[str]]) -> str:
        classes = facts.Classes()
        classes.learn(facts.item_ids(item, config.PROP_INSTANCE), parents_fetch(parents, []))
        return facts.class_cause(item, cells, classes)

    def test_a_junk_claim_never_raises_and_an_item_without_a_known_class_is_refused_by_name(self):
        rng = random.Random(SEED)
        for _ in range(DRAWS):
            item, cells = entity(rng), row(rng)
            kind = config.KIND_SERIES if cells[config.COLUMN_GROUP] in config.SERIES_GROUPS else config.KIND_FILM
            self.assertEqual(
                self.cause(item, cells, {}), config.CAUSE_NO_CLASS.format(qid=item[config.KEY_ID], kind=kind), item
            )

    def test_an_item_fits_or_is_refused_by_the_class_rule_on_a_random_class_graph(self):
        rng = random.Random(SEED)
        for _ in range(DRAWS):
            parents = graph(rng)
            kinds = rng.sample(POOL, rng.randint(0, KINDS_MAX))
            years = rng.sample(YEARS, rng.randint(0, YEARS_MAX))
            item, cells = fitted(rng, kinds, years), row(rng)
            self.assertEqual(
                self.cause(item, cells, parents),
                expected_cause(item, kinds, years, cells, parents),
                (kinds, years, cells),
            )


class LearnFuzz(unittest.TestCase):
    def test_each_class_within_2_levels_is_asked_once_and_an_accepted_or_refused_class_is_never_asked(self):
        rng = random.Random(SEED)
        for _ in range(DRAWS):
            parents, calls = graph(rng), []
            kinds = rng.sample(POOL, rng.randint(0, CLASS_MAX))
            classes = facts.Classes()
            classes.learn(kinds, parents_fetch(parents, calls))
            asked = [qid for call in calls for qid in call]
            self.assertEqual(len(asked), len(set(asked)), (kinds, asked))
            self.assertEqual(set(asked), asked_classes(kinds, parents), (kinds, asked))
            self.assertEqual(classes.requests, len(calls))
            self.assertTrue(all(len(call) <= config.WIKIDATA_VALUES_PER_REQUEST for call in calls))
            before = len(calls)
            classes.learn(kinds, parents_fetch(parents, calls))
            self.assertEqual(len(calls), before)
            for part in (kinds, rng.sample(kinds, rng.randint(0, len(kinds)))):
                for targets in (config.FILM_CLASSES, config.SERIES_CLASSES):
                    self.assertEqual(classes.reaches(part, targets), reaches(part, targets, parents), (part, targets))


class ResolveFuzz(unittest.TestCase):
    def check(self, cells: dict[str, str], found: dict[str, str], offered: set[str]) -> None:
        self.assertEqual(set(found), set(config.FACTS_HEADER))
        for column in config.CATALOG_HEADER:
            self.assertTrue(found[column] == cells[column] or (not cells[column] and column in FILLED), column)
        if cells[config.COLUMN_STATUS] != config.Status.OK or not cells[config.COLUMN_WIKI]:
            self.assertEqual([found[column] for column in config.FACTS_EXTRA], [""] * len(config.FACTS_EXTRA))
        qid, match = found[config.COLUMN_QID], found[config.COLUMN_WIKI_MATCH]
        if not qid:
            self.assertEqual(match, "")
            return
        self.assertIn(match or cells[config.COLUMN_WIKI], offered)
        self.assertNotEqual(match, cells[config.COLUMN_WIKI])

    def test_every_run_keeps_the_catalog_cells_and_fills_only_the_item_of_a_title_the_api_offered(self):
        rng = random.Random(SEED)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            for _ in range(RUNS):
                rows = [row(rng) for _ in range(rng.randint(0, ROWS_MAX))]
                api = Api(rng)
                output, report = facts.resolve(rows, api)
                self.assertEqual(len(output), len(rows))
                picked = sum(found[config.COLUMN_QID] != "" for found in output)
                live = sum(cells[config.COLUMN_STATUS] == config.Status.OK for cells in rows)
                fallback = sum(found[config.COLUMN_WIKI_MATCH] != "" for found in output)
                self.assertEqual((report.resolved, report.missing, report.fallback), (picked, live - picked, fallback))
                for cells, found in zip(rows, output, strict=True):
                    self.check(cells, found, api.offered)


class BrokenShapes(unittest.TestCase):
    def test_a_time_that_is_null_or_a_number_counts_as_a_missing_date(self):
        film = {config.COLUMN_GROUP: config.Group.FILM.value, config.COLUMN_RELEASED: "2025-06-20"}
        for value in BAD_TIMES:
            item = {
                config.KEY_ID: "Q1",
                config.KEY_CLAIMS: {
                    config.PROP_INSTANCE: [{config.KEY_MANSNAK: snak({config.KEY_ID: config.CLASS_FILM})}],
                    config.PROP_RELEASE: [{config.KEY_MANSNAK: snak(value)}],
                },
            }
            with self.subTest(value=value):
                self.assertEqual(
                    facts.class_cause(item, film, facts.Classes()),
                    config.CAUSE_NO_YEAR.format(qid="Q1", first=2024, last=2026),
                )
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    self.assertEqual(facts.dates(item), ([], 1))
                self.assertEqual(
                    out.getvalue(),
                    "[films] skip name=release qid=Q1 value= cause=the date is not in the wikidata form"
                    " +2025-07-11T00:00:00Z\n",
                )

    def test_a_broken_api_shape_ends_the_command_with_a_fail_line_and_exit_1(self):
        title = "Sun (2025 film)"
        cells: dict[str, str] = dict.fromkeys(config.CATALOG_HEADER, "")
        cells.update(
            {
                config.COLUMN_TITLE: "Sun",
                config.COLUMN_GROUP: config.Group.FILM.value,
                config.COLUMN_RELEASED: "2025-06-20",
                config.COLUMN_OUTLET: "Studio",
                config.COLUMN_WIKI: title,
                config.COLUMN_STATUS: config.Status.OK,
            }
        )
        for claims, name in BROKEN:
            with self.subTest(claims=claims):
                item = {
                    config.KEY_ID: "Q1",
                    config.KEY_CLAIMS: claims,
                    config.KEY_SITELINKS: {config.WIKIDATA_SITE: {config.KEY_TITLE: title}},
                }
                code, errors, written = run_facts(cells, item)
                self.assertEqual((code, errors, written), (FACTS_EXIT_FAIL, FACTS_FAIL.format(name=name), False))

    def test_a_batch_of_only_empty_titles_sends_no_request(self):
        asked = []

        def fetch(url: str) -> bytes:
            asked.append(query(url)[TITLES][0])
            return answer({})

        self.assertEqual(facts.request_entities(["", ""], fetch), ({}, 0))
        self.assertEqual(facts.request_entities(["", "Sun", ""], fetch), ({}, 1))
        self.assertEqual(asked, ["Sun"])


if __name__ == "__main__":
    unittest.main()
