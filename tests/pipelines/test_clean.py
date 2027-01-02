import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipelines import clean
from pipelines.config import CACHE_NAME

ENTRY = "[pipelines] entry name=clean cache_root={}\n"
EXIT = "[pipelines] exit name=clean {}\n"
USAGE = "usage: python -m pipelines clean [--cache-root <folder>]\n"
FILES = {"a.bin": 1, "b.bin": 2, "top/c.bin": 4, "top/d.bin": 8, "top/deep/e.bin": 16}
REFUSED = "cache root {} is not inside the temp folder"


def build(root: Path) -> None:
    (root / "top" / "deep").mkdir(parents=True)
    (root / "empty").mkdir()
    for name, size in FILES.items():
        (root / name).write_bytes(b"x" * size)


def called(argv, tempdir=None):
    out, err = io.StringIO(), io.StringIO()
    with (
        contextlib.redirect_stdout(out),
        contextlib.redirect_stderr(err),
        mock.patch.object(tempfile, "tempdir", tempdir),
    ):
        if argv is None:
            code = clean.main()
        else:
            code = clean.main(argv)
    return code, out.getvalue(), err.getvalue()


class CacheRootCase(unittest.TestCase):
    def test_the_default_root_is_the_cache_name_in_the_temp_folder(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(tempfile, "tempdir", temp):
            self.assertEqual(clean.cache_root(None), Path(temp) / CACHE_NAME)

    def test_an_argument_names_the_root(self):
        self.assertEqual(clean.cache_root("D:/cache/pipeline"), Path("D:/cache/pipeline"))


class MeasureCase(unittest.TestCase):
    def test_counts_the_files_and_the_bytes_at_every_depth(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / CACHE_NAME
            build(root)
            self.assertEqual(clean.measure(root), (5, 31))

    def test_an_empty_folder_holds_no_file(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / CACHE_NAME
            root.mkdir()
            self.assertEqual(clean.measure(root), (0, 0))


class CleanCase(unittest.TestCase):
    def test_removes_the_root_and_traces_the_files_and_the_bytes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / CACHE_NAME
            build(root)
            code, out, err = called(["--cache-root", str(root)], temp)
            self.assertEqual((code, err), (0, ""))
            self.assertFalse(root.exists())
            self.assertEqual(out, ENTRY.format(root) + EXIT.format("code=0 files=5 bytes=31"))

    def test_removes_the_default_root_without_an_argument(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / CACHE_NAME
            build(root)
            code, out, err = called([], temp)
            self.assertEqual((code, err), (0, ""))
            self.assertFalse(root.exists())
            self.assertEqual(out, ENTRY.format(root) + EXIT.format("code=0 files=5 bytes=31"))

    def test_reads_the_process_arguments_without_an_argument(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / CACHE_NAME
            build(root)
            with mock.patch.object(sys, "argv", ["clean", "--cache-root", str(root)]):
                code, out, err = called(None, temp)
            self.assertEqual((code, err), (0, ""))
            self.assertFalse(root.exists())
            self.assertIn(EXIT.format("code=0 files=5 bytes=31"), out)

    def test_a_missing_root_skips_and_exits_0(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / CACHE_NAME
            code, out, err = called(["--cache-root", str(root)], temp)
            self.assertEqual((code, err), (0, ""))
            self.assertEqual(
                out,
                ENTRY.format(root)
                + f"[pipelines] skip name=clean cache_root missing: {root}\n"
                + EXIT.format("code=0"),
            )

    def test_refuses_the_temp_folder_itself_and_every_root_outside_it(self):
        with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryDirectory() as outside:
            kept = Path(outside) / "cache" / "keep.bin"
            kept.parent.mkdir()
            kept.write_bytes(b"k")
            roots = [Path(temp), Path(outside), Path(outside) / "cache"]
            for root in roots:
                with self.subTest(root=root):
                    code, out, err = called(["--cache-root", str(root)], temp)
                    self.assertEqual(code, 1)
                    self.assertTrue(root.exists())
                    self.assertTrue(kept.exists())
                    self.assertEqual(
                        out,
                        ENTRY.format(root)
                        + "[pipelines] fail name=clean error=PermissionError: "
                        + f"{REFUSED.format(root)}\n"
                        + EXIT.format("code=1"),
                    )
                    self.assertEqual(err, "")

    def test_a_delete_that_fails_exits_1_with_the_cause_and_keeps_the_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / CACHE_NAME
            build(root)
            denied = PermissionError(13, "Access is denied")
            with mock.patch.object(clean.shutil, "rmtree", side_effect=denied):
                code, out, err = called(["--cache-root", str(root)], temp)
            self.assertEqual(code, 1)
            self.assertEqual(
                out,
                ENTRY.format(root)
                + f"[pipelines] fail name=clean error=PermissionError: {denied}\n"
                + EXIT.format("code=1"),
            )
            self.assertEqual(err, "")
            self.assertTrue((root / "top" / "deep" / "e.bin").exists())

    def test_arguments_of_another_shape_print_the_usage_and_exit_2(self):
        shapes = [["--cache-root"], ["--other"], ["x"], ["--cache-root", "a", "b"], ["--cache-root", ""]]
        for shape in shapes:
            with self.subTest(shape=shape):
                code, out, err = called(shape)
                self.assertEqual((code, out), (2, ""))
                self.assertTrue(err.startswith(USAGE), err)

    def test_a_help_request_prints_the_usage_and_exits_0(self):
        for flag in ("--help", "-h"):
            with self.subTest(flag=flag):
                code, out, err = called([flag])
                self.assertEqual((code, err), (0, ""))
                self.assertTrue(out.startswith(USAGE), out)
                self.assertIn("--cache-root", out)


if __name__ == "__main__":
    unittest.main()
