import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from pipelines import trace

PREFIX = "[pipelines]"
CP1252 = "cp1252"


def encoded(*arguments: object) -> bytes:
    buffer = io.BytesIO()
    with io.TextIOWrapper(buffer, encoding=CP1252, newline="\n") as stream:
        trace.emit(*arguments, stream)
        return buffer.getvalue()


def redirected(*arguments: object) -> tuple[str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        trace.emit(*arguments)
    return out.getvalue(), err.getvalue()


class LineCase(unittest.TestCase):
    def test_joins_the_prefix_and_the_text(self):
        stream = io.StringIO()
        trace.line(PREFIX, "quota=37% reset=unknown", stream)
        self.assertEqual(stream.getvalue(), "[pipelines] quota=37% reset=unknown\n")

    def test_writes_to_the_standard_output_without_a_stream(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            trace.line(PREFIX, "memory=1.50 GB cap=16 processes=7")
        self.assertEqual(out.getvalue(), "[pipelines] memory=1.50 GB cap=16 processes=7\n")
        self.assertEqual(err.getvalue(), "")


class EmitCase(unittest.TestCase):
    def test_writes_the_prefix_the_phase_the_name_and_the_detail(self):
        self.assertEqual(
            redirected(PREFIX, "entry", "command", "clean --dry"),
            ("[pipelines] entry name=command clean --dry\n", ""),
        )

    def test_writes_to_the_given_stream(self):
        stream = io.StringIO()
        out, _ = redirected(PREFIX, "exit", "command", "code=0", stream)
        self.assertEqual(stream.getvalue(), "[pipelines] exit name=command code=0\n")
        self.assertEqual(out, "")

    def test_the_line_reaches_an_open_file_before_its_handle_closes(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "trace.log"
            with path.open("w", encoding="utf-8") as stream:
                trace.emit(PREFIX, "entry", "command", "clean", stream)
                written = path.read_text(encoding="utf-8")
        self.assertEqual(written, "[pipelines] entry name=command clean\n")

    def test_keeps_the_text_the_stream_can_encode(self):
        self.assertEqual(
            encoded(PREFIX, "entry", "command", "90\u00b0"),
            "[pipelines] entry name=command 90\u00b0\n".encode(CP1252),
        )

    def test_replaces_the_text_the_stream_cannot_encode_with_backslash_escapes(self):
        self.assertEqual(
            encoded(PREFIX, "entry", "command", "90\u00b0 \u4e2d\u6587"),
            b"[pipelines] entry name=command 90\\xb0 \\u4e2d\\u6587\n",
        )

    def test_replaces_the_text_on_the_standard_output_the_same_way(self):
        buffer = io.BytesIO()
        with io.TextIOWrapper(buffer, encoding=CP1252, newline="\n") as stream:
            with contextlib.redirect_stdout(stream):
                trace.emit(PREFIX, "exit", "command", "code=\u4e2d")
                written = buffer.getvalue()
        self.assertEqual(written, b"[pipelines] exit name=command code=\\u4e2d\n")


if __name__ == "__main__":
    unittest.main()
