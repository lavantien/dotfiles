import base64
import json
import random
import re
import tempfile
import unicodedata
import unittest
from pathlib import Path

from pipelines import pdf

SEED = 20270102
RUNS = 3000
DEPTH = 3
WIDTH = 4
TEXT_MAX = 24
LONG_MAX = 400
LINE_MAX = 10
MARKS_MAX = 40
POOL = "abc #`~>-=*_[|]{}()\"'\\/:.,!?%&$^@\n\r\t\x00\x07\x1b\x85 ad\u0301ệ\u200b‍\U0001f600\ud800\udfff中"
KEYS = (
    "cell_type",
    "source",
    "outputs",
    "output_type",
    "text",
    "data",
    "name",
    "ename",
    "evalue",
    "metadata",
    "kernelspec",
    "language",
    "cells",
    "id",
    "execution_count",
)
MIMES = ("image/png", "text/plain", "text/html", "image/jpeg", "image/svg+xml", "application/json", 5, None)
TYPES = ("markdown", "code", "raw", "sql", "", None, 5, [], {})
OUTPUT_TYPES = ("stream", "display_data", "execute_result", "error", "update_display_data", "", None, 3, [])
LINES = (
    "# Title",
    "## Deeper",
    "```",
    "~~~",
    "````",
    "```python",
    "``` a`b",
    "~~~ info",
    "# in a fence",
    "",
    " ",
    "    # indented code",
    "#NoSpace",
    " # leading space",
    "# Closing #",
    "# \t tab after",
    "#  double space",
    "text\n    # lazy continuation",
    "   ```py",
    "~~~~",
)
MARKS = "`~# \nabc"
PNG = b"\x89PNG\r\n\x1a\n"
LITERAL = re.compile(r'raw\(("(?:[^"\\\n]|\\.)*"), block: true')
PICTURE = re.compile(r'#image\("([^"]+)", width: fitted\(')
CONVERTED = '<converted name="{}">\n\n'


def text(rng: random.Random, top: int = TEXT_MAX) -> str:
    return "".join(rng.choice(POOL) for _ in range(rng.randint(0, top)))


def scalar(rng: random.Random):
    pick = rng.random()
    if pick < 0.6:
        return text(rng)
    if pick < 0.7:
        return rng.choice((None, True, False))
    if pick < 0.85:
        return rng.randint(-5, 50)
    return rng.random() * 100


def value(rng: random.Random, depth: int):
    pick = rng.random()
    if depth == 0 or pick < 0.4:
        return scalar(rng)
    if pick < 0.7:
        return [value(rng, depth - 1) for _ in range(rng.randint(0, WIDTH))]
    keys = [rng.choice(KEYS) if rng.random() < 0.7 else text(rng, 6) for _ in range(rng.randint(0, WIDTH))]
    return {key: value(rng, depth - 1) for key in keys}


def markdown_text(rng: random.Random) -> str:
    if rng.random() < 0.6:
        return "\n".join(rng.choice(LINES) for _ in range(rng.randint(0, LINE_MAX)))
    return "".join(rng.choice(MARKS) for _ in range(rng.randint(0, MARKS_MAX)))


def lines_value(rng: random.Random):
    pick = rng.random()
    if pick < 0.5:
        return markdown_text(rng)
    if pick < 0.65:
        return "\n".join(rng.choice(LINES) for _ in range(rng.randint(0, LINE_MAX)))
    if pick < 0.75:
        return [rng.choice(LINES) for _ in range(rng.randint(0, LINE_MAX))]
    return value(rng, 1)


def png_value(rng: random.Random):
    data = PNG + bytes(rng.randrange(256) for _ in range(rng.randint(0, 6)))
    encoded = base64.b64encode(data).decode("ascii")
    pick = rng.random()
    if pick < 0.4:
        return encoded
    if pick < 0.6:
        return [encoded[index : index + 4] + "\n" for index in range(0, len(encoded), 4)]
    if pick < 0.7:
        return "\n".join(encoded[index : index + 8] for index in range(0, len(encoded), 8))
    if pick < 0.85:
        return encoded[: rng.randint(0, 16)]
    return value(rng, 1)


def data_value(rng: random.Random):
    if rng.random() < 0.6:
        keys = list(dict.fromkeys(rng.choice(MIMES) for _ in range(rng.randint(0, 3))))
        return {str(key): (png_value(rng) if key == "image/png" else value(rng, 1)) for key in keys}
    return value(rng, 2)


def output_value(rng: random.Random):
    if rng.random() < 0.25:
        return value(rng, 1)
    output = {"output_type": rng.choice(OUTPUT_TYPES)}
    for key in ("text", "data", "name", "ename", "evalue", "traceback", "metadata"):
        if rng.random() < 0.5:
            output[key] = data_value(rng) if key == "data" else value(rng, 1)
    return output


def cell_value(rng: random.Random):
    if rng.random() < 0.15:
        return value(rng, 1)
    cell = {"cell_type": rng.choice(TYPES), "source": lines_value(rng)}
    if rng.random() < 0.7:
        outputs = [output_value(rng) for _ in range(rng.randint(0, 4))]
        cell["outputs"] = outputs if rng.random() < 0.85 else value(rng, 1)
    if rng.random() < 0.2:
        cell["attachments"] = data_value(rng)
    return cell


def notebook_value(rng: random.Random):
    if rng.random() < 0.2:
        return value(rng, DEPTH)
    notebook = {"cells": [cell_value(rng) for _ in range(rng.randint(0, 5))]}
    if rng.random() < 0.3:
        notebook["cells"] = value(rng, 1)
    if rng.random() < 0.6:
        notebook["metadata"] = value(rng, 2)
    return notebook


def heading_text(line: str) -> str:
    rest = line[line.index("#") + 1 :]
    return rest.lstrip(" \t").rstrip()


def printable(clean: str) -> bool:
    return all(char == "\n" or unicodedata.category(char)[0] != "C" for char in clean)


def leading_marks(text: str) -> int:
    return sum(1 for line in text.split("\n") if line and unicodedata.category(line[0])[0] == "M")


def all_marks(line: str) -> bool:
    return all(unicodedata.category(char)[0] == "M" for char in line[1:])


class ReaderFuzzCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name).resolve()

    def test_random_text_cleans_to_a_stable_printable_form(self):
        for run in range(RUNS):
            rng = random.Random(SEED + run)
            source = text(rng, LONG_MAX)
            limit = rng.randint(1, 8)
            with self.subTest(run=run):
                clean = pdf.clean(source)
                self.assertTrue(printable(clean), repr(clean))
                self.assertEqual(pdf.clean(clean), clean)
                cut = pdf.cut(source, limit)
                self.assertTrue(all(len(line) <= limit or all_marks(line) for line in cut.split("\n")), repr(cut))
                self.assertEqual(cut.replace("\n", ""), source.replace("\n", ""))
                self.assertEqual(pdf.cut(cut, limit), cut)
                self.assertLessEqual(leading_marks(cut), leading_marks(source))
                plain_source = source.replace("\x1b", "")
                plain = pdf.clean(plain_source)
                self.assertEqual(
                    plain.count("\n"), plain_source.count("\n") + plain_source.count("\r") - plain_source.count("\r\n")
                )
                self.assertEqual(json.loads(pdf.literal(clean)), clean)
                escaped = json.loads(pdf.literal(source))
                self.assertTrue(
                    all(char in "\n\r\t" or unicodedata.category(char)[0] != "C" for char in escaped), repr(escaped)
                )

    def test_random_markdown_never_breaks_the_heading_scan(self):
        for run in range(RUNS):
            source = markdown_text(random.Random(SEED + run))
            with self.subTest(run=run, source=source):
                line = pdf.heading_line(source)
                lines = source.split("\n")
                if line is None:
                    self.assertEqual(pdf.without_heading(source), source)
                    self.assertIsNone(pdf.first_heading([pdf.Cell("markdown", source, ())]))
                    continue
                self.assertLess(line, len(lines))
                self.assertTrue(lines[line].lstrip(" ").startswith(("# ", "#\t")), lines[line])
                self.assertEqual(heading_text(lines[line]), pdf.first_heading([pdf.Cell("markdown", source, ())]).text)
                self.assertEqual(pdf.without_heading(source), "\n".join(lines[:line] + lines[line + 1 :]))

    def test_random_notebooks_never_crash_the_reader_or_the_renderer(self):
        for run in range(RUNS):
            data = notebook_value(random.Random(SEED + run))
            with self.subTest(run=run):
                self.check(data)

    @staticmethod
    def converted(name: str, markdown: str) -> str:
        return CONVERTED.format(name)

    def check(self, data) -> None:
        for stale in self.work.glob("*.png"):
            stale.unlink()
        try:
            notebook = pdf.read_notebook(data)
        except pdf.NotebookError:
            return
        cells = notebook.cells
        texts: list[str] = []
        pictures = 0
        for cell in cells:
            self.assertIsInstance(cell.kind, str)
            self.assertTrue(cell.kind)
            self.assertTrue(printable(cell.source), repr(cell.source))
            if cell.kind != "code":
                self.assertEqual(cell.outputs, ())
                continue
            if cell.source.strip():
                texts.append(cell.source)
            for output in cell.outputs:
                self.assertTrue(printable(output.text), repr(output.text))
                if output.kind == "text":
                    self.assertEqual(output.picture, b"")
                elif output.kind == "picture":
                    self.assertEqual(output.text, "")
                    self.assertTrue(output.picture.startswith(PNG))
                    pictures += 1
                else:
                    self.assertEqual(output.kind, "skipped")
                    self.assertEqual((output.text, output.picture), ("", b""))
                    self.assertTrue(output.reason)
        heading = pdf.first_heading(cells)
        body = cells
        if heading is not None:
            source = cells[heading.cell].source
            lines = source.split("\n")
            self.assertEqual(cells[heading.cell].kind, "markdown")
            self.assertLess(heading.line, len(lines))
            self.assertEqual(heading.text, heading_text(lines[heading.line]))
            self.assertEqual(pdf.without_heading(source), "\n".join(lines[: heading.line] + lines[heading.line + 1 :]))
            body = [
                *cells[: heading.cell],
                cells[heading.cell]._replace(source=pdf.without_heading(source)),
                *cells[heading.cell + 1 :],
            ]
        source = pdf.typst_source(body, '#"t"', notebook.language, self.work, self.converted)
        source.encode("utf-8")
        literals = LITERAL.findall(source)
        printed = "".join(json.loads(literal) for literal in literals).replace("\n", "")
        for shown in texts:
            self.assertIn(shown.replace("\n", ""), printed)
        self.assertEqual(PICTURE.findall(source), sorted(path.name for path in self.work.glob("*.png")))
        self.assertEqual(len(PICTURE.findall(source)), pictures)


if __name__ == "__main__":
    unittest.main()
