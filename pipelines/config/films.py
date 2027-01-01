from datetime import date
from enum import StrEnum
from http.client import HTTPException
from pathlib import Path
from tempfile import gettempdir

from pipelines.config import CACHE_NAME

PREFIX = "[films]"
STEP = "step"
COMMAND = "python -m pipelines"
NAME_CATALOG = "films.catalog"
NAME_FACTS = "films.facts"
NAME_IMDB = "films.imdb"
NAME_RT = "films.rt"
NAME_COLLECT = "films.collect"
STEP_CATALOG = "catalog"
STEP_ENTITIES = "entities"
STEP_LABELS = "labels"
STEP_WRITE = "write"
STEP_CACHE = "cache"
STEP_DATASET = "dataset"
STEP_PAGES = "pages"
STEP_FACTS = "facts"
STEP_IMDB = "imdb"
STEP_RT = "rt"
STEP_GAPS = "gaps"
STEP_RETRY = "retry"
STEP_GROUP = "group"
STEP_CANDIDATE = "candidate"
STEP_CLASSES = "classes"

OPTION_CATALOG = "--catalog"
OPTION_FACTS = "--facts"
OPTION_OUT = "--out"
OPTION_CACHE = "--cache"
OPTION_RATINGS = "--ratings"
OPTION_WORKERS = "--workers"
HELP_CATALOG = "folder that holds the catalog tsv files"
HELP_FACTS = "file that holds the facts tsv"
HELP_OUT = "file that receives the tsv"
HELP_CACHE = "folder that holds the cached downloads"
HELP_RATINGS = "file that holds the tsv of the imdb step"
HELP_WORKERS = "number of pages requested at the same time"
USAGE_CATALOG = f"{COMMAND} {NAME_CATALOG} [{OPTION_CATALOG} <folder>]"
USAGE_FACTS = f"{COMMAND} {NAME_FACTS} [{OPTION_CATALOG} <folder>] [{OPTION_OUT} <file>]"
USAGE_IMDB = f"{COMMAND} {NAME_IMDB} [{OPTION_FACTS} <file>] [{OPTION_OUT} <file>] [{OPTION_CACHE} <folder>]"
USAGE_RT = (
    f"{COMMAND} {NAME_RT} [{OPTION_RATINGS} <file>] [{OPTION_OUT} <file>] [{OPTION_CACHE} <folder>]"
    f" [{OPTION_WORKERS} <n>]"
)
USAGE_COLLECT = f"{COMMAND} {NAME_COLLECT} [{OPTION_CATALOG} <folder>] [{OPTION_OUT} <file>] [{OPTION_CACHE} <folder>]"

PACKAGE_PARENT = Path(__file__).resolve().parents[2]
DATA_FOLDER = PACKAGE_PARENT / "data" / "films"
DEFAULT_CATALOG = DATA_FOLDER / "catalog"
DEFAULT_FACTS_OUT = DATA_FOLDER / "facts.tsv"
DEFAULT_IMDB_OUT = DATA_FOLDER / "imdb.tsv"
DEFAULT_RT_OUT = DATA_FOLDER / "rt.tsv"
DEFAULT_OUTPUT = DATA_FOLDER / "ratings.tsv"
CACHE_FOLDER_NAME = "films"
DEFAULT_CACHE = Path(gettempdir()).resolve() / CACHE_NAME / CACHE_FOLDER_NAME

ASCII = "ascii"
TAB = "\t"
NEWLINE = "\n"
CARRIAGE_RETURN = "\r"
SPACE = " "
COMMA = ","
COMMA_SPACE = ", "
OR = " or "
PIPE = "|"
TSV_SUFFIX = ".tsv"

USER_AGENT_HEADER = "User-Agent"
USER_AGENT = "Mozilla/5.0 (compatible; python-urllib)"
REQUEST_TIMEOUT_SECONDS = 30
FETCH_ATTEMPTS = 6
FETCH_RETRY_STATUS = (429, 503)
HEADER_RETRY_AFTER = "Retry-After"
RETRY_WAIT_SECONDS = 1
RETRY_WAIT_MAX_SECONDS = 60
RT_WORKERS = 4
WORKERS_MIN = 1
CACHE_LIFETIME_HOURS = 12
SECONDS_PER_HOUR = 60 * 60
CACHE_LIFETIME_SECONDS = CACHE_LIFETIME_HOURS * SECONDS_PER_HOUR
TEMP_PREFIX = "pipelines-"
REPLACE = "replace"
FETCH_ERRORS = (OSError, ValueError, HTTPException)

WINDOW_START = date(2025, 1, 1)
WINDOW_END = date(2026, 12, 31)
YEAR_ONLY_YEARS = tuple(range(WINDOW_START.year, WINDOW_END.year + 1))
YEARS_TEXT = OR.join(str(year) for year in YEAR_ONLY_YEARS)
WINDOW_TEXT = f"{WINDOW_START.isoformat()} to {WINDOW_END.isoformat()}"
RELEASED_PATTERN = r"([0-9]{4})(?:-([0-9]{2})(?:-([0-9]{2}))?)?"
SEASON_PATTERN = r"[1-9][0-9]*(,[1-9][0-9]*)*"
IMDB_ID_PATTERN = r"tt[0-9]{7,}"
RT_ID_PATTERN = r"[a-z0-9_]+"
RT_SEASON_PATTERN = r"s[0-9]{2}"
RT_SEASON_PREFIX = "s"
SOURCE_SCHEMES = ("http://", "https://")


class Group(StrEnum):
    FILM = "film"
    ANIMATED_FILM = "animated_film"
    ANIME_FILM = "anime_film"
    SERIES = "series"
    ANIMATED_SERIES = "animated_series"


SERIES_GROUPS = (Group.SERIES, Group.ANIMATED_SERIES)


class Status(StrEnum):
    OK = "ok"
    OUT = "out"


class Gap(StrEnum):
    WIKI = "wiki"
    QID = "qid"
    IMDB_ID = "imdb_id"
    RT_ID = "rt_id"
    IMDB_RATING = "imdb_rating"
    RT_PAGE = "rt_page"
    RT_CRITICS = "rt_critics"
    RT_AUDIENCE = "rt_audience"


GAP_CODES = tuple(Gap)

COLUMN_TITLE = "title"
COLUMN_SEASON = "season"
COLUMN_GROUP = "group"
COLUMN_RELEASED = "released"
COLUMN_OUTLET = "outlet"
COLUMN_TAG = "tag"
COLUMN_WIKI = "wiki"
COLUMN_IMDB = "imdb"
COLUMN_RT = "rt"
COLUMN_SOURCE = "source"
COLUMN_STATUS = "status"
COLUMN_NOTE = "note"
COLUMN_QID = "qid"
COLUMN_WIKI_MATCH = "wiki_match"
COLUMN_WIKI_DATES = "wiki_dates"
COLUMN_COUNTRIES = "countries"
COLUMN_LANGUAGES = "languages"
COLUMN_MINUTES = "minutes"
COLUMN_COST = "cost"
COLUMN_COMPANIES = "companies"
COLUMN_IMDB_RATING = "imdb_rating"
COLUMN_IMDB_VOTES = "imdb_votes"
COLUMN_RT_CRITICS = "rt_critics"
COLUMN_RT_AUDIENCE = "rt_audience"
COLUMN_RT_SEASONS = "rt_seasons"
COLUMN_GAPS = "gaps"

CATALOG_HEADER = (
    COLUMN_TITLE,
    COLUMN_SEASON,
    COLUMN_GROUP,
    COLUMN_RELEASED,
    COLUMN_OUTLET,
    COLUMN_TAG,
    COLUMN_WIKI,
    COLUMN_IMDB,
    COLUMN_RT,
    COLUMN_SOURCE,
    COLUMN_STATUS,
    COLUMN_NOTE,
)
FACTS_EXTRA = (
    COLUMN_QID,
    COLUMN_WIKI_MATCH,
    COLUMN_WIKI_DATES,
    COLUMN_COUNTRIES,
    COLUMN_LANGUAGES,
    COLUMN_MINUTES,
    COLUMN_COST,
    COLUMN_COMPANIES,
)
FACTS_HEADER = CATALOG_HEADER + FACTS_EXTRA
IMDB_EXTRA = (COLUMN_IMDB_RATING, COLUMN_IMDB_VOTES)
IMDB_HEADER = FACTS_HEADER + IMDB_EXTRA
RT_EXTRA = (COLUMN_RT_CRITICS, COLUMN_RT_AUDIENCE, COLUMN_RT_SEASONS)
RATINGS_HEADER = IMDB_HEADER + RT_EXTRA
OUTPUT_HEADER = RATINGS_HEADER + (COLUMN_GAPS,)
GAP_COLUMNS = (
    (Gap.WIKI, COLUMN_WIKI),
    (Gap.QID, COLUMN_QID),
    (Gap.IMDB_ID, COLUMN_IMDB),
    (Gap.RT_ID, COLUMN_RT),
    (Gap.IMDB_RATING, COLUMN_IMDB_RATING),
    (Gap.RT_PAGE, None),
    (Gap.RT_CRITICS, COLUMN_RT_CRITICS),
    (Gap.RT_AUDIENCE, COLUMN_RT_AUDIENCE),
)

WIKIDATA_API = "https://www.wikidata.org/w/api.php"
WIKIDATA_SITE = "enwiki"
WIKIDATA_LANGUAGE = "en"
WIKIDATA_VALUES_PER_REQUEST = 50
WIKIDATA_ENTITY_QUERY = {
    "action": "wbgetentities",
    "sites": WIKIDATA_SITE,
    "props": "claims|labels|sitelinks",
    "sitefilter": WIKIDATA_SITE,
    "languages": WIKIDATA_LANGUAGE,
    "format": "json",
    "redirects": "yes",
}
WIKIDATA_LABEL_QUERY = {
    "action": "wbgetentities",
    "props": "labels",
    "languages": WIKIDATA_LANGUAGE,
    "format": "json",
}
WIKIDATA_CLAIM_QUERY = {
    "action": "wbgetentities",
    "props": "claims",
    "format": "json",
}
PROP_INSTANCE = "P31"
PROP_SUBCLASS = "P279"
PROP_IMDB = "P345"
PROP_RT = "P1258"
PROP_RELEASE = "P577"
PROP_COUNTRY = "P495"
PROP_LANGUAGE = "P407"
PROP_MINUTES = "P2047"
PROP_COST = "P2130"
PROP_COMPANY = "P272"
PROP_DISTRIBUTOR = "P750"
COMPANY_PROPS = (PROP_COMPANY, PROP_DISTRIBUTOR)
ITEM_PROPS = (PROP_COUNTRY, PROP_LANGUAGE) + COMPANY_PROPS
UNIT_MINUTE = "Q7727"
UNIT_US_DOLLAR = "Q4917"
WIKIDATA_TIME_PATTERN = r"\+([0-9]{4})-([0-9]{2})-([0-9]{2})T(?:[0-9]{2}:){2}[0-9]{2}Z"
RT_PATH_PREFIXES = ("m/", "tv/")
API_ERROR_NO_ENTITY = "no-such-entity"

CLASS_FILM = "Q11424"
CLASS_ANIMATED_FILM = "Q202866"
CLASS_TELEVISION_FILM = "Q506240"
CLASS_TELEVISION_SERIES = "Q5398426"
CLASS_TELEVISION_PROGRAM = "Q15416"
CLASS_WEB_SERIES = "Q526877"
CLASS_TELEVISION_SPECIAL = "Q1261214"
CLASS_EPISODE = "Q21191270"
FILM_CLASSES = (CLASS_FILM, CLASS_ANIMATED_FILM, CLASS_TELEVISION_FILM)
SERIES_CLASSES = (CLASS_TELEVISION_SERIES, CLASS_TELEVISION_PROGRAM, CLASS_WEB_SERIES)
REFUSED_CLASSES = (CLASS_TELEVISION_FILM, CLASS_TELEVISION_SPECIAL, CLASS_EPISODE)
CLASS_DEPTH = 2
KIND_FILM = "film"
KIND_SERIES = "television series"
YEAR_DIGITS = 4
YEAR_WINDOW = 1
WIKI_SUFFIX = r"^(.*) \([^()]*\)$"
YEAR_PLACEHOLDER = r"\{year(?:-([0-9]+))?\}"
TYPOGRAPHIC_APOSTROPHE = "’"
STRAIGHT_APOSTROPHE = "'"
SERIES_STAGES = (
    (
        " ({year} TV series)",
        " ({year-1} TV series)",
        " ({year-2} TV series)",
        " ({year-3} TV series)",
        " ({year-4} TV series)",
    ),
    ("",),
    (
        " (TV series)",
        " (American TV series)",
        " (Japanese TV series)",
        " (anime)",
        " (web series)",
        " (miniseries)",
        " (British TV series)",
        " (Canadian TV series)",
    ),
)
FILM_STAGES = (
    ("",),
    (" (film)", " ({year} film)", " ({year-1} film)"),
    (" ({year} American film)", " ({year} British film)", " ({year} animated film)", " ({year} anime film)"),
)

KEY_AMOUNT = "amount"
KEY_CLAIMS = "claims"
KEY_CODE = "code"
KEY_DATAVALUE = "datavalue"
KEY_ENTITIES = "entities"
KEY_ERROR = "error"
KEY_FROM = "from"
KEY_ID = "id"
KEY_INFO = "info"
KEY_LABELS = "labels"
KEY_MANSNAK = "mainsnak"
KEY_NORMALIZED = "normalized"
KEY_REDIRECTS = "redirects"
KEY_SITELINKS = "sitelinks"
KEY_SNAKTYPE = "snaktype"
KEY_TIME = "time"
KEY_TITLE = "title"
KEY_TO = "to"
KEY_UNIT = "unit"
KEY_VALUE = "value"
SNAK_VALUE = "value"

IMDB_DATASET_URL = "https://datasets.imdbws.com/title.ratings.tsv.gz"
IMDB_DATASET_FILE = "title.ratings.tsv.gz"
IMDB_DATASET_HEADER = ("tconst", "averageRating", "numVotes")
DATASET_COLUMNS = len(IMDB_DATASET_HEADER)

RT_BASE_URL = "https://www.rottentomatoes.com"
RT_FILM_PATH = "/m/{identifier}"
RT_SEASON_PATH = "/tv/{identifier}/s{season:02d}"
RT_BLOCK_OPEN = '<script type="application/json" data-json="reviewsData">'
RT_BLOCK_CLOSE = "</script>"
RT_CRITICS_KEY = "criticsScore"
RT_AUDIENCE_KEY = "audienceScore"
RT_PERCENT_KEY = "scorePercent"
PERCENT = "%"
PERCENT_PATTERN = r"[0-9]{1,3}"
PERCENT_MAX = 100
RT_PAGE_SUFFIX = ".html"
RT_THREAD_PREFIX = "films-rt-"
SOURCE_CACHED = "cached"
SOURCE_FETCHED = "fetched"
DATASET_DOWNLOADED = "downloaded"
SOURCE_MISSING = "missing"

OUTCOME_OK = "ok"
OUTCOME_FAIL = "fail"

CAUSE_TITLE_EMPTY = "the title cell is empty"
CAUSE_SEASON_FILLED = "the season cell holds '{text}' and the group {group} needs an empty season"
CAUSE_SEASON_EMPTY = "the season cell is empty and the group {group} needs the season numbers"
CAUSE_SEASON_SHAPE = "the season cell holds '{text}' and needs season numbers as digits joined by a comma"
CAUSE_SEASON_REPEAT = "the season cell holds the number {number} more than once"
CAUSE_GROUP = "the group cell holds '{text}' and needs one of {groups}"
CAUSE_RELEASED_FORM = "the released cell holds '{text}' and needs a date as YYYY-MM-DD, YYYY-MM or YYYY"
CAUSE_RELEASED_YEAR = "the released cell holds '{text}' and a year alone counts for " + YEARS_TEXT + " only"
CAUSE_RELEASED_CALENDAR = "the released cell holds '{text}' and that is not a calendar date"
CAUSE_RELEASED_WINDOW = "the released cell holds '{text}' and the date must fall inside " + WINDOW_TEXT
CAUSE_OUTLET_EMPTY = "the outlet cell is empty"
CAUSE_IMDB = "the imdb cell holds '{text}' and needs an id like tt5950044"
CAUSE_RT = "the rt cell holds '{text}' and needs an id like superman_2025 with an optional |sNN season mapping"
CAUSE_RT_MAPPING_COUNT = (
    "the season mapping of the rt cell and the season cell hold different counts, {mapped} and {seasons}"
)
CAUSE_RT_MAPPING_GROUP = "the rt cell holds a season mapping and the group {group} takes no season"
CAUSE_SOURCE = "the source cell holds '{text}' and needs an http or https URL"
CAUSE_STATUS = "the status cell holds '{text}' and needs ok or out"
CAUSE_SPACE = "the {column} cell starts or ends with a space"
CAUSE_LINE_BREAK = "the {column} cell holds a line break"
CAUSE_HEADER = "column {number} of the header holds '{found}' and needs {expected}"
CAUSE_CELLS = "the cell count of the row is {count} and the header has {expected}"
CAUSE_LINE_UTF8 = "the line is not UTF-8"
CAUSE_FILE_UNREADABLE = "the file or folder cannot be read: {error}"
CAUSE_FOLDER_NO_FILES = "the folder holds no tsv file"
CAUSE_DUPLICATE = "a row with the title {title} and the season '{season}' already exists in {file} row {number}"
CAUSE_NO_WIKI = "the wiki cell is empty"
CAUSE_NO_ITEM = "the wiki title has no wikidata item"
CAUSE_NO_CLASS = "the item {qid} is not a {kind}"
CAUSE_NO_YEAR = "the item {qid} has no publication date in {first} to {last}"
CAUSE_NO_CANDIDATE = "no candidate title has an item that fits the group"
CAUSE_DATE_PARTS = "the date has no month or day"
CAUSE_DATE_SHAPE = "the date is not in the wikidata form +2025-07-11T00:00:00Z"
STEP_RELEASE = "release"
CAUSE_API_ERROR = "the api answered the error {code}: {info}"
CAUSE_API_SHAPE = "the api answer holds no entities"
CAUSE_DATASET_HEADER = "the dataset header holds {found} and needs {expected}"
CAUSE_DATASET_DAMAGED = "the cached dataset is damaged"
STEP_RATINGS = "ratings"
CAUSE_WORKERS = "the worker count must be {minimum} or more"
