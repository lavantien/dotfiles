import argparse
import codecs
import contextlib
import io
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from pipelines.config import EXIT_FAIL, EXIT_OK, EXIT_USAGE
from pipelines.config import films as config
from pipelines.films import catalog

TEMP_PREFIX = "dotfiles-films-catalog-"
TAB = "\t"
NEWLINE = "\n"
CRLF = "\r\n"
UTF8 = "utf-8"
HEADER = "title\tseason\tgroup\treleased\toutlet\ttag\twiki\timdb\trt\tsource\tstatus\tnote\n"
NAME = "films.test"
EXIT_FAIL_LINE = "[films] exit name=films.test fail code=1\n"
EXPECTED_TITLES = (
    "Severance",
    "Andor",
    "Paradise",
    "The Last of Us",
    "Common Side Effects",
    "Invincible",
    "X-Men '97",
    "What If...?",
    "Neon Genesis",
    "Superman",
    "Mickey 17",
    "Tron: Ares",
    "Elio",
    "How to Train Your Dragon",
    "ChaO",
)
EXPECTED_COUNTS = {"film": 3, "animated_film": 2, "anime_film": 1, "series": 4, "animated_series": 5}
SUPERMAN = {
    "title": "Superman",
    "season": "",
    "group": "film",
    "released": "2025-01-01",
    "outlet": "Warner Bros.",
    "tag": "Sci-Fi",
    "wiki": "Superman (2025 film)",
    "imdb": "tt5950044",
    "rt": "superman_2025",
    "source": "https://example.com/superman",
    "status": "ok",
    "note": "",
}


def cells(title: str, group: str, released: str, **rest: str) -> tuple[str, ...]:
    values = dict.fromkeys(config.CATALOG_HEADER, "")
    values.update(title=title, group=group, released=released, status="ok")
    values.update(rest)
    return tuple(values[column] for column in config.CATALOG_HEADER)


def edit(base: tuple[str, ...], **changes: str) -> tuple[str, ...]:
    return tuple(changes.get(column, cell) for column, cell in zip(config.CATALOG_HEADER, base, strict=True))


def text(*rows: tuple[str, ...]) -> bytes:
    return (HEADER + "".join(TAB.join(row) + NEWLINE for row in rows)).encode(UTF8)


def parser() -> argparse.ArgumentParser:
    built = argparse.ArgumentParser(prog=NAME)
    built.add_argument("--catalog")
    return built


def folder_of(case: unittest.TestCase, files: dict[str, bytes]) -> Path:
    temp = tempfile.TemporaryDirectory(prefix=TEMP_PREFIX)
    case.addCleanup(temp.cleanup)
    for name, content in files.items():
        (Path(temp.name) / name).write_bytes(content)
    return Path(temp.name)


def failure(case: unittest.TestCase, files: dict[str, bytes]) -> catalog.CatalogError:
    with case.assertRaises(catalog.CatalogError) as caught:
        catalog.load_catalog(folder_of(case, files))
    return caught.exception


A_ROWS = (
    cells(
        "Superman",
        "film",
        "2025-01-01",
        outlet="Warner Bros.",
        tag="Sci-Fi",
        wiki="Superman (2025 film)",
        imdb="tt5950044",
        rt="superman_2025",
        source="https://example.com/superman",
    ),
    cells("Mickey 17", "film", "2025-03-07", outlet="Warner Bros.", tag="Sci-Fi", wiki="Mickey 17 (film)"),
    cells(
        "Tron: Ares",
        "film",
        "2026-12-31",
        outlet="Disney",
        tag="Sci-Fi",
        wiki="Tron: Ares",
        status="out",
        note="delayed",
    ),
    cells("Elio", "animated_film", "2025-06-20", outlet="Disney", tag="Sci-Fi", wiki="Elio (film)"),
    cells(
        "How to Train Your Dragon",
        "animated_film",
        "2025-01",
        outlet="Universal",
        tag="Fantasy",
        wiki="How to Train Your Dragon (2025 film)",
    ),
    cells("ChaO", "anime_film", "2025", outlet="Studio Chizu", tag="Fantasy", wiki="ChaO (film)"),
)
B_ROWS = (
    cells(
        "Severance",
        "series",
        "2025-01-17",
        season="2",
        outlet="Apple TV",
        tag="Sci-Fi",
        wiki="Severance (TV series)",
    ),
    cells(
        "Andor",
        "series",
        "2025-04-22",
        season="2",
        outlet="Disney+",
        tag="Sci-Fi",
        wiki="Andor (TV series)",
        rt="andor",
    ),
    cells(
        "Paradise",
        "series",
        "2025-01-26",
        season="1",
        outlet="Hulu",
        tag="Sci-Fi",
        wiki="Paradise (American TV series)",
    ),
    cells(
        "The Last of Us",
        "series",
        "2025-04-13",
        season="2",
        outlet="HBO",
        tag="Sci-Fi",
        wiki="The Last of Us (TV series)",
    ),
    cells("Common Side Effects", "animated_series", "2025-02", season="1", outlet="Adult Swim", tag="Sci-Fi"),
    cells(
        "Invincible",
        "animated_series",
        "2025-02-06",
        season="3",
        outlet="Prime Video",
        tag="Superhero",
        wiki="Invincible (TV series)",
    ),
    cells(
        "X-Men '97",
        "animated_series",
        "2026",
        season="2,3",
        outlet="Disney+",
        tag="Superhero",
        wiki="X-Men '97",
        rt="x_men_97|s02,s03",
        note="two seasons",
    ),
    cells(
        "What If...?",
        "animated_series",
        "2026-12",
        season="3",
        outlet="Disney+",
        tag="Superhero",
        wiki="What If...? (TV series)",
    ),
    cells(
        "Neon Genesis",
        "animated_series",
        "2026-12-31",
        season="1",
        outlet="Netflix",
        tag="Sci-Fi",
        wiki="Neon Genesis (TV series)",
    ),
)
FILM = cells("Superman", "film", "2025-07-11", outlet="Warner Bros.", tag="Sci-Fi", wiki="Superman (2025 film)")
SERIES = cells(
    "Severance",
    "series",
    "2025-01-17",
    season="2",
    outlet="Apple TV",
    tag="Sci-Fi",
    wiki="Severance (TV series)",
)
SHAPE = "the season cell holds '{}' and needs season numbers as digits joined by a comma"
FORM = "the released cell holds '{}' and needs a date as YYYY-MM-DD, YYYY-MM or YYYY"
CALENDAR = "the released cell holds '{}' and that is not a calendar date"
WINDOW = "the released cell holds '{}' and the date must fall inside 2025-01-01 to 2026-12-31"
RT_CAUSE = "the rt cell holds '{}' and needs an id like superman_2025 with an optional |sNN season mapping"
YEAR = "the released cell holds '{}' and a year alone counts for 2025 or 2026 only"
FORMAT = "the {} cell holds a format character such as a byte order mark or a zero width space"
ZERO_WIDTH_SPACE = "\u200b"
ZERO_WIDTH_JOINER = "\u200d"
SOFT_HYPHEN = "\u00ad"
BYTE_ORDER_MARK = "\ufeff"
COMBINING_ACUTE = "\u0301"
BAD_ROWS = (
    (edit(FILM, title=""), "the title cell is empty"),
    (edit(FILM, season="1"), "the season cell holds '1' and the group film needs an empty season"),
    (
        edit(FILM, group="animated_film", season="2"),
        "the season cell holds '2' and the group animated_film needs an empty season",
    ),
    (
        edit(FILM, group="anime_film", season="1,2"),
        "the season cell holds '1,2' and the group anime_film needs an empty season",
    ),
    (edit(SERIES, season=""), "the season cell is empty and the group series needs the season numbers"),
    (
        edit(SERIES, group="animated_series", season=""),
        "the season cell is empty and the group animated_series needs the season numbers",
    ),
    (edit(SERIES, season="x"), SHAPE.format("x")),
    (edit(SERIES, season="02"), SHAPE.format("02")),
    (edit(SERIES, season="0"), SHAPE.format("0")),
    (edit(SERIES, season="2,"), SHAPE.format("2,")),
    (edit(SERIES, season="2,,3"), SHAPE.format("2,,3")),
    (edit(SERIES, season="2, 3"), SHAPE.format("2, 3")),
    (edit(SERIES, season="2,2"), "the season cell holds the number 2 more than once"),
    (edit(SERIES, season="3,4,3"), "the season cell holds the number 3 more than once"),
    (
        edit(FILM, group="movie"),
        "the group cell holds 'movie' and needs one of film, animated_film, anime_film, series, animated_series",
    ),
    (
        edit(FILM, group=""),
        "the group cell holds '' and needs one of film, animated_film, anime_film, series, animated_series",
    ),
    (edit(FILM, released=""), FORM.format("")),
    (edit(FILM, released="2025-7-11"), FORM.format("2025-7-11")),
    (edit(FILM, released="11-07-2025"), FORM.format("11-07-2025")),
    (edit(FILM, released="2025-13-01"), CALENDAR.format("2025-13-01")),
    (edit(FILM, released="2025-00-10"), CALENDAR.format("2025-00-10")),
    (edit(FILM, released="2025-02-30"), CALENDAR.format("2025-02-30")),
    (edit(FILM, released="2025-06-00"), CALENDAR.format("2025-06-00")),
    (edit(FILM, released="2025-00"), CALENDAR.format("2025-00")),
    (edit(FILM, released="2025-00-00"), CALENDAR.format("2025-00-00")),
    (edit(FILM, released="2026-02-29"), CALENDAR.format("2026-02-29")),
    (edit(FILM, released="2024"), "the released cell holds '2024' and a year alone counts for 2025 or 2026 only"),
    (edit(FILM, released="2027"), "the released cell holds '2027' and a year alone counts for 2025 or 2026 only"),
    (edit(FILM, released="2024-12-31"), WINDOW.format("2024-12-31")),
    (edit(FILM, released="2027-01-01"), WINDOW.format("2027-01-01")),
    (edit(FILM, released="2024-12"), WINDOW.format("2024-12")),
    (edit(FILM, released="2027-01"), WINDOW.format("2027-01")),
    (edit(FILM, outlet=""), "the outlet cell is empty"),
    (edit(FILM, imdb="5950044"), "the imdb cell holds '5950044' and needs an id like tt5950044"),
    (edit(FILM, imdb="tt12345"), "the imdb cell holds 'tt12345' and needs an id like tt5950044"),
    (edit(FILM, imdb="TT5950044"), "the imdb cell holds 'TT5950044' and needs an id like tt5950044"),
    (edit(FILM, rt="superman 2025"), RT_CAUSE.format("superman 2025")),
    (edit(FILM, rt="Superman_2025"), RT_CAUSE.format("Superman_2025")),
    (edit(SERIES, rt="severance|s2"), RT_CAUSE.format("severance|s2")),
    (edit(SERIES, rt="severance|s02,s2"), RT_CAUSE.format("severance|s02,s2")),
    (edit(SERIES, rt="severance|02"), RT_CAUSE.format("severance|02")),
    (edit(SERIES, rt="severance|"), RT_CAUSE.format("severance|")),
    (edit(SERIES, rt="|s02"), RT_CAUSE.format("|s02")),
    (
        edit(SERIES, season="3,4", rt="severance|s02"),
        "the season mapping of the rt cell and the season cell hold different counts, 1 and 2",
    ),
    (
        edit(SERIES, rt="severance|s02,s03"),
        "the season mapping of the rt cell and the season cell hold different counts, 2 and 1",
    ),
    (edit(FILM, rt="superman_2025|s01"), "the rt cell holds a season mapping and the group film takes no season"),
    (
        edit(FILM, source="example.com/superman"),
        "the source cell holds 'example.com/superman' and needs an http or https URL",
    ),
    (edit(FILM, status="maybe"), "the status cell holds 'maybe' and needs ok or out"),
    (edit(FILM, status=""), "the status cell holds '' and needs ok or out"),
    (edit(FILM, tag="Sci-Fi "), "the tag cell starts or ends with a space"),
    (edit(FILM, title=" Superman"), "the title cell starts or ends with a space"),
    (edit(FILM, note="two\rline"), "the note cell holds a line break"),
)


class Load(unittest.TestCase):
    def test_the_rows_follow_the_file_name_order_and_keep_every_cell(self):
        files = {"alpha.tsv": text(*A_ROWS), "Zulu.tsv": text(*B_ROWS)}
        rows = catalog.load_catalog(folder_of(self, files))
        self.assertEqual([row["title"] for row in rows], list(EXPECTED_TITLES))
        self.assertEqual(rows[9], SUPERMAN)
        self.assertEqual((rows[11]["status"], rows[11]["note"]), ("out", "delayed"))
        self.assertEqual(
            (rows[6]["season"], rows[6]["rt"], rows[6]["note"]), ("2,3", "x_men_97|s02,s03", "two seasons")
        )
        self.assertEqual(Counter(row["group"] for row in rows), EXPECTED_COUNTS)
        self.assertEqual(len(set(EXPECTED_COUNTS.values())), len(EXPECTED_COUNTS))

    def test_an_upper_case_suffix_counts_and_other_files_stay_out(self):
        files = {"a.tsv": text(FILM), "b.TSV": text(SERIES), "notes.txt": text(edit(FILM, title=""))}
        rows = catalog.load_catalog(folder_of(self, files))
        self.assertEqual([row["title"] for row in rows], ["Superman", "Severance"])

    def test_crlf_line_ends_and_blank_lines_load_like_lf(self):
        lines = [HEADER.rstrip(NEWLINE), "", TAB.join(FILM), "", TAB.join(SERIES)]
        crlf = "".join(line + CRLF for line in lines).encode(UTF8)
        expected = catalog.load_catalog(folder_of(self, {"a.tsv": text(FILM, SERIES)}))
        self.assertEqual(catalog.load_catalog(folder_of(self, {"a.tsv": crlf})), expected)

    def test_a_bad_row_after_blank_lines_reports_its_line_number(self):
        lines = [HEADER.rstrip(NEWLINE), "", TAB.join(FILM), "", TAB.join(SERIES), TAB.join(edit(FILM, title=""))]
        content = "".join(line + CRLF for line in lines).encode(UTF8)
        error = failure(self, {"a.tsv": content})
        self.assertEqual((error.rows, error.causes), ([6], ["the title cell is empty"]))

    def test_a_byte_order_mark_before_the_header_is_accepted(self):
        content = codecs.BOM_UTF8 + text(*A_ROWS)
        rows = catalog.load_catalog(folder_of(self, {"a.tsv": content}))
        self.assertEqual([row["title"] for row in rows], list(EXPECTED_TITLES[len(B_ROWS) :]))

    def test_a_missing_folder_and_an_empty_folder_fail(self):
        root = folder_of(self, {})
        cases = ((root / "missing", "the file or folder cannot be read: "), (root, "the folder holds no tsv file"))
        for folder, start in cases:
            with self.subTest(folder=folder.name):
                with self.assertRaises(catalog.CatalogError) as caught:
                    catalog.load_catalog(folder)
                error = caught.exception
                self.assertEqual(error.file, folder.as_posix())
                self.assertEqual(error.rows, [None])
                self.assertTrue(error.causes[0].startswith(start), error.causes)

    def test_a_file_in_place_of_the_folder_fails(self):
        root = folder_of(self, {"catalog.tsv": text(FILM)})
        with self.assertRaises(catalog.CatalogError) as caught:
            catalog.load_catalog(root / "catalog.tsv")
        error = caught.exception
        self.assertEqual(error.rows, [None])
        self.assertTrue(error.causes[0].startswith("the file or folder cannot be read: "), error.causes)


class Rows(unittest.TestCase):
    def test_a_bad_cell_names_the_column_and_the_rule(self):
        for row, cause in BAD_ROWS:
            with self.subTest(cause=cause):
                error = failure(self, {"a.tsv": text(row)})
                self.assertTrue(error.file.endswith("/a.tsv"), error.file)
                self.assertEqual((error.rows, error.causes), ([2], [cause]))

    def test_a_row_reports_the_text_causes_and_then_the_value_causes_in_column_order(self):
        row = edit(FILM, tag="Sci-Fi ", title="", released="2024", outlet="", status="maybe")
        error = failure(self, {"a.tsv": text(row)})
        self.assertEqual(
            error.causes,
            [
                "the tag cell starts or ends with a space",
                "the title cell is empty",
                "the released cell holds '2024' and a year alone counts for 2025 or 2026 only",
                "the outlet cell is empty",
                "the status cell holds 'maybe' and needs ok or out",
            ],
        )

    def test_an_empty_tag_cell_loads_for_a_film_and_for_a_series(self):
        for row in (edit(FILM, tag=""), edit(SERIES, tag="")):
            with self.subTest(group=row[2]):
                rows = catalog.load_catalog(folder_of(self, {"a.tsv": text(row)}))
                self.assertEqual([found["tag"] for found in rows], [""])

    def test_an_out_row_loads_with_an_empty_outlet_cell(self):
        outside = edit(FILM, title="Elio", outlet="", status="out", note="no distributor on the list found")
        rows = catalog.load_catalog(folder_of(self, {"a.tsv": text(FILM, outside)}))
        self.assertEqual([(found["status"], found["outlet"]) for found in rows], [("ok", "Warner Bros."), ("out", "")])

    def test_two_rows_with_the_same_title_and_season_in_one_file_are_an_error(self):
        error = failure(self, {"a.tsv": text(FILM, SERIES, edit(FILM, released="2025-07-12"))})
        self.assertEqual(error.rows, [4])
        self.assertEqual(
            error.causes, ["a row with the title Superman and the season '' already exists in a.tsv row 2"]
        )

    def test_two_rows_with_the_same_title_and_season_in_two_files_are_an_error(self):
        files = {"a.tsv": text(SERIES), "b.tsv": text(FILM, SERIES)}
        error = failure(self, files)
        self.assertTrue(error.file.endswith("/b.tsv"), error.file)
        self.assertEqual(error.rows, [3])
        self.assertEqual(
            error.causes, ["a row with the title Severance and the season '2' already exists in a.tsv row 2"]
        )

    def test_the_same_title_with_another_season_is_not_a_duplicate(self):
        other = edit(SERIES, season="3", released="2025-03-07")
        rows = catalog.load_catalog(folder_of(self, {"a.tsv": text(SERIES, other)}))
        self.assertEqual([row["season"] for row in rows], ["2", "3"])

    def test_a_twin_of_a_row_by_case_by_apostrophe_or_by_unicode_form_is_a_duplicate(self):
        lower = edit(FILM, title="superman", released="2025-07-12")
        straight = edit(SERIES, title="X-Men '97")
        curly = edit(SERIES, title="X-Men ’97", released="2025-01-18")
        composed = edit(SERIES, title="Séverance")
        decomposed = f"Se{COMBINING_ACUTE}verance"
        cases = (
            (text(FILM, lower), "superman", "''"),
            (text(straight, curly), "X-Men ’97", "'2'"),
            (text(composed, edit(SERIES, title=decomposed, released="2025-01-18")), decomposed, "'2'"),
        )
        for content, title, season in cases:
            with self.subTest(title=title):
                error = failure(self, {"a.tsv": content})
                self.assertEqual(error.rows, [3])
                self.assertEqual(
                    error.causes,
                    [f"a row with the title {title} and the season {season} already exists in a.tsv row 2"],
                )

    def test_a_title_with_a_typographic_apostrophe_loads_and_keeps_its_text(self):
        title = "Gabby’s Dollhouse"
        rows = catalog.load_catalog(folder_of(self, {"a.tsv": text(edit(FILM, title=title))}))
        self.assertEqual([row["title"] for row in rows], [title])

    def test_a_format_character_in_a_cell_is_refused_with_its_column(self):
        marks = (ZERO_WIDTH_SPACE, ZERO_WIDTH_JOINER, SOFT_HYPHEN, BYTE_ORDER_MARK)
        for mark in marks:
            with self.subTest(mark=f"U+{ord(mark):04X}"):
                error = failure(self, {"a.tsv": text(edit(FILM, title=f"Super{mark}man"))})
                self.assertEqual((error.rows, error.causes), ([2], [FORMAT.format("title")]))

    def test_a_format_character_in_a_later_column_names_that_column(self):
        error = failure(self, {"a.tsv": text(edit(FILM, note=f"part two{ZERO_WIDTH_SPACE}of three"))})
        self.assertEqual((error.rows, error.causes), ([2], [FORMAT.format("note")]))

    def test_a_byte_order_mark_before_a_row_line_is_refused(self):
        content = (HEADER + BYTE_ORDER_MARK + TAB.join(FILM) + NEWLINE).encode(UTF8)
        error = failure(self, {"a.tsv": content})
        self.assertEqual((error.rows, error.causes), ([2], [FORMAT.format("title")]))

    def test_a_year_alone_and_a_year_with_a_month_load(self):
        for released in ("2025", "2026", "2025-06"):
            with self.subTest(released=released):
                rows = catalog.load_catalog(folder_of(self, {"a.tsv": text(edit(FILM, released=released))}))
                self.assertEqual([row["released"] for row in rows], [released])

    def test_a_row_with_2_causes_carries_its_row_number_once_per_cause(self):
        error = failure(self, {"a.tsv": text(FILM, edit(FILM, title="Elio", released="2024", outlet=""))})
        self.assertEqual(error.rows, [3, 3])
        self.assertEqual(error.causes, [YEAR.format("2024"), "the outlet cell is empty"])

    def test_the_catalog_error_is_a_table_error(self):
        self.assertTrue(issubclass(catalog.CatalogError, catalog.TableError))


class Files(unittest.TestCase):
    def test_every_bad_row_of_the_first_failing_file_is_reported_and_the_later_files_are_not(self):
        first = text(
            FILM,
            edit(FILM, title=""),
            SERIES,
            edit(FILM, title="Mickey 17", released="2024-12-31"),
            edit(FILM, title="Elio", outlet=""),
        )
        error = failure(self, {"a.tsv": first, "b.tsv": text(edit(SERIES, season=""))})
        self.assertTrue(error.file.endswith("/a.tsv"), error.file)
        self.assertEqual(error.rows, [3, 5, 6])
        self.assertEqual(
            error.causes,
            [
                "the title cell is empty",
                WINDOW.format("2024-12-31"),
                "the outlet cell is empty",
            ],
        )

    def test_a_wrong_header_fails_at_line_1(self):
        row = TAB.join(FILM) + NEWLINE
        cases = (
            (HEADER.replace("\tgroup\t", "\tkind\t") + row, "column 3 of the header holds 'kind' and needs group"),
            (
                "title\tseason\tgroup\treleased\toutlet\ttag\twiki\timdb\trt\tsource\tstatus\n" + row,
                "column 12 of the header holds '' and needs note",
            ),
        )
        for content, cause in cases:
            with self.subTest(cause=cause):
                error = failure(self, {"a.tsv": content.encode(UTF8)})
                self.assertEqual((error.rows, error.causes), ([1], [cause]))

    def test_a_row_with_more_cells_than_the_header_fails_with_both_counts(self):
        row = TAB.join(FILM + ("extra",))
        error = failure(self, {"a.tsv": (HEADER + row + NEWLINE).encode(UTF8)})
        self.assertEqual((error.rows, error.causes), ([2], ["the cell count of the row is 13 and the header has 12"]))

    def test_a_row_that_omits_its_trailing_empty_cells_loads_with_them_empty(self):
        content = HEADER + TAB.join(FILM[:-1]) + NEWLINE
        rows = catalog.load_catalog(folder_of(self, {"a.tsv": content.encode(UTF8)}))
        self.assertEqual(
            rows,
            [
                {
                    "title": "Superman",
                    "season": "",
                    "group": "film",
                    "released": "2025-07-11",
                    "outlet": "Warner Bros.",
                    "tag": "Sci-Fi",
                    "wiki": "Superman (2025 film)",
                    "imdb": "",
                    "rt": "",
                    "source": "",
                    "status": "ok",
                    "note": "",
                }
            ],
        )

    def test_an_omitted_trailing_cell_counts_as_unknown_in_the_rules(self):
        content = HEADER + TAB.join(FILM[:-5]) + NEWLINE
        error = failure(self, {"a.tsv": content.encode(UTF8)})
        self.assertEqual(error.rows, [2])
        self.assertEqual(error.causes, ["the status cell holds '' and needs ok or out"])

    def test_a_line_that_is_not_utf8_fails_with_its_number(self):
        content = text(FILM, SERIES).replace(b"Severance", b"Severance\xff")
        error = failure(self, {"a.tsv": content})
        self.assertEqual((error.rows, error.causes), ([3], ["the line is not UTF-8"]))


class Tables(unittest.TestCase):
    def test_write_then_read_keeps_the_header_and_the_cells(self):
        temp = tempfile.TemporaryDirectory(prefix=TEMP_PREFIX)
        self.addCleanup(temp.cleanup)
        path = Path(temp.name) / "nested" / "table.tsv"
        rows = [{"a": "1", "b": "x y"}, {"a": "", "b": ""}]
        self.assertEqual(catalog.write_table(path, rows, ("a", "b")), 2)
        self.assertEqual(path.read_bytes(), b"a\tb\n1\tx y\n\t\n")
        self.assertEqual(catalog.parse_table(path, ("a", "b")), [(2, ["1", "x y"]), (3, ["", ""])])

    def test_read_fails_on_another_header_and_pads_a_short_row(self):
        files = {"t.tsv": b"a\tc\n1\t2\n", "p.tsv": b"a\tb\n1\n", "q.tsv": b"a\tb\tc\n1\n\n"}
        error_folder = folder_of(self, files)
        with self.assertRaises(catalog.TableError) as caught:
            catalog.parse_table(error_folder / "t.tsv", ("a", "b"))
        self.assertEqual(
            (caught.exception.rows, caught.exception.causes),
            ([1], ["column 2 of the header holds 'c' and needs b"]),
        )
        self.assertEqual(catalog.parse_table(error_folder / "p.tsv", ("a", "b")), [(2, ["1", ""])])
        self.assertEqual(catalog.parse_table(error_folder / "q.tsv", ("a", "b", "c")), [(2, ["1", "", ""])])

    def test_split_rt_separates_the_id_from_the_season_mapping(self):
        cases = (
            ("", ("", ())),
            ("superman_2025", ("superman_2025", ())),
            ("severance|s02", ("severance", ("s02",))),
            ("x_men_97|s02,s03", ("x_men_97", ("s02", "s03"))),
            ("severance|", ("severance", ("",))),
            ("|s02", ("", ("s02",))),
        )
        for cell, expected in cases:
            with self.subTest(cell=cell):
                self.assertEqual(catalog.split_rt(cell), expected)


class Command(unittest.TestCase):
    def command(self, files: dict[str, bytes]) -> tuple[Path, int, str, str]:
        folder = folder_of(self, files)
        out, errors = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(errors):
            code = catalog.main([config.OPTION_CATALOG, str(folder)])
        return folder, code, out.getvalue(), errors.getvalue()

    def test_main_loads_the_folder_and_prints_the_exit_counts_and_1_line_per_group(self):
        files = {"alpha.tsv": text(*A_ROWS), "Zulu.tsv": text(*B_ROWS)}
        folder, code, printed, errors = self.command(files)
        self.assertEqual(code, EXIT_OK, errors)
        self.assertEqual(
            printed,
            f"[films] entry name=films.catalog argv=--catalog {folder}\n"
            "[films] step name=group group=film rows=3\n"
            "[films] step name=group group=animated_film rows=2\n"
            "[films] step name=group group=anime_film rows=1\n"
            "[films] step name=group group=series rows=4\n"
            "[films] step name=group group=animated_series rows=5\n"
            "[films] exit name=films.catalog ok rows=15 ok=14 out=1\n",
        )
        self.assertEqual(errors, "")

    def test_a_group_without_rows_prints_0_and_an_out_row_counts_as_out(self):
        delayed = edit(FILM, tag="", status="out", note="delayed")
        _, code, printed, errors = self.command({"a.tsv": text(delayed)})
        self.assertEqual(code, EXIT_OK, errors)
        self.assertEqual(
            printed.splitlines()[1:],
            [
                "[films] step name=group group=film rows=1",
                "[films] step name=group group=animated_film rows=0",
                "[films] step name=group group=anime_film rows=0",
                "[films] step name=group group=series rows=0",
                "[films] step name=group group=animated_series rows=0",
                "[films] exit name=films.catalog ok rows=1 ok=0 out=1",
            ],
        )

    def test_a_bad_catalog_exits_1_with_the_row_and_the_cause_and_no_group_line(self):
        folder, code, printed, errors = self.command({"a.tsv": text(FILM, SERIES, edit(FILM, title=""))})
        self.assertEqual(code, EXIT_FAIL)
        self.assertEqual(printed, f"[films] entry name=films.catalog argv=--catalog {folder}\n")
        self.assertEqual(
            errors,
            f"[films] fail name=films.catalog file={(folder / 'a.tsv').as_posix()}"
            " row=4 cause=the title cell is empty\n"
            "[films] exit name=films.catalog fail code=1\n",
        )

    def test_a_row_with_2_causes_prints_2_fail_lines_and_a_later_row_still_prints(self):
        twice = edit(FILM, title="Elio", released="2024", outlet="")
        later = edit(FILM, title="Mickey 17", status="maybe")
        folder, code, printed, errors = self.command({"a.tsv": text(FILM, twice, later)})
        self.assertEqual(code, EXIT_FAIL)
        self.assertEqual(printed, f"[films] entry name=films.catalog argv=--catalog {folder}\n")
        file = (folder / "a.tsv").as_posix()
        self.assertEqual(
            errors,
            f"[films] fail name=films.catalog file={file} row=3 cause={YEAR.format('2024')}\n"
            f"[films] fail name=films.catalog file={file} row=3 cause=the outlet cell is empty\n"
            f"[films] fail name=films.catalog file={file} row=4 cause=the status cell holds 'maybe'"
            " and needs ok or out\n[films] exit name=films.catalog fail code=1\n",
        )


class Run(unittest.TestCase):
    def run_command(self, work, *args: str) -> tuple[int, str, str]:
        out, errors = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(errors):
            code = catalog.run(NAME, parser(), work, list(args))
        return code, out.getvalue(), errors.getvalue()

    def test_run_prints_the_entry_and_the_exit_lines(self):
        code, out, errors = self.run_command(lambda options: "ok rows=3 file=a.tsv", "--catalog", "a b")
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(
            out,
            "[films] entry name=films.test argv=--catalog a b\n[films] exit name=films.test ok rows=3 file=a.tsv\n",
        )
        self.assertEqual(errors, "")

    def test_run_prints_each_bad_row_and_exits_1(self):
        def work(options: argparse.Namespace) -> str:
            raise catalog.TableError("a.tsv", [2, 4], ["the title cell is empty", "the outlet cell is empty"])

        code, out, errors = self.run_command(work)
        self.assertEqual(code, EXIT_FAIL)
        self.assertEqual(out, "[films] entry name=films.test argv=\n")
        self.assertEqual(
            errors,
            "[films] fail name=films.test file=a.tsv row=2 cause=the title cell is empty\n"
            "[films] fail name=films.test file=a.tsv row=4 cause=the outlet cell is empty\n" + EXIT_FAIL_LINE,
        )

    def test_run_prints_a_file_level_cause_without_a_row(self):
        def work(options: argparse.Namespace) -> str:
            raise catalog.TableError("catalog", [None], ["the folder holds no tsv file"])

        code, _, errors = self.run_command(work)
        self.assertEqual(code, EXIT_FAIL)
        self.assertEqual(
            errors,
            "[films] fail name=films.test file=catalog cause=the folder holds no tsv file\n" + EXIT_FAIL_LINE,
        )

    def test_run_prints_a_crash_and_exits_1(self):
        def work(options: argparse.Namespace) -> str:
            raise OSError("down")

        code, out, errors = self.run_command(work)
        self.assertEqual(code, EXIT_FAIL)
        self.assertEqual(out, "[films] entry name=films.test argv=\n")
        self.assertEqual(errors, "[films] fail name=films.test OSError: down\n" + EXIT_FAIL_LINE)

    def test_run_prints_any_other_exception_of_a_step_and_exits_1(self):
        def work(options: argparse.Namespace) -> str:
            raise AttributeError("row has no cell named status")

        code, out, errors = self.run_command(work)
        self.assertEqual(code, EXIT_FAIL)
        self.assertEqual(out, "[films] entry name=films.test argv=\n")
        self.assertEqual(
            errors,
            "[films] fail name=films.test error=AttributeError: row has no cell named status\n" + EXIT_FAIL_LINE,
        )

    def test_run_leaves_a_usage_error_to_argparse(self):
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors), self.assertRaises(SystemExit) as caught:
            catalog.run(NAME, parser(), lambda options: "ok", ["--nope"])
        self.assertEqual(caught.exception.code, EXIT_USAGE)
        self.assertIn("unrecognized arguments", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
