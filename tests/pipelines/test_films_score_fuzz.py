import math
import random
import string
import unittest
from collections.abc import Iterator
from pathlib import Path
from tempfile import TemporaryDirectory

from pipelines.config import score as settings
from pipelines.films import score

SEED = 20270101
DRAWS = 10000
ROWS = 500
RATING_MIN, RATING_MAX = 1.0, 10.0
TOMATO_MIN, TOMATO_MAX = 0.0, 100.0
EXPONENT_MIN, EXPONENT_MAX = 0.0, 1.0
TINY_EXPONENT = 1e-9
STANDARD_HOURS = 2.0
LONG_MIN, LONG_MAX = 2.0, 8.0
SHORT_MIN, SHORT_MAX = 0.01, 2.0
CELL_COLUMNS = 25
PLACES = 9
VERDICTS = frozenset({"pass", "low_votes", "fail", "unscored", "out"})
MALFORMED_CELLS = ("abc", "7,5", "-1", "101", " 83", "1e400", "NaN", "inf", "1.2.3", "\t", "%", "9" * 400)
NUMERIC_COLUMNS = ("imdb_rating", "imdb_votes", "rt_critics", "rt_audience", "minutes")
SERIES_GROUPS = ("series", "animated_series")
FILM_GROUPS = ("film", "animated_film", "anime_film")
JUNK_CHARACTERS = string.ascii_letters + string.digits + " .,+-eE\t%_'\"\\/|:\n\x00"
UNICODE_FIRST, UNICODE_LAST = 0x20, 0x9FFF
PIECES = (
    '"',
    '""',
    "a",
    "ok",
    "out",
    "film",
    "series",
    "12",
    "-3",
    "7.5",
    "%",
    "\n",
    "\r",
    " ",
    "é",
    "中",
    "\x00",
    "\t",
    ",",
)
LINE_ENDS = ("\n", "\r\n", "\r")
MAXIMUM_CELLS = 28
BYTE_ORDER_MARK = "\ufeff"


def sample(rng: random.Random) -> tuple[float, float, float, float, float]:
    rating = rng.uniform(RATING_MIN, RATING_MAX)
    rotten = rng.choice((TOMATO_MIN, TOMATO_MAX, rng.uniform(TOMATO_MIN, TOMATO_MAX)))
    hours = rng.choice((STANDARD_HOURS, rng.uniform(LONG_MIN, LONG_MAX)))
    alpha = rng.choice((EXPONENT_MIN, EXPONENT_MAX, rng.uniform(EXPONENT_MIN, EXPONENT_MAX)))
    beta = rng.choice((EXPONENT_MIN, rng.uniform(EXPONENT_MIN, EXPONENT_MAX)))
    return rating, rotten, hours, alpha, beta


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


def junk_cell(rng: random.Random) -> str:
    return "".join(rng.choice(PIECES) for _ in range(rng.randint(0, 4)))


def drawn(rng: random.Random) -> Iterator[tuple[float, float, float, float, float]]:
    for _ in range(DRAWS):
        yield sample(rng)


class ScoreFuzz(unittest.TestCase):
    def test_score_is_finite_and_stays_between_0_and_the_rating(self):
        for rating, rotten, hours, alpha, beta in drawn(random.Random(SEED)):
            value = score.torrent_score(rating, rotten, hours, alpha, beta)
            self.assertTrue(math.isfinite(value) and 0.0 <= value <= rating, (rating, rotten, hours, alpha, beta))

    def test_score_grows_or_stays_equal_when_the_rating_grows(self):
        rng = random.Random(SEED)
        for rating, rotten, hours, alpha, beta in drawn(rng):
            larger = rng.uniform(rating, RATING_MAX)
            low = score.torrent_score(rating, rotten, hours, alpha, beta)
            high = score.torrent_score(larger, rotten, hours, alpha, beta)
            self.assertLessEqual(low, high)

    def test_score_grows_or_stays_equal_when_the_tomato_score_grows_above_alpha_0(self):
        rng = random.Random(SEED)
        for rating, rotten, hours, _, beta in drawn(rng):
            alpha = rng.choice((1.0, rng.uniform(TINY_EXPONENT, 1.0)))
            larger = rng.uniform(rotten, TOMATO_MAX)
            low = score.torrent_score(rating, rotten, hours, alpha, beta)
            high = score.torrent_score(rating, larger, hours, alpha, beta)
            self.assertLessEqual(low, high)

    def test_score_falls_or_stays_equal_when_the_hours_grow_above_beta_0(self):
        rng = random.Random(SEED)
        for rating, rotten, hours, alpha, _ in drawn(rng):
            beta = rng.choice((1.0, rng.uniform(TINY_EXPONENT, 1.0)))
            longer = rng.uniform(hours, 4.0 * STANDARD_HOURS)
            short = score.torrent_score(rating, rotten, hours, alpha, beta)
            long = score.torrent_score(rating, rotten, longer, alpha, beta)
            self.assertLessEqual(long, short)

    def test_score_equals_the_rating_at_the_full_tomato_score_and_the_standard_hours(self):
        for rating, _, _, alpha, beta in drawn(random.Random(SEED)):
            self.assertEqual(score.torrent_score(rating, TOMATO_MAX, STANDARD_HOURS, alpha, beta), rating)

    def test_score_stays_finite_and_not_negative_below_the_standard_hours(self):
        rng = random.Random(SEED)
        for rating, rotten, _, alpha, beta in drawn(rng):
            hours = rng.uniform(SHORT_MIN, SHORT_MAX)
            value = score.torrent_score(rating, rotten, hours, alpha, beta)
            self.assertTrue(math.isfinite(value) and value >= 0.0, (rating, rotten, hours, alpha, beta))

    def test_a_zero_tomato_score_gives_0_above_alpha_0(self):
        rng = random.Random(SEED)
        for rating, _, hours, _, beta in drawn(rng):
            alpha = rng.uniform(TINY_EXPONENT, 1.0)
            self.assertEqual(score.torrent_score(rating, TOMATO_MIN, hours, alpha, beta), 0.0)

    def test_alpha_0_ignores_the_tomato_score(self):
        for rating, rotten, hours, _, beta in drawn(random.Random(SEED)):
            low = score.torrent_score(rating, rotten, hours, 0.0, beta)
            high = score.torrent_score(rating, TOMATO_MAX, hours, 0.0, beta)
            self.assertEqual(low, high)

    def test_alpha_1_is_the_pure_expected_value(self):
        for rating, rotten, _, _, _ in drawn(random.Random(SEED)):
            value = score.torrent_score(rating, rotten, STANDARD_HOURS, 1.0, 0.0)
            self.assertAlmostEqual(value, rating * rotten / 100.0, places=PLACES)


class RateFuzz(unittest.TestCase):
    def check_verdict(self, result: score.Rated, min_score: float, votes: float | None, min_votes: float) -> None:
        verdict = result.cells["verdict"]
        self.assertIn(verdict, VERDICTS)
        if verdict == "unscored":
            self.assertTrue(result.cells["reason"])
            self.assertEqual(result.cells["torrent_score"], "")
            return
        if verdict == "out":
            self.assertEqual(result.cells["torrent_score"], "")
            return
        self.assertTrue(math.isfinite(result.score) and result.score >= 0.0)
        self.assertEqual(result.cells["torrent_score"], f"{result.score:.2f}")
        if verdict == "fail":
            self.assertLess(result.score, min_score)
        else:
            self.assertGreaterEqual(result.score, min_score)
        if votes is not None and verdict != "fail":
            self.assertEqual(verdict == "low_votes", votes < min_votes)

    def test_a_malformed_cell_never_raises_and_gives_a_verdict(self):
        rng = random.Random(SEED)
        for _ in range(DRAWS):
            row = valid_row(rng)
            column = rng.choice(NUMERIC_COLUMNS)
            row[column] = malformed(rng)
            chosen = options(rng)
            result = score.rate(row, **chosen)
            votes = None if column == "imdb_votes" else float(row["imdb_votes"])
            self.check_verdict(result, chosen["min_score"], votes, chosen["min_votes"])

    def test_a_random_valid_row_keeps_the_verdict_rules(self):
        rng = random.Random(SEED)
        for _ in range(DRAWS):
            row = valid_row(rng)
            chosen = options(rng)
            result = score.rate(row, **chosen)
            self.assertIn(result.cells["verdict"], ("pass", "low_votes", "fail"))
            self.check_verdict(result, chosen["min_score"], float(row["imdb_votes"]), chosen["min_votes"])

    def test_any_line_of_a_tsv_can_be_read_scored_and_written(self):
        rng = random.Random(SEED)
        lines = ["\t".join(settings.INPUT_COLUMNS)]
        lines += ["\t".join(junk_cell(rng) for _ in range(rng.randint(0, MAXIMUM_CELLS))) for _ in range(DRAWS)]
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

    def test_write_and_read_keep_every_cell(self):
        rng = random.Random(SEED)
        rows = [{column: junk_cell(rng) for column in settings.INPUT_COLUMNS} for _ in range(ROWS)]
        self.assertGreaterEqual(ROWS * len(settings.INPUT_COLUMNS), DRAWS)
        self.assertEqual(len(settings.INPUT_COLUMNS), CELL_COLUMNS)
        with TemporaryDirectory() as folder:
            target = Path(folder) / "scores.tsv"
            score.write_tsv(target, settings.INPUT_COLUMNS, rows)
            again = score.read_tsv(target)[1]
        self.assertEqual(again, rows)

    def test_a_byte_order_mark_before_the_header_is_ignored(self):
        text = BYTE_ORDER_MARK + "\t".join(settings.INPUT_COLUMNS) + "\nMasterpiece\t\tfilm\t2025-06-13\t\t\t\t\t\t\tok"
        text += "\t" * 6 + "120\t\t\t8.4\t250000\t92\t88\t\t\n"
        with TemporaryDirectory() as folder:
            source = Path(folder) / "ratings.tsv"
            source.write_text(text, encoding="utf-8", newline="")
            columns, rows = score.read_tsv(source)
            result = score.rate(rows[0])
        self.assertEqual(columns, list(settings.INPUT_COLUMNS))
        self.assertEqual((result.cells["verdict"], result.cells["torrent_score"]), ("pass", "8.23"))


if __name__ == "__main__":
    unittest.main()
