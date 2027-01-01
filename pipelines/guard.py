import json
import math
import subprocess
import sys
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import psutil

from pipelines.config import EXIT_FAIL, EXIT_OK, EXIT_USAGE, READ_ENCODING, WRITE_ENCODING
from pipelines.config.guard import (
    ACTIVE_OPTION,
    CAP_GB,
    COMMAND,
    COMMAND_PATH_END,
    DECODE_ERRORS,
    GIB,
    LOCAL_TIME_FORMAT,
    LOG_OPTION,
    NODE,
    OPTION_PREFIX,
    PROGRESS_DIR_OPTION,
    QUOTA_GLOB,
    QUOTA_HALT_PERCENT,
    QUOTA_LIMIT_TYPE,
    QUOTA_MARKER,
    QUOTA_RESET_EARLIEST_MS,
    QUOTA_RESET_LIMIT_MS,
    QUOTA_TIMEOUT_SECONDS,
    SECONDS_PER_MINUTE,
    SILENCE_MINUTES,
    STAMP_FORMAT,
    UNKNOWN,
    USAGE,
)
from pipelines.trace import ENTRY, EXIT, FAIL, PREFIX, emit, line

UNREADABLE = (OSError, psutil.Error)


@dataclass(frozen=True)
class ProcessRow:
    pid: int
    parent: int
    name: str
    working_set: int
    started: float
    cwd: str = ""
    command: str = ""


@dataclass(frozen=True)
class Census:
    rows: tuple[ProcessRow, ...]
    unreadable: int
    total: int


@dataclass(frozen=True)
class Arguments:
    progress_dir: Path | None
    active: tuple[str, ...]
    log: Path | None


@dataclass(frozen=True)
class Report:
    lines: tuple[str, ...]
    triggered: bool = False
    skipped: bool = False


type Runner = Callable[..., subprocess.CompletedProcess[str]]
type Query = Callable[[Path], str]
type Walk = Callable[[], Census]


def usage_script(home: Path) -> Path | None:
    found = sorted(home.glob(QUOTA_GLOB), key=lambda path: path.stat().st_mtime)
    return found[-1] if found else None


def run_node(script: Path, run: Runner = subprocess.run) -> str:
    try:
        result = run(
            [NODE, str(script)],
            capture_output=True,
            check=False,
            encoding=READ_ENCODING,
            errors=DECODE_ERRORS,
            timeout=QUOTA_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired as error:
        raise TimeoutError(f"usage script timed out after {QUOTA_TIMEOUT_SECONDS} seconds") from error
    except OSError as error:
        raise OSError(f"node run failed: {error}") from error
    if result.returncode != 0:
        trouble = result.stderr.strip().splitlines()[:1]
        raise OSError(f"usage script exit {result.returncode}: {trouble[0] if trouble else UNKNOWN}")
    return result.stdout


def query_quota(home: Path, run: Runner = subprocess.run) -> str:
    script = usage_script(home)
    if script is None:
        raise FileNotFoundError(f"usage script missing under {home}")
    return run_node(script, run)


def read_quota(text: str) -> dict[str, Any] | None:
    marker = text.rfind(QUOTA_MARKER)
    start = text.find("{", marker) if marker >= 0 else -1
    if start < 0:
        return None
    try:
        payload, _ = json.JSONDecoder().raw_decode(text, start)
    except ValueError:
        return None
    return payload if isinstance(payload, dict) else None


def measured(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value) and value >= 0


def quota_reading(payload: dict[str, Any]) -> tuple[float | None, int | None]:
    percentage: float | None = None
    reset: int | None = None
    limits = payload.get("limits")
    for limit in limits if isinstance(limits, list) else ():
        if not isinstance(limit, dict) or limit.get("type") != QUOTA_LIMIT_TYPE:
            continue
        value = limit.get("percentage")
        if measured(value) and (percentage is None or value > percentage):
            percentage = value
        stamp = limit.get("nextResetTime")
        if measured(stamp) and QUOTA_RESET_EARLIEST_MS <= stamp < QUOTA_RESET_LIMIT_MS:
            reset = stamp if reset is None else min(reset, stamp)
    return percentage, reset


def quota_check(text: str) -> Report:
    payload = read_quota(text)
    if payload is None:
        return Report((f"skip quota no JSON object after {QUOTA_MARKER!r}",), skipped=True)
    percentage, reset = quota_reading(payload)
    if percentage is None:
        return Report((f"skip quota no {QUOTA_LIMIT_TYPE} percentage in the payload",), skipped=True)
    local = UNKNOWN if reset is None else time.strftime(LOCAL_TIME_FORMAT, time.localtime(reset / 1000))
    lines = [f"quota={percentage}% reset={local}"]
    if percentage >= QUOTA_HALT_PERCENT:
        lines.append("trigger quota")
    return Report(tuple(lines), triggered=len(lines) == 2)


def path_key(value: str) -> str:
    return value.replace("\\", "/").casefold().rstrip("/")


def inside(value: str, repo: str) -> bool:
    key = path_key(value)
    return bool(key) and (key == repo or key.startswith(f"{repo}/"))


def mentions(value: str, repo: str) -> bool:
    key = path_key(value)
    found = key.find(repo)
    while found >= 0:
        end = found + len(repo)
        if end == len(key) or key[end] in COMMAND_PATH_END:
            return True
        found = key.find(repo, end)
    return False


def members(rows: Iterable[ProcessRow], repo: str) -> list[ProcessRow]:
    root = path_key(repo)
    rows = tuple(rows)
    children: dict[int, list[ProcessRow]] = {}
    for row in rows:
        children.setdefault(row.parent, []).append(row)
    found: set[int] = set()
    pending = [row for row in rows if inside(row.cwd, root) or mentions(row.command, root)]
    while pending:
        row = pending.pop()
        if row.pid in found:
            continue
        found.add(row.pid)
        pending.extend(child for child in children.get(row.pid, ()) if row.started <= child.started)
    return sorted((row for row in rows if row.pid in found), key=lambda row: (row.started, row.pid))


def memory_cap(total: int) -> int:
    return min(CAP_GB * GIB, total)


def memory_check(rows: Iterable[ProcessRow], total: int, repo: str) -> Report:
    found = members(rows, repo)
    used = sum(row.working_set for row in found)
    cap = memory_cap(total)
    lines = [f"memory={used / GIB:.2f} GB cap={cap // GIB} processes={len(found)}"]
    if used > cap:
        lines.append(f"trigger memory oldest={found[0].pid} name={found[0].name}")
    return Report(tuple(lines), triggered=used > cap)


def progress_check(progress_dir: Path | None, active: tuple[str, ...], now: float) -> Report:
    lines = []
    skipped = False
    triggered = False
    for name in active:
        written = now
        try:
            written = (progress_dir / name).stat().st_mtime
        except OSError as error:
            cause = "file missing" if isinstance(error, FileNotFoundError) else f"{type(error).__name__}: {error}"
            lines.append(f"skip progress {name}: {cause}")
            skipped = True
        silent = now - written
        lines.append(f"progress {name}={int(max(0.0, silent) // SECONDS_PER_MINUTE)} min")
        if silent >= SILENCE_MINUTES * SECONDS_PER_MINUTE:
            lines.append(f"trigger stuck {name}")
            triggered = True
    return Report(tuple(lines), triggered=triggered, skipped=skipped)


def read(process: Any, attribute: str) -> Any:
    try:
        return getattr(process, attribute)()
    except UNREADABLE:
        return None


def row_of(process: Any) -> ProcessRow | None:
    memory = read(process, "memory_info")
    started = read(process, "create_time")
    if memory is None or started is None:
        return None
    command = read(process, "cmdline")
    return ProcessRow(
        process.pid,
        read(process, "ppid") or 0,
        read(process, "name") or UNKNOWN,
        memory.rss,
        started,
        read(process, "cwd") or "",
        " ".join(command) if command else "",
    )


def rows_of(processes: Iterable[Any]) -> tuple[tuple[ProcessRow, ...], int]:
    rows = []
    unreadable = 0
    for process in processes:
        try:
            found = row_of(process)
        except UNREADABLE:
            found = None
        if found is None:
            unreadable += 1
        else:
            rows.append(found)
    return tuple(rows), unreadable


def walk_processes() -> Census:
    rows, unreadable = rows_of(psutil.process_iter())
    return Census(rows, unreadable, psutil.virtual_memory().total)


def parse(arguments: list[str]) -> Arguments:
    progress_dir: Path | None = None
    active: list[str] = []
    log: Path | None = None
    index = 0
    while index < len(arguments):
        option = arguments[index]
        if not option.startswith(OPTION_PREFIX):
            raise ValueError(f"unknown argument {option}")
        if option == ACTIVE_OPTION:
            index += 1
            while index < len(arguments) and not arguments[index].startswith(OPTION_PREFIX):
                active.append(arguments[index])
                index += 1
            continue
        value = arguments[index + 1] if index + 1 < len(arguments) else ""
        if not value or value.startswith(OPTION_PREFIX):
            raise ValueError(f"{option} needs a value")
        if option == PROGRESS_DIR_OPTION:
            progress_dir = Path(value)
        elif option == LOG_OPTION:
            log = Path(value)
        else:
            raise ValueError(f"unknown argument {option}")
        index += 2
    if active and progress_dir is None:
        raise ValueError(f"{ACTIVE_OPTION} needs {PROGRESS_DIR_OPTION}")
    return Arguments(progress_dir, tuple(active), log)


def repo_root() -> str:
    return str(Path(__file__).resolve().parent.parent)


def write_log(log: Path, lines: list[str], now: float) -> None:
    log.parent.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime(STAMP_FORMAT, time.localtime(now))
    with log.open("a", encoding=WRITE_ENCODING) as stream:
        stream.write(f"{stamp} {' '.join(lines)}\n")


def readings(options: Arguments, now: float, query: Query, walk: Walk) -> int:
    try:
        quota = quota_check(query(Path.home()))
    except OSError as error:
        quota = Report((f"skip quota {type(error).__name__}: {error}",), skipped=True)
    census = walk()
    reports = (
        quota,
        memory_check(census.rows, census.total, repo_root()),
        progress_check(options.progress_dir, options.active, now),
    )
    lines = [text for report in reports for text in report.lines]
    if census.unreadable:
        lines.append(f"skip unreadable_processes={census.unreadable}")
    for text in lines:
        line(PREFIX, text)
    if options.log is not None:
        write_log(options.log, lines, now)
    triggered = any(report.triggered or report.skipped for report in reports)
    return EXIT_FAIL if triggered else EXIT_OK


def main(argv: list[str] | None = None, query: Query = query_quota, walk: Walk = walk_processes) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    try:
        options = parse(arguments)
    except ValueError as error:
        line(PREFIX, f"fail: {error}", sys.stderr)
        print(USAGE, file=sys.stderr, flush=True)
        return EXIT_USAGE
    emit(PREFIX, ENTRY, COMMAND, f"progress_dir={options.progress_dir} active={options.active} log={options.log}")
    code = EXIT_FAIL
    try:
        code = readings(options, time.time(), query, walk)
    except UNREADABLE as error:
        emit(PREFIX, FAIL, COMMAND, f"error={type(error).__name__}: {error}")
    emit(PREFIX, EXIT, COMMAND, f"code={code}")
    return code


if __name__ == "__main__":
    sys.exit(main())
