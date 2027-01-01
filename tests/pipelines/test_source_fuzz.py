import io
import random
import tempfile
import unittest
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

from pipelines import source
from pipelines.source import Figure, Heading, Listing, PageBreak, Paragraph, Run, SourceError, Table

DRAWS = 5000
SEED = 20270101
SHARE = 20
WORKERS = 4
COVER = "cover.md"
REFERENCES = "references.md"
FIRST = "sections/01.md"
TABLE_FILE = "data.csv"
CODE_FILE = "run.py"
PICTURE_FILE = "chart.png"
PNG_FORMAT = "PNG"
TEXT_FILES = (COVER, REFERENCES, FIRST)
BYTE_NAMES = (*TEXT_FILES, TABLE_FILE, CODE_FILE)
MARKED_FILES = (TABLE_FILE, CODE_FILE)
SAFE_SECTION = "# H\n\nText [@a].\n"
SAFE: dict[str, str] = {
    COVER: "title: T\n",
    REFERENCES: "- a: A\n",
    FIRST: SAFE_SECTION,
    TABLE_FILE: "a,b\n1,2\n",
    CODE_FILE: "def main():\n    return 1\n",
}
MARKED_SECTION = "\\table{data.csv|Table}\n\\code{run.py|main|Code}\n"
SCAFFOLDS = {
    COVER: b"title: @\n",
    REFERENCES: b"- a: @\n",
    FIRST: b"# H\n\nText @ [@a].\n",
}
PLACEHOLDER = b"@"
INVALID = frozenset(chr(code) for code in (*range(0x09), 0x0B, 0x0C, *range(0x0E, 0x20), 0xFFFE, 0xFFFF))
FRAGMENTS = (
    "# ",
    "## ",
    "### ",
    "#### ",
    "\\newpage",
    "\\figure{",
    "\\table{",
    "\\code{",
    "\\audio{",
    "}",
    "{",
    "|",
    "[@",
    "]",
    ",@",
    "**",
    '"',
    ":",
    ": ",
    "- ",
    "@a",
    "a",
    "b",
    "key",
    "Text",
    " ",
    "\t",
    "\u200b",
    "\N{FULLWIDTH REVERSE SOLIDUS}",
    "\ufffd",
    "é",
    "\N{CJK UNIFIED IDEOGRAPH-4E2D}",
    "data.csv",
    "run.py",
    "chart.png",
    "../",
)
JUNK = (
    "[]{}\\:|\"*#@-,.`'()<>!?/=+_%~^&;$\t\r\u200b\u200d\u00ad\ufeff\uff3c\uff0d\ufffd\u3000"
    "\x00\x01\x07\x08\x0b\x0c\x1f\x7f\u0085\u2028\ufffe\uffff"
)
LONG_UNITS = ("a", "[@", "**", '"', "\u200b", "|", "\\table{x", "[@a,@")
SAFE_BLOCKS: tuple[Callable[[str], list[str]], ...] = (
    lambda n: [f"# H {n}"],
    lambda n: [f"## H {n}"],
    lambda n: [f"### H {n}"],
    lambda n: [f"Text {n} [@a]."],
    lambda n: ['Say "yes" **now** [@a], then [@a,@a].'],
    lambda n: [f"Line one {n}", "line two"],
    lambda n: [f"\\figure{{chart.png|Chart {n}}}"],
    lambda n: ["\\table{data.csv|Table}"],
    lambda n: ["\\code{run.py|main|Code}"],
    lambda n: ["\\code{run.py||Whole file}"],
    lambda n: ["\\newpage", f"# H {n}"],
    lambda n: [""],
    lambda n: ["\t "],
    lambda n: ["\u200b\u200d"],
)
SAFE_COVER_LINES = ("title: T {}", "author: A", "subtitle:", "logo:", "logo: logo.png", "line: {}", "")
SAFE_REFERENCE_LINES = ("- a: A {}", '- a: B, "T", **b**', "a: no bullet", "# Notes", "")
ODD_WEIGHTS = (5, 5, 1)
BYTE_UNITS = (
    b"abcxyz",
    b"0129",
    b" ",
    b"-",
    b",",
    b":",
    b": ",
    b"@a",
    b"[@",
    b"]",
    b"[a-z]",
    b"\\table{",
    b"}",
    b"|",
    b'"',
    b"**",
    b"\n",
    b"\t",
    b"# ",
    b"- ",
    b"def main():\n",
    b"a,b\n",
)
BYTE_ROLLS = (0.8, 0.82)
QUIET_UNITS = tuple(unit for unit in BYTE_UNITS if b"\n" not in unit)
QUIET_SHARE = 0.7
SCAFFOLD_SHARE = 0.5

type Draw = Callable[[random.Random], str | bytes]
type Step = Callable[[random.Random, Path], None]
type Steps = Callable[[], Step]


def junk(rng: random.Random) -> str:
    return "".join(rng.choice(JUNK) for _ in range(rng.randint(1, 24)))


def fragments(rng: random.Random) -> str:
    return "".join(rng.choice(FRAGMENTS) for _ in range(rng.randint(1, 7)))


def long_line(rng: random.Random) -> str:
    return rng.choice(LONG_UNITS) * rng.randint(100, 250)


def odd_line(rng: random.Random) -> str:
    return rng.choices((junk, fragments, long_line), weights=ODD_WEIGHTS)[0](rng)


def text_of(drawn: list[str]) -> str:
    return "".join(f"{line}\n" for line in drawn)


def section_text(rng: random.Random) -> str:
    drawn = []
    for _ in range(rng.randint(1, 5)):
        if rng.random() < 0.75:
            drawn.extend(rng.choice(SAFE_BLOCKS)(str(rng.randint(0, 99))))
        else:
            drawn.extend(odd_line(rng) for _ in range(rng.randint(1, 3)))
    return text_of(drawn)


def cover_text(rng: random.Random) -> str:
    drawn = []
    for _ in range(rng.randint(1, 4)):
        if rng.random() < 0.75:
            drawn.append(rng.choice(SAFE_COVER_LINES).format(rng.randint(0, 99)))
        else:
            drawn.extend(odd_line(rng) for _ in range(rng.randint(1, 3)))
    return text_of(drawn)


def references_text(rng: random.Random) -> str:
    drawn = []
    for _ in range(rng.randint(1, 4)):
        if rng.random() < 0.8:
            drawn.append(rng.choice(SAFE_REFERENCE_LINES).format(rng.randint(0, 99)))
        else:
            drawn.extend(odd_line(rng) for _ in range(rng.randint(1, 3)))
    return text_of(drawn)


def noise(rng: random.Random) -> bytes:
    drawn = bytearray()
    for _ in range(rng.randint(1, 120)):
        roll = rng.random()
        if roll < BYTE_ROLLS[0]:
            drawn.extend(rng.choice(BYTE_UNITS))
        elif roll < BYTE_ROLLS[1]:
            drawn.append(rng.randint(0, 31))
        else:
            drawn.append(rng.randint(0x80, 0xFF))
    return bytes(drawn)


def quiet(rng: random.Random) -> bytes:
    drawn = bytearray()
    for _ in range(rng.randint(1, 60)):
        if rng.random() < BYTE_ROLLS[0]:
            drawn.extend(rng.choice(QUIET_UNITS))
        else:
            drawn.append(rng.randint(0x80, 0xFF))
    return bytes(drawn)


def random_bytes(rng: random.Random, name: str) -> bytes:
    loud = noise(rng) if rng.random() < QUIET_SHARE else quiet(rng)
    if rng.random() < SCAFFOLD_SHARE:
        return loud
    if name == TABLE_FILE:
        return loud + b"\n"
    if name == CODE_FILE:
        return b"# " + loud + b"\ndef main():\n    return 1\n"
    return SCAFFOLDS[name].replace(PLACEHOLDER, loud, 1)


def picture() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (3, 2), "white").save(buffer, format=PNG_FORMAT)
    return buffer.getvalue()


def put(path: Path, data: str | bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, bytes):
        path.write_bytes(data)
    else:
        path.write_text(data, encoding="utf-8", newline="\n")


def prepare(paper: Path) -> None:
    for name, data in SAFE.items():
        put(paper / name, data)
    (paper / PICTURE_FILE).write_bytes(picture())


def dump(paper: Path) -> str:
    return "\n".join(f"{name}: {(paper / name).read_bytes()!r}" for name in BYTE_NAMES)


def single(name: str, draw: Draw) -> Steps:
    def step(rng: random.Random, paper: Path) -> None:
        put(paper / name, draw(rng))

    return lambda: step


class RandomFile:
    def __init__(self) -> None:
        self.target = ""
        self.marked = False

    def __call__(self, rng: random.Random, paper: Path) -> None:
        name = BYTE_NAMES[rng.randrange(len(BYTE_NAMES))]
        marked = name in MARKED_FILES
        if self.target == FIRST or marked != self.marked:
            put(paper / FIRST, MARKED_SECTION if marked else SAFE_SECTION)
        self.marked = marked
        for other in (COVER, REFERENCES, TABLE_FILE, CODE_FILE):
            if self.target == other and other != name:
                put(paper / other, SAFE[other])
        put(paper / name, random_bytes(rng, name))
        self.target = name


class SourceFuzzCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

    def fuzz(self, steps: Steps, errors: str = "strict") -> None:
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            jobs = [pool.submit(self.worker, steps(), index, errors) for index in range(WORKERS)]
            outcomes = [job.result() for job in jobs]
        papers = sum(accepted for accepted, _ in outcomes)
        refused = sum(rejected for _, rejected in outcomes)
        self.assertGreaterEqual(refused, DRAWS // SHARE, "too few draws were refused")
        self.assertGreaterEqual(papers, DRAWS // SHARE, "too few draws were accepted")

    def worker(self, step: Step, index: int, errors: str) -> tuple[int, int]:
        rng = random.Random(SEED + index)
        paper = Path(self.temp.name) / f"paper-{index}"
        prepare(paper)
        accepted = 0
        rejected = 0
        for draw_number in range(DRAWS // WORKERS):
            step(rng, paper)
            place = f"worker {index} draw {draw_number}"
            try:
                loaded = source.load_paper(paper, errors)
            except SourceError:
                rejected += 1
                continue
            except Exception as error:
                raise AssertionError(f"{place} raised {type(error).__name__}: {error}\n{dump(paper)}") from error
            accepted += 1
            try:
                self.check_paper(loaded)
            except AssertionError as error:
                raise AssertionError(f"{place} broke an invariant: {error}\n{dump(paper)}") from error
        return accepted, rejected

    def check_paper(self, paper: source.Paper) -> None:
        for key, value in paper.cover:
            self.assertTrue(key, f"blank cover key before {value!r}")
        for key in paper.references:
            self.assertRegex(key, r"[a-z0-9-]+")
        self.assertEqual(sorted(paper.numbers.values()), list(range(1, len(paper.numbers) + 1)))
        self.assertEqual(set(paper.numbers), set(paper.references))
        for index, block in enumerate(paper.blocks):
            if isinstance(block, Paragraph):
                self.check_runs(block)
            elif isinstance(block, Heading):
                self.assertIn(block.level, (1, 2, 3))
                self.assertTrue(block.text)
            elif isinstance(block, PageBreak):
                after = paper.blocks[index + 1 :]
                self.assertTrue(not after or isinstance(after[0], Heading), f"page break at block {index}")
            elif isinstance(block, Table):
                self.assertTrue(block.header)
                self.assertTrue(all(len(row) == len(block.header) for row in block.rows))
            elif isinstance(block, Listing):
                self.assertTrue(not block.function or block.lines)
            else:
                self.assertIsInstance(block, Figure)

    def check_runs(self, block: Paragraph) -> None:
        text = ""
        for item in block.items:
            self.assertIsInstance(item, Run, f"paragraph item {item!r}")
            text += item.text
        self.assertNotIn("[@", text)
        self.assertNotIn("**", text)
        self.assertFalse(set(text) & INVALID, f"control character in {text!r}")

    def test_random_section_lines_never_raise_anything_but_a_source_error(self):
        self.fuzz(single(FIRST, section_text))

    def test_random_cover_lines_never_raise_anything_but_a_source_error(self):
        self.fuzz(single(COVER, cover_text))

    def test_random_reference_lines_never_raise_anything_but_a_source_error(self):
        self.fuzz(single(REFERENCES, references_text))

    def test_random_bytes_decoded_with_replacement_never_raise_anything_else(self):
        self.fuzz(RandomFile, "replace")


if __name__ == "__main__":
    unittest.main()
