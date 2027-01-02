import contextlib
import io
import os
import tempfile
import threading
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from pipelines.config import EXIT_FAIL, EXIT_OK, EXIT_USAGE
from pipelines.config import films as config
from pipelines.films import facts, rt

TEMP_PREFIX = "dotfiles-films-rt-"
TAB = "\t"
NEWLINE = "\n"
UTF8 = "utf-8"
NOW = 1_800_000_000.0
LIFETIME = 12 * 60 * 60
BASE = "https://www.rottentomatoes.com"
OPEN = '<script type="application/json" data-json="reviewsData">'
OUTSIDE_UTF8 = b"\xff"
REPLACEMENT = "\ufffd"
SEASON_CAUSE = "the season page holds no score block"
DIGEST = "cc48ca25e39c91dce48982c08628e55cea5bede36647cf785c4c40694e9b8606"
IMDB_HEADER = (
    "title\tseason\tgroup\treleased\toutlet\ttag\twiki\timdb\trt\tsource\tstatus\tnote"
    "\tqid\twiki_match\twiki_dates\tcountries\tlanguages\tminutes\tcost\tcompanies\timdb_rating\timdb_votes\n"
)
RATINGS_HEADER = IMDB_HEADER.rstrip(NEWLINE) + "\trt_critics\trt_audience\trt_seasons\n"
SUPERMAN_CELLS = (
    "Superman",
    "",
    "film",
    "2025-07-11",
    "Warner Bros.",
    "Sci-Fi",
    "Superman (2025 film)",
    "tt5950044",
    "superman_2025",
    "",
    "ok",
    "",
    "Q116547790",
    "",
    "2025-07-11",
    "United States",
    "",
    "129",
    "225000000",
    "DC Studios",
    "7.1",
    "210000",
)
ELIO_CELLS = (
    "Elio",
    "",
    "animated_film",
    "2025-06-20",
    "Disney",
    "Sci-Fi",
    "Elio (film)",
    "tt4900148",
    "",
    "",
    "ok",
    "",
    "Q113879962",
    "",
    "2025-06-20",
    "United States",
    "",
    "99",
    "150000000",
    "Pixar",
    "",
    "",
)


def block(critics: str | None = '"83%"', audience: str | None = '"90%"') -> str:
    parts = []
    if critics is not None:
        parts.append(f'"criticsScore":{{"certified":true,"scorePercent":{critics},"sentiment":"POSITIVE"}}')
    if audience is not None:
        parts.append(f'"audienceScore":{{"scorePercent":{audience}}}')
    return "{" + ",".join([*parts, '"reviews":[],"title":"Superman &mdash; Season 2"']) + "}"


def page(block_text: str = block()) -> str:
    return f"<html>\n<script>var a = 1;</script>\n{OPEN}{block_text}</script>\n</html>"


def row(title: str, group: str = "film", season: str = "", rt_id: str = "", status: str = "ok") -> dict[str, str]:
    return {"title": title, "group": group, "season": season, "rt": rt_id, "status": status}


class Replies:
    def __init__(self, *rules: tuple[str, object]) -> None:
        self.rules = rules
        self.urls: list[str] = []

    def __call__(self, url: str) -> bytes:
        self.urls.append(url)
        for marker, response in self.rules:
            if marker in url:
                if isinstance(response, Exception):
                    raise response
                return response.encode(UTF8)
        raise AssertionError(f"no canned answer for {url}")


def cache_folder(case: unittest.TestCase) -> Path:
    temp = tempfile.TemporaryDirectory(prefix=TEMP_PREFIX)
    case.addCleanup(temp.cleanup)
    folder = Path(temp.name) / "cache"
    folder.mkdir()
    return folder


def stamp(path: Path, age: float = 0) -> None:
    moment = NOW - age
    os.utime(path, (moment, moment))


def not_found(url: str = BASE) -> urllib.error.HTTPError:
    error = urllib.error.HTTPError(url, 404, "Not Found", None, None)
    error.close()
    return error


PARSE_CASES = (
    (page(block()), ("83", "90")),
    (page(block('"0%"', '"0%"')), ("0", "0")),
    (page(block('"100%"', '"100%"')), ("100", "100")),
    (page(block("83", 90)), ("83", "90")),
    (page(block('" 83% "', '"90%"')), ("83", "90")),
    (page(block('"101%"', '"-1%"')), ("", "")),
    (page(block('"abc%"', '"8.5%"')), ("", "")),
    (page(block("true", "false")), ("", "")),
    (page(block("8.3", '"9%"')), ("", "9")),
    (page(block(None, None)), ("", "")),
    (page(block('"83%"', None)), ("83", "")),
    (page('{"criticsScore": "83%", "audienceScore": {"scorePercent": "90%"}}'), ("", "90")),
    (page('{"criticsScore": {"scorePercent": "83%"'), None),
    (page(block("0%", "0%")), None),
    (page("[1, 2]"), None),
    (page(""), None),
    ("<html>" + OPEN + block() + "<!-- the block never closes", None),
    ("<html>" + OPEN + block() + " ", None),
    ("<html><body>no block</body></html>", None),
    ("", None),
)


class Parse(unittest.TestCase):
    def test_the_scores_come_as_integers_without_the_percent_sign(self):
        for html, expected in PARSE_CASES:
            with self.subTest(expected=expected, html=html[:90]):
                self.assertEqual(rt.parse_scores(html), expected)

    def test_the_mean_rounds_half_up_and_an_empty_list_stays_empty(self):
        cases = (
            ([98, 95], "97"),
            ([96, 99], "98"),
            ([90, 91], "91"),
            ([1, 2], "2"),
            ([0], "0"),
            ([83], "83"),
            ([], ""),
        )
        for values, expected in cases:
            with self.subTest(values=values):
                self.assertEqual(rt.mean(values), expected)


class Urls(unittest.TestCase):
    def test_a_film_takes_the_movie_path_and_a_season_takes_2_digit_season(self):
        cases = (
            (("superman_2025", None), f"{BASE}/m/superman_2025"),
            (("severance", 2), f"{BASE}/tv/severance/s02"),
            (("x_men_97", 12), f"{BASE}/tv/x_men_97/s12"),
        )
        for arguments, expected in cases:
            with self.subTest(arguments=arguments):
                self.assertEqual(rt.page_url(*arguments), expected)

    def test_the_cache_file_is_named_by_the_sha256_of_the_url(self):
        found = rt.page_path(Path("cache"), f"{BASE}/m/superman_2025")
        self.assertEqual(found, Path("cache") / f"{DIGEST}.html")


ROWS = [
    row("Superman", rt_id="superman_2025"),
    row("Severance", "series", "2", "severance"),
    row("X-Men '97", "animated_series", "3,4", "x_men_97|s02,s03"),
    row("Andor", "series", "2", "andor"),
    row("Elio"),
    row("Tron: Ares", rt_id="tron_ares", status="out"),
    row("Mickey 17", rt_id="mickey_17"),
    row("Star Trek: Section 31", rt_id="star_trek_section_31"),
]
PAGES = (
    ("/m/superman_2025", page(block('"83%"', '"90%"'))),
    ("/tv/severance/s02", page(block('"94%"', '"74%"'))),
    ("/tv/x_men_97/s02", page(block('"98%"', '"85%"'))),
    ("/tv/x_men_97/s03", page(block('"96%"', '"81%"'))),
    ("/m/mickey_17", "<html><body>media</body></html>"),
    ("/m/star_trek_section_31", page(block('"83%"', None))),
)
SCORES = [
    ("83", "90", ""),
    ("94", "74", "2:94"),
    ("97", "83", "3:98,4:96"),
    ("", "", ""),
    ("", "", ""),
    ("", "", ""),
    ("", "", ""),
    ("83", "", ""),
]
ANDOR_URL = f"{BASE}/tv/andor/s02"
EXPECTED_PAGES_LINE = "[films] step name=pages rows=8 pages=7 fetched=6 cached=0 missing=1 empty=2 no_id=1"


def with_scores() -> list[dict[str, str]]:
    return [
        row_ | dict(zip(("rt_critics", "rt_audience", "rt_seasons"), score, strict=True))
        for row_, score in zip(ROWS, SCORES, strict=True)
    ]


class Page(unittest.TestCase):
    def test_a_cache_hit_makes_no_request_and_an_expired_file_is_fetched_again(self):
        self.assertEqual(config.CACHE_LIFETIME_SECONDS, LIFETIME)
        url = f"{BASE}/m/superman_2025"
        cases = (
            (LIFETIME - 1, config.SOURCE_CACHED, 0, "old page"),
            (LIFETIME, config.SOURCE_FETCHED, 1, page()),
            (None, config.SOURCE_FETCHED, 1, page()),
        )
        for age, source, calls, html in cases:
            with self.subTest(age=age):
                folder = cache_folder(self)
                if age is not None:
                    path = rt.page_path(folder, url)
                    path.write_bytes(b"old page")
                    stamp(path, age)
                replies = Replies((BASE, page(block('"83%"', '"90%"'))))
                loaded = rt.load_page(url, folder, replies, NOW)
                self.assertEqual((loaded.source, loaded.html, loaded.cause, loaded.cache_error), (source, html, "", ""))
                self.assertEqual(len(replies.urls), calls)

    def test_a_missing_page_reports_the_cause_and_stays_out_of_the_cache(self):
        folder = cache_folder(self)
        replies = Replies((BASE, not_found()))
        loaded = rt.load_page(f"{BASE}/tv/andor/s02", folder, replies, NOW)
        self.assertEqual(
            (loaded.source, loaded.html, loaded.cause),
            (config.SOURCE_MISSING, "", "HTTPError: HTTP Error 404: Not Found"),
        )
        self.assertEqual(list(folder.iterdir()), [])

    def test_a_cache_path_that_cannot_be_read_is_fetched_again(self):
        folder = cache_folder(self)
        url = f"{BASE}/m/superman_2025"
        rt.page_path(folder, url).mkdir()
        replies = Replies((BASE, page()))
        loaded = rt.load_page(url, folder, replies, NOW)
        self.assertEqual((loaded.source, loaded.html), (config.SOURCE_FETCHED, page()))

    def test_a_cached_page_with_a_byte_outside_utf8_scores_like_the_fetched_page(self):
        url = f"{BASE}/m/superman_2025"
        raw = page(block('"83%"', '"90%"')).encode(UTF8) + OUTSIDE_UTF8
        cached = cache_folder(self)
        path = rt.page_path(cached, url)
        path.write_bytes(raw)
        stamp(path)
        from_cache = rt.load_page(url, cached, Replies(), NOW)
        from_site = rt.load_page(url, cache_folder(self), lambda address: raw, NOW)
        self.assertEqual((from_cache.source, from_cache.cause, from_cache.cache_error), (config.SOURCE_CACHED, "", ""))
        self.assertEqual((from_cache.html, rt.parse_scores(from_cache.html)), (page() + REPLACEMENT, ("83", "90")))
        self.assertEqual(from_cache.html, from_site.html)

    def test_a_failed_cache_write_keeps_the_fetched_page_and_reports_the_cause(self):
        folder = cache_folder(self)
        replies = Replies((BASE, page()))
        with mock.patch.object(facts, "store", side_effect=OSError("disk full")):
            loaded = rt.load_page(f"{BASE}/m/superman_2025", folder, replies, NOW)
        self.assertEqual(
            (loaded.source, loaded.html, loaded.cache_error), (config.SOURCE_FETCHED, page(), "OSError: disk full")
        )


class Pages(unittest.TestCase):
    def test_4_workers_request_4_pages_at_the_same_time(self):
        self.assertEqual((config.RT_WORKERS, config.REQUEST_TIMEOUT_SECONDS), (4, 30))
        gate = threading.Barrier(4, timeout=20)
        urls = [f"https://example.org/{number}" for number in range(4)]

        def together(url: str) -> bytes:
            gate.wait()
            return b"<html>"

        loaded = rt.pages(urls, cache_folder(self), 4, together, NOW)
        self.assertEqual([found.html for found in loaded], ["<html>"] * 4)

    def test_the_same_url_is_requested_once_and_stays_in_input_order(self):
        urls = ["https://example.org/b", "https://example.org/a", "https://example.org/b"]
        replies = Replies(("example.org", "<html>"))
        loaded = rt.pages(urls, cache_folder(self), 2, replies, NOW)
        self.assertEqual([found.url for found in loaded], urls[:2])
        self.assertEqual(sorted(replies.urls), sorted(urls[:2]))

    def test_a_crash_in_a_worker_stops_the_step(self):
        with self.assertRaises(RuntimeError):
            rt.pages(
                ["https://example.org/a"], cache_folder(self), 2, Replies(("example.org", RuntimeError("boom"))), NOW
            )


class Score(unittest.TestCase):
    def score(
        self, folder: Path, replies: Replies, rows: list[dict[str, str]] = ROWS
    ) -> tuple[list[dict[str, str]], rt.Report, str, str]:
        out, errors = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(errors):
            scored, report = rt.score(rows, folder, 4, replies, NOW)
        return scored, report, out.getvalue(), errors.getvalue()

    def test_films_take_one_page_and_series_take_the_mean_of_their_seasons(self):
        folder = cache_folder(self)
        replies = Replies(("/tv/andor/", not_found()), *PAGES)
        scored, report, printed, errors = self.score(folder, replies)
        self.assertEqual(scored, with_scores())
        self.assertEqual(
            report,
            rt.Report(
                purged=0,
                pages=7,
                fetched=6,
                cached=0,
                missing=1,
                cache_errors=0,
                scored=4,
                empty=2,
                without_id=1,
                failed={3, 6},
            ),
        )
        self.assertEqual(
            printed,
            f"[films] step name=cache folder={folder.as_posix()} purged=0\n{EXPECTED_PAGES_LINE}\n",
        )
        self.assertEqual(
            errors,
            f"[films] fail name=pages url={ANDOR_URL} cause=HTTPError: HTTP Error 404: Not Found\n"
            f"[films] fail name=pages title=Andor season=2 cause={SEASON_CAUSE}\n",
        )
        self.assertEqual(
            sorted(replies.urls),
            sorted(
                [
                    f"{BASE}/m/superman_2025",
                    f"{BASE}/tv/severance/s02",
                    f"{BASE}/tv/x_men_97/s02",
                    f"{BASE}/tv/x_men_97/s03",
                    ANDOR_URL,
                    f"{BASE}/m/mickey_17",
                    f"{BASE}/m/star_trek_section_31",
                ]
            ),
        )

    def test_2_runs_on_the_same_input_make_the_successful_requests_only_on_the_first(self):
        folder = cache_folder(self)
        first = Replies(("/tv/andor/", not_found()), *PAGES)
        scored, _, _, _ = self.score(folder, first)
        for path in folder.iterdir():
            stamp(path)
        second = Replies(("/tv/andor/", not_found()), *PAGES)
        again, report, printed, _ = self.score(folder, second)
        self.assertEqual(again, scored)
        self.assertEqual(second.urls, [ANDOR_URL])
        self.assertEqual((report.fetched, report.cached, report.missing), (0, 6, 1))
        self.assertIn("[films] step name=pages rows=8 pages=7 fetched=0 cached=6 missing=1 empty=2 no_id=1\n", printed)

    def test_a_failed_cache_write_is_reported_and_the_scores_stay(self):
        folder = cache_folder(self)
        replies = Replies((BASE, page(block('"83%"', '"90%"'))))
        with mock.patch.object(facts, "store", side_effect=OSError("disk full")):
            _, report, _, errors = self.score(folder, replies)
        self.assertEqual(report.cache_errors, 7)
        self.assertEqual(errors.count("cause=OSError: disk full\n"), 7)

    def test_a_season_page_without_a_score_keeps_the_score_cells_empty_and_names_the_season(self):
        beta = row("Beta", "series", "1,2", "beta|s01,s02")
        url = f"{BASE}/tv/beta/s02"
        cases = (
            ("no block", "<html><body>media</body></html>", "fetched=2 cached=0 missing=0", ""),
            (
                "not found",
                not_found(),
                "fetched=1 cached=0 missing=1",
                f"[films] fail name=pages url={url} cause=HTTPError: HTTP Error 404: Not Found\n",
            ),
        )
        for name, answer, counts, page_line in cases:
            with self.subTest(name=name):
                folder = cache_folder(self)
                replies = Replies(("/tv/beta/s01", page(block('"100%"', '"80%"'))), ("/tv/beta/s02", answer))
                scored, report, printed, errors = self.score(folder, replies, [beta])
                self.assertEqual(scored, [beta | {"rt_critics": "", "rt_audience": "", "rt_seasons": "1:100"}])
                self.assertEqual((report.scored, report.empty, report.failed), (0, 1, {0}))
                self.assertIn(f"[films] step name=pages rows=1 pages=2 {counts} empty=1 no_id=0\n", printed)
                self.assertEqual(
                    errors, page_line + f"[films] fail name=pages title=Beta season=2 cause={SEASON_CAUSE}\n"
                )


def run_main(*args: str) -> tuple[int, str, str]:
    out, errors = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(errors):
        code = rt.main(list(args))
    return code, out.getvalue(), errors.getvalue()


class Main(unittest.TestCase):
    def test_main_reads_the_ratings_and_writes_the_rt_tsv(self):
        temp = tempfile.TemporaryDirectory(prefix=TEMP_PREFIX)
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        cells = (SUPERMAN_CELLS, ELIO_CELLS)
        self.assertEqual([len(found) for found in cells], [22, 22])
        source = root / "imdb.tsv"
        source.write_bytes((IMDB_HEADER + "".join(TAB.join(found) + NEWLINE for found in cells)).encode(UTF8))
        out = root / "nested" / "rt.tsv"
        cache = root / "cache"
        replies = Replies(("/m/superman_2025", page(block('"83%"', '"90%"'))))
        with mock.patch.object(facts, "fetch", replies):
            code, printed, errors = run_main(
                "--ratings", str(source), "--out", str(out), "--cache", str(cache), "--workers", "1"
            )
        self.assertEqual(code, EXIT_OK, errors)
        expected = [
            TAB.join(SUPERMAN_CELLS + ("83", "90", "")) + NEWLINE,
            TAB.join(ELIO_CELLS + ("", "", "")) + NEWLINE,
        ]
        self.assertEqual(out.read_bytes(), (RATINGS_HEADER + "".join(expected)).encode(UTF8))
        self.assertEqual(
            printed,
            f"[films] entry name=films.rt argv=--ratings {source} --out {out} --cache {cache} --workers 1\n"
            f"[films] step name=cache folder={cache.as_posix()} purged=0\n"
            "[films] step name=pages rows=2 pages=1 fetched=1 cached=0 missing=0 empty=0 no_id=1\n"
            f"[films] step name=write file={out.as_posix()} rows=2\n"
            f"[films] exit name=films.rt ok rows=2 scored=1 empty=0 file={out.as_posix()}\n",
        )
        self.assertEqual(errors, "")

    def test_a_worker_count_below_1_is_a_usage_error(self):
        source = Path(tempfile.gettempdir()) / "none" / "imdb.tsv"
        for text in ("0", "-2", "two"):
            with self.subTest(text=text):
                errors = io.StringIO()
                with contextlib.redirect_stderr(errors), self.assertRaises(SystemExit) as caught:
                    rt.main(["--ratings", str(source), "--workers", text])
                self.assertEqual(caught.exception.code, EXIT_USAGE)
                self.assertIn("the worker count must be 1 or more", errors.getvalue())

    def test_a_missing_ratings_file_exits_1_with_the_cause(self):
        source = Path(tempfile.gettempdir()) / "none" / "imdb.tsv"
        code, printed, errors = run_main("--ratings", str(source))
        self.assertEqual(code, EXIT_FAIL)
        self.assertEqual(printed.count("\n"), 1)
        self.assertIn(
            f"[films] fail name=films.rt file={source.as_posix()} cause=the file or folder cannot be read: ", errors
        )
        self.assertIn("[films] exit name=films.rt fail code=1\n", errors)


if __name__ == "__main__":
    unittest.main()
