from pathlib import Path

ALPHA = 0.25
AUDIENCE_WEIGHT = 0.0
RUNTIME_EXPONENT = 0.0
STANDARD_HOURS = 2
MIN_SCORE = 6.35
MIN_VOTES = 10000

PERCENT = 100
MINUTES_PER_HOUR = 60
CELL_DECIMALS = 2
RATING_MIN = 1
RATING_MAX = 10
TOMATO_MIN = 0
TOMATO_MAX = 100
VOTE_MIN = 0
ZERO = 0
ONE = 1
EMPTY = ""
TAB = "\t"
LINE_END = "\n"

TITLE = "title"
SEASON = "season"
GROUP = "group"
RELEASED = "released"
OUTLET = "outlet"
STATUS = "status"
MINUTES = "minutes"
IMDB_RATING = "imdb_rating"
IMDB_VOTES = "imdb_votes"
RT_CRITICS = "rt_critics"
RT_AUDIENCE = "rt_audience"
REQUIRED_COLUMNS = (TITLE, GROUP, RELEASED, STATUS, MINUTES, IMDB_RATING, IMDB_VOTES, RT_CRITICS, RT_AUDIENCE)
INPUT_COLUMNS = (
    "title",
    "season",
    "group",
    "released",
    "outlet",
    "tag",
    "wiki",
    "imdb",
    "rt",
    "source",
    "status",
    "note",
    "qid",
    "wiki_dates",
    "countries",
    "languages",
    "minutes",
    "cost",
    "companies",
    "imdb_rating",
    "imdb_votes",
    "rt_critics",
    "rt_audience",
    "rt_seasons",
    "gaps",
)

SCORE_BASIS = "score_basis"
HOURS = "hours"
TORRENT_SCORE = "torrent_score"
VERDICT = "verdict"
REASON = "reason"
SCORE_COLUMNS = (SCORE_BASIS, HOURS, TORRENT_SCORE, VERDICT, REASON)

BASIS_CRITICS = "critics"
BASIS_AUDIENCE = "audience"

PASS = "pass"
LOW_VOTES = "low_votes"
FAIL = "fail"
UNSCORED = "unscored"
OUT = "out"
VERDICTS = (PASS, LOW_VOTES, FAIL, UNSCORED, OUT)
SCORED_VERDICTS = (PASS, LOW_VOTES, FAIL)
LISTED_VERDICTS = (PASS, LOW_VOTES)

STATUS_OK = "ok"

FILM = "film"
ANIMATED_FILM = "animated_film"
SERIES = "series"
ANIMATED_SERIES = "animated_series"
ANIME_FILM = "anime_film"
FILM_GROUPS = (FILM, ANIMATED_FILM, ANIME_FILM)
SERIES_GROUPS = (SERIES, ANIMATED_SERIES)

PACKAGE_PARENT = Path(__file__).resolve().parents[2]
RATINGS_FILE = PACKAGE_PARENT / "data" / "films" / "ratings.tsv"
SCORES_FILE = PACKAGE_PARENT / "data" / "films" / "scores.tsv"

COMMAND = "python -m pipelines films.score"
OPTION_RATINGS = "--ratings"
OPTION_OUT = "--out"
OPTION_ALPHA = "--alpha"
OPTION_AUDIENCE_WEIGHT = "--audience-weight"
OPTION_RUNTIME_EXPONENT = "--runtime-exponent"
OPTION_MIN_SCORE = "--min-score"
OPTION_MIN_VOTES = "--min-votes"
HELP_RATINGS = "file that holds the ratings tsv"
HELP_OUT = "file that receives the scores tsv"
HELP_ALPHA = "exponent of the Rotten Tomatoes share, from 0 to 1"
HELP_AUDIENCE_WEIGHT = "share of the audience score in the Rotten Tomatoes score, from 0 to 1"
HELP_RUNTIME_EXPONENT = "exponent of the runtime penalty, 0 turns the penalty off"
HELP_MIN_SCORE = "lowest torrent_score that passes"
HELP_MIN_VOTES = "vote count a title needs to pass without the few mark"
USAGE = (
    f"{COMMAND} [{OPTION_RATINGS} <file>] [{OPTION_OUT} <file>] [{OPTION_ALPHA} <number>]"
    f" [{OPTION_AUDIENCE_WEIGHT} <number>] [{OPTION_RUNTIME_EXPONENT} <number>]"
    f" [{OPTION_MIN_SCORE} <number>] [{OPTION_MIN_VOTES} <integer>]"
)
VALUE_OPTIONS = ("alpha", "audience_weight", "runtime_exponent", "min_score", "min_votes")
NEEDS_UNIT = "a number from 0 to 1"
NEEDS_NON_NEGATIVE = "a number from 0 up"
ARGUMENT_NEED = "needs {need}"

NAME_MAIN = "main"
NAME_ARGUMENTS = "arguments"
NAME_READ = "read"
NAME_RATE = "rate"
NAME_WRITE = "write"
STEP = "step"

CAUSE_EMPTY = "the {column} cell is empty"
CAUSE_NUMBER = "the {column} cell holds '{text}' and needs a number"
CAUSE_RANGE = "the {column} cell holds '{text}' and needs a number from {low} to {high}"
CAUSE_BELOW = "the {column} cell holds '{text}' and needs {low} or more"
CAUSE_ABOVE = "the {column} cell holds '{text}' and needs more than {low}"
CAUSE_TOMATO = f"the {RT_CRITICS} cell and the {RT_AUDIENCE} cell are empty"
CAUSE_NO_FINITE_SCORE = "the {column} cell holds '{text}' and gives no finite score"
CAUSE_HEADER = "the file {path} lacks the columns {columns}"
