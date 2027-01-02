import datetime
import random
import re
import string
import unittest

from pipelines.config.render import COLUMNS, UNSCORED_COLUMNS
from pipelines.films import render
from tests.pipelines.test_films_render import cells, plain, table_blocks

SEED = 20270101
DRAWS = 300
MAXIMUM_ROWS = 25
DATE = datetime.date(2027, 1, 2)
MARK = "§"
SPACE = " "
VERDICTS = ("pass", "low_votes", "fail", "unscored", "out")
LISTED = ("pass", "low_votes")
STATUSES = ("ok", "out")
GROUPS = ("film", "animated_film", "anime_film", "series", "animated_series", "", "a|b", r"c\\d")
SEASONS = ("", "1", "2,3", "10", "a, b")
NUMBERS = ("", "0", "8.4", "10", "250000", "9999", "-1", "abc", "NaN", "inf", "1e308", "92", "100", "101")
BASES = ("", "critics", "audience", " Audience ")
SPECIAL = ("|", "\\|", "\\\\", "\\", "**", "__", "_", "*", "_|", "\\_", "\\\\|", "`", "~", "[", "]", "<", ">", "&")
CONTROL = ("\r\n", "\r", "\n", "\t", "\x00", "\x1b", "\x7f", "\u0301", "\u00a0", "\u200b", "\ufeff")
PIECES = (*string.ascii_letters, *string.digits, SPACE, *SPECIAL, *CONTROL, "é", "東", "ワ", "\U0001f642")
LINE_BREAKS = re.compile(r"\r\n|[\r\n]")


def random_text(rng: random.Random) -> str:
    return "".join(rng.choice(PIECES) for _ in range(rng.randint(0, 12)))


def random_row(rng: random.Random, number: int) -> dict[str, str]:
    return {
        "title": f"{MARK}{number}{MARK} {random_text(rng)}",
        "season": rng.choice(SEASONS),
        "group": rng.choice(GROUPS),
        "released": random_text(rng),
        "outlet": random_text(rng),
        "status": rng.choice(STATUSES),
        "imdb_rating": rng.choice(NUMBERS),
        "imdb_votes": rng.choice(NUMBERS),
        "rt_critics": rng.choice(NUMBERS),
        "rt_audience": rng.choice(NUMBERS),
        "score_basis": rng.choice(BASES),
        "torrent_score": rng.choice(NUMBERS),
        "verdict": rng.choice(VERDICTS),
        "gaps": random_text(rng),
    }


def is_live(row: dict[str, str], *verdicts: str) -> bool:
    return row["status"] == "ok" and row["verdict"] in verdicts


class DocumentFuzz(unittest.TestCase):
    def test_random_rows_never_crash_and_keep_the_count_the_cell_count_and_the_titles(self):
        rng = random.Random(SEED)
        for draw in range(DRAWS):
            rows = [random_row(rng, number) for number in range(rng.randint(0, MAXIMUM_ROWS))]
            with self.subTest(draw=draw):
                text = render.document(rows, DATE)
                blocks = table_blocks(text)
                shown = [number for number, row in enumerate(rows) if is_live(row, *LISTED)]
                missing = [number for number, row in enumerate(rows) if is_live(row, "unscored")]
                self.assertEqual(text.splitlines()[6].split(" ")[0], str(len(shown)))
                self.assertEqual(len(blocks[0]) - 2, len(shown))
                self.assertEqual(len(blocks), 2 if missing else 1)
                for line in blocks[0]:
                    self.assertEqual(len(cells(line)), len(COLUMNS), line)
                for block in blocks[1:]:
                    for line in block:
                        self.assertEqual(len(cells(line)), len(UNSCORED_COLUMNS), line)
                for number in range(len(rows)):
                    if number in shown or number in missing:
                        self.assertIn(f"{MARK}{number}{MARK}", text)
                    else:
                        self.assertNotIn(f"{MARK}{number}{MARK}", text)
                titles = [plain(cells(line)[1]).lstrip(SPACE) for line in blocks[0][2:]]
                expected = [LINE_BREAKS.sub(" ", rows[number]["title"]) for number in shown]
                for found, wanted in zip(titles, expected, strict=True):
                    self.assertTrue(found.startswith(wanted), (found, wanted))


if __name__ == "__main__":
    unittest.main()
