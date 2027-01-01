import argparse
import base64
import json
import shutil
import sys
import tempfile
import unicodedata
from collections import Counter
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import NamedTuple, Never, TextIO

from docx import Document
from docx.oxml import OxmlElement
from docx.shared import Mm, Pt
from docx.styles.style import ParagraphStyle

from pipelines.config import EXIT_FAIL, EXIT_OK, EXIT_USAGE, READ_ENCODING, WRITE_ENCODING
from pipelines.config.docx import (
    DOCX_SUFFIX,
    HEADER_ROW,
    NOT_GIVEN,
    PDF_SUFFIX,
    ROW_CANT_SPLIT_TAG,
    WORD_TIMEOUT_SECONDS,
)
from pipelines.config.pdf import (
    ANSI,
    ARGUMENTS,
    BODY_SIZE_PT,
    CELL_NAME,
    CELL_SPACE_PT,
    CELL_TYPE,
    CELLS,
    CLOSING,
    CODE,
    CODE_COLUMNS,
    CODE_FONT,
    CODE_SIZE_PT,
    COMMAND,
    COMPILE,
    DATA,
    DEFAULT_LANGUAGE,
    DISPLAY_DATA,
    DOCX_OPTION,
    DOCX_TARGET,
    EDGE_MARGIN_MM,
    ENAME,
    ERROR,
    ESCAPES,
    EVALUE,
    EXECUTE_RESULT,
    EXPORT,
    EXPORT_USAGE,
    FENCE,
    FILES,
    FROM_ARGUMENT,
    GAP,
    HANDOUT,
    HANDOUT_USAGE,
    HAS_TYPE,
    HEADER_STYLE,
    HEADING,
    HOLDS,
    KERNELSPEC,
    LANGUAGE,
    LANGUAGE_TAG,
    LEFT_OUT,
    LINE_BREAK,
    MARKDOWN,
    MARKDOWN_FORMAT,
    MARKDOWN_OPTION,
    MARKDOWN_READER,
    METADATA,
    MISSING_DOCX,
    MISSING_MARKDOWN,
    MISSING_NOTEBOOK,
    MISSING_TOOL_CAUSE,
    NO_CELL,
    NO_CELLS,
    NO_DATA,
    NO_OUTPUTS,
    NO_PDF,
    NO_PICTURE,
    NO_TARGET,
    NO_TYPE,
    NO_TYPST,
    NO_TYPST_PDF,
    NOT_OBJECT,
    NOTE,
    NOTEBOOK,
    NOTEBOOK_OPTION,
    NOTEBOOK_USAGE,
    OUT_OPTION,
    OUTPUT_ARGUMENT,
    OUTPUT_COLUMNS,
    OUTPUT_SIZE_PT,
    OUTPUT_TYPE,
    OUTPUTS,
    PAGE_HEIGHT_MM,
    PAGE_WIDTH_MM,
    PANDOC,
    PARAGRAPH_AFTER_PT,
    PARAGRAPH_BEFORE_PT,
    PICTURE_BLOCK,
    PICTURE_KIND,
    PICTURE_MIME,
    PICTURE_NAME,
    PLACE,
    PLAIN_MIME,
    PNG_SIGNATURE,
    PRINT_DEFAULT_DATA,
    PROGRAM,
    RAW_BLOCK,
    REFERENCE,
    REFERENCE_ARGUMENT,
    REFERENCE_DATA,
    REFERENCE_TARGET,
    SCRIPT_NO_SAVE_ARGUMENT,
    SETUP,
    SHIFT_HEADINGS,
    SIDE_MARGIN_MM,
    SINGLE_SPACING,
    SKIPPED_KIND,
    SOURCE,
    SPACED_STYLES,
    STEP,
    STREAM,
    SUBCOMMAND,
    TAB_SIZE,
    TABLES,
    TEXT,
    TEXT_KIND,
    TITLE_BLOCK,
    TITLE_NAME,
    TITLE_OPTION,
    TITLE_SIZE_PT,
    TO_ARGUMENT,
    TOOL_TIMEOUT_SECONDS,
    TYPST,
    TYPST_FORMAT,
    TYPST_SOURCE,
    USAGE,
    WORD,
    WORK_PREFIX,
    WRITTEN_AGAIN,
)
from pipelines.docx import relay, run_process, word_command, word_ready
from pipelines.trace import ENTRY, EXIT, FAIL, PREFIX, emit


def lines(name: str, text: str, phase: str, stream: TextIO | None = None) -> None:
    for line in text.split(LINE_BREAK):
        if line.strip():
            emit(PREFIX, phase, name, line.rstrip(), stream)


def fail(name: str, detail: str, stream: TextIO | None = None) -> None:
    lines(name, detail, FAIL, stream)


class UsageError(Exception): ...


class ToolError(Exception): ...


class NotebookError(ValueError): ...


class Output(NamedTuple):
    kind: str
    text: str = ""
    picture: bytes = b""
    reason: str = ""


class Cell(NamedTuple):
    kind: str
    source: str
    outputs: tuple[Output, ...] = ()


class Notebook(NamedTuple):
    cells: list[Cell]
    language: str


class Heading(NamedTuple):
    cell: int
    line: int
    text: str


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> Never:
        fail(ARGUMENTS, f"error={message}", sys.stderr)
        super().error(message)


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(prog=PROGRAM, usage=USAGE, allow_abbrev=False, color=False)
    commands = parser.add_subparsers(dest=SUBCOMMAND, required=True, parser_class=Parser)
    export = commands.add_parser(EXPORT, usage=EXPORT_USAGE, allow_abbrev=False, color=False)
    export.add_argument(DOCX_OPTION, type=Path, required=True)
    export.add_argument(OUT_OPTION, type=Path, required=True)
    handout = commands.add_parser(HANDOUT, usage=HANDOUT_USAGE, allow_abbrev=False, color=False)
    handout.add_argument(MARKDOWN_OPTION, type=Path, nargs="+", required=True)
    handout.add_argument(OUT_OPTION, type=Path)
    notebook = commands.add_parser(NOTEBOOK, usage=NOTEBOOK_USAGE, allow_abbrev=False, color=False)
    notebook.add_argument(NOTEBOOK_OPTION, type=Path, required=True)
    notebook.add_argument(OUT_OPTION, type=Path, required=True)
    notebook.add_argument(TITLE_OPTION)
    return parser


def tool_path(name: str) -> str | None:
    return shutil.which(name)


def missing_tool(name: str) -> bool:
    if tool_path(name) is not None:
        return False
    fail(name, f"cause={MISSING_TOOL_CAUSE.format(tool=name)}")
    return True


def export_command(docx: Path, pdf: Path) -> list[str]:
    return [*word_command(docx, pdf, None), SCRIPT_NO_SAVE_ARGUMENT]


def pandoc_command(*arguments: str) -> list[str]:
    return [tool_path(PANDOC) or PANDOC, *arguments]


def typst_command(*arguments: str) -> list[str]:
    return [tool_path(TYPST) or TYPST, *arguments]


def word_pdf(docx: Path, pdf: Path) -> int:
    emit(PREFIX, ENTRY, WORD, f"docx={docx} pdf={pdf}")
    code, output = run_process(export_command(docx, pdf), WORD_TIMEOUT_SECONDS)
    relay(output)
    written = pdf.is_file()
    if code == EXIT_OK and not written:
        fail(WORD, f"error={NO_PDF.format(path=pdf)}")
    emit(PREFIX, EXIT, WORD, f"code={code} pdf={pdf if written else NOT_GIVEN}")
    return EXIT_OK if code == EXIT_OK and written else EXIT_FAIL


def export_docx(options: argparse.Namespace) -> tuple[int, str]:
    docx = options.docx
    if not docx.is_file():
        raise UsageError(MISSING_DOCX.format(path=docx))
    cause = word_ready()
    if cause is not None:
        fail(WORD, f"cause={cause}")
        return EXIT_FAIL, ""
    pdf = options.out.resolve()
    pdf.parent.mkdir(parents=True, exist_ok=True)
    code = word_pdf(docx.resolve(), pdf)
    return code, f"pdf={pdf}" if code == EXIT_OK else ""


def run_tool(name: str, command: list[str]) -> tuple[int, str]:
    emit(PREFIX, ENTRY, name, f"command={' '.join(command)}")
    code, output = run_process(command, TOOL_TIMEOUT_SECONDS)
    lines(name, output, NOTE if code == EXIT_OK else FAIL)
    emit(PREFIX, EXIT, name, f"code={code}")
    return code, output


def pandoc_writes(target_name: str, command: list[str], target: Path) -> bool:
    code, output = run_tool(PANDOC, command)
    written = target.is_file()
    if code == EXIT_OK and not written:
        fail(PANDOC, f"error={NO_TARGET.format(name=target_name, path=target)}")
    return code == EXIT_OK and written


def page_layout(path: Path) -> None:
    document = Document(str(path))
    for section in document.sections:
        section.page_width, section.page_height = Mm(PAGE_WIDTH_MM), Mm(PAGE_HEIGHT_MM)
        section.top_margin = section.bottom_margin = Mm(EDGE_MARGIN_MM)
        section.header_distance = section.footer_distance = Mm(EDGE_MARGIN_MM)
        section.left_margin = section.right_margin = Mm(SIDE_MARGIN_MM)
    for style in document.styles:
        if isinstance(style, ParagraphStyle) and style.name in SPACED_STYLES:
            style.font.size = Pt(BODY_SIZE_PT)
            style.paragraph_format.space_before = Pt(PARAGRAPH_BEFORE_PT)
            style.paragraph_format.space_after = Pt(PARAGRAPH_AFTER_PT)
            style.paragraph_format.line_spacing = SINGLE_SPACING
        elif isinstance(style, ParagraphStyle) and style.name == HEADER_STYLE:
            style.paragraph_format.space_before = Pt(PARAGRAPH_BEFORE_PT)
    document.save(str(path))


def flat_cells(path: Path) -> int:
    document = Document(str(path))
    for table in document.tables:
        for index, row in enumerate(table.rows):
            row._tr.get_or_add_trPr().insert(0, OxmlElement(ROW_CANT_SPLIT_TAG))
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    paragraph.paragraph_format.space_before = Pt(CELL_SPACE_PT)
                    paragraph.paragraph_format.space_after = Pt(CELL_SPACE_PT)
                    if index == HEADER_ROW:
                        paragraph.paragraph_format.keep_with_next = True
    document.save(str(path))
    return len(document.tables)


def reference_doc(folder: Path) -> Path | None:
    path = folder / REFERENCE_DATA
    command = pandoc_command(OUTPUT_ARGUMENT, str(path), PRINT_DEFAULT_DATA, REFERENCE_DATA)
    if not pandoc_writes(REFERENCE_TARGET, command, path):
        return None
    page_layout(path)
    emit(PREFIX, STEP, REFERENCE, f"docx={path}")
    return path


def handout_file(markdown: Path, out: Path, reference: Path, seen: set[Path]) -> bool:
    docx = out / f"{markdown.stem}{DOCX_SUFFIX}"
    pdf = out / f"{markdown.stem}{PDF_SUFFIX}"
    out.mkdir(parents=True, exist_ok=True)
    command = pandoc_command(
        FROM_ARGUMENT,
        MARKDOWN_FORMAT,
        str(markdown),
        OUTPUT_ARGUMENT,
        str(docx),
        f"{REFERENCE_ARGUMENT}{reference}",
    )
    if not pandoc_writes(DOCX_TARGET, command, docx):
        return False
    tables = flat_cells(docx)
    emit(PREFIX, STEP, HANDOUT, f"markdown={markdown} docx={docx} {TABLES}={tables}")
    if pdf in seen:
        emit(PREFIX, NOTE, HANDOUT, WRITTEN_AGAIN.format(pdf=pdf, markdown=markdown))
    seen.add(pdf)
    return word_pdf(docx.resolve(), pdf.resolve()) == EXIT_OK


def handout(options: argparse.Namespace) -> tuple[int, str]:
    files = options.markdown
    for markdown in files:
        if not markdown.is_file():
            raise UsageError(MISSING_MARKDOWN.format(path=markdown))
    if missing_tool(PANDOC):
        return EXIT_FAIL, ""
    cause = word_ready()
    if cause is not None:
        fail(WORD, f"cause={cause}")
        return EXIT_FAIL, ""
    written = 0
    with tempfile.TemporaryDirectory(prefix=WORK_PREFIX) as name:
        reference = reference_doc(Path(name).resolve())
        if reference is None:
            return EXIT_FAIL, f"{FILES}={written}"
        seen: set[Path] = set()
        for markdown in files:
            out = (options.out or markdown.parent).resolve()
            if not handout_file(markdown.resolve(), out, reference, seen):
                return EXIT_FAIL, f"{FILES}={written}"
            written += 1
    return EXIT_OK, f"{FILES}={written}"


def text_of(value: object) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "".join(item for item in value if isinstance(item, str))
    return ""


def clean(text: str) -> str:
    plain = ANSI.sub("", text).replace("\r\n", "\n").replace("\r", "\n").expandtabs(TAB_SIZE)
    return "".join(char for char in plain if char == "\n" or unicodedata.category(char)[0] != "C")


def literal(text: str) -> str:
    kept = "".join(ESCAPES.get(char, char) for char in text if char in ESCAPES or unicodedata.category(char)[0] != "C")
    return f'"{kept}"'


def mark(char: str) -> bool:
    return unicodedata.category(char)[0] == "M"


def cut(text: str, limit: int) -> str:
    lines = []
    for line in text.split(LINE_BREAK):
        pieces = []
        start = 0
        while len(line) - start > limit:
            end = start + limit
            if mark(line[end]):
                base = end
                while base > start and mark(line[base]):
                    base -= 1
                if base > start:
                    end = base
                else:
                    while end < len(line) and mark(line[end]):
                        end += 1
            pieces.append(line[start:end])
            start = end
        if start < len(line) or not pieces:
            pieces.append(line[start:])
        lines.extend(pieces)
    return LINE_BREAK.join(lines)


def picture(value: object, place: str) -> Output:
    try:
        data = base64.b64decode(text_of(value))
    except ValueError:
        data = b""
    if not data.startswith(PNG_SIGNATURE):
        raise NotebookError(NO_PICTURE.format(place=place))
    return Output(PICTURE_KIND, picture=data)


def left_out(data: dict) -> str:
    mimes = sorted(str(key) for key in data if key not in (PICTURE_MIME, PLAIN_MIME))
    return f"{LEFT_OUT} {', '.join(mimes)}" if mimes else ""


def read_output(output: object, place: str) -> Output:
    if not isinstance(output, dict):
        return Output(SKIPPED_KIND, reason=f"{SKIPPED_KIND} {NOT_OBJECT}")
    kind = output.get(OUTPUT_TYPE)
    data = output.get(DATA)
    data = data if isinstance(data, dict) else {}
    rich = kind in (DISPLAY_DATA, EXECUTE_RESULT)
    if rich and PICTURE_MIME in data:
        return picture(data[PICTURE_MIME], place)._replace(reason=left_out(data))
    if kind == STREAM:
        return Output(TEXT_KIND, text=clean(text_of(output.get(TEXT))))
    if rich and PLAIN_MIME in data:
        return Output(TEXT_KIND, text=clean(text_of(data[PLAIN_MIME])), reason=left_out(data))
    if kind == ERROR:
        return Output(TEXT_KIND, text=clean(f"{text_of(output.get(ENAME))}: {text_of(output.get(EVALUE))}"))
    if rich:
        mimes = ", ".join(sorted(str(key) for key in data)) or NO_DATA
        return Output(SKIPPED_KIND, reason=f"{SKIPPED_KIND} {HOLDS} {mimes}")
    return Output(SKIPPED_KIND, reason=f"{SKIPPED_KIND} {HAS_TYPE} {kind!r}")


def read_outputs(outputs: object, index: int) -> tuple[Output, ...]:
    if not isinstance(outputs, list):
        raise NotebookError(NO_OUTPUTS.format(index=index))
    return tuple(
        read_output(output, PLACE.format(index=index, number=number)) for number, output in enumerate(outputs, start=1)
    )


def language_of(data: dict) -> str:
    metadata = data.get(METADATA)
    spec = metadata.get(KERNELSPEC) if isinstance(metadata, dict) else None
    language = spec.get(LANGUAGE) if isinstance(spec, dict) else None
    if isinstance(language, str) and LANGUAGE_TAG.fullmatch(language):
        return language
    return DEFAULT_LANGUAGE


def read_notebook(data: object) -> Notebook:
    if not isinstance(data, dict) or not isinstance(data.get(CELLS), list):
        raise NotebookError(NO_CELLS)
    cells = []
    for index, cell in enumerate(data[CELLS], start=1):
        if not isinstance(cell, dict):
            raise NotebookError(NO_CELL.format(index=index))
        kind = cell.get(CELL_TYPE)
        if not isinstance(kind, str) or not kind:
            raise NotebookError(NO_TYPE.format(index=index))
        outputs = read_outputs(cell.get(OUTPUTS, []), index) if kind == CODE else ()
        cells.append(Cell(kind, clean(text_of(cell.get(SOURCE))), outputs))
    return Notebook(cells, language_of(data))


def heading_line(source: str) -> int | None:
    open_mark = ""
    for index, line in enumerate(source.split(LINE_BREAK)):
        if open_mark:
            closing = CLOSING.fullmatch(line)
            if closing and closing[1][0] == open_mark[0] and len(closing[1]) >= len(open_mark):
                open_mark = ""
            continue
        fence = FENCE.fullmatch(line)
        if fence and (fence[1][0] == "~" or "`" not in fence[2]):
            open_mark = fence[1]
            continue
        if HEADING.fullmatch(line):
            return index
    return None


def first_heading(cells: list[Cell]) -> Heading | None:
    for index, cell in enumerate(cells):
        if cell.kind == MARKDOWN and (line := heading_line(cell.source)) is not None:
            return Heading(index, line, HEADING.fullmatch(cell.source.split(LINE_BREAK)[line])[1])
    return None


def without_heading(source: str) -> str:
    lines = source.split(LINE_BREAK)
    if (line := heading_line(source)) is not None:
        del lines[line]
    return LINE_BREAK.join(lines)


def raw_block(text: str, size: int, language: str = "") -> str:
    lang = f", lang: {literal(language)}" if language else ""
    return RAW_BLOCK.format(size=size, font=literal(CODE_FONT), text=literal(text), lang=lang) + GAP


def typst_source(cells: list[Cell], title: str, language: str, work: Path, convert: Callable[[str, str], str]) -> str:
    parts = [SETUP, TITLE_BLOCK.format(size=TITLE_SIZE_PT, title=title) + GAP]
    for index, cell in enumerate(cells, start=1):
        if cell.kind == MARKDOWN:
            if cell.source.strip():
                parts.append(convert(CELL_NAME.format(index=index), cell.source).rstrip(LINE_BREAK) + "\n\n")
        elif cell.kind == CODE:
            if cell.source.strip():
                parts.append(raw_block(cut(cell.source, CODE_COLUMNS), CODE_SIZE_PT, language))
            for number, output in enumerate(cell.outputs, start=1):
                if output.kind == PICTURE_KIND:
                    name = PICTURE_NAME.format(index=index, number=number)
                    (work / name).write_bytes(output.picture)
                    parts.append(PICTURE_BLOCK.format(name=name) + GAP)
                elif output.text.strip():
                    parts.append(raw_block(cut(output.text, OUTPUT_COLUMNS), OUTPUT_SIZE_PT))
    return "".join(parts)


def typst_of(work: Path, name: str, markdown: str) -> str:
    source, target = work / f"{name}.md", work / f"{name}.typ"
    source.write_text(markdown, encoding=WRITE_ENCODING, newline=LINE_BREAK)
    command = pandoc_command(
        FROM_ARGUMENT,
        MARKDOWN_READER,
        TO_ARGUMENT,
        TYPST_FORMAT,
        SHIFT_HEADINGS,
        OUTPUT_ARGUMENT,
        str(target),
        str(source),
    )
    if not pandoc_writes(TYPST_FORMAT, command, target):
        raise ToolError(NO_TYPST.format(name=name))
    return target.read_text(encoding=READ_ENCODING)


def notebook_source(notebook: Notebook, options: argparse.Namespace, work: Path) -> str:
    convert = partial(typst_of, work)
    cells = notebook.cells
    if options.title is not None:
        title = f"#{literal(options.title)}"
    elif (heading := first_heading(cells)) is not None:
        title = convert(TITLE_NAME, heading.text).rstrip(LINE_BREAK)
        cells = [
            *cells[: heading.cell],
            cells[heading.cell]._replace(source=without_heading(cells[heading.cell].source)),
            *cells[heading.cell + 1 :],
        ]
    else:
        title = f"#{literal(options.notebook.stem)}"
    return typst_source(cells, title, notebook.language, work, convert)


def notebook_pdf(options: argparse.Namespace) -> tuple[int, str]:
    path = options.notebook
    if not path.is_file():
        raise UsageError(MISSING_NOTEBOOK.format(path=path))
    if [name for name in (PANDOC, TYPST) if missing_tool(name)]:
        return EXIT_FAIL, ""
    notebook = read_notebook(json.loads(path.read_text(encoding=READ_ENCODING)))
    cells = notebook.cells
    kinds = Counter(cell.kind for cell in cells)
    emit(
        PREFIX,
        STEP,
        NOTEBOOK,
        f"{CELLS}={len(cells)} {MARKDOWN}={kinds[MARKDOWN]} {CODE}={kinds[CODE]} language={notebook.language}",
    )
    for index, cell in enumerate(cells, start=1):
        if cell.kind not in (MARKDOWN, CODE):
            emit(PREFIX, NOTE, NOTEBOOK, f"cell={index} {SKIPPED_KIND} kind={cell.kind}")
        for number, output in enumerate(cell.outputs, start=1):
            if output.reason:
                emit(PREFIX, NOTE, NOTEBOOK, f"cell={index} output={number} {output.reason}")
    pdf = options.out.resolve()
    pdf.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=WORK_PREFIX) as name:
        work = Path(name).resolve()
        source = work / TYPST_SOURCE
        source.write_text(notebook_source(notebook, options, work), encoding=WRITE_ENCODING, newline=LINE_BREAK)
        code, output = run_tool(TYPST, typst_command(COMPILE, str(source), str(pdf)))
    written = pdf.is_file()
    if code == EXIT_OK and not written:
        fail(TYPST, f"error={NO_TYPST_PDF.format(path=pdf)}")
    return (EXIT_OK, f"pdf={pdf}") if code == EXIT_OK and written else (EXIT_FAIL, "")


def shown(value: object) -> str:
    if isinstance(value, list):
        return " ".join(str(item) for item in value)
    return str(value)


WORK = {EXPORT: export_docx, HANDOUT: handout, NOTEBOOK: notebook_pdf}


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    try:
        options = build_parser().parse_args(arguments)
    except SystemExit as error:
        return error.code
    code, detail = EXIT_FAIL, ""
    options_text = " ".join(f"{name}={shown(value)}" for name, value in vars(options).items())
    emit(PREFIX, ENTRY, COMMAND, options_text)
    try:
        code, detail = WORK[options.command](options)
    except UsageError as error:
        fail(COMMAND, f"error={error}")
        code, detail = EXIT_USAGE, ""
    except Exception as error:
        fail(COMMAND, f"error={type(error).__name__}: {error}")
        code, detail = EXIT_FAIL, ""
    emit(PREFIX, EXIT, COMMAND, f"code={code} {detail}".rstrip())
    return code


if __name__ == "__main__":
    sys.exit(main())
