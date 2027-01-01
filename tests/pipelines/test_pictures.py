import contextlib
import io
import itertools
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import NamedTuple
from unittest import mock

import psutil
from matplotlib.ticker import MaxNLocator
from PIL import Image, UnidentifiedImageError
from pptx.oxml.ns import qn

from pipelines import pictures

ARGUMENTS = "[pipelines] fail name=arguments error="
EMBED = qn("r:embed")
LINK = qn("r:link")
ENTRY = "[pipelines] entry name=pictures "
EXIT = "[pipelines] exit name=pictures "
FAIL = "[pipelines] fail name=pictures "
STEP = "[pipelines] step name="
LANCZOS = "lanczos"
FORMATS = {".png": "PNG", ".jpg": "JPEG"}
AXIS = "#c2c2c2"
BLUE = "#257de0"
GRID = "#e7e7e7"
INK = "#191919"
MUTED = "#666666"
ORANGE = "#f47230"
SURFACE = "#ffffff"
BINARY = "C:/tools/plantuml.exe"
FLAGS = ["-charset", "UTF-8", "-tpng", "-pipe"]
SOURCE = "@startuml\nBob -> Alice\nBob -> Carol\n@enduml\n"
USAGE = (
    "usage: python -m pipelines pictures chart --plan <python file> --out <png>\n"
    "       python -m pipelines pictures fit --in <image> --out <image> --width <px> [--height <px>]\n"
    "       python -m pipelines pictures extract --deck <pptx> --slide <number> [<number> ...] --out-dir <folder>\n"
    "       python -m pipelines pictures diagram --source <puml> --out <png>\n"
)
USAGES = {
    "chart": "usage: python -m pipelines pictures chart --plan <python file> --out <png>\n",
    "fit": "usage: python -m pipelines pictures fit --in <image> --out <image> --width <px> [--height <px>]\n",
    "extract": (
        "usage: python -m pipelines pictures extract --deck <pptx> --slide <number> [<number> ...] --out-dir <folder>\n"
    ),
    "diagram": "usage: python -m pipelines pictures diagram --source <puml> --out <png>\n",
}


def called(argv: list[str] | None = None) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = pictures.main(argv)
    return code, out.getvalue(), err.getvalue()


class FakePicture:
    def __init__(self, log: list, size: tuple, form: str = "PNG", mode: str = "RGB", info: dict | None = None) -> None:
        self.log = log
        self.size = size
        self.format = form
        self.mode = mode
        self.info = {} if info is None else dict(info)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None

    def load(self):
        self.log.append("load")

    def copy(self):
        self.log.append("copy")
        return FakePicture(self.log, self.size, self.format, self.mode, self.info)

    def convert(self, mode):
        self.log.append(("convert", mode))
        return FakePicture(self.log, self.size, self.format, mode, self.info)

    def resize(self, size, resample):
        self.log.append(("resize", size, resample))
        return FakePicture(self.log, size, self.format, self.mode, self.info)

    def save(self, path, **settings):
        self.log.append(("save", path, settings))


def images(log: list, picture: FakePicture | None, error: Exception | None = None) -> SimpleNamespace:
    def opened(path):
        log.append(("open", path))
        if error is not None:
            raise error
        return picture

    return SimpleNamespace(
        open=opened, Resampling=SimpleNamespace(LANCZOS=LANCZOS), registered_extensions=lambda: FORMATS
    )


class FitResult(NamedTuple):
    code: int
    output: str
    errors: str
    source: Path
    out: Path
    log: list
    copied: object


def fit(
    arguments: list[str], picture: FakePicture | None, error: Exception | None = None, suffix: str = ".jpg"
) -> FitResult:
    log = [] if picture is None else picture.log
    with (
        tempfile.TemporaryDirectory() as temp,
        mock.patch.object(pictures, "Image", images(log, picture, error)),
        mock.patch.object(pictures, "copyfile") as copy,
    ):
        source, out = Path(temp) / "big.jpg", Path(temp) / "deep" / f"small{suffix}"
        code, output, errors = called(["fit", "--in", str(source), "--out", str(out), *arguments])
    return FitResult(code, output, errors, source, out, log, copy.call_args)


class FakeUri(str):
    def __new__(cls, name: str):
        uri = super().__new__(cls, name)
        uri.ext = name.rsplit(".", 1)[1]
        return uri


class FakePart:
    def __init__(self, name: str, blob: bytes) -> None:
        self.partname = FakeUri(name)
        self.blob = blob


class FakeRelation:
    def __init__(self, part: FakePart | None) -> None:
        self.target_part = part
        self.is_external = part is None


class FakeSlide:
    def __init__(self, blips: list[dict], relations: dict) -> None:
        self.element = SimpleNamespace(xpath=lambda query: blips)
        self.part = SimpleNamespace(rels=relations)


class ExtractResult(NamedTuple):
    code: int
    output: str
    errors: str
    source: Path
    folder: Path
    files: dict
    opened: object


def extract(arguments: list[str], slides: list[FakeSlide]) -> ExtractResult:
    with (
        tempfile.TemporaryDirectory() as temp,
        mock.patch.object(pictures, "Presentation", return_value=SimpleNamespace(slides=slides)) as opener,
    ):
        source, folder = Path(temp) / "my deck.pptx", Path(temp) / "deep" / "out"
        code, output, errors = called(["extract", "--deck", str(source), "--out-dir", str(folder), *arguments])
        files = {path.relative_to(folder).as_posix(): path.read_bytes() for path in folder.rglob("*") if path.is_file()}
    return ExtractResult(code, output, errors, source, folder, files, opener.call_args)


def write_source(folder: Path, name: str, text: str) -> Path:
    path = folder / name
    path.write_bytes(text.encode("utf-8"))
    return path


def plan_source(charts: object) -> str:
    return f"def charts():\n    return {charts!r}\n"


def bars(title: str = "Matches per decade", **changes) -> dict:
    chart = {
        "kind": "bar",
        "title": title,
        "labels": ["1970", "1980", "1990"],
        "series": [
            {"name": "Home", "values": [120, 340, 210]},
            {"name": "Away", "values": [110, 300, 190]},
        ],
        "ylabel": "Matches",
    }
    chart.update(changes)
    return chart


def single(title: str = "Rating by year", kind: str = "line", **changes) -> dict:
    chart = {
        "kind": kind,
        "title": title,
        "labels": ["2020", "2021", "2022"],
        "series": [{"name": "Ours", "values": [1500, 1510, 1495]}],
    }
    chart.update(changes)
    return chart


class Panels:
    def __init__(self, rows: int, columns: int) -> None:
        self.flat = []
        for index in range(rows * columns):
            axes = mock.MagicMock(name=f"panel{index}")
            axes.spines = {side: mock.Mock() for side in ("top", "right", "left", "bottom")}
            self.flat.append(axes)


class ChartResult(NamedTuple):
    code: int
    output: str
    errors: str
    plan: Path
    out: Path
    folder: bool
    factory: object
    panels: Panels
    figure: object
    use: object


def chart(source: str | None, rows: int = 1, columns: int = 1) -> ChartResult:
    figure, panels = mock.Mock(), Panels(rows, columns)
    figure.subplots.return_value = panels
    with (
        tempfile.TemporaryDirectory() as temp,
        mock.patch.object(pictures, "Figure", mock.Mock(return_value=figure)) as factory,
        mock.patch.object(pictures.matplotlib, "use") as use,
    ):
        plan, out = Path(temp) / "plan.py", Path(temp) / "deep" / "chart.png"
        if source is not None:
            write_source(Path(temp), "plan.py", source)
        code, output, errors = called(["chart", "--plan", str(plan), "--out", str(out)])
        folder = out.parent.exists()
    return ChartResult(code, output, errors, plan, out, folder, factory, panels, figure, use)


def png_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (3, 2), BLUE).save(buffer, "PNG")
    return buffer.getvalue()


def plantuml(out: bytes = b"", report: bytes = b"", code: int = 0, first: Exception | None = None):
    process = SimpleNamespace(pid=4242, returncode=None, calls=[])
    replies = [first, (out, report, code)] if first is not None else [(out, report, code)]

    def communicate(input=None, timeout=None):
        process.calls.append((input, timeout))
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        process.returncode = reply[2]
        return reply[0], reply[1]

    process.communicate = communicate
    return process


class DiagramResult(NamedTuple):
    code: int
    output: str
    errors: str
    source: Path
    out: Path
    written: bytes | None
    popen: object
    process: object
    finder: object
    kill: object


def diagram(
    png: bytes = b"",
    report: bytes = b"",
    code: int = 0,
    first: Exception | None = None,
    found: str | None = BINARY,
    source: str | None = SOURCE,
) -> DiagramResult:
    process = plantuml(png, report, code, first)
    with (
        tempfile.TemporaryDirectory() as temp,
        mock.patch.object(pictures, "Popen", mock.Mock(return_value=process)) as popen,
        mock.patch.object(pictures, "which", return_value=found) as finder,
        mock.patch.object(pictures, "kill_tree") as kill,
    ):
        path, out = Path(temp) / "flow.puml", Path(temp) / "deep" / "flow.png"
        if source is not None:
            path.write_bytes(source.encode("utf-8"))
        code, output, errors = called(["diagram", "--source", str(path), "--out", str(out)])
        written = out.read_bytes() if out.exists() else None
    return DiagramResult(code, output, errors, path, out, written, popen, process, finder, kill)


class FittedSizeCase(unittest.TestCase):
    def test_a_picture_fits_inside_the_box_and_keeps_its_ratio(self):
        cases = [
            ((4000, 3000, 1000, 1000), (1000, 750)),
            ((3000, 4000, 1000, 1000), (750, 1000)),
            ((3000, 3000, 1000, 1000), (1000, 1000)),
            ((4000, 3000, 2000, 1000), (1333, 1000)),
            ((1001, 750, 1000, 1000), (1000, 749)),
            ((750, 1001, 1000, 1000), (749, 1000)),
            ((10000, 1, 10, 10), (10, 1)),
            ((1, 10000, 10, 10), (1, 10)),
            ((4000, 2, 1000, 1000), (1000, 1)),
        ]
        for size, expected in cases:
            with self.subTest(size=size):
                self.assertEqual(pictures.fitted_size(*size), expected)

    def test_a_picture_inside_the_box_stays_as_it_is(self):
        cases = [
            ((1000, 750, 1000, 1000), (1000, 750)),
            ((640, 480, 1000, 1000), (640, 480)),
            ((1, 1, 1, 1), (1, 1)),
        ]
        for size, expected in cases:
            with self.subTest(size=size):
                self.assertEqual(pictures.fitted_size(*size), expected)

    def test_a_box_side_below_1_pixel_is_refused(self):
        for box in ((0, 100), (100, 0), (-5, 100), (100, -1)):
            with self.subTest(box=box), self.assertRaises(ValueError):
                pictures.fitted_size(4000, 3000, *box)


class PictureFileNameCase(unittest.TestCase):
    def test_a_picture_file_name_holds_the_deck_the_slide_and_the_index(self):
        cases = [
            (("deck", 3, 1, "png"), "deck-s03-1.png"),
            (("my deck", 12, 3, "jpeg"), "my deck-s12-3.jpeg"),
            (("deck", 1, 10, "emf"), "deck-s01-10.emf"),
            (("deck", 100, 1, "png"), "deck-s100-1.png"),
        ]
        for parts, expected in cases:
            with self.subTest(parts=parts):
                self.assertEqual(pictures.file_name(*parts), expected)


class FitCase(unittest.TestCase):
    def test_fit_scales_a_picture_down_to_the_box_with_lanczos_and_keeps_its_dpi(self):
        log: list = []
        result = fit(
            ["--width", "1000", "--height", "1000"], FakePicture(log, (4000, 3000), "JPEG", info={"dpi": (300, 300)})
        )
        self.assertEqual((result.code, result.errors, result.copied), (0, "", None))
        self.assertEqual(
            result.log,
            [
                ("open", result.source),
                "load",
                ("resize", (1000, 750), LANCZOS),
                ("save", result.out, {"dpi": (300.0, 300.0)}),
            ],
        )
        self.assertEqual(
            result.output,
            f"{ENTRY}command=fit image={result.source} out={result.out} width=1000 height=1000\n"
            + f"{STEP}read path={result.source} size=4000x3000 box=1000x1000\n"
            + f"{STEP}write path={result.out} size=1000x750 action=resize\n"
            + f"{EXIT}code=0 size=1000x750\n",
        )

    def test_fit_uses_a_square_box_when_it_gets_no_height(self):
        log: list = []
        result = fit(["--width", "1000"], FakePicture(log, (3000, 4000)))
        self.assertEqual(
            (result.code, result.log[-2:]), (0, [("resize", (750, 1000), LANCZOS), ("save", result.out, {})])
        )
        self.assertIn(f"{STEP}read path={result.source} size=3000x4000 box=1000x1000\n", result.output)

    def test_fit_copies_a_picture_inside_the_box_when_the_suffix_keeps_its_format(self):
        log: list = []
        result = fit(["--width", "1000"], FakePicture(log, (800, 600), "JPEG", info={"dpi": (300, 300)}))
        self.assertEqual((result.code, result.copied), (0, mock.call(result.source, result.out)))
        self.assertEqual(result.log, [("open", result.source), "load"])
        self.assertEqual(
            result.output.splitlines()[1:],
            [
                f"{STEP}read path={result.source} size=800x600 box=1000x1000",
                f"{STEP}write path={result.out} size=800x600 action=copy",
                f"{EXIT}code=0 size=800x600",
            ],
        )

    def test_fit_saves_a_picture_inside_the_box_in_the_format_of_its_suffix(self):
        log: list = []
        result = fit(["--width", "1000"], FakePicture(log, (800, 600), "JPEG", info={"dpi": (0, 96)}), suffix=".png")
        self.assertEqual((result.code, result.copied), (0, None))
        self.assertEqual(result.log, [("open", result.source), "load", "copy", ("save", result.out, {})])
        self.assertIn(f"{STEP}write path={result.out} size=800x600 action=save\n", result.output)

    def test_fit_turns_a_palette_picture_into_rgba_before_it_scales(self):
        log: list = []
        result = fit(["--width", "10"], FakePicture(log, (40, 40), "PNG", "P", {"dpi": (96.0, 96.0)}))
        self.assertEqual(
            result.log[2:],
            [("convert", "RGBA"), ("resize", (10, 10), LANCZOS), ("save", result.out, {"dpi": (96.0, 96.0)})],
        )

    def test_fit_stops_with_1_on_a_picture_pillow_cannot_read(self):
        result = fit(["--width", "1000"], None, UnidentifiedImageError("cannot identify image file"))
        self.assertEqual((result.code, result.copied, result.errors), (1, None, ""))
        self.assertFalse(result.out.exists())
        self.assertEqual(
            result.output,
            f"{ENTRY}command=fit image={result.source} out={result.out} width=1000 height=None\n"
            + f"[pipelines] fail name=read path={result.source} "
            "error=UnidentifiedImageError: cannot identify image file\n" + f"{EXIT}code=1\n",
        )

    def test_fit_reads_the_process_arguments_without_an_argument(self):
        log: list = []
        with tempfile.TemporaryDirectory() as temp:
            source, out = Path(temp) / "big.png", Path(temp) / "small.png"
            arguments = ["pictures", "fit", "--in", str(source), "--out", str(out), "--width", "10"]
            with (
                mock.patch.object(pictures, "Image", images(log, FakePicture(log, (40, 40)))),
                mock.patch.object(sys, "argv", arguments),
            ):
                code, _, errors = called(None)
            self.assertEqual((code, errors), (0, ""))
            self.assertEqual(log[-1], ("save", out, {}))


class ExtractCase(unittest.TestCase):
    def test_extract_writes_the_pictures_of_the_given_slides_and_skips_a_number_outside_the_deck(self):
        png, jpeg, gif = b"png-1", b"jpeg-1", b"gif-1"
        slides = [
            FakeSlide(
                [{EMBED: "rId2"}, {EMBED: "rId3"}],
                {
                    "rId2": FakeRelation(FakePart("/ppt/media/image1.png", png)),
                    "rId3": FakeRelation(FakePart("/ppt/media/image2.jpeg", jpeg)),
                },
            ),
            FakeSlide([], {}),
            FakeSlide(
                [{LINK: "rId7"}, {EMBED: "rId5"}],
                {"rId7": FakeRelation(None), "rId5": FakeRelation(FakePart("/ppt/media/image3.gif", gif))},
            ),
        ]
        result = extract(["--slide", "3", "1", "9", "3", "2"], slides)
        self.assertEqual((result.code, result.errors, result.opened), (0, "", mock.call(str(result.source))))
        self.assertEqual(result.files, {"my deck-s01-1.png": png, "my deck-s01-2.jpeg": jpeg, "my deck-s03-1.gif": gif})
        out = result.folder
        self.assertEqual(
            result.output,
            f"{ENTRY}command=extract deck={result.source} slide=[3, 1, 9, 3, 2] out_dir={out}\n"
            + f"{STEP}read deck={result.source} slides=3 wanted=[1, 2, 3, 9]\n"
            + f"{STEP}slide number=1 pictures=2\n"
            + f"{STEP}write path={out / 'my deck-s01-1.png'} bytes=5\n"
            + f"{STEP}write path={out / 'my deck-s01-2.jpeg'} bytes=6\n"
            + f"{STEP}slide number=2 pictures=0\n"
            + f"{STEP}slide number=3 pictures=1\n"
            + f"{STEP}write path={out / 'my deck-s03-1.gif'} bytes=5\n"
            + "[pipelines] skip name=slide number=9 outside 1 to 3\n"
            + f"{EXIT}code=0 written=3 skipped=1\n",
        )

    def test_extract_writes_a_picture_that_a_slide_shows_twice_once(self):
        part = FakePart("/ppt/media/image1.png", b"same")
        slides = [
            FakeSlide([{EMBED: "rId2"}, {EMBED: "rId9"}], {"rId2": FakeRelation(part), "rId9": FakeRelation(part)})
        ]
        result = extract(["--slide", "1"], slides)
        self.assertEqual((result.code, result.files), (0, {"my deck-s01-1.png": b"same"}))
        self.assertIn(f"{STEP}write path={result.folder / 'my deck-s01-1.png'} bytes=4\n", result.output)

    def test_extract_creates_no_folder_when_every_slide_number_is_outside_the_deck(self):
        result = extract(["--slide", "0", "4", "-1"], [FakeSlide([], {})])
        self.assertEqual((result.code, result.files), (0, {}))
        self.assertFalse(result.folder.exists())
        self.assertEqual(
            result.output.splitlines()[1:],
            [
                f"{STEP}read deck={result.source} slides=1 wanted=[-1, 0, 4]",
                "[pipelines] skip name=slide number=-1 outside 1 to 1",
                "[pipelines] skip name=slide number=0 outside 1 to 1",
                "[pipelines] skip name=slide number=4 outside 1 to 1",
                f"{EXIT}code=0 written=0 skipped=3",
            ],
        )


class ChartPlanCase(unittest.TestCase):
    def test_a_valid_plan_passes_and_comes_back_unchanged(self):
        plan = [bars(), single(), single("Titles", "bar", ylabel="Points"), single("Elo", ylabel=None)]
        checked = pictures.checked_charts(plan, Path("plan.py"))
        self.assertEqual(checked, plan)
        self.assertTrue(all(found is source for found, source in zip(checked, plan, strict=True)))

    def test_a_damaged_chart_is_refused_with_a_cause(self):
        path = Path("plan.py")
        chart, series = f"chart 0 of the plan {path}", f"series 0 of chart 0 of the plan {path}"
        cases = [
            ([], f"the plan {path} holds no charts"),
            (["bar"], f"{chart} is not a dict of kind, title, labels and series"),
            ([{"title": "T", "labels": ["a"], "series": []}], f"{chart} has no kind"),
            ([{"kind": "bar", "labels": ["a"], "series": []}], f"{chart} has no title"),
            ([{"kind": "bar", "title": "T", "series": []}], f"{chart} has no labels"),
            ([{"kind": "bar", "title": "T", "labels": ["a"]}], f"{chart} has no series"),
            ([bars(kind="pie")], f"{chart} has kind 'pie' outside bar and line"),
            ([bars(kind=None)], f"{chart} has kind None outside bar and line"),
            ([bars(title=5)], f"{chart} needs title as a text"),
            ([bars(labels="abc")], f"{chart} needs labels as a list of text"),
            ([bars(labels=["a", 2])], f"{chart} needs labels as a list of text"),
            ([bars(series={})], f"{chart} needs series as a list"),
            ([bars(series=[])], f"{chart} has no series"),
            ([bars(series=[None])], f"{series} is not a dict of name and values"),
            ([bars(series=[{"values": [1, 2, 3]}])], f"{series} has no name"),
            ([bars(series=[{"name": "A"}])], f"{series} has no values"),
            ([bars(series=[{"name": 3, "values": [1, 2, 3]}])], f"{series} needs name as a text"),
            ([bars(series=[{"name": "A", "values": (1, 2, 3)}])], f"{series} needs values as a list of numbers"),
            ([bars(series=[{"name": "A", "values": []}])], f"{series} has no values"),
            ([bars(series=[{"name": "A", "values": [1, 2]}])], f"{series} has 2 values for 3 labels"),
            ([bars(series=[{"name": "A", "values": [1, 2, 3, 4]}])], f"{series} has 4 values for 3 labels"),
            (
                [bars(series=[{"name": "A", "values": [1, "two", 3]}])],
                f"{series} has a value that is not a finite number: 'two'",
            ),
            (
                [bars(series=[{"name": "A", "values": [1, True, 3]}])],
                f"{series} has a value that is not a finite number: True",
            ),
            (
                [bars(series=[{"name": "A", "values": [1, float("nan"), 3]}])],
                f"{series} has a value that is not a finite number: nan",
            ),
            (
                [bars(series=[{"name": "A", "values": [1, float("inf"), 3]}])],
                f"{series} has a value that is not a finite number: inf",
            ),
            ([bars(ylabel=7)], f"{chart} needs ylabel as a text"),
            (
                [single(), bars(series=[{"name": "A", "values": [1, 2, 3]}, {"name": "B", "values": [1]}])],
                f"series 1 of chart 1 of the plan {path} has 1 values for 3 labels",
            ),
        ]
        for plan, cause in cases:
            with self.subTest(plan=plan), self.assertRaises(ValueError) as refused:
                pictures.checked_charts(plan, path)
            self.assertEqual(str(refused.exception), cause)


class ChartCase(unittest.TestCase):
    def check_style(self, axes, title: str, labels: list) -> None:
        axes.set_xticks.assert_called_once_with([0, 1, 2], labels)
        axes.set_title.assert_called_once_with(title, loc="left", color=INK, fontsize=11, pad=26)
        axes.tick_params.assert_called_once_with(axis="both", colors=MUTED, labelsize=9.5, length=0)
        axes.grid.assert_called_once_with(axis="y", color=GRID, linewidth=0.6)
        axes.set_axisbelow.assert_called_once_with(True)
        axes.spines["top"].set_visible.assert_called_once_with(False)
        axes.spines["right"].set_visible.assert_called_once_with(False)
        for side in ("left", "bottom"):
            axes.spines[side].set_color.assert_called_once_with(AXIS)
            axes.spines[side].set_linewidth.assert_called_once_with(0.6)

    def test_chart_draws_1_panel_per_chart_into_1_png(self):
        result = chart(plan_source([bars(), single()]), 1, 2)
        self.assertEqual((result.code, result.errors, result.folder), (0, "", True))
        result.use.assert_called_once_with("Agg")
        result.factory.assert_called_once_with(figsize=(12.8, 4.0), dpi=200)
        result.figure.subplots.assert_called_once_with(1, 2, squeeze=False)
        result.figure.subplots_adjust.assert_called_once_with(
            left=0.08, right=0.98, bottom=0.12, top=0.84, wspace=0.15, hspace=0.35
        )
        result.figure.savefig.assert_called_once_with(
            result.out, dpi=200, bbox_inches="tight", pad_inches=0.05, facecolor=SURFACE
        )
        result.figure.delaxes.assert_not_called()
        first, second = result.panels.flat
        first.bar.assert_has_calls(
            [
                mock.call([-0.1875, 0.8125, 1.8125], [120, 340, 210], 0.375, label="Home", color=BLUE),
                mock.call([0.1875, 1.1875, 2.1875], [110, 300, 190], 0.375, label="Away", color=ORANGE),
            ]
        )
        first.plot.assert_not_called()
        second.plot.assert_called_once_with(
            [0, 1, 2],
            [1500, 1510, 1495],
            label="Ours",
            color=BLUE,
            linewidth=1.6,
            marker="o",
            markersize=5,
            markerfacecolor=BLUE,
            markeredgecolor=SURFACE,
            markeredgewidth=1,
        )
        second.bar.assert_not_called()
        self.check_style(first, "Matches per decade", ["1970", "1980", "1990"])
        self.check_style(second, "Rating by year", ["2020", "2021", "2022"])
        first.set_ylabel.assert_called_once_with("Matches", color=MUTED, fontsize=9)
        second.set_ylabel.assert_not_called()
        first.legend.assert_called_once()
        second.legend.assert_not_called()
        self.assertEqual(
            result.output,
            f"{ENTRY}command=chart plan={result.plan} out={result.out}\n"
            + f"{STEP}plan charts=2 bar=1 line=1\n"
            + f"{STEP}write path={result.out} charts=2\n"
            + f"{EXIT}code=0 charts=2\n",
        )

    def test_chart_draws_one_chart_in_the_figure_of_the_theme(self):
        result = chart(plan_source([single("Titles", "bar", series=[{"name": "A", "values": [3, 1, 2]}])]))
        self.assertEqual((result.code, result.errors), (0, ""))
        result.factory.assert_called_once_with(figsize=(6.4, 4.0), dpi=200)
        result.figure.subplots.assert_called_once_with(1, 1, squeeze=False)
        axes = result.panels.flat[0]
        axes.bar.assert_called_once_with([0, 1, 2], [3, 1, 2], 0.75, label="A", color=BLUE)
        axes.set_ylabel.assert_not_called()
        axes.legend.assert_not_called()
        self.check_style(axes, "Titles", ["2020", "2021", "2022"])

    def test_chart_drops_the_empty_panels_of_the_last_row(self):
        result = chart(plan_source([single(), single(), single()]), 2, 2)
        self.assertEqual((result.code, result.errors), (0, ""))
        result.factory.assert_called_once_with(figsize=(12.8, 8.0), dpi=200)
        result.figure.subplots.assert_called_once_with(2, 2, squeeze=False)
        result.figure.delaxes.assert_called_once_with(result.panels.flat[3])

    def test_chart_accepts_one_chart_dict_as_the_plan(self):
        result = chart(plan_source(single()))
        self.assertEqual((result.code, result.errors), (0, ""))
        result.factory.assert_called_once_with(figsize=(6.4, 4.0), dpi=200)
        self.assertIn(f"{EXIT}code=0 charts=1\n", result.output)

    def test_chart_gives_whole_number_ticks_to_whole_number_values_only(self):
        whole = chart(plan_source([single("Failed", "bar", series=[{"name": "Failed", "values": [3, 5, 2]}])]))
        self.assertEqual((whole.code, whole.errors), (0, ""))
        locator = whole.panels.flat[0].yaxis.set_major_locator.call_args.args[0]
        self.assertIsInstance(locator, MaxNLocator)
        for high in (3.15, 21, 53.5):
            with self.subTest(high=high):
                ticks = [value for value in locator.tick_values(0, high) if 0 <= value <= high]
                self.assertTrue(all(value.is_integer() for value in ticks), ticks)
                steps = {second - first for first, second in itertools.pairwise(ticks)}
                self.assertEqual(len(steps), 1, ticks)
                (step,) = steps
                self.assertIn(step / 10 ** math.floor(math.log10(step)), {1, 2, 5, 10}, ticks)
        split = chart(plan_source([single("Change", "line", series=[{"name": "Change", "values": [-2.5, 0.5, 4.5]}])]))
        self.assertEqual((split.code, split.errors), (0, ""))
        split.panels.flat[0].yaxis.set_major_locator.assert_not_called()

    def test_chart_checks_the_whole_plan_before_it_draws_anything(self):
        result = chart(plan_source([bars(), single(kind="pie")]))
        self.assertEqual((result.code, result.errors, result.folder), (2, "", False))
        result.factory.assert_not_called()
        self.assertEqual(
            result.output,
            f"{ENTRY}command=chart plan={result.plan} out={result.out}\n"
            + f"{FAIL}error=chart 1 of the plan {result.plan} has kind 'pie' outside bar and line\n"
            + f"{EXIT}code=2\n",
        )

    def test_chart_refuses_a_plan_that_holds_neither_a_chart_nor_a_list(self):
        result = chart("def charts():\n    return None\n")
        self.assertEqual((result.code, result.errors, result.folder), (2, "", False))
        result.factory.assert_not_called()
        self.assertIn(f"{FAIL}error=the plan {result.plan} holds no chart and no list of charts\n", result.output)

    def test_chart_stops_with_1_on_a_plan_it_cannot_load(self):
        cases = [
            (None, "error=FileNotFoundError:"),
            ("TITLE = 1\n", "error=ValueError: the plan {plan} exports no charts function"),
            ("def charts(:\n", "error=SyntaxError:"),
            ("def charts():\n    return 1 / 0\n", "error=ZeroDivisionError:"),
        ]
        for source, cause in cases:
            with self.subTest(source=source):
                result = chart(source)
                self.assertEqual((result.code, result.errors, result.folder), (1, "", False))
                result.factory.assert_not_called()
                self.assertIn(cause.format(plan=result.plan), result.output)
                self.assertTrue(result.output.endswith(f"{EXIT}code=1\n"), result.output)


class KillTreeCase(unittest.TestCase):
    def run_kill(self, ps: SimpleNamespace, pid: int = 4242) -> str:
        out = io.StringIO()
        with mock.patch.object(pictures, "psutil", ps), contextlib.redirect_stdout(out):
            pictures.kill_tree(pid)
        return out.getvalue()

    def test_kill_tree_kills_the_children_before_the_parent_and_reports_a_kill_it_cannot_make(self):
        order = []
        root, child = mock.Mock(), mock.Mock()
        child.pid = 4243
        root.children.return_value = [child]
        root.kill.side_effect = lambda: order.append("root")

        def refused():
            order.append("child")
            raise psutil.AccessDenied(4243)

        child.kill.side_effect = refused
        ps = SimpleNamespace(
            Process=mock.Mock(return_value=root), wait_procs=mock.Mock(return_value=([], [])), Error=psutil.Error
        )
        output = self.run_kill(ps)
        ps.Process.assert_called_once_with(4242)
        root.children.assert_called_once_with(recursive=True)
        self.assertEqual(order, ["child", "root"])
        ps.wait_procs.assert_called_once_with([child, root], timeout=5)
        self.assertEqual(output.splitlines()[0], "[pipelines] entry name=kill pid=4242")
        self.assertTrue(
            output.splitlines()[1].startswith("[pipelines] fail name=kill pid=4243 error=AccessDenied"), output
        )
        self.assertEqual(output.splitlines()[2], "[pipelines] exit name=kill pid=4242 alive=[]")

    def test_kill_tree_skips_a_process_that_is_already_gone(self):
        gone = psutil.NoSuchProcess(4242)
        ps = SimpleNamespace(
            Process=mock.Mock(side_effect=gone), wait_procs=mock.Mock(return_value=([], [])), Error=psutil.Error
        )
        output = self.run_kill(ps)
        ps.wait_procs.assert_not_called()
        self.assertEqual(output.splitlines()[1], f"[pipelines] skip name=kill pid=4242 error=NoSuchProcess: {gone}")
        self.assertEqual(len(output.splitlines()), 2)
        self.assertTrue(
            output.splitlines()[1].startswith("[pipelines] skip name=kill pid=4242 error=NoSuchProcess"), output
        )


class DiagramCase(unittest.TestCase):
    def test_diagram_pipes_the_source_to_plantuml_and_writes_its_png(self):
        png = png_bytes()
        result = diagram(png)
        self.assertEqual((result.code, result.errors, result.written), (0, "", png))
        result.finder.assert_called_once_with("plantuml")
        result.popen.assert_called_once_with(
            [BINARY, *FLAGS],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=result.source.parent,
        )
        self.assertEqual(result.process.calls, [(SOURCE.encode("utf-8"), 120)])
        result.kill.assert_not_called()
        self.assertEqual(
            result.output,
            f"{ENTRY}command=diagram source={result.source} out={result.out}\n"
            + f"[pipelines] entry name=render binary={BINARY} source={result.source}\n"
            + "[pipelines] exit name=render code=0\n"
            + f"{STEP}write path={result.out} size=3x2 bytes={len(png)}\n"
            + f"{EXIT}code=0 size=3x2\n",
        )

    def test_diagram_reports_the_text_of_plantuml_on_a_failed_render(self):
        cases = [
            (
                b"",
                b"Error line 2 in file: stdin\nSyntax error\n",
                200,
                "plantuml exited with 200: Error line 2 in file: stdin Syntax error",
            ),
            (b"<html>not a picture</html>", b"", 0, "plantuml wrote no png"),
            (png_bytes() * 2, b"", 0, "plantuml wrote 2 pictures, 1 expected"),
        ]
        for png, report, code, cause in cases:
            with self.subTest(cause=cause):
                result = diagram(png, report, code)
                self.assertEqual((result.code, result.errors, result.written), (1, "", None))
                result.kill.assert_not_called()
                self.assertEqual(
                    result.output.splitlines()[2:],
                    [f"[pipelines] fail name=render error={cause}", f"{EXIT}code=1"],
                )

    def test_diagram_stops_with_1_when_the_plantuml_binary_is_missing(self):
        result = diagram(found=None)
        self.assertEqual((result.code, result.errors, result.written), (1, "", None))
        result.popen.assert_not_called()
        self.assertEqual(
            result.output.splitlines()[1:],
            ["[pipelines] fail name=diagram error=the plantuml binary is not on the path", f"{EXIT}code=1"],
        )

    def test_diagram_stops_a_plantuml_that_runs_past_the_limit_and_kills_its_tree(self):
        result = diagram(first=subprocess.TimeoutExpired(["plantuml"], 120))
        self.assertEqual((result.code, result.errors, result.written), (1, "", None))
        result.kill.assert_called_once_with(4242)
        self.assertEqual([call[1] for call in result.process.calls], [120, 5])
        self.assertEqual(
            result.output.splitlines()[2:],
            [
                "[pipelines] fail name=render error=plantuml ran for more than 120 seconds and was stopped",
                f"{EXIT}code=1",
            ],
        )

    def test_diagram_never_starts_plantuml_for_a_missing_source(self):
        result = diagram(source=None)
        self.assertEqual((result.code, result.errors, result.written), (1, "", None))
        result.popen.assert_not_called()
        self.assertIn(f"{FAIL}error=FileNotFoundError:", result.output)


class UsageCase(unittest.TestCase):
    def test_no_command_or_an_unknown_one_prints_the_usage_of_the_4_commands(self):
        shapes = [[], ["collect"], ["--plan", "p"], ["chart", "--plan", "p", "--out", "o", "--extra"]]
        for shape in shapes:
            with self.subTest(shape=shape):
                code, output, errors = called(shape)
                self.assertEqual((code, output), (2, ""))
                self.assertTrue(errors.startswith(ARGUMENTS), errors)
                self.assertIn(USAGE, errors)

    def test_arguments_of_another_shape_print_the_usage_of_their_command(self):
        shapes = [
            ("chart", ["--plan", "p"]),
            ("fit", ["--in", "a.png"]),
            ("extract", ["--deck", "d.pptx", "--slide", "1"]),
            ("extract", ["--deck", "d.pptx", "--slide", "x", "--out-dir", "o"]),
            ("diagram", ["--source", "a.puml"]),
        ]
        for command, shape in shapes:
            with self.subTest(shape=shape):
                code, output, errors = called([command, *shape])
                self.assertEqual((code, output), (2, ""))
                self.assertTrue(errors.startswith(ARGUMENTS), errors)
                self.assertIn(USAGES[command], errors)

    def test_a_width_or_height_below_1_or_without_a_number_exits_2(self):
        shapes = [
            ["--width", "0"],
            ["--width", "1000", "--height", "0"],
            ["--width", "-5"],
            ["--width", "1000", "--height", "-1"],
            ["--width", "x"],
        ]
        for shape in shapes:
            with self.subTest(shape=shape):
                code, output, errors = called(["fit", "--in", "a.png", "--out", "b.png", *shape])
                self.assertEqual((code, output), (2, ""))
                self.assertTrue(errors.startswith(ARGUMENTS), errors)


if __name__ == "__main__":
    unittest.main()
