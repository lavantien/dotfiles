import sys
from importlib import import_module

from pipelines.config import EXIT_FAIL, EXIT_OK, EXIT_USAGE, NAME
from pipelines.trace import PREFIX, line

COMMAND = "command"
USAGE = f"usage: python -m {NAME} <command> [args ...]"


def missing_command(error: ImportError, target: str) -> bool:
    lost = error.name
    return isinstance(lost, str) and (target == lost or target.startswith(f"{lost}."))


def run(command: str, rest: list[str]) -> int:
    target = f"{NAME}.{command}"
    try:
        module = import_module(target)
    except ImportError as error:
        if not missing_command(error, target):
            raise
        module = None
    if not callable(getattr(module, "main", None)):
        line(PREFIX, f"fail: unknown command {command}", sys.stderr)
        return EXIT_USAGE
    code = module.main(rest)
    if not isinstance(code, int):
        raise TypeError(f"main returned {code!r} instead of an exit code")
    return code


def exit_code(error: SystemExit) -> int:
    code = error.code
    if code is None:
        return EXIT_OK
    if isinstance(code, int):
        return int(code)
    print(code, file=sys.stderr, flush=True)
    return EXIT_FAIL


def dispatch(command: str, rest: list[str]) -> int:
    line(PREFIX, f"entry command={command}")
    try:
        code = run(command, rest)
    except SystemExit as error:
        code = exit_code(error)
    except Exception as error:
        line(PREFIX, f"fail command={command} error={type(error).__name__}: {error}", sys.stderr)
        code = EXIT_FAIL
    line(PREFIX, f"exit command={command} code={code}")
    return code


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    command = arguments[0] if arguments else ""
    if not command:
        print(USAGE, file=sys.stderr, flush=True)
        return EXIT_USAGE
    return dispatch(command, arguments[1:])


if __name__ == "__main__":
    sys.exit(main())
