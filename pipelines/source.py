import ast
import csv
import re
import unicodedata
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from io import StringIO
from itertools import pairwise
from pathlib import Path

from docx.image.exceptions import InvalidImageStreamError, UnexpectedEndOfFileError, UnrecognizedImageError
from docx.image.image import Image

from pipelines.config import READ_ENCODING
from pipelines.config.docx import (
    AMBIGUOUS_FUNCTION_ERROR,
    BAD_ENCODING_ERROR,
    BAD_MARK_ERROR,
    BAD_REFERENCE_ERROR,
    BAD_ROW_ERROR,
    BAD_TABLE_ERROR,
    BAD_TABLE_TYPE_ERROR,
    BLANK_KEY_ERROR,
    BOLD_MARK,
    CAPTION_CITATION_ERROR,
    CITATION_END,
    CITATION_ERROR,
    CITATION_KEY_SEPARATOR,
    CITATION_NUMBERS,
    CITATION_PATTERN,
    CITATION_START,
    CONTROL_ERROR,
    COVER_FILE,
    COVER_SEPARATOR,
    DECODE_STRICT,
    DUPLICATE_REFERENCE_ERROR,
    FIGURE_MARK,
    FORMAT_MARK_CATEGORY,
    HEADING_MARK_ERROR,
    HEADING_MARKS,
    HEADING_START,
    KEY_END,
    LINE_BREAK,
    LINE_ERROR,
    LIST_SEPARATOR,
    LOGO_KEY,
    MARK_CLOSE,
    MARK_ERROR,
    MARK_FIELDS,
    MARK_NEEDS,
    MARK_OPEN,
    MARK_SEPARATOR,
    MARK_STARTS,
    MISSING_FILE_ERROR,
    MISSING_PAPER_ERROR,
    NEW_PAGE_ERROR,
    NEW_PAGE_MARK,
    NEW_PAGE_WORD,
    NO_HEADER_ERROR,
    NO_LINE,
    NO_SECTION_ERROR,
    OUTSIDE_PAPER_ERROR,
    PARAGRAPH_JOIN,
    QUALIFIED_SEPARATOR,
    QUOTE_MARK,
    READ_ERROR,
    REFERENCE_BULLET,
    REFERENCE_CITATION_ERROR,
    REFERENCE_KEY_PATTERN,
    REFERENCES_FILE,
    REVERSE_SOLIDUS,
    SECTIONS_DIR,
    SOURCE_SUFFIX,
    SOURCE_SYNTAX_ERROR,
    TABLE_DELIMITERS,
    TABLE_MARK,
    UNCITED_ERROR,
    UNKNOWN_FUNCTION_ERROR,
    UNKNOWN_KEY_ERROR,
    UNPAIRED_BOLD_ERROR,
    UNPAIRED_QUOTE_ERROR,
    UNREADABLE_PICTURE_ERROR,
    XML_INVALID_CHARACTERS,
)

CITATION = re.compile(CITATION_PATTERN)
REFERENCE_KEY = re.compile(REFERENCE_KEY_PATTERN)
DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
UNREADABLE_PICTURES = (InvalidImageStreamError, UnexpectedEndOfFileError, UnrecognizedImageError)
type Rows = tuple[tuple[str, ...], ...]


class SourceError(Exception):
    def __init__(self, file: Path, line: int, cause: str) -> None:
        super().__init__(file, line, cause)
        self.file = file
        self.line = line
        self.cause = cause

    def __str__(self) -> str:
        place = f"{self.file}:{self.line}" if self.line else f"{self.file}"
        return f"{place}: {self.cause}"


@dataclass(frozen=True)
class Run:
    text: str
    italic: bool = False
    bold: bool = False


@dataclass(frozen=True)
class Citation:
    keys: tuple[str, ...]
    name: Path
    line: int


@dataclass(frozen=True)
class Heading:
    level: int
    text: str


@dataclass(frozen=True)
class Paragraph:
    items: tuple[Run | Citation, ...]


@dataclass(frozen=True)
class PageBreak:
    name: Path
    line: int


@dataclass(frozen=True)
class Figure:
    path: Path
    caption: str


@dataclass(frozen=True)
class Table:
    path: Path
    caption: str
    header: tuple[str, ...]
    rows: Rows


@dataclass(frozen=True)
class Listing:
    path: Path
    function: str
    caption: str
    lines: tuple[str, ...]


type Block = Heading | Paragraph | PageBreak | Figure | Table | Listing


@dataclass(frozen=True)
class Paper:
    cover: list[tuple[str, str]]
    references: dict[str, str]
    blocks: list[Block]
    numbers: dict[str, int]
    logo: Path | None


def load_paper(folder: Path, errors: str = DECODE_STRICT) -> Paper:
    if not folder.is_dir():
        raise SourceError(folder, NO_LINE, MISSING_PAPER_ERROR.format(path=folder))
    cover, logo = read_cover(folder / COVER_FILE, folder, errors)
    references = read_references(folder / REFERENCES_FILE, errors)
    blocks = parse_sections(folder / SECTIONS_DIR, folder, errors)
    numbers = number_citations(blocks, references, folder / REFERENCES_FILE)
    return Paper(cover, references, resolve_citations(blocks, numbers), numbers, logo)


def read_source(path: Path, errors: str) -> str:
    try:
        text = path.read_text(encoding=READ_ENCODING, errors=errors)
    except UnicodeDecodeError as error:
        raise SourceError(path, NO_LINE, BAD_ENCODING_ERROR.format(path=path, position=error.start)) from error
    except OSError as error:
        raise SourceError(path, NO_LINE, read_cause(path, error)) from error
    for number, line in enumerate(text.split(LINE_BREAK), start=1):
        if XML_INVALID_CHARACTERS.intersection(line):
            raise SourceError(path, number, CONTROL_ERROR)
    return text


def read_cause(path: Path, error: OSError) -> str:
    if isinstance(error, FileNotFoundError | NotADirectoryError):
        return MISSING_FILE_ERROR.format(path=path)
    return READ_ERROR.format(path=path, cause=error.strerror or error)


def read_named_source(path: Path, name: Path, number: int, errors: str) -> str:
    try:
        return read_source(path, errors)
    except SourceError as error:
        raise SourceError(name, number, str(error) if error.line else error.cause) from error


def source_lines(path: Path, errors: str) -> Iterator[tuple[int, str]]:
    for number, raw in enumerate(read_source(path, errors).split(LINE_BREAK), start=1):
        line = raw.strip()
        if without_format_marks(line).strip():
            yield number, line


def without_format_marks(line: str) -> str:
    return "".join(char for char in line if unicodedata.category(char) != FORMAT_MARK_CATEGORY)


def read_cover(path: Path, paper: Path, errors: str) -> tuple[list[tuple[str, str]], Path | None]:
    cover: list[tuple[str, str]] = []
    logo: tuple[int, str] | None = None
    for number, line in source_lines(path, errors):
        key, value = cover_pair(line, path, number)
        cover.append((key, value))
        if key == LOGO_KEY and logo is None:
            logo = (number, value)
    if logo is None or not logo[1]:
        return cover, None
    return cover, picture_file(paper, logo[1], path, logo[0])


def cover_pair(line: str, path: Path, number: int) -> tuple[str, str]:
    key, separator, value = line.partition(COVER_SEPARATOR)
    if not separator and line.endswith(KEY_END):
        key, separator, value = line.removesuffix(KEY_END), COVER_SEPARATOR, ""
    if not separator:
        raise SourceError(path, number, LINE_ERROR.format(separator=COVER_SEPARATOR))
    if not key.strip():
        raise SourceError(path, number, BLANK_KEY_ERROR)
    return key.strip(), value.strip()


def read_references(path: Path, errors: str) -> dict[str, str]:
    references: dict[str, str] = {}
    for number, line in source_lines(path, errors):
        if line.startswith(HEADING_START):
            continue
        key, separator, value = line.removeprefix(REFERENCE_BULLET).partition(COVER_SEPARATOR)
        if not separator:
            raise SourceError(path, number, LINE_ERROR.format(separator=COVER_SEPARATOR))
        key = key.strip()
        if REFERENCE_KEY.fullmatch(key) is None:
            raise SourceError(path, number, BAD_REFERENCE_ERROR.format(key=key))
        if key in references:
            raise SourceError(path, number, DUPLICATE_REFERENCE_ERROR.format(key=key))
        entry = value.strip()
        if CITATION_START in entry:
            raise SourceError(path, number, REFERENCE_CITATION_ERROR)
        read_paragraph([(number, entry)], path)
        references[key] = entry
    return references


def parse_sections(folder: Path, paper: Path, errors: str) -> list[Block]:
    paths = sorted(section_files(folder), key=lambda path: (path.name.casefold(), path.name))
    if not paths:
        raise SourceError(folder, NO_LINE, NO_SECTION_ERROR.format(path=folder))
    blocks = [block for path in paths for block in parse_section(read_source(path, errors), path, paper, errors)]
    for page_break, block in pairwise(blocks):
        if isinstance(page_break, PageBreak) and not isinstance(block, Heading):
            raise SourceError(page_break.name, page_break.line, NEW_PAGE_ERROR)
    return blocks


def section_files(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return [path for path in folder.iterdir() if path.is_file() and path.suffix.lower() == SOURCE_SUFFIX]


def parse_section(text: str, name: Path, paper: Path, errors: str) -> list[Block]:
    blocks: list[Block] = []
    pending: list[tuple[int, str]] = []
    lines = [
        (number, raw.strip() if without_format_marks(raw).strip() else "")
        for number, raw in enumerate(text.split(LINE_BREAK), start=1)
    ]

    def close() -> None:
        if pending:
            blocks.append(read_paragraph(pending, name))
            pending.clear()

    for number, line in lines:
        bare = without_format_marks(line)
        if bare.startswith(MARK_STARTS) or NEW_PAGE_WORD in bare.casefold():
            close()
            blocks.append(read_mark(bare, name, number, paper, errors))
        elif line and not line.startswith(HEADING_START):
            pending.append((number, line))
        else:
            close()
            if line:
                blocks.append(read_heading(line, name, number))
    close()
    return blocks


def read_mark(line: str, name: Path, number: int, paper: Path, errors: str) -> Block:
    if line == NEW_PAGE_MARK:
        return PageBreak(name, number)
    for word in MARK_FIELDS:
        start = REVERSE_SOLIDUS + word + MARK_OPEN
        if line.startswith(start) and line.endswith(MARK_CLOSE):
            return read_mark_body(word, line[len(start) : -1], name, number, paper, errors)
    raise SourceError(name, number, MARK_ERROR)


def read_mark_body(word: str, body: str, name: Path, number: int, paper: Path, errors: str) -> Block:
    needed = MARK_FIELDS[word]
    parts = [part.strip() for part in body.split(MARK_SEPARATOR, needed - 1)]
    if len(parts) != needed or not parts[0] or not parts[-1]:
        raise SourceError(name, number, BAD_MARK_ERROR.format(word=word, needs=MARK_NEEDS[word]))
    if CITATION_START in parts[-1]:
        raise SourceError(name, number, CAPTION_CITATION_ERROR)
    file_name, *rest = parts
    if word == FIGURE_MARK:
        return Figure(picture_file(paper, file_name, name, number), rest[0])
    path = paper_file(paper, file_name, name, number)
    if word == TABLE_MARK:
        header, rows = read_table(path, name, number, errors)
        return Table(path, rest[0], header, rows)
    return Listing(path, rest[0], rest[1], function_lines(path, rest[0], name, number, errors))


def paper_file(paper: Path, file_name: str, name: Path, number: int) -> Path:
    try:
        target = (paper / file_name).resolve()
        inside = target.is_relative_to(paper.resolve())
        found = inside and target.is_file()
    except OSError as error:
        raise SourceError(name, number, READ_ERROR.format(path=target, cause=error.strerror or error)) from error
    if not inside:
        raise SourceError(name, number, OUTSIDE_PAPER_ERROR.format(path=target))
    if not found:
        raise SourceError(name, number, MISSING_FILE_ERROR.format(path=target))
    return target


def picture_file(paper: Path, file_name: str, name: Path, number: int) -> Path:
    target = paper_file(paper, file_name, name, number)
    try:
        with target.open("rb") as stream:
            Image.from_file(stream)
    except UNREADABLE_PICTURES as error:
        raise SourceError(name, number, UNREADABLE_PICTURE_ERROR.format(path=target)) from error
    except OSError as error:
        raise SourceError(name, number, READ_ERROR.format(path=target, cause=error.strerror or error)) from error
    return target


def read_table(path: Path, name: Path, number: int, errors: str) -> tuple[tuple[str, ...], Rows]:
    delimiter = TABLE_DELIMITERS.get(path.suffix.lower())
    if delimiter is None:
        raise SourceError(name, number, BAD_TABLE_TYPE_ERROR.format(path=path))
    text = read_named_source(path, name, number, errors)
    try:
        reader = csv.reader(StringIO(text, newline=""), delimiter=delimiter)
        rows = [(reader.line_num, row) for row in reader if row]
    except csv.Error as error:
        raise SourceError(name, number, BAD_TABLE_ERROR.format(path=path, cause=error)) from error
    if not rows:
        raise SourceError(name, number, NO_HEADER_ERROR.format(path=path))
    header = tuple(rows[0][1])
    for line, row in rows[1:]:
        if len(row) != len(header):
            raise SourceError(
                name,
                number,
                BAD_ROW_ERROR.format(path=path, line=line, cells=len(row), header=len(header)),
            )
    return header, tuple(tuple(row) for _, row in rows[1:])


def function_lines(path: Path, function: str, name: Path, number: int, errors: str) -> tuple[str, ...]:
    text = read_named_source(path, name, number, errors)
    lines = text.split(LINE_BREAK)
    if lines and not lines[-1]:
        lines.pop()
    if not function:
        return tuple(lines)
    try:
        tree = ast.parse(text)
    except SyntaxError as error:
        line = error.lineno or 1
        raise SourceError(name, number, SOURCE_SYNTAX_ERROR.format(path=path, line=line)) from error
    found = [node for simple, qualified, node in definitions(tree.body) if function in (simple, qualified)]
    if not found:
        raise SourceError(name, number, UNKNOWN_FUNCTION_ERROR.format(path=path, name=function))
    if len(found) > 1:
        raise SourceError(name, number, AMBIGUOUS_FUNCTION_ERROR.format(path=path, count=len(found), name=function))
    node = found[0]
    start = min([node.lineno, *(decorator.lineno for decorator in node.decorator_list)])
    return tuple(lines[start - 1 : node.end_lineno])


def definitions(body: Sequence[ast.stmt]) -> Iterator[tuple[str, str, ast.stmt]]:
    pending: list[tuple[str, ast.stmt]] = [("", node) for node in reversed(body)]
    while pending:
        prefix, node = pending.pop()
        if not isinstance(node, DEFINITIONS):
            continue
        name = prefix + node.name
        yield node.name, name, node
        pending.extend((name + QUALIFIED_SEPARATOR, child) for child in reversed(node.body))


def number_citations(blocks: Sequence[Block], references: Mapping[str, str], name: Path) -> dict[str, int]:
    numbers: dict[str, int] = {}
    for block in blocks:
        if not isinstance(block, Paragraph):
            continue
        for item in block.items:
            if not isinstance(item, Citation):
                continue
            for key in item.keys:
                if key not in references:
                    raise SourceError(item.name, item.line, UNKNOWN_KEY_ERROR.format(key=key))
                if key not in numbers:
                    numbers[key] = len(numbers) + 1
    uncited = [key for key in references if key not in numbers]
    if uncited:
        raise SourceError(name, NO_LINE, LIST_SEPARATOR.join(UNCITED_ERROR.format(key=key) for key in uncited))
    return numbers


def resolve_citations(blocks: Sequence[Block], numbers: Mapping[str, int]) -> list[Block]:
    return [
        Paragraph(tuple(numbered(item, numbers) for item in block.items)) if isinstance(block, Paragraph) else block
        for block in blocks
    ]


def numbered(item: Run | Citation, numbers: Mapping[str, int]) -> Run:
    if isinstance(item, Run):
        return item
    listed = LIST_SEPARATOR.join(str(value) for value in sorted({numbers[key] for key in item.keys}))
    return Run(CITATION_NUMBERS.format(numbers=listed))


def read_heading(line: str, name: Path, number: int) -> Heading:
    for mark in HEADING_MARKS:
        if line.startswith(mark):
            return Heading(mark.count(HEADING_START), line.removeprefix(mark).strip())
    raise SourceError(name, number, HEADING_MARK_ERROR)


def read_paragraph(lines: Sequence[tuple[int, str]], name: Path) -> Paragraph:
    italic = False
    bold = False
    quote_line = 0
    bold_line = 0
    text: list[str] = []
    items: list[Run | Citation] = []

    def close() -> None:
        if text:
            items.append(Run("".join(text), italic=italic, bold=bold))
            text.clear()

    for position, (number, line) in enumerate(lines):
        if position:
            text.append(PARAGRAPH_JOIN)
        index = 0
        while index < len(line):
            if line.startswith(BOLD_MARK, index):
                close()
                if not bold:
                    bold_line = number
                bold = not bold
                index += len(BOLD_MARK)
            elif line[index] == QUOTE_MARK:
                if italic:
                    text.append(QUOTE_MARK)
                    close()
                    italic = False
                else:
                    close()
                    italic = True
                    text.append(QUOTE_MARK)
                    quote_line = number
                index += 1
            elif line.startswith(CITATION_START, index):
                match = CITATION.match(line, index)
                if match is None:
                    raise SourceError(name, number, CITATION_ERROR.format(text=bad_citation(line, index)))
                close()
                items.append(Citation(tuple(match.group(1).split(CITATION_KEY_SEPARATOR)), name, number))
                index = match.end()
            else:
                text.append(line[index])
                index += 1
    if italic:
        raise SourceError(name, quote_line, UNPAIRED_QUOTE_ERROR)
    if bold:
        raise SourceError(name, bold_line, UNPAIRED_BOLD_ERROR)
    close()
    return Paragraph(tuple(items))


def bad_citation(line: str, start: int) -> str:
    end = line.find(CITATION_END, start)
    return line[start : end + 1] if end >= 0 else line[start:]
