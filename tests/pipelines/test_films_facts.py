import contextlib
import io
import json
import os
import tempfile
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from unittest import mock

from pipelines.config import EXIT_FAIL, EXIT_OK
from pipelines.config import films as config
from pipelines.films import facts

TEMP_PREFIX = "dotfiles-films-facts-"
TAB = "\t"
NEWLINE = "\n"
UTF8 = "utf-8"
NOW = 1_800_000_000.0
LIFETIME = 12 * 60 * 60
WIKIDATA = "https://www.wikidata.org/w/api.php"
URL = "https://example.org/page"
RETRY_AFTER = "Retry-After"
LIMITED = 429
UNAVAILABLE = 503
NOT_FOUND = 404
PAYLOAD = b"payload"
ENTITY_QUERY = {
    "action": ["wbgetentities"],
    "sites": ["enwiki"],
    "props": ["claims|labels|sitelinks"],
    "sitefilter": ["enwiki"],
    "languages": ["en"],
    "format": ["json"],
    "redirects": ["yes"],
}
CATALOG_HEADER = "title\tseason\tgroup\treleased\toutlet\ttag\twiki\timdb\trt\tsource\tstatus\tnote\n"
FACTS_HEADER = (
    CATALOG_HEADER.rstrip(NEWLINE) + "\tqid\twiki_match\twiki_dates\tcountries\tlanguages\tminutes\tcost\tcompanies\n"
)
FILM, ANIMATED_FILM, ANIME_FILM = "Q11424", "Q202866", "Q20650540"
TELEVISION_FILM, TELEVISION_SPECIAL, TELEVISION_SERIES = "Q506240", "Q1261214", "Q5398426"
ANIMATED_TELEVISION_SERIES, ANIME_TELEVISION_SERIES, TELEVISION_PROGRAM = "Q117467246", "Q63952888", "Q15416"
WEB_SERIES, ANIMATED_WEB_SERIES, NET_ANIMATION_SERIES = "Q526877", "Q117467240", "Q113671041"
MINISERIES, TELEVISION_SERIAL, EPISODE = "Q1259759", "Q7724161", "Q21191270"
EPISODE_PARENT, AUDIOVISUAL_WORK, GIVEN_NAME = "Q1983062", "Q2431196", "Q12308941"
LITERARY_WORK, DISAMBIGUATION = "Q7725634", "Q4167410"
FILM_GROUPS = ("film", "animated_film", "anime_film")
SERIES_GROUPS = ("series", "animated_series")
YEARS = (2025, 2024, 2023, 2022, 2021)
NAMED = "American TV series,Japanese TV series,anime,web series,miniseries,British TV series,Canadian TV series".split(
    ","
)
PARENTS = {
    ANIMATED_FILM: [FILM],
    ANIME_FILM: [ANIMATED_FILM],
    TELEVISION_SERIAL: [TELEVISION_SERIES],
    MINISERIES: [TELEVISION_SERIAL],
    ANIMATED_TELEVISION_SERIES: [TELEVISION_SERIES],
    ANIME_TELEVISION_SERIES: [ANIMATED_TELEVISION_SERIES],
    ANIMATED_WEB_SERIES: [WEB_SERIES],
    NET_ANIMATION_SERIES: [ANIMATED_WEB_SERIES],
    TELEVISION_SPECIAL: [TELEVISION_PROGRAM, EPISODE_PARENT],
    EPISODE: [EPISODE_PARENT, AUDIOVISUAL_WORK, TELEVISION_PROGRAM],
}


def row(**cells: str) -> dict[str, str]:
    return {**dict.fromkeys(config.CATALOG_HEADER, ""), "status": "ok", **cells}


def empty_facts(**cells: str) -> dict[str, str]:
    return {column: "" for column in config.FACTS_EXTRA} | cells


def entity(qid: str, title: str, claims: dict[str, list], label: str = "") -> dict:
    return {
        "type": "item",
        "id": qid,
        "labels": {"en": {"language": "en", "value": label}} if label else {},
        "sitelinks": {"enwiki": {"site": "enwiki", "title": title, "badges": []}},
        "claims": claims,
    }


def claim(value: object, datatype: str = "external-id") -> dict:
    return {"mainsnak": {"snaktype": "value", "datatype": datatype, "datavalue": {"value": value}}, "rank": "normal"}


def item(qid: str) -> dict:
    return claim({"id": qid, "numeric-id": 1, "entity-type": ["item"]}, "wikibase-item")


def moment(text: str, precision: int = 11) -> dict:
    return claim({"time": text, "timezone": 0, "precision": precision}, "time")


def amount(value: str, unit: str) -> dict:
    return claim({"amount": value, "unit": f"http://www.wikidata.org/entity/{unit}"}, "quantity")


def labelled(qid: str, label: str) -> dict:
    return {qid: {"type": "item", "id": qid, "labels": {"en": {"language": "en", "value": label}} if label else {}}}


SUPERMAN = entity(
    "Q116547790",
    "Superman (2025 film)",
    {
        "P31": [item(FILM)],
        "P345": [claim("tt5950044")],
        "P1258": [claim("m/superman_2025")],
        "P577": [moment("+2025-07-11T00:00:00Z"), moment("+2025-07-10T00:00:00Z"), moment("+2025-07-09T00:00:00Z")],
        "P495": [item("Q30")],
        "P2047": [amount("+129", "Q7727")],
        "P2130": [amount("+225000000", "Q4917")],
        "P272": [item("Q31197934")],
        "P750": [item("Q126399"), item("Q1097348")],
    },
    "Superman",
)
SEVERANCE = entity(
    "Q101096725",
    "Severance (TV series)",
    {
        "P31": [item(TELEVISION_SERIES)],
        "P345": [claim("tt11280740")],
        "P1258": [claim("tv/severance")],
        "P495": [item("Q30"), item("Q16")],
        "P407": [item("Q1860")],
        "P2047": [amount("+48.5", "Q7727")],
        "P2130": [amount("+5000000", "Q4917")],
        "P272": [item("Q7304367"), item("Q312")],
        "P750": [item("Q312"), item("Q1097348")],
    },
    "Severance",
)
SECTION_31 = entity(
    "Q106948764",
    "Star Trek: Section 31",
    {
        "P31": [item(TELEVISION_FILM)],
        "P577": [moment("+2025-01-24T00:00:00Z"), moment("+2025-00-00T00:00:00Z", 9)],
        "P1258": [claim("m/star_trek_section_31")],
    },
)
ELIO = entity(
    "Q113879962",
    "Elio (film)",
    {"P31": [item(ANIMATED_FILM)], "P345": [claim("tt4900148")], "P577": [moment("+2025-06-20T00:00:00Z")]},
)
GIVEN_NAME_ITEM = entity("Q533053", "Elio", {"P31": [item(GIVEN_NAME)]}, "Elio")
NOVEL_ITEM = entity(
    "Q134547777", "Whoever Steals This Book", {"P31": [item(LITERARY_WORK)]}, "Whoever Steals This Book"
)
FILM_ITEM = entity(
    "Q134547778",
    "Whoever Steals This Book (film)",
    {"P31": [item(ANIME_FILM)], "P577": [moment("+2026-03-15T00:00:00Z")]},
    "Whoever Steals This Book",
)
DISAMBIGUATION_ITEM = entity("Q92279852", "Sketch", {"P31": [item(DISAMBIGUATION)]}, "sketch")
OLD_FILM_ITEM = entity(
    "Q130276120", "Sketch (2024 film)", {"P31": [item(FILM)], "P577": [moment("+2021-01-01T00:00:00Z")]}, "Sketch"
)
MISSING = {"id": "-1", "missing": "", "site": "enwiki", "title": "No Such Film (film)"}
LABELS = {
    "entities": {
        **labelled("Q30", "United States"),
        **labelled("Q16", "Canada"),
        **labelled("Q1860", "English"),
        **labelled("Q31197934", "DC Studios"),
        **labelled("Q126399", "Warner Bros. Entertainment"),
        **labelled("Q1097348", "InterCom"),
        **labelled("Q312", "Apple TV"),
        **labelled("Q7304367", ""),
    },
    "success": 1,
}
SUPERMAN_ROW = row(title="Superman", group="film", released="2025-07-11", wiki="Superman (2025 film)")
SEVERANCE_ROW = row(
    title="Severance", group="series", released="2025-01-17", season="2", wiki="Severance (TV series)", imdb="tt9999999"
)
OUT_ROW = row(title="Superman: Legacy", group="film", released="2025-07-11", wiki="Superman (2025 film)", status="out")
NO_WIKI_ROW = row(title="Mickey 17", group="film", released="2025-03-07")
MISSING_ROW = row(title="No Such Film", group="film", released="2025-01-01", wiki="No Such Film (film)")
SECTION_ROW = row(title="Star Trek: Section 31", group="film", released="2025-01-24", wiki="Star Trek: Section 31")
ELIO_ROW = row(title="Elio", group="animated_film", released="2025-06-20", wiki="Elio (2025 film)")
ENTITIES = {
    "entities": {
        "Q116547790": SUPERMAN,
        "Q101096725": SEVERANCE,
        "Q106948764": SECTION_31,
        "Q113879962": ELIO,
        "Q533053": GIVEN_NAME_ITEM,
        "-1": MISSING,
    },
    "success": 1,
}
RESOLVE_TRACE = (
    "[films] skip name=entities title=Mickey 17 cause=the wiki cell is empty\n"
    "[films] skip name=entities title=No Such Film (film) cause=the wiki title has no wikidata item\n"
    "[films] skip name=candidate cell=No Such Film (film) cause=no candidate title has an item that fits the group\n"
    "[films] skip name=release qid=Q106948764 value=+2025-00-00T00:00:00Z cause=the date has no month or day\n"
    "[films] step name=candidate requests=3 rows=1 resolved=0 missing=1\n"
    "[films] step name=classes requests=0 classes=0\n"
    "[films] step name=entities requests=4 rows=6 resolved=3 missing=2\n"
    "[films] step name=labels requests=1 items=8 unlabeled=1\n"
)


class Replies:
    def __init__(self, *rules: tuple[str, object]) -> None:
        self.rules = rules
        self.urls: list[str] = []

    def __call__(self, url: str) -> bytes:
        self.urls.append(url)
        plain = urllib.parse.unquote(url)
        for marker, response in self.rules:
            if marker in plain:
                if isinstance(response, Exception):
                    raise response
                if callable(response):
                    return response(plain)
                if isinstance(response, bytes):
                    return response
                return json.dumps(response).encode(UTF8)
        raise AssertionError(f"no canned answer for {url}")


def ids_for(parents: dict[str, list[str]], labels: dict | None = None) -> object:
    table = LABELS["entities"] if labels is None else labels

    def body(url: str) -> bytes:
        ids = query(url)["ids"][0].split("|")
        if "claims" in query(url)["props"][0]:
            found = {
                qid: {"id": qid, "claims": {"P279": [item(parent) for parent in parents.get(qid, [])]}} for qid in ids
            }
        else:
            found = {qid: table[qid] for qid in ids}
        return json.dumps({"entities": found, "success": 1}).encode(UTF8)

    return body


def titles_for(table: dict[str, dict]) -> object:
    def body(url: str) -> bytes:
        titles = query(url)["titles"][0].split("|")
        found = {table[title]["id"]: table[title] for title in titles if title in table}
        return json.dumps({"entities": found, "success": 1}).encode(UTF8)

    return body


def resolve(rows: list[dict[str, str]], replies: Replies) -> tuple[list[dict[str, str]], facts.Report, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        resolved, report = facts.resolve(rows, replies)
    return resolved, report, out.getvalue()


def query(url: str) -> dict[str, list[str]]:
    return urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)


def run_main(*args: str) -> tuple[int, str, str]:
    out, errors = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(errors):
        code = facts.main(list(args))
    return code, out.getvalue(), errors.getvalue()


def status(code: int, reason: str, wait: str | None) -> urllib.error.HTTPError:
    headers = None if wait is None else {RETRY_AFTER: wait}
    error = urllib.error.HTTPError(URL, code, reason, headers, None)
    error.close()
    return error


def limited(wait: str | None = "2") -> urllib.error.HTTPError:
    return status(LIMITED, "Too Many Requests", wait)


class Opens:
    def __init__(self, limits: int, *rules: tuple[str, object]) -> None:
        self.limits = limits
        self.rules = rules
        self.urls: list[str] = []

    def __call__(self, request: urllib.request.Request, timeout: int) -> io.BytesIO:
        self.urls.append(request.full_url)
        if len(self.urls) <= self.limits:
            raise limited()
        plain = urllib.parse.unquote(request.full_url)
        for marker, body in self.rules:
            if marker in plain:
                return io.BytesIO(json.dumps(body).encode(UTF8))
        raise AssertionError(f"no canned answer for {request.full_url}")


class Urls(unittest.TestCase):
    def test_the_entity_request_asks_50_titles_at_most_with_the_english_sitelinks(self):
        url = facts.entities_url(["Superman (2025 film)", "Elio (film)"])
        self.assertTrue(url.startswith(WIKIDATA + "?"), url)
        found = query(url)
        titles = found.pop("titles")
        self.assertEqual(found, ENTITY_QUERY)
        self.assertEqual(titles, ["Superman (2025 film)|Elio (film)"])

    def test_the_label_request_asks_for_the_english_labels_only(self):
        url = facts.labels_url(["Q30", "Q16"])
        self.assertTrue(url.startswith(WIKIDATA + "?"), url)
        self.assertEqual(
            query(url),
            {
                "action": ["wbgetentities"],
                "ids": ["Q30|Q16"],
                "props": ["labels"],
                "languages": ["en"],
                "format": ["json"],
            },
        )

    def test_the_claims_request_asks_for_the_claims_of_the_ids_only(self):
        url = facts.claims_url(["Q30", "Q16"])
        self.assertTrue(url.startswith(WIKIDATA + "?"), url)
        self.assertEqual(
            query(url),
            {"action": ["wbgetentities"], "ids": ["Q30|Q16"], "props": ["claims"], "format": ["json"]},
        )


class Answer(unittest.TestCase):
    def test_an_api_error_raises_its_code_and_info(self):
        body = {"error": {"code": "no-such-entity", "info": 'Could not find an entity with the ID "Q0".', "id": "Q0"}}
        with self.assertRaises(facts.ApiError) as caught:
            facts.answer(facts.labels_url(["Q0"]), Replies(("ids=", body)))
        error = caught.exception
        self.assertEqual((error.code, error.id), ("no-such-entity", "Q0"))
        self.assertEqual(
            str(error),
            'the api answered the error no-such-entity: Could not find an entity with the ID "Q0". url='
            + facts.labels_url(["Q0"]),
        )

    def test_an_answer_that_is_not_json_and_one_without_entities_fail(self):
        for body in (b"<html>", b'{"success": 1}'):
            with self.subTest(body=body):
                with self.assertRaises(ValueError):
                    facts.answer(WIKIDATA, Replies(("api.php", body)))


class Entities(unittest.TestCase):
    def test_the_titles_map_through_the_normalized_and_redirect_lists(self):
        body = {
            "entities": {"Q1": entity("Q1", "Superman (2025 film)", {}, "Superman"), "-1": MISSING},
            "success": 1,
            "normalized": [{"from": "Superman_2025", "to": "Superman Legacy"}],
            "redirects": [{"from": "Superman Legacy", "to": "Superman (2025 film)"}],
        }
        replies = Replies(("titles=", body))
        titles = ["Superman (2025 film)", "Superman_2025", "No Such Film (film)", "Superman (2025 film)"]
        found, requests = facts.request_entities(titles, replies)
        self.assertEqual(
            {title: item_found["id"] for title, item_found in found.items()},
            {"Superman (2025 film)": "Q1", "Superman_2025": "Q1"},
        )
        self.assertEqual((len(replies.urls), requests), (1, 1))
        self.assertEqual(query(replies.urls[0])["titles"], ["Superman (2025 film)|Superman_2025|No Such Film (film)"])

    def test_50_titles_go_into_one_request_and_the_rest_into_the_next(self):
        def body(url: str) -> bytes:
            titles = query(url)["titles"][0].split("|")
            items = {f"Q{title.split()[1]}": entity(f"Q{title.split()[1]}", title, {}) for title in titles}
            return json.dumps({"entities": items, "success": 1}).encode(UTF8)

        replies = Replies(("titles=", body))
        titles = [f"Film {number}" for number in range(51)]
        found, requests = facts.request_entities(titles + titles[:3], replies)
        self.assertEqual((found["Film 50"]["id"], requests), ("Q50", 2))
        self.assertEqual(len(found), 51)
        first, second = (query(url)["titles"][0] for url in replies.urls)
        self.assertEqual((len(replies.urls), first.count("|"), second), (2, 49, "Film 50"))


class Labels(unittest.TestCase):
    def test_the_items_take_their_english_label_and_an_item_without_one_takes_its_id(self):
        replies = Replies(("ids=", ids_for(PARENTS)))
        labels, unlabeled, requests = facts.request_labels(["Q30", "Q16", "Q7304367", "Q30"], replies)
        self.assertEqual(labels, {"Q30": "United States", "Q16": "Canada", "Q7304367": "Q7304367"})
        self.assertEqual((unlabeled, requests), (1, 1))
        self.assertEqual(query(replies.urls[0])["ids"], ["Q30|Q16|Q7304367"])

    def test_50_ids_go_into_one_request_and_the_rest_into_the_next(self):
        def body(url: str) -> bytes:
            ids = query(url)["ids"][0].split("|")
            return json.dumps({"entities": {qid: labelled(qid, qid.lower())[qid] for qid in ids}, "success": 1}).encode(
                UTF8
            )

        replies = Replies(("ids=", body))
        ids = [f"Q{number}" for number in range(51)]
        labels, unlabeled, requests = facts.request_labels(ids, replies)
        self.assertEqual((labels["Q50"], unlabeled, requests), ("q50", 0, 2))
        self.assertEqual([query(url)["ids"][0].count("|") for url in replies.urls], [49, 0])

    def test_an_item_that_no_longer_exists_is_dropped_with_a_skip_line_and_the_rest_is_asked_again(self):
        gone = {"error": {"code": "no-such-entity", "info": 'Could not find an entity with the ID "Q99".', "id": "Q99"}}
        replies = Replies(("ids=Q30|Q99", gone), ("ids=Q30", ids_for(PARENTS)))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            labels, unlabeled, requests = facts.request_labels(["Q30", "Q99"], replies)
        self.assertEqual(labels, {"Q30": "United States"})
        self.assertEqual((unlabeled, requests, len(replies.urls)), (1, 2, 2))
        self.assertEqual(
            out.getvalue(),
            '[films] skip name=labels id=Q99 cause=Could not find an entity with the ID "Q99".\n',
        )

    def test_another_api_error_stops_the_request(self):
        body = {"error": {"code": "ratelimited", "info": "Too many requests."}}
        with self.assertRaises(facts.ApiError) as caught:
            facts.request_labels(["Q30"], Replies(("ids=", body)))
        self.assertEqual(caught.exception.code, "ratelimited")


class Claims(unittest.TestCase):
    def test_every_date_keeps_its_order_and_a_year_below_1000_keeps_its_digits(self):
        claims = {
            "P577": [
                moment("+2025-07-11T00:00:00Z"),
                moment("+0350-05-01T00:00:00Z"),
                moment("+2025-00-00T00:00:00Z", 9),
                moment("-0050-01-01T00:00:00Z"),
            ]
        }
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(facts.dates({"id": "Q1", "claims": claims}), (["2025-07-11", "0350-05-01"], 2))
        self.assertEqual(
            out.getvalue(),
            "[films] skip name=release qid=Q1 value=+2025-00-00T00:00:00Z cause=the date has no month or day\n"
            "[films] skip name=release qid=Q1 value=-0050-01-01T00:00:00Z"
            " cause=the date is not in the wikidata form +2025-07-11T00:00:00Z\n",
        )
        self.assertEqual(facts.dates({}), ([], 0))

    def test_a_snak_without_its_data_gives_no_value_and_only_a_non_empty_text_id_counts(self):
        link = {"id": FILM, "numeric-id": 1, "entity-type": ["item"]}
        claims = {
            "P31": [item(FILM), claim({"id": 5}), claim({"id": ""}), claim("Q30"), {"mainsnak": {"snaktype": "value"}}]
        }
        self.assertEqual(facts.values({"claims": claims}, "P31"), [link, {"id": 5}, {"id": ""}, "Q30", None])
        self.assertEqual(facts.item_ids({"claims": claims}, "P31"), [FILM])

    def test_the_first_amount_in_the_unit_wins_and_another_unit_is_skipped(self):
        cases = (
            ({"P2130": [amount("+9000000", "Q25224"), amount("+12000000", "Q4917")]}, "P2130", "Q4917", "12000000"),
            ({"P2047": [amount("+48.5", "Q7727")]}, "P2047", "Q7727", "48.5"),
            ({"P2047": [amount("+5400", "Q11574")]}, "P2047", "Q7727", ""),
            ({}, "P2130", "Q4917", ""),
        )
        for claims, prop, unit, expected in cases:
            with self.subTest(prop=prop, expected=expected):
                self.assertEqual(facts.first_amount({"claims": claims}, prop, unit), expected)

    def test_the_rotten_tomatoes_id_loses_its_path_prefix(self):
        cases = (
            ("m/superman_2025", "superman_2025"),
            ("tv/severance", "severance"),
            ("tv/severance/s02", "severance"),
            ("elio", "elio"),
        )
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(facts.rt_id(value), expected)


LATE = "the item Q1 has no publication date in 2024 to 2026"


class Stages(unittest.TestCase):
    def test_a_series_row_tries_the_year_titles_then_the_bare_title_then_the_named_forms(self):
        self.assertEqual(
            facts.stages("Wolf King (TV series)", "2025-03", True),
            [
                [f"Wolf King ({year} TV series)" for year in YEARS],
                ["Wolf King"],
                [f"Wolf King ({name})" for name in NAMED],
            ],
        )

    def test_a_film_row_tries_the_bare_title_then_the_film_forms_and_no_series_form(self):
        named = ("American film", "British film", "animated film", "anime film")
        self.assertEqual(
            facts.stages("Elio (2025 film)", "2025-06-20", False),
            [["Elio"], ["Elio (film)", "Elio (2024 film)"], [f"Elio (2025 {name})" for name in named]],
        )

    def test_a_cell_without_a_suffix_stays_the_bare_title_and_the_bare_title_is_dropped(self):
        self.assertEqual(
            facts.stages("Doctor Who", "2025-04-12", True),
            [
                [f"Doctor Who ({year} TV series)" for year in YEARS],
                [],
                [f"Doctor Who ({name})" for name in ("TV series", *NAMED)],
            ],
        )

    def test_the_year_comes_from_every_form_of_the_released_cell_and_the_cell_loses_its_typographic_apostrophe(self):
        for released in ("2026", "2026-07", "2026-07-01"):
            with self.subTest(released=released):
                plan = facts.stages("X-Men ’97 (TV series)", released, True)
                self.assertEqual(
                    (plan[0][0], plan[0][-1], plan[1]),
                    ("X-Men '97 (2026 TV series)", "X-Men '97 (2022 TV series)", ["X-Men '97"]),
                )
        self.assertEqual(facts.stages("Widow’s Bay (2026 film)", "2026-04-29", False)[0], ["Widow's Bay"])


class Kinds(unittest.TestCase):
    def classes(self, parents: dict[str, list[str]]) -> tuple[facts.Classes, Replies]:
        replies = Replies(("ids=", ids_for(parents)))
        built = facts.Classes()
        built.learn(list(parents), replies)
        return built, replies

    def cause(
        self,
        kinds: list[str],
        group: str,
        classes: facts.Classes,
        released: str = "2025-06-20",
        times: tuple[str, ...] = ("+2025-06-20T00:00:00Z",),
    ) -> str:
        claims = {"P31": [item(kind) for kind in kinds], "P577": [moment(time) for time in times]}
        return facts.class_cause({"id": "Q1", "claims": claims}, row(group=group, released=released), classes)

    def test_an_item_fits_a_group_when_an_instance_of_value_is_an_accepted_class_or_a_subclass_2_levels_below_one(self):
        classes, _ = self.classes(PARENTS)
        cases = (
            ([FILM], FILM_GROUPS),
            ([ANIMATED_FILM], FILM_GROUPS),
            ([ANIME_FILM], FILM_GROUPS),
            ([TELEVISION_FILM], FILM_GROUPS),
            ([FILM, TELEVISION_SPECIAL], FILM_GROUPS),
            ([TELEVISION_SERIES], SERIES_GROUPS),
            ([ANIMATED_TELEVISION_SERIES], SERIES_GROUPS),
            ([ANIME_TELEVISION_SERIES], SERIES_GROUPS),
            ([TELEVISION_PROGRAM], SERIES_GROUPS),
            ([WEB_SERIES], SERIES_GROUPS),
            ([ANIMATED_WEB_SERIES], SERIES_GROUPS),
            ([NET_ANIMATION_SERIES], SERIES_GROUPS),
            ([MINISERIES], SERIES_GROUPS),
            ([TELEVISION_SERIAL], SERIES_GROUPS),
            ([], ()),
            ([GIVEN_NAME], ()),
            ([LITERARY_WORK], ()),
            ([DISAMBIGUATION], ()),
            ([EPISODE], ()),
            ([TELEVISION_SPECIAL], ()),
        )
        for kinds, passing in cases:
            for group in (*FILM_GROUPS, *SERIES_GROUPS):
                with self.subTest(kinds=kinds, group=group):
                    self.assertEqual(self.cause(kinds, group, classes) == "", group in passing)

    def test_the_cause_names_the_item_and_the_kind_that_the_group_needs(self):
        classes, _ = self.classes(PARENTS)
        self.assertEqual(self.cause([GIVEN_NAME], "film", classes), "the item Q1 is not a film")
        self.assertEqual(self.cause([GIVEN_NAME], "anime_film", classes), "the item Q1 is not a film")
        self.assertEqual(self.cause([FILM], "animated_series", classes), "the item Q1 is not a television series")
        self.assertEqual(self.cause([EPISODE], "series", classes), "the item Q1 is not a television series")

    def test_a_class_2_subclass_levels_below_film_passes_and_one_3_levels_below_fails(self):
        classes, _ = self.classes({"Q900000001": ["Q900000002"], "Q900000002": ["Q900000003"], "Q900000003": [FILM]})
        self.assertEqual(self.cause(["Q900000002"], "film", classes), "")
        self.assertEqual(self.cause(["Q900000001"], "film", classes), "the item Q1 is not a film")

    def test_a_film_item_needs_a_publication_date_in_the_year_of_the_cell_or_1_year_before_or_after(self):
        classes, _ = self.classes(PARENTS)
        cases = (
            ("+2024-01-01T00:00:00Z", ""),
            ("+2025-06-20T00:00:00Z", ""),
            ("+2026-12-31T00:00:00Z", ""),
            ("+2023-12-31T00:00:00Z", LATE),
            ("+2027-01-01T00:00:00Z", LATE),
        )
        for time, expected in cases:
            for group in FILM_GROUPS:
                with self.subTest(time=time, group=group):
                    self.assertEqual(self.cause([FILM], group, classes, times=(time,)), expected)

    def test_a_date_with_a_year_or_a_month_alone_counts_and_a_series_item_needs_no_date(self):
        classes, _ = self.classes(PARENTS)
        cases = (
            (("+2025-00-00T00:00:00Z",), ""),
            (("+2025-06-00T00:00:00Z",), ""),
            (("+2027-01-01T00:00:00Z", "+2026-03-15T00:00:00Z"), ""),
            (("2025",), LATE),
            ((), LATE),
            (("+2022-01-01T00:00:00Z",), LATE),
        )
        for times, expected in cases:
            with self.subTest(times=times):
                self.assertEqual(self.cause([FILM], "film", classes, times=times), expected)
        for group in SERIES_GROUPS:
            with self.subTest(group=group):
                self.assertEqual(self.cause([TELEVISION_SERIES], group, classes, times=()), "")
        for released in ("2025", "2025-06", "2025-06-20"):
            with self.subTest(released=released):
                self.assertEqual(self.cause([FILM], "film", classes, released, ("+2026-12-31T00:00:00Z",)), "")

    def test_the_subclass_parents_are_asked_level_by_level_and_an_accepted_or_refused_class_is_not_expanded(self):
        replies = Replies(("ids=", ids_for(PARENTS)))
        classes = facts.Classes()
        classes.learn([NET_ANIMATION_SERIES, FILM, EPISODE, MINISERIES], replies)
        classes.learn([MINISERIES, ANIME_FILM], replies)
        self.assertEqual(
            [query(url)["ids"][0] for url in replies.urls],
            [f"{NET_ANIMATION_SERIES}|{MINISERIES}", f"{ANIMATED_WEB_SERIES}|{TELEVISION_SERIAL}", ANIME_FILM],
        )
        self.assertEqual({query(url)["props"][0] for url in replies.urls}, {"claims"})
        self.assertEqual((classes.requests, len(classes.parents)), (3, 5))


class Resolve(unittest.TestCase):
    def test_every_ok_row_takes_the_claims_the_labels_and_the_ids_of_its_item(self):
        replies = Replies(("ids=", ids_for(PARENTS)), ("titles=", ENTITIES))
        rows = [SUPERMAN_ROW, SEVERANCE_ROW, OUT_ROW, NO_WIKI_ROW, MISSING_ROW, SECTION_ROW]
        resolved, report, printed = resolve(rows, replies)
        self.assertEqual(
            resolved[0],
            SUPERMAN_ROW
            | {
                "qid": "Q116547790",
                "wiki_match": "",
                "wiki_dates": "2025-07-11,2025-07-10,2025-07-09",
                "countries": "United States",
                "languages": "",
                "minutes": "129",
                "cost": "225000000",
                "companies": "DC Studios,Warner Bros. Entertainment,InterCom",
                "imdb": "tt5950044",
                "rt": "superman_2025",
            },
        )
        self.assertEqual(
            resolved[1],
            SEVERANCE_ROW
            | {
                "qid": "Q101096725",
                "wiki_match": "",
                "wiki_dates": "",
                "countries": "United States,Canada",
                "languages": "English",
                "minutes": "48.5",
                "cost": "5000000",
                "companies": "Q7304367,Apple TV,InterCom",
                "rt": "severance",
            },
        )
        self.assertEqual(resolved[2], OUT_ROW | empty_facts())
        self.assertEqual(resolved[3], NO_WIKI_ROW | empty_facts())
        self.assertEqual(resolved[4], MISSING_ROW | empty_facts())
        self.assertEqual(
            resolved[5], SECTION_ROW | empty_facts(qid="Q106948764", wiki_dates="2025-01-24", rt="star_trek_section_31")
        )
        self.assertEqual(
            report,
            facts.Report(requests=4, resolved=3, missing=2, label_requests=1, items=8, unlabeled=1),
        )
        self.assertEqual(printed, RESOLVE_TRACE)
        self.assertEqual(
            query(replies.urls[0])["titles"],
            ["Superman (2025 film)|Severance (TV series)|No Such Film (film)|Star Trek: Section 31"],
        )

    def test_a_row_takes_the_first_candidate_that_fits_and_each_stage_asks_only_for_the_rows_still_waiting(self):
        book = "Whoever Steals This Book"
        table = {
            "Elio": GIVEN_NAME_ITEM,
            "Elio (film)": ELIO,
            "Sketch": DISAMBIGUATION_ITEM,
            "Sketch (2024 film)": OLD_FILM_ITEM,
            book: NOVEL_ITEM,
            f"{book} (film)": FILM_ITEM,
        }
        replies = Replies(("ids=", ids_for(PARENTS)), ("titles=", titles_for(table)))
        sketch = row(title="Sketch", group="film", released="2025-08-06", wiki="Sketch (2025 film)")
        novel = row(title=book, group="anime_film", released="2026-03-15", wiki=book)
        resolved, report, printed = resolve([ELIO_ROW, sketch, novel, MISSING_ROW], replies)
        self.assertEqual(
            [(found["qid"], found["wiki_match"]) for found in resolved],
            [("Q113879962", "Elio (film)"), ("", ""), ("Q134547778", f"{book} (film)"), ("", "")],
        )
        self.assertEqual(resolved[1], sketch | empty_facts())
        self.assertEqual(
            report, facts.Report(requests=4, resolved=2, missing=2, fallback=2, class_requests=3, classes=4)
        )
        self.assertEqual(
            printed,
            "[films] skip name=entities title=Elio (2025 film) cause=the wiki title has no wikidata item\n"
            "[films] skip name=entities title=Sketch (2025 film) cause=the wiki title has no wikidata item\n"
            f"[films] skip name=entities title={book} cause=the item Q134547777 is not a film\n"
            "[films] skip name=entities title=No Such Film (film) cause=the wiki title has no wikidata item\n"
            "[films] skip name=candidate cell=Elio (2025 film) title=Elio cause=the item Q533053 is not a film\n"
            "[films] skip name=candidate cell=Sketch (2025 film) title=Sketch cause=the item Q92279852 is not a film\n"
            "[films] step name=candidate cell=Elio (2025 film) title=Elio (film)\n"
            "[films] skip name=candidate cell=Sketch (2025 film) title=Sketch (2024 film)"
            " cause=the item Q130276120 has no publication date in 2024 to 2026\n"
            f"[films] step name=candidate cell={book} title={book} (film)\n"
            "[films] skip name=candidate cell=Sketch (2025 film)"
            " cause=no candidate title has an item that fits the group\n"
            "[films] skip name=candidate cell=No Such Film (film)"
            " cause=no candidate title has an item that fits the group\n"
            "[films] step name=candidate requests=3 rows=4 resolved=2 missing=2\n"
            "[films] step name=classes requests=3 classes=4\n"
            "[films] step name=entities requests=4 rows=4 resolved=2 missing=2\n"
            "[films] step name=labels requests=0 items=0 unlabeled=0\n",
        )
        self.assertEqual(
            [found.get("titles", found.get("ids"))[0].split("|") for found in map(query, replies.urls)],
            [
                ["Elio (2025 film)", "Sketch (2025 film)", book, "No Such Film (film)"],
                [LITERARY_WORK],
                ["Elio", "Sketch", "No Such Film"],
                [GIVEN_NAME, DISAMBIGUATION],
                [f"{title} ({suffix})" for title in ("Elio", "Sketch") for suffix in ("film", "2024 film")]
                + [f"{book} ({suffix})" for suffix in ("film", "2026 film", "2025 film")]
                + [f"No Such Film ({suffix})" for suffix in ("2025 film", "2024 film")],
                [ANIME_FILM],
                [
                    f"{title} (2025 {name})"
                    for title in ("Sketch", "No Such Film")
                    for name in ("American film", "British film", "animated film", "anime film")
                ],
            ],
        )

    def test_a_failed_candidate_request_stops_the_step(self):
        def flaky(url: str) -> bytes:
            if query(url)["titles"] == ["No Such Film"]:
                raise OSError("down")
            return json.dumps(ENTITIES).encode(UTF8)

        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(OSError):
            facts.resolve([MISSING_ROW], Replies(("titles=", flaky)))

    def test_a_catalog_imdb_or_rt_cell_wins_over_wikidata(self):
        override = row(
            title="Superman",
            group="film",
            released="2025-07-11",
            wiki="Superman (2025 film)",
            imdb="tt0000001",
            rt="superman_2026|s01",
        )
        with contextlib.redirect_stdout(io.StringIO()):
            resolved, _ = facts.resolve([override], Replies(("ids=", ids_for(PARENTS)), ("titles=", ENTITIES)))
        self.assertEqual((resolved[0]["imdb"], resolved[0]["rt"]), ("tt0000001", "superman_2026|s01"))

    def test_a_failed_request_stops_the_step(self):
        with self.assertRaises(OSError):
            facts.resolve([SUPERMAN_ROW], Replies(("titles=", urllib.error.URLError("down"))))


class Cache(unittest.TestCase):
    def cache(self, *ages: float) -> Path:
        temp = tempfile.TemporaryDirectory(prefix=TEMP_PREFIX)
        self.addCleanup(temp.cleanup)
        for age in ages:
            path = Path(temp.name) / f"file-{age}"
            path.write_bytes(b"x")
            stamp = NOW - age
            os.utime(path, (stamp, stamp))
        return Path(temp.name)

    def test_a_file_one_second_inside_the_lifetime_is_fresh_and_one_at_the_lifetime_is_not(self):
        self.assertEqual(config.CACHE_LIFETIME_SECONDS, LIFETIME)
        folder = self.cache(LIFETIME - 1, LIFETIME)
        inside, outside = (folder / f"file-{age}" for age in (LIFETIME - 1, LIFETIME))
        self.assertEqual(
            (facts.fresh(inside, NOW), facts.fresh(outside, NOW), facts.fresh(folder / "none", NOW)),
            (True, False, False),
        )

    def test_purge_deletes_only_the_expired_files_and_counts_them(self):
        folder = self.cache(LIFETIME - 1, LIFETIME, LIFETIME + 5)
        self.assertEqual(facts.purge(folder, NOW), 2)
        self.assertEqual(sorted(path.name for path in folder.iterdir()), [f"file-{LIFETIME - 1}"])

    def test_store_writes_the_bytes_and_leaves_no_temporary_file(self):
        folder = self.cache()
        facts.store(folder / "page.html", b"<html>")
        self.assertEqual([path.name for path in folder.iterdir()], ["page.html"])
        self.assertEqual((folder / "page.html").read_bytes(), b"<html>")


class Fetch(unittest.TestCase):
    def test_fetch_sends_the_user_agent_with_the_timeout(self):
        answer = mock.MagicMock()
        answer.__enter__.return_value = answer
        answer.read.return_value = b"payload"
        with mock.patch.object(urllib.request, "urlopen", return_value=answer) as opened:
            self.assertEqual(facts.fetch("https://example.org/x"), b"payload")
        request = opened.call_args.args[0]
        self.assertEqual(request.full_url, "https://example.org/x")
        self.assertEqual(request.get_header("User-agent"), "Mozilla/5.0 (compatible; python-urllib)")
        self.assertEqual(opened.call_args.kwargs, {"timeout": 30})


class Retry(unittest.TestCase):
    def fetch(self, *answers: object) -> tuple[object, list[mock._Call], list[mock._Call], str]:
        out = io.StringIO()
        with (
            mock.patch.object(facts.time, "sleep") as slept,
            mock.patch.object(urllib.request, "urlopen", side_effect=list(answers)) as opened,
            contextlib.redirect_stdout(out),
        ):
            try:
                result: object = facts.fetch(URL)
            except urllib.error.HTTPError as error:
                result = error
        return result, opened.call_args_list, slept.call_args_list, out.getvalue()

    def test_a_limited_answer_is_tried_again_after_the_asked_wait(self):
        result, calls, waits, printed = self.fetch(limited("2"), io.BytesIO(PAYLOAD))
        self.assertEqual((result, len(calls)), (PAYLOAD, 2))
        self.assertEqual(waits, [mock.call(2)])
        self.assertEqual(printed, "[films] step name=retry attempt=1 wait=2 status=429 host=example.org\n")

    def test_an_unavailable_service_is_tried_again_after_the_asked_wait(self):
        result, calls, waits, printed = self.fetch(status(UNAVAILABLE, "Service Unavailable", "3"), io.BytesIO(PAYLOAD))
        self.assertEqual((result, len(calls)), (PAYLOAD, 2))
        self.assertEqual(waits, [mock.call(3)])
        self.assertEqual(printed, "[films] step name=retry attempt=1 wait=3 status=503 host=example.org\n")

    def test_a_missing_or_malformed_header_waits_1_second(self):
        for wait in (None, "", "Fri, 01 Jan 2027 17:00:00 GMT", "2.5"):
            with self.subTest(wait=wait):
                result, calls, waits, _ = self.fetch(limited(wait), io.BytesIO(PAYLOAD))
                self.assertEqual((result, len(calls)), (PAYLOAD, 2))
                self.assertEqual(waits, [mock.call(1)])

    def test_a_wait_of_0_seconds_is_honored(self):
        result, calls, waits, _ = self.fetch(limited("0"), io.BytesIO(PAYLOAD))
        self.assertEqual((result, len(calls)), (PAYLOAD, 2))
        self.assertEqual(waits, [mock.call(0)])

    def test_the_wait_stops_at_60_seconds(self):
        result, calls, waits, _ = self.fetch(limited("60"), io.BytesIO(PAYLOAD))
        self.assertEqual((result, len(calls)), (PAYLOAD, 2))
        self.assertEqual(waits, [mock.call(60)])
        for wait in ("61", "-1"):
            with self.subTest(wait=wait):
                result, calls, waits, printed = self.fetch(limited(wait))
                self.assertEqual((result.code, len(calls), waits, printed), (LIMITED, 1, [], ""))

    def test_other_errors_are_not_tried_again(self):
        result, calls, waits, printed = self.fetch(status(NOT_FOUND, "Not Found", "1"))
        self.assertEqual((result.code, len(calls), waits, printed), (NOT_FOUND, 1, [], ""))

    def test_the_last_attempt_is_the_6th(self):
        result, calls, waits, printed = self.fetch(*[limited("1")] * 6)
        self.assertEqual((result.code, len(calls), len(waits)), (LIMITED, 6, 5))
        self.assertEqual(printed.count("name=retry"), 5)
        self.assertIn("[films] step name=retry attempt=5 wait=1 status=429 host=example.org\n", printed)
        result, calls, waits, _ = self.fetch(*[limited("1")] * 5, io.BytesIO(PAYLOAD))
        self.assertEqual((result, len(calls), len(waits)), (PAYLOAD, 6, 5))

    def test_every_limited_answer_is_closed_and_sets_its_own_wait(self):
        first = urllib.error.HTTPError(URL, LIMITED, "Too Many Requests", {RETRY_AFTER: "1"}, None)
        second = urllib.error.HTTPError(URL, LIMITED, "Too Many Requests", {RETRY_AFTER: "3"}, None)
        self.addCleanup(first.close)
        self.addCleanup(second.close)
        self.assertFalse(first.closed or second.closed)
        result, calls, waits, _ = self.fetch(first, second, io.BytesIO(PAYLOAD))
        self.assertEqual((result, len(calls)), (PAYLOAD, 3))
        self.assertEqual(waits, [mock.call(1), mock.call(3)])
        self.assertTrue(first.closed and second.closed)


class Main(unittest.TestCase):
    def catalog(self, content: str) -> Path:
        temp = tempfile.TemporaryDirectory(prefix=TEMP_PREFIX)
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name) / "catalog"
        folder.mkdir()
        (folder / "films.tsv").write_bytes(content.encode(UTF8))
        return folder

    def test_main_resolves_the_catalog_and_writes_the_facts_tsv_with_the_title_that_resolved(self):
        rows = (
            "Superman\t\tfilm\t2025-07-11\tWarner Bros.\tSci-Fi\tSuperman (2025 film)\t\t\t\tok\t\n"
            "Elio\t\tanimated_film\t2025-06-20\tDisney\tSci-Fi\tElio (2025 film)\t\t\t\tok\t\n"
            "Tron: Ares\t\tfilm\t2026-12-31\tDisney\tSci-Fi\tTron: Ares\t\t\t\tout\tdelayed\n"
        )
        folder = self.catalog(CATALOG_HEADER + rows)
        out = Path(folder.parent) / "nested" / "facts.tsv"
        replies = Replies(("ids=", ids_for(PARENTS)), ("titles=", ENTITIES))
        with mock.patch.object(facts, "fetch", replies):
            code, printed, errors = run_main("--catalog", str(folder), "--out", str(out))
        self.assertEqual(code, EXIT_OK, errors)
        self.assertEqual(
            out.read_bytes(),
            (
                FACTS_HEADER + "Superman\t\tfilm\t2025-07-11\tWarner Bros.\tSci-Fi\t"
                "Superman (2025 film)\ttt5950044\tsuperman_2025\t\tok\t"
                + "\tQ116547790\t\t2025-07-11,2025-07-10,2025-07-09\tUnited States\t\t129\t225000000\t"
                "DC Studios,Warner Bros. Entertainment,InterCom\n"
                + "Elio\t\tanimated_film\t2025-06-20\tDisney\tSci-Fi\tElio (2025 film)\ttt4900148\t\t\tok\t"
                "\tQ113879962\tElio (film)\t2025-06-20\t\t\t\t\t\n"
                + "Tron: Ares\t\tfilm\t2026-12-31\tDisney\tSci-Fi\tTron: Ares\t\t\t\tout\tdelayed\t\t\t\t\t\t\t\t\n"
            ).encode(UTF8),
        )
        self.assertEqual(
            printed,
            f"[films] entry name=films.facts argv=--catalog {folder} --out {out}\n"
            "[films] step name=catalog files=1 rows=3 out=1\n"
            "[films] skip name=entities title=Elio (2025 film) cause=the wiki title has no wikidata item\n"
            "[films] skip name=candidate cell=Elio (2025 film) title=Elio cause=the item Q533053 is not a film\n"
            "[films] step name=candidate cell=Elio (2025 film) title=Elio (film)\n"
            "[films] step name=candidate requests=2 rows=1 resolved=1 missing=0\n"
            "[films] step name=classes requests=1 classes=1\n"
            "[films] step name=entities requests=3 rows=3 resolved=2 missing=0\n"
            "[films] step name=labels requests=1 items=4 unlabeled=0\n"
            f"[films] step name=write file={out.as_posix()} rows=3\n"
            f"[films] exit name=films.facts ok rows=3 resolved=2 missing=0 file={out.as_posix()}\n",
        )
        self.assertEqual(errors, "")

    def test_a_failed_request_exits_1_with_the_cause_on_stderr(self):
        folder = self.catalog(
            CATALOG_HEADER + "Superman\t\tfilm\t2025-07-11\tWarner Bros.\tSci-Fi\tSuperman (2025 film)\t\t\t\tok\t\n"
        )
        out = Path(folder.parent) / "facts.tsv"
        down = urllib.error.HTTPError(WIKIDATA, 404, "Not Found", None, None)
        down.close()
        with mock.patch.object(facts, "fetch", Replies(("titles=", down))):
            code, printed, errors = run_main("--catalog", str(folder), "--out", str(out))
        self.assertEqual(code, EXIT_FAIL)
        self.assertEqual(printed.count("\n"), 2)
        self.assertIn("[films] fail name=films.facts HTTPError: HTTP Error 404: Not Found\n", errors)
        self.assertIn("[films] exit name=films.facts fail code=1\n", errors)
        self.assertFalse(out.exists())

    def test_a_limited_request_that_clears_leaves_the_output_unchanged(self):
        folder = self.catalog(
            CATALOG_HEADER + "Superman\t\tfilm\t2025-07-11\tWarner Bros.\tSci-Fi\tSuperman (2025 film)\t\t\t\tok\t\n"
        )
        out = Path(folder.parent) / "facts.tsv"
        rules = (("ids=", LABELS), ("titles=", ENTITIES))
        with (
            mock.patch.object(facts.time, "sleep"),
            mock.patch.object(urllib.request, "urlopen", Opens(2, *rules)),
        ):
            code, printed, errors = run_main("--catalog", str(folder), "--out", str(out))
        self.assertEqual((code, errors), (EXIT_OK, ""))
        self.assertIn(
            "[films] step name=retry attempt=1 wait=2 status=429 host=www.wikidata.org\n"
            "[films] step name=retry attempt=2 wait=2 status=429 host=www.wikidata.org\n",
            printed,
        )
        self.assertIn("\ttt5950044\tsuperman_2025\t", out.read_text(UTF8))

    def test_a_limited_request_that_never_clears_exits_1_with_the_cause_on_stderr(self):
        folder = self.catalog(
            CATALOG_HEADER + "Superman\t\tfilm\t2025-07-11\tWarner Bros.\tSci-Fi\tSuperman (2025 film)\t\t\t\tok\t\n"
        )
        out = Path(folder.parent) / "facts.tsv"
        opens = Opens(99, ("ids=", LABELS), ("titles=", ENTITIES))
        with mock.patch.object(facts.time, "sleep"), mock.patch.object(urllib.request, "urlopen", opens):
            code, printed, errors = run_main("--catalog", str(folder), "--out", str(out))
        self.assertEqual((code, len(opens.urls)), (EXIT_FAIL, 6))
        self.assertEqual(printed.count("name=retry"), 5)
        self.assertIn("[films] fail name=films.facts HTTPError: HTTP Error 429: Too Many Requests\n", errors)
        self.assertIn("[films] exit name=films.facts fail code=1\n", errors)
        self.assertFalse(out.exists())

    def test_a_bad_catalog_row_exits_1_with_the_row_and_the_cause(self):
        folder = self.catalog(CATALOG_HEADER + "\t\tfilm\t2025-07-11\tWarner Bros.\tSci-Fi\tElio (film)\t\t\t\tok\t\n")
        with mock.patch.object(facts, "fetch", Replies()):
            code, _, errors = run_main("--catalog", str(folder), "--out", str(Path(folder.parent) / "facts.tsv"))
        self.assertEqual(code, EXIT_FAIL)
        self.assertIn(
            f"[films] fail name=films.facts file={(folder / 'films.tsv').as_posix()}"
            " row=2 cause=the title cell is empty\n",
            errors,
        )


if __name__ == "__main__":
    unittest.main()
