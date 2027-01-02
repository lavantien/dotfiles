import re

from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Emu, Pt, RGBColor

from pipelines.config import CORE_PART, DECODE_STRICT, LIST_SEPARATOR, NAME, NO_LINE, NOT_GIVEN, OK, OUTPUT_ARGUMENT

__all__ = ["CORE_PART", "DECODE_STRICT", "LIST_SEPARATOR", "NO_LINE", "NOT_GIVEN", "OK", "OUTPUT_ARGUMENT"]

COMMAND = "docx"
LANGUAGE = "vi-VN"
PAPER_ARGUMENT = "--paper"
NO_WORD_ARGUMENT = "--no-word"
PAGES_DIR_ARGUMENT = "--pages-dir"
LANGUAGE_ARGUMENT = "--language"
PAPER_HELP = "folder that holds cover.md, references.md and the section files"
OUT_HELP = "file that receives the docx, the default is the paper folder and its name with the docx suffix"
NO_WORD_HELP = "write the docx and stop before the Word step"
PAGES_DIR_HELP = "folder that receives 1 png per page from the Word step"
LANGUAGE_HELP = f"proofing language of the document as a language tag such as en-US, the default is {LANGUAGE}"
USAGE = (
    f"python -m {NAME} {COMMAND} {PAPER_ARGUMENT} <folder> "
    f"[{OUTPUT_ARGUMENT} <file>] [{NO_WORD_ARGUMENT}] [{PAGES_DIR_ARGUMENT} <folder>] "
    f"[{LANGUAGE_ARGUMENT} <code>]"
)
STORE_TRUE = "store_true"
STEP_LOAD = "load"
STEP_DOCX = "docx"
STEP_WORD = "word"
STEP_PROPERTIES = "properties"
WORD_STEP = "word_step"

COVER_FILE = "cover.md"
REFERENCES_FILE = "references.md"
SECTIONS_DIR = "sections"
SOURCE_SUFFIX = ".md"
DOCX_SUFFIX = ".docx"
PDF_SUFFIX = ".pdf"
DECODE_REPLACE = "replace"
LOGO_KEY = "logo"
TITLE_KEY = "title"
TABLE_DELIMITERS = {".csv": ",", ".tsv": "\t"}

LINE_BREAK = "\n"
PARAGRAPH_JOIN = " "
FORMAT_MARK_CATEGORY = "Cf"
XML_INVALID_CODES = (*range(0x09), 0x0B, 0x0C, *range(0x0E, 0x20), 0xFFFE, 0xFFFF)
XML_INVALID_CHARACTERS = frozenset(chr(code) for code in XML_INVALID_CODES)
HEADING_START = "#"
HEADING_MARKS = ("### ", "## ", "# ")
NEW_PAGE_WORD = "newpage"
REVERSE_SOLIDUS = "\\"
FULLWIDTH_REVERSE_SOLIDUS = "\N{FULLWIDTH REVERSE SOLIDUS}"
MARK_STARTS = (REVERSE_SOLIDUS, FULLWIDTH_REVERSE_SOLIDUS)
NEW_PAGE_MARK = REVERSE_SOLIDUS + NEW_PAGE_WORD
MARK_OPEN = "{"
MARK_CLOSE = "}"
MARK_SEPARATOR = "|"
FIGURE_MARK = "figure"
TABLE_MARK = "table"
CODE_MARK = "code"
MARK_FIELDS = {FIGURE_MARK: 2, TABLE_MARK: 2, CODE_MARK: 3}
MARK_NEEDS = {
    FIGURE_MARK: "a file and a caption",
    TABLE_MARK: "a file and a caption",
    CODE_MARK: "a file, a function name that may be empty and a caption",
}
QUOTE_MARK = '"'
BOLD_MARK = "**"
CITATION_PATTERN = r"\[@([a-z0-9-]+(?:,@[a-z0-9-]+)*)\]"
CITATION_START = "[@"
CITATION_END = "]"
CITATION_KEY_SEPARATOR = ",@"
CITATION_NUMBERS = "[{numbers}]"
REFERENCE_KEY_PATTERN = r"[a-z0-9-]+"
REFERENCE_BULLET = "- "
COVER_SEPARATOR = ": "
KEY_END = ":"
QUALIFIED_SEPARATOR = "."
TAB_WIDTH = 4

BAD_ENCODING_ERROR = "{path} is not UTF-8 at byte {position}"
BAD_MARK_ERROR = "the {word} mark needs {needs}"
BAD_REFERENCE_ERROR = "bad reference key {key}"
BAD_ROW_ERROR = "{path}:{line}: a row holds {cells} cells, the header holds {header}"
BAD_TABLE_ERROR = "{path}: {cause}"
BAD_TABLE_TYPE_ERROR = "{path} is not a csv or a tsv file"
BLANK_KEY_ERROR = "a cover line has no key"
CAPTION_CITATION_ERROR = "a caption holds no citation"
CITATION_ERROR = "citation {text} does not match [@key] or [@key,@key]"
CONTROL_ERROR = "a control character that an Office file cannot hold"
DUPLICATE_REFERENCE_ERROR = "duplicate reference key {key}"
HEADING_MARK_ERROR = "a heading has 1 to 3 marks and a space after them"
LINE_ERROR = "a line has no {separator}"
MARK_ERROR = (
    "a line that looks like a mark must be exactly \\newpage, \\figure{{file|caption}}, "
    "\\table{{file|caption}} or \\code{{file|function|caption}}"
)
MISSING_FILE_ERROR = "{path} is missing or is not a file"
MISSING_PAPER_ERROR = "{path} is missing or is not a folder"
NEW_PAGE_ERROR = "a newpage line must stand before a heading"
NO_HEADER_ERROR = "{path} holds no header line"
NO_SECTION_ERROR = "{path} holds no section file"
OUTSIDE_PAPER_ERROR = "{path} is outside the paper folder"
READ_ERROR = "{path} cannot be read: {cause}"
REFERENCE_CITATION_ERROR = "a reference entry holds no citation"
SOURCE_SYNTAX_ERROR = "{path}:{line}: the file does not parse as Python"
UNCITED_ERROR = "uncited reference {key}"
UNKNOWN_FUNCTION_ERROR = "{path} holds no definition named {name}"
AMBIGUOUS_FUNCTION_ERROR = "{path} holds {count} definitions named {name}"
UNKNOWN_KEY_ERROR = "unknown reference key {key}"
UNPAIRED_BOLD_ERROR = "unpaired bold"
UNPAIRED_QUOTE_ERROR = "unpaired quote"
UNREADABLE_PICTURE_ERROR = "{path} is not a picture that Word reads"

FONT = "Times New Roman"
FONT_SIZE = Pt(13)
FONT_COLOR = RGBColor(0, 0, 0)
LINE_SPACING = 1.3
NORMAL_SPACE = Pt(0)
HEADING_SPACE_BEFORE = Pt(6)
HEADING_SPACE_AFTER = Pt(6)
PAGE_WIDTH = Cm(21)
PAGE_HEIGHT = Cm(29.7)
MARGIN_TOP = MARGIN_BOTTOM = MARGIN_RIGHT = Cm(2)
MARGIN_LEFT = Cm(3)
HEADER_DISTANCE = FOOTER_DISTANCE = Cm(1)
FIRST_LINE_INDENT = Cm(1.27)
NORMAL_STYLE = "Normal"
BODY_STYLE = "Paper Body"
BODY_STYLE_TYPE = WD_STYLE_TYPE.PARAGRAPH
CENTER_ALIGNMENT = WD_ALIGN_PARAGRAPH.CENTER
LEFT_ALIGNMENT = WD_ALIGN_PARAGRAPH.LEFT
BODY_ALIGNMENT = WD_ALIGN_PARAGRAPH.JUSTIFY
REFERENCE_ALIGNMENT = BODY_ALIGNMENT
HEADING_STYLES = {1: "Heading 1", 2: "Heading 2", 3: "Heading 3"}
HEADING_BOLD = {1: True, 2: True, 3: False}
HEADING_ITALIC = {1: False, 2: False, 3: True}
HEADING_ALIGNMENT = {1: CENTER_ALIGNMENT, 2: LEFT_ALIGNMENT, 3: LEFT_ALIGNMENT}
CHAPTER_LEVEL = 1

COVER_SIZE = Pt(14)
TITLE_SIZE = Pt(16)
LOGO_WIDTH = Emu(1095375)
TOC_TITLE = "Table of contents"
TOC_TITLE_ALIGNMENT = CENTER_ALIGNMENT
TOC_FIELD = 'TOC \\o "1-3" \\z \\u'
TOC_PLACEHOLDER = "The table of contents is not updated yet"
REFERENCES_HEADING = "References"
REFERENCES_LEVEL = 1
REFERENCE_ENTRY = "[{number}] {entry}"
PAGE_FIELD = "PAGE"
PAGE_PLACEHOLDER = "1"
PAGE_START = "1"
PAGE_ALIGNMENT = CENTER_ALIGNMENT

TABLE_SIZE = Pt(11)
CAPTION_SIZE = Pt(12)
CODE_SIZE = Pt(10)
CODE_FONT = "Consolas"
FIGURE_WIDTH = Cm(15)
FIGURE_WORD = "Figure"
TABLE_WORD = "Table"
CODE_WORD = "Listing"
CAPTION_FORMAT = "{word} {number}. {caption}"
FIGURE_CAPTION_STYLE = "Figure Caption"
TABLE_CAPTION_STYLE = "Table Caption"
TABLE_CELL_STYLE = "Table Cell"
CODE_STYLE = "Code"
TABLE_STYLE = "Table Grid"
CAPTION_SPACE = Pt(6)
BLOCK_SPACE = Pt(6)
CODE_LINE_SPACING = 1.0
CONTINUATION_INDENT = Cm(2.72)
WHOLE_LISTING_LINES = 15
HEAD_LINES = 2
TAIL_LINES = 3
HEADER_ROW = 0

WORD_PREFIX = "w:"
RUN_PROPERTIES_PATH = "./w:rPr"
FONT_NAMES_PATH = "./w:rPr/w:rFonts"
LANGUAGE_TAG = "w:lang"
VALUE_ATTRIBUTE = "w:val"
THEME_FONT_ATTRIBUTES = ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme")
FIELD_CHAR_TAG = "w:fldChar"
FIELD_TYPE_ATTRIBUTE = "w:fldCharType"
FIELD_BEGIN = "begin"
FIELD_SEPARATE = "separate"
FIELD_END = "end"
INSTRUCTION_TAG = "w:instrText"
FIELD_CODE = " {instruction} "
SPACE_ATTRIBUTE = "xml:space"
SPACE_PRESERVE = "preserve"
TEXT_TAG = "w:t"
PAGE_NUMBER_TAG = "w:pgNumType"
PAGE_START_ATTRIBUTE = "w:start"
COLUMNS_PATH = "./w:cols"
ROW_CANT_SPLIT_TAG = "w:cantSplit"
ROW_HEADER_TAG = "w:tblHeader"
BLANK_PROPERTIES = ("author", "last_modified_by", "title", "subject", "comments", "keywords", "category")
BLANK_TAGS = (
    "dc:creator",
    "cp:lastModifiedBy",
    "dc:title",
    "dc:subject",
    "dc:description",
    "cp:keywords",
    "cp:category",
)

PWSH = "pwsh"
NO_PROFILE_ARGUMENT = "-NoProfile"
FILE_ARGUMENT = "-File"
WORD_SCRIPT = "word.ps1"
DOCX_ARGUMENT = "-Docx"
PDF_ARGUMENT = "-Pdf"
SCRIPT_PAGES_DIR_ARGUMENT = "-PagesDir"
WORD_TIMEOUT_SECONDS = 600
KILL_WAIT_SECONDS = 10
WORD_PROG_ID = "Word.Application"
WORD_PROCESS = "WINWORD.EXE"
WORD_PID_KEY = "word_pid="
MISSING_PWSH_CAUSE = f"{PWSH} was not found on PATH"
MISSING_WORD_CAUSE = f"{WORD_PROG_ID} is not registered, Word is not installed"
WORD_TIMEOUT_ERROR = "the Word step timed out after {timeout:g} seconds"
STOPPED_PIDS = "stopped pids=[{pids}]"
ALIVE_PIDS = "alive pids=[{pids}]"
PID_SEPARATOR = ", "
WORD_PID_PATTERN = re.escape(WORD_PID_KEY) + r"(\d+)"
WORD_TRACE_PREFIX = "word: "
