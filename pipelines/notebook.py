import argparse
import asyncio
import importlib.util
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from queue import Empty
from typing import Never, TextIO

import nbformat
from nbclient import NotebookClient
from nbclient.exceptions import CellExecutionError, CellTimeoutError, DeadKernelError
from nbclient.util import ensure_async
from nbformat import NotebookNode
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

from pipelines.config import EXIT_FAIL, EXIT_OK, READ_ENCODING
from pipelines.config.notebook import (
    ANSWERS,
    ANSWERS_OPTION,
    ARGUMENTS,
    BUILD,
    BUILD_USAGE,
    CELL,
    CELLS,
    CODE,
    COMMAND,
    CONTENT,
    DISPLAY_NAME,
    EOF_REPLY,
    EOF_STRIKE_LIMIT,
    EOF_TEXT,
    HEADER,
    INPUT,
    INPUT_REQUEST,
    INPUTS,
    KERNEL_DISPLAY_NAME,
    KERNEL_LANGUAGE,
    KERNEL_NAME,
    KERNELSPEC,
    KIND,
    LANGUAGE,
    LANGUAGE_INFO,
    LINE_BREAK,
    MARKDOWN,
    MESSAGE_TYPE,
    METADATA,
    NBFORMAT_VERSION,
    NEEDS_SECONDS,
    NOTE,
    NOTEBOOK_ARGUMENT,
    OUT_OPTION,
    PATH,
    PLAN,
    PLAN_MODULE,
    PLAN_OPTION,
    POLL_SECONDS,
    PROGRAM,
    PROMPT,
    READ,
    REPLY,
    RUN,
    RUN_USAGE,
    SOURCE,
    SPEC_NAME,
    STATE_RUN,
    STATUS,
    STEP,
    SUBCOMMAND,
    TIMEOUT_MINIMUM,
    TIMEOUT_OPTION,
    TIMEOUT_SECONDS,
    USAGE,
    WRITE,
)
from pipelines.trace import ENTRY, EXIT, FAIL, PREFIX, emit

BUILDERS = {CODE: new_code_cell, MARKDOWN: new_markdown_cell}
KINDS = (MARKDOWN, CODE)
KERNEL_FAILURES = (OSError, CellTimeoutError, DeadKernelError)


def fail(name: str, detail: str, stream: TextIO | None = None) -> None:
    emit(PREFIX, FAIL, name, detail.partition(LINE_BREAK)[0].rstrip(), stream)


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> Never:
        fail(ARGUMENTS, f"error={message}", sys.stderr)
        super().error(message)


def positive_seconds(text: str) -> int:
    value = int(text)
    if value < TIMEOUT_MINIMUM:
        raise argparse.ArgumentTypeError(NEEDS_SECONDS)
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(prog=PROGRAM, usage=USAGE, allow_abbrev=False, color=False)
    commands = parser.add_subparsers(dest=SUBCOMMAND, required=True, parser_class=Parser)
    build = commands.add_parser(BUILD, usage=BUILD_USAGE)
    build.add_argument(PLAN_OPTION, type=Path, required=True)
    build.add_argument(OUT_OPTION, type=Path, required=True)
    run = commands.add_parser(RUN, usage=RUN_USAGE)
    run.add_argument(NOTEBOOK_ARGUMENT, type=Path)
    run.add_argument(ANSWERS_OPTION, type=Path)
    run.add_argument(TIMEOUT_OPTION, type=positive_seconds, default=TIMEOUT_SECONDS)
    return parser


def load_plan(path: Path) -> list:
    spec = importlib.util.spec_from_file_location(PLAN_MODULE, path)
    if spec is None or spec.loader is None:
        raise ValueError(f"the plan {path} has no python loader")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    cells = getattr(module, CELLS, None)
    if not callable(cells):
        raise ValueError(f"the plan {path} exports no {CELLS} function")
    return list(cells())


def checked_cells(cells: list, path: Path) -> list[dict]:
    checked = []
    for index, cell in enumerate(cells):
        if not isinstance(cell, dict):
            raise ValueError(f"cell {index} of the plan {path} is not a dict of {KIND} and {SOURCE}")
        kind = cell.get(KIND)
        if kind not in KINDS:
            raise ValueError(f"cell {index} of the plan {path} has kind {kind!r} outside {MARKDOWN} and {CODE}")
        source = cell.get(SOURCE)
        if not isinstance(source, str) or not source:
            raise ValueError(f"cell {index} of the plan {path} has no {SOURCE}")
        checked.append(cell)
    return checked


def make_notebook(cells: list[dict]) -> NotebookNode:
    notebook = new_notebook()
    notebook.metadata[KERNELSPEC] = {
        SPEC_NAME: KERNEL_NAME,
        DISPLAY_NAME: KERNEL_DISPLAY_NAME,
        LANGUAGE: KERNEL_LANGUAGE,
    }
    notebook.metadata[LANGUAGE_INFO] = {SPEC_NAME: KERNEL_LANGUAGE}
    notebook.cells = [BUILDERS[cell[KIND]](cell[SOURCE]) for cell in cells]
    return notebook


def build_notebook(options: argparse.Namespace) -> tuple[int, str]:
    cells = checked_cells(load_plan(options.plan), options.plan)
    kinds = [cell[KIND] for cell in cells]
    inputs = sum(len(cell[INPUTS]) for cell in cells if INPUTS in cell)
    emit(
        PREFIX,
        STEP,
        PLAN,
        f"cells={len(cells)} markdown={kinds.count(MARKDOWN)} code={kinds.count(CODE)} inputs={inputs}",
    )
    notebook = make_notebook(cells)
    options.out.parent.mkdir(parents=True, exist_ok=True)
    nbformat.write(notebook, options.out)
    emit(PREFIX, STEP, WRITE, f"cells={len(cells)}")
    return EXIT_OK, f"cells={len(cells)}"


def load_answers(path: Path) -> list[str]:
    lines = path.read_text(encoding=READ_ENCODING).split(LINE_BREAK)
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def executes(cell: NotebookNode) -> bool:
    return cell.cell_type == CODE and bool(cell.source.strip())


class ScriptedNotebookClient(NotebookClient):
    def __init__(self, answers: list[str], **kwargs) -> None:
        super().__init__(**kwargs)
        self.answers = list(answers)
        self.answered = 0
        self.prompts = 0
        self.eof_replies = 0
        self.cell = None
        self.on_cell_start = self.trace_cell_start
        self.on_cell_executed = self.trace_cell_executed

    def trace_cell_start(self, cell: NotebookNode, cell_index: int, **kwargs) -> None:
        if executes(cell):
            self.cell = cell_index
            emit(PREFIX, STEP, CELL, f"index={cell_index} state={STATE_RUN}")

    def trace_cell_executed(self, cell: NotebookNode, cell_index: int, execute_reply: dict, **kwargs) -> None:
        if executes(cell):
            state = execute_reply[CONTENT][STATUS]
            emit(
                PREFIX,
                STEP,
                CELL,
                f"index={cell_index} state={state} execution_count={cell.execution_count} outputs={len(cell.outputs)}",
            )

    @asynccontextmanager
    async def async_setup_kernel(self, **kwargs) -> AsyncIterator[None]:
        async with super().async_setup_kernel(**kwargs):
            self.kc.allow_stdin = True
            poller = asyncio.ensure_future(self.answer_inputs())
            try:
                yield
            finally:
                poller.cancel()
                with suppress(asyncio.CancelledError):
                    await poller

    async def answer_inputs(self) -> None:
        while True:
            try:
                msg = await self.kc.stdin_channel.get_msg(timeout=POLL_SECONDS)
            except Empty:
                continue
            if msg[HEADER][MESSAGE_TYPE] != INPUT_REQUEST:
                continue
            if not await self.reply(msg[CONTENT].get(PROMPT, "")):
                return

    async def reply(self, prompt: str) -> bool:
        self.prompts += 1
        emit(PREFIX, STEP, PROMPT, f"number={self.prompts} text={prompt!r}")
        if self.answered < len(self.answers):
            value = self.answers[self.answered]
            self.answered += 1
            self.kc.input(value)
            emit(PREFIX, STEP, REPLY, f"number={self.prompts} text={value!r}")
            return True
        self.eof_replies += 1
        self.kc.input(EOF_REPLY)
        emit(PREFIX, STEP, REPLY, f"number={self.prompts} text={EOF_TEXT}")
        if self.eof_replies < EOF_STRIKE_LIMIT:
            return True
        cause = f"{self.eof_replies} replies with the end of file in a row, stopping the kernel"
        fail(INPUT, f"number={self.prompts} error={cause}")
        await ensure_async(self.km.shutdown_kernel(now=True))
        return False


def run_notebook(options: argparse.Namespace) -> tuple[int, str]:
    notebook = nbformat.read(options.notebook, as_version=NBFORMAT_VERSION)
    kernel = notebook.metadata.get(KERNELSPEC, {}).get(SPEC_NAME)
    if not kernel:
        raise ValueError(f"the notebook {options.notebook} has no kernelspec name")
    answers = load_answers(options.answers) if options.answers is not None else []
    code_cells = sum(cell.cell_type == CODE for cell in notebook.cells)
    emit(PREFIX, STEP, READ, f"kernel={kernel} code_cells={code_cells} answers={len(answers)}")
    client = ScriptedNotebookClient(
        answers,
        nb=notebook,
        timeout=options.timeout,
        kernel_name=kernel,
        resources={METADATA: {PATH: str(options.notebook.parent)}},
    )
    code = EXIT_OK
    try:
        asyncio.run(client.async_execute(), loop_factory=asyncio.SelectorEventLoop)
    except CellExecutionError as error:
        fail(CELL, f"index={client.cell} error={error.ename}: {error.evalue}")
        code = EXIT_FAIL
    except KERNEL_FAILURES as error:
        fail(CELL, f"index={client.cell} error={type(error).__name__}: {error}")
        code = EXIT_FAIL
    nbformat.write(notebook, options.notebook)
    emit(PREFIX, STEP, WRITE, f"code_cells={code_cells} replies={client.answered}")
    if code == EXIT_OK and client.answered < len(answers):
        emit(PREFIX, NOTE, ANSWERS, f"unused={len(answers) - client.answered}")
    if code == EXIT_FAIL:
        return code, ""
    return code, f"code_cells={code_cells} replies={client.answered}"


WORK = {BUILD: build_notebook, RUN: run_notebook}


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
    except Exception as error:
        fail(COMMAND, f"error={type(error).__name__}: {error}")
        code, detail = EXIT_FAIL, ""
    emit(PREFIX, EXIT, COMMAND, f"code={code} {detail}".rstrip())
    return code


if __name__ == "__main__":
    sys.exit(main())
