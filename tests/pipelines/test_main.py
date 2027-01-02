import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from pipelines import __main__ as entry

USAGE = "usage: python -m pipelines <command> [args ...]\n"
UNKNOWN = "[pipelines] fail: unknown command {}\n"
COMMAND = "no_such_package.collect"
REST = ["--dry", "--limit", "2"]


class DispatcherCase(unittest.TestCase):
    def call(self, arguments: list[str]) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = entry.main(arguments)
        return code, out.getvalue(), err.getvalue()

    def dispatch(self, arguments: list[str], module=None, error: Exception | None = None):
        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(entry, "import_module", return_value=module, side_effect=error) as importer,
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            code = entry.main(arguments)
        return code, out.getvalue(), err.getvalue(), importer

    def test_no_argument_prints_the_usage_line(self):
        self.assertEqual(self.call([]), (2, "", USAGE))

    def test_an_empty_command_prints_the_usage_line(self):
        self.assertEqual(self.call([""]), (2, "", USAGE))

    def test_reads_the_process_arguments_without_an_argument(self):
        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(sys, "argv", ["__main__", "no_such_module"]),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            code = entry.main()
        self.assertEqual(code, 2)
        self.assertEqual(err.getvalue(), UNKNOWN.format("no_such_module"))

    def test_an_unknown_module_prints_the_unknown_command_line(self):
        names = ("no_such_module", COMMAND, "config.nope", "no_such_package..collect", "-x")
        for name in names:
            with self.subTest(name=name):
                self.assertEqual(
                    self.call([name, "--extra"]),
                    (
                        2,
                        f"[pipelines] entry command={name}\n[pipelines] exit command={name} code=2\n",
                        UNKNOWN.format(name),
                    ),
                )

    def test_a_module_without_a_main_is_an_unknown_command(self):
        self.assertEqual(
            self.call(["trace", "--extra"]),
            (
                2,
                "[pipelines] entry command=trace\n[pipelines] exit command=trace code=2\n",
                UNKNOWN.format("trace"),
            ),
        )
        code, out, err, _ = self.dispatch(["clean"], SimpleNamespace())
        self.assertEqual((code, err), (2, UNKNOWN.format("clean")))

    def test_passes_the_rest_and_returns_the_code_of_the_command(self):
        for code in (0, 1, 3):
            with self.subTest(code=code):
                module = SimpleNamespace(main=mock.Mock(return_value=code))
                found, out, err, importer = self.dispatch([COMMAND, *REST], module)
                self.assertEqual(found, code)
                self.assertEqual(err, "")
                self.assertEqual(
                    out,
                    f"[pipelines] entry command={COMMAND}\n[pipelines] exit command={COMMAND} code={code}\n",
                )
                importer.assert_called_once_with(f"pipelines.{COMMAND}")
                module.main.assert_called_once_with(REST)

    def test_a_command_without_arguments_gets_an_empty_list(self):
        module = SimpleNamespace(main=mock.Mock(return_value=0))
        self.dispatch(["clean"], module)
        module.main.assert_called_once_with([])

    def test_a_command_that_raises_returns_1_with_its_cause(self):
        errors = (RuntimeError("disk full"), KeyError("films"))
        for error in errors:
            with self.subTest(error=error):
                module = SimpleNamespace(main=mock.Mock(side_effect=error))
                code, out, err, _ = self.dispatch(["clean", "--dry"], module)
                self.assertEqual(code, 1)
                self.assertEqual(
                    err,
                    f"[pipelines] fail command=clean error={type(error).__name__}: {error}\n",
                )
                self.assertEqual(
                    out,
                    "[pipelines] entry command=clean\n[pipelines] exit command=clean code=1\n",
                )

    def test_a_command_that_exits_prints_the_exit_line_with_its_code(self):
        cases = ((0, 0, ""), (2, 2, ""), (3, 3, ""), (None, 0, ""), ("out of memory", 1, "out of memory\n"))
        for code, expected, err in cases:
            with self.subTest(code=code):
                module = SimpleNamespace(main=mock.Mock(side_effect=SystemExit(code)))
                found, out, errors, _ = self.dispatch([COMMAND], module)
                self.assertEqual((found, errors), (expected, err))
                self.assertEqual(
                    out,
                    f"[pipelines] entry command={COMMAND}\n[pipelines] exit command={COMMAND} code={expected}\n",
                )

    def test_a_dependency_the_command_imports_missing_returns_1_with_its_name(self):
        error = ModuleNotFoundError("No module named 'pandas'", name="pandas")
        code, _, err, _ = self.dispatch([COMMAND], error=error)
        self.assertEqual(code, 1)
        self.assertEqual(
            err,
            f"[pipelines] fail command={COMMAND} error=ModuleNotFoundError: No module named 'pandas'\n",
        )

    def test_a_command_that_returns_no_exit_code_returns_1(self):
        for value in (None, "0"):
            with self.subTest(value=value):
                module = SimpleNamespace(main=mock.Mock(return_value=value))
                code, _, err, _ = self.dispatch(["clean"], module)
                self.assertEqual(code, 1)
                self.assertEqual(
                    err,
                    "[pipelines] fail command=clean error=TypeError: "
                    f"main returned {value!r} instead of an exit code\n",
                )

    def test_clean_removes_a_temporary_cache_root_through_the_dispatcher(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "pipelines-cache"
            (root / "films").mkdir(parents=True)
            (root / "films" / "a.bin").write_bytes(b"abc")
            with mock.patch.object(tempfile, "tempdir", temp):
                code, out, err = self.call(["clean", "--cache-root", str(root)])
            self.assertEqual((code, err), (0, ""))
            self.assertFalse(root.exists())
            self.assertEqual(
                out,
                "[pipelines] entry command=clean\n"
                f"[pipelines] entry name=clean cache_root={root}\n"
                "[pipelines] exit name=clean code=0 files=1 bytes=3\n"
                "[pipelines] exit command=clean code=0\n",
            )

    def test_a_failing_import_of_clean_returns_1_with_the_cause(self):
        denied = PermissionError(13, "Access is denied")
        code, out, err, _ = self.dispatch(["clean"], error=denied)
        self.assertEqual(code, 1)
        self.assertEqual(err, f"[pipelines] fail command=clean error=PermissionError: {denied}\n")
        self.assertEqual(
            out,
            "[pipelines] entry command=clean\n[pipelines] exit command=clean code=1\n",
        )


if __name__ == "__main__":
    unittest.main()
