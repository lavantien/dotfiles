import base64
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml.ns import qn

from pipelines import docx, pdf
from pipelines.config.docx import WORD_TIMEOUT_SECONDS

ARGUMENTS = "[pipelines] fail name=arguments error="
DOCX_ARGUMENT = "-Docx"
DOCX_SUFFIX = ".docx"
ENTRY = "[pipelines] entry name=pdf "
EXIT = "[pipelines] exit name=pdf "
EXPORT_USAGE = "usage: python -m pipelines pdf export --docx <docx> --out <pdf>\n"
FILE_ARGUMENT = "-File"
FROM_ARGUMENT = "-f"
HANDOUT_USAGE_LINE = "usage: python -m pipelines pdf handout --markdown <markdown> [<markdown> ...] [--out <folder>]\n"
HANDOUT_USAGE = HANDOUT_USAGE_LINE.replace("usage: ", "       ", 1)
MARKDOWN_FORMAT = "markdown+smart"
MARKDOWN_READER = "markdown"
MEASURED_CHAR_PT = {7: 4.21435546875, 8: 4.81640625}
MEASURED_TEXT_WIDTH_PT = 481.8897637795276
NO_PROFILE_ARGUMENT = "-NoProfile"
NO_SAVE_ARGUMENT = "-NoSave"
NOTEBOOK_STEP = "[pipelines] step name=notebook "
NOTEBOOK_USAGE_LINE = "usage: python -m pipelines pdf notebook --notebook <ipynb> --out <pdf> [--title <text>]\n"
NOTEBOOK_USAGE = NOTEBOOK_USAGE_LINE.replace("usage: ", "       ", 1)
OUTPUT_ARGUMENT = "-o"
PANDOC = "C:/Tools/pandoc.exe"
PANDOC_CAUSE = "[pipelines] fail name=pandoc cause=pandoc was not found on PATH\n"
PDF_ARGUMENT = "-Pdf"
PNG = b"\x89PNG\r\n\x1a\n" + bytes(range(8))
PNG_BASE64 = base64.b64encode(PNG).decode("ascii")
PRINT_DEFAULT_DATA = "--print-default-data-file"
PT_EMU = 12700
PWSH = "C:/Tools/pwsh.exe"
REFERENCE_ARGUMENT = "--reference-doc="
SHIFT_HEADINGS = "--shift-heading-level-by=1"
SPACED_STYLES = ("Normal", "Body Text", "First Paragraph", "Compact")
TO_ARGUMENT = "-t"
TOOL_TIMEOUT = 120
TYPST = "C:/Tools/typst.exe"
TYPST_CAUSE = "[pipelines] fail name=typst cause=typst was not found on PATH\n"
TYPST_FORMAT = "typst"
WORD_CAUSE = "Word.Application is not registered, Word is not installed"
WORD_SCRIPT = Path(docx.__file__).resolve().parent / "word.ps1"
GAP = "\n\n#v(0.6em)\n\n"
SETUP = (
    '#set text(font: "New Computer Modern", size: 10.5pt, hyphenate: false)\n'
    "#set page(margin: (x: 2cm, y: 2.2cm))\n"
    "#set par(justify: true, leading: 0.65em)\n"
    "#set heading(numbering: none)\n"
    "#let fitted(name, width) = {\n"
    "  let natural = measure(image(name)).width\n"
    "  if natural < width { natural } else { width }\n"
    "}\n"
)


def called(argv: list[str] | None) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = pdf.main(argv)
    return code, out.getvalue(), err.getvalue()


def twips(mm: int) -> int:
    return round(mm * 1440 / 25.4)


def bytes_of(document: Document) -> bytes:
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def opened(data: bytes) -> Document:
    return Document(io.BytesIO(data))


def spaced(document: Document) -> Document:
    names = [style.name for style in document.styles]
    for name in SPACED_STYLES:
        if name not in names:
            document.styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
    return document


def table_document(rows: int = 3) -> Document:
    document = Document()
    document.add_table(rows=rows, cols=2)
    return document


def raw_block(text: str, size: int, lang: str = "") -> str:
    return (
        f'#{{show raw: set text(size: {size}pt, font: "DejaVu Sans Mono"); raw({json.dumps(text)}, block: true{lang})}}'
        + GAP
    )


def title_block(title: str) -> str:
    return f'#align(center)[#text(size: 16pt, weight: "bold")[{title}]]' + GAP


def picture_block(name: str) -> str:
    return (
        f'#block(breakable: false)[#context layout(size => image("{name}", width: fitted("{name}", size.width)))]' + GAP
    )


def cell(kind: str, source, outputs: list | None = None) -> dict:
    data = {"cell_type": kind, "source": source}
    if outputs is not None:
        data["outputs"] = outputs
    return data


def stream(text, name: str = "stdout") -> dict:
    return {"output_type": "stream", "name": name, "text": text}


def display(data: dict, kind: str = "display_data") -> dict:
    return {"output_type": kind, "data": data}


class Tools:
    def __init__(self) -> None:
        self.commands: list[list[str]] = []
        self.timeouts: list[float] = []
        self.pandoc_codes: list[int] = []
        self.pandoc_outputs: list[str] = []
        self.word_codes: list[int] = []
        self.word_outputs: list[str] = []
        self.typst_codes: list[int] = []
        self.typst_outputs: list[str] = []
        self.pdfs: list[bool] = []
        self.docx_files = True
        self.reference_file = True
        self.typst_files = True
        self.typst_pdf = True
        self.reference: bytes | None = None
        self.docx: bytes | None = None
        self.typst: str | None = None
        self.pictures: dict[str, bytes] = {}
        self.markdown: list[str] = []

    def take(self, values: list, default):
        return values.pop(0) if values else default

    def __call__(self, command: list[str], timeout: float) -> tuple[int, str]:
        self.commands.append(list(command))
        self.timeouts.append(timeout)
        if command[0] == PANDOC:
            return self.pandoc(command)
        if command[0] == TYPST:
            return self.compile(command)
        pdf = Path(command[command.index(PDF_ARGUMENT) + 1])
        if self.take(self.pdfs, True):
            pdf.write_bytes(b"pdf")
        self.docx = Path(command[command.index(DOCX_ARGUMENT) + 1]).read_bytes()
        return self.take(self.word_codes, 0), self.take(self.word_outputs, "")

    def pandoc(self, command: list[str]) -> tuple[int, str]:
        if TO_ARGUMENT in command:
            return self.convert(command)
        target = Path(command[command.index(OUTPUT_ARGUMENT) + 1])
        code = self.take(self.pandoc_codes, 0)
        if code == 0:
            if PRINT_DEFAULT_DATA in command:
                if self.reference_file:
                    target.write_bytes(bytes_of(spaced(Document())))
            else:
                self.reference = Path(command[-1].removeprefix(REFERENCE_ARGUMENT)).read_bytes()
                if self.docx_files:
                    target.write_bytes(bytes_of(table_document()))
        return code, self.take(self.pandoc_outputs, "")

    def convert(self, command: list[str]) -> tuple[int, str]:
        source = Path(command[-1])
        target = Path(command[command.index(OUTPUT_ARGUMENT) + 1])
        code = self.take(self.pandoc_codes, 0)
        if code == 0 and self.typst_files:
            self.markdown.append(source.read_text(encoding="utf-8"))
            target.write_text(f"<{source.stem}> {self.markdown[-1]}\n", encoding="utf-8")
        return code, self.take(self.pandoc_outputs, "")

    def compile(self, command: list[str]) -> tuple[int, str]:
        source = Path(command[2])
        self.typst = source.read_text(encoding="utf-8")
        self.pictures = {path.name: path.read_bytes() for path in source.parent.glob("*.png")}
        if self.typst_pdf:
            Path(command[3]).write_bytes(b"pdf")
        return self.take(self.typst_codes, 0), self.take(self.typst_outputs, "")


def word_command(docx_path: Path, pdf_path: Path) -> list[str]:
    return [PWSH, NO_PROFILE_ARGUMENT, FILE_ARGUMENT, str(WORD_SCRIPT)] + [
        DOCX_ARGUMENT,
        str(docx_path),
        PDF_ARGUMENT,
        str(pdf_path),
        NO_SAVE_ARGUMENT,
    ]


def build_command(markdown: Path, docx_path: Path, reference: str) -> list[str]:
    return [PANDOC, FROM_ARGUMENT, MARKDOWN_FORMAT, str(markdown), OUTPUT_ARGUMENT] + [
        str(docx_path),
        f"{REFERENCE_ARGUMENT}{reference}",
    ]


def reference_command(reference: str) -> list[str]:
    return [PANDOC, OUTPUT_ARGUMENT, reference, PRINT_DEFAULT_DATA, "reference.docx"]


def convert_command(work: Path, name: str) -> list[str]:
    return [PANDOC, FROM_ARGUMENT, MARKDOWN_READER, TO_ARGUMENT, TYPST_FORMAT, SHIFT_HEADINGS] + [
        OUTPUT_ARGUMENT,
        str(work / f"{name}.typ"),
        str(work / f"{name}.md"),
    ]


def compile_command(work: Path, pdf: Path) -> list[str]:
    return [TYPST, "compile", str(work / "notebook.typ"), str(pdf)]


class ExportCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.docx_file = self.root / "paper.docx"
        self.docx_file.write_bytes(b"docx")
        self.pdf = self.root / "paper.pdf"
        self.tools = Tools()
        for patcher in self.patches():
            patcher.start()
            self.addCleanup(patcher.stop)

    def patches(self) -> tuple:
        return (
            mock.patch.object(pdf, "word_ready", return_value=None),
            mock.patch.object(pdf, "run_process", self.tools),
            mock.patch.object(docx, "pwsh_path", return_value=PWSH),
        )

    def export(self) -> tuple[int, str, str]:
        return called(["export", "--docx", str(self.docx_file), "--out", str(self.pdf)])

    def test_main_prints_the_3_usages_and_exits_2_without_a_valid_subcommand(self):
        for argv in ([], ["convert", "--docx", "paper.docx"]):
            with self.subTest(argv=argv):
                code, out, err = called(argv)
                self.assertEqual((code, out), (2, ""))
                self.assertIn(ARGUMENTS, err)
                self.assertIn(EXPORT_USAGE + HANDOUT_USAGE + NOTEBOOK_USAGE, err)
        self.assertEqual(self.tools.commands, [])

    def test_export_exits_2_with_the_path_when_the_docx_is_missing(self):
        self.docx_file.unlink()
        code, out, err = self.export()
        self.assertEqual(code, 2)
        self.assertEqual(
            out,
            f"{ENTRY}command=export docx={self.docx_file} out={self.pdf}\n"
            f"[pipelines] fail name=pdf error=missing docx {self.docx_file}\n{EXIT}code=2\n",
        )
        self.assertEqual((err, self.tools.commands), ("", []))

    def test_export_prints_its_usage_and_exits_2_for_a_bad_command_line(self):
        cases = (
            ["export"],
            ["export", "--docx", str(self.docx_file), "--out", str(self.pdf), "--pages", "out/pages"],
            ["export", "--doc", str(self.docx_file), "--out", str(self.pdf)],
        )
        for argv in cases:
            with self.subTest(argv=argv):
                code, out, err = called(argv)
                self.assertEqual((code, out), (2, ""))
                self.assertIn(ARGUMENTS, err)
                self.assertIn(EXPORT_USAGE, err)
                self.assertEqual(self.tools.commands, [])

    def test_export_runs_the_word_script_without_saving_and_exits_0(self):
        self.tools.word_outputs = [f"word: start docx={self.docx_file}\nword: ok pdf={self.pdf} pages=1\nword: done\n"]
        code, out, err = self.export()
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(self.tools.commands, [word_command(self.docx_file, self.pdf)])
        self.assertEqual(self.tools.timeouts, [WORD_TIMEOUT_SECONDS])
        self.assertIn(f"{ENTRY}command=export docx={self.docx_file} out={self.pdf}\n", out)
        self.assertIn(f"word: ok pdf={self.pdf} pages=1\n", out)
        self.assertIn(f"[pipelines] exit name=word code=0 pdf={self.pdf}\n", out)
        self.assertIn(f"{EXIT}code=0 pdf={self.pdf}\n", out)

    def test_export_returns_the_exit_code_of_the_word_script(self):
        self.tools.pdfs = [False]
        self.tools.word_codes = [1]
        self.tools.word_outputs = [f"word: start docx={self.docx_file}\nword: fail line=87 missing field\n"]
        code, out, err = self.export()
        self.assertEqual((code, err), (1, ""))
        self.assertIn("word: fail line=87 missing field\n", out)
        self.assertIn("[pipelines] exit name=word code=1 pdf=none\n", out)
        self.assertIn(f"{EXIT}code=1\n", out)

    def test_export_exits_1_with_the_path_when_word_leaves_no_pdf(self):
        self.tools.pdfs = [False]
        code, out, err = self.export()
        self.assertEqual(code, 1)
        self.assertEqual(err, "")
        self.assertEqual(
            out,
            f"{ENTRY}command=export docx={self.docx_file} out={self.pdf}\n"
            f"[pipelines] entry name=word docx={self.docx_file} pdf={self.pdf}\n"
            f"[pipelines] fail name=word error=Word wrote no pdf at {self.pdf}\n"
            f"[pipelines] exit name=word code=0 pdf=none\n{EXIT}code=1\n",
        )

    def test_export_exits_1_with_the_cause_when_word_is_missing(self):
        with mock.patch.object(pdf, "word_ready", return_value=WORD_CAUSE):
            code, out, err = self.export()
        self.assertEqual((code, err), (1, ""))
        self.assertEqual(
            out,
            f"{ENTRY}command=export docx={self.docx_file} out={self.pdf}\n"
            f"[pipelines] fail name=word cause={WORD_CAUSE}\n{EXIT}code=1\n",
        )
        self.assertEqual(self.tools.commands, [])

    def test_export_hands_absolute_paths_to_the_script_and_creates_the_pdf_folder(self):
        previous = os.getcwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, previous)
        code, out, err = called(["export", "--docx", "paper.docx", "--out", "out/deep/paper.pdf"])
        self.assertEqual((code, err), (0, ""))
        target = self.root / "out" / "deep" / "paper.pdf"
        self.assertEqual(self.tools.commands, [word_command(self.docx_file, target)])
        self.assertTrue(target.is_file())

    def test_export_exits_1_with_the_error_when_the_word_step_times_out(self):
        timed_out = TimeoutError("the Word step timed out after 600 seconds, stopped pids=[12] alive pids=[]")
        with mock.patch.object(pdf, "run_process", side_effect=timed_out):
            code, out, err = self.export()
        self.assertEqual(code, 1)
        self.assertEqual((err, self.tools.commands), ("", []))
        self.assertEqual(
            out,
            f"{ENTRY}command=export docx={self.docx_file} out={self.pdf}\n"
            f"[pipelines] entry name=word docx={self.docx_file} pdf={self.pdf}\n"
            f"[pipelines] fail name=pdf error=TimeoutError: {timed_out}\n{EXIT}code=1\n",
        )

    def test_export_reads_the_arguments_from_the_process_when_none_are_given(self):
        argv = ["pipelines", "export", "--docx", str(self.docx_file), "--out", str(self.pdf)]
        with mock.patch.object(sys, "argv", argv):
            code, out, err = called(None)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(self.tools.commands, [word_command(self.docx_file, self.pdf)])


class LayoutCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name).resolve() / "handout.docx"

    def saved(self) -> Document:
        return opened(self.path.read_bytes())

    def test_page_layout_sets_a4_the_margins_and_the_body_text(self):
        document = spaced(Document())
        document.add_section()
        document.save(self.path)
        other = self.saved().styles["Heading 2"]
        before = (other.font.size, other.paragraph_format.space_before, other.paragraph_format.space_after)
        pdf.page_layout(self.path)
        layout = self.saved()
        self.assertEqual(len(layout.sections), 2)
        for section in layout.sections:
            self.assertEqual((section.page_width.twips, section.page_height.twips), (twips(210), twips(297)))
            self.assertEqual((section.left_margin.twips, section.right_margin.twips), (twips(20), twips(20)))
            self.assertEqual((section.top_margin.twips, section.bottom_margin.twips), (twips(5), twips(5)))
            self.assertEqual((section.header_distance.twips, section.footer_distance.twips), (twips(5), twips(5)))
        for name in SPACED_STYLES:
            style = layout.styles[name]
            self.assertEqual(style.font.size, 11 * PT_EMU, name)
            self.assertEqual(style.paragraph_format.space_before, 0, name)
            self.assertEqual(style.paragraph_format.space_after, 4 * PT_EMU, name)
            self.assertEqual(style.paragraph_format.line_spacing, 1.0, name)
        self.assertEqual(layout.styles["Heading 1"].paragraph_format.space_before, 0)
        other = layout.styles["Heading 2"]
        self.assertEqual(
            (other.font.size, other.paragraph_format.space_before, other.paragraph_format.space_after), before
        )
        self.assertNotEqual(before[0], 11 * PT_EMU)

    def test_flat_cells_keeps_each_header_row_with_the_next_row_and_stops_row_splits(self):
        document = Document()
        document.add_paragraph("outside")
        long_table = document.add_table(rows=3, cols=2)
        long_table.cell(0, 0).add_paragraph("second line of the header")
        document.add_table(rows=1, cols=2)
        document.save(self.path)
        pdf.flat_cells(self.path)
        layout = self.saved()
        self.assertEqual([len(table.rows) for table in layout.tables], [3, 1])
        for table, header in zip(layout.tables, ([True] * 3, [True] * 2), strict=True):
            keeps = [
                [paragraph.paragraph_format.keep_with_next for cell in row.cells for paragraph in cell.paragraphs]
                for row in table.rows
            ]
            self.assertEqual(keeps[0], header)
            self.assertTrue(all(value is None for row in keeps[1:] for value in row), keeps)
            for row in table.rows:
                self.assertEqual(len(row._tr.trPr.findall(qn("w:cantSplit"))), 1)
                for cell in row.cells:
                    for paragraph in cell.paragraphs:
                        self.assertEqual(
                            (paragraph.paragraph_format.space_before, paragraph.paragraph_format.space_after), (0, 0)
                        )
        self.assertIsNone(layout.paragraphs[0].paragraph_format.space_after)


class HandoutCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.first = self.markdown("first.md")
        self.second = self.markdown("second.md")
        self.tools = Tools()
        for patcher in (
            mock.patch.object(pdf, "word_ready", return_value=None),
            mock.patch.object(pdf, "run_process", self.tools),
            mock.patch.object(pdf, "tool_path", return_value=PANDOC),
            mock.patch.object(docx, "pwsh_path", return_value=PWSH),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def markdown(self, name: str) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# Heading\n\nText.\n", encoding="utf-8")
        return path

    def handout(self, *paths: Path, out: Path | None = None) -> tuple[int, str, str]:
        argv = ["handout", "--markdown", *(str(path) for path in paths)]
        return called([*argv, "--out", str(out)] if out is not None else argv)

    def runs(self, code: int, *paths: Path, out: Path | None = None) -> str:
        got, out, err = self.handout(*paths, out=out)
        self.assertEqual((got, err), (code, ""))
        return out

    def test_handout_prints_the_usage_and_exits_2_when_no_markdown_is_given(self):
        code, out, err = called(["handout"])
        self.assertEqual((code, out), (2, ""))
        self.assertIn(ARGUMENTS, err)
        self.assertIn(HANDOUT_USAGE_LINE, err)

    def test_handout_exits_2_with_the_path_when_a_markdown_file_is_missing(self):
        missing = self.root / "missing.md"
        code, out, err = self.handout(self.first, missing)
        self.assertEqual(code, 2)
        self.assertIn(f"[pipelines] fail name=pdf error=missing markdown {missing}\n", out)
        self.assertIn(f"{EXIT}code=2\n", out)
        self.assertEqual((err, self.tools.commands), ("", []))

    def test_handout_exits_1_with_the_tool_when_pandoc_is_missing(self):
        with mock.patch.object(pdf, "tool_path", return_value=None):
            out = self.runs(1, self.first)
        self.assertIn(PANDOC_CAUSE, out)
        self.assertIn(f"{EXIT}code=1\n", out)
        self.assertEqual(self.tools.commands, [])

    def test_handout_exits_1_with_the_tool_when_word_is_missing(self):
        with mock.patch.object(pdf, "word_ready", return_value=WORD_CAUSE):
            out = self.runs(1, self.first)
        self.assertIn(f"[pipelines] fail name=word cause={WORD_CAUSE}\n", out)
        self.assertIn(f"{EXIT}code=1\n", out)
        self.assertEqual(self.tools.commands, [])

    def test_handout_builds_the_reference_then_each_docx_and_pdf_in_the_out_folder(self):
        folder = self.root / "pdfs"
        out = self.runs(0, self.first, self.second, out=folder)
        reference = self.tools.commands[0][2]
        self.assertEqual(Path(reference).name, "reference.docx")
        self.assertEqual(
            self.tools.commands,
            [
                reference_command(reference),
                build_command(self.first, folder / "first.docx", reference),
                word_command(folder / "first.docx", folder / "first.pdf"),
                build_command(self.second, folder / "second.docx", reference),
                word_command(folder / "second.docx", folder / "second.pdf"),
            ],
        )
        self.assertEqual(
            self.tools.timeouts, [TOOL_TIMEOUT, TOOL_TIMEOUT, WORD_TIMEOUT_SECONDS, TOOL_TIMEOUT, WORD_TIMEOUT_SECONDS]
        )
        self.assertFalse(Path(reference).parent.exists())
        self.assertIn(f"{ENTRY}command=handout markdown={self.first} {self.second} out={folder}\n", out)
        self.assertIn(f"[pipelines] step name=reference docx={reference}\n", out)
        self.assertIn(
            f"[pipelines] step name=handout markdown={self.first} docx={folder / 'first.docx'} tables=1\n", out
        )
        self.assertIn(f"[pipelines] exit name=word code=0 pdf={folder / 'second.pdf'}\n", out)
        self.assertIn(f"{EXIT}code=0 files=2\n", out)

    def test_handout_writes_each_pdf_next_to_its_markdown_file_without_out(self):
        one = self.markdown("one/first.md")
        two = self.markdown("two/second.md")
        out = self.runs(0, one, two)
        reference = self.tools.commands[0][2]
        expected = [word_command(path.with_suffix(DOCX_SUFFIX), path.with_suffix(".pdf")) for path in (one, two)]
        self.assertEqual(self.tools.commands[2::2], expected)
        self.assertEqual(build_command(two, two.with_suffix(DOCX_SUFFIX), reference), self.tools.commands[3])
        self.assertIn(f"{ENTRY}command=handout markdown={one} {two} out=None\n", out)
        self.assertIn(f"{EXIT}code=0 files=2\n", out)

    def test_handout_gives_the_reference_the_page_layout_of_the_handout(self):
        self.runs(0, self.first)
        section = opened(self.tools.reference).sections[0]
        self.assertEqual((section.page_width.twips, section.page_height.twips), (twips(210), twips(297)))
        self.assertEqual((section.left_margin.twips, section.top_margin.twips), (twips(20), twips(5)))
        style = opened(self.tools.reference).styles["Compact"]
        expected = (style.font.size, style.paragraph_format.space_after, style.paragraph_format.line_spacing)
        self.assertEqual(expected, (11 * PT_EMU, 4 * PT_EMU, 1.0))

    def test_handout_flattens_the_tables_of_each_docx_before_word(self):
        self.runs(0, self.first)
        table = opened(self.tools.docx).tables[0]
        self.assertEqual(len(table.rows), 3)
        keeps = [
            paragraph.paragraph_format.keep_with_next for cell in table.rows[0].cells for paragraph in cell.paragraphs
        ]
        self.assertEqual(keeps, [True, True])
        self.assertEqual([len(row._tr.trPr.findall(qn("w:cantSplit"))) for row in table.rows], [1, 1, 1])

    def test_handout_relays_the_output_of_a_successful_pandoc_as_notes(self):
        self.tools.pandoc_outputs = ["", "[WARNING] could not convert the math\n"]
        out = self.runs(0, self.first)
        self.assertIn("[pipelines] note name=pandoc [WARNING] could not convert the math\n", out)

    def test_handout_stops_with_the_output_when_pandoc_fails_on_a_file(self):
        self.tools.pandoc_codes = [0, 1]
        self.tools.pandoc_outputs = ["", "[ERROR] the input holds no markdown\n"]
        out = self.runs(1, self.first, self.second)
        reference = self.tools.commands[0][2]
        target = self.first.with_suffix(DOCX_SUFFIX)
        expected = [reference_command(reference), build_command(self.first, target, reference)]
        self.assertEqual(self.tools.commands, expected)
        self.assertIn("[pipelines] fail name=pandoc [ERROR] the input holds no markdown\n", out)
        self.assertIn("[pipelines] exit name=pandoc code=1\n", out)
        self.assertIn(f"{EXIT}code=1 files=0\n", out)

    def test_handout_stops_with_the_exit_code_when_word_fails_on_the_first_file(self):
        self.tools.pdfs = [False]
        self.tools.word_codes = [1]
        self.tools.word_outputs = ["word: start docx=a\nword: fail line=96 the file is corrupt\n"]
        out = self.runs(1, self.first, self.second)
        self.assertEqual(len(self.tools.commands), 3)
        self.assertIn("word: fail line=96 the file is corrupt\n", out)
        self.assertIn("[pipelines] exit name=word code=1 pdf=none\n", out)
        self.assertIn(f"{EXIT}code=1 files=0\n", out)

    def test_handout_stops_with_the_path_when_word_leaves_no_pdf_for_the_second_file(self):
        self.tools.pdfs = [True, False]
        folder = self.root / "pdfs"
        out = self.runs(1, self.first, self.second, out=folder)
        second = folder / "second.pdf"
        self.assertEqual(len(self.tools.commands), 5)
        self.assertIn(f"[pipelines] fail name=word error=Word wrote no pdf at {second}\n", out)
        self.assertIn("[pipelines] exit name=word code=0 pdf=none\n", out)
        self.assertIn(f"{EXIT}code=1 files=1\n", out)

    def test_handout_stops_with_the_path_when_pandoc_writes_no_reference_docx(self):
        self.tools.reference_file = False
        out = self.runs(1, self.first)
        reference = self.tools.commands[0][2]
        self.assertEqual(self.tools.commands, [reference_command(reference)])
        self.assertIn(f"[pipelines] fail name=pandoc error=pandoc wrote no reference docx at {reference}\n", out)
        self.assertIn(f"{EXIT}code=1 files=0\n", out)

    def test_handout_stops_with_the_path_when_pandoc_writes_no_docx_for_a_file(self):
        self.tools.docx_files = False
        out = self.runs(1, self.first)
        reference = self.tools.commands[0][2]
        target = self.first.with_suffix(DOCX_SUFFIX)
        expected = [reference_command(reference), build_command(self.first, target, reference)]
        self.assertEqual(self.tools.commands, expected)
        self.assertIn(f"[pipelines] fail name=pandoc error=pandoc wrote no docx at {target}\n", out)
        self.assertIn(f"{EXIT}code=1 files=0\n", out)

    def test_handout_fails_with_the_output_when_pandoc_cannot_print_the_reference(self):
        self.tools.pandoc_codes = [1]
        self.tools.pandoc_outputs = ["pandoc: Unknown data file reference.docx\n"]
        out = self.runs(1, self.first)
        reference = self.tools.commands[0][2]
        self.assertEqual(self.tools.commands, [reference_command(reference)])
        self.assertIn("pandoc: Unknown data file reference.docx\n", out)
        self.assertIn(f"{EXIT}code=1 files=0\n", out)

    def test_handout_notes_when_two_files_write_the_same_pdf(self):
        one = self.markdown("one/notes.md")
        two = self.markdown("two/notes.md")
        folder = self.root / "pdfs"
        out = self.runs(0, one, two, out=folder)
        self.assertEqual(len(self.tools.commands), 5)
        self.assertIn(f"[pipelines] note name=handout pdf={folder / 'notes.pdf'} written again by {two}\n", out)
        self.assertIn(f"{EXIT}code=0 files=2\n", out)


class NotebookCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.tools = Tools()
        paths = {"pandoc": PANDOC, "typst": TYPST}
        for patcher in (
            mock.patch.object(pdf, "run_process", self.tools),
            mock.patch.object(pdf, "tool_path", side_effect=paths.get),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def notebook(self, cells: list, metadata: dict | None = None) -> Path:
        data = {"cells": cells, "metadata": metadata or {}}
        path = self.root / "notes.ipynb"
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def standard(self) -> Path:
        outputs = [stream("hi\n"), display({"image/png": PNG_BASE64}), display({"text/plain": "3"}, "execute_result")]
        return self.notebook(
            [
                cell("markdown", "# Notes\n\nIntro *text*."),
                cell("code", 'print("hi")', outputs),
                cell("markdown", "## Section\n\n- a\n- b"),
            ]
        )

    def printed(self, path: Path, *extra: str) -> tuple[int, str, str]:
        return called(["notebook", "--notebook", str(path), "--out", str(self.root / "notes.pdf"), *extra])

    def runs(self, code: int, path: Path, *extra: str) -> str:
        got, out, err = self.printed(path, *extra)
        self.assertEqual((got, err), (code, ""))
        return out

    def work(self) -> Path:
        return Path(self.tools.commands[-1][2]).parent

    def test_notebook_prints_the_usage_and_exits_2_when_an_option_is_missing(self):
        code, out, err = called(["notebook", "--notebook", "notes.ipynb"])
        self.assertEqual((code, out), (2, ""))
        self.assertIn(ARGUMENTS, err)
        self.assertIn(NOTEBOOK_USAGE_LINE, err)
        self.assertEqual(self.tools.commands, [])

    def test_notebook_exits_2_with_the_path_when_the_notebook_is_missing(self):
        path = self.root / "missing.ipynb"
        code, out, err = self.printed(path)
        self.assertEqual(code, 2)
        self.assertIn(f"[pipelines] fail name=pdf error=missing notebook {path}\n", out)
        self.assertIn(f"{EXIT}code=2\n", out)
        self.assertEqual((err, self.tools.commands), ("", []))

    def test_notebook_exits_1_with_the_tool_when_pandoc_or_typst_is_missing(self):
        path = self.standard()
        for tool, cause in (("pandoc", PANDOC_CAUSE), ("typst", TYPST_CAUSE)):
            paths = {"pandoc": PANDOC, "typst": TYPST, tool: None}
            with self.subTest(tool=tool), mock.patch.object(pdf, "tool_path", side_effect=paths.get):
                out = self.runs(1, path)
            self.assertIn(cause, out)
            self.assertIn(f"{EXIT}code=1\n", out)
            self.assertEqual(self.tools.commands, [])

    def test_notebook_exits_1_with_the_error_when_the_notebook_is_not_json(self):
        path = self.root / "broken.ipynb"
        path.write_text("not json", encoding="utf-8")
        out = self.runs(1, path)
        self.assertIn(f"{ENTRY}command=notebook notebook={path} out={self.root / 'notes.pdf'} title=None\n", out)
        self.assertIn("[pipelines] fail name=pdf error=JSONDecodeError: ", out)
        self.assertIn(f"{EXIT}code=1\n", out)
        self.assertEqual(self.tools.commands, [])

    def test_notebook_prints_the_cells_in_order_with_the_first_heading_as_the_title(self):
        path = self.standard()
        out = self.runs(0, path)
        work, pdf = self.work(), self.root / "notes.pdf"
        expected = [convert_command(work, name) for name in ("title", "cell-1", "cell-3")]
        self.assertEqual(self.tools.commands, expected + [compile_command(work, pdf)])
        self.assertEqual(self.tools.timeouts, [TOOL_TIMEOUT] * 4)
        self.assertEqual(self.tools.markdown, ["Notes", "\nIntro *text*.", "## Section\n\n- a\n- b"])
        self.assertEqual(self.tools.pictures, {"cell-2-2.png": PNG})
        body = raw_block('print("hi")', 8, ', lang: "python"') + raw_block("hi\n", 7)
        expected = SETUP + title_block("<title> Notes") + "<cell-1> \nIntro *text*.\n\n" + body
        expected += picture_block("cell-2-2.png") + raw_block("3", 7) + "<cell-3> ## Section\n\n- a\n- b\n\n"
        self.assertEqual(self.tools.typst, expected)
        self.assertFalse(work.exists())
        self.assertIn(f"{ENTRY}command=notebook notebook={path} out={pdf} title=None\n", out)
        self.assertIn(f"{NOTEBOOK_STEP}cells=3 markdown=2 code=1 language=python\n", out)
        self.assertIn("[pipelines] exit name=typst code=0\n", out)
        self.assertIn(f"{EXIT}code=0 pdf={pdf}\n", out)

    def test_notebook_uses_the_title_option_and_keeps_the_first_heading_in_the_body(self):
        path = self.standard()
        out = self.runs(0, path, "--title", "My notes")
        work, pdf = self.work(), self.root / "notes.pdf"
        expected = [convert_command(work, "cell-1"), convert_command(work, "cell-3"), compile_command(work, pdf)]
        self.assertEqual(self.tools.commands, expected)
        self.assertEqual(self.tools.markdown, ["# Notes\n\nIntro *text*.", "## Section\n\n- a\n- b"])
        self.assertIn(f"{ENTRY}command=notebook notebook={path} out={pdf} title=My notes\n", out)
        self.assertTrue(self.tools.typst.startswith(SETUP + title_block('#"My notes"')))
        self.assertIn("<cell-1> # Notes\n\nIntro *text*.\n\n", self.tools.typst)

    def test_notebook_uses_the_notebook_name_as_the_title_when_no_heading_is_level_1(self):
        path = self.notebook([cell("markdown", "## Deeper only\n\nText.")])
        self.runs(0, path)
        work = self.work()
        expected = [convert_command(work, "cell-1"), compile_command(work, self.root / "notes.pdf")]
        self.assertEqual(self.tools.commands, expected)
        self.assertEqual(self.tools.typst, SETUP + title_block('#"notes"') + "<cell-1> ## Deeper only\n\nText.\n\n")

    def test_notebook_takes_the_first_level_1_heading_outside_code_as_the_title(self):
        source = (
            "## Deeper\n\n```python\n# in a fence\n```\n\n    # indented code\n\n#NoSpace\n\n# Real title #\n\nAfter."
        )
        self.printed(self.notebook([cell("markdown", source)]))
        self.assertEqual(self.tools.markdown[0], "Real title #")
        self.assertEqual(
            self.tools.markdown[1],
            "## Deeper\n\n```python\n# in a fence\n```\n\n    # indented code\n\n#NoSpace\n\n\nAfter.",
        )

    def test_notebook_tracks_a_fence_by_its_marks_and_its_length(self):
        source = (
            "~~~\n# in a tilde fence\n```\n# still tilde\n~~~\n\n"
            "````\n# in a long fence\n```\n# still inside\n````\n\n# After"
        )
        self.printed(self.notebook([cell("markdown", source)]))
        body = (
            "~~~\n# in a tilde fence\n```\n# still tilde\n~~~\n\n````\n# in a long fence\n```\n# still inside\n````\n"
        )
        self.assertEqual(self.tools.markdown, ["After", body])

    def test_notebook_ignores_a_backtick_fence_with_backticks_in_its_info_string(self):
        self.printed(self.notebook([cell("markdown", "``` a`b\n# Title right after\n")]))
        self.assertEqual(self.tools.markdown, ["Title right after", "``` a`b\n"])

    def test_notebook_does_not_carry_an_open_fence_into_the_next_cell(self):
        cells = [
            cell("markdown", "```\ncode\n# no title here"),
            cell("markdown", "Plain text"),
            cell("markdown", "# Title in the third cell"),
        ]
        self.printed(self.notebook(cells))
        self.assertEqual(self.tools.markdown[0], "Title in the third cell")

    def test_notebook_prints_streams_errors_and_plain_results_as_text_under_the_code(self):
        error = {
            "output_type": "error",
            "ename": "ZeroDivisionError",
            "evalue": "division by zero",
            "traceback": ["..."],
        }
        outputs = [
            stream("warn\n", "stderr"),
            error,
            display({"text/plain": "42", "text/html": "<b>42</b>"}, "execute_result"),
        ]
        path = self.notebook([cell("code", "1 / 0", outputs)])
        out = self.runs(0, path)
        code_block = raw_block("1 / 0", 8, ', lang: "python"')
        shown = raw_block("warn\n", 7) + raw_block("ZeroDivisionError: division by zero", 7) + raw_block("42", 7)
        self.assertEqual(self.tools.typst, SETUP + title_block('#"notes"') + code_block + shown)
        self.assertIn("[pipelines] note name=notebook cell=1 output=3 left out text/html\n", out)

    def test_notebook_notes_each_output_and_cell_it_cannot_print(self):
        outputs = [
            display({"text/html": "<b>x</b>"}),
            {"output_type": "update_display_data", "data": {}},
            display({}),
            7,
        ]
        path = self.notebook([cell("code", "pass", outputs), cell("raw", "\\newpage")])
        out = self.runs(0, path)
        self.assertEqual(self.tools.typst, SETUP + title_block('#"notes"') + raw_block("pass", 8, ', lang: "python"'))
        self.assertIn("[pipelines] note name=notebook cell=1 output=1 skipped holds text/html\n", out)
        self.assertIn("[pipelines] note name=notebook cell=1 output=2 skipped has type 'update_display_data'\n", out)
        self.assertIn("[pipelines] note name=notebook cell=1 output=3 skipped holds no data\n", out)
        self.assertIn("[pipelines] note name=notebook cell=1 output=4 skipped is not an object\n", out)
        self.assertIn("[pipelines] note name=notebook cell=2 skipped kind=raw\n", out)
        self.assertIn(f"{NOTEBOOK_STEP}cells=2 markdown=0 code=1 language=python\n", out)

    def test_notebook_exits_1_with_the_cell_when_a_picture_is_not_a_png(self):
        pictures = (base64.b64encode(b"not a png").decode("ascii"), "abcde", {"width": 2})
        for data in pictures:
            with self.subTest(data=data):
                path = self.notebook([cell("code", "plot()", [display({"image/png": data})])])
                out = self.runs(1, path)
                self.assertIn(
                    "[pipelines] fail name=pdf error=NotebookError: cell 1 output 1 holds no png picture\n", out
                )
                self.assertIn(f"{EXIT}code=1\n", out)
        self.assertEqual(self.tools.commands, [])

    def test_notebook_exits_1_with_the_output_when_typst_fails(self):
        self.tools.typst_codes = [1]
        self.tools.typst_outputs = ["error: unknown variable: x\n  = source.typ:2:1\n"]
        code, out, err = self.printed(self.standard())
        self.assertEqual((code, err), (1, ""))
        self.assertIn("[pipelines] fail name=typst error: unknown variable: x\n", out)
        self.assertIn("[pipelines] fail name=typst   = source.typ:2:1\n", out)
        self.assertIn("[pipelines] exit name=typst code=1\n", out)
        self.assertIn(f"{EXIT}code=1\n", out)

    def test_notebook_exits_1_with_the_path_when_typst_leaves_no_pdf(self):
        self.tools.typst_pdf = False
        pdf = self.root / "notes.pdf"
        code, out, err = self.printed(self.standard())
        self.assertEqual((code, err), (1, ""))
        self.assertIn(f"[pipelines] fail name=typst error=typst wrote no pdf at {pdf}\n", out)
        self.assertIn("[pipelines] exit name=typst code=0\n", out)
        self.assertIn(f"{EXIT}code=1\n", out)

    def test_notebook_exits_1_with_the_output_when_pandoc_fails_on_a_cell(self):
        self.tools.pandoc_codes = [0, 1]
        self.tools.pandoc_outputs = ["", "[ERROR] cannot parse\n"]
        code, out, err = self.printed(self.standard())
        self.assertEqual((code, err), (1, ""))
        self.assertEqual(len(self.tools.commands), 2)
        self.assertIn("[pipelines] fail name=pandoc [ERROR] cannot parse\n", out)
        self.assertIn("[pipelines] fail name=pdf error=ToolError: pandoc wrote no typst for cell-1\n", out)
        self.assertIn(f"{EXIT}code=1\n", out)

    def test_notebook_exits_1_with_the_error_when_the_file_is_not_a_notebook(self):
        cases = (
            ({"nbformat": 4}, "the notebook holds no list of cells"),
            ({"cells": {}}, "the notebook holds no list of cells"),
            ({"cells": [1]}, "cell 1 is not an object"),
            ({"cells": [{"source": "x"}]}, "cell 1 has no type"),
            ({"cells": [cell("code", "x", 5)]}, "cell 1 holds no list of outputs"),
        )
        for data, message in cases:
            with self.subTest(data=data):
                path = self.root / "broken.ipynb"
                path.write_text(json.dumps(data), encoding="utf-8")
                out = self.runs(1, path)
                self.assertIn(f"[pipelines] fail name=pdf error=NotebookError: {message}\n", out)
                self.assertIn(f"{EXIT}code=1\n", out)
        self.assertEqual(self.tools.commands, [])

    def test_notebook_takes_the_code_language_from_the_kernelspec(self):
        for metadata, language in (
            ({"kernelspec": {"language": "julia"}}, "julia"),
            ({"kernelspec": {"language": 5}}, "python"),
        ):
            with self.subTest(metadata=metadata):
                out = self.runs(0, self.notebook([cell("code", "x = 1")], metadata))
                self.assertIn(f"{NOTEBOOK_STEP}cells=1 markdown=0 code=1 language={language}\n", out)
                self.assertEqual(
                    self.tools.typst, SETUP + title_block('#"notes"') + raw_block("x = 1", 8, f', lang: "{language}"')
                )

    def test_notebook_creates_the_pdf_folder_from_a_relative_path(self):
        path = self.standard()
        previous = os.getcwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, previous)
        code, out, err = called(["notebook", "--notebook", str(path), "--out", "deep/er/notes.pdf"])
        self.assertEqual((code, err), (0, ""))
        target = self.root / "deep" / "er" / "notes.pdf"
        self.assertEqual(self.tools.commands[-1], compile_command(self.work(), target))
        self.assertTrue(target.is_file())

    def test_notebook_cleans_the_text_it_prints(self):
        text = "a\tb\r\n\x1b[31mred\x1b[0m\x00c\x07\ud800d\u200b"
        code, out, err = self.printed(self.notebook([cell("code", "x = 1", [stream(text)])]))
        self.assertEqual((code, err), (0, ""))
        self.assertIn(raw_block("a   b\nredcd", 7), self.tools.typst)

    def test_notebook_prints_nothing_for_an_empty_code_cell_and_an_empty_stream(self):
        cells = [cell("code", "   \n", [stream("\n")]), cell("markdown", "  ")]
        code, out, err = self.printed(self.notebook(cells))
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(self.tools.commands, [compile_command(self.work(), self.root / "notes.pdf")])
        self.assertEqual(self.tools.typst, SETUP + title_block('#"notes"'))
        self.assertNotIn("[pipelines] note name=", out)

    def test_notebook_cuts_wide_code_and_output_lines_at_the_column_limit(self):
        outputs = [stream("z" * 115 + "w\n" + "short\n"), stream("y" * 114)]
        path = self.notebook([cell("code", "x" * 101 + "\n" + "v", outputs)])
        self.runs(0, path)
        code_block = raw_block("x" * 100 + "\nx\nv", 8, ', lang: "python"')
        expected = SETUP + title_block('#"notes"') + code_block + raw_block("z" * 114 + "\nzw\nshort\n", 7)
        self.assertEqual(self.tools.typst, expected + raw_block("y" * 114, 7))

    def test_notebook_prints_each_picture_at_its_natural_width_up_to_the_text_width(self):
        path = self.notebook([cell("code", "plot()", [display({"image/png": PNG_BASE64})])])
        self.runs(0, path)
        expected = SETUP + title_block('#"notes"') + raw_block("plot()", 8, ', lang: "python"')
        self.assertEqual(self.tools.typst, expected + picture_block("cell-1-1.png"))


class ReaderCase(unittest.TestCase):
    def test_cut_splits_lines_longer_than_the_limit_and_keeps_every_character(self):
        cases = (
            ("", 4, ""),
            ("\n\n", 4, "\n\n"),
            ("abcd", 4, "abcd"),
            ("abcde", 4, "abcd\ne"),
            ("abcdefghij", 4, "abcd\nefgh\nij"),
            ("ab\ncdefgh", 4, "ab\ncdef\ngh"),
            ("a\u0301bcd\u0301e", 3, "a\u0301b\ncd\u0301\ne"),
            ("abc\u0301de", 3, "ab\nc\u0301d\ne"),
            ("abc\u0301\u0302defg", 4, "ab\nc\u0301\u0302d\nefg"),
            ("ab\u0301cd", 1, "a\nb\u0301\nc\nd"),
            ("\u0301\u0301\u0301\u0301\u0301", 2, "\u0301\u0301\u0301\u0301\u0301"),
        )
        for text, limit, expected in cases:
            with self.subTest(text=text, limit=limit):
                self.assertEqual(pdf.cut(text, limit), expected)
                self.assertEqual(pdf.cut(expected, limit), expected)

    def test_clean_removes_terminal_colors_and_controls_and_expands_tabs(self):
        cases = (
            ("\x1b[31mred\x1b[0m", "red"),
            ("\x1b]8;;https://example.com\x07link\x1b]8;;\x07", "link"),
            ("a\r\nb\rc", "a\nb\nc"),
            ("a\tb\n\tc", "a   b\n    c"),
            ("a\x00b\x07c\x85d\ud800e", "abcde"),
            ("Xin chào, đây là một dòng", "Xin chào, đây là một dòng"),
            ("👩‍💻 x", "👩💻 x"),
            ("", ""),
        )
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(pdf.clean(text), expected)

    def test_literal_escapes_like_json_and_drops_what_typst_cannot_hold(self):
        cases = (
            ("plain", '"plain"'),
            ('a"b\\c', '"a\\"b\\\\c"'),
            ("a\nb\tc\rd", '"a\\nb\\tc\\rd"'),
            ("a\x00b\ud800c\u200b", '"abc"'),
            ("Xin chào", '"Xin chào"'),
            ('""', '"\\"\\""'),
            ("\\", '"\\\\"'),
        )
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(pdf.literal(text), expected)
                self.assertIsInstance(json.loads(expected), str)


class ColumnsCase(unittest.TestCase):
    def test_the_column_limits_fill_the_measured_text_width(self):
        for size, columns, given in ((7, 114, pdf.OUTPUT_COLUMNS), (8, 100, pdf.CODE_COLUMNS)):
            with self.subTest(size=size):
                self.assertEqual(given, columns)
                self.assertLessEqual(columns * MEASURED_CHAR_PT[size], MEASURED_TEXT_WIDTH_PT)
                self.assertGreater((columns + 1) * MEASURED_CHAR_PT[size], MEASURED_TEXT_WIDTH_PT)


if __name__ == "__main__":
    unittest.main()
