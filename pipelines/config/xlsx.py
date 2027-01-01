from openpyxl.styles import Font, PatternFill

from pipelines.config import NAME
from pipelines.config.docx import OUTPUT_ARGUMENT

COMMAND = "xlsx"
TABLES_ARGUMENT = "--tables"
TABLES_HELP = "csv or tsv files, each file becomes 1 sheet"
OUT_HELP = "file that receives the workbook, the default is tables.xlsx beside the first table"
USAGE = f"python -m {NAME} {COMMAND} {TABLES_ARGUMENT} <file> [...] [{OUTPUT_ARGUMENT} <file>]"
STEP_READ = "read"
STEP_XLSX = "xlsx"

OUTPUT_NAME = "tables.xlsx"
READ_WORKERS = 8
HEADER_ROW = 1
FROZEN_HEADER = "A2"
HEADER_FONT = Font(bold=True)
HEADER_FILL_COLOR = "DDEBF7"
HEADER_FILL = PatternFill("solid", fgColor=HEADER_FILL_COLOR)
WIDTH_CAP = 60
WIDTH_PADDING = 2
CELL_LIMIT = 32767
NUMBER_PATTERN = r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
NUMBER_DIGITS = 15
SHEET_NAME_LIMIT = 31
FIRST_SHEET_NUMBER = 2
SHEET_NUMBER_SEPARATOR = "-"
FORBIDDEN_SHEET_CHARACTERS = "\\*?:/[]'"
SHEET_REPLACEMENT = "_"
EMPTY_SHEET_NAME = "sheet"

LONG_CELL_ERROR = "{path}: row {row} column {column} holds {length} characters, a cell holds {limit} at most"
