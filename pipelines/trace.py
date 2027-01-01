import sys
from typing import TextIO

from pipelines.config import NAME

ASCII = "ascii"
BACKSLASH_REPLACE = "backslashreplace"
ENTRY = "entry"
EXIT = "exit"
FAIL = "fail"
PREFIX = f"[{NAME}]"
SKIP = "skip"


def line(prefix: str, text: str, stream: TextIO | None = None) -> None:
    whole = f"{prefix} {text}\n"
    target = sys.stdout if stream is None else stream
    try:
        print(whole, end="", file=target, flush=True)
    except UnicodeEncodeError:
        print(whole.encode(ASCII, BACKSLASH_REPLACE).decode(ASCII), end="", file=target, flush=True)


def emit(prefix: str, phase: str, name: str, detail: str, stream: TextIO | None = None) -> None:
    line(prefix, f"{phase} name={name} {detail}", stream)
