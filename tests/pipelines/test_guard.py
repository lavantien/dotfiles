import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import psutil

from pipelines import guard

GIB = 2**30
QUOTA_LINE = "quota line"
REAL_TIMEOUT_SECONDS = 1
SLEEPER_SECONDS = 30
TOKEN_RESET_MS = 1795682501067
EARLIER_RESET_MS = 1795596101067
QUOTA_PAYLOAD_CAPTURED_2026_11_26 = (
    '{"limits":[{"type":"TIME_LIMIT","unit":5,"number":1,"usage":4000,'
    '"currentValue":24,"remaining":3976,"percentage":1,'
    '"nextResetTime":1798070295983},{"type":"TOKENS_LIMIT","unit":3,"number":5,'
    '"percentage":7,"nextResetTime":1795682501067}],"level":"max"}'
)
LATER_RESET_MS = 1795768901067
TWO_TOKEN_LIMITS = {
    "limits": [
        {"type": "TIME_LIMIT", "unit": 5, "number": 1, "percentage": 1, "nextResetTime": 1798070295983},
        {"type": "TOKENS_LIMIT", "unit": 3, "number": 5, "percentage": 7, "nextResetTime": EARLIER_RESET_MS},
        {"type": "TOKENS_LIMIT", "unit": 3, "number": 7, "percentage": 41, "nextResetTime": TOKEN_RESET_MS},
    ]
}
FOUR_TOKEN_LIMITS = {
    "limits": [
        {"type": "TOKENS_LIMIT", "unit": 3, "number": 5, "percentage": 7, "nextResetTime": TOKEN_RESET_MS},
        {"type": "TOKENS_LIMIT", "unit": 3, "number": 7, "percentage": 41, "nextResetTime": LATER_RESET_MS},
        {"type": "TOKENS_LIMIT", "unit": 3, "number": 15, "percentage": 12, "nextResetTime": EARLIER_RESET_MS},
        {"type": "TOKENS_LIMIT", "unit": 3, "number": 30, "percentage": 30, "nextResetTime": LATER_RESET_MS},
    ]
}
SCRIPT_GLOB = (
    ".claude/plugins/cache/zai-coding-plugins/glm-plan-usage/*/skills/usage-query-skill/scripts/query-usage.mjs"
)
USAGE = "usage: python -m pipelines guard [--progress-dir <folder>] [--active <file name> ...] [--log <file>]\n"
REPO = str(Path(guard.__file__).resolve().parent.parent)
STAMP = r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d "
HEALTHY = (
    f'Platform: ZAI\n\nModel usage data:\n\n{{"a": 1}}\n\nQuota limit data:\n\n{QUOTA_PAYLOAD_CAPTURED_2026_11_26}\n\n'
)


def script_output(quota: str) -> str:
    return f'Platform: ZAI\n\nModel usage data:\n\n{{"a": 1}}\n\nQuota limit data:\n\n{quota}\n\n'


def captured(text: str):
    return lambda home: text


def local_text(epoch_ms: int) -> str:
    local = datetime.fromtimestamp(epoch_ms / 1000).astimezone()
    minutes = int(local.utcoffset().total_seconds()) // 60
    return f"{local:%Y-%m-%d %H:%M} {minutes // 60:+03d}{abs(minutes) % 60:02d}"


def row(pid, parent, name, started, working_set=0, cwd="", command=""):
    return guard.ProcessRow(pid, parent, name, working_set, started, cwd, command)


def census(rows=(), unreadable=0, total=64 * GIB):
    return guard.Census(tuple(rows), unreadable, total)


def healthy(home):
    return HEALTHY


def empty_census():
    return census()


def called(arguments, query, walk):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = guard.main(arguments, query=query, walk=walk)
    return code, out.getvalue(), err.getvalue()


class FakeProcess:
    def __init__(self, pid, values, failing=None):
        self.pid = pid
        self.values = values
        self.failing = failing or {}

    def __getattr__(self, name):
        if name in self.failing:
            raise self.failing[name]
        return lambda: self.values[name]


def attributes(**changes):
    values = {
        "ppid": 4,
        "name": "Python.exe",
        "memory_info": SimpleNamespace(rss=4096),
        "create_time": 100.0,
        "cwd": "C:\\repo",
        "cmdline": ["python", "tool.py"],
    }
    values.update(changes)
    return values


class FakeNode:
    pid = 21

    def __init__(self, code=0, out=HEALTHY, err="", hangs=0):
        self.code = code
        self.out = out
        self.err = err
        self.hangs = hangs
        self.returncode = None
        self.starts = []
        self.waits = []
        self.killed = False

    def start(self, command, stdout=None, stderr=None, encoding=None, errors=None):
        self.starts.append((command, stdout, stderr, encoding, errors))
        return self

    def communicate(self, timeout=None):
        self.waits.append(timeout)
        if self.hangs:
            self.hangs -= 1
            raise subprocess.TimeoutExpired("node", timeout)
        self.returncode = self.code
        return self.out, self.err

    def poll(self):
        return self.returncode

    def kill(self):
        self.killed = True


class Recorder:
    def __init__(self):
        self.calls = []

    def __call__(self, pids):
        self.calls.append(list(pids))
        return list(pids)


class QuotaReadingCase(unittest.TestCase):
    def test_2_token_limits_give_the_highest_percentage(self):
        report = guard.quota_check(script_output(json.dumps(TWO_TOKEN_LIMITS)))
        self.assertEqual((report.triggered, report.skipped), (False, False))
        self.assertEqual(report.lines[0], f"quota=41% reset={local_text(EARLIER_RESET_MS)}")

    def test_4_token_limits_give_the_highest_percentage(self):
        report = guard.quota_check(script_output(json.dumps(FOUR_TOKEN_LIMITS)))
        self.assertTrue(report.lines[0].startswith("quota=41% reset="), report.lines[0])

    def test_the_reset_is_the_earliest_one_among_the_token_limits(self):
        report = guard.quota_check(script_output(json.dumps(FOUR_TOKEN_LIMITS)))
        self.assertEqual(report.lines[0], f"quota=41% reset={local_text(EARLIER_RESET_MS)}")

    def test_reads_the_captured_quota_text(self):
        report = guard.quota_check(script_output(QUOTA_PAYLOAD_CAPTURED_2026_11_26))
        self.assertEqual(report.lines, (f"quota=7% reset={local_text(TOKEN_RESET_MS)}",))

    def test_reads_the_payload_after_the_last_marker(self):
        older = {"limits": [{"type": "TOKENS_LIMIT", "percentage": 3}]}
        newer = {"limits": [{"type": "TOKENS_LIMIT", "percentage": 9}]}
        text = f"Quota limit data: {json.dumps(older)}\nQuota limit data: {json.dumps(newer)}\n"
        self.assertEqual(guard.quota_check(text).lines, ("quota=9% reset=unknown",))

    def test_keeps_a_measured_percentage_and_leaves_a_junk_one_out(self):
        for percentage in (0, 7, 12.5, 94):
            with self.subTest(percentage=percentage):
                limit = {"type": "TOKENS_LIMIT", "percentage": percentage}
                payload = {"limits": [None, "x", {"type": "TIME_LIMIT", "percentage": 99}, limit]}
                report = guard.quota_check(f"Quota limit data: {json.dumps(payload)}")
                self.assertEqual(report.lines[0], f"quota={percentage}% reset=unknown")
                self.assertEqual((report.triggered, report.skipped), (False, False))
        for percentage in ("95", [1], None, True, float("nan"), -5, float("inf")):
            with self.subTest(percentage=percentage):
                limit = {"type": "TOKENS_LIMIT", "percentage": percentage}
                text = f"Quota limit data: {json.dumps({'limits': [limit]})}"
                self.assertTrue(guard.quota_check(text).skipped)

    def test_leaves_the_reset_unknown_for_a_time_it_cannot_read(self):
        stamps = (None, "1795682501067", 0, -5, 10**30, 10**12 - 1, 10**13, True, TOKEN_RESET_MS // 1000, [1])
        for stamp in stamps:
            with self.subTest(stamp=stamp):
                limits = [
                    {"type": "TOKENS_LIMIT", "percentage": 3, "nextResetTime": stamp},
                    {"type": "TOKENS_LIMIT", "percentage": 1, "nextResetTime": stamp},
                ]
                text = f"Quota limit data: {json.dumps({'limits': limits})}"
                self.assertEqual(guard.quota_check(text).lines, ("quota=3% reset=unknown",))

    def test_a_reset_outside_the_readable_range_is_ignored_next_to_a_readable_one(self):
        limits = [
            {"type": "TOKENS_LIMIT", "percentage": 3, "nextResetTime": 0},
            {"type": "TOKENS_LIMIT", "percentage": 1, "nextResetTime": EARLIER_RESET_MS},
        ]
        report = guard.quota_check(f"Quota limit data: {json.dumps({'limits': limits})}")
        self.assertEqual(report.lines, (f"quota=3% reset={local_text(EARLIER_RESET_MS)}",))

    def test_malformed_quota_text_skips_with_a_cause(self):
        texts = (
            "",
            "Quota limit data:\n",
            "Quota limit data: {broken",
            "Quota limit data: [1, 2]",
            "Quota limit data: 5",
            "Quota limit data: {}",
            script_output(json.dumps({"limits": [{"type": "TIME_LIMIT", "percentage": 1}]})),
            script_output(json.dumps({"limits": None})),
            script_output("Response body:\n<html>gateway timeout</html>"),
        )
        for text in texts:
            with self.subTest(text=text):
                report = guard.quota_check(text)
                self.assertEqual((report.triggered, report.skipped), (False, True))
                self.assertEqual(len(report.lines), 1)
                self.assertTrue(report.lines[0].startswith("skip quota "), report.lines[0])


class QuotaTriggerCase(unittest.TestCase):
    def test_the_quota_triggers_at_95_percent(self):
        cases = ((0, 0), (94.99, 0), (95, 1), (100, 1))
        for percentage, code in cases:
            with self.subTest(percentage=percentage):
                limit = {"type": "TOKENS_LIMIT", "percentage": percentage}
                text = f"Quota limit data: {json.dumps({'limits': [limit]})}"
                found, out, err = called([], captured(text), empty_census)
                self.assertEqual((found, err), (code, ""))
                self.assertIn(f"[pipelines] quota={percentage}% reset=unknown\n", out)
                self.assertEqual("[pipelines] trigger quota\n" in out, code == 1)


class QuotaRunCase(unittest.TestCase):
    def test_the_usage_script_is_the_newest_match_under_the_profile_folder(self):
        with tempfile.TemporaryDirectory() as home:
            scripts = []
            for offset, version in enumerate(("0.0.1", "0.0.2", "0.0.3")):
                script = Path(home, SCRIPT_GLOB.replace("*", version))
                script.parent.mkdir(parents=True)
                script.write_text("export {}", encoding="utf-8")
                os.utime(script, (1_000_000 + offset, 1_000_000 + offset))
                scripts.append(script)
            self.assertEqual(guard.usage_script(Path(home)), scripts[-1])
            empty = Path(home, "empty")
            empty.mkdir()
            self.assertIsNone(guard.usage_script(empty))

    def test_a_missing_usage_script_names_the_profile_folder(self):
        with tempfile.TemporaryDirectory() as home:
            with self.assertRaises(FileNotFoundError) as found:
                guard.query_quota(Path(home))
            self.assertEqual(str(found.exception), f"usage script missing under {home}")

    def test_node_starts_the_script_once_with_captured_output_and_waits_60_seconds(self):
        node = FakeNode()
        self.assertEqual(guard.run_node(Path("query-usage.mjs"), start=node.start), HEALTHY)
        self.assertEqual(
            node.starts,
            [(["node", "query-usage.mjs"], subprocess.PIPE, subprocess.PIPE, "utf-8-sig", "replace")],
        )
        self.assertEqual(node.waits, [60])

    def test_node_runs_through_the_real_process_start_and_returns_its_line(self):
        with tempfile.TemporaryDirectory() as temp:
            script = Path(temp) / "printer.py"
            script.write_text(f"print({QUOTA_LINE!r})\n", encoding="utf-8")
            with mock.patch.object(guard, "NODE", sys.executable):
                self.assertEqual(guard.run_node(script), f"{QUOTA_LINE}\n")

    def test_a_failed_run_and_a_missing_node_name_the_cause(self):
        gone = FileNotFoundError(2, "The system cannot find the file specified")

        def missing(command, **options):
            raise gone

        failed = FakeNode(code=1, err="Set the environment variable:\n  token\n")
        cases = (
            (failed.start, OSError, "usage script exit 1: Set the environment variable:"),
            (missing, OSError, f"node run failed: {gone}"),
        )
        for start, kind, message in cases:
            with self.subTest(message=message):
                with self.assertRaises(kind) as found:
                    guard.run_node(Path("query-usage.mjs"), start=start)
                self.assertEqual(str(found.exception), message)

    def test_a_hung_script_stops_the_child_and_its_descendants_then_raises_the_timeout(self):
        caller = os.getpid()
        snapshot = census(
            (
                row(21, 20, "node.exe", 100.0, cwd="C:/other"),
                row(31, 21, "node.exe", 101.0, cwd=REPO),
                row(41, 1, "python.exe", 100.0, cwd=REPO),
                row(caller, 1, "python.exe", 102.0, cwd=REPO),
                row(os.getppid(), 1, "pwsh.exe", 103.0, cwd=REPO),
            )
        )
        for timeouts in (1, 2):
            with self.subTest(timeouts=timeouts):
                node = FakeNode(hangs=timeouts)
                stop = Recorder()
                with self.assertRaises(TimeoutError) as found:
                    guard.run_node(Path("query-usage.mjs"), start=node.start, walk=lambda: snapshot, stop=stop)
                self.assertEqual(str(found.exception), "usage script timed out after 60 seconds stopped pids=[21, 31]")
                self.assertIsInstance(found.exception.__cause__, subprocess.TimeoutExpired)
                self.assertEqual((stop.calls, node.killed, node.waits), ([[21, 31]], True, [60, 60]))

    def test_a_child_that_ended_during_the_census_adds_no_descendant(self):
        snapshot = census((row(21, 20, "node.exe", 100.0), row(31, 21, "node.exe", 101.0)))
        node = FakeNode(hangs=2)
        node.returncode = 0
        stop = Recorder()
        with self.assertRaises(TimeoutError) as found:
            guard.run_node(Path("query-usage.mjs"), start=node.start, walk=lambda: snapshot, stop=stop)
        self.assertEqual(str(found.exception), "usage script timed out after 60 seconds stopped pids=[21]")
        self.assertEqual(stop.calls, [[21]])

    def settle(self, process: subprocess.Popen) -> None:
        if process.poll() is None:
            process.kill()
            process.wait(REAL_TIMEOUT_SECONDS)

    def test_a_hung_script_is_stopped_through_the_real_process_start(self):
        with tempfile.TemporaryDirectory() as temp:
            script = Path(temp) / "sleeper.py"
            script.write_text(f"import time\ntime.sleep({SLEEPER_SECONDS})\n", encoding="utf-8")
            popens: list[subprocess.Popen] = []
            stop = Recorder()

            def start(command, **options):
                process = subprocess.Popen(command, **options)
                popens.append(process)
                self.addCleanup(self.settle, process)
                return process

            with (
                mock.patch.object(guard, "NODE", sys.executable),
                mock.patch.object(guard, "QUOTA_TIMEOUT_SECONDS", REAL_TIMEOUT_SECONDS),
            ):
                with self.assertRaises(TimeoutError) as found:
                    guard.run_node(script, start=start, walk=lambda: census(), stop=stop)
            pid = popens[0].pid
            self.assertEqual(str(found.exception), f"usage script timed out after 1 seconds stopped pids=[{pid}]")
            self.assertEqual(stop.calls, [[pid]])
            self.assertIsNotNone(popens[0].poll())


class MemberCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="pipelines-guard-")
        self.addCleanup(temp.cleanup)
        self.repo = os.path.join(temp.name, "repo")
        self.other = os.path.join(temp.name, "other")

    def pids(self, rows):
        return [item.pid for item in guard.members(rows, self.repo)]

    def test_counts_a_working_directory_equal_to_the_repo_or_under_it(self):
        rows = [
            row(1, 0, "python.exe", 100.0, cwd=self.repo),
            row(2, 0, "python.exe", 100.0, cwd=os.path.join(self.repo, "pipelines", ".venv")),
            row(3, 0, "python.exe", 100.0, cwd=self.other),
            row(6, 0, "python.exe", 100.0, cwd=""),
        ]
        self.assertEqual(self.pids(rows), [1, 2])

    def test_a_sibling_folder_with_the_repo_name_as_a_working_directory_does_not_count(self):
        rows = [row(4, 0, "python.exe", 100.0, cwd=self.repo + " tests")]
        self.assertEqual(self.pids(rows), [])

    def test_case_and_slash_differences_in_the_working_directory_are_ignored(self):
        mixed = self.repo.replace("\\", "/").upper()
        rows = [row(5, 0, "python.exe", 100.0, cwd=mixed)]
        self.assertEqual(self.pids(rows), [5])

    def test_counts_a_command_line_that_holds_the_repo_root(self):
        rows = [
            row(1, 0, "git.exe", 100.0, cwd=self.other, command=f"git -C {self.repo} status"),
            row(2, 0, "python.exe", 100.0, cwd=self.other, command=f"python {self.repo}\\pipelines\\tool.py -v"),
            row(3, 0, "pwsh.exe", 100.0, cwd=self.other, command=f'pwsh -Command "Set-Location {self.repo}"'),
            row(4, 0, "code.exe", 100.0, cwd=self.other, command=f"code {self.repo}"),
            row(6, 0, "python.exe", 100.0, cwd=self.other, command="python tool.py -v"),
        ]
        self.assertEqual(self.pids(rows), [1, 2, 3, 4])

    def test_a_sibling_folder_with_the_repo_name_as_a_command_prefix_does_not_count(self):
        rows = [row(5, 0, "python.exe", 100.0, cwd=self.other, command=f"python {self.repo}2\\tool.py")]
        self.assertEqual(self.pids(rows), [])

    def test_counts_every_descendant_of_a_member_through_the_parent_process_id(self):
        rows = [
            row(4, 3, "link.exe", 103.0, cwd=self.other),
            row(2, 1, "cl.exe", 101.0, cwd=self.other),
            row(5, 9, "worker.bin", 104.0, cwd=self.other),
            row(3, 2, "worker.bin", 102.0, cwd=self.other),
            row(1, 0, "python.exe", 100.0, cwd=self.repo),
            row(9, 0, "explorer.exe", 50.0, cwd=self.other),
        ]
        self.assertEqual(self.pids(rows), [1, 2, 3, 4])

    def test_ignores_a_child_started_before_its_recorded_parent(self):
        rows = [
            row(50, 0, "python.exe", 200.0, cwd=self.repo),
            row(60, 50, "link.exe", 100.0, cwd=self.other),
            row(61, 50, "link.exe", 200.0, cwd=self.other),
        ]
        self.assertEqual(self.pids(rows), [50, 61])


class MemoryCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="pipelines-guard-")
        self.addCleanup(temp.cleanup)
        self.repo = temp.name

    def test_the_cap_never_exceeds_the_physical_memory(self):
        cases = (
            (8 * GIB, 8 * GIB),
            (16 * GIB - 1, 16 * GIB - 1),
            (16 * GIB, 16 * GIB),
            (16 * GIB + 1, 16 * GIB),
            (64 * GIB, 16 * GIB),
        )
        for total, cap in cases:
            with self.subTest(total=total):
                self.assertEqual(guard.memory_cap(total), cap)

    def test_the_memory_line_holds_the_sum_the_cap_and_the_count(self):
        rows = [
            row(1, 0, "python.exe", 100.0, 2 * GIB, cwd=self.repo),
            row(2, 1, "cl.exe", 101.0, 2 * GIB),
            row(3, 2, "link.exe", 102.0, 2 * GIB),
            row(4, 0, "python.exe", 103.0, 2 * GIB, cwd=self.repo),
            row(5, 0, "python.exe", 104.0, 90 * GIB),
        ]
        self.assertEqual(
            guard.memory_check(rows, 64 * GIB, self.repo).lines,
            ("memory=8.00 GB cap=16 processes=4",),
        )
        below = guard.memory_check(rows, 8 * GIB, self.repo)
        self.assertEqual(below.lines, ("memory=8.00 GB cap=8 processes=4",))
        self.assertFalse(below.triggered)

    def test_the_memory_triggers_only_above_the_cap(self):
        rows = [
            row(5, 0, "cl.exe", 300.0, 5 * GIB, cwd=self.repo),
            row(6, 0, "python.exe", 100.0, 5 * GIB, cwd=self.repo),
            row(7, 0, "pwsh.exe", 200.0, 6 * GIB, cwd=self.repo),
        ]
        at_cap = guard.memory_check(rows, 16 * GIB, self.repo)
        self.assertEqual(at_cap.lines, ("memory=16.00 GB cap=16 processes=3",))
        self.assertFalse(at_cap.triggered)
        rows[2] = row(7, 0, "pwsh.exe", 200.0, 6 * GIB + 1, cwd=self.repo)
        above = guard.memory_check(rows, 64 * GIB, self.repo)
        self.assertEqual(above.lines[0], "memory=16.00 GB cap=16 processes=3")
        self.assertTrue(above.triggered)

    def test_the_trigger_names_the_member_with_the_earliest_start_time(self):
        rows = [
            row(5, 0, "cl.exe", 300.0, 6 * GIB, cwd=self.repo),
            row(6, 0, "python.exe", 100.0, 6 * GIB, cwd=self.repo),
            row(7, 0, "pwsh.exe", 200.0, 6 * GIB, cwd=self.repo),
        ]
        report = guard.memory_check(rows, 64 * GIB, self.repo)
        self.assertEqual(report.lines[1], "trigger memory oldest=6 name=python.exe")

    def test_the_lower_process_id_wins_a_tie_on_the_start_time(self):
        rows = [
            row(9, 0, "b.exe", 100.0, 9 * GIB, cwd=self.repo),
            row(8, 0, "a.exe", 100.0, 9 * GIB, cwd=self.repo),
        ]
        report = guard.memory_check(rows, 16 * GIB, self.repo)
        self.assertEqual(report.lines[-1], "trigger memory oldest=8 name=a.exe")


class ProgressCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="pipelines-guard-")
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)

    def aged(self, name: str, age: float, now: float) -> Path:
        path = self.dir / name
        path.write_text("1 step done\n", encoding="utf-8")
        os.utime(path, (now - age, now - age))
        return path

    def test_the_age_prints_in_whole_minutes_and_triggers_at_30(self):
        now = 2_000_000_000.0
        cases = (
            (-60, "0 min", False),
            (0, "0 min", False),
            (59, "0 min", False),
            (29 * 60 + 59, "29 min", False),
            (30 * 60, "30 min", True),
            (30 * 60 + 30, "30 min", True),
            (31 * 60, "31 min", True),
            (95 * 60, "95 min", True),
        )
        for age, minutes, triggered in cases:
            with self.subTest(age=age):
                name = "a.log"
                self.aged(name, age, now)
                report = guard.progress_check(self.dir, (name,), now)
                self.assertEqual((report.triggered, report.skipped), (triggered, False))
                expected = [f"progress {name}={minutes}"]
                if triggered:
                    expected.append(f"trigger stuck {name}")
                self.assertEqual(list(report.lines), expected)

    def test_each_active_file_gets_its_own_line(self):
        now = 2_000_000_000.0
        self.aged("a.log", 3 * 60, now)
        self.aged("b.log", 95 * 60, now)
        report = guard.progress_check(self.dir, ("a.log", "b.log"), now)
        self.assertEqual(
            report.lines,
            ("progress a.log=3 min", "progress b.log=95 min", "trigger stuck b.log"),
        )

    def test_a_missing_file_skips_with_its_cause_and_counts_from_the_start_of_the_run(self):
        self.aged("a.log", 3 * 60, 2_000_000_000.0)
        report = guard.progress_check(self.dir, ("a.log", "d.log"), 2_000_000_000.0)
        self.assertEqual(
            report.lines,
            ("progress a.log=3 min", "skip progress d.log: file missing", "progress d.log=0 min"),
        )
        self.assertEqual((report.triggered, report.skipped), (False, True))


class RowsCase(unittest.TestCase):
    def test_a_healthy_process_is_read_from_its_attributes(self):
        rows, unreadable = guard.rows_of([FakeProcess(7, attributes())])
        self.assertEqual(
            rows,
            (guard.ProcessRow(7, 4, "Python.exe", 4096, 100.0, "C:\\repo", "python tool.py"),),
        )
        self.assertEqual(unreadable, 0)

    def test_a_failed_command_line_or_working_directory_read_keeps_the_row(self):
        failing = {"cmdline": OSError(22, "The parameter is incorrect"), "cwd": psutil.AccessDenied(7)}
        rows, unreadable = guard.rows_of([FakeProcess(7, attributes(), failing)])
        self.assertEqual(unreadable, 0)
        self.assertEqual((rows[0].cwd, rows[0].command), ("", ""))

    def test_a_process_without_a_memory_or_start_reading_counts_as_unreadable(self):
        leaving = FakeProcess(7, attributes(), {"memory_info": OSError(22, "The parameter is incorrect")})
        unborn = FakeProcess(8, attributes(), {"create_time": psutil.NoSuchProcess(8)})
        rows, unreadable = guard.rows_of([leaving, unborn, FakeProcess(9, attributes()), FakeProcess(10, attributes())])
        self.assertEqual([item.pid for item in rows], [9, 10])
        self.assertEqual(unreadable, 2)

    def test_a_missing_name_reads_as_unknown(self):
        rows, unreadable = guard.rows_of([FakeProcess(7, attributes(), {"name": psutil.AccessDenied(7)})])
        self.assertEqual(rows[0].name, "unknown")
        self.assertEqual(unreadable, 0)


class ArgumentCase(unittest.TestCase):
    def test_each_option_finds_its_value(self):
        shape = [
            "--progress-dir",
            "C:\\logs",
            "--active",
            "a.log",
            "b.log",
            "--log",
            "C:\\logs\\guard.log",
            "--active",
            "c.log",
        ]
        options = guard.parse(shape)
        self.assertEqual(options.progress_dir, Path("C:\\logs"))
        self.assertEqual(options.active, ("a.log", "b.log", "c.log"))
        self.assertEqual(options.log, Path("C:\\logs\\guard.log"))

    def test_no_option_gives_no_progress_folder_no_names_and_no_log(self):
        options = guard.parse([])
        self.assertEqual((options.progress_dir, options.active, options.log), (None, (), None))

    def test_arguments_of_another_shape_print_the_usage_and_exit_2(self):
        shapes = (
            ["--active", "a.log"],
            ["--progress-dir"],
            ["--progress-dir", "--log", "x"],
            ["--log"],
            ["--progress-dir", ""],
            ["--log", ""],
            ["bogus"],
            ["--bogus", "x"],
        )
        for shape in shapes:
            with self.subTest(shape=shape):
                code, out, err = called(shape, healthy, empty_census)
                self.assertEqual((code, out), (2, ""))
                self.assertTrue(err.startswith(USAGE), err)

    def test_a_help_request_prints_the_usage_and_exits_0(self):
        for flag in ("--help", "-h"):
            with self.subTest(flag=flag):
                code, out, err = called([flag], healthy, empty_census)
                self.assertEqual((code, err), (0, ""))
                self.assertTrue(out.startswith(USAGE), out)
                self.assertNotIn("[pipelines]", out)
                for option in ("--progress-dir", "--active", "--log"):
                    self.assertIn(option, out)

    def test_reads_the_process_arguments_without_an_argument(self):
        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(sys, "argv", ["guard", "--active", "a.log"]),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            code = guard.main(query=healthy, walk=empty_census)
        self.assertEqual(code, 2)
        self.assertTrue(err.getvalue().startswith(USAGE), err.getvalue())
        self.assertIn("error: --active needs --progress-dir\n", err.getvalue())


class GuardCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="pipelines-guard-")
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.now = time.time()

    def aged(self, name: str, minutes: float) -> Path:
        path = self.dir / name
        path.write_text("1 step done\n", encoding="utf-8")
        os.utime(path, (self.now - minutes * 60, self.now - minutes * 60))
        return path

    def test_no_trigger_exits_0_and_prints_the_3_readings(self):
        self.aged("a.log", 3)
        log = self.dir / "guard.log"
        shape = ["--progress-dir", str(self.dir), "--active", "a.log", "--log", str(log)]
        code, out, err = called(shape, healthy, empty_census)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(
            out,
            f"[pipelines] entry name=guard progress_dir={self.dir} active=('a.log',) log={log}\n"
            f"[pipelines] quota=7% reset={local_text(TOKEN_RESET_MS)}\n"
            "[pipelines] memory=0.00 GB cap=16 processes=0\n"
            "[pipelines] progress a.log=3 min\n"
            "[pipelines] exit name=guard code=0\n",
        )

    def test_the_log_holds_1_summary_line_with_a_time_stamp_and_the_3_readings(self):
        self.aged("a.log", 3)
        log = self.dir / "guard.log"
        shape = ["--progress-dir", str(self.dir), "--active", "a.log", "--log", str(log)]
        called(shape, healthy, empty_census)
        readings = (
            f"quota=7% reset={local_text(TOKEN_RESET_MS)} memory=0.00 GB cap=16 processes=0 progress a.log=3 min\n"
        )
        self.assertRegex(log.read_text(encoding="utf-8"), f"^{STAMP}{re.escape(readings)}$")

    def test_each_run_appends_its_summary_line(self):
        self.aged("a.log", 3)
        log = self.dir / "guard.log"
        shape = ["--log", str(log)]
        called(shape, healthy, empty_census)
        called(shape, healthy, empty_census)
        self.assertEqual(len(log.read_text(encoding="utf-8").splitlines()), 2)

    def test_the_memory_trigger_exits_1(self):
        big = census([row(6, 0, "python.exe", 100.0, 17 * GIB, cwd=REPO)], total=32 * GIB)
        code, out, err = called([], healthy, lambda: big)
        self.assertEqual((code, err), (1, ""))
        self.assertIn("[pipelines] memory=17.00 GB cap=16 processes=1\n", out)
        self.assertIn("[pipelines] trigger memory oldest=6 name=python.exe\n", out)
        self.assertIn("[pipelines] exit name=guard code=1\n", out)

    def test_the_stuck_trigger_exits_1(self):
        self.aged("a.log", 30)
        shape = ["--progress-dir", str(self.dir), "--active", "a.log"]
        code, out, err = called(shape, healthy, empty_census)
        self.assertEqual((code, err), (1, ""))
        self.assertIn("[pipelines] progress a.log=30 min\n", out)
        self.assertIn("[pipelines] trigger stuck a.log\n", out)
        self.assertIn("[pipelines] exit name=guard code=1\n", out)

    def test_a_quota_that_cannot_be_read_skips_and_exits_1(self):
        def broken(home):
            raise FileNotFoundError(f"usage script missing under {home}")

        code, out, err = called([], broken, empty_census)
        self.assertEqual((code, err), (1, ""))
        self.assertIn("[pipelines] skip quota FileNotFoundError: usage script missing under", out)
        self.assertIn("[pipelines] memory=0.00 GB cap=16 processes=0\n", out)

    def test_a_missing_progress_file_skips_and_exits_1(self):
        shape = ["--progress-dir", str(self.dir), "--active", "a.log"]
        code, out, err = called(shape, healthy, empty_census)
        self.assertEqual((code, err), (1, ""))
        self.assertIn("[pipelines] skip progress a.log: file missing\n", out)
        self.assertIn("[pipelines] progress a.log=0 min\n", out)

    def test_the_unreadable_processes_are_logged_once_at_the_end_as_a_count(self):
        code, out, err = called([], healthy, lambda: census(unreadable=3))
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(
            out.endswith("[pipelines] skip unreadable_processes=3\n[pipelines] exit name=guard code=0\n"),
            out,
        )

    def test_a_log_that_cannot_be_written_fails_with_its_cause(self):
        code, out, err = called(["--log", str(self.dir)], healthy, empty_census)
        self.assertEqual(code, 1)
        self.assertIn("[pipelines] fail name=guard error=", out)
        self.assertIn("[pipelines] exit name=guard code=1\n", out)

    def test_a_walk_that_fails_keeps_the_failure_and_the_exit_line(self):
        def lost():
            raise PermissionError(13, "Access is denied")

        code, out, err = called([], healthy, lost)
        self.assertEqual(code, 1)
        self.assertIn("[pipelines] fail name=guard error=PermissionError: ", out)
        self.assertIn("[pipelines] exit name=guard code=1\n", out)


if __name__ == "__main__":
    unittest.main()
