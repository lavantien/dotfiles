import argparse
import contextlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from io import BytesIO
from operator import itemgetter
from pathlib import Path
from typing import IO, cast
from zipfile import ZipFile

import psutil
from docx import Document
from docx.document import Document as DocxDocument
from docx.opc.oxml import serialize_part_xml
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn
from docx.section import Section
from docx.styles.style import ParagraphStyle
from docx.styles.styles import Styles
from docx.text import paragraph as docx_paragraph

from pipelines.config import (
    CORE_PART,
    EXIT_FAIL,
    EXIT_OK,
    NAME,
    NOT_GIVEN,
    OK,
    OUTPUT_ARGUMENT,
    READ_ENCODING,
)
from pipelines.config.docx import (
    ALIVE_PIDS,
    BLANK_PROPERTIES,
    BLANK_TAGS,
    BLOCK_SPACE,
    BODY_ALIGNMENT,
    BODY_STYLE,
    BODY_STYLE_TYPE,
    CAPTION_FORMAT,
    CAPTION_SIZE,
    CAPTION_SPACE,
    CENTER_ALIGNMENT,
    CHAPTER_LEVEL,
    CODE_FONT,
    CODE_LINE_SPACING,
    CODE_SIZE,
    CODE_STYLE,
    CODE_WORD,
    COLUMNS_PATH,
    COMMAND,
    CONTINUATION_INDENT,
    COVER_SIZE,
    DECODE_REPLACE,
    DOCX_ARGUMENT,
    DOCX_SUFFIX,
    FIELD_BEGIN,
    FIELD_CHAR_TAG,
    FIELD_CODE,
    FIELD_END,
    FIELD_SEPARATE,
    FIELD_TYPE_ATTRIBUTE,
    FIGURE_CAPTION_STYLE,
    FIGURE_WIDTH,
    FIGURE_WORD,
    FILE_ARGUMENT,
    FIRST_LINE_INDENT,
    FONT,
    FONT_COLOR,
    FONT_NAMES_PATH,
    FONT_SIZE,
    FOOTER_DISTANCE,
    HEAD_LINES,
    HEADER_DISTANCE,
    HEADER_ROW,
    HEADING_ALIGNMENT,
    HEADING_BOLD,
    HEADING_ITALIC,
    HEADING_SPACE_AFTER,
    HEADING_SPACE_BEFORE,
    HEADING_STYLES,
    INSTRUCTION_TAG,
    KILL_WAIT_SECONDS,
    LANGUAGE,
    LANGUAGE_ARGUMENT,
    LANGUAGE_HELP,
    LANGUAGE_TAG,
    LEFT_ALIGNMENT,
    LINE_BREAK,
    LINE_SPACING,
    LOGO_KEY,
    LOGO_WIDTH,
    MARGIN_BOTTOM,
    MARGIN_LEFT,
    MARGIN_RIGHT,
    MARGIN_TOP,
    MISSING_PWSH_CAUSE,
    MISSING_WORD_CAUSE,
    NO_PROFILE_ARGUMENT,
    NO_WORD_ARGUMENT,
    NO_WORD_HELP,
    NORMAL_SPACE,
    NORMAL_STYLE,
    OUT_HELP,
    PAGE_ALIGNMENT,
    PAGE_FIELD,
    PAGE_HEIGHT,
    PAGE_NUMBER_TAG,
    PAGE_PLACEHOLDER,
    PAGE_START,
    PAGE_START_ATTRIBUTE,
    PAGE_WIDTH,
    PAGES_DIR_ARGUMENT,
    PAGES_DIR_HELP,
    PAPER_ARGUMENT,
    PAPER_HELP,
    PDF_ARGUMENT,
    PDF_SUFFIX,
    PID_SEPARATOR,
    PWSH,
    REFERENCE_ALIGNMENT,
    REFERENCE_ENTRY,
    REFERENCES_FILE,
    REFERENCES_HEADING,
    REFERENCES_LEVEL,
    ROW_CANT_SPLIT_TAG,
    ROW_HEADER_TAG,
    RUN_PROPERTIES_PATH,
    SCRIPT_PAGES_DIR_ARGUMENT,
    SPACE_ATTRIBUTE,
    SPACE_PRESERVE,
    STEP_DOCX,
    STEP_LOAD,
    STEP_PROPERTIES,
    STEP_WORD,
    STOPPED_PIDS,
    STORE_TRUE,
    TAB_WIDTH,
    TABLE_CAPTION_STYLE,
    TABLE_CELL_STYLE,
    TABLE_SIZE,
    TABLE_STYLE,
    TABLE_WORD,
    TAIL_LINES,
    TEXT_TAG,
    THEME_FONT_ATTRIBUTES,
    TITLE_KEY,
    TITLE_SIZE,
    TOC_FIELD,
    TOC_PLACEHOLDER,
    TOC_TITLE,
    TOC_TITLE_ALIGNMENT,
    USAGE,
    VALUE_ATTRIBUTE,
    WHOLE_LISTING_LINES,
    WORD_PID_PATTERN,
    WORD_PREFIX,
    WORD_PROCESS,
    WORD_PROG_ID,
    WORD_SCRIPT,
    WORD_STEP,
    WORD_TIMEOUT_ERROR,
    WORD_TIMEOUT_SECONDS,
    WORD_TRACE_PREFIX,
)
from pipelines.source import (
    Block,
    Figure,
    Heading,
    Listing,
    PageBreak,
    Paper,
    Paragraph,
    Run,
    SourceError,
    Table,
    load_paper,
    read_paragraph,
)
from pipelines.trace import ENTRY, EXIT, FAIL, PREFIX, SKIP, emit, line

PID_PATTERN = re.compile(WORD_PID_PATTERN)
LINE_ENDINGS = re.compile(r"\r\n?")


def language_tag(value: str) -> str:
    if not value:
        raise argparse.ArgumentTypeError(f"{LANGUAGE_ARGUMENT} needs a language tag")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=f"python -m {NAME} {COMMAND}", usage=USAGE)
    parser.add_argument(PAPER_ARGUMENT, type=Path, required=True, help=PAPER_HELP)
    parser.add_argument(OUTPUT_ARGUMENT, type=Path, help=OUT_HELP)
    parser.add_argument(NO_WORD_ARGUMENT, action=STORE_TRUE, help=NO_WORD_HELP)
    parser.add_argument(PAGES_DIR_ARGUMENT, type=Path, help=PAGES_DIR_HELP)
    parser.add_argument(LANGUAGE_ARGUMENT, type=language_tag, default=LANGUAGE, help=LANGUAGE_HELP)
    return parser


def entry_detail(options: argparse.Namespace) -> str:
    out = NOT_GIVEN if options.out is None else str(options.out)
    pages = NOT_GIVEN if options.pages_dir is None else str(options.pages_dir)
    return f"paper={options.paper} out={out} no_word={options.no_word} pages_dir={pages} language={options.language}"


def output_path(paper: Path, out: Path | None) -> Path:
    if out is not None:
        return out
    name = paper.name or paper.resolve().name
    return paper / f"{name}{DOCX_SUFFIX}"


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    try:
        options = build_parser().parse_args(arguments)
    except SystemExit as error:
        return EXIT_OK if error.code is None else int(error.code)
    emit(PREFIX, ENTRY, COMMAND, entry_detail(options))
    code = EXIT_FAIL
    detail = ""
    try:
        code, detail = run(options)
    except (SourceError, OSError, ValueError) as error:
        emit(PREFIX, FAIL, COMMAND, failure(error))
    emit(PREFIX, EXIT, COMMAND, " ".join(part for part in (f"code={code}", detail) if part))
    return code


def failure(error: Exception) -> str:
    text = " ".join(str(error).splitlines())
    return f"error={type(error).__name__}: {text}"


def run(options: argparse.Namespace) -> tuple[int, str]:
    paper = load_paper(options.paper)
    emit(PREFIX, OK, COMMAND, f"step={STEP_LOAD} {load_detail(paper)}")
    target = output_path(options.paper, options.out)
    target.parent.mkdir(parents=True, exist_ok=True)
    compose(paper, options.language).save(str(target))
    emit(PREFIX, OK, COMMAND, f"step={STEP_DOCX} file={target}")
    detail = f"docx={target} pdf={NOT_GIVEN}"
    if options.no_word:
        return EXIT_OK, detail
    cause = word_ready()
    if cause is not None:
        emit(PREFIX, SKIP, COMMAND, f"{WORD_STEP} cause={cause}")
        return EXIT_FAIL, detail
    pdf = target.with_suffix(PDF_SUFFIX)
    code, output = word_step(target, pdf, options.pages_dir)
    relay(output)
    written = pdf if code == 0 else NOT_GIVEN
    emit(PREFIX, OK, COMMAND, f"step={STEP_WORD} code={code} pdf={written}")
    blank_properties(target)
    emit(PREFIX, OK, COMMAND, f"step={STEP_PROPERTIES} file={target}")
    if code != 0:
        emit(PREFIX, FAIL, COMMAND, f"{WORD_STEP} code={code}")
        return code, detail
    return EXIT_OK, f"docx={target} pdf={pdf}"


def load_detail(paper: Paper) -> str:
    counts = Counter(type(block).__name__ for block in paper.blocks)
    parts = (
        f"headings={counts[Heading.__name__]}",
        f"paragraphs={counts[Paragraph.__name__]}",
        f"figures={counts[Figure.__name__]}",
        f"tables={counts[Table.__name__]}",
        f"listings={counts[Listing.__name__]}",
        f"references={len(paper.references)}",
    )
    return " ".join(parts)


def relay(output: str) -> None:
    for text in output.splitlines():
        line(WORD_TRACE_PREFIX.rstrip(), text.removeprefix(WORD_TRACE_PREFIX))


def pwsh_path() -> str | None:
    return shutil.which(PWSH)


def word_installed() -> bool:
    try:
        import winreg
    except ImportError:
        return False
    with contextlib.suppress(OSError):
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, WORD_PROG_ID))
        return True
    return False


def word_ready() -> str | None:
    if pwsh_path() is None:
        return MISSING_PWSH_CAUSE
    if not word_installed():
        return MISSING_WORD_CAUSE
    return None


def word_command(target: Path, pdf: Path, pages_dir: Path | None) -> list[str]:
    script = Path(__file__).resolve().parent / WORD_SCRIPT
    command = [
        pwsh_path() or PWSH,
        NO_PROFILE_ARGUMENT,
        FILE_ARGUMENT,
        str(script),
        DOCX_ARGUMENT,
        str(target.resolve()),
        PDF_ARGUMENT,
        str(pdf.resolve()),
    ]
    if pages_dir is not None:
        command.extend((SCRIPT_PAGES_DIR_ARGUMENT, str(pages_dir.resolve())))
    return command


def word_step(target: Path, pdf: Path, pages_dir: Path | None) -> tuple[int, str]:
    return run_process(word_command(target, pdf, pages_dir), WORD_TIMEOUT_SECONDS)


def run_process(command: Sequence[str], timeout: float) -> tuple[int, str]:
    started = time.time()
    with tempfile.TemporaryFile() as output:
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT)
        try:
            process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired as error:
            raise timed_out(process, output, started, timeout) from error
        return process.returncode, read_output(output)


def timed_out(process: subprocess.Popen, output: IO[bytes], started: float, timeout: float) -> TimeoutError:
    text = read_output(output)
    stopped, alive = stop([*descendants(process.pid, started), *word_pids(text)])
    with contextlib.suppress(subprocess.TimeoutExpired):
        process.communicate(timeout=KILL_WAIT_SECONDS)
    return TimeoutError(
        "\n".join(
            (
                WORD_TIMEOUT_ERROR.format(timeout=timeout),
                STOPPED_PIDS.format(pids=listed(stopped)),
                ALIVE_PIDS.format(pids=listed(alive)),
                text,
            )
        )
    )


def read_output(output: IO[bytes]) -> str:
    output.seek(0)
    return LINE_ENDINGS.sub(LINE_BREAK, output.read().decode(READ_ENCODING, DECODE_REPLACE))


def listed(pids: Sequence[int]) -> str:
    return PID_SEPARATOR.join(str(pid) for pid in sorted(pids))


def descendants(pid: int, started: float) -> list[int]:
    parents: dict[int, int] = {}
    for process in psutil.process_iter(["pid", "ppid", "create_time"]):
        if (process.info["create_time"] or 0) >= started:
            parents[process.pid] = process.info["ppid"] or 0
    found = {pid}
    growing = True
    while growing:
        growing = False
        for child, parent in parents.items():
            if child not in found and parent in found:
                found.add(child)
                growing = True
    found.discard(pid)
    return sorted(found)


def stop(pids: Iterable[int]) -> tuple[list[int], list[int]]:
    family: list[psutil.Process] = []
    for pid in pids:
        with contextlib.suppress(psutil.Error):
            family.append(psutil.Process(pid))
    for process in family:
        with contextlib.suppress(psutil.Error):
            process.kill()
    dead, alive = psutil.wait_procs(family, timeout=KILL_WAIT_SECONDS)
    return sorted(process.pid for process in dead), sorted(process.pid for process in alive)


def word_pids(output: str) -> list[int]:
    found = []
    for number in PID_PATTERN.findall(output):
        pid = int(number)
        with contextlib.suppress(psutil.Error):
            if psutil.Process(pid).name().casefold() == WORD_PROCESS.casefold():
                found.append(pid)
    return found


def blank_properties(target: Path) -> Path:
    with ZipFile(target) as archive:
        entries = [(info, archive.read(info.filename)) for info in archive.infolist()]
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        for info, data in entries:
            archive.writestr(info, blank_core(data) if info.filename == CORE_PART else data)
    target.write_bytes(buffer.getvalue())
    return target


def blank_core(data: bytes) -> bytes:
    root = parse_xml(data)
    for tag in BLANK_TAGS:
        for element in root.iter(qn(tag)):
            element.text = ""
    return serialize_part_xml(root)


def compose(paper: Paper, language: str = LANGUAGE) -> DocxDocument:
    document = Document()
    write_styles(document.styles, language)
    write_cover(document, paper)
    write_toc(document)
    write_page_numbers(document)
    write_blocks(document, paper.blocks)
    write_references(document, paper.references, paper.numbers)
    for section in document.sections:
        set_page(section)
    write_properties(document)
    return document


def add_style(styles: Styles, name: str) -> ParagraphStyle:
    style = cast(ParagraphStyle, styles.add_style(name, BODY_STYLE_TYPE))
    style.base_style = styles[NORMAL_STYLE]
    return style


def base_style(styles: Styles, name: str) -> ParagraphStyle:
    return cast(ParagraphStyle, styles[name])


def set_font(style: ParagraphStyle) -> None:
    style.font.name = FONT
    style.font.size = FONT_SIZE
    style.font.color.rgb = FONT_COLOR
    fonts = style.element.xpath(FONT_NAMES_PATH)[0]
    for attribute in THEME_FONT_ATTRIBUTES:
        fonts.attrib.pop(qn(f"{WORD_PREFIX}{attribute}"), None)


def set_language(style: ParagraphStyle, language: str) -> None:
    tag = OxmlElement(LANGUAGE_TAG)
    tag.set(qn(VALUE_ATTRIBUTE), language)
    style.element.xpath(RUN_PROPERTIES_PATH)[0].append(tag)


def set_page(section: Section) -> None:
    section.page_width = PAGE_WIDTH
    section.page_height = PAGE_HEIGHT
    section.top_margin = MARGIN_TOP
    section.bottom_margin = MARGIN_BOTTOM
    section.left_margin = MARGIN_LEFT
    section.right_margin = MARGIN_RIGHT
    section.header_distance = HEADER_DISTANCE
    section.footer_distance = FOOTER_DISTANCE


def write_styles(styles: Styles, language: str) -> None:
    normal = base_style(styles, NORMAL_STYLE)
    set_font(normal)
    normal.paragraph_format.line_spacing = LINE_SPACING
    normal.paragraph_format.space_before = NORMAL_SPACE
    normal.paragraph_format.space_after = NORMAL_SPACE
    set_language(normal, language)
    body = add_style(styles, BODY_STYLE)
    body.paragraph_format.alignment = BODY_ALIGNMENT
    body.paragraph_format.first_line_indent = FIRST_LINE_INDENT
    for level, name in HEADING_STYLES.items():
        heading = base_style(styles, name)
        set_font(heading)
        heading.font.bold = HEADING_BOLD[level]
        heading.font.italic = HEADING_ITALIC[level]
        heading.paragraph_format.alignment = HEADING_ALIGNMENT[level]
        heading.paragraph_format.keep_with_next = True
        heading.paragraph_format.space_before = HEADING_SPACE_BEFORE
        heading.paragraph_format.space_after = HEADING_SPACE_AFTER
    for name in (FIGURE_CAPTION_STYLE, TABLE_CAPTION_STYLE):
        caption = add_style(styles, name)
        set_font(caption)
        caption.font.size = CAPTION_SIZE
        caption.font.italic = True
        caption.paragraph_format.alignment = CENTER_ALIGNMENT
        caption.paragraph_format.space_before = CAPTION_SPACE
        caption.paragraph_format.space_after = CAPTION_SPACE
    base_style(styles, TABLE_CAPTION_STYLE).paragraph_format.keep_with_next = True
    cell = add_style(styles, TABLE_CELL_STYLE)
    set_font(cell)
    cell.font.size = TABLE_SIZE
    cell.paragraph_format.alignment = LEFT_ALIGNMENT
    code = add_style(styles, CODE_STYLE)
    set_font(code)
    code.font.name = CODE_FONT
    code.font.size = CODE_SIZE
    code.paragraph_format.alignment = LEFT_ALIGNMENT
    code.paragraph_format.line_spacing = CODE_LINE_SPACING


def write_cover(document: DocxDocument, paper: Paper) -> None:
    if paper.logo is not None:
        logo = document.add_paragraph()
        logo.paragraph_format.alignment = CENTER_ALIGNMENT
        logo.add_run().add_picture(str(paper.logo), width=LOGO_WIDTH)
    for key, value in paper.cover:
        if key == LOGO_KEY:
            continue
        paragraph = document.add_paragraph()
        paragraph.paragraph_format.alignment = CENTER_ALIGNMENT
        run = paragraph.add_run(value)
        run.font.size = TITLE_SIZE if key == TITLE_KEY else COVER_SIZE
        run.font.bold = key == TITLE_KEY


def write_toc(document: DocxDocument) -> None:
    title = document.add_paragraph()
    title.paragraph_format.alignment = TOC_TITLE_ALIGNMENT
    title.paragraph_format.page_break_before = True
    title.add_run(TOC_TITLE).font.bold = True
    add_field(document.add_paragraph(), TOC_FIELD, TOC_PLACEHOLDER)


def add_field(paragraph: docx_paragraph.Paragraph, instruction: str, placeholder: str) -> None:
    begin = OxmlElement(FIELD_CHAR_TAG)
    begin.set(qn(FIELD_TYPE_ATTRIBUTE), FIELD_BEGIN)
    separate = OxmlElement(FIELD_CHAR_TAG)
    separate.set(qn(FIELD_TYPE_ATTRIBUTE), FIELD_SEPARATE)
    end = OxmlElement(FIELD_CHAR_TAG)
    end.set(qn(FIELD_TYPE_ATTRIBUTE), FIELD_END)
    code = OxmlElement(INSTRUCTION_TAG)
    code.set(qn(SPACE_ATTRIBUTE), SPACE_PRESERVE)
    code.text = FIELD_CODE.format(instruction=instruction)
    result = OxmlElement(TEXT_TAG)
    result.text = placeholder
    for element in (begin, code, separate, result, end):
        paragraph.add_run()._r.append(element)


def write_page_numbers(document: DocxDocument) -> None:
    body = document.add_section()
    body.footer.is_linked_to_previous = False
    footer = body.footer.paragraphs[0]
    footer.paragraph_format.alignment = PAGE_ALIGNMENT
    add_field(footer, PAGE_FIELD, PAGE_PLACEHOLDER)
    start = OxmlElement(PAGE_NUMBER_TAG)
    start.set(qn(PAGE_START_ATTRIBUTE), PAGE_START)
    columns = document.element.body.sectPr.xpath(COLUMNS_PATH)[0]
    columns.addprevious(start)


def write_blocks(document: DocxDocument, blocks: Sequence[Block]) -> None:
    new_page = False
    after_table = False
    figures = tables = listings = 0
    for block in blocks:
        if isinstance(block, PageBreak):
            new_page = True
            continue
        if isinstance(block, Heading):
            paragraph = write_heading(document, block, new_page)
            new_page = False
        elif isinstance(block, Paragraph):
            paragraph = document.add_paragraph(style=BODY_STYLE)
            write_runs(paragraph, block.items)
        elif isinstance(block, Figure):
            figures += 1
            paragraph = write_figure(document, block, figures)
        elif isinstance(block, Table):
            tables += 1
            paragraph = write_table(document, block, tables)
        else:
            listings += 1
            paragraph = write_listing(document, block, listings)
        if after_table:
            paragraph.paragraph_format.space_before = BLOCK_SPACE
        after_table = isinstance(block, Table)


def write_heading(document: DocxDocument, block: Heading, new_page: bool) -> docx_paragraph.Paragraph:
    paragraph = document.add_paragraph(block.text, style=HEADING_STYLES[block.level])
    if new_page or block.level == CHAPTER_LEVEL:
        paragraph.paragraph_format.page_break_before = True
    return paragraph


def write_runs(paragraph: docx_paragraph.Paragraph, items: Iterable[Run]) -> None:
    for item in items:
        run = paragraph.add_run(item.text)
        run.font.italic = item.italic
        run.font.bold = item.bold


def write_figure(document: DocxDocument, block: Figure, number: int) -> docx_paragraph.Paragraph:
    paragraph = document.add_paragraph()
    paragraph.paragraph_format.alignment = CENTER_ALIGNMENT
    paragraph.paragraph_format.keep_with_next = True
    paragraph.paragraph_format.space_before = BLOCK_SPACE
    paragraph.add_run().add_picture(str(block.path), width=FIGURE_WIDTH)
    add_caption(document, FIGURE_WORD, number, block.caption, FIGURE_CAPTION_STYLE)
    return paragraph


def write_table(document: DocxDocument, block: Table, number: int) -> docx_paragraph.Paragraph:
    caption = add_caption(document, TABLE_WORD, number, block.caption, TABLE_CAPTION_STYLE)
    table = document.add_table(len(block.rows) + 1, len(block.header), style=TABLE_STYLE)
    cells = (block.header, *block.rows)
    last = len(cells) - 1
    for index, (row, texts) in enumerate(zip(table.rows, cells, strict=True)):
        properties = row._tr.get_or_add_trPr()
        properties.append(OxmlElement(ROW_CANT_SPLIT_TAG))
        if index == HEADER_ROW:
            properties.append(OxmlElement(ROW_HEADER_TAG))
        for cell, text in zip(row.cells, texts, strict=True):
            paragraph = cell.paragraphs[0]
            paragraph.style = TABLE_CELL_STYLE
            if index < last:
                paragraph.paragraph_format.keep_with_next = True
            paragraph.add_run(text).font.bold = index == HEADER_ROW
    return caption


def write_listing(document: DocxDocument, block: Listing, number: int) -> docx_paragraph.Paragraph:
    lines = block.lines
    paragraphs = [
        write_code_line(document, line.expandtabs(TAB_WIDTH), index == 0, keeps_with_next(index, len(lines)))
        for index, line in enumerate(lines)
    ]
    caption = add_caption(document, CODE_WORD, number, block.caption, FIGURE_CAPTION_STYLE)
    return paragraphs[0] if paragraphs else caption


def write_code_line(document: DocxDocument, text: str, first: bool, followed: bool) -> docx_paragraph.Paragraph:
    paragraph = document.add_paragraph(text, style=CODE_STYLE)
    formatting = paragraph.paragraph_format
    formatting.left_indent = CONTINUATION_INDENT
    formatting.first_line_indent = -CONTINUATION_INDENT
    formatting.keep_together = True
    formatting.keep_with_next = followed
    if first:
        formatting.space_before = BLOCK_SPACE
    return paragraph


def keeps_with_next(index: int, count: int) -> bool:
    if count <= WHOLE_LISTING_LINES:
        return True
    return index < HEAD_LINES or index >= count - TAIL_LINES


def add_caption(document: DocxDocument, word: str, number: int, caption: str, style: str) -> docx_paragraph.Paragraph:
    paragraph = document.add_paragraph(style=style)
    paragraph.add_run(CAPTION_FORMAT.format(word=word, number=number, caption=caption))
    return paragraph


def write_references(document: DocxDocument, references: dict[str, str], numbers: dict[str, int]) -> None:
    heading = document.add_paragraph(REFERENCES_HEADING, style=HEADING_STYLES[REFERENCES_LEVEL])
    heading.paragraph_format.page_break_before = True
    for key, number in sorted(numbers.items(), key=itemgetter(1)):
        entry = document.add_paragraph(style=BODY_STYLE)
        entry.paragraph_format.alignment = REFERENCE_ALIGNMENT
        text = REFERENCE_ENTRY.format(number=number, entry=references[key])
        write_runs(entry, read_paragraph([(number, text)], Path(REFERENCES_FILE)).items)


def write_properties(document: DocxDocument) -> None:
    properties = document.core_properties
    for name in BLANK_PROPERTIES:
        setattr(properties, name, "")
    properties.created = properties.modified = datetime.now(UTC)
