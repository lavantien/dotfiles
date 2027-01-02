import contextlib
import gzip
import io
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from pipelines.config import EXIT_FAIL, EXIT_OK
from pipelines.config import films as config
from pipelines.films import facts, imdb

TEMP_PREFIX = "dotfiles-films-imdb-"
TAB = "\t"
NEWLINE = "\n"
UTF8 = "utf-8"
NOW = 1_800_000_000.0
LIFETIME = 12 * 60 * 60
DATASET_URL = "https://datasets.imdbws.com/title.ratings.tsv.gz"
DATASET = "tconst\taverageRating\tnumVotes\ntt0000001\t5.7\t2251\ntt11280740\t8.3\t140000\ntt5950044\t7.1\t210000\n"
DATASET_BYTES = gzip.compress(DATASET.encode(UTF8), mtime=0)
TRUNCATED_BYTES = DATASET_BYTES[:30]
OTHER_HEADER_BYTES = gzip.compress(b"tconst\trating\tvotes\ntt5950044\t7.1\t1\n", mtime=0)
BIG_DATASET = "tconst\taverageRating\tnumVotes\n" + "".join(
    f"tt{number:07d}\t{number % 90 / 10 + 1:.1f}\t{number * 37}\n" for number in range(1, 4000)
)
BIG_BYTES = gzip.compress(BIG_DATASET.encode(UTF8), mtime=0)
CORRUPT_BYTES = BIG_BYTES[:40] + bytes([BIG_BYTES[40] ^ 0xFF]) + BIG_BYTES[41:]
NOT_GZIP = "BadGzipFile: Not a gzipped file (b'no')"
TRUNCATED = "EOFError: Compressed file ended before the end-of-stream marker was reached"
OTHER_HEADER_MESSAGE = "the dataset header holds tconst\trating\tvotes and needs tconst\taverageRating\tnumVotes"
OTHER_HEADER = f"ValueError: {OTHER_HEADER_MESSAGE}"
DAMAGED_AGAIN = (
    ("not_a_gzip_file", b"not a gzip file", NOT_GZIP),
    ("truncated", TRUNCATED_BYTES, TRUNCATED),
    ("corrupt_body", CORRUPT_BYTES, None),
)
FACTS_HEADER = (
    "title\tseason\tgroup\treleased\toutlet\ttag\twiki\timdb\trt\tsource\tstatus\tnote"
    "\tqid\twiki_match\twiki_dates\tcountries\tlanguages\tminutes\tcost\tcompanies\n"
)
IMDB_HEADER = FACTS_HEADER.rstrip(NEWLINE) + "\timdb_rating\timdb_votes\n"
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
)
TRON_CELLS = (
    "Tron: Ares",
    "",
    "film",
    "2026-12-31",
    "Disney",
    "Sci-Fi",
    "Tron: Ares",
    "tt11280740",
    "",
    "",
    "out",
    "delayed",
    "",
    "",
    "",
    "",
    "",
    "",
    "",
    "",
)
MICKEY_CELLS = (
    "Mickey 17",
    "",
    "film",
    "2025-03-07",
    "Warner Bros.",
    "Sci-Fi",
    "Mickey 17 (film)",
    "",
    "",
    "",
    "ok",
    "",
    "Q1",
    "",
    "",
    "",
    "",
    "",
    "",
    "",
)
FACTS_CELLS = (SUPERMAN_CELLS, TRON_CELLS, MICKEY_CELLS)
FACTS_ROWS = "".join(TAB.join(cells) + NEWLINE for cells in FACTS_CELLS)
IMDB_ROWS = "".join(
    TAB.join(cells + rating) + NEWLINE
    for cells, rating in zip(FACTS_CELLS, (("7.1", "210000"), ("", ""), ("", "")), strict=True)
)


def row(title: str, imdb_id: str = "", status: str = "ok") -> dict[str, str]:
    return {"title": title, "imdb": imdb_id, "status": status}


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
                return response
        raise AssertionError(f"no canned answer for {url}")


def cache_folder(case: unittest.TestCase, content: bytes | None = None, age: float = 0) -> Path:
    temp = tempfile.TemporaryDirectory(prefix=TEMP_PREFIX)
    case.addCleanup(temp.cleanup)
    folder = Path(temp.name) / "cache"
    folder.mkdir()
    if content is not None:
        path = folder / "title.ratings.tsv.gz"
        path.write_bytes(content)
        stamp = NOW - age
        os.utime(path, (stamp, stamp))
    return folder


def dataset_path(folder: Path) -> Path:
    return folder / "title.ratings.tsv.gz"


class Dataset(unittest.TestCase):
    def test_a_fresh_file_is_reused_and_a_missing_or_expired_one_is_downloaded(self):
        self.assertEqual(config.CACHE_LIFETIME_SECONDS, LIFETIME)
        cases = (
            (DATASET_BYTES, LIFETIME - 1, False),
            (DATASET_BYTES, LIFETIME, True),
            (None, 0, True),
        )
        for content, age, download in cases:
            with self.subTest(age=age, download=download):
                folder = cache_folder(self, content, age)
                replies = Replies(("title.ratings.tsv.gz", DATASET_BYTES))
                path, downloaded = imdb.dataset(folder, replies, NOW)
                self.assertEqual((path, downloaded), (dataset_path(folder), download))
                self.assertEqual(len(replies.urls), 1 if download else 0)
                self.assertEqual(path.read_bytes(), DATASET_BYTES)

    def test_the_default_cache_folder_sits_in_the_os_temp_folder(self):
        temp = Path(tempfile.gettempdir()).resolve()
        self.assertEqual(config.DEFAULT_CACHE.relative_to(temp), Path("pipelines-cache/films"))
        self.assertEqual(config.IMDB_DATASET_URL, DATASET_URL)


class Ratings(unittest.TestCase):
    def test_only_the_wanted_ids_come_back_as_text(self):
        folder = cache_folder(self, DATASET_BYTES)
        self.assertEqual(
            imdb.read_ratings(dataset_path(folder), {"tt5950044", "tt9999999"}),
            {"tt5950044": ("7.1", "210000")},
        )
        self.assertEqual(imdb.read_ratings(dataset_path(folder), set()), {})

    def test_another_header_fails_and_names_the_found_header(self):
        folder = cache_folder(self, gzip.compress(b"tconst\trating\tvotes\ntt5950044\t7.1\t1\n", mtime=0))
        with self.assertRaises(ValueError) as caught:
            imdb.read_ratings(dataset_path(folder), {"tt5950044"})
        self.assertEqual(
            str(caught.exception),
            "the dataset header holds tconst\trating\tvotes and needs tconst\taverageRating\tnumVotes",
        )


ROWS = [
    row("Superman", "tt5950044"),
    row("No Such Film", "tt9999999"),
    row("Mickey 17"),
    row("Tron: Ares", "tt11280740", "out"),
    row("Elio", status="out"),
]
BLANK = {"imdb_rating": "", "imdb_votes": ""}
EXPECTED = [
    ROWS[0] | {"imdb_rating": "7.1", "imdb_votes": "210000"},
    ROWS[1] | BLANK,
    ROWS[2] | BLANK,
    ROWS[3] | BLANK,
    ROWS[4] | BLANK,
]


class Rate(unittest.TestCase):
    def rate(self, folder: Path, replies: Replies) -> tuple[list[dict[str, str]], imdb.Report, str, str]:
        out, errors = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(errors):
            rated, report = imdb.rate(ROWS, folder, replies, NOW)
        return rated, report, out.getvalue(), errors.getvalue()

    def test_every_ok_row_with_a_known_id_takes_its_rating_and_the_others_stay_empty(self):
        folder = cache_folder(self)
        replies = Replies(("title.ratings.tsv.gz", DATASET_BYTES))
        rated, report, printed, errors = self.rate(folder, replies)
        self.assertEqual(rated, EXPECTED)
        self.assertEqual(report, imdb.Report(purged=0, downloaded=True, rated=1, unknown=1, without_id=1))
        self.assertEqual(replies.urls, [DATASET_URL])
        self.assertEqual(
            printed,
            f"[films] step name=cache folder={folder.as_posix()} purged=0\n"
            f"[films] step name=dataset file={dataset_path(folder).as_posix()} downloaded bytes={len(DATASET_BYTES)}\n"
            "[films] step name=ratings rows=5 rated=1 unknown=1 no_id=1\n",
        )
        self.assertEqual(errors, "")

    def test_a_second_run_reads_the_cache_and_makes_no_request(self):
        folder = cache_folder(self)
        first = Replies(("title.ratings.tsv.gz", DATASET_BYTES))
        self.rate(folder, first)
        os.utime(dataset_path(folder), (NOW, NOW))
        second = Replies(("title.ratings.tsv.gz", DATASET_BYTES))
        rated, report, printed, _ = self.rate(folder, second)
        self.assertEqual(rated, EXPECTED)
        self.assertEqual((second.urls, report.downloaded, report.purged), ([], False, 0))
        self.assertIn(
            f"step name=dataset file={dataset_path(folder).as_posix()} cached bytes={len(DATASET_BYTES)}\n", printed
        )

    def test_an_expired_dataset_is_purged_and_downloaded_again(self):
        folder = cache_folder(self, DATASET_BYTES, LIFETIME)
        replies = Replies(("title.ratings.tsv.gz", DATASET_BYTES))
        rated, report, printed, _ = self.rate(folder, replies)
        self.assertEqual(rated, EXPECTED)
        self.assertEqual((report.purged, report.downloaded, len(replies.urls)), (1, True, 1))
        self.assertIn(f"step name=cache folder={folder.as_posix()} purged=1\n", printed)

    def test_a_damaged_cached_dataset_is_deleted_and_downloaded_again(self):
        cases = (
            ("not_a_gzip_file", b"not a gzip file", NOT_GZIP),
            ("truncated", TRUNCATED_BYTES, TRUNCATED),
            ("other_header", OTHER_HEADER_BYTES, OTHER_HEADER),
        )
        for name, content, error in cases:
            with self.subTest(name=name):
                folder = cache_folder(self, content)
                path = dataset_path(folder).as_posix()
                replies = Replies(("title.ratings.tsv.gz", DATASET_BYTES))
                rated, report, printed, errors = self.rate(folder, replies)
                self.assertEqual(rated, EXPECTED)
                self.assertEqual((report.downloaded, replies.urls), (True, [DATASET_URL]))
                self.assertEqual(dataset_path(folder).read_bytes(), DATASET_BYTES)
                self.assertEqual(
                    printed,
                    f"[films] step name=cache folder={folder.as_posix()} purged=0\n"
                    f"[films] step name=dataset file={path} cached bytes={len(content)}\n"
                    f"[films] step name=retry file={path} error={error}\n"
                    f"[films] step name=dataset file={path} downloaded bytes={len(DATASET_BYTES)}\n"
                    "[films] step name=ratings rows=5 rated=1 unknown=1 no_id=1\n",
                )
                self.assertEqual(errors, "")

    def test_a_corrupt_cached_dataset_is_deleted_and_downloaded_again(self):
        folder = cache_folder(self, CORRUPT_BYTES)
        replies = Replies(("title.ratings.tsv.gz", DATASET_BYTES))
        rated, report, printed, _ = self.rate(folder, replies)
        self.assertEqual(rated, EXPECTED)
        self.assertEqual((report.downloaded, replies.urls), (True, [DATASET_URL]))
        self.assertEqual(dataset_path(folder).read_bytes(), DATASET_BYTES)
        self.assertIn(f"step name=retry file={dataset_path(folder).as_posix()} error=", printed)

    def test_a_dataset_that_is_damaged_again_after_the_second_download_stops_with_the_damaged_cause(self):
        for name, content, error in DAMAGED_AGAIN:
            with self.subTest(name=name):
                folder = cache_folder(self, content)
                replies = Replies(("title.ratings.tsv.gz", content))
                with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(ValueError) as raised:
                    imdb.rate(ROWS, folder, replies, NOW)
                expected = f"the cached dataset is damaged file={dataset_path(folder).as_posix()} error="
                self.assertTrue(str(raised.exception).startswith(expected), str(raised.exception))
                if error is not None:
                    self.assertEqual(str(raised.exception), expected + error)
                self.assertEqual(replies.urls, [DATASET_URL])

    def test_a_damaged_cached_dataset_is_deleted_before_the_second_download(self):
        folder = cache_folder(self, TRUNCATED_BYTES)
        replies = Replies(("title.ratings.tsv.gz", urllib.error.URLError("down")))
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(urllib.error.URLError):
            imdb.rate(ROWS, folder, replies, NOW)
        self.assertEqual(replies.urls, [DATASET_URL])
        self.assertFalse(dataset_path(folder).exists())

    def test_a_second_dataset_with_another_header_stops_with_the_header_cause(self):
        folder = cache_folder(self, OTHER_HEADER_BYTES)
        replies = Replies(("title.ratings.tsv.gz", OTHER_HEADER_BYTES))
        with (
            contextlib.redirect_stdout(io.StringIO()),
            self.assertRaisesRegex(ValueError, f"^{OTHER_HEADER_MESSAGE}$"),
        ):
            imdb.rate(ROWS, folder, replies, NOW)
        self.assertEqual(replies.urls, [DATASET_URL])


def run_main(*args: str) -> tuple[int, str, str]:
    out, errors = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(errors):
        code = imdb.main(list(args))
    return code, out.getvalue(), errors.getvalue()


class Main(unittest.TestCase):
    def inputs(self) -> tuple[Path, Path, Path]:
        temp = tempfile.TemporaryDirectory(prefix=TEMP_PREFIX)
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        (root / "facts.tsv").write_bytes((FACTS_HEADER + FACTS_ROWS).encode(UTF8))
        return root / "facts.tsv", root / "nested" / "imdb.tsv", root / "cache"

    def test_main_reads_the_facts_and_writes_the_imdb_tsv(self):
        source, out, cache = self.inputs()
        replies = Replies(("title.ratings.tsv.gz", DATASET_BYTES))
        with mock.patch.object(facts, "fetch", replies):
            code, printed, errors = run_main("--facts", str(source), "--out", str(out), "--cache", str(cache))
        self.assertEqual(code, EXIT_OK, errors)
        self.assertEqual([len(cells) for cells in FACTS_CELLS], [20, 20, 20])
        self.assertEqual(out.read_bytes(), (IMDB_HEADER + IMDB_ROWS).encode(UTF8))
        self.assertEqual(
            printed,
            f"[films] entry name=films.imdb argv=--facts {source} --out {out} --cache {cache}\n"
            f"[films] step name=cache folder={cache.as_posix()} purged=0\n"
            f"[films] step name=dataset file={dataset_path(cache).as_posix()} downloaded bytes={len(DATASET_BYTES)}\n"
            "[films] step name=ratings rows=3 rated=1 unknown=0 no_id=1\n"
            f"[films] step name=write file={out.as_posix()} rows=3\n"
            f"[films] exit name=films.imdb ok rows=3 rated=1 unknown=0 file={out.as_posix()}\n",
        )
        self.assertEqual(errors, "")

    def test_main_downloads_again_over_a_damaged_cached_dataset(self):
        source, out, cache = self.inputs()
        cache.mkdir()
        dataset_path(cache).write_bytes(TRUNCATED_BYTES)
        replies = Replies(("title.ratings.tsv.gz", DATASET_BYTES))
        with mock.patch.object(facts, "fetch", replies):
            code, printed, errors = run_main("--facts", str(source), "--out", str(out), "--cache", str(cache))
        path = dataset_path(cache).as_posix()
        self.assertEqual(code, EXIT_OK, errors)
        self.assertEqual(out.read_bytes(), (IMDB_HEADER + IMDB_ROWS).encode(UTF8))
        self.assertEqual(replies.urls, [DATASET_URL])
        self.assertEqual(
            printed,
            f"[films] entry name=films.imdb argv=--facts {source} --out {out} --cache {cache}\n"
            f"[films] step name=cache folder={cache.as_posix()} purged=0\n"
            f"[films] step name=dataset file={path} cached bytes=30\n"
            f"[films] step name=retry file={path} error={TRUNCATED}\n"
            f"[films] step name=dataset file={path} downloaded bytes={len(DATASET_BYTES)}\n"
            "[films] step name=ratings rows=3 rated=1 unknown=0 no_id=1\n"
            f"[films] step name=write file={out.as_posix()} rows=3\n"
            f"[films] exit name=films.imdb ok rows=3 rated=1 unknown=0 file={out.as_posix()}\n",
        )
        self.assertEqual(errors, "")

    def test_a_failed_download_exits_1_with_the_cause(self):
        source, out, cache = self.inputs()
        down = urllib.error.URLError("down")
        with mock.patch.object(facts, "fetch", Replies(("title.ratings.tsv.gz", down))):
            code, _, errors = run_main("--facts", str(source), "--out", str(out), "--cache", str(cache))
        self.assertEqual(code, EXIT_FAIL)
        self.assertIn("[films] fail name=films.imdb URLError: <urlopen error down>\n", errors)
        self.assertIn("[films] exit name=films.imdb fail code=1\n", errors)
        self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
