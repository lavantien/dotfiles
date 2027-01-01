import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from zipfile import ZipFile

from PIL import Image
from pptx import Presentation
from pptx.enum.dml import MSO_FILL
from pptx.enum.shapes import MSO_SHAPE, MSO_SHAPE_TYPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.shapes.base import BaseShape
from pptx.slide import Slide

from pipelines import slides
from pipelines.slides import PictureError, PlanError

ARGUMENTS = "[pipelines] fail name=arguments error="
ENTRY = "[pipelines] entry name=slides "
EXIT = "[pipelines] exit name=slides "
STEP = "[pipelines] step name="
FAIL = "[pipelines] fail name="
KINDS = "title, section, bullets, columns, table and picture"
PICTURE = "picture.png"
PIXELS = (400, 200)
DPI = (96, 96)
PNG_FORMAT = "PNG"
USAGE = "usage: python -m pipelines slides --plan <python file> --out <pptx>\n"


def called(argv: list[str] | None = None) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = slides.main(argv)
    return code, out.getvalue(), err.getvalue()


def write_source(folder: Path, name: str, text: str) -> Path:
    path = folder / name
    path.write_bytes(text.encode("utf-8"))
    return path


def plan_source(plan_slides: object) -> str:
    return f"slides = {plan_slides!r}\n"


def make_picture(path: Path, pixels: tuple[int, int] = PIXELS) -> Path:
    Image.new("RGB", pixels, "white").save(path, format=PNG_FORMAT, dpi=DPI)
    return path


def sample() -> list[dict]:
    return [
        {"kind": "title", "title": "Deck title", "subtitle": "Subtitle", "lines": ["Line one", "Line two"]},
        {"kind": "section", "title": "Section one", "subtitle": "Why it matters"},
        {"kind": "bullets", "title": "Bullets", "items": ["First", "Second", "Third"]},
        {
            "kind": "columns",
            "title": "Columns",
            "columns": [
                {"heading": "Left", "items": ["Alpha", "Beta"]},
                {"heading": "Right", "items": ["Gamma", "Delta"]},
            ],
        },
        {"kind": "table", "title": "Table", "rows": [["Name", "Count"], ["A", "1"], ["B", ""]]},
        {"kind": "picture", "title": "Picture", "path": PICTURE, "caption": "A caption"},
    ]


def build(folder: Path, plan_slides: object) -> tuple[int, str, str, Path]:
    plan = write_source(folder, "plan.py", plan_source(plan_slides))
    out = folder / "deck.pptx"
    code, output, errors = called(["--plan", str(plan), "--out", str(out)])
    return code, output, errors, out


class SlideCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.picture = make_picture(self.folder / PICTURE)

    def refused(self, plan_slides: object, number: int, cause: str) -> None:
        with self.assertRaises(PlanError) as caught:
            slides.checked_slides(plan_slides, self.folder)
        error = caught.exception
        place = f"slide {number}" if number else "the plan"
        self.assertEqual((error.number, error.cause, str(error)), (number, cause, f"{place} {cause}"))
        self.assertNotIsInstance(error, PictureError)

    def test_a_slide_of_every_kind_passes_the_check(self):
        plan_slides = sample()
        checked = slides.checked_slides(plan_slides, self.folder)
        self.assertEqual(checked[:5], plan_slides[:5])
        self.assertEqual({**checked[5], "path": PICTURE}, plan_slides[5])
        self.assertEqual(checked[5]["path"], self.picture)

    def test_the_check_returns_copies_with_the_picture_path_resolved(self):
        plan_slides = sample()
        checked = slides.checked_slides(plan_slides, self.folder)
        self.assertEqual(checked[5]["path"], self.picture)
        self.assertIsNot(checked[5], plan_slides[5])
        self.assertEqual(plan_slides[5]["path"], PICTURE)

    def test_an_absolute_picture_path_stays_as_it_is(self):
        plan_slides = [{"kind": "picture", "title": "Picture", "path": str(self.picture)}]
        self.assertEqual(slides.checked_slides(plan_slides, self.folder)[0]["path"], self.picture)

    def test_the_plan_level_refusals_name_the_plan(self):
        for plan_slides, cause in [
            (None, "holds no list of slides"),
            ("slides", "holds no list of slides"),
            (5, "holds no list of slides"),
            ({}, "holds no list of slides"),
            ([], "holds no slide"),
        ]:
            with self.subTest(plan=plan_slides):
                self.refused(plan_slides, 0, cause)

    def test_the_slide_level_refusals_name_the_slide_and_the_cause(self):
        cases = [
            (None, "is not a dict of kind and content"),
            (["title"], "is not a dict of kind and content"),
            ({}, "has kind None outside title, section, bullets, columns, table and picture"),
            ({"title": "T"}, "has kind None outside title, section, bullets, columns, table and picture"),
            (
                {"kind": "chart", "title": "Chart"},
                "has kind 'chart' outside title, section, bullets, columns, table and picture",
            ),
            (
                {"kind": "Title", "title": "T"},
                "has kind 'Title' outside title, section, bullets, columns, table and picture",
            ),
            ({"kind": "title"}, "has no title"),
            ({"kind": "section", "title": ""}, "has title '', which is not a text"),
            ({"kind": "bullets", "title": "  "}, "has title '  ', which is not a text"),
            ({"kind": "table", "title": 5}, "has title 5, which is not a text"),
            ({"kind": "title", "title": "T", "subtitle": 5}, "has subtitle 5, which is not a text"),
            ({"kind": "section", "title": "T", "subtitle": ""}, "has subtitle '', which is not a text"),
            ({"kind": "title", "title": "T", "lines": "Line"}, "has lines 'Line', which is not a list of texts"),
            ({"kind": "title", "title": "T", "lines": []}, "has lines [], which is not a list of texts"),
            ({"kind": "title", "title": "T", "lines": ["A", ""]}, "has line 1 '', which is not a text"),
            ({"kind": "bullets", "title": "T"}, "has no items"),
            ({"kind": "bullets", "title": "T", "items": "A"}, "has items 'A', which is not a list of texts"),
            ({"kind": "bullets", "title": "T", "items": []}, "has items [], which is not a list of texts"),
            ({"kind": "bullets", "title": "T", "items": ["A", 5]}, "has item 1 5, which is not a text"),
            ({"kind": "columns", "title": "T"}, "has no columns"),
            (
                {"kind": "columns", "title": "T", "columns": [5]},
                "has column 0 5, which is not a dict of heading and items",
            ),
            ({"kind": "columns", "title": "T", "columns": [{"heading": "H"}]}, "has no items in column 0"),
            ({"kind": "columns", "title": "T", "columns": [{"items": ["A"]}]}, "has no heading in column 0"),
            (
                {"kind": "columns", "title": "T", "columns": [{"heading": 5, "items": ["A"]}]},
                "has heading 5 in column 0, which is not a text",
            ),
            (
                {"kind": "columns", "title": "T", "columns": [{"heading": "H", "items": ["A", ""]}]},
                "has item 1 '' in column 0, which is not a text",
            ),
            ({"kind": "table", "title": "T"}, "has no rows"),
            ({"kind": "table", "title": "T", "rows": "A"}, "has rows 'A', which is not a list of rows"),
            ({"kind": "table", "title": "T", "rows": []}, "has rows [], which is not a list of rows"),
            ({"kind": "table", "title": "T", "rows": ["A"]}, "has row 0 'A', which is not a list of cells"),
            ({"kind": "table", "title": "T", "rows": [[]]}, "has row 0 [], which is not a list of cells"),
            ({"kind": "table", "title": "T", "rows": [["A"], ["B", "C"]]}, "has row 1 with 2 cells, the header has 1"),
            ({"kind": "table", "title": "T", "rows": [["A"], [5]]}, "has cell 0 of row 1 5, which is not a string"),
            ({"kind": "picture", "title": "T"}, "has no path"),
            ({"kind": "picture", "title": "T", "path": ""}, "has path '', which is not a text"),
            ({"kind": "picture", "title": "T", "path": 5}, "has path 5, which is not a text"),
            (
                {"kind": "picture", "title": "T", "path": "missing.png", "caption": 5},
                "has caption 5, which is not a text",
            ),
        ]
        for plan_slides, cause in cases:
            with self.subTest(slide=plan_slides):
                self.refused([plan_slides], 1, cause)

    def test_the_lists_are_refused_one_past_their_limit(self):
        column = {"heading": "H", "items": ["A"]}
        for kind, key, limit, cause in [
            ("bullets", "items", 15, "has 16 items, 15 at most"),
            ("table", "rows", 12, "has 13 rows, 12 at most"),
            ("columns", "columns", 5, "has 6 columns, 5 at most"),
            ("title", "lines", 7, "has 8 lines, 7 at most"),
        ]:
            for count, refused in ((limit, False), (limit + 1, True)):
                with self.subTest(kind=kind, count=count):
                    value = {
                        "items": ["A"] * count,
                        "rows": [["A"]] * count,
                        "columns": [column] * count,
                        "lines": ["A"] * count,
                    }[key]
                    plan_slides = [{"kind": kind, "title": "T", key: value}]
                    if refused:
                        self.refused(plan_slides, 1, cause)
                    else:
                        self.assertEqual(len(slides.checked_slides(plan_slides, self.folder)[0][key]), count)

    def test_the_items_of_a_column_are_refused_one_past_their_limit(self):
        for count, refused in ((13, False), (14, True)):
            with self.subTest(count=count):
                column = {"heading": "H", "items": ["A"] * count}
                plan_slides = [{"kind": "columns", "title": "T", "columns": [column]}]
                if refused:
                    self.refused(plan_slides, 1, "has 14 items in column 0, 13 at most")
                else:
                    self.assertEqual(
                        len(slides.checked_slides(plan_slides, self.folder)[0]["columns"][0]["items"]), count
                    )

    def test_a_missing_picture_file_is_a_picture_error_that_names_the_path(self):
        for name in ("missing.png", "."):
            with self.subTest(name=name):
                plan_slides = [{"kind": "picture", "title": "Picture", "path": name}]
                with self.assertRaises(PictureError) as caught:
                    slides.checked_slides(plan_slides, self.folder)
                self.assertEqual(caught.exception.number, 1)
                self.assertEqual(caught.exception.cause, f"names {self.folder / name}, which is not a file")
                self.assertIsInstance(caught.exception, PlanError)

    def test_a_relative_picture_path_resolves_against_the_folder_of_the_plan(self):
        plan_slides = [{"kind": "picture", "title": "Picture", "path": PICTURE}]
        self.assertEqual(slides.checked_slides(plan_slides, self.folder)[0]["path"], self.picture)


class BuildCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        make_picture(self.folder / PICTURE)

    def entry(self, plan: Path, out: Path) -> str:
        return f"{ENTRY}plan={plan} out={out}\n"

    def test_build_refuses_a_bad_plan_with_exit_2_before_it_writes_the_deck(self):
        plan_slides = [sample()[0], {"kind": "chart", "title": "Chart"}]
        code, output, errors, out = build(self.folder, plan_slides)
        self.assertEqual((code, errors), (2, ""))
        self.assertFalse(out.exists())
        self.assertEqual(
            output,
            self.entry(self.folder / "plan.py", out)
            + f"{FAIL}slide error=PlanError: slide 2 has kind 'chart' outside {KINDS}\n"
            + f"{EXIT}code=2\n",
        )

    def test_build_refuses_a_plan_without_slides_with_exit_2(self):
        write_source(self.folder, "plan.py", "TITLE = 'x'\n")
        out = self.folder / "deck.pptx"
        code, output, errors = called(["--plan", str(self.folder / "plan.py"), "--out", str(out)])
        self.assertEqual((code, errors), (2, ""))
        self.assertEqual(
            output,
            f"{ENTRY}plan={self.folder / 'plan.py'} out={out}\n"
            + f"{FAIL}plan error=PlanError: the plan holds no list of slides\n"
            + f"{EXIT}code=2\n",
        )

    def test_build_refuses_a_missing_picture_with_exit_1_and_names_the_path(self):
        plan_slides = [sample()[2], {"kind": "picture", "title": "Picture", "path": "missing.png"}]
        code, output, errors, out = build(self.folder, plan_slides)
        self.assertEqual((code, errors), (1, ""))
        self.assertFalse(out.exists())
        self.assertEqual(
            output,
            self.entry(self.folder / "plan.py", out)
            + f"{FAIL}picture error=PictureError: slide 2 names {self.folder / 'missing.png'}, which is not a file\n"
            + f"{EXIT}code=1\n",
        )

    def test_build_refuses_a_missing_plan_file_with_exit_1(self):
        plan, out = self.folder / "missing.py", self.folder / "deck.pptx"
        code, output, errors = called(["--plan", str(plan), "--out", str(out)])
        self.assertEqual((code, errors), (1, ""))
        self.assertFalse(out.exists())
        self.assertEqual(output.splitlines()[::2], [self.entry(plan, out).rstrip(), f"{EXIT}code=1"])
        self.assertIn(f"{FAIL}slides error=FileNotFoundError:", output)

    def test_build_stops_on_a_plan_that_raises_at_import_with_exit_1(self):
        write_source(self.folder, "plan.py", "slides = [{}][1]\n")
        out = self.folder / "deck.pptx"
        code, output, errors = called(["--plan", str(self.folder / "plan.py"), "--out", str(out)])
        self.assertEqual((code, errors), (1, ""))
        self.assertIn(f"{FAIL}slides error=IndexError:", output)

    def test_a_plan_file_without_a_python_suffix_has_no_loader(self):
        plan = write_source(self.folder, "plan.txt", plan_source([sample()[0]]))
        out = self.folder / "deck.pptx"
        code, output, _ = called(["--plan", str(plan), "--out", str(out)])
        self.assertEqual(code, 1)
        self.assertIn(f"{FAIL}slides error=ValueError: the plan {plan} has no python loader", output)


class DeckCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        make_picture(self.folder / PICTURE)

    def built(self, plan_slides: list[dict], counts: str) -> tuple[Path, Presentation]:
        plan = write_source(self.folder, "plan.py", plan_source(plan_slides))
        out = self.folder / "deck.pptx"
        code, output, errors = called(["--plan", str(plan), "--out", str(out)])
        self.assertEqual((code, errors), (0, ""), output)
        self.assertEqual(
            output,
            f"{ENTRY}plan={plan} out={out}\n"
            + f"{STEP}plan {counts}\n"
            + f"{STEP}deck slides={len(plan_slides)}\n"
            + f"{STEP}write slides={len(plan_slides)}\n"
            + f"{EXIT}code=0 slides={len(plan_slides)}\n",
        )
        return out, Presentation(str(out))

    def shape_of(self, slide: Slide, text: str) -> BaseShape:
        return next(shape for shape in slide.shapes if shape.has_text_frame and shape.text_frame.text == text)

    def footer(self, slide: Slide) -> list[str]:
        return [shape.text_frame.text for shape in slide.shapes if shape.has_text_frame and shape.top.inches >= 6.95]

    def assertBox(self, shape: BaseShape, left: float, top: float, width: float, height: float) -> None:
        measured = (shape.left.inches, shape.top.inches, shape.width.inches, shape.height.inches)
        for found, wanted in zip(measured, (left, top, width, height), strict=True):
            self.assertAlmostEqual(found, wanted, places=5)

    def assertRun(self, shape: BaseShape, text: str, size: int, bold: bool, color: str) -> None:
        frame = shape.text_frame
        self.assertEqual([paragraph.text for paragraph in frame.paragraphs], text.split("\n"))
        for paragraph in frame.paragraphs:
            self.assertEqual([run.text for run in paragraph.runs], [paragraph.text])
            for run in paragraph.runs:
                self.assertEqual(
                    (run.font.name, run.font.size.pt, run.font.bold, str(run.font.color.rgb)),
                    ("Inter", size, bold, color),
                )
        self.assertEqual((frame.word_wrap, frame.auto_size), (True, MSO_AUTO_SIZE.NONE))
        self.assertEqual((frame.margin_left, frame.margin_right, frame.margin_top, frame.margin_bottom), (0, 0, 0, 0))

    def assertBar(self, shape: BaseShape, left: float, top: float, width: float, color: str) -> None:
        self.assertEqual(shape.shape_type, MSO_SHAPE_TYPE.AUTO_SHAPE)
        self.assertEqual(shape.auto_shape_type, MSO_SHAPE.RECTANGLE)
        self.assertBox(shape, left, top, width, 0.05)
        self.assertEqual((shape.fill.type, str(shape.fill.fore_color.rgb)), (MSO_FILL.SOLID, color))
        self.assertEqual(shape.line.fill.type, MSO_FILL.BACKGROUND)
        self.assertIs(shape.shadow.inherit, False)

    def assertSurface(self, slide: Slide) -> None:
        self.assertEqual(slide.background.fill.type, MSO_FILL.SOLID)
        self.assertEqual(str(slide.background.fill.fore_color.rgb), "000000")


class TitleCase(DeckCase):
    COUNTS = "slides=1 title=1 section=0 bullets=0 columns=0 table=0 picture=0"

    def test_a_title_slide_holds_the_title_the_subtitle_and_the_lines_without_a_number(self):
        slide = {"kind": "title", "title": "Deck title", "subtitle": "Subtitle", "lines": ["Line one", "Line two"]}
        _, presentation = self.built([slide], self.COUNTS)
        self.assertEqual((presentation.slide_width, presentation.slide_height), (12192000, 6858000))
        only = presentation.slides[0]
        self.assertSurface(only)
        self.assertEqual(len(only.shapes), 3)
        title = self.shape_of(only, "Deck title")
        self.assertBox(title, 0.7, 2.6, 11.933333, 1.2)
        self.assertRun(title, "Deck title", 36, True, "FFFFFF")
        self.assertIs(title.text_frame.vertical_anchor, MSO_ANCHOR.BOTTOM)
        subtitle = self.shape_of(only, "Subtitle")
        self.assertBox(subtitle, 0.7, 4.1, 11.933333, 0.8)
        self.assertRun(subtitle, "Subtitle", 24, False, "FFFFFF")
        self.assertIs(subtitle.text_frame.vertical_anchor, MSO_ANCHOR.TOP)
        lines = self.shape_of(only, "Line one\nLine two")
        self.assertBox(lines, 0.7, 6.383333, 11.933333, 0.466667)
        self.assertRun(lines, "Line one\nLine two", 14, False, "9C9C9C")
        self.assertEqual(self.footer(only), [])

    def test_a_title_slide_without_subtitle_and_lines_centers_the_title_alone(self):
        _, presentation = self.built([{"kind": "title", "title": "Deck title"}], self.COUNTS)
        only = presentation.slides[0]
        self.assertEqual(len(only.shapes), 1)
        self.assertBox(only.shapes[0], 0.7, 3.15, 11.933333, 1.2)


class BulletsCase(DeckCase):
    COUNTS = "slides=1 title=0 section=0 bullets=1 columns=0 table=0 picture=0"
    ITEMS = ("First", "Second", "Third")

    def slide(self) -> dict:
        return {"kind": "bullets", "title": "Bullets", "items": list(self.ITEMS)}

    def test_a_bullets_slide_holds_a_title_a_number_and_one_bar_and_one_box_per_item(self):
        _, presentation = self.built([self.slide()], self.COUNTS)
        only = presentation.slides[0]
        self.assertSurface(only)
        self.assertEqual(len(only.shapes), 8)
        title = self.shape_of(only, "Bullets")
        self.assertBox(title, 0.7, 0.5, 11.933333, 0.6)
        self.assertRun(title, "Bullets", 36, True, "FFFFFF")
        number = self.shape_of(only, "1 / 1")
        self.assertBox(number, 11.433333, 6.95, 1.2, 0.2)
        self.assertRun(number, "1 / 1", 12, False, "9C9C9C")
        self.assertIs(number.text_frame.paragraphs[0].alignment, PP_ALIGN.RIGHT)
        bars = [shape for shape in only.shapes if shape.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE]
        self.assertEqual(len(bars), 3)
        for index, item in enumerate(self.ITEMS):
            top = 1.7 + index * 1.716667
            box = self.shape_of(only, item)
            self.assertBox(box, 1.03, top, 11.603333, 1.716667)
            self.assertRun(box, item, 20, False, "FFFFFF")
            self.assertIs(box.text_frame.vertical_anchor, MSO_ANCHOR.TOP)
            self.assertBar(bars[index], 0.7, top + 0.141667, 0.25, "338CED")

    def test_each_slide_of_a_deck_holds_its_number_and_the_total(self):
        slides = [self.slide(), {**self.slide(), "title": "Second"}]
        _, presentation = self.built(slides, "slides=2 title=0 section=0 bullets=2 columns=0 table=0 picture=0")
        self.assertEqual([self.footer(slide) for slide in presentation.slides], [["1 / 2"], ["2 / 2"]])

    def test_a_long_bullet_keeps_its_box_and_its_font_size(self):
        long_item = (
            "A bullet long enough to wrap inside its box, with many more words than one line can hold at this size."
        )
        _, presentation = self.built([{**self.slide(), "items": [long_item, "Second"]}], self.COUNTS)
        box = self.shape_of(presentation.slides[0], long_item)
        self.assertBox(box, 1.03, 1.7, 11.603333, 2.575)
        self.assertRun(box, long_item, 20, False, "FFFFFF")


class SectionCase(DeckCase):
    COUNTS = "slides=1 title=0 section=1 bullets=0 columns=0 table=0 picture=0"

    def test_a_section_slide_centers_its_title_and_subtitle_in_the_body_and_keeps_the_number(self):
        slide = {"kind": "section", "title": "Section one", "subtitle": "Why it matters"}
        _, presentation = self.built([slide], self.COUNTS)
        only = presentation.slides[0]
        self.assertSurface(only)
        self.assertEqual(len(only.shapes), 3)
        title = self.shape_of(only, "Section one")
        self.assertBox(title, 0.7, 3.125, 11.933333, 1.2)
        self.assertRun(title, "Section one", 36, True, "FFFFFF")
        self.assertIs(title.text_frame.vertical_anchor, MSO_ANCHOR.BOTTOM)
        subtitle = self.shape_of(only, "Why it matters")
        self.assertBox(subtitle, 0.7, 4.625, 11.933333, 0.8)
        self.assertRun(subtitle, "Why it matters", 24, False, "FFFFFF")
        self.assertEqual(self.footer(only), ["1 / 1"])

    def test_a_section_slide_without_subtitle_centers_the_title_alone(self):
        _, presentation = self.built([{"kind": "section", "title": "Section one"}], self.COUNTS)
        only = presentation.slides[0]
        self.assertEqual(len(only.shapes), 2)
        self.assertBox(self.shape_of(only, "Section one"), 0.7, 3.675, 11.933333, 1.2)


class ColumnsCase(DeckCase):
    COUNTS = "slides=1 title=0 section=0 bullets=0 columns=1 table=0 picture=0"
    LEFTS = (0.7, 6.791667)
    WIDTH = 5.841667
    COLUMNS = (
        {"heading": "Left", "items": ["Alpha", "Beta"]},
        {"heading": "Right", "items": ["Gamma"]},
    )

    def slide(self, columns: tuple) -> dict:
        return {"kind": "columns", "title": "Columns", "columns": [dict(column) for column in columns]}

    def bars(self, slide: Slide) -> list[BaseShape]:
        return [shape for shape in slide.shapes if shape.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE]

    def test_a_columns_slide_holds_one_bar_one_heading_and_one_box_per_item_in_each_column(self):
        _, presentation = self.built([self.slide(self.COLUMNS)], self.COUNTS)
        only = presentation.slides[0]
        self.assertSurface(only)
        self.assertEqual(len(only.shapes), 9)
        self.assertBox(self.shape_of(only, "Columns"), 0.7, 0.5, 11.933333, 0.6)
        self.assertEqual(self.footer(only), ["1 / 1"])
        bars = self.bars(only)
        self.assertEqual(len(bars), 2)
        for index, (column, left, color) in enumerate(zip(self.COLUMNS, self.LEFTS, ("338CED", "E76624"), strict=True)):
            self.assertBar(bars[index], left, 1.7, self.WIDTH, color)
            heading = self.shape_of(only, column["heading"])
            self.assertBox(heading, left, 1.83, self.WIDTH, 0.333333)
            self.assertRun(heading, column["heading"], 20, True, "FFFFFF")
            slot = 4.436667 / len(column["items"])
            for position, item in enumerate(column["items"]):
                box = self.shape_of(only, item)
                self.assertBox(box, left, 2.413333 + position * slot, self.WIDTH, slot)
                self.assertRun(box, item, 20, False, "FFFFFF")

    def test_a_third_column_takes_the_third_accent(self):
        columns = (
            {"heading": "One", "items": ["a"]},
            {"heading": "Two", "items": ["b"]},
            {"heading": "Three", "items": ["c"]},
        )
        _, presentation = self.built([self.slide(columns)], self.COUNTS)
        only = presentation.slides[0]
        lefts, width = (0.7, 4.761111, 8.822222), 3.811111
        self.assertEqual(len(only.shapes), 11)
        for bar, left, color in zip(self.bars(only), lefts, ("338CED", "E76624", "00A888"), strict=True):
            self.assertBar(bar, left, 1.7, width, color)
        for shape, left in zip(
            list(only.shapes)[2:],
            (0.7, 0.7, 0.7, 4.761111, 4.761111, 4.761111, 8.822222, 8.822222, 8.822222),
            strict=True,
        ):
            self.assertAlmostEqual(shape.left.inches, left, places=5)


class TableCase(DeckCase):
    COUNTS = "slides=1 title=0 section=0 bullets=0 columns=0 table=1 picture=0"
    ROWS = (("Name", "Count"), ("A", "1"), ("B", ""))

    def slide(self, rows: tuple = ROWS) -> dict:
        return {"kind": "table", "title": "Table", "rows": [list(row) for row in rows]}

    def test_a_table_slide_holds_a_bar_and_a_table_with_a_bold_header(self):
        _, presentation = self.built([self.slide()], self.COUNTS)
        only = presentation.slides[0]
        self.assertSurface(only)
        self.assertEqual(len(only.shapes), 4)
        self.assertBox(self.shape_of(only, "Table"), 0.7, 0.5, 11.933333, 0.6)
        self.assertEqual(self.footer(only), ["1 / 1"])
        self.assertBar(only.shapes[2], 0.7, 1.7, 11.933333, "338CED")
        frame = only.shapes[3]
        self.assertIs(frame.shape_type, MSO_SHAPE_TYPE.TABLE)
        self.assertBox(frame, 0.7, 1.83, 11.933333, 1.3)
        table = frame.table
        self.assertEqual((len(table.rows), len(table.columns)), (3, 2))
        self.assertEqual([round(column.width.inches, 6) for column in table.columns], [5.966667, 5.966667])
        self.assertEqual([round(row.height.inches, 6) for row in table.rows], [0.5, 0.4, 0.4])
        self.assertEqual((table.first_row, table.horz_banding), (False, False))
        self.assertEqual(table._tbl.tblPr.find(qn("a:tableStyleId")).text, "{2D5ABB26-0587-4C30-8999-92F81FD0307C}")
        for index, row in enumerate(self.ROWS):
            for column, text in enumerate(row):
                cell = table.cell(index, column)
                run = cell.text_frame.paragraphs[0].runs[0]
                self.assertEqual(
                    (run.text, run.font.name, run.font.size.pt, run.font.bold, str(run.font.color.rgb)),
                    (text, "Inter", 16, index == 0, "FFFFFF"),
                )
                self.assertIs(cell.vertical_anchor, MSO_ANCHOR.TOP if index == 0 else MSO_ANCHOR.MIDDLE)
                self.assertEqual(
                    (
                        cell.margin_left.inches,
                        cell.margin_right.inches,
                        cell.margin_top.inches,
                        cell.margin_bottom.inches,
                    ),
                    (0.1, 0.1, 0, 0),
                )
                self.assertIs(cell.fill.type, MSO_FILL.BACKGROUND)

    def test_a_table_grows_down_from_the_bar_by_one_row_height_per_row(self):
        rows = tuple((str(number),) for number in range(12))
        _, presentation = self.built([self.slide(rows)], self.COUNTS)
        only = presentation.slides[0]
        frame = only.shapes[3]
        self.assertBox(frame, 0.7, 1.83, 11.933333, 4.9)
        self.assertEqual([round(column.width.inches, 6) for column in frame.table.columns], [11.933333])


class PictureCase(DeckCase):
    COUNTS = "slides=1 title=0 section=0 bullets=0 columns=0 table=0 picture=1"
    TALL = "tall.png"

    def slide(self, **changes) -> dict:
        return {"kind": "picture", "title": "Picture", "path": PICTURE, **changes}

    def pictures(self, slide: Slide) -> list[BaseShape]:
        return [shape for shape in slide.shapes if shape.shape_type == MSO_SHAPE_TYPE.PICTURE]

    def test_a_picture_slide_fits_the_picture_above_its_caption(self):
        _, presentation = self.built([self.slide(caption="A caption")], self.COUNTS)
        only = presentation.slides[0]
        self.assertSurface(only)
        self.assertEqual(len(only.shapes), 4)
        self.assertBox(self.shape_of(only, "Picture"), 0.7, 0.5, 11.933333, 0.6)
        self.assertEqual(self.footer(only), ["1 / 1"])
        picture = self.pictures(only)[0]
        self.assertBox(picture, 0.7, 1.7, 9.333333, 4.666667)
        self.assertEqual((picture.image.size, picture.image.dpi, picture.image.ext), ((400, 200), (96, 96), "png"))
        caption = self.shape_of(only, "A caption")
        self.assertBox(caption, 0.7, 6.616667, 11.933333, 0.233333)
        self.assertRun(caption, "A caption", 14, False, "9C9C9C")

    def test_a_picture_slide_without_caption_fills_the_body_height(self):
        _, presentation = self.built([self.slide()], self.COUNTS)
        only = presentation.slides[0]
        self.assertEqual(len(only.shapes), 3)
        self.assertBox(self.pictures(only)[0], 0.7, 1.7, 10.3, 5.15)

    def test_a_tall_picture_fills_the_height_above_its_caption_and_keeps_its_ratio(self):
        make_picture(self.folder / self.TALL, (200, 400))
        _, presentation = self.built([self.slide(path=self.TALL, caption="Tall")], self.COUNTS)
        self.assertBox(self.pictures(presentation.slides[0])[0], 0.7, 1.7, 2.333333, 4.666667)


class SampleCase(DeckCase):
    def test_a_deck_holds_one_slide_of_every_kind_with_its_number(self):
        _, presentation = self.built(sample(), "slides=6 title=1 section=1 bullets=1 columns=1 table=1 picture=1")
        slides = list(presentation.slides)
        self.assertEqual(
            [self.footer(slide) for slide in slides],
            [[], ["2 / 6"], ["3 / 6"], ["4 / 6"], ["5 / 6"], ["6 / 6"]],
        )
        names = ("Deck title", "Section one", "Bullets", "Columns", "Table", "Picture")
        self.assertEqual(
            [self.shape_of(slide, name).text_frame.text for slide, name in zip(slides, names, strict=True)], list(names)
        )


class DeckPropertyCase(DeckCase):
    def test_the_deck_carries_no_author_and_counts_its_slides_in_its_properties(self):
        slides = [
            {"kind": "title", "title": "Deck title"},
            {"kind": "bullets", "title": "Bullets", "items": ["First"]},
            {"kind": "bullets", "title": "More", "items": ["Second", "Third"]},
        ]
        out, presentation = self.built(slides, "slides=3 title=1 section=0 bullets=2 columns=0 table=0 picture=0")
        properties = presentation.core_properties
        self.assertEqual(
            {
                name: getattr(properties, name)
                for name in ("author", "last_modified_by", "title", "subject", "keywords")
            },
            {"author": "", "last_modified_by": "", "title": "", "subject": "", "keywords": ""},
        )
        with ZipFile(out) as archive:
            names = archive.namelist()
            app = archive.read("docProps/app.xml").decode("utf-8")
        self.assertFalse([name for name in names if "thumbnail" in name or "printerSettings" in name])
        self.assertIn("<Slides>3</Slides>", app)
        self.assertIn("<Notes>0</Notes>", app)
        self.assertIn("<PresentationFormat>Widescreen</PresentationFormat>", app)
        self.assertNotIn("<Words>", app)

    def test_build_creates_the_missing_parent_folders_of_the_output(self):
        plan = write_source(self.folder, "plan.py", plan_source([{"kind": "title", "title": "Deck title"}]))
        out = self.folder / "deep" / "er" / "deck.pptx"
        code, _, errors = called(["--plan", str(plan), "--out", str(out)])
        self.assertEqual((code, errors), (0, ""))
        self.assertEqual(Presentation(str(out)).slides[0].shapes[0].text_frame.text, "Deck title")

    def test_build_reads_the_process_arguments_without_an_argument(self):
        plan = write_source(self.folder, "plan.py", plan_source([{"kind": "title", "title": "Deck title"}]))
        out = self.folder / "deck.pptx"
        with mock.patch.object(sys, "argv", ["slides", "--plan", str(plan), "--out", str(out)]):
            code, _, errors = called(None)
        self.assertEqual((code, errors), (0, ""))
        self.assertTrue(out.is_file())


class UsageCase(unittest.TestCase):
    def test_no_arguments_print_the_usage_and_exit_2(self):
        code, output, errors = called([])
        self.assertEqual((code, output), (2, ""))
        self.assertTrue(errors.startswith(ARGUMENTS), errors)
        self.assertIn(USAGE, errors)

    def test_arguments_of_another_shape_print_the_usage_and_exit_2(self):
        shapes = [
            ["--plan", "p"],
            ["--out", "o"],
            ["--plan", "p", "--out"],
            ["p", "o"],
            ["--plan", "p", "--out", "o", "--extra"],
            ["build", "--plan", "p", "--out", "o"],
        ]
        for shape in shapes:
            with self.subTest(shape=shape):
                code, output, errors = called(shape)
                self.assertEqual((code, output), (2, ""))
                self.assertTrue(errors.startswith(ARGUMENTS), errors)
                self.assertIn(USAGE, errors)

    def test_help_prints_the_usage_and_exit_0(self):
        code, output, errors = called(["--help"])
        self.assertEqual((code, errors), (0, ""))
        self.assertIn(USAGE, output)


if __name__ == "__main__":
    unittest.main()
