import contextlib
import io
import math
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path, PurePosixPath
from unittest import mock
from zipfile import ZipFile

from openpyxl import load_workbook

from pipelines import xlsx
from pipelines.config.docx import CORE_PART
from pipelines.config.xlsx import HEADER_FILL_COLOR
from pipelines.source import SourceError

REPO = Path(__file__).resolve().parents[2]
SCRIPT_TIMEOUT = 120
BARRIER_TIMEOUT = 10
CELL_LIMIT = 32767
SHEET_NAME_LIMIT = 31
LONG_NAME = "n" * 40
WORKBOOK = "tables.xlsx"


def put(path: Path, data: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data, encoding="utf-8", newline="\n")


def core_xml(target: Path) -> str:
    with ZipFile(target) as archive:
        return archive.read(CORE_PART).decode("utf-8")


def launched(arguments: list[str]) -> tuple[int, str]:
    command = [sys.executable, "-B", "-m", "pipelines", *arguments]
    process = subprocess.Popen(
        command, cwd=REPO, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    )
    try:
        output, _ = process.communicate(timeout=SCRIPT_TIMEOUT)
    except subprocess.TimeoutExpired:
        process.kill()
        process.communicate(timeout=SCRIPT_TIMEOUT)
        raise
    return process.returncode, output


def column(cells: tuple[str, ...]) -> str:
    return "v\n" + "\n".join(cells) + "\n"


def cell_values(sheet, first: int, last: int) -> list:
    return [sheet.cell(row, 1).value for row in range(first, last + 1)]


class SheetCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def table(self, name: str, text: str) -> xlsx.TableFile:
        path = self.root / name
        put(path, text)
        return xlsx.read_one(path)

    def build(self, *tables: xlsx.TableFile):
        target = self.root / WORKBOOK
        xlsx.compose(list(tables)).save(target)
        return target, load_workbook(target)

    def test_each_table_becomes_1_sheet_named_by_its_stem_in_the_given_order(self):
        first = self.table("alpha.csv", "x,y\n")
        second = self.table("beta.tsv", "p\tq\n")
        book = self.build(second, first)[1]
        self.assertEqual(book.sheetnames, ["beta", "alpha"])
        self.assertEqual(book.active.title, "beta")

    def test_a_sheet_holds_its_header_and_its_rows_as_text(self):
        table = self.table("data.csv", '2024,note\n"Ann","a,b"\nBo,\n')
        sheet = self.build(table)[1]["data"]
        self.assertEqual(
            [[cell.value for cell in row] for row in sheet.iter_rows()],
            [["2024", "note"], ["Ann", "a,b"], ["Bo", None]],
        )

    def test_the_header_row_is_bold_and_filled_and_the_body_is_plain(self):
        sheet = self.build(self.table("data.csv", "x,y\n1,2\n"))[1]["data"]
        for cell in sheet[1]:
            self.assertIs(cell.font.bold, True)
            self.assertEqual(cell.fill.fill_type, "solid")
            self.assertEqual(str(cell.fill.fgColor.rgb)[-len(HEADER_FILL_COLOR) :], HEADER_FILL_COLOR)
        for cell in sheet[2]:
            self.assertFalse(cell.font.bold)
            self.assertIsNone(cell.fill.fill_type)

    def test_the_header_row_is_frozen(self):
        sheet = self.build(self.table("data.csv", "x\n1\n"))[1]["data"]
        self.assertEqual(sheet.freeze_panes, "A2")

    def test_column_widths_fit_the_longest_cell_under_the_cap(self):
        short, exact, over = "a" * 59, "b" * 60, "c" * 61
        sheet = self.build(self.table("data.csv", f"x,y,z,n,w\n,{short},{exact},{over},1.5\n"))[1]["data"]
        self.assertEqual([sheet.column_dimensions[letter].width for letter in "ABCDE"], [3, 61, 62, 62, 5])

    def test_integer_and_decimal_cells_become_numbers(self):
        cells = ("12", "-7", "+5", "007", "2.5", "-0.25", ".5", "5.", "1e5", "1E-3")
        sheet = self.build(self.table("data.csv", column(cells)))[1]["data"]
        self.assertEqual(cell_values(sheet, 2, 11), [12, -7, 5, 7, 2.5, -0.25, 0.5, 5, 100000, 0.001])

    def test_other_text_stays_text(self):
        cells = ("1_000", "0x10", "nan", "inf", "1e999", "12abc", "1 000", "１２", "2024-01-02", " 12", "12 ")
        sheet = self.build(self.table("data.csv", column(cells)))[1]["data"]
        self.assertEqual(cell_values(sheet, 2, 12), list(cells))

    def test_an_integer_with_more_than_15_digits_stays_text(self):
        cells = ("123456789012345", "1234567890123456", "9007199254740993", "-1234567890123456")
        sheet = self.build(self.table("data.csv", column(cells)))[1]["data"]
        self.assertEqual(
            cell_values(sheet, 2, 5), [123456789012345, "1234567890123456", "9007199254740993", "-1234567890123456"]
        )

    def test_a_long_decimal_becomes_a_number(self):
        source = "0.123456789012345678901234567890"
        value = cell_values(self.build(self.table("data.csv", column((source,))))[1]["data"], 2, 2)[0]
        self.assertTrue(math.isclose(value, 0.123456789012345678901234567890, rel_tol=1e-15), value)

    def test_an_empty_cell_reads_back_empty_and_is_absent_from_the_sheet(self):
        target, book = self.build(self.table("data.csv", "x,y\n,\n"))
        self.assertEqual([cell.value for cell in book["data"][2]], [None, None])
        with ZipFile(target) as archive:
            xml = archive.read("xl/worksheets/sheet1.xml").decode("utf-8")
        self.assertNotIn('<c r="A2"', xml)
        self.assertNotIn('<c r="B2"', xml)

    def test_a_cell_over_the_excel_limit_stops_the_build_with_its_row_and_column(self):
        self.build(self.table("fit.csv", "x\n" + "x" * CELL_LIMIT + "\n"))
        with self.assertRaises(SourceError) as caught:
            self.table("over.csv", "x,y\n" + "x" * (CELL_LIMIT + 1) + ",1\n")
        over = self.root / "over.csv"
        self.assertEqual(
            caught.exception.cause,
            f"{over}: row 2 column 1 holds {CELL_LIMIT + 1} characters, a cell holds {CELL_LIMIT} at most",
        )

    def test_a_sheet_name_is_cut_at_31_characters(self):
        title = self.build(self.table(f"{LONG_NAME}.csv", "x\n"))[1].sheetnames[0]
        self.assertEqual((title, len(title)), (LONG_NAME[:SHEET_NAME_LIMIT], SHEET_NAME_LIMIT))

    def test_tables_with_one_stem_get_a_number_suffix_without_regard_to_case(self):
        cases = (
            (("one/a.csv", "two/a.tsv", "three/A.csv"), ["a", "a-2", "A-3"]),
            (("three/A.csv", "one/a.csv"), ["A", "a-2"]),
        )
        for names, expected in cases:
            with self.subTest(names=names):
                tables = [self.table(name, "x\n") for name in names]
                self.assertEqual(self.build(*tables)[1].sheetnames, expected)

    def test_a_cut_name_keeps_room_for_its_suffix(self):
        first = self.table(f"one/{LONG_NAME}.csv", "x\n")
        second = self.table(f"two/{LONG_NAME}x.csv", "x\n")
        titles = self.build(first, second)[1].sheetnames
        self.assertEqual(titles, [LONG_NAME[:31], LONG_NAME[:29] + "-2"])
        self.assertEqual([len(title) for title in titles], [31, 31])

    def test_characters_that_a_sheet_name_cannot_hold_are_replaced(self):
        self.assertEqual(xlsx.sheet_title(Path("anywhere/re[s]ults: v2?*.csv"), set()), "re_s_ults_ v2__")
        self.assertEqual(xlsx.sheet_title(PurePosixPath("d/a\\b.csv"), set()), "a_b")
        self.assertEqual(xlsx.sheet_title(Path("d/'data.csv"), set()), "_data")
        self.assertEqual(xlsx.sheet_title(Path("d/[].csv"), set()), "__")
        self.assertEqual(xlsx.sheet_title(Path("d/   .csv"), set()), "sheet")

    def test_the_creator_and_the_last_modifier_are_blank(self):
        target, book = self.build(self.table("data.csv", "x\n"))
        xml = core_xml(target)
        self.assertNotIn("openpyxl", xml)
        self.assertIsNotNone(re.search(r"<dc:creator[^>]*>\s*</dc:creator>", xml))
        self.assertIsNotNone(re.search(r"<cp:lastModifiedBy[^>]*>\s*</cp:lastModifiedBy>", xml))
        self.assertIn(book.properties.creator, ("", None))
        self.assertIn(book.properties.lastModifiedBy, ("", None))


class CommandCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def called(self, argv) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = xlsx.main(argv)
        return code, out.getvalue(), err.getvalue()

    def pair(self) -> tuple[Path, Path]:
        first, second = self.root / "one" / "a.csv", self.root / "two" / "b.tsv"
        put(first, "x,y\n1,2\n3,4\n")
        put(second, "p\tq\tr\n1\t2\t3\n")
        return first, second

    def test_the_workbook_is_written_beside_the_first_table_by_default(self):
        first, second = self.pair()
        target = first.parent / WORKBOOK
        code, out, err = self.called(["--tables", str(first), str(second)])
        self.assertEqual((code, err), (0, ""))
        book = load_workbook(target)
        self.assertEqual(book.sheetnames, ["a", "b"])
        self.assertEqual([[cell.value for cell in row] for row in book["b"].iter_rows()], [["p", "q", "r"], [1, 2, 3]])
        self.assertEqual(
            out,
            f"[pipelines] entry name=xlsx tables=[{first}, {second}] out={target}\n"
            f"[pipelines] ok name=xlsx step=read file={first} rows=2 columns=2\n"
            f"[pipelines] ok name=xlsx step=read file={second} rows=1 columns=3\n"
            f"[pipelines] ok name=xlsx step=xlsx file={target} sheets=[a, b]\n"
            f"[pipelines] exit name=xlsx code=0 file={target}\n",
        )

    def test_a_csv_sheet_splits_on_commas_and_a_tsv_sheet_on_tabs_with_typed_numbers(self):
        first, second = self.pair()
        code, out, err = self.called(
            ["--tables", str(first), str(second), "--out", str(self.root / "build" / "out.xlsx")]
        )
        self.assertEqual((code, err), (0, ""))
        book = load_workbook(self.root / "build" / "out.xlsx")
        self.assertEqual(book.sheetnames, ["a", "b"])
        self.assertEqual((book["a"]["A2"].value, type(book["a"]["A2"].value)), (1, int))
        self.assertEqual((book["a"]["B3"].value, type(book["a"]["B3"].value)), (4, int))
        self.assertEqual((book["b"]["C2"].value, type(book["b"]["C2"].value)), (3, int))
        self.assertEqual((book["a"]["A1"].value, type(book["a"]["A1"].value)), ("x", str))
        self.assertIn(f"[pipelines] exit name=xlsx code=0 file={self.root / 'build' / 'out.xlsx'}\n", out)

    def test_an_existing_workbook_is_replaced(self):
        first = self.root / "a.csv"
        put(first, "x\n")
        target = self.root / WORKBOOK
        target.write_bytes(b"old")
        code, out, err = self.called(["--tables", str(first)])
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(load_workbook(target).sheetnames, ["a"])

    def test_the_arguments_come_from_the_process_when_none_are_given(self):
        first = self.root / "a.csv"
        put(first, "x\n")
        with mock.patch.object(sys, "argv", ["pipelines", "--tables", str(first)]):
            code, out, err = self.called(None)
        self.assertEqual((code, err), (0, ""))
        self.assertTrue((self.root / WORKBOOK).is_file())

    def test_missing_tables_print_the_usage_and_exit_with_2(self):
        for argv in ([], ["--tables"]):
            with self.subTest(argv=argv):
                code, out, err = self.called(argv)
                self.assertEqual((code, out), (2, ""))
                self.assertIn("usage: python -m pipelines xlsx --tables <file> [...] [--out <file>]", err)

    def test_help_prints_the_usage_and_exits_with_0(self):
        code, out, err = self.called(["--help"])
        self.assertEqual((code, err), (0, ""))
        self.assertIn("usage: python -m pipelines xlsx --tables <file> [...] [--out <file>]", out)

    def test_a_missing_table_fails_with_its_path_and_writes_no_workbook(self):
        first, _ = self.pair()
        missing = self.root / "missing.csv"
        target = self.root / WORKBOOK
        code, out, err = self.called(["--tables", str(first), str(missing), "--out", str(target)])
        self.assertEqual((code, err), (1, ""))
        self.assertFalse(target.exists())
        self.assertEqual(
            out,
            f"[pipelines] entry name=xlsx tables=[{first}, {missing}] out={target}\n"
            f"[pipelines] fail name=xlsx error=SourceError: {missing} is missing or is not a file\n"
            "[pipelines] exit name=xlsx code=1\n",
        )

    def test_a_file_that_is_neither_csv_nor_tsv_is_refused(self):
        path = self.root / "notes.txt"
        put(path, "x\n")
        code, out, err = self.called(["--tables", str(path)])
        self.assertEqual((code, err), (1, ""))
        self.assertIn(f"[pipelines] fail name=xlsx error=SourceError: {path} is not a csv or a tsv file\n", out)

    def test_a_row_with_another_cell_count_names_its_line(self):
        path = self.root / "ragged.csv"
        put(path, "a,b\n1,2,3\n")
        code, out, err = self.called(["--tables", str(path)])
        self.assertEqual((code, err), (1, ""))
        self.assertIn(
            f"[pipelines] fail name=xlsx error=SourceError: {path}:2: a row holds 3 cells, the header holds 2\n", out
        )

    def test_a_cell_over_the_excel_limit_fails_before_any_workbook_is_written(self):
        path = self.root / "over.csv"
        put(path, "x\n" + "x" * (CELL_LIMIT + 1) + "\n")
        target = self.root / WORKBOOK
        code, out, err = self.called(["--tables", str(path)])
        self.assertEqual((code, err), (1, ""))
        self.assertFalse(target.exists())
        self.assertIn(f"row 2 column 1 holds {CELL_LIMIT + 1} characters, a cell holds {CELL_LIMIT} at most\n", out)

    def test_tables_are_read_at_the_same_time(self):
        first, second = self.pair()
        gate = threading.Barrier(2)
        real = xlsx.read_table

        def together(path, name, number, errors):
            gate.wait(BARRIER_TIMEOUT)
            return real(path, name, number, errors)

        with mock.patch.object(xlsx, "read_table", together):
            tables = xlsx.read_tables([first, second])
        self.assertEqual([table.path for table in tables], [first, second])

    def test_the_command_runs_through_the_pipelines_entry_point(self):
        first, _ = self.pair()
        code, output = launched(["xlsx", "--tables", str(first)])
        self.assertEqual(code, 0, output)
        self.assertIn("[pipelines] entry command=xlsx\n", output)
        self.assertIn(f"[pipelines] exit name=xlsx code=0 file={first.parent / WORKBOOK}\n", output)
        self.assertIn("[pipelines] exit command=xlsx code=0\n", output)


if __name__ == "__main__":
    unittest.main()
