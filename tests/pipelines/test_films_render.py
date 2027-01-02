import contextlib
import datetime
import io
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from pipelines.config import films as films_settings
from pipelines.config import score as score_settings
from pipelines.films import catalog, render, score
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
HEAD = ["N", "Title", "Kind", "Released", "On", "IMDb", "Votes", "Critics", "Audience", "Score"]
UNSCORED_HEAD = ["N", "Title", "Kind", "Released", "On", "Missing"]
LISTED = (
    ["1", "Masterpiece", "Film", "2025-06-13", "Netflix", "8.4", "250,000", "92%", "88%", "8.23"],
    ["2", "Night Season S2", "Series", "2025-03-02", "HBO", "8.1", "95,400", "89%", "", "7.87"],
    [
        "3",
        "Twin Shows S2, S3",
        "Animated series",
        "2026-05-04",
        "Disney+",
        "7.7",
        "999 (few)",
        "audience",
        "88%",
        "7.04",
    ],
    ["4", "Anime One", "Anime film", "2025-11-21", "Netflix", "8.0", "1,000", "80%", "85%", "7.57"],
    ["5", "Toon", "Animated film", "2026-07-10", "Peacock", "7.6", "1,000,000", "75%", "81%", "7.10"],
)
UNSCORED_ROWS = (
    ["1", "No Score", "Film", "2025-06-13", "Netflix", "no IMDb rating, no critics score, no audience score"],
)
COUNTS = "5 of 6 scored titles pass. 1 title has no score yet."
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
    ["1", "Masterpiece", "Film", "2025-06-13", "Netflix", "8.4", "250,000", "92%", "88%", "8.23"],
    ["2", "Night Season S2", "Series", "2025-03-02", "Netflix", "8.1", "150,000", "89%", "92%", "7.87"],
    ["3", "Early Hit", "Film", "2026-01-16", "Netflix", "7.6", "2,300 (few)", "85%", "90%", "7.30"],
    ["4", "Strong Watch", "Film", "2025-07-18", "Netflix", "7.5", "200,000", "80%", "85%", "7.09"],
    ["5", "Crowd Pleaser", "Film", "2025-09-05", "Netflix", "7.0", "50,000", "audience", "88%", "6.78"],
    ["6", "Cult / Divisive", "Film", "2025-10-31", "Netflix", "7.8", "40,000", "45%", "60%", "6.39"],
)
FROM_UNSCORED = ["1", "No Scores", "Film", "2025-06-13", "Netflix", ""]
PADDED_COUNTS = "2 of 2 scored titles pass. 1 title has no score yet."
PADDED_TABLES = (
    "| N   | Title      | Kind | Released   | On  | IMDb | Votes     | Critics  | Audience | Score |",
    "| --- | ---------- | ---- | ---------- | --- | ---- | --------- | -------- | -------- | ----- |",
    "| 1   | A          | Film | 2025-06-13 | HBO | 8.4  | 999       | 92%      | 88%      | 8.23  |",
    "| 2   | Long Title | Film | 2025-06-13 | HBO | 8.4  | 1,000,000 | audience | 88%      | 8.23  |",
    "",
    "| N   | Title | Kind | Released   | On      | Missing          |",
    "| --- | ----- | ---- | ---------- | ------- | ---------------- |",
    "| 1   | B     | Film | 2025-06-13 | Netflix | no Wikidata item |",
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
    status: str = "",
) -> dict[str, str]:
    row = dict.fromkeys([*films_settings.OUTPUT_HEADER, *score_settings.SCORE_COLUMNS], "")
    row.update(
        title=title,
        season=season,
        group=group,
        released=released,
        outlet=outlet,
        status=status or ("ok" if verdict != "out" else "out"),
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
    columns = [*films_settings.OUTPUT_HEADER, *score_settings.SCORE_COLUMNS]
    lines = [films_settings.TAB.join(columns)]
    lines += [films_settings.TAB.join(row[column] for column in columns) for row in rows]
    return "".join(line + "\n" for line in lines)


def cells(line: str) -> list[str]:
    texts, current, escaped = [], [], False
    for char in line[2:-2]:
        if escaped:
            escaped = False
        elif char == "\\":
            escaped = True
        elif char == "|":
            texts.append("".join(current))
            current = []
            continue
        current.append(char)
    texts.append("".join(current))
    return texts


def plain(cell: str) -> str:
    text, escaped = [], False
    for char in cell:
        if escaped:
            text.append(char)
            escaped = False
        elif char == "\\":
            escaped = True
        else:
            text.append(char)
    return "".join(text)


def table_blocks(text: str) -> list[list[str]]:
    blocks = text.rstrip("\n").split("\n\n")
    count = next(number for number, block in enumerate(blocks) if " scored titles pass. " in block)
    return [block.split("\n") for block in blocks[count + 1 :]]


def tables(text: str) -> list[list[list[str]]]:
    return [[[cell.strip() for cell in cells(line)] for line in [lines[0], *lines[2:]]] for lines in table_blocks(text)]


def titles(text: str) -> list[list[str]]:
    return [[row[1] for row in table[1:]] for table in tables(text)]


class DocumentTests(unittest.TestCase):
    def test_file_holds_the_4_text_lines_and_the_2_tables(self):
        text = render.document(fixture(), DATE)
        self.assertEqual(text.splitlines()[:7], [HEADING, "", SCOPE, "", SCORE_TEXT, "", COUNTS])
        self.assertEqual(tables(text), [[HEAD, *LISTED], [UNSCORED_HEAD, *UNSCORED_ROWS]])

    def test_every_line_of_both_tables_starts_and_ends_with_a_pipe_and_a_space_and_is_as_long_as_its_head(self):
        for lines in table_blocks(render.document(fixture(), DATE)):
            for line in lines:
                self.assertTrue(line.startswith("| ") and line.endswith(" |"), line)
                self.assertEqual(len(line), len(lines[0]), line)
            self.assertEqual(set(lines[1]), {"|", "-", " "})

    def test_fail_and_out_rows_stay_out_of_both_tables(self):
        text = render.document(fixture(), DATE)
        for title in ("Flop", "Gone Out"):
            self.assertNotIn(title, text)
        self.assertEqual(titles(text), [[row[1] for row in LISTED], [row[1] for row in UNSCORED_ROWS]])

    def test_counts_line_holds_a_different_count_per_verdict(self):
        rows = [scored(f"Pass {number}") for number in range(2)]
        rows += [scored("Few", verdict="low_votes")]
        rows += [scored(f"Fail {number}", verdict="fail", value="3.00") for number in range(3)]
        rows += [scored(f"No Score {number}", verdict="unscored", value="") for number in range(4)]
        rows += [scored(f"Out {number}", verdict="out", value="") for number in range(5)]
        text = render.document(rows, DATE)
        self.assertEqual(text.splitlines()[6], "3 of 6 scored titles pass. 4 titles have no score yet.")
        self.assertEqual([len(table) - 1 for table in tables(text)], [3, 4])

    def test_the_unscored_count_reads_1_title_has_and_0_or_more_titles_have(self):
        endings = ("0 titles have no score yet.", "1 title has no score yet.", "2 titles have no score yet.")
        for number, ending in enumerate(endings):
            with self.subTest(number=number):
                rows = [unscored(f"No Score {index}", "qid") for index in range(number)]
                self.assertEqual(render.document(rows, DATE).splitlines()[6], f"0 of 0 scored titles pass. {ending}")

    def test_a_row_with_the_status_out_stays_out_of_both_tables_and_out_of_the_counts(self):
        out_unscored = scored(
            "Out But Unscored",
            status="out",
            rating="",
            critics="",
            audience="",
            value="",
            verdict="unscored",
            gaps="qid",
        )
        rows = [
            scored("Out But Passing", status="out"),
            out_unscored,
            scored("Masterpiece"),
            unscored("No Score", "qid"),
        ]
        text = render.document(rows, DATE)
        self.assertNotIn("Out But", text)
        self.assertEqual(text.splitlines()[6], "1 of 1 scored titles pass. 1 title has no score yet.")
        self.assertEqual(titles(text), [["Masterpiece"], ["No Score"]])

    def test_document_refuses_a_verdict_outside_the_5_known_names_and_names_the_row(self):
        rows = [scored("Masterpiece"), scored("Unknown Verdict", verdict="maybe", value="7.79")]
        with self.assertRaisesRegex(
            ValueError,
            "^the row 2 titled 'Unknown Verdict' holds the verdict 'maybe'"
            " and needs one of pass, low_votes, fail, unscored, out$",
        ):
            render.document(rows, DATE)

    def test_an_empty_scores_file_keeps_the_table_head(self):
        text = render.document([], DATE)
        self.assertEqual(text.splitlines()[6], "0 of 0 scored titles pass. 0 titles have no score yet.")
        self.assertEqual(tables(text), [[HEAD]])

    def test_the_document_ends_with_a_second_table_of_the_unscored_rows_in_file_order(self):
        rows = [unscored("Missing B", "rt_page"), scored("Masterpiece"), unscored("Missing A", "qid")]
        self.assertEqual(
            tables(render.document(rows, DATE)),
            [
                [HEAD, LISTED[0]],
                [
                    UNSCORED_HEAD,
                    ["1", "Missing B", "Film", "2025-06-13", "Netflix", "no score from the Rotten Tomatoes page"],
                    ["2", "Missing A", "Film", "2025-06-13", "Netflix", "no Wikidata item"],
                ],
            ],
        )

    def test_each_gap_code_prints_its_text_and_an_unknown_code_prints_itself(self):
        words = dict(GAP_WORDS)
        for code in films_settings.GAP_CODES:
            with self.subTest(code=code):
                self.assertEqual(
                    tables(render.document([unscored("No Score", code)], DATE)),
                    [[HEAD], [UNSCORED_HEAD, ["1", "No Score", "Film", "2025-06-13", "Netflix", words[code]]]],
                )
        self.assertEqual(
            tables(render.document([unscored("No Score", "rt_page,zzz|q")], DATE)),
            [
                [HEAD],
                [
                    UNSCORED_HEAD,
                    [
                        "1",
                        "No Score",
                        "Film",
                        "2025-06-13",
                        "Netflix",
                        r"no score from the Rotten Tomatoes page, zzz\|q",
                    ],
                ],
            ],
        )

    def test_no_second_table_appears_when_no_row_is_unscored(self):
        rows = [
            scored("Gone Out", verdict="out", value=""),
            scored("Masterpiece"),
            scored("Flop", rating="5.0", votes="10000", critics="25", audience="40", value="3.54", verdict="fail"),
        ]
        text = render.document(rows, DATE)
        self.assertEqual(text.splitlines()[6], "1 of 2 scored titles pass. 0 titles have no score yet.")
        self.assertEqual(tables(text), [[HEAD, LISTED[0]]])

    def test_an_out_row_stays_out_of_both_tables(self):
        text = render.document([scored("Gone Out", verdict="out", value=""), unscored("No Score", "qid")], DATE)
        self.assertNotIn("Gone Out", text)
        self.assertEqual(
            tables(text),
            [[HEAD], [UNSCORED_HEAD, ["1", "No Score", "Film", "2025-06-13", "Netflix", "no Wikidata item"]]],
        )

    def test_the_date_comes_from_the_parameter(self):
        text = render.document(fixture(), datetime.date(2026, 12, 31))
        self.assertIn("Ratings and scores were read on 2026-12-31 from", text)
        self.assertNotIn("2027-01-01", text)

    def test_the_title_cell_holds_the_seasons_and_the_kind_cell_holds_the_label(self):
        cases = (
            ("", "film", "Masterpiece", "Film"),
            ("1", "series", "Masterpiece S1", "Series"),
            ("2,3", "animated_series", "Masterpiece S2, S3", "Animated series"),
            ("", "animated_film", "Masterpiece", "Animated film"),
            ("", "anime_film", "Masterpiece", "Anime film"),
        )
        for season, group, title, kind in cases:
            with self.subTest(season=season, group=group):
                table = tables(render.document([scored("Masterpiece", group=group, season=season)], DATE))[0]
                self.assertEqual(table[1][1:3], [title, kind])

    def test_the_few_mark_follows_the_verdict_and_not_the_vote_count(self):
        rows = [scored("Tiny", votes="999"), scored("Big", votes="999999", verdict="low_votes")]
        listed = tables(render.document(rows, DATE))[0][1:]
        self.assertEqual([(row[6], row[7]) for row in listed], [("999", "92%"), ("999,999 (few)", "92%")])

    def test_the_critics_cell_reads_audience_on_the_audience_basis(self):
        row = scored("No Critics", critics="", audience="88", basis="audience")
        self.assertEqual(tables(render.document([row], DATE))[0][1][5:], ["8.4", "250,000", "audience", "88%", "8.23"])
        row = scored("No Audience", audience="")
        self.assertEqual(tables(render.document([row], DATE))[0][1][5:], ["8.4", "250,000", "92%", "", "8.23"])

    def test_a_pipe_or_a_line_break_inside_a_cell_cannot_break_the_table(self):
        row = scored("A | B\nC", outlet="X\r\nY", released="2025|06")
        self.assertEqual(
            tables(render.document([row], DATE)),
            [[HEAD, ["1", r"A \| B C", "Film", r"2025\|06", "X Y", "8.4", "250,000", "92%", "88%", "8.23"]]],
        )

    def test_every_backslash_is_doubled_and_every_pipe_is_escaped_in_1_cell(self):
        row = scored(r"Back \| Slash", outlet=r"C:\New", released=r"2025\06")
        table = tables(render.document([row], DATE))[0]
        self.assertEqual(
            table,
            [
                HEAD,
                ["1", r"Back \\\| Slash", "Film", r"2025\\06", r"C:\\New", "8.4", "250,000", "92%", "88%", "8.23"],
            ],
        )
        self.assertEqual([plain(cell) for cell in table[1][1:5]], [r"Back \| Slash", "Film", r"2025\06", r"C:\New"])

    def test_an_asterisk_and_an_underscore_run_at_an_edge_or_beside_punctuation_are_escaped(self):
        cases = (
            ("Thunderbolts*", r"Thunderbolts\*"),
            ("2 * 3 = 6, 4 * 5 = 20", r"2 \* 3 = 6, 4 \* 5 = 20"),
            ("A_B*", r"A_B\*"),
            ("*.txt", r"\*.txt"),
            ("_leading", r"\_leading"),
            ("trailing_", r"trailing\_"),
            ("100%_done", r"100%\_done"),
            ("a _b_ c", r"a \_b\_ c"),
            ("A_B_C", "A_B_C"),
            ("snake_case_name", "snake_case_name"),
            (r"C:\Users\test_name", r"C:\\Users\\test_name"),
        )
        for title, expected in cases:
            with self.subTest(title=title):
                table = tables(render.document([scored(title)], DATE))[0]
                self.assertEqual(table[1][1], expected)
                self.assertEqual(plain(table[1][1]), title)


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
        self.assertEqual(written.splitlines()[:7], [HEADING, "", SCOPE, "", SCORE_TEXT, "", COUNTS])
        self.assertEqual(tables(written), [[HEAD, *LISTED], [UNSCORED_HEAD, *UNSCORED_ROWS]])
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

    def test_every_cell_is_padded_to_its_widest_cell_or_3_and_the_alignment_row_holds_that_width(self):
        wide = scored("Long Title", outlet="HBO", votes="1000000", critics="", basis="audience")
        rows = [scored("A", outlet="HBO", votes="999"), wide, unscored("B", "qid")]
        with TemporaryDirectory() as folder:
            code, _, target = self.run_command(folder, scores_text(rows), today=DATE)
            self.assertEqual(code, EXIT_OK)
            written = target.read_text(encoding="utf-8", newline="")
        self.assertEqual(
            written, "\n".join([HEADING, "", SCOPE, "", SCORE_TEXT, "", PADDED_COUNTS, "", *PADDED_TABLES]) + "\n"
        )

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
        self.assertEqual(written.splitlines()[6], "6 of 8 scored titles pass. 1 title has no score yet.")
        self.assertEqual(tables(written), [[HEAD, *FROM_SCORE], [UNSCORED_HEAD, FROM_UNSCORED]])
        self.assertEqual(
            phases(output.getvalue())[5:],
            [
                "[pipelines] entry name=main",
                "[pipelines] step name=read",
                "[pipelines] step name=write",
                "[pipelines] exit name=main",
            ],
        )

    def test_the_count_line_counts_every_listed_row(self):
        rows = [scored(f"Pass {number}") for number in range(2)] + [scored("Few", verdict="low_votes")]
        with TemporaryDirectory() as folder:
            code, _, target = self.run_command(folder, scores_text(rows), today=DATE)
            self.assertEqual(code, EXIT_OK)
            written = target.read_text(encoding="utf-8", newline="")
        self.assertEqual(written.splitlines()[6], "3 of 3 scored titles pass. 0 titles have no score yet.")
        self.assertEqual(titles(written), [["Pass 0", "Pass 1", "Few"]])

    def test_a_verdict_outside_the_5_known_names_stops_the_command_and_names_the_row(self):
        rows = [scored("Masterpiece"), scored("Unknown Verdict", verdict="maybe", value="7.79")]
        with TemporaryDirectory() as folder:
            code, output, target = self.run_command(folder, scores_text(rows), today=DATE)
            self.assertEqual(code, EXIT_FAIL)
            self.assertFalse(target.exists())
        self.assertEqual(phases(output), ["[pipelines] entry name=main", "[pipelines] fail name=read"])
        self.assertIn(
            "[pipelines] fail name=read error=the row 2 titled 'Unknown Verdict' holds the verdict 'maybe'"
            " and needs one of pass, low_votes, fail, unscored, out\n",
            output,
        )

    def test_the_command_leaves_a_row_with_the_status_out_out_of_the_document_and_counts_it_as_out(self):
        rows = [scored("Out But Passing", status="out"), scored("Masterpiece")]
        with TemporaryDirectory() as folder:
            code, output, target = self.run_command(folder, scores_text(rows), today=DATE)
            self.assertEqual(code, EXIT_OK)
            written = target.read_text(encoding="utf-8", newline="")
        self.assertNotIn("Out But Passing", written)
        self.assertEqual(titles(written), [["Masterpiece"]])
        self.assertIn("rows=2 listed=1 scored=1 unscored=0 out=1", output)

    def test_titles_with_quotes_come_out_of_both_commands_as_written(self):
        titles_with_quotes = ['"Alpha" 2025', '"Beta"', 'Say "Hi"']
        with TemporaryDirectory() as folder:
            source, scores, document = (Path(folder) / name for name in ("ratings.tsv", "scores.tsv", "films.md"))
            catalog.write_table(source, [scored(title) for title in titles_with_quotes], films_settings.OUTPUT_HEADER)
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = score.main(["--ratings", str(source), "--out", str(scores)])
                code_render = render.main(["--scores", str(scores), "--out", str(document)], today=DATE)
                self.assertEqual((code, code_render), (EXIT_OK, EXIT_OK))
                written = document.read_text(encoding="utf-8", newline="")
        self.assertEqual(titles(written), [titles_with_quotes])

    def test_missing_scores_file_fails(self):
        with TemporaryDirectory() as folder:
            code, output, _ = self.run_command(folder, None)
        self.assertEqual(code, EXIT_FAIL)
        self.assertEqual(phases(output), ["[pipelines] entry name=main", "[pipelines] fail name=read"])
        self.assertIn("error=", output)

    def test_scores_file_without_the_verdict_column_fails(self):
        header = "\t".join(films_settings.OUTPUT_HEADER) + "\n"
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
