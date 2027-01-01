import os
import shutil
import sys
import tempfile
from pathlib import Path

from pipelines.config import CACHE_NAME, EXIT_FAIL, EXIT_OK, EXIT_USAGE, NAME
from pipelines.trace import ENTRY, EXIT, FAIL, PREFIX, SKIP, emit, line

CACHE_ROOT_OPTION = "--cache-root"
COMMAND = "clean"
USAGE = f"usage: python -m {NAME} {COMMAND} [{CACHE_ROOT_OPTION} <folder>]"


def cache_root(folder: str | None) -> Path:
    if folder is None:
        return Path(tempfile.gettempdir()) / CACHE_NAME
    return Path(folder)


def inside_temp(root: Path) -> bool:
    temp = Path(tempfile.gettempdir()).resolve()
    return root != temp and root.is_relative_to(temp)


def measure(folder: Path) -> tuple[int, int]:
    files = 0
    size = 0
    pending = [str(folder)]
    while pending:
        with os.scandir(pending.pop()) as entries:
            for entry in entries:
                if os.path.isjunction(entry.path) or entry.is_symlink():
                    continue
                if entry.is_dir(follow_symlinks=False):
                    pending.append(entry.path)
                else:
                    files += 1
                    size += entry.stat(follow_symlinks=False).st_size
    return files, size


def parse(arguments: list[str]) -> str | None:
    if not arguments:
        return None
    if len(arguments) != 2 or arguments[0] != CACHE_ROOT_OPTION or not arguments[1]:
        raise ValueError(f"expected [{CACHE_ROOT_OPTION} <folder>]")
    return arguments[1]


def remove(root: Path) -> str:
    target = root.resolve()
    if not inside_temp(target):
        raise PermissionError(f"cache root {root} is not inside the temp folder")
    if not target.exists():
        emit(PREFIX, SKIP, COMMAND, f"cache_root missing: {root}")
        return ""
    files, size = measure(target)
    shutil.rmtree(target)
    return f"files={files} bytes={size}"


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    try:
        root = cache_root(parse(arguments))
    except ValueError as error:
        line(PREFIX, f"fail: {error}", sys.stderr)
        print(USAGE, file=sys.stderr, flush=True)
        return EXIT_USAGE
    emit(PREFIX, ENTRY, COMMAND, f"cache_root={root}")
    detail = ""
    code = EXIT_OK
    try:
        detail = remove(root)
    except OSError as error:
        emit(PREFIX, FAIL, COMMAND, f"error={type(error).__name__}: {error}")
        code = EXIT_FAIL
    emit(PREFIX, EXIT, COMMAND, " ".join(part for part in (f"code={code}", detail) if part))
    return code


if __name__ == "__main__":
    sys.exit(main())
