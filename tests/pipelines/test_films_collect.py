import contextlib
import gzip
import io
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from pipelines.config import EXIT_FAIL, EXIT_OK
from pipelines.config import films as config
from pipelines.films import collect, facts
from tests.pipelines.test_films_facts import (
    LABELS,
    PARENTS,
    SEVERANCE,
    SUPERMAN,
    Replies,
    claim,
    entity,
    ids_for,
    item,
    labelled,
    moment,
)
from tests.pipelines.test_films_rt import block, not_found, page

TEMP_PREFIX = "dotfiles-films-collect-"
TAB = "\t"
NEWLINE = "\n"
UTF8 = "utf-8"
BASE = "https://www.rottentomatoes.com"
CATALOG_HEADER = "title\tseason\tgroup\treleased\toutlet\ttag\twiki\timdb\trt\tsource\tstatus\tnote\n"
OUTPUT_HEADER = (
    "title\tseason\tgroup\treleased\toutlet\ttag\twiki\timdb\trt\tsource\tstatus\tnote\tqid\twiki_match\twiki_dates"
    "\tcountries\tlanguages\tminutes\tcost\tcompanies\timdb_rating\timdb_votes\trt_critics\trt_audience\trt_seasons\tgaps\n"
)
CATALOG_ROWS = (
    "Superman\t\tfilm\t2025-07-11\tWarner Bros.\tSci-Fi\tSuperman (2025 film)\t\t\thttps://example.com/superman\tok\t\n"
    "Severance\t2\tseries\t2025-01-17\tApple TV\tSci-Fi\tSeverance (TV series)\t\t\t\tok\t\n"
    "Elio\t\tanimated_film\t2025-06-20\tDisney\tSci-Fi\tElio (2025 film)\t\t\t\tok\t\n"
    "Tron: Ares\t\tfilm\t2026-12-31\tDisney\tSci-Fi\tTron: Ares\t\t\thttps://example.com/tron\tout\tdelayed\n"
    "No Such Film\t\tfilm\t2025-01-01\tA24\tSci-Fi\tNo Such Film (film)\t\t\t\tok\t\n"
    "Mickey 17\t\tfilm\t2025-03-07\tWarner Bros.\tSci-Fi\t\t\t\t\tok\t\n"
)
ELIO = entity(
    "Q113879962",
    "Elio (film)",
    {
        "P31": [item("Q202866")],
        "P345": [claim("tt4900148")],
        "P1258": [claim("m/elio")],
        "P577": [moment("+2025-06-20T00:00:00Z")],
        "P495": [item("Q30")],
        "P272": [item("Q127552")],
        "P750": [item("Q1323594")],
    },
)
MISSING = {"id": "-1", "missing": "", "site": "enwiki", "title": "No Such Film (film)"}
ENTITIES = {
    "entities": {"Q116547790": SUPERMAN, "Q101096725": SEVERANCE, "Q113879962": ELIO, "-1": MISSING},
    "success": 1,
}
ALL_LABELS = {
    **LABELS["entities"],
    **labelled("Q127552", "Pixar"),
    **labelled("Q1323594", "Walt Disney Studios"),
}
DATASET = "tconst\taverageRating\tnumVotes\ntt5950044\t7.1\t210000\ntt11280740\t8.3\t140000\n"
DATASET_BYTES = gzip.compress(DATASET.encode(UTF8), mtime=0)
EMPTY_FACTS = ("", "", "", "", "", "", "", "")
EMPTY_SCORES = ("", "", "")
EXPECTED = (
    (
        (
            "Superman",
            "",
            "film",
            "2025-07-11",
            "Warner Bros.",
            "Sci-Fi",
            "Superman (2025 film)",
            "tt5950044",
            "superman_2025",
            "https://example.com/superman",
            "ok",
            "",
        ),
        (
            "Q116547790",
            "",
            "2025-07-11,2025-07-10,2025-07-09",
            "United States",
            "",
            "129",
            "225000000",
            "DC Studios,Warner Bros. Entertainment,InterCom",
        ),
        ("7.1", "210000"),
        ("83", "90", ""),
        "",
    ),
    (
        (
            "Severance",
            "2",
            "series",
            "2025-01-17",
            "Apple TV",
            "Sci-Fi",
            "Severance (TV series)",
            "tt11280740",
            "severance",
            "",
            "ok",
            "",
        ),
        ("Q101096725", "", "", "United States,Canada", "English", "48.5", "5000000", "Q7304367,Apple TV,InterCom"),
        ("8.3", "140000"),
        ("94", "74", "2:94"),
        "",
    ),
    (
        (
            "Elio",
            "",
            "animated_film",
            "2025-06-20",
            "Disney",
            "Sci-Fi",
            "Elio (2025 film)",
            "tt4900148",
            "elio",
            "",
            "ok",
            "",
        ),
        ("Q113879962", "Elio (film)", "2025-06-20", "United States", "", "", "", "Pixar,Walt Disney Studios"),
        ("", ""),
        EMPTY_SCORES,
        "imdb_rating,rt_page,rt_critics,rt_audience",
    ),
    (
        (
            "Tron: Ares",
            "",
            "film",
            "2026-12-31",
            "Disney",
            "Sci-Fi",
            "Tron: Ares",
            "",
            "",
            "https://example.com/tron",
            "out",
            "delayed",
        ),
        EMPTY_FACTS,
        ("", ""),
        EMPTY_SCORES,
        "",
    ),
    (
        ("No Such Film", "", "film", "2025-01-01", "A24", "Sci-Fi", "No Such Film (film)", "", "", "", "ok", ""),
        EMPTY_FACTS,
        ("", ""),
        EMPTY_SCORES,
        "qid,imdb_id,rt_id,imdb_rating,rt_critics,rt_audience",
    ),
    (
        ("Mickey 17", "", "film", "2025-03-07", "Warner Bros.", "Sci-Fi", "", "", "", "", "ok", ""),
        EMPTY_FACTS,
        ("", ""),
        EMPTY_SCORES,
        "wiki,qid,imdb_id,rt_id,imdb_rating,rt_critics,rt_audience",
    ),
)
EXPECTED_COUNTS = {
    "wiki": 1,
    "qid": 2,
    "imdb_id": 2,
    "rt_id": 2,
    "imdb_rating": 3,
    "rt_page": 1,
    "rt_critics": 3,
    "rt_audience": 3,
}


def cells_of(parts: tuple) -> list[str]:
    return [*parts[0], *parts[1], *parts[2], *parts[3], parts[4]]


EXPECTED_FILE = OUTPUT_HEADER + "".join(TAB.join(cells_of(parts)) + NEWLINE for parts in EXPECTED)
ELIO_URL = f"{BASE}/m/elio"
EXPECTED_ERRORS = f"[films] fail name=pages url={ELIO_URL} cause=HTTPError: HTTP Error 404: Not Found\n"


def server() -> Replies:
    return Replies(
        ("/m/superman_2025", page(block('"83%"', '"90%"')).encode(UTF8)),
        ("/tv/severance/s02", page(block('"94%"', '"74%"')).encode(UTF8)),
        ("/m/elio", not_found()),
        ("title.ratings.tsv.gz", DATASET_BYTES),
        ("ids=", ids_for(PARENTS, ALL_LABELS)),
        ("titles=", ENTITIES),
    )


def step_lines(cache: Path, out: Path) -> list[str]:
    dataset = (cache / "title.ratings.tsv.gz").as_posix()
    return [
        "[films] step name=catalog files=1 rows=6 out=1",
        "[films] skip name=entities title=Mickey 17 cause=the wiki cell is empty",
        "[films] skip name=entities title=Elio (2025 film) cause=the wiki title has no wikidata item",
        "[films] skip name=entities title=No Such Film (film) cause=the wiki title has no wikidata item",
        "[films] step name=candidate cell=Elio (2025 film) title=Elio (film)",
        "[films] skip name=candidate cell=No Such Film (film) cause=no candidate title has an item that fits the group",
        "[films] step name=candidate requests=3 rows=2 resolved=1 missing=1",
        "[films] step name=classes requests=0 classes=0",
        "[films] step name=entities requests=4 rows=6 resolved=3 missing=2",
        "[films] step name=labels requests=1 items=10 unlabeled=1",
        "[films] step name=facts rows=6 both=0 missing=2",
        f"[films] step name=cache folder={cache.as_posix()} purged=0",
        f"[films] step name=dataset file={dataset} downloaded bytes={len(DATASET_BYTES)}",
        "[films] step name=ratings rows=6 rated=2 unknown=1 no_id=2",
        "[films] step name=imdb rows=6 both=0 rated=2 unknown=1",
        f"[films] step name=cache folder={cache.as_posix()} purged=0",
        "[films] step name=pages rows=6 pages=3 fetched=2 cached=0 missing=1 empty=1 no_id=2",
        "[films] step name=rt rows=6 both=2 scored=2 empty=1",
        "[films] step name=gaps wiki=1 qid=2 imdb_id=2 rt_id=2 imdb_rating=3 rt_page=1 rt_critics=3 rt_audience=3",
        f"[films] step name=write file={out.as_posix()} rows=6",
        f"[films] exit name=films.collect ok rows=6 both=2 file={out.as_posix()}",
    ]


def catalog_in(root: Path, rows: str = CATALOG_ROWS) -> Path:
    catalog = root / "catalog"
    catalog.mkdir()
    (catalog / "films.tsv").write_bytes((CATALOG_HEADER + rows).encode(UTF8))
    return catalog


def run_main(*args: str) -> tuple[int, str, str]:
    out, errors = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(errors):
        code = collect.main(list(args))
    return code, out.getvalue(), errors.getvalue()


class Gaps(unittest.TestCase):
    def test_every_missing_value_adds_its_code_in_the_order_of_the_header(self):
        full = dict.fromkeys(config.OUTPUT_HEADER, "x")
        self.assertEqual(collect.gaps_of(full, False), [])
        self.assertEqual(collect.gaps_of(full, True), ["rt_page"])
        cases = (
            ("wiki", "wiki"),
            ("qid", "qid"),
            ("imdb", "imdb_id"),
            ("rt", "rt_id"),
            ("imdb_rating", "imdb_rating"),
            ("rt_critics", "rt_critics"),
            ("rt_audience", "rt_audience"),
        )
        for column, code in cases:
            with self.subTest(code=code):
                self.assertEqual(collect.gaps_of(full | {column: ""}, False), [code])
        empty = dict.fromkeys(config.OUTPUT_HEADER, "")
        self.assertEqual(
            collect.gaps_of(empty, True),
            ["wiki", "qid", "imdb_id", "rt_id", "imdb_rating", "rt_page", "rt_critics", "rt_audience"],
        )

    def test_a_row_has_both_with_a_rating_and_a_critics_or_an_audience_score(self):
        base = dict.fromkeys(config.OUTPUT_HEADER, "")
        cases = (
            ({"imdb_rating": "7.1", "rt_critics": "83", "rt_audience": "90"}, True),
            ({"imdb_rating": "7.1", "rt_audience": "90"}, True),
            ({"imdb_rating": "7.1"}, False),
            ({"rt_critics": "83"}, False),
            ({}, False),
        )
        for cells, expected in cases:
            with self.subTest(cells=cells):
                self.assertEqual(collect.both(base | cells), expected)


class Collect(unittest.TestCase):
    def test_collect_runs_the_3_steps_and_prints_one_line_per_step(self):
        temp = tempfile.TemporaryDirectory(prefix=TEMP_PREFIX)
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        catalog = catalog_in(root)
        cache = root / "cache"
        out, errors = io.StringIO(), io.StringIO()
        replies = server()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(errors):
            rows, counts = collect.collect(catalog, cache, replies, time.time())
        lines = [TAB.join(row[column] for column in config.OUTPUT_HEADER) for row in rows]
        self.assertEqual(lines, EXPECTED_FILE[len(OUTPUT_HEADER) :].splitlines())
        self.assertEqual(counts, EXPECTED_COUNTS)
        self.assertEqual(out.getvalue().splitlines(), step_lines(cache, Path("unused"))[:19])
        self.assertEqual(errors.getvalue(), EXPECTED_ERRORS)


class Main(unittest.TestCase):
    def test_main_writes_the_ratings_tsv_in_the_catalog_order(self):
        temp = tempfile.TemporaryDirectory(prefix=TEMP_PREFIX)
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        catalog = catalog_in(root)
        out = root / "nested" / "ratings.tsv"
        cache = root / "cache"
        self.assertEqual([len(cells_of(parts)) for parts in EXPECTED], [26, 26, 26, 26, 26, 26])
        self.assertEqual(len(OUTPUT_HEADER.rstrip(NEWLINE).split(TAB)), 26)
        with mock.patch.object(facts, "fetch", server()):
            code, printed, errors = run_main("--catalog", str(catalog), "--out", str(out), "--cache", str(cache))
        self.assertEqual(code, EXIT_OK, errors)
        self.assertEqual(out.read_bytes(), EXPECTED_FILE.encode(UTF8))
        entry = f"[films] entry name=films.collect argv=--catalog {catalog} --out {out} --cache {cache}"
        self.assertEqual(printed.splitlines(), [entry, *step_lines(cache, out)])
        self.assertEqual(errors, EXPECTED_ERRORS)

    def test_a_bad_catalog_row_stops_the_run_before_any_request(self):
        temp = tempfile.TemporaryDirectory(prefix=TEMP_PREFIX)
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        catalog = catalog_in(root, "\t\tfilm\t2025-07-11\tA24\tSci-Fi\tElio (film)\t\t\t\tok\t\n")
        replies = server()
        with mock.patch.object(facts, "fetch", replies):
            code, printed, errors = run_main(
                "--catalog", str(catalog), "--out", str(root / "out.tsv"), "--cache", str(root / "cache")
            )
        self.assertEqual(code, EXIT_FAIL)
        self.assertEqual(printed.count("\n"), 1)
        self.assertEqual(
            errors.splitlines()[0],
            f"[films] fail name=films.collect file={(catalog / 'films.tsv').as_posix()}"
            " row=2 cause=the title cell is empty",
        )
        self.assertEqual(replies.urls, [])
        self.assertFalse((root / "out.tsv").exists())

    def test_a_failed_request_exits_1_before_the_output_is_written(self):
        temp = tempfile.TemporaryDirectory(prefix=TEMP_PREFIX)
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        catalog = catalog_in(root)
        out = root / "ratings.tsv"
        with mock.patch.object(facts, "fetch", Replies(("titles=", OSError("down")))):
            code, _, errors = run_main("--catalog", str(catalog), "--out", str(out), "--cache", str(root / "cache"))
        self.assertEqual(code, EXIT_FAIL)
        self.assertIn("[films] fail name=films.collect OSError: down\n", errors)
        self.assertIn("[films] exit name=films.collect fail code=1\n", errors)
        self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
