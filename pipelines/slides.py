import argparse
import importlib.util
import sys
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Never, TextIO, cast

import pptx
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.opc.oxml import parse_xml, serialize_part_xml
from pptx.oxml.ns import qn
from pptx.presentation import Presentation
from pptx.shapes.autoshape import Shape
from pptx.slide import Slide
from pptx.table import Table
from pptx.text.text import TextFrame
from pptx.util import Emu, Inches, Pt

from pipelines.config import EXIT_FAIL, EXIT_OK, EXIT_USAGE
from pipelines.config.slides import (
    ACCENTS,
    APP_LEFTOVERS,
    APP_NOTES,
    APP_SLIDES,
    APP_TAG,
    APP_VALUES,
    ARGUMENTS,
    BAR_GAP,
    BAR_HEIGHT,
    BLANK_LAYOUT,
    BLANK_PROPERTIES,
    BLUE,
    BODY_BOTTOM,
    BODY_HEIGHT,
    BODY_LINE,
    BODY_SIZE,
    BODY_TOP,
    BULLET_LIMIT,
    BULLETS,
    CAPTION,
    CAPTION_GAP,
    COLUMN_GAP,
    COLUMN_ITEM_LIMIT,
    COLUMN_ITEMS_TOP,
    COLUMN_LIMIT,
    COLUMNS,
    COMMAND,
    CONTENT_WIDTH,
    COVER_GAP,
    DECK,
    FIRST_SLIDE,
    FONT_BODY,
    FOOTER_TOP,
    HALF,
    HEADING,
    HEADING_TOP,
    ITEM,
    ITEMS,
    KIND,
    KIND_LIST,
    KINDS,
    LABEL_LINE,
    LABEL_SIZE,
    LEAD_BOX,
    LEAD_SIZE,
    LINE,
    LINE_BREAK,
    LINE_LIMIT,
    LINES,
    MARGIN,
    MARKER_WIDTH,
    MUTED,
    NO_MARGIN,
    NO_SLIDE,
    NUMBER_SEPARATOR,
    NUMBER_WIDTH,
    OUT_OPTION,
    PATH,
    PICTURE,
    PLAN,
    PLAN_MODULE,
    PLAN_OPTION,
    PREVIEW_LENGTH,
    PROGRAM,
    ROW_LIMIT,
    ROWS,
    SECTION,
    SLIDE,
    SLIDE_HEIGHT,
    SLIDE_HEIGHT_EMU,
    SLIDE_TYPE,
    SLIDE_WIDTH,
    SLIDE_WIDTH_EMU,
    SLIDES,
    SMALL_LINE,
    SMALL_SIZE,
    STEP,
    SUBTITLE,
    SURFACE,
    TABLE,
    TABLE_CELL_PAD,
    TABLE_HEADER_HEIGHT,
    TABLE_ROW_HEIGHT,
    TABLE_SIZE,
    TABLE_STYLE,
    TABLE_STYLE_TAG,
    TABLE_TOP,
    TEMPORARY_SUFFIX,
    TEXT,
    TITLE,
    TITLE_BOX,
    TITLE_LINE,
    TITLE_SIZE,
    TITLE_TOP,
    USAGE,
    WRITE,
)
from pipelines.trace import ENTRY, EXIT, FAIL, PREFIX, emit

Box = tuple[float, float, float, float]
Builder = Callable[[Slide, dict], None]


class PlanError(Exception):
    code = EXIT_USAGE
    unit = SLIDE

    def __init__(self, number: int, cause: str) -> None:
        super().__init__(number, cause)
        self.number = number
        self.cause = cause

    def __str__(self) -> str:
        place = f"slide {self.number}" if self.number else "the plan"
        return f"{place} {self.cause}"


class PictureError(PlanError):
    code = EXIT_FAIL
    unit = PICTURE


@dataclass(frozen=True)
class Style:
    size: int
    color: str = TEXT
    bold: bool = False
    align: PP_ALIGN = PP_ALIGN.LEFT
    anchor: MSO_ANCHOR = MSO_ANCHOR.TOP


TITLE_STYLE = Style(TITLE_SIZE, bold=True)
HEAD_STYLE = Style(TITLE_SIZE, bold=True, anchor=MSO_ANCHOR.BOTTOM)
LEAD_STYLE = Style(LEAD_SIZE)
BODY_STYLE = Style(BODY_SIZE)
COLUMN_STYLE = Style(BODY_SIZE, bold=True)
CELL_STYLE = Style(TABLE_SIZE)
CELL_HEAD_STYLE = Style(TABLE_SIZE, bold=True)
SMALL_STYLE = Style(SMALL_SIZE, MUTED)
NUMBER_STYLE = Style(LABEL_SIZE, MUTED, align=PP_ALIGN.RIGHT)


def fail(name: str, detail: str, stream: TextIO | None = None) -> None:
    emit(PREFIX, FAIL, name, detail.partition(LINE_BREAK)[0].rstrip(), stream)


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> Never:
        fail(ARGUMENTS, f"error={message}", sys.stderr)
        super().error(message)


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(prog=PROGRAM, usage=USAGE, allow_abbrev=False, color=False)
    parser.add_argument(PLAN_OPTION, type=Path, required=True)
    parser.add_argument(OUT_OPTION, type=Path, required=True)
    return parser


def load_plan(path: Path) -> object:
    spec = importlib.util.spec_from_file_location(PLAN_MODULE, path)
    if spec is None or spec.loader is None:
        raise ValueError(f"the plan {path} has no python loader")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return getattr(module, SLIDES, None)


def preview(value: object) -> str:
    return repr(value)[:PREVIEW_LENGTH]


def is_text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def text(holder: dict, key: str, number: int, place: str = "", required: bool = True) -> str | None:
    if key not in holder:
        if required:
            raise PlanError(number, f"has no {key}{place}")
        return None
    value = holder[key]
    if not is_text(value):
        raise PlanError(number, f"has {key} {preview(value)}{place}, which is not a text")
    return value


def texts(
    holder: dict, key: str, number: int, limit: int, item: str, place: str = "", required: bool = True
) -> list[str]:
    where = f"{key}{place}"
    if key not in holder:
        if required:
            raise PlanError(number, f"has no {where}")
        return []
    value = holder[key]
    if not isinstance(value, list) or not value:
        raise PlanError(number, f"has {where} {preview(value)}, which is not a list of texts")
    if len(value) > limit:
        raise PlanError(number, f"has {len(value)} {where}, {limit} at most")
    for index, entry in enumerate(value):
        if not is_text(entry):
            raise PlanError(number, f"has {item} {index} {preview(entry)}{place}, which is not a text")
    return value


def checked_column(value: object, number: int, index: int) -> dict:
    place = f" in column {index}"
    if not isinstance(value, dict):
        raise PlanError(number, f"has column {index} {preview(value)}, which is not a dict of heading and items")
    text(value, HEADING, number, place)
    texts(value, ITEMS, number, COLUMN_ITEM_LIMIT, ITEM, place)
    return value


def checked_columns(slide: dict, number: int) -> list[dict]:
    if COLUMNS not in slide:
        raise PlanError(number, f"has no {COLUMNS}")
    columns = slide[COLUMNS]
    if not isinstance(columns, list) or not columns:
        raise PlanError(number, f"has {COLUMNS} {preview(columns)}, which is not a list of columns")
    if len(columns) > COLUMN_LIMIT:
        raise PlanError(number, f"has {len(columns)} {COLUMNS}, {COLUMN_LIMIT} at most")
    for index, column in enumerate(columns):
        checked_column(column, number, index)
    return columns


def checked_rows(slide: dict, number: int) -> list[list[str]]:
    if ROWS not in slide:
        raise PlanError(number, f"has no {ROWS}")
    rows = slide[ROWS]
    if not isinstance(rows, list) or not rows:
        raise PlanError(number, f"has {ROWS} {preview(rows)}, which is not a list of rows")
    if len(rows) > ROW_LIMIT:
        raise PlanError(number, f"has {len(rows)} {ROWS}, {ROW_LIMIT} at most")
    for index, row in enumerate(rows):
        if not isinstance(row, list) or not row:
            raise PlanError(number, f"has row {index} {preview(row)}, which is not a list of cells")
        if len(row) != len(rows[0]):
            raise PlanError(number, f"has row {index} with {len(row)} cells, the header has {len(rows[0])}")
        for column, cell in enumerate(row):
            if not isinstance(cell, str):
                raise PlanError(number, f"has cell {column} of row {index} {preview(cell)}, which is not a string")
    return rows


def checked_path(slide: dict, number: int, base: Path) -> Path:
    path = Path(text(slide, PATH, number))
    if not path.is_absolute():
        path = base / path
    if not path.is_file():
        raise PictureError(number, f"names {path}, which is not a file")
    return path


def checked_slide(value: object, number: int, base: Path) -> dict:
    if not isinstance(value, dict):
        raise PlanError(number, "is not a dict of kind and content")
    kind = value.get(KIND)
    if kind not in KINDS:
        raise PlanError(number, f"has kind {preview(kind)} outside {KIND_LIST}")
    text(value, TITLE, number)
    slide = dict(value)
    if kind in (TITLE, SECTION):
        text(slide, SUBTITLE, number, required=False)
    if kind == TITLE:
        texts(slide, LINES, number, LINE_LIMIT, LINE, required=False)
    elif kind == BULLETS:
        texts(slide, ITEMS, number, BULLET_LIMIT, ITEM)
    elif kind == COLUMNS:
        checked_columns(slide, number)
    elif kind == TABLE:
        checked_rows(slide, number)
    elif kind == PICTURE:
        text(slide, CAPTION, number, required=False)
        slide[PATH] = checked_path(slide, number, base)
    return slide


def checked_slides(slides: object, base: Path) -> list[dict]:
    if not isinstance(slides, list):
        raise PlanError(NO_SLIDE, f"holds no list of {SLIDES}")
    if not slides:
        raise PlanError(NO_SLIDE, "holds no slide")
    return [checked_slide(slide, number, base) for number, slide in enumerate(slides, start=FIRST_SLIDE)]


def rgb(hex_text: str) -> RGBColor:
    return RGBColor.from_string(hex_text)


def inches(box: Box) -> tuple[Emu, Emu, Emu, Emu]:
    return Inches(box[0]), Inches(box[1]), Inches(box[2]), Inches(box[3])


def write(frame: TextFrame, lines: Sequence[str], style: Style) -> None:
    for index, line in enumerate(lines):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.alignment = style.align
        run = paragraph.add_run()
        run.text = line
        font = run.font
        font.name = FONT_BODY
        font.size = Pt(style.size)
        font.bold = style.bold
        font.color.rgb = rgb(style.color)


def add_text(slide: Slide, box: Box, lines: Sequence[str], style: Style) -> Shape:
    shape = slide.shapes.add_textbox(*inches(box))
    frame = shape.text_frame
    frame.word_wrap = True
    frame.auto_size = MSO_AUTO_SIZE.NONE
    frame.margin_left = frame.margin_right = Inches(NO_MARGIN)
    frame.margin_top = frame.margin_bottom = Inches(NO_MARGIN)
    frame.vertical_anchor = style.anchor
    write(frame, lines, style)
    return shape


def add_bar(slide: Slide, box: Box, color: str) -> Shape:
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, *inches(box))
    shape.shadow.inherit = False
    shape.line.fill.background()
    shape.fill.solid()
    shape.fill.fore_color.rgb = rgb(color)
    return shape


def add_slide(presentation: Presentation, content: dict, number: int, total: int) -> Slide:
    slide = presentation.slides.add_slide(presentation.slide_layouts[BLANK_LAYOUT])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = rgb(SURFACE)
    kind = content[KIND]
    if kind not in (TITLE, SECTION):
        add_text(slide, (MARGIN, TITLE_TOP, CONTENT_WIDTH, TITLE_LINE), [content[TITLE]], TITLE_STYLE)
    if kind != TITLE:
        add_text(
            slide,
            (SLIDE_WIDTH - MARGIN - NUMBER_WIDTH, FOOTER_TOP, NUMBER_WIDTH, LABEL_LINE),
            [f"{number}{NUMBER_SEPARATOR}{total}"],
            NUMBER_STYLE,
        )
    return slide


def add_heading(slide: Slide, content: dict, top: float, height: float) -> None:
    block = TITLE_BOX + (COVER_GAP + LEAD_BOX if SUBTITLE in content else NO_MARGIN)
    top += (height - block) / HALF
    add_text(slide, (MARGIN, top, CONTENT_WIDTH, TITLE_BOX), [content[TITLE]], HEAD_STYLE)
    if SUBTITLE in content:
        add_text(slide, (MARGIN, top + TITLE_BOX + COVER_GAP, CONTENT_WIDTH, LEAD_BOX), [content[SUBTITLE]], LEAD_STYLE)


def title_slide(slide: Slide, content: dict) -> None:
    add_heading(slide, content, NO_MARGIN, SLIDE_HEIGHT)
    lines = content.get(LINES)
    if lines:
        top = BODY_BOTTOM - len(lines) * SMALL_LINE
        add_text(slide, (MARGIN, top, CONTENT_WIDTH, len(lines) * SMALL_LINE), lines, SMALL_STYLE)


def bullets_slide(slide: Slide, content: dict) -> None:
    items = content[ITEMS]
    slot = BODY_HEIGHT / len(items)
    left, width = MARGIN + MARKER_WIDTH + BAR_GAP, CONTENT_WIDTH - MARKER_WIDTH - BAR_GAP
    for index, item in enumerate(items):
        top = BODY_TOP + index * slot
        add_bar(slide, (MARGIN, top + (BODY_LINE - BAR_HEIGHT) / HALF, MARKER_WIDTH, BAR_HEIGHT), BLUE)
        add_text(slide, (left, top, width, slot), [item], BODY_STYLE)


def section_slide(slide: Slide, content: dict) -> None:
    add_heading(slide, content, BODY_TOP, BODY_HEIGHT)


def columns_slide(slide: Slide, content: dict) -> None:
    columns = content[COLUMNS]
    width = (CONTENT_WIDTH - COLUMN_GAP * (len(columns) - 1)) / len(columns)
    for index, column in enumerate(columns):
        left = MARGIN + index * (width + COLUMN_GAP)
        add_bar(slide, (left, BODY_TOP, width, BAR_HEIGHT), ACCENTS[index % len(ACCENTS)])
        add_text(slide, (left, HEADING_TOP, width, BODY_LINE), [column[HEADING]], COLUMN_STYLE)
        items = column[ITEMS]
        slot = (BODY_BOTTOM - COLUMN_ITEMS_TOP) / len(items)
        for position, item in enumerate(items):
            add_text(slide, (left, COLUMN_ITEMS_TOP + position * slot, width, slot), [item], BODY_STYLE)


def style_table(table: Table, rows: list[list[str]]) -> None:
    table.first_row = False
    table.horz_banding = False
    properties = table._tbl.tblPr
    element = None if properties is None else properties.find(qn(TABLE_STYLE_TAG))
    if element is None:
        raise LookupError(f"the table has no {TABLE_STYLE_TAG} element")
    element.text = TABLE_STYLE
    for column in table.columns:
        column.width = Inches(CONTENT_WIDTH / len(rows[0]))
    for index, row in enumerate(table.rows):
        row.height = Inches(TABLE_HEADER_HEIGHT if index == 0 else TABLE_ROW_HEIGHT)
    for index, cells in enumerate(rows):
        head = index == 0
        for column, cell in enumerate(table.rows[index].cells):
            cell.fill.background()
            cell.margin_left = cell.margin_right = Inches(TABLE_CELL_PAD)
            cell.margin_top = cell.margin_bottom = Inches(NO_MARGIN)
            cell.vertical_anchor = MSO_ANCHOR.TOP if head else MSO_ANCHOR.MIDDLE
            write(cell.text_frame, [cells[column]], CELL_HEAD_STYLE if head else CELL_STYLE)


def table_slide(slide: Slide, content: dict) -> None:
    rows = content[ROWS]
    add_bar(slide, (MARGIN, BODY_TOP, CONTENT_WIDTH, BAR_HEIGHT), BLUE)
    height = TABLE_HEADER_HEIGHT + (len(rows) - 1) * TABLE_ROW_HEIGHT
    frame = slide.shapes.add_table(
        len(rows), len(rows[0]), Inches(MARGIN), Inches(TABLE_TOP), Inches(CONTENT_WIDTH), Inches(height)
    )
    style_table(frame.table, rows)


def picture_slide(slide: Slide, content: dict) -> None:
    caption = content.get(CAPTION)
    height = BODY_HEIGHT - (CAPTION_GAP + SMALL_LINE if caption else NO_MARGIN)
    picture = slide.shapes.add_picture(str(content[PATH]), Inches(MARGIN), Inches(BODY_TOP))
    scale = min(Inches(CONTENT_WIDTH) / picture.width, Inches(height) / picture.height)
    picture.width = Emu(picture.width * scale)
    picture.height = Emu(picture.height * scale)
    if caption:
        add_text(slide, (MARGIN, BODY_BOTTOM - SMALL_LINE, CONTENT_WIDTH, SMALL_LINE), [caption], SMALL_STYLE)


BUILDERS: dict[str, Builder] = {
    TITLE: title_slide,
    SECTION: section_slide,
    BULLETS: bullets_slide,
    COLUMNS: columns_slide,
    TABLE: table_slide,
    PICTURE: picture_slide,
}


def new_deck() -> Presentation:
    presentation = pptx.Presentation()
    presentation.slide_width = Emu(SLIDE_WIDTH_EMU)
    presentation.slide_height = Emu(SLIDE_HEIGHT_EMU)
    cast(Any, presentation._element.sldSz).attrib.pop(SLIDE_TYPE, None)
    return presentation


def drop_template_parts(presentation: Presentation) -> None:
    package = presentation.part.package
    for rel in list(package.iter_rels()):
        if rel.reltype == RT.THUMBNAIL:
            package.drop_rel(rel.rId)
    for part in list(package.iter_parts()):
        for rel in list(part.rels.values()):
            if rel.reltype == RT.PRINTER_SETTINGS:
                part.drop_rel(rel.rId)


def blank_core_properties(presentation: Presentation) -> None:
    properties = presentation.core_properties
    for name in BLANK_PROPERTIES:
        setattr(properties, name, "")
    for element in (properties._element.lastPrinted, properties._element.revision):
        if element is not None:
            properties._element.remove(element)
    now = datetime.now(UTC)
    properties.created = now
    properties.modified = now


def rewrite_app_properties(presentation: Presentation) -> None:
    part = presentation.part.package.part_related_by(RT.EXTENDED_PROPERTIES)
    root = parse_xml(part.blob)
    for name in APP_LEFTOVERS:
        for element in root.findall(qn(APP_TAG.format(name))):
            root.remove(element)
    slides = len(presentation.slides)
    notes = sum(slide.has_notes_slide for slide in presentation.slides)
    values = {**APP_VALUES, APP_SLIDES: str(slides), APP_NOTES: str(notes)}
    for name, value in values.items():
        element = root.find(qn(APP_TAG.format(name)))
        if element is None:
            raise LookupError(f"the extended properties have no {name} element")
        element.text = value
    part.blob = serialize_part_xml(root)


def save_deck(presentation: Presentation, out: Path) -> None:
    path = Path(out)
    drop_template_parts(presentation)
    blank_core_properties(presentation)
    rewrite_app_properties(presentation)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + TEMPORARY_SUFFIX)
    try:
        presentation.save(str(temporary))
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    emit(PREFIX, STEP, WRITE, f"slides={len(presentation.slides)}")


def build_deck(options: argparse.Namespace) -> tuple[int, str]:
    slides = checked_slides(load_plan(options.plan), options.plan.parent)
    kinds = Counter(slide[KIND] for slide in slides)
    counts = " ".join(f"{kind}={kinds[kind]}" for kind in KINDS)
    emit(PREFIX, STEP, PLAN, f"slides={len(slides)} {counts}")
    presentation = new_deck()
    for number, slide in enumerate(slides, start=FIRST_SLIDE):
        BUILDERS[slide[KIND]](add_slide(presentation, slide, number, len(slides)), slide)
    emit(PREFIX, STEP, DECK, f"slides={len(presentation.slides)}")
    save_deck(presentation, options.out)
    return EXIT_OK, f"slides={len(slides)}"


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    try:
        options = build_parser().parse_args(arguments)
    except SystemExit as error:
        return error.code
    code = EXIT_FAIL
    detail = ""
    emit(PREFIX, ENTRY, COMMAND, f"plan={options.plan} out={options.out}")
    try:
        code, detail = build_deck(options)
    except PlanError as error:
        fail(error.unit if error.number else PLAN, f"error={type(error).__name__}: {error}")
        code, detail = error.code, ""
    except Exception as error:
        fail(COMMAND, f"error={type(error).__name__}: {error}")
        code, detail = EXIT_FAIL, ""
    emit(PREFIX, EXIT, COMMAND, f"code={code} {detail}".rstrip())
    return code


if __name__ == "__main__":
    sys.exit(main())
