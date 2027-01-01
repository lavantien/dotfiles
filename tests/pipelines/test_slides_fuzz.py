import random
import shutil
import tempfile
import unittest
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

from pipelines import slides
from pipelines.slides import PictureError, PlanError

DRAWS = 8000
SEED = 20270102
SHARE = 20
WORKERS = 4
PICTURE = "picture.png"
PIXELS = (4, 2)
PNG_FORMAT = "PNG"
KINDS = ("title", "section", "bullets", "columns", "table", "picture")
LINE_LIMIT = 7
ITEM_LIMIT = 15
ROW_LIMIT = 12
COLUMN_LIMIT = 5
COLUMN_ITEM_LIMIT = 13
LIMITS = {
    "title": (("lines", LINE_LIMIT),),
    "section": (),
    "bullets": (("items", ITEM_LIMIT),),
    "table": (("rows", ROW_LIMIT),),
    "picture": (),
}
KEYS = ("kind", "title", "subtitle", "lines", "items", "columns", "heading", "rows", "path", "caption")
ODD_KEYS = ("Kind", "TITLE", "it ems", "kind ", "", "\x00", "γ")
JUNK = (
    None,
    True,
    False,
    0,
    1,
    -1,
    3.5,
    float("nan"),
    7**30,
    "",
    " ",
    "\t\n",
    "text",
    "γ",
    "\x00",
    "a\x00b",
    "\ud800",
    "x" * 300,
    [],
    [""],
    ["a"],
    [None],
    [[]],
    {},
    {"a": 1},
    {"kind": "x"},
    set(),
    object(),
)
WORDS = ("Alpha", "Beta", "γ", "A B", "Line")
MISSING_PATHS = (
    "missing.png",
    "PICTURE.PNG",
    "picture.png ",
    "picture.png.",
    "NUL",
    "CON",
    "aux.txt",
    "a\x00b",
    "\ud800.png",
    "a" * 300 + ".png",
    "..",
    "*",
    "sub/picture.png",
    "sub\\..\\picture.png",
    "/picture.png",
    "C:picture.png",
)
KIND_SHARE = 0.5
DELETE_SHARE = 0.3
CLEAN_SHARE = 0.75
OBJECT_SHARE = 0.3
FOUND_SHARE = 0.4
RELATIVE_SHARE = 0.5

type Step = Callable[[random.Random, list], tuple[object, int]]
type Steps = Callable[[Path], Step]
type Judge = Callable[[object, object, int, Path, str], None]
type Make = Callable[[random.Random, dict], object]


def valid_plan() -> list[dict]:
    return [
        {"kind": "title", "title": "Deck title", "subtitle": "Subtitle", "lines": ["Line one", "Line two"]},
        {"kind": "section", "title": "Section one"},
        {"kind": "bullets", "title": "Bullets", "items": ["First", "Second", "Third"]},
        {
            "kind": "columns",
            "title": "Columns",
            "columns": [
                {"heading": "Left", "items": ["Alpha", "Beta"]},
                {"heading": "Right", "items": ["Gamma", "Delta"]},
            ],
        },
        {"kind": "table", "title": "Table", "rows": [["Name", "Count"], ["A", "1"], ["B", ""]]},
        {"kind": "picture", "title": "Picture", "path": PICTURE, "caption": "A caption"},
    ]


def junk(rng: random.Random) -> object:
    return JUNK[rng.randrange(len(JUNK))]


def text(rng: random.Random) -> str:
    return WORDS[rng.randrange(len(WORDS))] + str(rng.randint(0, 99))


def dict_indexes(plan: list) -> list[int]:
    return [index for index, slide in enumerate(plan) if isinstance(slide, dict)]


def containers(value: object) -> list[dict | list]:
    found = []
    if isinstance(value, dict):
        found.append(value)
        found.extend(part for item in value.values() for part in containers(item))
    elif isinstance(value, list):
        found.append(value)
        found.extend(part for item in value for part in containers(item))
    return found


def drop_key(rng: random.Random, plan: list) -> tuple[list, int]:
    index = rng.choice(dict_indexes(plan))
    slide = plan[index]
    del slide[rng.choice(list(slide))]
    return plan, index + 1


def set_key(rng: random.Random, plan: list) -> tuple[list, int]:
    index = rng.choice(dict_indexes(plan))
    key = rng.choice(KEYS + ODD_KEYS)
    other_kind = key == "kind" and rng.random() < KIND_SHARE
    plan[index][key] = rng.choice(KINDS) if other_kind else junk(rng)
    return plan, index + 1


def replace(rng: random.Random, plan: list) -> tuple[list, int]:
    index = rng.randrange(len(plan))
    plan[index] = junk(rng)
    return plan, index + 1


def swap(rng: random.Random, plan: list) -> tuple[list, int]:
    first, second = rng.randrange(len(plan)), rng.randrange(len(plan))
    plan[first], plan[second] = plan[second], plan[first]
    return plan, first + 1


def poke(rng: random.Random, plan: list) -> tuple[list, int]:
    index = rng.choice(dict_indexes(plan))
    holder = rng.choice(containers(plan[index]))
    if isinstance(holder, dict):
        if rng.random() < DELETE_SHARE and holder:
            del holder[rng.choice(list(holder))]
        else:
            holder[rng.choice(KEYS + ODD_KEYS)] = junk(rng)
    elif rng.random() < DELETE_SHARE and holder:
        holder.pop(rng.randrange(len(holder)))
    else:
        holder.insert(rng.randrange(len(holder) + 1), junk(rng))
    return plan, index + 1


def word(rng: random.Random, slide: dict) -> str:
    return text(rng)


def row(rng: random.Random, slide: dict) -> list[str]:
    return [text(rng)] * len(slide["rows"][0])


def column(rng: random.Random, slide: dict) -> dict:
    return {"heading": text(rng), "items": [text(rng)]}


def grow(rng: random.Random, plan: list) -> tuple[list, int]:
    index = rng.choice(dict_indexes(plan))
    slide = plan[index]
    targets = {
        "title": [("lines", LINE_LIMIT, word)],
        "bullets": [("items", ITEM_LIMIT, word)],
        "table": [("rows", ROW_LIMIT, row)],
        "columns": [("columns", COLUMN_LIMIT, column), ("items", COLUMN_ITEM_LIMIT, word)],
    }
    kind = slide["kind"]
    if kind not in targets:
        return plan, index + 1
    key, limit, make = rng.choice(targets[kind])
    if kind == "columns" and key == "items":
        holder = slide["columns"][rng.randrange(len(slide["columns"]))]["items"]
    else:
        holder = slide.setdefault(key, [])
    counts = (0, 1, limit - 1, limit, limit + 1, limit + 2, rng.randint(0, limit + 3))
    holder[:] = [make(rng, slide) if rng.random() < CLEAN_SHARE else junk(rng) for _ in range(rng.choice(counts))]
    return plan, index + 1


def mutate(rng: random.Random, plan: list) -> tuple[list, int]:
    return rng.choice((drop_key, set_key, replace, swap, poke, grow))(rng, plan)


def whole(rng: random.Random, plan: list) -> tuple[object, int]:
    if rng.random() < OBJECT_SHARE:
        drawn = junk(rng)
        return drawn, 1 if isinstance(drawn, list) and drawn else 0
    drawn, touched = [], 0
    for index in range(rng.randint(0, 8)):
        if rng.random() < CLEAN_SHARE:
            drawn.append(rng.choice(valid_plan()))
        else:
            drawn.append(junk(rng))
            touched = touched or index + 1
    return drawn, touched


def repath(base: Path) -> Step:
    def step(rng: random.Random, plan: list) -> tuple[list, int]:
        if rng.random() < FOUND_SHARE:
            plan[5]["path"] = PICTURE if rng.random() < RELATIVE_SHARE else str(base / PICTURE)
        else:
            plan[5]["path"] = rng.choice(MISSING_PATHS)
        return plan, 6

    return step


def fixed(step: Step) -> Steps:
    return lambda base: step


def exists(path: Path | None) -> bool:
    if path is None:
        return False
    try:
        return path.is_file()
    except OSError, ValueError:
        return False


def resolved(drawn: object, base: Path) -> Path | None:
    if not isinstance(drawn, str) or not drawn.strip():
        return None
    path = Path(drawn)
    return path if path.is_absolute() else base / path


def counted(slide: dict) -> list[tuple[int, int]]:
    kind = slide["kind"]
    if kind == "columns":
        limits = [(len(slide["columns"]), COLUMN_LIMIT)]
        return limits + [(len(block["items"]), COLUMN_ITEM_LIMIT) for block in slide["columns"]]
    return [(len(slide[key]), limit) for key, limit in LIMITS[kind] if key in slide]


class SlidesFuzzCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.picture = Path(self.temp.name) / PICTURE
        Image.new("RGB", PIXELS, "white").save(self.picture, format=PNG_FORMAT)

    def fuzz(self, steps: Steps, judge: Judge) -> None:
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            jobs = [pool.submit(self.worker, steps, judge, index) for index in range(WORKERS)]
            outcomes = [job.result() for job in jobs]
        accepted = sum(taken for taken, _ in outcomes)
        refused = sum(lost for _, lost in outcomes)
        self.assertGreaterEqual(refused, DRAWS // SHARE, "too few draws were refused")
        self.assertGreaterEqual(accepted, DRAWS // SHARE, "too few draws were accepted")

    def worker(self, steps: Steps, judge: Judge, index: int) -> tuple[int, int]:
        rng = random.Random(SEED + index)
        base = Path(self.temp.name) / f"plan-{index}"
        base.mkdir()
        shutil.copyfile(self.picture, base / PICTURE)
        step = steps(base)
        plan: object = valid_plan()
        accepted, refused = 0, 0
        for draw_number in range(DRAWS // WORKERS):
            plan, touched = step(rng, plan)
            place = f"worker {index} draw {draw_number} touched={touched} plan={plan!r:.400}"
            try:
                outcome: object = slides.checked_slides(plan, base)
            except PlanError as error:
                outcome = error
            except Exception as error:
                raise AssertionError(f"{place} raised {type(error).__name__}: {error}") from error
            judge(outcome, plan, touched, base, place)
            if isinstance(outcome, PlanError):
                refused += 1
                plan = valid_plan()
            else:
                accepted += 1
        return accepted, refused

    def check_accepted(self, checked: object, place: str) -> None:
        self.assertIsInstance(checked, list, place)
        for slide in checked:
            self.assertIn(slide["kind"], KINDS, place)
            self.assertIsInstance(slide["title"], str, place)
            self.assertTrue(slide["title"].strip(), place)
            for count, limit in counted(slide):
                self.assertLessEqual(count, limit, place)
            if slide["kind"] == "picture":
                self.assertTrue(Path(slide["path"]).is_file(), place)

    def judge_change(self, outcome: object, plan: object, touched: int, base: Path, place: str) -> None:
        if not isinstance(outcome, PlanError):
            self.check_accepted(outcome, place)
            return
        error = outcome
        self.assertIsInstance(error.number, int, place)
        self.assertEqual(error.number, touched, f"{place} blames slide {error.number}: {error}")
        self.assertIsInstance(error.cause, str, place)
        self.assertTrue(error.cause, place)
        who = f"slide {touched}" if touched else "the plan"
        self.assertEqual(str(error), f"{who} {error.cause}", place)
        self.assertEqual(isinstance(error, PictureError), error.cause.startswith("names "), place)
        if touched:
            self.assertLessEqual(touched, len(plan), place)

    def judge_path(self, outcome: object, plan: object, touched: int, base: Path, place: str) -> None:
        self.assertEqual(touched, 6, place)
        candidate = resolved(plan[5]["path"], base)
        if exists(candidate):
            self.assertNotIsInstance(outcome, PlanError, f"{place} refused an existing picture: {outcome}")
            self.assertEqual(Path(outcome[5]["path"]), candidate, place)
        elif candidate is not None:
            self.assertIsInstance(outcome, PictureError, f"{place} accepted a missing picture {candidate!s}")
            self.assertEqual(str(outcome), f"slide 6 names {candidate}, which is not a file", place)
        else:
            self.assertIsInstance(outcome, PlanError, place)
            self.assertNotIsInstance(outcome, PictureError, place)

    def test_a_change_to_one_slide_blames_that_slide_or_passes(self):
        self.fuzz(fixed(mutate), self.judge_change)

    def test_a_whole_plan_of_mixed_slides_blames_the_first_bad_slide_or_passes(self):
        self.fuzz(fixed(whole), self.judge_change)

    def test_a_picture_path_passes_only_when_a_file_answers_it(self):
        self.fuzz(repath, self.judge_path)


if __name__ == "__main__":
    unittest.main()
