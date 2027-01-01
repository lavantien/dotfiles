import copy
import random
import unittest
from pathlib import Path

from pipelines import pictures

SEED = 20270101
DRAWS = 10000
PIXEL_MAX = 6000
SMALL_MAX = 20
LOW_SIDES = (0, -1, -4000)
EDGES = (1, 2, 9, 10, 100, 1000, 5999, 6000)
EXTENSIONS = ("png", "jpeg", "gif", "bmp", "emf", "wmf", "svg", "tiff")
STEM_PIECES = ("deck", "slides", "s01", "-s02-", "1.png", " ", "-", "_", "x" * 60, ".", "đ", "nhóm", "図", "é")
NUMBERS = (1, 9, 10, 99, 100, 101, 999, 1000, 10000)
INDEXES = (1, 9, 10, 99, 100)
PATH = Path("plan.py")
KINDS = ("bar", "line")
CHART_KEYS = ("kind", "title", "labels", "series")
SERIES_KEYS = ("name", "values")
LABELS_MAX = 12
SERIES_MAX = 5
CHARTS_MAX = 4
CHANCE_OF_LABEL = 0.5
SHIFT_UP = 2
HUGE = 10**12
JUNK = (
    None,
    True,
    False,
    0,
    7,
    -5,
    3.5,
    float("nan"),
    "",
    "bar",
    "text",
    [],
    [1],
    {},
    {"a": 1},
    (),
    set(),
    b"x",
    object(),
)
NON_TEXT = (None, True, False, 0, 7, -5, 3.5, float("nan"), [], [1], {}, {"a": 1}, (), set(), b"x")
NON_LABEL = (True, False, 0, 7, -5, 3.5, float("nan"), [], [1], {}, {"a": 1}, (), set(), b"x")
NON_LIST = (None, True, False, 0, "2", "", {}, (), set(), b"x", 3.5)
NON_DICT = (None, True, False, 0, "bar", "", [], [1], {}, (), set(), b"x", 3.5)
NON_NUMBER = (None, True, False, "2", "", [], [1], {}, (), float("nan"), float("inf"), float("-inf"), 1j)


def side(rng: random.Random) -> int:
    return rng.choice((rng.randint(1, SMALL_MAX), rng.randint(1, PIXEL_MAX), rng.choice(EDGES)))


def sizes(rng: random.Random):
    for _ in range(DRAWS):
        yield side(rng), side(rng), side(rng), side(rng)


def stem(rng: random.Random) -> str:
    return "".join(rng.choice(STEM_PIECES) for _ in range(rng.randint(1, 6)))


def number(rng: random.Random) -> float:
    return rng.choice((rng.randint(-1000, 1000), rng.uniform(-HUGE, HUGE), 0, -0.5, HUGE))


def valid_chart(rng: random.Random, index: int) -> dict:
    labels = [f"L{rng.randint(0, 99)}" for _ in range(rng.randint(1, LABELS_MAX))]
    series = [
        {"name": f"S{item}", "values": [number(rng) for _ in labels]} for item in range(rng.randint(1, SERIES_MAX))
    ]
    chart = {"kind": rng.choice(KINDS), "title": f"Chart {index}", "labels": labels, "series": series}
    if rng.random() < CHANCE_OF_LABEL:
        chart["ylabel"] = f"Y {index}"
    return chart


def valid_plan(rng: random.Random) -> list:
    return [valid_chart(rng, index) for index in range(rng.randint(1, CHARTS_MAX))]


def drop_charts(rng, plan, chart, series):
    del plan[:]


def replace_chart(rng, plan, chart, series):
    plan[plan.index(chart)] = rng.choice(NON_DICT)


def drop_chart_key(rng, plan, chart, series):
    del chart[rng.choice(CHART_KEYS)]


def break_kind(rng, plan, chart, series):
    chart["kind"] = rng.choice(NON_TEXT)


def break_title(rng, plan, chart, series):
    chart["title"] = rng.choice(NON_TEXT)


def break_labels(rng, plan, chart, series):
    chart["labels"] = rng.choice(NON_TEXT)


def break_ylabel(rng, plan, chart, series):
    chart["ylabel"] = rng.choice(NON_LABEL)


def break_series(rng, plan, chart, series):
    chart["series"] = rng.choice(NON_TEXT)


def replace_series(rng, plan, chart, series):
    chart["series"][chart["series"].index(series)] = rng.choice(NON_DICT)


def drop_series_key(rng, plan, chart, series):
    del series[rng.choice(SERIES_KEYS)]


def break_name(rng, plan, chart, series):
    series["name"] = rng.choice(NON_TEXT)


def break_values(rng, plan, chart, series):
    series["values"] = rng.choice(NON_LIST)


def empty_values(rng, plan, chart, series):
    series["values"].clear()


def shift_count(rng, plan, chart, series):
    if rng.randrange(SHIFT_UP):
        series["values"].append(11)
    else:
        series["values"].pop()


def break_value(rng, plan, chart, series):
    series["values"][rng.randrange(len(series["values"]))] = rng.choice(NON_NUMBER)


DAMAGES = (
    drop_charts,
    replace_chart,
    drop_chart_key,
    break_kind,
    break_title,
    break_labels,
    break_ylabel,
    break_series,
    replace_series,
    drop_series_key,
    break_name,
    break_values,
    empty_values,
    shift_count,
    break_value,
)


def check_size(case: unittest.TestCase, width: int, height: int, box_width: int, box_height: int) -> None:
    fitted = pictures.fitted_size(width, height, box_width, box_height)
    source = (width, height, box_width, box_height)
    case.assertTrue(1 <= fitted[0] <= min(width, box_width), (source, fitted))
    case.assertTrue(1 <= fitted[1] <= min(height, box_height), (source, fitted))
    if fitted == (width, height):
        return
    case.assertTrue(fitted[0] == box_width or fitted[1] == box_height, (source, fitted))
    error = abs(fitted[0] * height - fitted[1] * width) * 2
    case.assertLessEqual(error, width + height + 2 * max(width, height), (source, fitted))


class FittedSizeFuzz(unittest.TestCase):
    def test_a_random_size_fits_inside_the_box_never_grows_and_keeps_its_ratio(self):
        for size in sizes(random.Random(SEED)):
            check_size(self, *size)

    def test_a_picture_1_pixel_around_the_box_edge_follows_the_same_rules(self):
        for box_width, box_height in ((1, 1), (2, 3), (1000, 1000)):
            for width in {max(1, box_width - 1), box_width, box_width + 1, 2 * box_width}:
                for height in {max(1, box_height - 1), box_height, box_height + 1, 2 * box_height}:
                    check_size(self, width, height, box_width, box_height)

    def test_a_picture_or_box_side_below_1_pixel_is_refused_without_a_crash(self):
        sources = [(low, 4000) for low in LOW_SIDES] + [(4000, low) for low in LOW_SIDES] + [(4000, 3000)]
        boxes = [(low, value) for low in LOW_SIDES for value in (0, 1, 5, 4000)]
        boxes += [(value, low) for low in LOW_SIDES for value in (0, 1, 5, 4000)]
        for size in sources:
            for box in boxes:
                with self.subTest(size=size, box=box), self.assertRaises(ValueError):
                    pictures.fitted_size(*size, *box)


class FileNameFuzz(unittest.TestCase):
    def test_a_random_file_name_reads_back_into_its_parts(self):
        rng = random.Random(SEED)
        for _ in range(DRAWS):
            name_stem = stem(rng)
            number = rng.choice((*NUMBERS, rng.randint(1, 99999)))
            index = rng.choice((*INDEXES, rng.randint(1, 999)))
            ext = rng.choice(EXTENSIONS)
            name = pictures.file_name(name_stem, number, index, ext)
            head, dot, tail = name.rpartition(".")
            parts = (name_stem, number, index, ext, name)
            end = f"-s{number:02d}-{index}"
            self.assertEqual((dot, tail), (".", ext), parts)
            self.assertTrue(head.endswith(end), parts)
            self.assertEqual(head[: -len(end)], name_stem, parts)


class ChartPlanFuzz(unittest.TestCase):
    def test_a_random_valid_plan_passes_unchanged_without_a_copy_of_its_charts(self):
        rng = random.Random(SEED)
        for _ in range(DRAWS):
            plan = valid_plan(rng)
            before = copy.deepcopy(plan)
            checked = pictures.checked_charts(plan, PATH)
            self.assertTrue(checked == before and all(a is b for a, b in zip(checked, plan, strict=True)), plan)

    def test_a_random_damage_to_a_valid_plan_is_refused_and_never_raises_another_error(self):
        rng = random.Random(SEED)
        for _ in range(DRAWS):
            plan = valid_plan(rng)
            chart = rng.choice(plan)
            series = rng.choice(chart["series"])
            damage = rng.choice(DAMAGES)
            case = f"{damage.__name__} on {plan!r}"
            with self.assertRaises(ValueError, msg=case):
                damage(rng, plan, chart, series)
                pictures.checked_charts(plan, PATH)

    def test_a_junk_plan_is_refused_and_never_raises_another_error(self):
        for junk in (
            *JUNK,
            [None],
            [[1]],
            [{"kind": "pie"}],
            [{"kind": "bar", "title": "T", "labels": [], "series": []}],
        ):
            with self.subTest(junk=junk), self.assertRaises(ValueError):
                pictures.checked_charts(junk, PATH)


if __name__ == "__main__":
    unittest.main()
