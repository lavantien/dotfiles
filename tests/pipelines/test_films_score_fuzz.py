import csv
import math
import random
import string
import unittest
from collections.abc import Iterator
from pathlib import Path
from tempfile import TemporaryDirectory

from pipelines.config import films as films_settings
from pipelines.config import score as settings
from pipelines.films import score
from tests.pipelines.test_films_score import film

SEED = 20270101
DRAWS = 10000
ROWS = 500
RATING_MIN, RATING_MAX = 1.0, 10.0
TOMATO_MIN, TOMATO_MAX = 0.0, 100.0
ALPHA = 0.25
STANDARD_HOURS = 2.0
NO_PENALTY = 0.0
THRESHOLD = 6.35
FEW_VOTES = 10000
PLACES = 9
SANITY = (
    ("8.4", "92", "8.23", "pass"),
    ("7.5", "80", "7.09", "pass"),
    ("7.8", "45", "6.39", "pass"),
    ("6.4", "95", "6.32", "fail"),
    ("5.0", "25", "3.54", "fail"),
)
BOUNDARY = (("7.1", "63.9", 6.347951, "fail"), ("7.1", "64", 6.350433, "pass"))
VERDICTS = frozenset({"pass", "low_votes", "fail", "unscored", "out"})
MALFORMED_CELLS = ("abc", "7,5", "-1", "101", " 83", "1e400", "NaN", "inf", "1.2.3", "\t", "%", "9" * 400)
NUMERIC_COLUMNS = ("imdb_rating", "imdb_votes", "rt_critics", "rt_audience", "minutes")
SERIES_GROUPS = ("series", "animated_series")
FILM_GROUPS = ("film", "animated_film", "anime_film")
JUNK_CHARACTERS = string.ascii_letters + string.digits + ' .,+-eE%_"\\/|:*_\x00'
UNICODE_FIRST, UNICODE_LAST = 0x20, 0x9FFF
LINE_ENDS = ("\n", "\r\n", "\r")
REFUSED = ("\t", "\n", "\r")
MAXIMUM_CELLS = 28
BYTE_ORDER_MARK = "\ufeff"


def expected_score(rating: float, critics: float) -> float:
    return rating * math.sqrt(math.sqrt(critics / TOMATO_MAX))


def sample(rng: random.Random) -> tuple[float, float]:
    rating = round(rng.uniform(RATING_MIN, RATING_MAX), 2)
    critics = rng.choice((TOMATO_MIN, TOMATO_MAX, round(rng.uniform(TOMATO_MIN, TOMATO_MAX), 1)))
    return rating, critics


def options(rng: random.Random) -> dict[str, float | int]:
    return {
        "alpha": rng.choice((0.0, 1.0, rng.uniform(0.0, 1.0))),
        "audience_weight": rng.choice((0.0, 1.0, rng.uniform(0.0, 1.0))),
        "runtime_exponent": rng.choice((0.0, rng.uniform(0.0, 1.0), 2.0)),
        "min_score": rng.uniform(0.0, 10.0),
        "min_votes": rng.choice((0, 100, 10000, 1000000)),
    }


def valid_row(rng: random.Random) -> dict[str, str]:
    series = rng.random() < 0.5
    return {
        "title": f"Title {rng.randint(1, 999)}",
        "season": "2" if series else "",
        "group": rng.choice(SERIES_GROUPS if series else FILM_GROUPS),
        "released": f"20{rng.randint(25, 26)}-0{rng.randint(1, 9)}-1{rng.randint(0, 9)}",
        "status": "ok",
        "minutes": "" if series else str(rng.randint(40, 200)),
        "imdb_rating": f"{rng.uniform(RATING_MIN, RATING_MAX):.1f}",
        "imdb_votes": str(rng.randint(0, 900000)),
        "rt_critics": str(rng.randint(0, 100)),
        "rt_audience": str(rng.randint(0, 100)),
    }


def malformed(rng: random.Random) -> str:
    kind = rng.random()
    if kind < 0.5:
        return rng.choice(MALFORMED_CELLS)
    if kind < 0.75:
        return "".join(rng.choice(JUNK_CHARACTERS) for _ in range(rng.randint(0, 16)))
    return "".join(chr(rng.randint(UNICODE_FIRST, UNICODE_LAST)) for _ in range(rng.randint(0, 8)))


def junk(rng: random.Random, *extra: str) -> str:
    pieces = (
        '"',
        '""',
        "a",
        "ok",
        "out",
        "film",
        "12",
        "-3",
        "7.5",
        "%",
        " ",
        "é",
        "中",
        "\x00",
        ",",
        "\\",
        "|",
        "*",
        "_",
        *extra,
    )
    return "".join(rng.choice(pieces) for _ in range(rng.randint(0, 6)))


def drawn(rng: random.Random) -> Iterator[tuple[float, float]]:
    for _ in range(DRAWS):
        yield sample(rng)


class FormulaFuzz(unittest.TestCase):
    def test_the_sanity_table_of_the_requirement_holds_through_rate(self):
        for rating, critics, cell, verdict in SANITY:
            with self.subTest(rating=rating, critics=critics):
                result = score.rate(film(imdb_rating=rating, rt_critics=critics))
                self.assertEqual((result.cells["torrent_score"], result.cells["verdict"]), (cell, verdict))

    def test_the_score_is_the_rating_times_the_4th_root_of_the_critics_share(self):
        for rating, critics in drawn(random.Random(SEED)):
            actual = score.torrent_score(rating, critics, STANDARD_HOURS, ALPHA, NO_PENALTY)
            self.assertAlmostEqual(actual, expected_score(rating, critics), places=PLACES)

    def test_a_full_critics_score_makes_the_score_cell_the_rating_cell(self):
        rng = random.Random(SEED)
        for _ in range(DRAWS):
            rating = f"{rng.uniform(RATING_MIN, RATING_MAX):.2f}"
            result = score.rate(film(imdb_rating=rating, rt_critics="100"))
            self.assertEqual(result.cells["torrent_score"], rating)

    def test_the_score_never_exceeds_the_rating(self):
        for rating, critics in drawn(random.Random(SEED)):
            self.assertLessEqual(score.torrent_score(rating, critics, STANDARD_HOURS, ALPHA, NO_PENALTY), rating)

    def test_the_score_never_falls_when_the_rating_or_the_critics_score_rises(self):
        rng = random.Random(SEED)
        for rating, critics in drawn(rng):
            low = score.torrent_score(rating, critics, STANDARD_HOURS, ALPHA, NO_PENALTY)
            higher_rating = score.torrent_score(
                rng.uniform(rating, RATING_MAX), critics, STANDARD_HOURS, ALPHA, NO_PENALTY
            )
            higher_critics = score.torrent_score(
                rating, rng.uniform(critics, TOMATO_MAX), STANDARD_HOURS, ALPHA, NO_PENALTY
            )
            self.assertLessEqual(low, higher_rating)
            self.assertLessEqual(low, higher_critics)

    def test_a_score_below_6_35_fails_and_a_score_at_or_above_it_passes(self):
        for rating, critics, value, verdict in BOUNDARY:
            with self.subTest(critics=critics):
                result = score.rate(film(imdb_rating=rating, rt_critics=critics))
                self.assertAlmostEqual(result.score, value, places=6)
                self.assertEqual((result.cells["torrent_score"], result.cells["verdict"]), ("6.35", verdict))

    def test_9999_votes_give_low_votes_and_10000_votes_give_pass(self):
        for votes, verdict in (("9999", "low_votes"), ("10000", "pass")):
            with self.subTest(votes=votes):
                result = score.rate(film(imdb_votes=votes))
                self.assertEqual((result.cells["torrent_score"], result.cells["verdict"]), ("8.23", verdict))


class RateFuzz(unittest.TestCase):
    def test_the_verdict_follows_the_formula_and_the_2_thresholds(self):
        rng = random.Random(SEED)
        for _ in range(DRAWS):
            row = valid_row(rng)
            expected = expected_score(float(row["imdb_rating"]), int(row["rt_critics"]))
            verdict = "fail" if expected < THRESHOLD else "low_votes" if int(row["imdb_votes"]) < FEW_VOTES else "pass"
            result = score.rate(row)
            self.assertAlmostEqual(result.score, expected, places=PLACES)
            self.assertEqual(result.cells["verdict"], verdict, row)

    def test_a_malformed_cell_never_raises_and_gives_a_verdict(self):
        rng = random.Random(SEED)
        for _ in range(DRAWS):
            row = valid_row(rng)
            row[rng.choice(NUMERIC_COLUMNS)] = malformed(rng)
            result = score.rate(row, **options(rng))
            verdict = result.cells["verdict"]
            self.assertIn(verdict, VERDICTS)
            self.assertEqual(result.cells["torrent_score"] == "", verdict in ("unscored", "out"))
            self.assertEqual(bool(result.cells["reason"]), verdict == "unscored")

    def test_any_line_of_a_tsv_can_be_read_scored_and_written(self):
        rng = random.Random(SEED)
        lines = ["\t".join(films_settings.OUTPUT_HEADER)]
        lines += ["\t".join(junk(rng, "\t") for _ in range(rng.randint(0, MAXIMUM_CELLS))) for _ in range(DRAWS)]
        text = "".join(line + rng.choice(LINE_ENDS) for line in lines)
        with TemporaryDirectory() as folder:
            source = Path(folder) / "ratings.tsv"
            source.write_text(text, encoding="utf-8", newline="")
            columns, rows = score.read_tsv(source)
            rated = score.sort_rows([score.rate(row, **options(rng)) for row in rows])
            target = Path(folder) / "scores.tsv"
            score.write_tsv(target, [*columns, *settings.SCORE_COLUMNS], (item.cells for item in rated))
            again = score.read_tsv(target)[1]
        self.assertEqual(len(again), len(rows))
        for item in rated:
            self.assertIn(item.cells["verdict"], VERDICTS)

    def test_write_and_read_keep_every_cell_that_holds_no_tab_and_no_line_break(self):
        rng = random.Random(SEED)
        rows = [{column: junk(rng) for column in films_settings.OUTPUT_HEADER} for _ in range(ROWS)]
        with TemporaryDirectory() as folder:
            target = Path(folder) / "scores.tsv"
            score.write_tsv(target, films_settings.OUTPUT_HEADER, rows)
            again = score.read_tsv(target)[1]
        self.assertEqual(again, rows)

    def test_a_cell_with_a_tab_or_a_line_break_stops_the_writer(self):
        rng = random.Random(SEED)
        with TemporaryDirectory() as folder:
            for _ in range(ROWS):
                text = junk(rng) + rng.choice(REFUSED) + junk(rng)
                with self.subTest(text=text), self.assertRaises(csv.Error):
                    score.write_tsv(Path(folder) / "scores.tsv", films_settings.OUTPUT_HEADER, ({"title": text},))

    def test_a_byte_order_mark_before_the_header_is_ignored(self):
        row = dict.fromkeys(films_settings.OUTPUT_HEADER, "")
        row.update(title="Masterpiece", group="film", released="2025-06-13", status="ok")
        row.update(minutes="120", imdb_rating="8.4", imdb_votes="250000", rt_critics="92", rt_audience="88")
        header = BYTE_ORDER_MARK + films_settings.TAB.join(films_settings.OUTPUT_HEADER)
        text = f"{header}\n{films_settings.TAB.join(row[column] for column in films_settings.OUTPUT_HEADER)}\n"
        with TemporaryDirectory() as folder:
            source = Path(folder) / "ratings.tsv"
            source.write_text(text, encoding="utf-8", newline="")
            columns, rows = score.read_tsv(source)
            result = score.rate(rows[0])
        self.assertEqual(columns, list(films_settings.OUTPUT_HEADER))
        self.assertEqual((result.cells["verdict"], result.cells["torrent_score"]), ("pass", "8.23"))


if __name__ == "__main__":
    unittest.main()
