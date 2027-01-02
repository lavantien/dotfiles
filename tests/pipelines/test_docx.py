import contextlib
import inspect
import io
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock
from zipfile import ZipFile

import psutil
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from PIL import Image

from pipelines import docx
from pipelines.source import Figure, Heading, Listing, PageBreak, Paper, Paragraph, Run, Table

PNG_FORMAT = "PNG"
PNG_SIZE = (8, 4)
SECTION = Path("sections/01.md")
CENTER = WD_ALIGN_PARAGRAPH.CENTER
JUSTIFY = WD_ALIGN_PARAGRAPH.JUSTIFY
LEFT = WD_ALIGN_PARAGRAPH.LEFT
SCRIPT_TIMEOUT = 120
HANG_TIMEOUT = 2
OPTIONS = ("-NoProfile", "-File")
STAND_IN = "python.exe"
COVER = "cover.md"
REFERENCES = "references.md"
FIRST = "sections/01.md"
TABLE_FILE = "data.csv"
CODE_FILE = "run.py"
LOGO_FILE = "logo.png"
CHART_FILE = "chart.png"
BASE_SECTION = "# H\n\nText [@a].\n\n\\figure{chart.png|Chart}\n\n\\table{data.csv|Table}\n\n\\code{run.py|main|Code}\n"
LOAD_LINE = "[pipelines] ok name=docx step=load headings=1 paragraphs=1 figures=1 tables=1 listings=1 references=1\n"
PWSH_CAUSE = "pwsh was not found on PATH"
WORD_CAUSE = "Word.Application is not registered, Word is not installed"


def png() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", PNG_SIZE, "white").save(buffer, format=PNG_FORMAT)
    return buffer.getvalue()


def put(path: Path, data: str | bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, bytes):
        path.write_bytes(data)
    else:
        path.write_text(data, encoding="utf-8", newline="\n")


def fields(paragraph) -> list[str]:
    return ["".join(node.itertext()).strip() for node in paragraph._p.iter(qn("w:instrText"))]


def texts(document) -> list[str]:
    return [paragraph.text for paragraph in document.paragraphs]


def runs(paragraph) -> list[tuple[str, bool, bool]]:
    return [(run.text, run.italic, run.bold) for run in paragraph.runs]


def pids(message: str, key: str) -> list[int]:
    found = re.search(rf"{key} pids=\[([^\]]*)\]", message)
    return [int(pid) for pid in found.group(1).split(", ") if pid]


def alignment(paragraph):
    return paragraph.alignment or paragraph.style.paragraph_format.alignment


def keeps_with_next(paragraph) -> bool:
    formatting = paragraph.paragraph_format
    return formatting.keep_with_next or paragraph.style.paragraph_format.keep_with_next


def named_properties(path: Path) -> None:
    with ZipFile(path) as archive:
        entries = [(info, archive.read(info.filename)) for info in archive.infolist()]
    with ZipFile(path, "w") as archive:
        for info, data in entries:
            if info.filename == "docProps/core.xml":
                data = re.sub(rb"<dc:creator\s*/>|<dc:creator></dc:creator>", b"<dc:creator>Someone</dc:creator>", data)
                data = re.sub(
                    rb"<cp:lastModifiedBy\s*/>|<cp:lastModifiedBy></cp:lastModifiedBy>",
                    b"<cp:lastModifiedBy>Someone</cp:lastModifiedBy>",
                    data,
                )
            archive.writestr(info, data)


class ComposeCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.picture = Path(self.temp.name) / CHART_FILE
        self.picture.write_bytes(png())
        self.code = Path(self.temp.name) / CODE_FILE

    def paper(self, logo: bool = False) -> Paper:
        cover = [("title", "A Study"), ("author", "Ann")]
        if logo:
            cover.append(("logo", LOGO_FILE))
        cover.append(("note", ""))
        body = (
            Run("Plain "),
            Run("bold", bold=True),
            Run(" "),
            Run('"italic"', italic=True),
            Run(" "),
            Run("[2]"),
            Run(" and "),
            Run("[1]"),
            Run("."),
        )
        blocks = [
            Heading(1, "Intro"),
            Paragraph(body),
            PageBreak(SECTION, 4),
            Heading(2, "Method"),
            Figure(self.picture, "Sales chart"),
            Table(self.picture, "Results", ("name", "total"), (("x", "1"), ("y", "2"))),
            Listing(self.code, "main", "The entry point", ("def main():", "    return 1")),
            Heading(3, "Detail"),
        ]
        return Paper(cover, {"b": 'B, "T"', "a": "A"}, blocks, {"a": 2, "b": 1}, self.picture if logo else None)

    def paragraph(self, document, text: str):
        found = [item for item in document.paragraphs if item.text == text]
        self.assertTrue(found, f"no paragraph holds {text!r} in {texts(document)}")
        return found[0]

    def compose(self, logo: bool = False):
        return docx.compose(self.paper(logo))


class PageCase(ComposeCase):
    def test_the_page_is_a4_in_every_section(self):
        document = self.compose()
        self.assertEqual(len(document.sections), 2)
        for section in document.sections:
            with self.subTest(section=section.start_type):
                self.assertEqual((round(section.page_width.cm, 1), round(section.page_height.cm, 1)), (21.0, 29.7))

    def test_the_margins_are_2_cm_and_the_left_margin_is_3_cm(self):
        for section in self.compose().sections:
            with self.subTest(section=section.start_type):
                margins = (section.top_margin, section.bottom_margin, section.left_margin, section.right_margin)
                self.assertEqual(tuple(round(margin.cm, 2) for margin in margins), (2.0, 2.0, 3.0, 2.0))
                self.assertEqual(
                    (round(section.header_distance.cm, 2), round(section.footer_distance.cm, 2)), (1.0, 1.0)
                )


class StyleCase(ComposeCase):
    def test_the_normal_style_sets_the_font_the_size_the_color_and_the_line_spacing(self):
        normal = self.compose().styles["Normal"]
        self.assertEqual(normal.font.name, "Times New Roman")
        self.assertEqual(normal.font.size.pt, 13.0)
        self.assertEqual(str(normal.font.color.rgb), "000000")
        self.assertEqual(normal.paragraph_format.line_spacing, 1.3)
        self.assertEqual((normal.paragraph_format.space_before.pt, normal.paragraph_format.space_after.pt), (0.0, 0.0))

    def test_the_body_style_is_justified_with_a_first_line_indent(self):
        body = self.compose().styles["Paper Body"]
        self.assertEqual(body.base_style.name, "Normal")
        self.assertEqual(body.paragraph_format.alignment, JUSTIFY)
        self.assertEqual(round(body.paragraph_format.first_line_indent.cm, 2), 1.27)

    def test_a_heading_of_level_1_is_bold_and_centered(self):
        heading = self.compose().styles["Heading 1"]
        self.assertEqual((heading.font.bold, heading.font.italic), (True, False))
        self.assertEqual(heading.paragraph_format.alignment, CENTER)

    def test_a_heading_of_level_2_is_bold_and_left(self):
        heading = self.compose().styles["Heading 2"]
        self.assertEqual((heading.font.bold, heading.font.italic), (True, False))
        self.assertEqual(heading.paragraph_format.alignment, LEFT)

    def test_a_heading_of_level_3_is_italic_and_left(self):
        heading = self.compose().styles["Heading 3"]
        self.assertEqual((heading.font.bold, heading.font.italic), (False, True))
        self.assertEqual(heading.paragraph_format.alignment, LEFT)

    def test_every_heading_uses_the_body_font_with_6_pt_before_and_after(self):
        document = self.compose()
        for name in ("Heading 1", "Heading 2", "Heading 3"):
            with self.subTest(style=name):
                heading = document.styles[name]
                self.assertEqual((heading.font.name, heading.font.size.pt), ("Times New Roman", 13.0))
                self.assertEqual(str(heading.font.color.rgb), "000000")
                self.assertEqual(
                    (heading.paragraph_format.space_before.pt, heading.paragraph_format.space_after.pt), (6.0, 6.0)
                )
                self.assertIs(heading.paragraph_format.keep_with_next, True)

    def test_a_heading_color_carries_no_theme_color(self):
        document = self.compose()
        for name in ("Heading 1", "Heading 2", "Heading 3"):
            with self.subTest(style=name):
                color = document.styles[name].element.find(qn("w:rPr")).find(qn("w:color"))
                self.assertEqual(dict(color.attrib), {qn("w:val"): "000000"})

    def test_heading_fonts_carry_no_theme_font(self):
        document = self.compose()
        for name in ("Heading 1", "Heading 2", "Heading 3"):
            with self.subTest(style=name):
                fonts = document.styles[name].element.find(qn("w:rPr")).find(qn("w:rFonts"))
                self.assertNotIn(qn("w:asciiTheme"), fonts.attrib)
                self.assertNotIn(qn("w:hAnsiTheme"), fonts.attrib)

    def test_the_code_style_uses_a_monospace_font_of_10_pt(self):
        code = self.compose().styles["Code"]
        self.assertEqual((code.font.name, code.font.size.pt), ("Consolas", 10.0))

    def test_the_caption_styles_are_centered_and_italic(self):
        document = self.compose()
        for name in ("Figure Caption", "Table Caption"):
            with self.subTest(style=name):
                caption = document.styles[name]
                self.assertEqual((caption.font.size.pt, caption.font.italic), (12.0, True))
                self.assertEqual(caption.paragraph_format.alignment, CENTER)


class CoverCase(ComposeCase):
    def test_each_cover_line_prints_as_a_centered_paragraph_in_file_order(self):
        document = self.compose()
        self.assertEqual(texts(document)[:4], ["A Study", "Ann", "", "Table of contents"])
        for text in ("A Study", "Ann", ""):
            with self.subTest(text=text):
                self.assertEqual(self.paragraph(document, text).alignment, CENTER)
        other = self.paragraph(document, "Ann").runs[0].font
        self.assertEqual((other.size.pt, other.bold), (14.0, False))

    def test_the_title_prints_in_a_larger_bold_size(self):
        title = self.paragraph(self.compose(), "A Study")
        self.assertEqual((title.runs[0].font.size.pt, title.runs[0].font.bold), (16.0, True))

    def test_without_a_logo_the_cover_holds_no_picture(self):
        self.assertEqual(len(self.compose().inline_shapes), 1)

    def test_the_logo_prints_centered_at_the_top_and_prints_no_line(self):
        document = self.compose(logo=True)
        self.assertEqual(texts(document)[:5], ["", "A Study", "Ann", "", "Table of contents"])
        logo = document.paragraphs[0]
        self.assertEqual(logo.alignment, CENTER)
        self.assertEqual(len(logo._p.findall(".//" + qn("w:drawing"))), 1)
        self.assertEqual(round(document.inline_shapes[0].width.cm, 2), 3.04)


class ContentsCase(ComposeCase):
    def test_the_heading_of_the_contents_starts_the_next_page(self):
        title = self.paragraph(self.compose(), "Table of contents")
        self.assertIs(title.paragraph_format.page_break_before, True)
        self.assertEqual((title.alignment, title.runs[0].font.bold), (CENTER, True))
        self.assertNotIn(title.style.name, ("Heading 1", "Heading 2", "Heading 3"))

    def test_the_table_of_contents_field_stands_under_its_heading(self):
        document = self.compose()
        index = texts(document).index("Table of contents")
        field = document.paragraphs[index + 1]
        self.assertEqual(fields(field), ['TOC \\o "1-3" \\z \\u'])


class BodyCase(ComposeCase):
    def test_the_document_lists_cover_contents_body_and_references_in_order(self):
        document = self.compose(logo=True)
        expected = [
            "",
            "A Study",
            "Ann",
            "",
            "Table of contents",
            "The table of contents is not updated yet",
            "",
            "Intro",
            'Plain bold "italic" [2] and [1].',
            "Method",
            "",
            "Figure 1. Sales chart",
            "Table 1. Results",
            "def main():",
            "    return 1",
            "Listing 1. The entry point",
            "Detail",
            "References",
            '[1] B, "T"',
            "[2] A",
        ]
        self.assertEqual(texts(document), expected)

    def test_a_heading_of_level_1_starts_a_new_page_and_the_other_levels_do_not(self):
        document = self.compose()
        self.assertIs(self.paragraph(document, "Intro").paragraph_format.page_break_before, True)
        self.assertIs(self.paragraph(document, "Method").paragraph_format.page_break_before, True)
        self.assertFalse(self.paragraph(document, "Detail").paragraph_format.page_break_before)
        self.assertIs(self.paragraph(document, "References").paragraph_format.page_break_before, True)

    def test_a_newpage_line_starts_the_next_heading_on_a_new_page(self):
        document = docx.compose(self.paper())
        method = self.paragraph(document, "Method")
        self.assertEqual(method.style.name, "Heading 2")
        self.assertIs(method.paragraph_format.page_break_before, True)

    def test_a_level_2_heading_without_a_newpage_line_starts_on_the_same_page(self):
        paper = self.paper()
        blocks = [block for block in paper.blocks if not isinstance(block, PageBreak)]
        document = docx.compose(Paper(paper.cover, paper.references, blocks, paper.numbers, None))
        self.assertFalse(self.paragraph(document, "Method").paragraph_format.page_break_before)

    def test_headings_use_the_heading_styles(self):
        document = self.compose()
        styles = [self.paragraph(document, text).style.name for text in ("Intro", "Method", "Detail")]
        self.assertEqual(styles, ["Heading 1", "Heading 2", "Heading 3"])

    def test_a_paragraph_prints_its_runs_with_italic_and_bold(self):
        paragraph = self.paragraph(self.compose(), 'Plain bold "italic" [2] and [1].')
        self.assertEqual(paragraph.style.name, "Paper Body")
        self.assertEqual(
            runs(paragraph),
            [
                ("Plain ", False, False),
                ("bold", False, True),
                (" ", False, False),
                ('"italic"', True, False),
                (" ", False, False),
                ("[2]", False, False),
                (" and ", False, False),
                ("[1]", False, False),
                (".", False, False),
            ],
        )

    def test_a_figure_prints_centered_with_its_caption_below(self):
        document = self.compose()
        index = texts(document).index("Figure 1. Sales chart")
        picture = document.paragraphs[index - 1]
        self.assertEqual(picture.alignment, CENTER)
        self.assertIs(picture.paragraph_format.keep_with_next, True)
        self.assertEqual(round(document.inline_shapes[0].width.cm, 2), 15.0)
        caption = document.paragraphs[index]
        self.assertEqual((caption.style.name, alignment(caption)), ("Figure Caption", CENTER))

    def test_a_table_prints_its_caption_above_and_a_bold_header_row(self):
        document = self.compose()
        index = texts(document).index("Table 1. Results")
        caption = document.paragraphs[index]
        self.assertEqual((caption.style.name, alignment(caption)), ("Table Caption", CENTER))
        self.assertIs(keeps_with_next(caption), True)
        self.assertEqual(caption._p.getnext().tag, qn("w:tbl"))
        table = document.tables[0]
        self.assertEqual(table.style.name, "Table Grid")
        self.assertEqual(
            [[cell.text for cell in row.cells] for row in table.rows],
            [["name", "total"], ["x", "1"], ["y", "2"]],
        )
        bold = [[cell.paragraphs[0].runs[0].font.bold for cell in row.cells] for row in table.rows]
        self.assertEqual(bold, [[True, True], [False, False], [False, False]])
        self.assertEqual(table.rows[0].cells[0].paragraphs[0].style.name, "Table Cell")
        self.assertEqual(table.rows[0].cells[0].paragraphs[0].style.font.size.pt, 11.0)

    def test_a_table_row_stays_whole_and_the_header_row_repeats(self):
        rows = self.compose().tables[0].rows
        flags = [[child.tag for child in row._tr.trPr] for row in rows]
        self.assertEqual(flags, [[qn("w:cantSplit"), qn("w:tblHeader")], [qn("w:cantSplit")], [qn("w:cantSplit")]])

    def test_the_paragraph_after_a_table_gets_space_before(self):
        document = self.compose()
        self.assertEqual(self.paragraph(document, "def main():").paragraph_format.space_before.pt, 6.0)

    def test_a_listing_prints_1_line_per_paragraph_in_the_code_style_with_its_caption_below(self):
        document = self.compose()
        first = self.paragraph(document, "def main():")
        second = self.paragraph(document, "    return 1")
        caption = self.paragraph(document, "Listing 1. The entry point")
        self.assertEqual((first.style.name, second.style.name, caption.style.name), ("Code", "Code", "Figure Caption"))
        self.assertEqual((alignment(caption),), (CENTER,))
        self.assertEqual(first._p.getnext(), second._p)
        self.assertEqual(second._p.getnext(), caption._p)

    def test_a_listing_line_keeps_its_leading_spaces_and_expands_a_tab_to_4_spaces(self):
        paper = self.paper()
        blocks = list(paper.blocks)
        blocks[6] = Listing(self.code, "main", "Code", ("if x:", "\treturn 1"))
        document = docx.compose(Paper(paper.cover, paper.references, blocks, paper.numbers, None))
        self.assertEqual([run.text for run in self.paragraph(document, "    return 1").runs], ["    return 1"])
        self.assertEqual([run.text for run in self.paragraph(document, "if x:").runs], ["if x:"])

    def test_a_wrapped_listing_line_starts_14_characters_in(self):
        first = self.paragraph(self.compose(), "def main():")
        self.assertEqual(round(first.paragraph_format.left_indent.cm, 2), 2.72)
        self.assertEqual(round(first.paragraph_format.first_line_indent.cm, 2), -2.72)
        self.assertIs(first.paragraph_format.keep_together, True)

    def test_a_listing_of_15_lines_stays_on_1_page(self):
        paper = self.paper()
        blocks = list(paper.blocks)
        blocks[6] = Listing(self.code, "", "Code", tuple(f"line {number}" for number in range(15)))
        document = docx.compose(Paper(paper.cover, paper.references, blocks, paper.numbers, None))
        kept = [self.paragraph(document, f"line {number}").paragraph_format.keep_with_next for number in range(15)]
        self.assertEqual(kept, [True] * 15)

    def test_a_longer_listing_keeps_its_first_2_and_its_last_3_lines_with_its_caption(self):
        paper = self.paper()
        blocks = list(paper.blocks)
        blocks[6] = Listing(self.code, "", "Code", tuple(f"line {number}" for number in range(16)))
        document = docx.compose(Paper(paper.cover, paper.references, blocks, paper.numbers, None))
        kept = [self.paragraph(document, f"line {number}").paragraph_format.keep_with_next for number in range(16)]
        self.assertEqual(kept, [True, True, *[False] * 11, True, True, True])

    def test_figures_tables_and_listings_are_numbered_in_turn(self):
        paper = self.paper()
        blocks = [
            Figure(self.picture, "First"),
            Table(self.picture, "First", ("a",), ()),
            Listing(self.code, "", "First", ("x",)),
            Figure(self.picture, "Second"),
            Table(self.picture, "Second", ("a",), ()),
            Listing(self.code, "", "Second", ("x",)),
        ]
        document = docx.compose(Paper(paper.cover, {}, blocks, {}, None))
        found = [text for text in texts(document) if re.match(r"(Figure|Table|Listing) \d+\. ", text)]
        self.assertEqual(
            found,
            [
                "Figure 1. First",
                "Table 1. First",
                "Listing 1. First",
                "Figure 2. Second",
                "Table 2. Second",
                "Listing 2. Second",
            ],
        )


class ReferenceCase(ComposeCase):
    def test_the_references_start_under_a_heading_on_a_new_page(self):
        heading = self.paragraph(self.compose(), "References")
        self.assertEqual(heading.style.name, "Heading 1")
        self.assertIs(heading.paragraph_format.page_break_before, True)

    def test_each_entry_prints_with_its_number_in_number_order(self):
        document = self.compose()
        first = self.paragraph(document, '[1] B, "T"')
        second = self.paragraph(document, "[2] A")
        self.assertEqual((first.style.name, second.style.name), ("Paper Body", "Paper Body"))
        self.assertEqual(runs(first), [("[1] B, ", False, False), ('"T"', True, False)])
        self.assertEqual(runs(second), [("[2] A", False, False)])
        self.assertEqual(texts(document)[-2:], ['[1] B, "T"', "[2] A"])

    def test_a_paper_without_references_prints_the_heading_alone(self):
        paper = self.paper()
        document = docx.compose(Paper(paper.cover, {}, paper.blocks, {}, None))
        self.assertEqual(texts(document)[-1], "References")


class FooterCase(ComposeCase):
    def test_the_footer_of_the_body_pages_holds_the_page_number_field_centered(self):
        footer = self.compose().sections[1].footer
        self.assertIs(footer.is_linked_to_previous, False)
        self.assertEqual(fields(footer.paragraphs[0]), ["PAGE"])
        self.assertEqual(footer.paragraphs[0].alignment, CENTER)

    def test_the_cover_and_contents_pages_hold_no_page_number(self):
        self.assertIs(self.compose().sections[0].footer.is_linked_to_previous, True)

    def test_the_page_numbers_of_the_body_start_at_1(self):
        document = self.compose()
        start = document.element.body.sectPr.find(qn("w:pgNumType"))
        self.assertEqual(start.get(qn("w:start")), "1")


class PropertyCase(ComposeCase):
    def test_the_document_properties_are_blank(self):
        properties = self.compose().core_properties
        values = (
            properties.author,
            properties.last_modified_by,
            properties.title,
            properties.subject,
            properties.comments,
            properties.keywords,
            properties.category,
        )
        self.assertEqual(values, ("", "", "", "", "", "", ""))

    def test_the_properties_are_blanked_again_after_word_wrote_names(self):
        target = Path(self.temp.name) / "paper.docx"
        self.compose().save(target)
        named_properties(target)
        self.assertEqual(Document(target).core_properties.author, "Someone")
        docx.blank_properties(target)
        properties = Document(target).core_properties
        values = (
            properties.author,
            properties.last_modified_by,
            properties.title,
            properties.subject,
            properties.comments,
            properties.keywords,
            properties.category,
        )
        self.assertEqual(values, ("", "", "", "", "", "", ""))


class CommandCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.paper = self.root / "paper"
        self.seen: list[list[str]] = []

    def build(self) -> Path:
        picture = png()
        files: dict[str, str | bytes] = {
            COVER: f"title: T\nlogo: {LOGO_FILE}\n",
            REFERENCES: "- a: A\n",
            FIRST: BASE_SECTION,
            TABLE_FILE: "a,b\n1,2\n",
            CODE_FILE: "def main():\n    pass\n",
            LOGO_FILE: picture,
            CHART_FILE: picture,
        }
        for name, data in files.items():
            put(self.paper / name, data)
        return self.paper

    def called(self, argv) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = docx.main(argv)
        return code, out.getvalue(), err.getvalue()

    def entry(self, no_word: bool, out: str = "none", pages: str = "none", language: str = "vi-VN") -> str:
        flag = str(no_word)
        return (
            f"[pipelines] entry name=docx paper={self.paper} out={out} no_word={flag} pages_dir={pages} "
            f"language={language}\n"
        )

    def test_the_docx_is_written_into_the_paper_folder_under_the_folder_name(self):
        paper = self.build()
        target = paper / "paper.docx"
        code, out, err = self.called(["--paper", str(paper), "--no-word"])
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(target.is_file())
        self.assertFalse((paper / "paper.pdf").exists())
        self.assertEqual(
            out,
            self.entry(True)
            + LOAD_LINE
            + f"[pipelines] ok name=docx step=docx file={target}\n"
            + f"[pipelines] exit name=docx code=0 docx={target} pdf=none\n",
        )

    def test_the_out_option_picks_the_file_and_creates_its_folder(self):
        paper = self.build()
        target = self.root / "build" / "out.docx"
        code, out, err = self.called(["--paper", str(paper), "--out", str(target), "--no-word"])
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(target.is_file())
        self.assertIn(self.entry(True, out=target), out)

    def test_the_language_option_sets_the_proofing_language_of_the_written_file(self):
        paper = self.build()
        target = paper / "paper.docx"
        cases = (
            (["--language", "en-US"], "en-US", self.entry(True, language="en-US")),
            ([], "vi-VN", self.entry(True)),
        )
        for shape, language, entry in cases:
            with self.subTest(language=language):
                code, out, err = self.called(["--paper", str(paper), "--no-word", *shape])
                self.assertEqual((code, err), (0, ""))
                self.assertIn(entry, out)
                with ZipFile(target) as archive:
                    styles = archive.read("word/styles.xml")
                self.assertIn(f'<w:lang w:val="{language}"/>'.encode(), styles)

    def test_the_arguments_come_from_the_process_when_none_are_given(self):
        paper = self.build()
        argv = ["pipelines", "--paper", str(paper), "--no-word"]
        with mock.patch.object(sys, "argv", argv):
            code, out, err = self.called(None)
        self.assertEqual((code, err), (0, ""))
        self.assertTrue((paper / "paper.docx").is_file())

    def test_the_word_step_is_skipped_with_a_line_when_pwsh_is_missing(self):
        paper = self.build()
        target = paper / "paper.docx"
        with mock.patch.object(docx, "pwsh_path", return_value=None):
            code, out, err = self.called(["--paper", str(paper)])
        self.assertEqual((code, err), (1, ""))
        self.assertTrue(target.is_file())
        self.assertFalse((paper / "paper.pdf").exists())
        self.assertEqual(
            out,
            self.entry(False)
            + LOAD_LINE
            + f"[pipelines] ok name=docx step=docx file={target}\n"
            + f"[pipelines] skip name=docx word_step cause={PWSH_CAUSE}\n"
            + f"[pipelines] exit name=docx code=1 docx={target} pdf=none\n",
        )

    def test_the_word_step_is_skipped_with_a_line_when_word_is_missing(self):
        paper = self.build()
        with mock.patch.object(docx, "word_installed", return_value=False):
            code, out, err = self.called(["--paper", str(paper)])
        self.assertEqual((code, err), (1, ""))
        self.assertIn(f"[pipelines] skip name=docx word_step cause={WORD_CAUSE}\n", out)
        self.assertIn("exit name=docx code=1", out)

    def word_like(self, code: int, output: str, name_author: bool = False):
        def fake(command, timeout: float) -> tuple[int, str]:
            target = Path(command[command.index("-Docx") + 1])
            pdf = Path(command[command.index("-Pdf") + 1])
            if code == 0:
                pdf.write_bytes(b"%PDF-1.7")
            if name_author:
                named_properties(target)
            self.seen.append(command)
            return code, output.replace("{docx}", str(target)).replace("{pdf}", str(pdf))

        return fake

    def test_the_word_step_runs_and_its_lines_are_printed(self):
        paper = self.build()
        target = paper / "paper.docx"
        pdf = paper / "paper.pdf"
        pages = self.root / "pages"
        output = "word: start docx={docx}\nword: ok pdf={pdf} pages=2\nword: done\n"
        with (
            mock.patch.object(docx, "word_ready", return_value=None),
            mock.patch.object(docx, "run_process", side_effect=self.word_like(0, output, name_author=True)),
        ):
            code, out, err = self.called(["--paper", str(paper), "--pages-dir", str(self.root / "pages")])
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(
            out,
            self.entry(False, pages=self.root / "pages")
            + LOAD_LINE
            + f"[pipelines] ok name=docx step=docx file={target}\n"
            + f"word: start docx={target.resolve()}\nword: ok pdf={pdf.resolve()} pages=2\nword: done\n"
            + f"[pipelines] ok name=docx step=word code=0 pdf={pdf}\n"
            + f"[pipelines] ok name=docx step=properties file={target}\n"
            + f"[pipelines] exit name=docx code=0 docx={target} pdf={pdf}\n",
        )
        properties = Document(target).core_properties
        self.assertEqual((properties.author, properties.last_modified_by), ("", ""))
        script = Path(docx.__file__).resolve().parent / "word.ps1"
        self.assertEqual(
            self.seen,
            [
                [
                    shutil.which("pwsh") or "pwsh",
                    "-NoProfile",
                    "-File",
                    str(script),
                    "-Docx",
                    str(target.resolve()),
                    "-Pdf",
                    str(pdf.resolve()),
                    "-PagesDir",
                    str(pages.resolve()),
                ]
            ],
        )

    def test_a_failed_word_step_exits_with_its_code_after_the_properties_are_blanked(self):
        paper = self.build()
        target = paper / "paper.docx"
        output = "word: start docx={docx}\nword: fail Word wrote no pdf\n"
        with (
            mock.patch.object(docx, "word_ready", return_value=None),
            mock.patch.object(docx, "run_process", side_effect=self.word_like(1, output, name_author=True)),
        ):
            code, out, err = self.called(["--paper", str(paper)])
        self.assertEqual((code, err), (1, ""))
        self.assertIn("word: fail Word wrote no pdf\n", out)
        self.assertIn("[pipelines] fail name=docx word_step code=1\n", out)
        self.assertIn(f"[pipelines] exit name=docx code=1 docx={target} pdf=none\n", out)
        self.assertEqual(Document(target).core_properties.author, "")

    def test_a_timed_out_word_step_exits_1_with_the_cause(self):
        paper = self.build()
        timed_out = TimeoutError("the Word step timed out after 600 seconds, stopped pids=[12] alive pids=[]")
        with (
            mock.patch.object(docx, "word_ready", return_value=None),
            mock.patch.object(docx, "run_process", side_effect=timed_out),
        ):
            code, out, err = self.called(["--paper", str(paper)])
        self.assertEqual((code, err), (1, ""))
        self.assertIn("[pipelines] fail name=docx error=TimeoutError: the Word step timed out after 600 seconds", out)
        self.assertIn("[pipelines] exit name=docx code=1", out)

    def test_a_missing_paper_folder_fails_with_its_path(self):
        missing = self.root / "missing"
        code, out, err = self.called(["--paper", str(missing)])
        self.assertEqual((code, err), (1, ""))
        self.assertEqual(
            out,
            f"[pipelines] entry name=docx paper={missing} out=none no_word=False pages_dir=none language=vi-VN\n"
            + f"[pipelines] fail name=docx error=SourceError: {missing}: {missing} is missing or is not a folder\n"
            + "[pipelines] exit name=docx code=1\n",
        )

    def test_a_paper_with_a_source_error_fails_with_the_file_and_the_line(self):
        paper = self.build()
        put(paper / FIRST, "# H\n\nText [@zz].\n")
        code, out, err = self.called(["--paper", str(paper)])
        self.assertEqual((code, err), (1, ""))
        self.assertIn(f"error=SourceError: {paper / FIRST}:3: unknown reference key zz\n", out)
        self.assertFalse((paper / "paper.docx").exists())

    def test_arguments_of_another_shape_print_the_usage_and_exit_2(self):
        shapes = [[], ["--paper"], ["--other", "x"], ["x"], ["--paper", "a", "--out"]]
        for shape in shapes:
            with self.subTest(shape=shape):
                code, out, err = self.called(shape)
                self.assertEqual(code, 2)
                self.assertEqual(out, "")
                self.assertIn("usage: python -m pipelines docx --paper <folder>", err)

    def test_an_empty_language_code_prints_the_usage_and_exits_2(self):
        paper = self.build()
        code, out, err = self.called(["--paper", str(paper), "--no-word", "--language", ""])
        self.assertEqual((code, out), (2, ""))
        self.assertIn("argument --language: --language needs a language tag\n", err)
        self.assertFalse((paper / "paper.docx").exists())

    def test_the_help_option_exits_0(self):
        code, out, err = self.called(["--help"])
        self.assertEqual((code, err), (0, ""))
        for option in ("--no-word", "--language"):
            self.assertIn(option, out)


class WordCommandCase(unittest.TestCase):
    def test_the_word_step_command_names_the_script_and_absolute_paths(self):
        pages = Path("out/pages")
        with mock.patch.object(docx, "pwsh_path", return_value="C:/Tools/pwsh.exe"):
            command = docx.word_command(Path("out/paper.docx"), Path("out/paper.pdf"), pages)
        script = Path(docx.__file__).resolve().parent / "word.ps1"
        self.assertEqual(
            command,
            [
                "C:/Tools/pwsh.exe",
                "-NoProfile",
                "-File",
                str(script),
                "-Docx",
                str(Path("out/paper.docx").resolve()),
                "-Pdf",
                str(Path("out/paper.pdf").resolve()),
                "-PagesDir",
                str(pages.resolve()),
            ],
        )

    def test_the_word_step_command_leaves_out_the_pages_folder_when_none_is_given(self):
        with mock.patch.object(docx, "pwsh_path", return_value="C:/Tools/pwsh.exe"):
            command = docx.word_command(Path("out/paper.docx"), Path("out/paper.pdf"), None)
        self.assertNotIn("-PagesDir", command)
        self.assertEqual(len(command), 8)


class ProcessCase(unittest.TestCase):
    def python(self, code: str) -> list[str]:
        return [sys.executable, "-c", code]

    def test_a_step_that_ends_prints_its_output_and_returns_its_code(self):
        code = "import sys; print('word: start', flush=True); print('word: fail boom', file=sys.stderr); sys.exit(3)"
        self.assertEqual(docx.run_process(self.python(code), SCRIPT_TIMEOUT), (3, "word: start\nword: fail boom\n"))

    def test_the_module_never_calls_subprocess_run(self):
        self.assertNotIn("subprocess.run(", inspect.getsource(docx))

    def sleeper(self) -> subprocess.Popen:
        process = subprocess.Popen(self.python("import time; time.sleep(60)"))
        self.addCleanup(self.reap, process)
        return process

    def reap(self, process: subprocess.Popen) -> None:
        with contextlib.suppress(OSError):
            process.kill()
        process.wait(timeout=SCRIPT_TIMEOUT)

    def test_a_hanging_step_is_stopped_with_the_process_it_named_as_word(self):
        stand_in = self.sleeper()
        script = f"print('word: ok step=opened word_pid={stand_in.pid}', flush=True); import time; time.sleep(60)"
        with mock.patch.object(docx, "WORD_PROCESS", STAND_IN):
            with self.assertRaises(TimeoutError) as caught:
                docx.run_process(self.python(script), HANG_TIMEOUT)
        message = str(caught.exception)
        self.assertIn(stand_in.pid, pids(message, "stopped"))
        self.assertEqual(pids(message, "alive"), [])
        self.assertFalse(psutil.pid_exists(stand_in.pid))

    def test_a_process_that_only_carries_the_reported_pid_of_another_name_is_left_alone(self):
        bystander = self.sleeper()
        script = f"print('word: ok step=opened word_pid={bystander.pid}', flush=True); import time; time.sleep(60)"
        with self.assertRaises(TimeoutError) as caught:
            docx.run_process(self.python(script), HANG_TIMEOUT)
        self.assertNotIn(bystander.pid, pids(str(caught.exception), "stopped"))
        self.assertTrue(psutil.pid_exists(bystander.pid))

    def test_a_hanging_step_reports_the_lines_it_printed_before_the_timeout(self):
        script = "print('word: start docx=x', flush=True); import time; time.sleep(60)"
        with self.assertRaises(TimeoutError) as caught:
            docx.run_process(self.python(script), HANG_TIMEOUT)
        self.assertIn("\nword: start docx=x", str(caught.exception))

    def test_a_grandchild_that_outlives_the_step_does_not_block_the_step(self):
        script = (
            "import subprocess, sys\n"
            "grand = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
            "print('word: ok grandchild=%d' % grand.pid, flush=True)\n"
        )
        started = time.perf_counter()
        code, output = docx.run_process(self.python(script), SCRIPT_TIMEOUT)
        self.assertLess(time.perf_counter() - started, HANG_TIMEOUT * 5)
        self.assertEqual(code, 0)
        grandchild = int(re.search(r"grandchild=(\d+)", output).group(1))
        with contextlib.suppress(psutil.NoSuchProcess):
            psutil.Process(grandchild).kill()


class WordScriptCase(unittest.TestCase):
    def setUp(self) -> None:
        self.pwsh = shutil.which("pwsh")
        self.assertIsNotNone(self.pwsh, "pwsh is needed to run the Word step")
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.docx = self.root / "paper.docx"
        self.docx.write_bytes(b"not opened")
        self.pdf = self.root / "paper.pdf"
        self.script = Path(docx.__file__).resolve().parent / "word.ps1"

    def call(self, *arguments: str) -> tuple[int, str]:
        return docx.run_process([self.pwsh, *OPTIONS, str(self.script), *arguments], SCRIPT_TIMEOUT)

    def test_a_relative_pdf_path_is_refused_before_word_starts(self):
        code, output = self.call("-Docx", str(self.docx), "-Pdf", "out.pdf")
        self.assertEqual(code, 1)
        self.assertIn(f"word: start docx={self.docx}\n", output)
        self.assertIn("word: fail line=", output)
        self.assertIn(" the pdf path must be absolute: out.pdf\n", output)
        self.assertNotIn("word: done", output)

    def test_a_relative_pages_folder_is_refused_before_word_starts(self):
        code, output = self.call("-Docx", str(self.docx), "-Pdf", str(self.pdf), "-PagesDir", "pages")
        self.assertEqual(code, 1)
        self.assertIn(" the pages folder must be an absolute path: pages\n", output)

    def test_a_missing_docx_is_refused_before_word_starts(self):
        code, output = self.call("-Docx", str(self.root / "missing.docx"), "-Pdf", str(self.pdf))
        self.assertEqual(code, 1)
        self.assertIn(f" missing docx {self.root / 'missing.docx'}\n", output)
        self.assertFalse(self.pdf.exists())

    def test_a_page_image_width_under_1_pixel_is_refused_before_word_starts(self):
        code, output = self.call("-Docx", str(self.docx), "-Pdf", str(self.pdf), "-PageImageWidth", "0")
        self.assertEqual(code, 1)
        self.assertIn(" the page image width must be 1 pixel or more: 0\n", output)


if __name__ == "__main__":
    unittest.main()
