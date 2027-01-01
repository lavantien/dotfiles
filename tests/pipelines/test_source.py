import io
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from pipelines import source
from pipelines.source import Block, Figure, Heading, Listing, PageBreak, Paragraph, Run, SourceError, Table

COVER = "cover.md"
REFERENCES = "references.md"
FIRST = "sections/01.md"
SECOND = "sections/02.md"
EMPTY: dict[str, str | bytes] = {}
COVER_ONLY: dict[str, str | bytes] = {COVER: "title: T\n"}
BASE = {COVER: "title: T\n", REFERENCES: "- a: A\n", FIRST: "# H\n\nText [@a].\n"}
FORMAT_MARKS = "\u200b\u00ad\u200d"
PNG_FORMAT = "PNG"
MARK_CAUSE = (
    "a line that looks like a mark must be exactly \\newpage, \\figure{{file|caption}}, "
    "\\table{{file|caption}} or \\code{{file|function|caption}}"
)
NEW_PAGE_CAUSE = "a newpage line must stand before a heading"
HEADING_CAUSE = "a heading has 1 to 3 marks and a space after them"
CITATION_CAUSE = "citation {text} does not match [@key] or [@key,@key]"
CONTROL_CAUSE = "a control character that an Office file cannot hold"
NO_SEPARATOR_CAUSE = "a line has no : "
CODE_FILE = "import os\n\n\ndef first():\n    return 1\n\n\n@mark\ndef main():\n    return first()\n"
NESTED_CODE = "class A:\n    def go(self):\n        return 1\n\ndef outer():\n    def inner():\n        return 2\n"


def png() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (4, 2), "white").save(buffer, format=PNG_FORMAT)
    return buffer.getvalue()


def line_of(text: str, part: str) -> int:
    return text[: text.index(part)].count("\n") + 1


class PaperFolder(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.paper = Path(self.temp.name) / "paper"

    def write(self, files: dict[str, str | bytes], base: dict[str, str | bytes] = BASE) -> Path:
        for name, data in {**base, **files}.items():
            path = self.paper / name
            path.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(data, bytes):
                path.write_bytes(data)
            else:
                path.write_text(data, encoding="utf-8", newline="\n")
        return self.paper

    def blocks(self, text: str, references: str = "", files: dict[str, str | bytes] | None = None) -> list[Block]:
        merged = {REFERENCES: references, FIRST: text, **(files or {})}
        return source.load_paper(self.write(merged)).blocks

    def refused(
        self,
        files: dict[str, str | bytes],
        file: str,
        line: int,
        cause: str,
        base: dict[str, str | bytes] = BASE,
    ) -> None:
        paper = self.write(files, base)
        with self.assertRaises(SourceError) as caught:
            source.load_paper(paper)
        self.assertEqual(caught.exception.args, (self.paper / file, line, cause))

    def refused_section(
        self,
        text: str,
        line: int,
        cause: str,
        files: dict[str, str | bytes] | None = None,
    ) -> None:
        self.refused({REFERENCES: "", FIRST: text, **(files or {})}, FIRST, line, cause)


class CoverCase(PaperFolder):
    def test_the_cover_holds_each_key_and_value_pair_in_file_order(self):
        paper = self.write({COVER: "title: T\nauthor: A\nplace: P\n"})
        self.assertEqual(source.load_paper(paper).cover, [("title", "T"), ("author", "A"), ("place", "P")])

    def test_a_line_that_ends_with_the_colon_alone_gives_an_empty_value(self):
        paper = self.write({COVER: "title: T\nsubtitle:\n"})
        self.assertEqual(source.load_paper(paper).cover, [("title", "T"), ("subtitle", "")])

    def test_spaces_around_a_cover_key_and_value_do_not_count(self):
        paper = self.write({COVER: "title :   T  \n"})
        self.assertEqual(source.load_paper(paper).cover, [("title", "T")])

    def test_a_cover_key_may_repeat_and_each_pair_keeps_its_place(self):
        paper = self.write({COVER: "line: a\nline: b\n"})
        self.assertEqual(source.load_paper(paper).cover, [("line", "a"), ("line", "b")])

    def test_a_blank_line_and_a_line_of_format_characters_are_skipped(self):
        paper = self.write({COVER: f"title: T\n\n{FORMAT_MARKS}\n \t\n"})
        self.assertEqual(source.load_paper(paper).cover, [("title", "T")])

    def test_a_cover_line_without_a_colon_stops_the_build(self):
        self.refused({COVER: "title: T\nNo colon here\n"}, COVER, 2, NO_SEPARATOR_CAUSE)

    def test_a_cover_line_without_a_space_after_the_colon_stops_the_build(self):
        self.refused({COVER: "title:My paper\n"}, COVER, 1, NO_SEPARATOR_CAUSE)

    def test_a_cover_line_with_no_key_stops_the_build(self):
        for text in (": value", "  : value"):
            with self.subTest(text=text):
                self.refused({COVER: f"title: T\n{text}\n"}, COVER, 2, "a cover line has no key")

    def test_a_value_that_ends_with_a_colon_keeps_its_separator(self):
        paper = self.write({COVER: "time: 10:\n"})
        self.assertEqual(source.load_paper(paper).cover, [("time", "10:")])

    def test_a_missing_cover_file_stops_the_build(self):
        path = self.paper / COVER
        files = {REFERENCES: "", FIRST: "# H\n"}
        self.refused(files, COVER, 0, f"{path} is missing or is not a file", EMPTY)

    def test_a_cover_file_that_holds_no_line_makes_an_empty_cover(self):
        paper = self.write({COVER: ""})
        self.assertEqual(source.load_paper(paper).cover, [])


class ReferencesCase(PaperFolder):
    def test_the_references_hold_each_key_and_its_entry(self):
        paper = self.write({REFERENCES: '- a: A\n- b-2: B, "T"\n', FIRST: "Text [@a] and [@b-2].\n"})
        self.assertEqual(source.load_paper(paper).references, {"a": "A", "b-2": 'B, "T"'})

    def test_a_heading_and_a_blank_line_in_the_references_are_skipped(self):
        paper = self.write({REFERENCES: "# References\n\n- a: A\n"})
        self.assertEqual(source.load_paper(paper).references, {"a": "A"})

    def test_a_reference_line_needs_no_bullet(self):
        paper = self.write({REFERENCES: "a: A\n"})
        self.assertEqual(source.load_paper(paper).references, {"a": "A"})

    def test_a_reference_line_without_a_colon_stops_the_build(self):
        self.refused({REFERENCES: "- a: A\nNo colon here\n"}, REFERENCES, 2, NO_SEPARATOR_CAUSE)

    def test_an_empty_entry_stops_the_build(self):
        for text in ("- a:", "- a: "):
            with self.subTest(text=text):
                self.refused({REFERENCES: f"{text}\n"}, REFERENCES, 1, NO_SEPARATOR_CAUSE)

    def test_a_reference_key_holds_lowercase_letters_digits_and_hyphens_only(self):
        for key in ("A", "a_b", "a b", "a.b", "é"):
            with self.subTest(key=key):
                self.refused({REFERENCES: f"- {key}: A\n"}, REFERENCES, 1, f"bad reference key {key}")

    def test_a_reference_line_with_no_key_stops_the_build(self):
        self.refused({REFERENCES: "- : A\n"}, REFERENCES, 1, "bad reference key ")

    def test_spaces_around_a_reference_key_do_not_count(self):
        paper = self.write({REFERENCES: "-  a : A\n"})
        self.assertEqual(source.load_paper(paper).references, {"a": "A"})

    def test_a_reference_key_that_repeats_stops_the_build(self):
        self.refused({REFERENCES: "- a: A\n- b: B\n- a: C\n"}, REFERENCES, 3, "duplicate reference key a")

    def test_an_entry_with_an_unpaired_quote_stops_the_build(self):
        self.refused({REFERENCES: '- a: A\n- b: He said "hello\n'}, REFERENCES, 2, "unpaired quote")

    def test_an_entry_with_an_unpaired_bold_mark_stops_the_build(self):
        self.refused({REFERENCES: "- a: A\n- b: **bold\n"}, REFERENCES, 2, "unpaired bold")

    def test_an_entry_with_a_citation_stops_the_build(self):
        files = {REFERENCES: "- a: A\n- b: See [@a]\n"}
        self.refused(files, REFERENCES, 2, "a reference entry holds no citation")

    def test_a_missing_references_file_stops_the_build(self):
        path = self.paper / REFERENCES
        self.refused({FIRST: "# H\n"}, REFERENCES, 0, f"{path} is missing or is not a file", COVER_ONLY)


class SectionCase(PaperFolder):
    def test_section_files_are_read_in_file_name_order(self):
        files = {FIRST: "# One\n", SECOND: "# Two\n", "sections/10.md": "# Ten\n", "sections/9.md": "# Nine\n"}
        self.write({REFERENCES: "", **files})
        blocks = source.load_paper(self.paper).blocks
        self.assertEqual(blocks, [Heading(1, "One"), Heading(1, "Two"), Heading(1, "Ten"), Heading(1, "Nine")])

    def test_file_names_are_sorted_without_regard_to_letter_case(self):
        files = {"sections/B.md": "# Upper\n", "sections/a.md": "# lower\n"}
        self.write({REFERENCES: "", **files}, COVER_ONLY)
        blocks = source.load_paper(self.paper).blocks
        self.assertEqual(blocks, [Heading(1, "lower"), Heading(1, "Upper")])

    def test_a_file_of_another_type_is_no_section_file(self):
        files = {"sections/notes.txt": "# Not a section\n", "sections/01.md.bak": "# Not a section\n"}
        self.assertEqual(self.blocks("# One\n", files=files), [Heading(1, "One")])

    def test_a_paper_without_a_section_file_stops_the_build(self):
        folder = self.paper / "sections"
        self.refused({REFERENCES: ""}, "sections", 0, f"{folder} holds no section file", COVER_ONLY)

    def test_a_line_with_1_to_3_marks_and_a_space_is_a_heading_of_that_level(self):
        blocks = self.blocks("# One\n## Two\n### Three\n")
        self.assertEqual(blocks, [Heading(1, "One"), Heading(2, "Two"), Heading(3, "Three")])

    def test_the_text_after_the_heading_marks_is_stripped(self):
        self.assertEqual(self.blocks("#  One  \n"), [Heading(1, "One")])

    def test_a_heading_holds_its_marks_as_text(self):
        self.assertEqual(self.blocks("# Use ** and [@a]\n"), [Heading(1, "Use ** and [@a]")])

    def test_any_other_line_that_starts_with_a_hash_stops_the_build(self):
        for text in ("#### Four", "#Five", "##\tTwo", "#"):
            with self.subTest(text=text):
                self.refused_section(text, 1, HEADING_CAUSE)

    def test_lines_between_2_blank_lines_form_1_paragraph_joined_by_spaces(self):
        blocks = self.blocks("First line\nsecond line\n\nThird\n")
        expected = [Paragraph((Run("First line second line"),)), Paragraph((Run("Third"),))]
        self.assertEqual(blocks, expected)

    def test_a_heading_ends_a_paragraph(self):
        blocks = self.blocks("Text\n# H\nMore\n")
        expected = [Paragraph((Run("Text"),)), Heading(1, "H"), Paragraph((Run("More"),))]
        self.assertEqual(blocks, expected)

    def test_a_line_of_format_characters_is_blank_in_a_section(self):
        blocks = self.blocks("a\n\u200b\ufeff\nb\n")
        expected = [Paragraph((Run("a"),)), Paragraph((Run("b"),))]
        self.assertEqual(blocks, expected)

    def test_a_line_of_spaces_and_tabs_is_blank_in_a_section(self):
        blocks = self.blocks("a\n \t\nb\n")
        expected = [Paragraph((Run("a"),)), Paragraph((Run("b"),))]
        self.assertEqual(blocks, expected)

    def test_text_between_straight_double_quotes_prints_in_italics_with_the_quotes(self):
        blocks = self.blocks('He said "hello" today.\n')
        expected = Paragraph((Run("He said "), Run('"hello"', italic=True), Run(" today.")))
        self.assertEqual(blocks, [expected])

    def test_text_between_double_asterisks_prints_in_bold(self):
        blocks = self.blocks("It is **very** big.\n")
        self.assertEqual(blocks, [Paragraph((Run("It is "), Run("very", bold=True), Run(" big.")))])

    def test_bold_and_italic_combine_in_1_run(self):
        blocks = self.blocks('**"both"**\n')
        self.assertEqual(blocks, [Paragraph((Run('"both"', italic=True, bold=True),))])

    def test_a_quote_may_open_on_1_line_and_close_on_the_next(self):
        blocks = self.blocks('He said "hello\nthere" now\n')
        expected = Paragraph((Run("He said "), Run('"hello there"', italic=True), Run(" now")))
        self.assertEqual(blocks, [expected])

    def test_a_quote_that_never_closes_stops_the_build_at_the_line_of_the_quote(self):
        text = 'First line\nHe said "hello\nmore text\n'
        self.refused_section(text, line_of(text, '"hello'), "unpaired quote")

    def test_a_bold_mark_that_never_closes_stops_the_build_at_its_line(self):
        text = "First line\na **b\n"
        self.refused_section(text, line_of(text, "**"), "unpaired bold")

    def test_a_citation_holds_1_or_2_keys_and_prints_their_numbers(self):
        blocks = self.blocks("Text [@a] and [@b,@c].\n", "- a: A\n- b: B\n- c: C\n")
        expected = Paragraph((Run("Text "), Run("[1]"), Run(" and "), Run("[2, 3]"), Run(".")))
        self.assertEqual(blocks, [expected])

    def test_a_citation_that_does_not_match_stops_the_build(self):
        rows = (
            ("x [@A] y", "[@A]"),
            ("x [@a b] y", "[@a b]"),
            ("x [@] y", "[@]"),
            ("x [@a, b] y", "[@a, b]"),
            ("x [@a,@b,c] y", "[@a,@b,c]"),
            ("x [@a,@B] y", "[@a,@B]"),
            ("x [@", "[@"),
        )
        for text, bad in rows:
            with self.subTest(text=text):
                self.refused_section(text, 1, CITATION_CAUSE.format(text=bad))

    def test_a_very_long_paragraph_line_builds_1_paragraph(self):
        long = "x" * 100000
        blocks = self.blocks(f"{long}\n{long} [@a]\n", "- a: A\n")
        expected = Paragraph((Run(f"{long} {long} "), Run("[1]")))
        self.assertEqual(blocks, [expected])


class NewPageCase(PaperFolder):
    def test_a_newpage_line_before_a_heading_makes_a_page_break_block(self):
        blocks = self.blocks("# A\n\\newpage\n# B\n")
        expected = [Heading(1, "A"), PageBreak(self.paper / FIRST, 2), Heading(1, "B")]
        self.assertEqual(blocks, expected)

    def test_blank_lines_between_the_mark_and_the_heading_do_not_count(self):
        blocks = self.blocks("# A\n\\newpage\n\n\n# B\n")
        self.assertEqual(blocks, [Heading(1, "A"), PageBreak(self.paper / FIRST, 2), Heading(1, "B")])

    def test_spaces_and_format_characters_do_not_count_on_the_mark_line(self):
        blocks = self.blocks(f"# A\n \t{FORMAT_MARKS}\\newpage{FORMAT_MARKS} \n# B\n")
        self.assertEqual(blocks, [Heading(1, "A"), PageBreak(self.paper / FIRST, 2), Heading(1, "B")])

    def test_a_newpage_line_at_the_end_of_the_last_section_file_is_kept(self):
        blocks = self.blocks("# A\n\\newpage\n")
        self.assertEqual(blocks, [Heading(1, "A"), PageBreak(self.paper / FIRST, 2)])

    def test_a_newpage_line_at_the_end_of_1_file_may_stand_before_the_heading_of_the_next_file(self):
        files = {REFERENCES: "", FIRST: "# A\n\\newpage\n", SECOND: "# B\n"}
        blocks = source.load_paper(self.write(files)).blocks
        expected = [Heading(1, "A"), PageBreak(self.paper / FIRST, 2), Heading(1, "B")]
        self.assertEqual(blocks, expected)

    def test_a_newpage_line_that_is_not_followed_by_a_heading_stops_the_build(self):
        text = "# A\n\\newpage\n\nText\n"
        self.refused_section(text, line_of(text, "\\newpage"), NEW_PAGE_CAUSE)

    def test_a_newpage_line_at_the_end_of_1_file_must_stand_before_the_heading_of_the_next_file(self):
        files = {REFERENCES: "", FIRST: "# A\n\\newpage\n", SECOND: "Text\n"}
        self.refused(files, FIRST, 2, NEW_PAGE_CAUSE)

    def test_a_newpage_line_before_a_figure_mark_stops_the_build(self):
        text = "# A\n\\newpage\n\\figure{chart.png|Sales}\n"
        self.refused_section(text, 2, NEW_PAGE_CAUSE, {"chart.png": png()})

    def test_a_newpage_line_followed_by_another_newpage_line_stops_the_build(self):
        text = "# A\n\\newpage\n\\newpage\n# B\n"
        self.refused_section(text, 2, NEW_PAGE_CAUSE)

    def test_a_line_that_looks_like_the_mark_stops_the_build(self):
        fullwidth = "\N{FULLWIDTH REVERSE SOLIDUS}"
        rows = (
            r"\newpage extra",
            r"\NEWPAGE",
            r"\new page",
            r"use \newpage here",
            "a Newpages list",
            "\\",
            r"\alpha",
            f"{fullwidth}newpage",
            f"{fullwidth}table{{x|y}}",
            r"# The \newpage mark",
            r"\newpagee",
        )
        for text in rows:
            with self.subTest(text=text):
                self.refused_section(text, 1, MARK_CAUSE)

    def test_a_word_that_holds_newpage_in_1_paragraph_stops_the_build_at_its_line(self):
        text = "First\n# H\nThe NEWPAGE command\n"
        self.refused_section(text, 3, MARK_CAUSE)


class MarkCase(PaperFolder):
    def test_a_figure_mark_names_a_picture_and_its_caption(self):
        blocks = self.blocks("\\figure{chart.png|Sales chart}\n", files={"chart.png": png()})
        self.assertEqual(blocks, [Figure((self.paper / "chart.png").resolve(), "Sales chart")])

    def test_a_table_mark_names_a_csv_file_and_holds_its_header_and_rows(self):
        files = {"data.csv": "name,total\nx,1\ny,2\n"}
        blocks = self.blocks("\\table{data.csv|Results}\n", files=files)
        path = (self.paper / "data.csv").resolve()
        self.assertEqual(blocks, [Table(path, "Results", ("name", "total"), (("x", "1"), ("y", "2")))])

    def test_format_characters_before_a_mark_do_not_count(self):
        blocks = self.blocks(f"{FORMAT_MARKS}\\table{{data.csv|Results}}\n", files={"data.csv": "a,b\n"})
        self.assertIsInstance(blocks[0], Table)

    def test_a_table_mark_reads_a_tsv_file_with_the_tab_delimiter(self):
        files = {"data.tsv": "name\ttotal\nx y\t1\n"}
        blocks = self.blocks("\\table{data.tsv|Results}\n", files=files)
        table = blocks[0]
        self.assertIsInstance(table, Table)
        self.assertEqual((table.header, table.rows), (("name", "total"), (("x y", "1"),)))

    def test_a_table_keeps_quoted_cells_with_commas_and_line_breaks(self):
        files = {"data.csv": '"a,b",c\n"line\nbreak",2\n'}
        blocks = self.blocks("\\table{data.csv|Results}\n", files=files)
        table = blocks[0]
        self.assertIsInstance(table, Table)
        self.assertEqual((table.header, table.rows), (("a,b", "c"), (("line\nbreak", "2"),)))

    def test_a_table_of_1_header_row_holds_no_row(self):
        blocks = self.blocks("\\table{data.csv|Results}\n", files={"data.csv": "a,b\n"})
        table = blocks[0]
        self.assertIsInstance(table, Table)
        self.assertEqual((table.header, table.rows), (("a", "b"), ()))

    def test_the_spaces_around_the_fields_of_a_mark_do_not_count(self):
        blocks = self.blocks("\\table{  data.csv |  Results  }\n", files={"data.csv": "a,b\n"})
        table = blocks[0]
        self.assertIsInstance(table, Table)
        self.assertEqual((table.path, table.caption), ((self.paper / "data.csv").resolve(), "Results"))

    def test_a_code_mark_holds_the_lines_of_1_function_with_its_decorators(self):
        blocks = self.blocks("\\code{run.py|main|The entry point}\n", files={"run.py": CODE_FILE})
        path = (self.paper / "run.py").resolve()
        lines = ("@mark", "def main():", "    return first()")
        self.assertEqual(blocks, [Listing(path, "main", "The entry point", lines)])

    def test_a_code_mark_with_an_empty_function_name_holds_the_whole_file(self):
        blocks = self.blocks("\\code{run.py||Whole file}\n", files={"run.py": CODE_FILE})
        expected = tuple(CODE_FILE.split("\n")[:-1])
        self.assertEqual(blocks, [Listing((self.paper / "run.py").resolve(), "", "Whole file", expected)])

    def test_a_code_mark_finds_a_method_by_its_class_and_a_nested_function(self):
        text = "\\code{run.py|A.go|Method}\n\\code{run.py|outer.inner|Nested}\n"
        blocks = self.blocks(text, files={"run.py": NESTED_CODE})
        path = (self.paper / "run.py").resolve()
        expected = [
            Listing(path, "A.go", "Method", ("    def go(self):", "        return 1")),
            Listing(path, "outer.inner", "Nested", ("    def inner():", "        return 2")),
        ]
        self.assertEqual(blocks, expected)

    def test_a_mark_that_names_a_missing_file_stops_the_build_with_its_file_and_line(self):
        text = "# H\n\\figure{missing.png|Sales}\n"
        path = (self.paper / "missing.png").resolve()
        self.refused_section(text, 2, f"{path} is missing or is not a file")

    def test_a_mark_that_names_a_file_outside_the_paper_folder_stops_the_build(self):
        outside = self.paper.parent / "outside.png"
        outside.write_bytes(png())
        text = "\\figure{../outside.png|Sales}\n"
        self.refused_section(text, 1, f"{outside.resolve()} is outside the paper folder")

    def test_a_mark_that_names_the_paper_folder_itself_stops_the_build(self):
        text = "\\figure{.|Sales}\n"
        self.refused_section(text, 1, f"{self.paper.resolve()} is missing or is not a file")

    def test_a_mark_that_names_a_missing_function_stops_the_build_with_its_file_and_line(self):
        path = (self.paper / "run.py").resolve()
        files = {"run.py": CODE_FILE}
        self.refused_section("\\code{run.py|missing|Caption}\n", 1, f"{path} holds no definition named missing", files)

    def test_a_function_name_that_matches_2_definitions_stops_the_build(self):
        code = "class A:\n    def go(self):\n        pass\n\nclass B:\n    def go(self):\n        pass\n"
        path = (self.paper / "run.py").resolve()
        self.refused_section("\\code{run.py|go|Caption}\n", 1, f"{path} holds 2 definitions named go", {"run.py": code})

    def test_a_code_file_that_does_not_parse_as_python_stops_the_build(self):
        path = (self.paper / "run.py").resolve()
        self.refused_section(
            "\\code{run.py|main|Caption}\n",
            1,
            f"{path}:1: the file does not parse as Python",
            {"run.py": "def main(:\n    pass\n"},
        )

    def test_a_code_file_that_nests_deeper_than_the_parser_reads_stops_the_build(self):
        path = (self.paper / "run.py").resolve()
        self.refused_section(
            "\\code{run.py|main|Caption}\n",
            1,
            f"{path}:1: the file does not parse as Python",
            {"run.py": "(" * 300 + ")" * 300 + "\n"},
        )

    def test_a_code_file_that_does_not_parse_names_the_line_of_the_error(self):
        path = (self.paper / "run.py").resolve()
        files = {"run.py": "def ok():\n    pass\n\ndef bad(:\n    pass\n"}
        self.refused_section("\\code{run.py|ok|Caption}\n", 1, f"{path}:4: the file does not parse as Python", files)

    def test_a_table_file_of_another_type_stops_the_build(self):
        path = (self.paper / "data.txt").resolve()
        self.refused_section(
            "\\table{data.txt|Results}\n", 1, f"{path} is not a csv or a tsv file", {"data.txt": "a\tb\n"}
        )

    def test_an_empty_table_file_stops_the_build(self):
        path = (self.paper / "data.csv").resolve()
        self.refused_section("\\table{data.csv|Results}\n", 1, f"{path} holds no header line", {"data.csv": ""})

    def test_a_table_row_with_another_cell_count_stops_the_build(self):
        path = (self.paper / "data.csv").resolve()
        self.refused_section(
            "\\table{data.csv|Results}\n",
            1,
            f"{path}:2: a row holds 2 cells, the header holds 3",
            {"data.csv": "a,b,c\n1,2\n"},
        )

    def test_a_table_cell_with_a_control_character_stops_the_build(self):
        path = (self.paper / "data.csv").resolve()
        self.refused_section(
            "\\table{data.csv|Results}\n", 1, f"{path}:2: {CONTROL_CAUSE}", {"data.csv": "a,b\n1,\x01\n"}
        )

    def test_a_table_file_that_is_not_utf8_stops_the_build(self):
        path = (self.paper / "data.csv").resolve()
        self.refused_section(
            "\\table{data.csv|Results}\n", 1, f"{path} is not UTF-8 at byte 6", {"data.csv": b"a,b\n1,\xff\n"}
        )

    def test_a_table_cell_that_the_csv_reader_refuses_stops_the_build(self):
        path = (self.paper / "data.csv").resolve()
        files = {"data.csv": f"a,b\n1,{'x' * 131073}\n"}
        paper = self.write({REFERENCES: "", FIRST: "\\table{data.csv|Results}\n", **files})
        with self.assertRaises(SourceError) as caught:
            source.load_paper(paper)
        error = caught.exception
        self.assertEqual((error.file, error.line), (paper / FIRST, 1))
        self.assertTrue(error.cause.startswith(f"{path}: field larger than field limit"), error.cause)

    def test_a_mark_with_a_missing_field_stops_the_build(self):
        needs = "a file, a function name that may be empty and a caption"
        rows = (
            (r"\table{data.csv}", "the table mark needs a file and a caption"),
            (r"\table{|Results}", "the table mark needs a file and a caption"),
            (r"\table{data.csv|}", "the table mark needs a file and a caption"),
            (r"\figure{}", "the figure mark needs a file and a caption"),
            (r"\code{run.py|main}", f"the code mark needs {needs}"),
        )
        for text, cause in rows:
            with self.subTest(text=text):
                self.refused_section(text, 1, cause)

    def test_a_caption_that_holds_a_citation_stops_the_build(self):
        self.refused_section("\\table{data.csv|See [@a]}\n", 1, "a caption holds no citation")

    def test_an_unknown_mark_stops_the_build(self):
        self.refused_section(r"\audio{a.mp3|Sound}" + "\n", 1, MARK_CAUSE)

    def test_a_mark_line_ends_the_paragraph_before_it(self):
        blocks = self.blocks("Text\n\\figure{chart.png|Sales}\n", files={"chart.png": png()})
        expected = [Paragraph((Run("Text"),)), Figure((self.paper / "chart.png").resolve(), "Sales")]
        self.assertEqual(blocks, expected)

    def test_a_picture_that_word_does_not_read_stops_the_build_with_its_file_and_line(self):
        path = (self.paper / "chart.png").resolve()
        files = {"chart.png": b"not a picture"}
        self.refused_section("\\figure{chart.png|Sales}\n", 1, f"{path} is not a picture that Word reads", files)


class CitationCase(PaperFolder):
    def test_numbers_follow_the_order_of_the_first_citation(self):
        files = {REFERENCES: "- b: B\n- a: A\n", FIRST: "[@b] then [@a] then [@b] again.\n"}
        paper = source.load_paper(self.write(files))
        runs = tuple(run.text for run in paper.blocks[0].items)
        numbers = {"b": 1, "a": 2}
        texts = ("[1]", " then ", "[2]", " then ", "[1]", " again.")
        self.assertEqual((paper.numbers, runs), (numbers, texts))

    def test_a_citation_of_2_keys_prints_both_numbers_in_rising_order_without_repeats(self):
        files = {REFERENCES: "- a: A\n- b: B\n", FIRST: "[@b,@a] and [@a,@a].\n"}
        paper = source.load_paper(self.write(files))
        runs = tuple(run.text for run in paper.blocks[0].items)
        self.assertEqual((paper.numbers, runs), ({"b": 1, "a": 2}, ("[1, 2]", " and ", "[2]", ".")))

    def test_keys_of_1_citation_are_numbered_in_their_written_order(self):
        files = {REFERENCES: "- a: A\n- b: B\n", FIRST: "[@a,@b] then [@b]\n"}
        self.assertEqual(source.load_paper(self.write(files)).numbers, {"a": 1, "b": 2})

    def test_a_citation_of_2_keys_prints_the_smaller_number_first_beyond_9(self):
        references = "".join(f"- k{number}: E{number}\n" for number in range(1, 11))
        files = {
            REFERENCES: references,
            FIRST: "[@k1][@k2][@k3][@k4][@k5][@k6][@k7][@k8][@k9][@k10] then [@k10,@k3].\n",
        }
        paper = source.load_paper(self.write(files))
        expected = tuple(f"[{number}]" for number in range(1, 11)) + (" then ", "[3, 10]", ".")
        self.assertEqual(tuple(run.text for run in paper.blocks[0].items), expected)

    def test_citations_are_numbered_across_section_files_in_file_order(self):
        files = {REFERENCES: "- a: A\n- c: C\n", FIRST: "[@c]\n", SECOND: "[@a]\n"}
        self.assertEqual(source.load_paper(self.write(files)).numbers, {"c": 1, "a": 2})

    def test_an_unknown_key_stops_the_build_before_an_uncited_reference_is_reported(self):
        files = {REFERENCES: "- a: A\n- b: B\n", FIRST: "[@zz]\n"}
        self.refused(files, FIRST, 1, "unknown reference key zz")

    def test_an_unknown_key_names_the_first_unknown_key_of_the_text(self):
        files = {REFERENCES: "- a: A\n", FIRST: "[@y]\n", SECOND: "[@x]\n"}
        self.refused(files, FIRST, 1, "unknown reference key y")

    def test_a_reference_that_no_text_cites_stops_the_build(self):
        files = {REFERENCES: "- a: A\n- b: B\n- c: C\n", FIRST: "[@a] and [@c].\n"}
        self.refused(files, REFERENCES, 0, "uncited reference b")

    def test_uncited_references_are_named_in_file_order(self):
        files = {REFERENCES: "- a: A\n- b: B\n- c: C\n", FIRST: "[@b].\n"}
        self.refused(files, REFERENCES, 0, "uncited reference a, uncited reference c")

    def test_a_paper_without_citations_and_without_references_builds(self):
        paper = self.write({REFERENCES: "", FIRST: "# H\n\nText.\n"})
        self.assertEqual(source.load_paper(paper).numbers, {})


class LogoCase(PaperFolder):
    def test_the_logo_key_names_a_picture_inside_the_paper_folder(self):
        paper = self.write({COVER: "title: T\nlogo: logo.png\n", "logo.png": png()})
        self.assertEqual(source.load_paper(paper).logo, (self.paper / "logo.png").resolve())

    def test_the_logo_stays_in_the_cover_pairs(self):
        paper = self.write({COVER: "title: T\nlogo: logo.png\n", "logo.png": png()})
        self.assertEqual(source.load_paper(paper).cover, [("title", "T"), ("logo", "logo.png")])

    def test_an_empty_logo_value_and_a_missing_logo_key_add_no_logo(self):
        for cover in ("title: T\nlogo:\n", "title: T\n"):
            with self.subTest(cover=cover):
                paper = self.write({COVER: cover})
                self.assertIsNone(source.load_paper(paper).logo)

    def test_the_first_logo_line_names_the_picture(self):
        files = {COVER: "logo: a.png\nlogo: b.png\n", "a.png": png()}
        paper = self.write(files)
        self.assertEqual(source.load_paper(paper).logo, (self.paper / "a.png").resolve())

    def test_a_logo_that_is_missing_stops_the_build_at_its_line(self):
        text = "title: T\nlogo: logo.png\n"
        path = (self.paper / "logo.png").resolve()
        self.refused({COVER: text}, COVER, 2, f"{path} is missing or is not a file")

    def test_a_logo_outside_the_paper_folder_stops_the_build(self):
        text = "title: T\nlogo: ../logo.png\n"
        path = (self.paper.parent / "logo.png").resolve()
        self.refused({COVER: text}, COVER, 2, f"{path} is outside the paper folder")

    def test_a_logo_that_word_does_not_read_stops_the_build_at_its_line(self):
        text = "logo: logo.png\n"
        path = (self.paper / "logo.png").resolve()
        files = {COVER: text, "logo.png": b"not a picture"}
        self.refused(files, COVER, 1, f"{path} is not a picture that Word reads")


class FileCase(PaperFolder):
    def test_a_missing_paper_folder_stops_the_build(self):
        with self.assertRaises(SourceError) as caught:
            source.load_paper(self.paper)
        self.assertEqual(caught.exception.args, (self.paper, 0, f"{self.paper} is missing or is not a folder"))

    def test_a_file_that_is_not_utf8_stops_the_build_at_its_byte(self):
        path = self.paper / COVER
        self.refused({COVER: b"title: T\xe9\n"}, COVER, 0, f"{path} is not UTF-8 at byte 8")

    def test_a_byte_order_mark_at_the_start_of_a_file_is_no_text(self):
        paper = self.write({COVER: b"\xef\xbb\xbftitle: T\n"})
        self.assertEqual(source.load_paper(paper).cover, [("title", "T")])

    def test_bytes_that_are_not_utf8_may_be_read_with_replacement(self):
        paper = self.write({COVER: b"title: T\xe9\n"})
        self.assertEqual(source.load_paper(paper, "replace").cover, [("title", "T\ufffd")])

    def test_a_control_character_in_any_file_stops_the_build_with_its_file_and_line(self):
        rows = ((COVER, "title: T\x01\n", 1), (REFERENCES, "- a: A\n- b: B\x02\n", 2), (FIRST, "# H\n\nText\x1f.\n", 3))
        for file, text, line in rows:
            with self.subTest(file=file):
                self.refused({file: text}, file, line, CONTROL_CAUSE)

    def test_every_control_character_that_a_docx_cannot_hold_stops_the_build(self):
        codes = (0x00, 0x08, 0x0B, 0x0C, 0x0E, 0x1F, 0xFFFE, 0xFFFF)
        for code in codes:
            with self.subTest(code=code):
                self.refused_section(f"Text {chr(code)}.\n", 1, CONTROL_CAUSE)

    def test_a_tab_a_line_feed_a_carriage_return_and_the_delete_character_pass(self):
        blocks = self.blocks("# H\n\na\tb\x7f\r\nc\r\n")
        self.assertEqual(blocks, [Heading(1, "H"), Paragraph((Run("a\tb\x7f c"),))])

    def test_an_unreadable_file_stops_the_build_with_its_path(self):
        path = self.paper / COVER
        self.write({REFERENCES: "", FIRST: "# H\n"})
        path.unlink()
        path.mkdir()
        with self.assertRaises(SourceError) as caught:
            source.load_paper(self.paper)
        error = caught.exception
        self.assertEqual((error.file, error.line), (path, 0))
        self.assertTrue(error.cause.startswith(f"{path} cannot be read: "), error.cause)


class SourceErrorCase(unittest.TestCase):
    def test_the_error_names_its_file_its_line_and_its_cause(self):
        place = Path("a") / "cover.md"
        self.assertEqual(str(SourceError(place, 2, "unpaired quote")), f"{place}:2: unpaired quote")

    def test_an_error_of_a_whole_file_names_no_line(self):
        place = Path("a") / "cover.md"
        self.assertEqual(str(SourceError(place, 0, "missing")), f"{place}: missing")


if __name__ == "__main__":
    unittest.main()
