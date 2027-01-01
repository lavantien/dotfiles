import contextlib
import csv
import datetime
import io
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from pipelines.config import films as films_settings
from pipelines.config import score as score_settings
from pipelines.films import render, score
from tests.pipelines.test_films_score import catalog_text, phases

DATE = datetime.date(2027, 1, 1)
EXIT_OK = 0
EXIT_FAIL = 1
EXIT_USAGE = 2
HEADING = "# Torrent films"
SCOPE = (
    "Titles of science fiction and fantasy that came out between January 1, 2025 and December 31, 2026: "
    "films, series seasons and animation from western studios in English, plus Japanese animated films. "
    "Indie films, B movies, titles without a release in the window and titles outside the genre are left out."
)
SCORE_TEXT = (
    "torrent_score = IMDb rating x (RT / 100) ^ 0.25, where RT is the Rotten Tomatoes critics score in percent. "
    "The list keeps every title with a score of 6.35 or more, in falling order. "
    "When Rotten Tomatoes shows no critics score, the audience score stands in and the Critics cell reads audience. "
    "A title under 10,000 IMDb votes carries the mark few, because early fans inflate its rating. "
    "Ratings and scores were read on 2027-01-01 from the IMDb ratings dataset and from the Rotten Tomatoes pages."
)
TABLE_HEAD = "| N | Title | Kind | Released | On | IMDb | Votes | Critics | Audience | Score |"
ALIGNMENT = "|---|---|---|---|---|---|---|---|---|---|"
UNSCORED_HEAD = "| N | Title | Kind | Released | On | Missing |"
UNSCORED_ALIGNMENT = "|---|---|---|---|---|---|"
LISTED = (
    "| 1 | Masterpiece | Film | 2025-06-13 | Netflix | 8.4 | 250,000 | 92% | 88% | 8.23 |",
    "| 2 | Night Season S2 | Series | 2025-03-02 | HBO | 8.1 | 95,400 | 89% |  | 7.87 |",
    "| 3 | Twin Shows S2, S3 | Animated series | 2026-05-04 | Disney+ | 7.7 | 999 (few) | audience | 88% | 7.04 |",
    "| 4 | Anime One | Anime film | 2025-11-21 | Netflix | 8.0 | 1,000 | 80% | 85% | 7.57 |",
    "| 5 | Toon | Animated film | 2026-07-10 | Peacock | 7.6 | 1,000,000 | 75% | 81% | 7.10 |",
)
UNSCORED_ROWS = (
    "| 1 | No Score | Film | 2025-06-13 | Netflix | no IMDb rating, no critics score, no audience score |",
)
COUNTS = "4 of 6 scored titles pass. 1 titles have no score yet."
GAP_WORDS = (
    ("wiki", "no Wikipedia title"),
    ("qid", "no Wikidata item"),
    ("imdb_id", "no IMDb id"),
    ("rt_id", "no Rotten Tomatoes id"),
    ("imdb_rating", "no IMDb rating"),
    ("rt_page", "no score from the Rotten Tomatoes page"),
    ("rt_critics", "no critics score"),
    ("rt_audience", "no audience score"),
)
FROM_SCORE = (
    "| 1 | Masterpiece | Film | 2025-06-13 | Netflix | 8.4 | 250,000 | 92% | 88% | 8.23 |",
    "| 2 | Night Season S2 | Series | 2025-03-02 | Netflix | 8.1 | 150,000 | 89% | 92% | 7.87 |",
    "| 3 | Early Hit | Film | 2026-01-16 | Netflix | 7.6 | 2,300 (few) | 85% | 90% | 7.30 |",
    "| 4 | Strong Watch | Film | 2025-07-18 | Netflix | 7.5 | 200,000 | 80% | 85% | 7.09 |",
    "| 5 | Crowd Pleaser | Film | 2025-09-05 | Netflix | 7.0 | 50,000 | audience | 88% | 6.78 |",
    "| 6 | Cult / Divisive | Film | 2025-10-31 | Netflix | 7.8 | 40,000 | 45% | 60% | 6.39 |",
)


def scored(
    title: str,
    group: str = "film",
    season: str = "",
    released: str = "2025-06-13",
    outlet: str = "Netflix",
    rating: str = "8.4",
    votes: str = "250000",
    critics: str = "92",
    audience: str = "88",
    basis: str = "critics",
    value: str = "8.23",
    verdict: str = "pass",
    gaps: str = "",
) -> dict[str, str]:
    row = dict.fromkeys([*score_settings.INPUT_COLUMNS, *score_settings.SCORE_COLUMNS], "")
    row.update(
        title=title,
        season=season,
        group=group,
        released=released,
        outlet=outlet,
        status="ok" if verdict != "out" else "out",
        imdb_rating=rating,
        imdb_votes=votes,
        rt_critics=critics,
        rt_audience=audience,
        score_basis=basis,
        hours="2.00",
        torrent_score=value,
        verdict=verdict,
        gaps=gaps,
    )
    return row


def unscored(title: str, gaps: str) -> dict[str, str]:
    return scored(title, rating="", critics="", audience="", value="", verdict="unscored", gaps=gaps)


def fixture() -> list[dict[str, str]]:
    return [
        scored("Gone Out", verdict="out", value=""),
        scored("Masterpiece"),
        scored("Flop", rating="5.0", votes="10000", critics="25", audience="40", value="3.54", verdict="fail"),
        scored(
            "Night Season",
            group="series",
            season="2",
            released="2025-03-02",
            outlet="HBO",
            rating="8.1",
            votes="95400",
            critics="89",
            audience="",
            value="7.87",
        ),
        scored(
            "Twin Shows",
            group="animated_series",
            season="2,3",
            released="2026-05-04",
            outlet="Disney+",
            rating="7.66",
            votes="999",
            critics="",
            audience="88",
            basis="audience",
            value="7.04",
            verdict="low_votes",
        ),
        unscored("No Score", "imdb_rating,rt_critics,rt_audience"),
        scored(
            "Anime One",
            group="anime_film",
            released="2025-11-21",
            rating="8.0",
            votes="1000",
            critics="80",
            audience="85",
            value="7.57",
        ),
        scored(
            "Toon",
            group="animated_film",
            released="2026-07-10",
            outlet="Peacock",
            rating="7.56",
            votes="1000000",
            critics="75",
            audience="81",
            value="7.10",
        ),
    ]


def scores_text(rows: list[dict[str, str]]) -> str:
    columns = [*score_settings.INPUT_COLUMNS, *score_settings.SCORE_COLUMNS]
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter="\t", lineterminator="\n")
    writer.writerow(columns)
    for row in rows:
        writer.writerow([row[column] for column in columns])
    return buffer.getvalue()


def document_text(counts: str, rows: tuple[str, ...], unscored: tuple[str, ...] = ()) -> str:
    lines = [HEADING, "", SCOPE, "", SCORE_TEXT, "", counts, "", TABLE_HEAD, ALIGNMENT, *rows]
    if unscored:
        lines += ["", UNSCORED_HEAD, UNSCORED_ALIGNMENT, *unscored]
    return "\n".join(lines) + "\n"


class DocumentTests(unittest.TestCase):
    def test_file_holds_the_4_text_lines_and_the_2_tables(self):
        self.assertEqual(render.document(fixture(), DATE), document_text(COUNTS, LISTED, UNSCORED_ROWS))

    def test_fail_and_out_rows_stay_out_of_both_tables(self):
        text = render.document(fixture(), DATE)
        for title in ("Flop", "Gone Out"):
            self.assertNotIn(title, text)
        self.assertEqual(text.count("\n| "), len(LISTED) + len(UNSCORED_ROWS) + 2)

    def test_counts_line_holds_a_different_count_per_verdict(self):
        rows = [scored(f"Pass {number}") for number in range(2)]
        rows += [scored("Few", verdict="low_votes")]
        rows += [scored(f"Fail {number}", verdict="fail", value="3.00") for number in range(3)]
        rows += [scored(f"No Score {number}", verdict="unscored", value="") for number in range(4)]
        rows += [scored(f"Out {number}", verdict="out", value="") for number in range(5)]
        text = render.document(rows, DATE)
        self.assertEqual(text.splitlines()[6], "2 of 6 scored titles pass. 4 titles have no score yet.")
        self.assertEqual(text.count("\n| "), 9)

    def test_an_empty_scores_file_keeps_the_table_head(self):
        self.assertEqual(
            render.document([], DATE),
            document_text("0 of 0 scored titles pass. 0 titles have no score yet.", ()),
        )

    def test_the_document_ends_with_a_second_table_of_the_unscored_rows_in_file_order(self):
        rows = [unscored("Missing B", "rt_page"), scored("Masterpiece"), unscored("Missing A", "qid")]
        self.assertEqual(
            render.document(rows, DATE).splitlines()[-6:],
            [
                LISTED[0],
                "",
                UNSCORED_HEAD,
                UNSCORED_ALIGNMENT,
                "| 1 | Missing B | Film | 2025-06-13 | Netflix | no score from the Rotten Tomatoes page |",
                "| 2 | Missing A | Film | 2025-06-13 | Netflix | no Wikidata item |",
            ],
        )

    def test_each_gap_code_prints_its_text_and_an_unknown_code_prints_itself(self):
        words = dict(GAP_WORDS)
        for code in films_settings.GAP_CODES:
            with self.subTest(code=code):
                self.assertEqual(
                    render.document([unscored("No Score", code)], DATE).splitlines()[-1],
                    f"| 1 | No Score | Film | 2025-06-13 | Netflix | {words[code]} |",
                )
        self.assertEqual(
            render.document([unscored("No Score", "rt_page,zzz|q")], DATE).splitlines()[-1],
            r"| 1 | No Score | Film | 2025-06-13 | Netflix | no score from the Rotten Tomatoes page, zzz\|q |",
        )

    def test_no_second_table_appears_when_no_row_is_unscored(self):
        rows = [
            scored("Gone Out", verdict="out", value=""),
            scored("Masterpiece"),
            scored("Flop", rating="5.0", votes="10000", critics="25", audience="40", value="3.54", verdict="fail"),
        ]
        counts = "1 of 2 scored titles pass. 0 titles have no score yet."
        self.assertEqual(render.document(rows, DATE), document_text(counts, LISTED[:1]))

    def test_an_out_row_stays_out_of_both_tables(self):
        text = render.document([scored("Gone Out", verdict="out", value=""), unscored("No Score", "qid")], DATE)
        self.assertNotIn("Gone Out", text)
        self.assertEqual(text.splitlines()[-1], "| 1 | No Score | Film | 2025-06-13 | Netflix | no Wikidata item |")

    def test_the_date_comes_from_the_parameter(self):
        text = render.document(fixture(), datetime.date(2026, 12, 31))
        self.assertIn("Ratings and scores were read on 2026-12-31 from", text)
        self.assertNotIn("2027-01-01", text)

    def test_the_title_cell_holds_the_seasons_and_the_kind_cell_holds_the_label(self):
        cases = (
            ("", "film", "| 1 | Masterpiece | Film |"),
            ("1", "series", "| 1 | Masterpiece S1 | Series |"),
            ("2,3", "animated_series", "| 1 | Masterpiece S2, S3 | Animated series |"),
            ("", "animated_film", "| 1 | Masterpiece | Animated film |"),
            ("", "anime_film", "| 1 | Masterpiece | Anime film |"),
        )
        for season, group, expected in cases:
            with self.subTest(season=season, group=group):
                self.assertTrue(
                    render.table_row(1, scored("Masterpiece", group=group, season=season)).startswith(expected)
                )

    def test_the_few_mark_follows_the_verdict_and_not_the_vote_count(self):
        passing = render.table_row(1, scored("Tiny", votes="999"))
        few = render.table_row(2, scored("Big", votes="999999", verdict="low_votes"))
        self.assertIn("| 999 | 92% |", passing)
        self.assertIn("| 999,999 (few) | 92% |", few)

    def test_the_critics_cell_reads_audience_on_the_audience_basis(self):
        row = scored("No Critics", critics="", audience="88", basis="audience")
        self.assertIn("| 8.4 | 250,000 | audience | 88% | 8.23 |", render.table_row(1, row))
        row = scored("No Audience", audience="")
        self.assertIn("| 8.4 | 250,000 | 92% |  | 8.23 |", render.table_row(1, row))

    def test_a_pipe_or_a_line_break_inside_a_cell_cannot_break_the_table(self):
        row = scored("A | B\nC", outlet="X\r\nY", released="2025|06")
        expected = r"| 1 | A \| B C | Film | 2025\|06 | X Y | 8.4 | 250,000 | 92% | 88% | 8.23 |" + "\n"
        self.assertEqual(render.document([row], DATE).splitlines()[-1] + "\n", expected)


class CommandTests(unittest.TestCase):
    def test_default_paths_sit_beside_the_pipelines_package(self):
        arguments = render.build_parser().parse_args([])
        root = Path.cwd()
        self.assertEqual(arguments.scores, root / "data" / "films" / "scores.tsv")
        self.assertEqual(arguments.out, root / "torrent_films.md")

    def run_command(
        self, folder: str, text: str | None, *arguments: str, today: datetime.date | None = None
    ) -> tuple[int, str, Path]:
        source = Path(folder) / "scores.tsv"
        target = Path(folder) / "torrent_films.md"
        if text is not None:
            source.write_text(text, encoding="utf-8", newline="")
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = render.main(["--scores", str(source), "--out", str(target), *arguments], today=today)
        return code, output.getvalue(), target

    def test_command_writes_the_document(self):
        with TemporaryDirectory() as folder:
            code, output, target = self.run_command(folder, scores_text(fixture()), today=DATE)
            self.assertEqual(code, EXIT_OK)
            written = target.read_text(encoding="utf-8", newline="")
        self.assertEqual(written, document_text(COUNTS, LISTED, UNSCORED_ROWS))
        self.assertEqual(
            phases(output),
            [
                "[pipelines] entry name=main",
                "[pipelines] step name=read",
                "[pipelines] step name=write",
                "[pipelines] exit name=main",
            ],
        )
        self.assertIn("rows=8 listed=5 scored=6 unscored=1 out=1", output)

    def test_command_uses_the_system_date_without_a_parameter(self):
        with TemporaryDirectory() as folder:
            code, _, target = self.run_command(folder, scores_text(fixture()))
            self.assertEqual(code, EXIT_OK)
            written = target.read_text(encoding="utf-8", newline="")
        self.assertIn(f"Ratings and scores were read on {datetime.date.today().isoformat()} from", written)

    def test_score_then_render_lists_the_passing_titles(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / "ratings.tsv"
            scores = Path(folder) / "scores.tsv"
            document = Path(folder) / "torrent_films.md"
            source.write_text(catalog_text(), encoding="utf-8", newline="")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = score.main(["--ratings", str(source), "--out", str(scores)])
                code_render = render.main(["--scores", str(scores), "--out", str(document)], today=DATE)
                self.assertEqual((code, code_render), (EXIT_OK, EXIT_OK))
                written = document.read_text(encoding="utf-8", newline="")
        unscored = ("| 1 | No Scores | Film | 2025-06-13 | Netflix |  |",)
        self.assertEqual(
            written, document_text("5 of 8 scored titles pass. 1 titles have no score yet.", FROM_SCORE, unscored)
        )
        self.assertEqual(
            phases(output.getvalue())[5:],
            [
                "[pipelines] entry name=main",
                "[pipelines] step name=read",
                "[pipelines] step name=write",
                "[pipelines] exit name=main",
            ],
        )

    def test_missing_scores_file_fails(self):
        with TemporaryDirectory() as folder:
            code, output, _ = self.run_command(folder, None)
        self.assertEqual(code, EXIT_FAIL)
        self.assertEqual(phases(output), ["[pipelines] entry name=main", "[pipelines] fail name=read"])
        self.assertIn("error=", output)

    def test_scores_file_without_the_verdict_column_fails(self):
        header = "\t".join(score_settings.INPUT_COLUMNS) + "\n"
        with TemporaryDirectory() as folder:
            code, output, _ = self.run_command(folder, header)
        self.assertEqual(code, EXIT_FAIL)
        self.assertIn("verdict", output)

    def test_unknown_option_is_a_usage_error(self):
        with TemporaryDirectory() as folder:
            errors = io.StringIO()
            output = io.StringIO()
            arguments = ["--scores", str(Path(folder) / "scores.tsv"), "--nope"]
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                with self.assertRaises(SystemExit) as raised:
                    render.main(arguments)
            self.assertEqual(raised.exception.code, EXIT_USAGE)
        self.assertEqual(phases(output.getvalue()), ["[pipelines] fail name=arguments"])


if __name__ == "__main__":
    unittest.main()
