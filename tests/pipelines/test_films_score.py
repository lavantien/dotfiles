import contextlib
import csv
import io
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from pipelines.config import films as films_settings
from pipelines.config import score as settings
from pipelines.films import catalog, score

HEADER = (
    "title\tseason\tgroup\treleased\toutlet\ttag\twiki\timdb\trt\tsource\tstatus\tnote\tqid"
    "\twiki_match\twiki_dates\tcountries\tlanguages\tminutes\tcost\tcompanies\timdb_rating\timdb_votes"
    "\trt_critics\trt_audience\trt_seasons\tgaps"
)
EXIT_OK = 0
EXIT_FAIL = 1
EXIT_USAGE = 2
OUTPUT_COLUMNS = ("title", "score_basis", "hours", "torrent_score", "verdict")
CATALOG = (
    ("Masterpiece", "2025-06-13", "film", "", "8.4", "250000", "92", "88"),
    ("Strong Watch", "2025-07-18", "film", "", "7.5", "200000", "80", "85"),
    ("Cult / Divisive", "2025-10-31", "film", "", "7.8", "40000", "45", "60"),
    ("Safe / Lukewarm", "2026-02-20", "film", "", "6.4", "30000", "95", "80"),
    ("Skip", "2026-04-03", "film", "", "5.0", "10000", "25", "40"),
    ("Night Season", "2025-03-02", "series", "2", "8.1", "150000", "89", "92"),
    ("Crowd Pleaser", "2025-09-05", "film", "", "7.0", "50000", "", "88"),
    ("Early Hit", "2026-01-16", "film", "", "7.6", "2300", "85", "90"),
)
SCORED_ORDER = (
    ("Masterpiece", "critics", "2.00", "8.23", "pass"),
    ("Night Season", "critics", "2.00", "7.87", "pass"),
    ("Early Hit", "critics", "2.00", "7.30", "low_votes"),
    ("Strong Watch", "critics", "2.00", "7.09", "pass"),
    ("Crowd Pleaser", "audience", "2.00", "6.78", "pass"),
    ("Cult / Divisive", "critics", "2.00", "6.39", "pass"),
    ("Safe / Lukewarm", "critics", "2.00", "6.32", "fail"),
    ("Skip", "critics", "2.00", "3.54", "fail"),
)


def film(**cells: str) -> dict[str, str]:
    row = dict.fromkeys(films_settings.OUTPUT_HEADER, "")
    row.update(
        {
            "title": "Masterpiece",
            "group": "film",
            "released": "2025-06-13",
            "outlet": "Netflix",
            "status": "ok",
            "minutes": "120",
            "imdb_rating": "8.4",
            "imdb_votes": "250000",
            "rt_critics": "92",
            "rt_audience": "88",
        }
    )
    row.update(cells)
    return row


def catalog_row(values: tuple[str, str, str, str, str, str, str, str]) -> dict[str, str]:
    title, released, group, season, rating, votes, critics, audience = values
    return film(
        title=title,
        released=released,
        group=group,
        season=season,
        imdb_rating=rating,
        imdb_votes=votes,
        rt_critics=critics,
        rt_audience=audience,
        minutes="120" if group == "film" else "",
    )


def verdict(**cells: str) -> str:
    return score.rate(film(**cells)).cells["verdict"]


def ratings_text(rows: list[dict[str, str]]) -> str:
    lines = [films_settings.TAB.join(films_settings.OUTPUT_HEADER)]
    lines += [films_settings.TAB.join(row[column] for column in films_settings.OUTPUT_HEADER) for row in rows]
    return "".join(line + "\n" for line in lines)


def catalog_text() -> str:
    rows = [
        film(title="Delayed", status="out"),
        film(title="No Scores", imdb_rating="", rt_critics="", rt_audience=""),
    ]
    rows += [catalog_row(values) for values in reversed(CATALOG)]
    return ratings_text(rows)


def read_scores(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    lines = path.read_text(encoding="utf-8").split("\n")
    columns = lines[0].split("\t")
    return columns, [dict(zip(columns, line.split("\t"), strict=True)) for line in lines[1:] if line]


def phases(output: str) -> list[str]:
    return [" ".join(line.split(" ")[:3]) for line in output.splitlines()]


class FormulaTests(unittest.TestCase):
    def test_sanity_table(self):
        cases = (
            ("Masterpiece", "8.4", "92", "8.23", "pass"),
            ("Strong Watch", "7.5", "80", "7.09", "pass"),
            ("Cult / Divisive", "7.8", "45", "6.39", "pass"),
            ("Safe / Lukewarm", "6.4", "95", "6.32", "fail"),
            ("Skip", "5.0", "25", "3.54", "fail"),
        )
        for title, rating, critics, expected, outcome in cases:
            with self.subTest(title=title):
                result = score.rate(film(title=title, imdb_rating=rating, rt_critics=critics))
                self.assertEqual(result.cells["torrent_score"], expected)
                self.assertEqual(result.cells["verdict"], outcome)
                self.assertEqual(result.cells["score_basis"], "critics")
                self.assertEqual(result.cells["hours"], "2.00")
                self.assertEqual(result.cells["reason"], "")

    def test_blend_of_the_two_tomato_scores(self):
        result = score.rate(film(imdb_rating="8", rt_critics="50", rt_audience="80"), audience_weight=0.6)
        self.assertEqual(result.cells["torrent_score"], "7.26")
        self.assertAlmostEqual(result.score, 7.2647, places=4)
        self.assertEqual(result.cells["score_basis"], "critics")

    def test_runtime_penalty(self):
        result = score.rate(film(minutes="180"), runtime_exponent=0.2)
        self.assertEqual(result.cells["torrent_score"], "7.59")
        self.assertAlmostEqual(result.score, 7.5859, places=4)
        self.assertEqual(result.cells["hours"], "3.00")

    def test_a_short_film_gains_from_the_runtime_term(self):
        result = score.rate(film(minutes="90"), runtime_exponent=0.2)
        self.assertEqual(result.cells["torrent_score"], "8.71")
        self.assertEqual(result.cells["hours"], "1.50")

    def test_alpha_zero_ignores_the_tomato_scores(self):
        low = score.rate(film(rt_critics="25"), alpha=0)
        high = score.rate(film(rt_critics="92"), alpha=0)
        penalized = score.rate(film(rt_critics="25", minutes="180"), alpha=0, runtime_exponent=0.2)
        self.assertEqual(low.cells["torrent_score"], "8.40")
        self.assertEqual(high.cells["torrent_score"], "8.40")
        self.assertEqual(penalized.cells["torrent_score"], "7.75")

    def test_audience_score_stands_in_for_a_missing_critics_score(self):
        result = score.rate(film(rt_critics="", rt_audience="88"))
        self.assertEqual(result.cells["score_basis"], "audience")
        self.assertEqual(result.cells["torrent_score"], "8.14")

    def test_a_missing_audience_score_leaves_the_critics_score_alone(self):
        result = score.rate(film(rt_audience=""), audience_weight=0.6)
        self.assertEqual(result.cells["score_basis"], "critics")
        self.assertEqual(result.cells["torrent_score"], "8.23")

    def test_series_counts_as_the_standard_runtime(self):
        for group in ("series", "animated_series"):
            with self.subTest(group=group):
                result = score.rate(film(group=group, season="2", minutes="50"))
                self.assertEqual(result.cells["hours"], "2.00")
                self.assertEqual(result.cells["torrent_score"], "8.23")

    def test_film_groups_use_the_minutes(self):
        for group in ("film", "animated_film", "anime_film"):
            with self.subTest(group=group):
                self.assertEqual(score.rate(film(group=group, minutes="90")).cells["hours"], "1.50")

    def test_film_without_minutes_counts_as_the_standard_runtime(self):
        result = score.rate(film(minutes=""))
        self.assertEqual(result.cells["hours"], "2.00")
        self.assertEqual(result.cells["torrent_score"], "8.23")


class VerdictTests(unittest.TestCase):
    def test_limit_passes_and_one_thousandth_below_fails(self):
        at_limit = score.rate(film(imdb_rating="6.35", rt_critics="100"))
        below = score.rate(film(imdb_rating="6.349", rt_critics="100"))
        self.assertEqual((at_limit.cells["verdict"], at_limit.cells["torrent_score"]), ("pass", "6.35"))
        self.assertEqual((below.cells["verdict"], below.cells["torrent_score"]), ("fail", "6.35"))

    def test_values_at_the_range_limits_are_scored(self):
        cases = (
            ({"imdb_rating": "1", "rt_critics": "100"}, "1.00"),
            ({"imdb_rating": "10", "rt_critics": "100"}, "10.00"),
            ({"imdb_rating": "10", "rt_critics": "0"}, "0.00"),
            ({"imdb_rating": "10", "rt_critics": "100", "rt_audience": "0"}, "10.00"),
            ({"imdb_votes": "0"}, "8.23"),
            ({"minutes": "1"}, "8.23"),
        )
        for cells, expected in cases:
            with self.subTest(cells=cells):
                result = score.rate(film(**cells))
                self.assertIn(result.cells["verdict"], ("pass", "fail", "low_votes"))
                self.assertEqual(result.cells["torrent_score"], expected)

    def test_values_just_outside_the_ranges_are_unscored(self):
        cases = (
            (
                {"imdb_rating": "12.7", "rt_critics": "50"},
                "the imdb_rating cell holds '12.7' and needs a number from 1 to 10",
            ),
            ({"imdb_rating": "0.9"}, "the imdb_rating cell holds '0.9' and needs a number from 1 to 10"),
            ({"imdb_rating": "10.1"}, "the imdb_rating cell holds '10.1' and needs a number from 1 to 10"),
            ({"rt_critics": "101"}, "the rt_critics cell holds '101' and needs a number from 0 to 100"),
            ({"rt_critics": "-1"}, "the rt_critics cell holds '-1' and needs a number from 0 to 100"),
            ({"rt_audience": "101"}, "the rt_audience cell holds '101' and needs a number from 0 to 100"),
            ({"rt_audience": "-1"}, "the rt_audience cell holds '-1' and needs a number from 0 to 100"),
            ({"imdb_votes": "-1"}, "the imdb_votes cell holds '-1' and needs 0 or more"),
            ({"minutes": "0"}, "the minutes cell holds '0' and needs more than 0"),
            ({"minutes": "-5"}, "the minutes cell holds '-5' and needs more than 0"),
        )
        for cells, reason in cases:
            with self.subTest(cells=cells):
                result = score.rate(film(**cells))
                self.assertEqual(result.cells["verdict"], "unscored")
                self.assertEqual(result.cells["reason"], reason)
                self.assertEqual(result.cells["torrent_score"], "")
                self.assertEqual(result.cells["hours"], "")
                self.assertEqual(result.cells["score_basis"], "")
                self.assertIsNone(result.score)

    def test_missing_values_are_unscored(self):
        no_rating = "the imdb_rating cell is empty"
        no_tomato = "the rt_critics cell and the rt_audience cell are empty"
        cases = (
            ({"imdb_rating": ""}, no_rating),
            ({"imdb_rating": "", "rt_critics": "", "rt_audience": ""}, no_rating),
            ({"rt_critics": "", "rt_audience": ""}, no_tomato),
            ({"rt_critics": "", "rt_audience": "", "minutes": "abc"}, no_tomato),
            ({"rt_critics": "", "rt_audience": "", "imdb_votes": "-1"}, no_tomato),
            ({"rt_critics": "", "rt_audience": "abc"}, "the rt_audience cell holds 'abc' and needs a number"),
            ({"rt_critics": "abc", "rt_audience": ""}, "the rt_critics cell holds 'abc' and needs a number"),
            (
                {"rt_critics": "", "rt_audience": "101"},
                "the rt_audience cell holds '101' and needs a number from 0 to 100",
            ),
            (
                {"imdb_rating": "12.7", "rt_critics": "", "rt_audience": ""},
                "the imdb_rating cell holds '12.7' and needs a number from 1 to 10",
            ),
        )
        for cells, reason in cases:
            with self.subTest(cells=cells):
                self.assertEqual(score.rate(film(**cells)).cells["reason"], reason)

    def test_malformed_cells_are_unscored(self):
        columns = ("imdb_rating", "rt_critics", "rt_audience", "imdb_votes", "minutes")
        for column in columns:
            with self.subTest(column=column):
                result = score.rate(film(**{column: "abc"}))
                self.assertEqual(result.cells["verdict"], "unscored")
                self.assertEqual(result.cells["reason"], f"the {column} cell holds 'abc' and needs a number")
        self.assertEqual(score.rate(film(imdb_rating="NaN")).cells["verdict"], "unscored")
        self.assertEqual(score.rate(film(minutes="1e400")).cells["verdict"], "unscored")

    def test_a_series_ignores_its_minutes(self):
        self.assertEqual(verdict(group="series", minutes="abc"), "pass")

    def test_low_votes_just_below_and_at_the_minimum(self):
        self.assertEqual(verdict(imdb_votes="9999"), "low_votes")
        self.assertEqual(verdict(imdb_votes="10000"), "pass")

    def test_low_votes_needs_a_passing_score(self):
        self.assertEqual(verdict(imdb_rating="5.0", rt_critics="25", imdb_votes="9999"), "fail")

    def test_missing_votes_count_as_few(self):
        self.assertEqual(verdict(imdb_votes=""), "low_votes")

    def test_out_row_has_no_score(self):
        result = score.rate(film(status="out", minutes="abc"))
        self.assertEqual(result.cells["verdict"], "out")
        for column in ("score_basis", "hours", "torrent_score", "reason"):
            self.assertEqual(result.cells[column], "")
        self.assertIsNone(result.score)

    def test_only_the_ok_status_is_scored(self):
        for status in ("", "OK", "okk", "out "):
            with self.subTest(status=status):
                self.assertEqual(verdict(status=status), "out")
        self.assertEqual(verdict(status=" ok "), "pass")

    def test_minutes_that_give_no_finite_score_are_unscored(self):
        cases = ("3e-322", "9" * 308)
        for minutes in cases:
            with self.subTest(minutes=minutes):
                result = score.rate(film(minutes=minutes), runtime_exponent=2)
                self.assertEqual(result.cells["verdict"], "unscored")
                self.assertEqual(
                    result.cells["reason"], f"the minutes cell holds '{minutes}' and gives no finite score"
                )


class SortTests(unittest.TestCase):
    def test_rows_sort_by_unrounded_score_then_released_then_title(self):
        rows = [
            film(title="No Score", imdb_rating=""),
            film(title="Beta", imdb_rating="7", rt_critics="100", released="2025-01-01"),
            film(title="Alpha", imdb_rating="7", rt_critics="100", released="2025-01-01"),
            film(title="Gone Out", status="out"),
            film(title="Gamma", imdb_rating="7", rt_critics="100", released="2024-12-31"),
            film(title="High", imdb_rating="8", rt_critics="100"),
            film(title="Low", imdb_rating="5.0", rt_critics="25"),
        ]
        ordered = score.sort_rows([score.rate(row) for row in rows])
        self.assertEqual(
            [item.cells["title"] for item in ordered],
            ["High", "Gamma", "Alpha", "Beta", "Low", "No Score", "Gone Out"],
        )

    def test_ties_use_the_unrounded_score(self):
        larger = film(title="Zeta", imdb_rating="7.004", rt_critics="100", released="2026-01-01")
        smaller = film(title="Alpha", imdb_rating="7", rt_critics="100", released="2025-01-01")
        ordered = score.sort_rows([score.rate(smaller), score.rate(larger)])
        self.assertEqual([item.cells["torrent_score"] for item in ordered], ["7.00", "7.00"])
        self.assertEqual([item.cells["title"] for item in ordered], ["Zeta", "Alpha"])


class TsvTests(unittest.TestCase):
    def test_read_tsv_reads_a_quote_as_text_and_fills_short_rows(self):
        lines = [
            HEADER,
            '"Alpha" 2025\t\tfilm\t2025-06-13',
            "",
            "Delayed\t\tfilm\t2026-01-01\t\t\t\t\t\t\tout\t\textra\tcells",
        ]
        with TemporaryDirectory() as folder:
            path = Path(folder) / "ratings.tsv"
            path.write_text("\r\n".join(lines) + "\r\n", encoding="utf-8", newline="")
            columns, rows = score.read_tsv(path)
        self.assertEqual(columns, list(films_settings.OUTPUT_HEADER))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["title"], '"Alpha" 2025')
        self.assertEqual((rows[0]["status"], rows[0]["imdb_rating"]), ("", ""))
        self.assertEqual(rows[1]["title"], "Delayed")
        self.assertEqual(score.rate(rows[1]).cells["verdict"], "out")

    def test_write_tsv_refuses_a_cell_with_a_tab_or_a_line_break(self):
        for text in ("a\tb", "a\nb"):
            with self.subTest(text=text), TemporaryDirectory() as folder:
                with self.assertRaises(csv.Error):
                    score.write_tsv(Path(folder) / "scores.tsv", ("title", "group"), ({"title": text},))

    def test_read_tsv_reports_a_missing_column(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "ratings.tsv"
            path.write_text("title\tseason\nA\t\n", encoding="utf-8", newline="")
            with self.assertRaises(ValueError) as raised:
                score.read_tsv(path)
        self.assertIn("group", str(raised.exception))


class CommandTests(unittest.TestCase):
    def test_defaults_match_the_formula_source(self):
        self.assertEqual(
            (settings.ALPHA, settings.AUDIENCE_WEIGHT, settings.RUNTIME_EXPONENT, settings.STANDARD_HOURS),
            (0.25, 0, 0, 2),
        )
        self.assertEqual((settings.MIN_SCORE, settings.MIN_VOTES), (6.35, 10000))

    def test_input_header_matches_the_ratings_file(self):
        self.assertEqual("\t".join(films_settings.OUTPUT_HEADER), HEADER)

    def test_default_paths_sit_beside_the_pipelines_package(self):
        arguments = score.build_parser().parse_args([])
        root = Path.cwd()
        self.assertEqual(arguments.ratings, root / "data" / "films" / "ratings.tsv")
        self.assertEqual(arguments.out, root / "data" / "films" / "scores.tsv")

    def run_command(self, folder: str, text: str | None, *arguments: str) -> tuple[int, str, Path]:
        source = Path(folder) / "ratings.tsv"
        target = Path(folder) / "scores.tsv"
        if text is not None:
            source.write_text(text, encoding="utf-8", newline="")
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = score.main(["--ratings", str(source), "--out", str(target), *arguments])
        return code, output.getvalue(), target

    def test_command_scores_sorts_and_writes_the_rows(self):
        with TemporaryDirectory() as folder:
            code, output, target = self.run_command(folder, catalog_text())
            self.assertEqual(code, EXIT_OK)
            columns, rows = read_scores(target)
        self.assertEqual(columns, list(films_settings.OUTPUT_HEADER) + list(settings.SCORE_COLUMNS))
        actual = [tuple(row[column] for column in OUTPUT_COLUMNS) for row in rows]
        unscored = ("No Scores", "", "", "", "unscored")
        self.assertEqual(actual, [*SCORED_ORDER, ("Delayed", "", "", "", "out"), unscored])
        self.assertEqual((rows[0]["minutes"], rows[1]["minutes"], rows[2]["imdb_votes"]), ("120", "", "2300"))
        self.assertEqual((rows[0]["reason"], rows[-1]["reason"]), ("", "the imdb_rating cell is empty"))
        count_lines = [line for line in output.splitlines() if "pass=" in line]
        self.assertEqual(len(count_lines), 1)
        self.assertIn("pass=5 low_votes=1 fail=2 unscored=1 out=1", count_lines[0])
        self.assertEqual(
            phases(output),
            [
                "[pipelines] entry name=main",
                "[pipelines] step name=read",
                "[pipelines] step name=rate",
                "[pipelines] step name=write",
                "[pipelines] exit name=main",
            ],
        )
        self.assertIn(" alpha=0.25 audience_weight=0.0 runtime_exponent=0.0 min_score=6.35 min_votes=10000", output)
        self.assertIn("rows=10 pass=5 low_votes=1 fail=2 unscored=1 out=1", count_lines[0])

    def test_options_change_the_verdicts(self):
        text = ratings_text([film()])
        options = ("--alpha", "1", "--audience-weight", "0.5", "--runtime-exponent", "0", "--min-score", "7.5")
        with TemporaryDirectory() as folder:
            code, _, target = self.run_command(folder, text, *options, "--min-votes", "250001")
            rows = read_scores(target)[1]
            _, _, target = self.run_command(folder, text, *options, "--min-votes", "250000")
            at_votes = read_scores(target)[1]
            self.assertEqual(code, EXIT_OK)
        self.assertEqual(
            (rows[0]["torrent_score"], rows[0]["verdict"], rows[0]["score_basis"]), ("7.56", "low_votes", "critics")
        )
        self.assertEqual(at_votes[0]["verdict"], "pass")

    def usage_error(self, folder: str, *arguments: str) -> tuple[int, str, str]:
        errors, output = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            with self.assertRaises(SystemExit) as raised:
                score.main(["--ratings", str(Path(folder) / "ratings.tsv"), *arguments])
        return raised.exception.code, output.getvalue(), errors.getvalue()

    def check_refused(self, need: str | None, *arguments: str) -> None:
        with self.subTest(arguments=arguments), TemporaryDirectory() as folder:
            code, output, errors = self.usage_error(folder, *arguments)
            self.assertEqual(code, EXIT_USAGE)
            self.assertEqual(phases(output), ["[pipelines] fail name=arguments"])
            if need is not None:
                self.assertIn(need, errors)

    def test_option_outside_its_range_is_a_usage_error(self):
        self.check_refused(None, "--alpha", "1.5")
        self.check_refused(None, "--audience-weight", "-0.1")
        self.check_refused(None, "--runtime-exponent", "-1")

    def test_min_score_needs_a_finite_number(self):
        self.check_refused(None, "--min-score", "-inf")
        self.check_refused("needs a finite number", "--min-score=-inf")
        for value in ("nan", "inf", "abc"):
            self.check_refused("needs a finite number", "--min-score", value)

    def test_min_score_0_passes_a_score_of_0_and_more(self):
        rows = [
            film(title="Skip", imdb_rating="5.0", rt_critics="25"),
            film(title="Zero", imdb_rating="10", rt_critics="0"),
        ]
        with TemporaryDirectory() as folder:
            code, _, target = self.run_command(folder, ratings_text(rows), "--min-score", "0")
            self.assertEqual(code, EXIT_OK)
            written = read_scores(target)[1]
        self.assertEqual(
            [(row["torrent_score"], row["verdict"]) for row in written], [("3.54", "pass"), ("0.00", "pass")]
        )

    def test_min_votes_needs_a_whole_number_of_0_or_more(self):
        for value in ("-1", "1.5"):
            self.check_refused("needs a whole number from 0 up", "--min-votes", value)

    def test_min_votes_0_passes_a_title_with_few_votes(self):
        with TemporaryDirectory() as folder:
            code, _, target = self.run_command(folder, ratings_text([film(imdb_votes="9999")]), "--min-votes", "0")
            self.assertEqual(code, EXIT_OK)
            written = read_scores(target)[1]
        self.assertEqual([(row["torrent_score"], row["verdict"]) for row in written], [("8.23", "pass")])

    def test_titles_with_quotes_survive_the_plain_writer(self):
        cases = (
            ('"Alpha" 2025', "8.4", "92", "8.23"),
            ('Say "Hi"', "7.5", "80", "7.09"),
            ('"Beta"', "6.4", "95", "6.32"),
        )
        rows = [film(title=title, imdb_rating=rating, rt_critics=critics) for title, rating, critics, _ in cases]
        with TemporaryDirectory() as folder:
            source, target = Path(folder) / "ratings.tsv", Path(folder) / "scores.tsv"
            catalog.write_table(source, rows, films_settings.OUTPUT_HEADER)
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = score.main(["--ratings", str(source), "--out", str(target)])
            self.assertEqual(code, EXIT_OK)
            written = read_scores(target)[1]
        self.assertEqual(
            [(row["title"], row["torrent_score"]) for row in written],
            [(title, cell) for title, _, _, cell in cases],
        )

    def test_missing_ratings_file_fails(self):
        with TemporaryDirectory() as folder:
            code, output, _ = self.run_command(folder, None)
        self.assertEqual(code, EXIT_FAIL)
        self.assertEqual(sum("error=" in line for line in output.splitlines()), 1)
        self.assertEqual(phases(output), ["[pipelines] entry name=main", "[pipelines] fail name=read"])

    def test_ratings_file_without_a_needed_column_fails(self):
        text = "title\tgroup\treleased\tstatus\tminutes\timdb_rating\timdb_votes\trt_audience\n"
        with TemporaryDirectory() as folder:
            code, output, _ = self.run_command(folder, text + "A\tfilm\t2025-01-01\tok\t120\t8\t100\t90\n")
        self.assertEqual(code, EXIT_FAIL)
        self.assertIn("rt_critics", output)
        self.assertEqual(phases(output), ["[pipelines] entry name=main", "[pipelines] fail name=read"])

    def test_undecodable_ratings_file_fails(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "ratings.tsv"
            path.write_bytes(HEADER.encode("utf-8") + b"\n\xff\xfe\t\n")
            output = io.StringIO()
            arguments = ["--ratings", str(path), "--out", str(Path(folder) / "scores.tsv")]
            with contextlib.redirect_stdout(output):
                code = score.main(arguments)
        self.assertEqual(code, EXIT_FAIL)
        self.assertIn("error=", output.getvalue())
        self.assertEqual(phases(output.getvalue()), ["[pipelines] entry name=main", "[pipelines] fail name=read"])

    def test_unwritable_output_fails(self):
        output = io.StringIO()
        with TemporaryDirectory() as folder:
            self.run_command(folder, catalog_text())
            arguments = ["--ratings", str(Path(folder) / "ratings.tsv"), "--out", folder]
            with contextlib.redirect_stdout(output):
                code = score.main(arguments)
        self.assertEqual(code, EXIT_FAIL)
        self.assertIn("error=", output.getvalue())
        self.assertEqual(
            phases(output.getvalue()),
            [
                "[pipelines] entry name=main",
                "[pipelines] step name=read",
                "[pipelines] step name=rate",
                "[pipelines] fail name=write",
            ],
        )


if __name__ == "__main__":
    unittest.main()
