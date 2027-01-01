from pipelines.config.films import Gap
from pipelines.config.score import (
    ALPHA,
    ANIMATED_FILM,
    ANIMATED_SERIES,
    ANIME_FILM,
    FILM,
    MIN_SCORE,
    MIN_VOTES,
    OUTLET,
    PACKAGE_PARENT,
    SCORE_BASIS,
    SEASON,
    SERIES,
    TORRENT_SCORE,
    VERDICT,
)
from pipelines.config.score import REQUIRED_COLUMNS as SCORE_REQUIRED_COLUMNS

DOCUMENT_FILE = PACKAGE_PARENT / "torrent_films.md"
COMMAND = "python -m pipelines films.render"
OPTION_SCORES = "--scores"
OPTION_OUT = "--out"
HELP_SCORES = "file that holds the scores tsv"
HELP_OUT = "file that receives the markdown list"
USAGE = f"{COMMAND} [{OPTION_SCORES} <file>] [{OPTION_OUT} <file>]"

HEADING = "# Torrent films"
SCOPE = (
    "Titles of science fiction and fantasy that came out between January 1, 2025 and December 31, 2026: "
    "films, series seasons and animation from western studios in English, plus Japanese animated films. "
    "Indie films, B movies, titles without a release in the window and titles outside the genre are left out."
)
SCORE = (
    f"torrent_score = IMDb rating x (RT / 100) ^ {ALPHA}, where RT is the Rotten Tomatoes critics score in "
    f"percent. The list keeps every title with a score of {MIN_SCORE} or more, in falling order. "
    "When Rotten Tomatoes shows no critics score, the audience score stands in and the Critics cell reads "
    "audience. "
    f"A title under {MIN_VOTES:,} IMDb votes carries the mark few, because early fans inflate its rating. "
    "Ratings and scores were read on {date} from the IMDb ratings dataset and from the Rotten Tomatoes pages."
)
COUNTS = "{} of {} scored titles pass. {} titles have no score yet."
SHARED_COLUMNS = ("N", "Title", "Kind", "Released", "On")
COLUMNS = (*SHARED_COLUMNS, "IMDb", "Votes", "Critics", "Audience", "Score")
MISSING_COLUMN = "Missing"
UNSCORED_COLUMNS = (*SHARED_COLUMNS, MISSING_COLUMN)
KIND_LABELS = {
    FILM: "Film",
    ANIMATED_FILM: "Animated film",
    ANIME_FILM: "Anime film",
    SERIES: "Series",
    ANIMATED_SERIES: "Animated series",
}
GAP_TEXT = {
    Gap.WIKI: "no Wikipedia title",
    Gap.QID: "no Wikidata item",
    Gap.IMDB_ID: "no IMDb id",
    Gap.RT_ID: "no Rotten Tomatoes id",
    Gap.IMDB_RATING: "no IMDb rating",
    Gap.RT_PAGE: "no score from the Rotten Tomatoes page",
    Gap.RT_CRITICS: "no critics score",
    Gap.RT_AUDIENCE: "no audience score",
}
REQUIRED_COLUMNS = (*SCORE_REQUIRED_COLUMNS, SEASON, OUTLET, SCORE_BASIS, TORRENT_SCORE, VERDICT)
FEW_MARK = " (few)"
AUDIENCE_TEXT = "audience"
PERCENT_SIGN = "%"
NUMBER_FORMAT = "g"
RATING_DECIMALS = 1
ROW_START = "| "
ROW_END = " |"
CELL_SEPARATOR = " | "
ALIGNMENT_CELL = "---"
PIPE = "|"
ESCAPED_PIPE = "\\|"
LINE_BREAKS = ("\r\n", "\r", "\n")
SPACE = " "
SEASON_PREFIX = " S"
SEASON_SEPARATOR = ","
