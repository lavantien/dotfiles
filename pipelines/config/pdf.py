import re

from pipelines.config import NAME

ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")
ARGUMENTS = "arguments"
BODY_SIZE_PT = 11
CELL_NAME = "cell-{index}"
CELLS = "cells"
CELL_SPACE_PT = 0
CELL_TYPE = "cell_type"
CLOSING = re.compile(r" {0,3}(`{3,}|~{3,})[ \t]*")
CODE = "code"
CODE_FONT = "DejaVu Sans Mono"
CODE_SIZE_PT = 8
COMMAND = "pdf"
COMPILE = "compile"
DATA = "data"
DEFAULT_LANGUAGE = "python"
DISPLAY_DATA = "display_data"
DOCX_OPTION = "--docx"
DOCX_TARGET = "docx"
EDGE_MARGIN_MM = 5
ENAME = "ename"
ERROR = "error"
ESCAPES = {"\\": "\\\\", '"': '\\"', "\n": "\\n", "\r": "\\r", "\t": "\\t"}
EVALUE = "evalue"
EXECUTE_RESULT = "execute_result"
EXPORT = "export"
FENCE = re.compile(r" {0,3}(`{3,}|~{3,})(.*)")
FILES = "files"
FROM_ARGUMENT = "-f"
GAP_EM = 0.6
HANDOUT = "handout"
HAS_TYPE = "has type"
HEADING = re.compile(r" {0,3}#[ \t]+(.*\S)")
HEADER_STYLE = "Heading 1"
HOLDS = "holds"
KERNELSPEC = "kernelspec"
LANGUAGE = "language"
LANGUAGE_TAG = re.compile(r"[A-Za-z0-9+#-]+")
LEADING_EM = 0.65
LEFT_OUT = "left out"
LINE_BREAK = "\n"
MARGIN_X_CM = 2
MARGIN_Y_CM = 2.2
MARKDOWN = "markdown"
MARKDOWN_FORMAT = "markdown+smart"
MARKDOWN_OPTION = "--markdown"
MARKDOWN_READER = "markdown"
METADATA = "metadata"
MISSING_DOCX = "missing docx {path}"
MISSING_MARKDOWN = "missing markdown {path}"
MISSING_NOTEBOOK = "missing notebook {path}"
MISSING_TOOL_CAUSE = "{tool} was not found on PATH"
MM_PER_INCH = 25.4
MONO_CHAR_EM = 1233 / 2048
NO_CELLS = "the notebook holds no list of cells"
NO_CELL = "cell {index} is not an object"
NO_DATA = "no data"
NO_OUTPUTS = "cell {index} holds no list of outputs"
NO_PDF = "Word wrote no pdf at {path}"
NO_PICTURE = "{place} holds no png picture"
NO_TARGET = "pandoc wrote no {name} at {path}"
NO_TYPE = "cell {index} has no type"
NO_TYPST = "pandoc wrote no typst for {name}"
NO_TYPST_PDF = "typst wrote no pdf at {path}"
NOT_OBJECT = "is not an object"
NOTE = "note"
NOTEBOOK = "notebook"
NOTEBOOK_OPTION = "--notebook"
OUT_OPTION = "--out"
OUTPUT_ARGUMENT = "-o"
OUTPUT_SIZE_PT = 7
OUTPUT_TYPE = "output_type"
OUTPUTS = "outputs"
PANDOC = "pandoc"
PAGE_HEIGHT_MM = 297
PAGE_WIDTH_MM = 210
PARAGRAPH_AFTER_PT = 4
PARAGRAPH_BEFORE_PT = 0
PICTURE_BLOCK = (
    '#block(breakable: false)[#context layout(size => image("{name}", width: fitted("{name}", size.width)))]'
)
PICTURE_KIND = "picture"
PICTURE_MIME = "image/png"
PICTURE_NAME = "cell-{index}-{number}.png"
PLACE = "cell {index} output {number}"
PLAIN_MIME = "text/plain"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
POINTS_PER_INCH = 72
PRINT_DEFAULT_DATA = "--print-default-data-file"
RAW_BLOCK = "#{{show raw: set text(size: {size}pt, font: {font}); raw({text}, block: true{lang})}}"
REFERENCE = "reference"
REFERENCE_ARGUMENT = "--reference-doc="
REFERENCE_DATA = "reference.docx"
REFERENCE_TARGET = "reference docx"
SCRIPT_NO_SAVE_ARGUMENT = "-NoSave"
SHIFT_HEADINGS = "--shift-heading-level-by=1"
SIDE_MARGIN_MM = 20
SINGLE_SPACING = 1.0
SKIPPED_KIND = "skipped"
SOURCE = "source"
SPACED_STYLES = ("Normal", "Body Text", "First Paragraph", "Compact")
STEP = "step"
STREAM = "stream"
SUBCOMMAND = "command"
TABLES = "tables"
TAB_SIZE = 4
TEXT = "text"
TEXT_FONT = "New Computer Modern"
TEXT_KIND = "text"
TEXT_SIZE_PT = 10.5
TITLE_BLOCK = '#align(center)[#text(size: {size}pt, weight: "bold")[{title}]]'
TITLE_NAME = "title"
TITLE_OPTION = "--title"
TITLE_SIZE_PT = 16
TO_ARGUMENT = "-t"
TOOL_TIMEOUT_SECONDS = 120
TYPST = "typst"
TYPST_FORMAT = "typst"
TYPST_SOURCE = "notebook.typ"
USAGE_PREFIX_WIDTH = len("usage: ")
WORD = "word"
WORK_PREFIX = "pipelines-pdf-"
WRITTEN_AGAIN = "pdf={pdf} written again by {markdown}"

GAP = f"\n\n#v({GAP_EM}em)\n\n"
FITTED = (
    "#let fitted(name, width) = {\n"
    "  let natural = measure(image(name)).width\n"
    "  if natural < width { natural } else { width }\n"
    "}\n"
)
SETUP = (
    f'#set text(font: "{TEXT_FONT}", size: {TEXT_SIZE_PT}pt, hyphenate: false)\n'
    f"#set page(margin: (x: {MARGIN_X_CM}cm, y: {MARGIN_Y_CM}cm))\n"
    f"#set par(justify: true, leading: {LEADING_EM}em)\n"
    "#set heading(numbering: none)\n"
    f"{FITTED}"
)
TEXT_WIDTH_PT = (PAGE_WIDTH_MM - 2 * MARGIN_X_CM * 10) / MM_PER_INCH * POINTS_PER_INCH
CODE_COLUMNS = int(TEXT_WIDTH_PT / (CODE_SIZE_PT * MONO_CHAR_EM))
OUTPUT_COLUMNS = int(TEXT_WIDTH_PT / (OUTPUT_SIZE_PT * MONO_CHAR_EM))
EXPORT_LINE = f"{EXPORT} {DOCX_OPTION} <docx> {OUT_OPTION} <pdf>"
HANDOUT_LINE = f"{HANDOUT} {MARKDOWN_OPTION} <markdown> [<markdown> ...] [{OUT_OPTION} <folder>]"
NOTEBOOK_LINE = f"{NOTEBOOK} {NOTEBOOK_OPTION} <ipynb> {OUT_OPTION} <pdf> [{TITLE_OPTION} <text>]"
PROGRAM = f"python -m {NAME} {COMMAND}"
EXPORT_USAGE = f"{PROGRAM} {EXPORT_LINE}"
HANDOUT_USAGE = f"{PROGRAM} {HANDOUT_LINE}"
NOTEBOOK_USAGE = f"{PROGRAM} {NOTEBOOK_LINE}"
USAGE = "\n".join((EXPORT_USAGE, *(f"{' ' * USAGE_PREFIX_WIDTH}{line}" for line in (HANDOUT_USAGE, NOTEBOOK_USAGE))))
