import argparse
import contextlib
import importlib.util
import io
import math
import numbers
import sys
from pathlib import Path
from shutil import copyfile, which
from subprocess import PIPE, Popen, TimeoutExpired
from typing import Never, TextIO

import matplotlib
import psutil
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator
from PIL import Image
from pptx import Presentation
from pptx.oxml.ns import qn

from pipelines.config import EXIT_FAIL, EXIT_OK, EXIT_USAGE, WRITE_ENCODING
from pipelines.config.pictures import (
    ARGUMENTS,
    AXIS,
    BACKEND,
    BAD_BOX_SIZE,
    BAD_KEY,
    BAD_KIND,
    BAD_PICTURE_SIZE,
    BAD_VALUE,
    BAR,
    BAR_SHARE,
    BINARY_EXIT,
    BINARY_NO_PICTURE,
    BINARY_NOT_RUN,
    BINARY_PICTURES,
    BINARY_TIMEOUT,
    BLIP_QUERY,
    BOTH_AXES,
    BOTTOM_MARGIN,
    CHART,
    CHART_KEYS,
    CHART_PLACE,
    CHART_USAGE,
    CHARTS,
    COLORS,
    COMMAND,
    COPY,
    DECK_OPTION,
    DIAGRAM,
    DIAGRAM_SECONDS,
    DIAGRAM_USAGE,
    DPI,
    DPI_KEY,
    DPI_SIDES,
    EMBED_ATTRIBUTE,
    EXTRACT,
    EXTRACT_USAGE,
    FIGURE_HEIGHT,
    FIGURE_WIDTH,
    FIRST_INDEX,
    FIRST_SLIDE,
    FIT,
    FIT_USAGE,
    GRID,
    GRID_AXIS,
    HAIRLINE_PT,
    HALF,
    HEIGHT_OPTION,
    HIDDEN_SIDES,
    IMAGE,
    IN_OPTION,
    INK,
    KILL,
    KILL_SECONDS,
    KIND,
    KINDS,
    LABEL_PT,
    LABELS,
    LEFT,
    LEFT_MARGIN,
    LEGEND_ANCHOR,
    LEGEND_PAD,
    LEGEND_PLACE,
    LINE,
    LINE_PT,
    LINK_ATTRIBUTE,
    LIST,
    MARKER,
    MARKER_EDGE_PT,
    MARKER_PT,
    MINIMUM_PIXEL,
    MISSING_BINARY,
    MUTED,
    NEEDS_PIXELS,
    NO_CHARTS,
    NO_CHARTS_FUNCTION,
    NO_KEY,
    NO_PLAN_LOADER,
    NO_SERIES,
    NO_VALUES,
    NOT_A_CHART,
    NOT_A_PLAN,
    NOT_A_SERIES,
    NUMBER_LIST,
    ONE_OR_MORE,
    OUT_DIR_OPTION,
    OUT_OPTION,
    PAD_IN,
    PALETTE_MODES,
    PANEL_COLUMNS,
    PANEL_SPACE,
    PICTURE_FILE,
    PICTURE_LIMIT,
    PLAN,
    PLAN_MODULE,
    PLAN_OPTION,
    PLANTUML,
    PLANTUML_FLAGS,
    PNG_SIGNATURE,
    PROGRAM,
    RC,
    READ,
    RENDER,
    REPLACE,
    RESIZE,
    RGBA,
    RIGHT_MARGIN,
    ROW_SPACE,
    SAVE,
    SERIES,
    SERIES_KEYS,
    SERIES_NAME,
    SERIES_PLACE,
    SHOWN_SIDES,
    SIZE,
    SLIDE,
    SLIDE_NUMBER_DIGITS,
    SLIDE_OPTION,
    SLIDE_RANGE,
    SOURCE_OPTION,
    STEP,
    SUBCOMMAND,
    SURFACE,
    TEXT,
    TEXT_LIST,
    TICK_LENGTH,
    TICK_PT,
    TIGHT,
    TITLE,
    TITLE_PAD_PT,
    TITLE_PT,
    TOP_MARGIN,
    USAGE,
    VALUE_COUNT,
    VALUES,
    WHOLE_STEPS,
    WIDTH_OPTION,
    WRITE,
    YLABEL,
)
from pipelines.trace import ENTRY, EXIT, FAIL, PREFIX, SKIP, emit


class Refused(ValueError):
    pass


def fail(name: str, detail: str, stream: TextIO | None = None) -> None:
    emit(PREFIX, FAIL, name, " ".join(detail.split()), stream)


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> Never:
        fail(ARGUMENTS, f"error={message}", sys.stderr)
        super().error(message)


def positive_pixels(text: str) -> int:
    value = int(text)
    if value < MINIMUM_PIXEL:
        raise argparse.ArgumentTypeError(NEEDS_PIXELS)
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(prog=PROGRAM, usage=USAGE, allow_abbrev=False, color=False)
    commands = parser.add_subparsers(dest=SUBCOMMAND, required=True, parser_class=Parser)
    chart = commands.add_parser(CHART, usage=CHART_USAGE)
    chart.add_argument(PLAN_OPTION, type=Path, required=True)
    chart.add_argument(OUT_OPTION, type=Path, required=True)
    fit = commands.add_parser(FIT, usage=FIT_USAGE)
    fit.add_argument(IN_OPTION, dest=IMAGE, type=Path, required=True)
    fit.add_argument(OUT_OPTION, type=Path, required=True)
    fit.add_argument(WIDTH_OPTION, type=positive_pixels, required=True)
    fit.add_argument(HEIGHT_OPTION, type=positive_pixels)
    extract = commands.add_parser(EXTRACT, usage=EXTRACT_USAGE)
    extract.add_argument(DECK_OPTION, type=Path, required=True)
    extract.add_argument(SLIDE_OPTION, type=int, nargs=ONE_OR_MORE, required=True)
    extract.add_argument(OUT_DIR_OPTION, type=Path, required=True)
    diagram = commands.add_parser(DIAGRAM, usage=DIAGRAM_USAGE)
    diagram.add_argument(SOURCE_OPTION, type=Path, required=True)
    diagram.add_argument(OUT_OPTION, type=Path, required=True)
    return parser


def size_text(size: tuple[int, int]) -> str:
    return SIZE.format(width=size[0], height=size[1])


def load_plan(path: Path) -> object:
    spec = importlib.util.spec_from_file_location(PLAN_MODULE, path)
    if spec is None or spec.loader is None:
        raise ValueError(NO_PLAN_LOADER.format(path=path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    charts = getattr(module, CHARTS, None)
    if not callable(charts):
        raise ValueError(NO_CHARTS_FUNCTION.format(path=path, charts=CHARTS))
    return charts()


def finite(value: object) -> bool:
    return isinstance(value, numbers.Real) and not isinstance(value, bool) and math.isfinite(value)


def checked_series(series: object, labels: list, place: str) -> None:
    if not isinstance(series, dict):
        raise Refused(NOT_A_SERIES.format(place=place))
    for key in SERIES_KEYS:
        if key not in series:
            raise Refused(NO_KEY.format(place=place, key=key))
    if not isinstance(series[SERIES_NAME], str):
        raise Refused(BAD_KEY.format(place=place, key=SERIES_NAME, needs=TEXT))
    values = series[VALUES]
    if not isinstance(values, list):
        raise Refused(BAD_KEY.format(place=place, key=VALUES, needs=NUMBER_LIST))
    if not values:
        raise Refused(NO_VALUES.format(place=place))
    if len(values) != len(labels):
        raise Refused(VALUE_COUNT.format(place=place, values=len(values), labels=len(labels)))
    for value in values:
        if not finite(value):
            raise Refused(BAD_VALUE.format(place=place, value=value))


def checked_charts(plan: object, path: Path) -> list[dict]:
    if isinstance(plan, dict):
        plan = [plan]
    else:
        try:
            plan = list(plan)
        except TypeError:
            raise Refused(NOT_A_PLAN.format(path=path)) from None
    if not plan:
        raise Refused(NO_CHARTS.format(path=path))
    checked = []
    for index, chart in enumerate(plan):
        place = CHART_PLACE.format(index=index, path=path)
        if not isinstance(chart, dict):
            raise Refused(NOT_A_CHART.format(place=place))
        for key in CHART_KEYS:
            if key not in chart:
                raise Refused(NO_KEY.format(place=place, key=key))
        if chart[KIND] not in KINDS:
            raise Refused(BAD_KIND.format(place=place, kind=chart[KIND]))
        if not isinstance(chart[TITLE], str):
            raise Refused(BAD_KEY.format(place=place, key=TITLE, needs=TEXT))
        labels = chart[LABELS]
        if not isinstance(labels, list) or not all(isinstance(label, str) for label in labels):
            raise Refused(BAD_KEY.format(place=place, key=LABELS, needs=TEXT_LIST))
        if not isinstance(chart[SERIES], list):
            raise Refused(BAD_KEY.format(place=place, key=SERIES, needs=LIST))
        if chart.get(YLABEL) is not None and not isinstance(chart[YLABEL], str):
            raise Refused(BAD_KEY.format(place=place, key=YLABEL, needs=TEXT))
        if not chart[SERIES]:
            raise Refused(NO_SERIES.format(place=place))
        for number, series in enumerate(chart[SERIES]):
            checked_series(series, labels, SERIES_PLACE.format(number=number, index=index, path=path))
        checked.append(chart)
    return checked


def panel_grid(count: int) -> tuple[int, int]:
    columns = min(count, PANEL_COLUMNS)
    return columns, math.ceil(count / columns)


def series_color(offset: int) -> str:
    return COLORS[offset % len(COLORS)]


def finish(axes) -> None:
    for side in HIDDEN_SIDES:
        axes.spines[side].set_visible(False)
    for side in SHOWN_SIDES:
        axes.spines[side].set_color(AXIS)
        axes.spines[side].set_linewidth(HAIRLINE_PT)
    axes.tick_params(axis=BOTH_AXES, colors=MUTED, labelsize=TICK_PT, length=TICK_LENGTH)
    axes.grid(axis=GRID_AXIS, color=GRID, linewidth=HAIRLINE_PT)
    axes.set_axisbelow(True)


def draw_bars(axes, chart: dict) -> None:
    series = chart[SERIES]
    slots = len(chart[LABELS])
    width = BAR_SHARE / len(series)
    for offset, item in enumerate(series):
        shift = (offset - (len(series) - 1) * HALF) * width
        axes.bar(
            [slot + shift for slot in range(slots)],
            item[VALUES],
            width,
            label=item[SERIES_NAME],
            color=series_color(offset),
        )


def draw_lines(axes, chart: dict) -> None:
    for offset, item in enumerate(chart[SERIES]):
        color = series_color(offset)
        axes.plot(
            list(range(len(chart[LABELS]))),
            item[VALUES],
            label=item[SERIES_NAME],
            color=color,
            linewidth=LINE_PT,
            marker=MARKER,
            markersize=MARKER_PT,
            markerfacecolor=color,
            markeredgecolor=SURFACE,
            markeredgewidth=MARKER_EDGE_PT,
        )


DRAWERS = {BAR: draw_bars, LINE: draw_lines}


def draw_chart(axes, chart: dict) -> None:
    axes.set_xticks(list(range(len(chart[LABELS]))), chart[LABELS])
    DRAWERS[chart[KIND]](axes, chart)
    if all(float(value).is_integer() for item in chart[SERIES] for value in item[VALUES]):
        axes.yaxis.set_major_locator(MaxNLocator(steps=WHOLE_STEPS, integer=True))
    axes.set_title(chart[TITLE], loc=LEFT, color=INK, fontsize=TITLE_PT, pad=TITLE_PAD_PT)
    if chart.get(YLABEL):
        axes.set_ylabel(chart[YLABEL], color=MUTED, fontsize=LABEL_PT)
    if len(chart[SERIES]) > 1:
        axes.legend(
            loc=LEGEND_PLACE,
            bbox_to_anchor=LEGEND_ANCHOR,
            ncols=len(chart[SERIES]),
            borderaxespad=LEGEND_PAD,
            frameon=False,
            fontsize=TICK_PT,
            labelcolor=INK,
        )
    finish(axes)


def draw_charts(charts: list[dict], out: Path) -> None:
    columns, rows = panel_grid(len(charts))
    matplotlib.use(BACKEND)
    with matplotlib.rc_context(RC):
        figure = Figure(figsize=(FIGURE_WIDTH * columns, FIGURE_HEIGHT * rows), dpi=DPI)
        panels = figure.subplots(rows, columns, squeeze=False)
        for axes, chart in zip(panels.flat, charts, strict=False):
            draw_chart(axes, chart)
        for index in range(len(charts), rows * columns):
            figure.delaxes(panels.flat[index])
        figure.subplots_adjust(
            left=LEFT_MARGIN,
            right=RIGHT_MARGIN,
            bottom=BOTTOM_MARGIN,
            top=TOP_MARGIN,
            wspace=PANEL_SPACE,
            hspace=ROW_SPACE,
        )
        out.parent.mkdir(parents=True, exist_ok=True)
        figure.savefig(out, dpi=DPI, bbox_inches=TIGHT, pad_inches=PAD_IN, facecolor=SURFACE)


def chart_picture(options: argparse.Namespace) -> tuple[int, str]:
    charts = checked_charts(load_plan(options.plan), options.plan)
    kinds = [chart[KIND] for chart in charts]
    emit(PREFIX, STEP, PLAN, f"charts={len(charts)} bar={kinds.count(BAR)} line={kinds.count(LINE)}")
    draw_charts(charts, options.out)
    emit(PREFIX, STEP, WRITE, f"path={options.out} charts={len(charts)}")
    return EXIT_OK, f"charts={len(charts)}"


def fitted_size(width: int, height: int, box_width: int, box_height: int) -> tuple[int, int]:
    if min(width, height) < MINIMUM_PIXEL:
        raise ValueError(BAD_PICTURE_SIZE.format(width=width, height=height))
    if min(box_width, box_height) < MINIMUM_PIXEL:
        raise Refused(BAD_BOX_SIZE.format(width=box_width, height=box_height))
    if width <= box_width and height <= box_height:
        return width, height
    scale = min(box_width / width, box_height / height)
    return max(MINIMUM_PIXEL, round(width * scale)), max(MINIMUM_PIXEL, round(height * scale))


def file_name(stem: str, number: int, index: int, ext: str) -> str:
    return PICTURE_FILE.format(stem=stem, number=number, digits=SLIDE_NUMBER_DIGITS, index=index, ext=ext)


def kept_dpi(info: dict) -> tuple[float, ...]:
    dpi = tuple(float(value) for value in info.get(DPI_KEY, ()))
    return dpi if len(dpi) == DPI_SIDES and all(math.isfinite(value) and value > 0 for value in dpi) else ()


def fit_picture(options: argparse.Namespace) -> tuple[int, str]:
    box = (options.width, options.width if options.height is None else options.height)
    try:
        with Image.open(options.image) as image:
            image.load()
            target = fitted_size(*image.size, *box)
            emit(PREFIX, STEP, READ, f"path={options.image} size={size_text(image.size)} box={size_text(box)}")
            if target != image.size:
                source = image.convert(RGBA) if image.mode in PALETTE_MODES else image
                picture, action = source.resize(target, Image.Resampling.LANCZOS), RESIZE
            elif image.format == Image.registered_extensions().get(options.out.suffix.lower()):
                picture, action = None, COPY
            else:
                picture, action = image.copy(), SAVE
            dpi = kept_dpi(image.info)
    except OSError as error:
        fail(READ, f"path={options.image} error={type(error).__name__}: {error}")
        return EXIT_FAIL, ""
    options.out.parent.mkdir(parents=True, exist_ok=True)
    if picture is None:
        copyfile(options.image, options.out)
    else:
        picture.save(options.out, **{DPI_KEY: dpi} if dpi else {})
    emit(PREFIX, STEP, WRITE, f"path={options.out} size={size_text(target)} action={action}")
    return EXIT_OK, f"size={size_text(target)}"


def slide_parts(slide: object) -> list:
    parts, names = [], set()
    for blip in slide.element.xpath(BLIP_QUERY):
        rid = blip.get(qn(EMBED_ATTRIBUTE)) or blip.get(qn(LINK_ATTRIBUTE))
        relation = slide.part.rels.get(rid) if rid else None
        if relation is None or relation.is_external:
            continue
        part = relation.target_part
        if str(part.partname) in names:
            continue
        names.add(str(part.partname))
        parts.append(part)
    return parts


def extract_pictures(options: argparse.Namespace) -> tuple[int, str]:
    slides = Presentation(str(options.deck)).slides
    numbers, count = sorted(set(options.slide)), len(slides)
    emit(PREFIX, STEP, READ, f"deck={options.deck} slides={count} wanted={numbers}")
    written = skipped = 0
    for number in numbers:
        if not FIRST_SLIDE <= number <= count:
            emit(PREFIX, SKIP, SLIDE, f"number={number} {SLIDE_RANGE.format(count=count)}")
            skipped += 1
            continue
        parts = slide_parts(slides[number - FIRST_SLIDE])
        emit(PREFIX, STEP, SLIDE, f"number={number} pictures={len(parts)}")
        if parts:
            options.out_dir.mkdir(parents=True, exist_ok=True)
        for index, part in enumerate(parts, FIRST_INDEX):
            target = options.out_dir / file_name(options.deck.stem, number, index, part.partname.ext)
            blob = part.blob
            target.write_bytes(blob)
            emit(PREFIX, STEP, WRITE, f"path={target} bytes={len(blob)}")
            written += 1
    return EXIT_OK, f"written={written} skipped={skipped}"


def reported(cause: str, report: str) -> str:
    return f"{cause}: {report}" if report else cause


def kill_tree(pid: int) -> None:
    emit(PREFIX, ENTRY, KILL, f"pid={pid}")
    try:
        root = psutil.Process(pid)
        family = [*root.children(recursive=True), root]
    except psutil.Error as error:
        emit(PREFIX, SKIP, KILL, f"pid={pid} error={type(error).__name__}: {error}")
        return
    for member in family:
        try:
            member.kill()
        except psutil.Error as error:
            fail(KILL, f"pid={member.pid} error={type(error).__name__}: {error}")
    _, alive = psutil.wait_procs(family, timeout=KILL_SECONDS)
    emit(PREFIX, EXIT, KILL, f"pid={pid} alive={[member.pid for member in alive]}")


def run_plantuml(binary: str, source: Path) -> bytes | None:
    text = source.read_bytes()
    emit(PREFIX, ENTRY, RENDER, f"binary={binary} source={source}")
    try:
        process = Popen([binary, *PLANTUML_FLAGS], stdin=PIPE, stdout=PIPE, stderr=PIPE, cwd=source.parent)
    except OSError as error:
        fail(RENDER, f"error={BINARY_NOT_RUN.format(name=PLANTUML, error=type(error).__name__)}")
        return None
    try:
        out, err = process.communicate(input=text, timeout=DIAGRAM_SECONDS)
    except TimeoutExpired:
        kill_tree(process.pid)
        with contextlib.suppress(TimeoutExpired):
            process.communicate(timeout=KILL_SECONDS)
        fail(RENDER, f"error={BINARY_TIMEOUT.format(name=PLANTUML, seconds=DIAGRAM_SECONDS)}")
        return None
    report = " ".join(err.decode(WRITE_ENCODING, REPLACE).split())
    if process.returncode != EXIT_OK:
        fail(RENDER, f"error={reported(BINARY_EXIT.format(name=PLANTUML, code=process.returncode), report)}")
        return None
    pictures = out.count(PNG_SIGNATURE)
    if pictures < PICTURE_LIMIT:
        fail(RENDER, f"error={reported(BINARY_NO_PICTURE.format(name=PLANTUML), report)}")
        return None
    if pictures > PICTURE_LIMIT:
        fail(RENDER, f"error={BINARY_PICTURES.format(name=PLANTUML, count=pictures, expected=PICTURE_LIMIT)}")
        return None
    emit(PREFIX, EXIT, RENDER, f"code={process.returncode} {report}".rstrip())
    return out


def render_diagram(options: argparse.Namespace) -> tuple[int, str]:
    binary = which(PLANTUML)
    if binary is None:
        fail(DIAGRAM, f"error={MISSING_BINARY.format(name=PLANTUML)}")
        return EXIT_FAIL, ""
    png = run_plantuml(binary, options.source)
    if png is None:
        return EXIT_FAIL, ""
    try:
        with Image.open(io.BytesIO(png)) as picture:
            size = picture.size
    except OSError as error:
        fail(RENDER, f"error={reported(BINARY_NO_PICTURE.format(name=PLANTUML), type(error).__name__)}")
        return EXIT_FAIL, ""
    options.out.parent.mkdir(parents=True, exist_ok=True)
    options.out.write_bytes(png)
    emit(PREFIX, STEP, WRITE, f"path={options.out} size={size_text(size)} bytes={len(png)}")
    return EXIT_OK, f"size={size_text(size)}"


WORK = {CHART: chart_picture, FIT: fit_picture, EXTRACT: extract_pictures, DIAGRAM: render_diagram}


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    try:
        options = build_parser().parse_args(arguments)
    except SystemExit as error:
        return error.code
    code = EXIT_FAIL
    detail = ""
    options_text = " ".join(f"{name}={value}" for name, value in vars(options).items())
    emit(PREFIX, ENTRY, COMMAND, options_text)
    try:
        code, detail = WORK[options.command](options)
    except Refused as error:
        fail(COMMAND, f"error={error}")
        code, detail = EXIT_USAGE, ""
    except Exception as error:
        fail(COMMAND, f"error={type(error).__name__}: {error}")
        code, detail = EXIT_FAIL, ""
    emit(PREFIX, EXIT, COMMAND, f"code={code} {detail}".rstrip())
    return code


if __name__ == "__main__":
    sys.exit(main())
