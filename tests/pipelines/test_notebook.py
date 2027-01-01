import asyncio
import contextlib
import io
import queue
import random
import sys
import tempfile
import unittest
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple
from unittest import mock

import nbformat
from nbformat.v4 import new_notebook

from pipelines import notebook

ARGUMENTS = "[pipelines] fail name=arguments error="
BUILD_USAGE = "usage: python -m pipelines notebook build --plan <python file> --out <ipynb>\n"
END = "<end of file>"
ENTRY = "[pipelines] entry name=notebook "
EOF = "\x04"
EXIT = "[pipelines] exit name=notebook "
FAIL = "[pipelines] fail name=notebook "
FAIL_CELL = "[pipelines] fail name=cell "
FAIL_INPUT = "[pipelines] fail name=input "
KERNELSPEC = {"name": "python3", "display_name": "Python 3", "language": "python"}
LIMIT_SECONDS = 5
NOTE = "[pipelines] note name=answers "
PREFIX = "[pipelines] "
RUN_USAGE = "       python -m pipelines notebook run <ipynb> [--answers <txt>] [--timeout <seconds>]\n"
RUN_USAGE_LINE = "usage: python -m pipelines notebook run <ipynb> [--answers <txt>] [--timeout <seconds>]\n"
STEP = "[pipelines] step name="
STRIKES = "number=5 error=5 replies with the end of file in a row, stopping the kernel"
TIMEOUT = ("--timeout", "20")


def called(argv: list[str] | None = None) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = notebook.main(argv)
    return code, out.getvalue(), err.getvalue()


@contextlib.contextmanager
def traced() -> Iterator[io.StringIO]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        yield out


def write_source(folder: Path, name: str, text: str) -> Path:
    path = folder / name
    path.write_bytes(text.encode("utf-8"))
    return path


def plan_source(cells: object) -> str:
    return f"def cells():\n    return {cells!r}\n"


def stream_text(cell) -> str:
    return "".join(output["text"] for output in cell.outputs if output["output_type"] == "stream")


def message(msg_type: str, prompt: str = "") -> dict:
    return {"header": {"msg_type": msg_type}, "content": {"prompt": prompt}}


class StdinChannel:
    def __init__(self, items: list) -> None:
        self.items = list(items)
        self.polls = 0
        self.timeouts: list[float | None] = []

    async def get_msg(self, timeout: float | None = None) -> dict:
        self.polls += 1
        self.timeouts.append(timeout)
        await asyncio.sleep(0)
        if not self.items:
            raise queue.Empty
        item = self.items.pop(0)
        if isinstance(item, type):
            raise item
        return item


class KernelClient:
    def __init__(self, items: list) -> None:
        self.allow_stdin = False
        self.stdin_channel = StdinChannel(items)
        self.sent: list[str] = []

    def input(self, value: str) -> None:
        self.sent.append(value)


class KernelManager:
    def __init__(self) -> None:
        self.shutdowns: list[bool] = []

    async def shutdown_kernel(self, now: bool = False) -> None:
        self.shutdowns.append(now)


def scripted(answers: list[str], items: list) -> notebook.ScriptedNotebookClient:
    client = notebook.ScriptedNotebookClient(answers, nb=new_notebook())
    client.kc = KernelClient(items)
    client.km = KernelManager()
    return client


def build(folder: Path, source: str) -> tuple[int, str, str, Path, Path]:
    plan = write_source(folder, "plan.py", source)
    out = folder / "nb.ipynb"
    code, output, errors = called(["build", "--plan", str(plan), "--out", str(out)])
    return code, output, errors, plan, out


def build_entry(plan: Path, out: Path) -> str:
    return f"{ENTRY}command=build plan={plan} out={out}\n"


class BuildCase(unittest.TestCase):
    def test_build_writes_the_notebook_of_the_plan(self):
        cells = [
            {"kind": "markdown", "source": "# Title"},
            {"kind": "code", "source": "print(2 + 3)"},
            {"kind": "code", "source": "print(7 * 7)"},
        ]
        with tempfile.TemporaryDirectory() as temp:
            code, output, errors, plan, out = build(Path(temp), plan_source(cells))
            text = out.read_text(encoding="utf-8")
        self.assertEqual((code, errors), (0, ""))
        saved = nbformat.reads(text, as_version=4)
        nbformat.validate(saved)
        self.assertEqual(saved.nbformat, 4)
        self.assertEqual(saved.metadata["kernelspec"], KERNELSPEC)
        self.assertEqual(saved.metadata["language_info"], {"name": "python"})
        self.assertEqual(
            [(cell.cell_type, cell.source) for cell in saved.cells],
            [("markdown", "# Title"), ("code", "print(2 + 3)"), ("code", "print(7 * 7)")],
        )
        self.assertEqual([cell.outputs for cell in saved.cells[1:]], [[], []])
        self.assertEqual([cell.execution_count for cell in saved.cells[1:]], [None, None])
        self.assertEqual(
            output,
            build_entry(plan, out)
            + f"{STEP}plan cells=3 markdown=1 code=2 inputs=0\n"
            + f"{STEP}write cells=3\n"
            + f"{EXIT}code=0 cells=3\n",
        )

    def test_build_creates_the_missing_parent_folders_of_the_output(self):
        cells = [{"kind": "code", "source": "print(1)"}]
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            plan = write_source(folder, "plan.py", plan_source(cells))
            out = folder / "deep" / "er" / "nb.ipynb"
            code, _, errors = called(["build", "--plan", str(plan), "--out", str(out)])
            self.assertEqual((code, errors), (0, ""))
            self.assertTrue(out.is_file())

    def test_build_counts_the_inputs_of_the_cells(self):
        cells = [
            {"kind": "code", "source": "a = input()", "inputs": ["1", "2"]},
            {"kind": "markdown", "source": "## Part"},
            {"kind": "code", "source": "b = input()", "inputs": ["3"]},
            {"kind": "code", "source": "print(a, b)"},
        ]
        with tempfile.TemporaryDirectory() as temp:
            code, output, errors, plan, out = build(Path(temp), plan_source(cells))
            saved = nbformat.read(str(out), as_version=4)
        self.assertEqual((code, errors), (0, ""))
        self.assertEqual(len(saved.cells), 4)
        self.assertEqual(
            output,
            build_entry(plan, out)
            + f"{STEP}plan cells=4 markdown=1 code=3 inputs=3\n"
            + f"{STEP}write cells=4\n"
            + f"{EXIT}code=0 cells=4\n",
        )

    def test_build_stops_on_a_plan_it_cannot_turn_into_cells(self):
        title = {"kind": "markdown", "source": "# Title"}
        plans = [
            ("TITLE = 'x'\n", "the plan {plan} exports no cells function"),
            (plan_source([("code", "print(1)")]), "cell 0 of the plan {plan} is not a dict of kind and source"),
            (
                plan_source([{"source": "print(1)"}]),
                "cell 0 of the plan {plan} has kind None outside markdown and code",
            ),
            (plan_source([title, {"kind": "code"}]), "cell 1 of the plan {plan} has no source"),
            (plan_source([{"kind": "markdown", "source": ""}]), "cell 0 of the plan {plan} has no source"),
            (
                plan_source([title, {"kind": "markdown", "source": "## Part"}, {"kind": "raw", "source": "text"}]),
                "cell 2 of the plan {plan} has kind 'raw' outside markdown and code",
            ),
        ]
        for index, (source, cause) in enumerate(plans):
            with self.subTest(plan=index), tempfile.TemporaryDirectory() as temp:
                code, output, errors, plan, out = build(Path(temp), source)
                self.assertEqual((code, errors), (1, ""))
                self.assertFalse(out.exists())
                self.assertEqual(
                    output,
                    build_entry(plan, out) + f"{FAIL}error=ValueError: {cause.format(plan=plan)}\n" + f"{EXIT}code=1\n",
                )

    def test_build_stops_on_a_missing_plan_file(self):
        with tempfile.TemporaryDirectory() as temp:
            plan, out = Path(temp) / "missing.py", Path(temp) / "nb.ipynb"
            code, output, errors = called(["build", "--plan", str(plan), "--out", str(out)])
            self.assertFalse(out.exists())
        self.assertEqual((code, errors), (1, ""))
        self.assertEqual(output.splitlines()[::2], [build_entry(plan, out).rstrip(), f"{EXIT}code=1"])
        self.assertIn(f"{FAIL}error=FileNotFoundError:", output)

    def test_build_reads_the_process_arguments_without_an_argument(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            plan = write_source(folder, "plan.py", plan_source([{"kind": "code", "source": "print(1)"}]))
            out = folder / "nb.ipynb"
            with mock.patch.object(sys, "argv", ["notebook", "build", "--plan", str(plan), "--out", str(out)]):
                code, _, errors = called(None)
            self.assertEqual((code, errors), (0, ""))
            self.assertTrue(out.is_file())


class UsageCase(unittest.TestCase):
    def test_no_command_prints_the_usage_of_both_commands(self):
        code, output, errors = called([])
        self.assertEqual((code, output), (2, ""))
        self.assertTrue(errors.startswith(ARGUMENTS), errors)
        self.assertIn(BUILD_USAGE + RUN_USAGE, errors)

    def test_arguments_of_another_shape_print_the_usage_and_exit_2(self):
        shapes = [
            ["collect"],
            ["--plan", "p"],
            ["build"],
            ["build", "--plan"],
            ["build", "--plan", "p", "--out"],
            ["build", "p"],
        ]
        for shape in shapes:
            with self.subTest(shape=shape):
                code, output, errors = called(shape)
                self.assertEqual((code, output), (2, ""))
                self.assertTrue(errors.startswith(ARGUMENTS), errors)
                self.assertIn(BUILD_USAGE, errors)

    def test_run_arguments_of_another_shape_print_the_usage_and_exit_2(self):
        shapes = [
            ["run"],
            ["run", "nb.ipynb", "--timeout"],
            ["run", "nb.ipynb", "--timeout", "0"],
            ["run", "nb.ipynb", "--timeout", "x"],
        ]
        for shape in shapes:
            with self.subTest(shape=shape):
                code, output, errors = called(shape)
                self.assertEqual((code, output), (2, ""))
                self.assertTrue(errors.startswith(ARGUMENTS), errors)
                self.assertIn(RUN_USAGE_LINE, errors)

    def test_an_unknown_argument_after_a_command_prints_the_usage_of_both_commands(self):
        shapes = [["build", "--plan", "p", "--out", "o", "--extra"], ["run", "nb.ipynb", "extra"]]
        for shape in shapes:
            with self.subTest(shape=shape):
                code, output, errors = called(shape)
                self.assertEqual((code, output), (2, ""))
                self.assertTrue(errors.startswith(ARGUMENTS), errors)
                self.assertIn(BUILD_USAGE + RUN_USAGE, errors)


class AnswersCase(unittest.TestCase):
    def test_the_answers_file_holds_1_answer_per_line(self):
        cases = [
            ("1\n50\n", ["1", "50"]),
            ("1\n50", ["1", "50"]),
            ("1\r\n50\r\n", ["1", "50"]),
            ("1\n\n50\n", ["1", "", "50"]),
            ("", []),
            ("\ufeff1\n", ["1"]),
            (" ada \n", [" ada "]),
        ]
        for text, answers in cases:
            with self.subTest(text=text), tempfile.TemporaryDirectory() as temp:
                path = write_source(Path(temp), "answers.txt", text)
                self.assertEqual(notebook.load_answers(path), answers)


class ReplyCase(unittest.IsolatedAsyncioTestCase):
    async def test_the_answers_go_out_in_the_order_of_the_prompts(self):
        client = scripted(["one", "two", "three"], [])
        with traced() as out:
            results = [await client.reply("name: ") for _ in range(3)]
        self.assertEqual(results, [True, True, True])
        self.assertEqual(client.kc.sent, ["one", "two", "three"])
        self.assertEqual((client.answered, client.eof_replies, client.km.shutdowns), (3, 0, []))
        self.assertEqual(
            out.getvalue().splitlines(),
            [
                f"{STEP}prompt number=1 text='name: '",
                f"{STEP}reply number=1 text='one'",
                f"{STEP}prompt number=2 text='name: '",
                f"{STEP}reply number=2 text='two'",
                f"{STEP}prompt number=3 text='name: '",
                f"{STEP}reply number=3 text='three'",
            ],
        )

    async def test_an_exhausted_list_sends_the_end_of_file_reply(self):
        client = scripted(["one"], [])
        with traced() as out:
            results = [await client.reply("") for _ in range(5)]
        self.assertEqual(results, [True] * 5)
        self.assertEqual(client.kc.sent, ["one"] + [EOF] * 4)
        self.assertEqual((client.answered, client.eof_replies, client.km.shutdowns), (1, 4, []))
        self.assertEqual(
            [line for line in out.getvalue().splitlines() if " name=reply " in line],
            [f"{STEP}reply number=1 text='one'"]
            + [f"{STEP}reply number={number} text={END}" for number in range(2, 6)],
        )

    async def test_the_strike_limit_stops_the_kernel(self):
        client = scripted([], [])
        with traced() as out:
            results = [await client.reply("") for _ in range(5)]
        self.assertEqual(results, [True, True, True, True, False])
        self.assertEqual(client.kc.sent, [EOF] * 5)
        self.assertEqual(client.km.shutdowns, [True])
        self.assertEqual(
            out.getvalue().splitlines()[-1],
            f"{FAIL_INPUT}{STRIKES}",
        )

    async def test_many_prompt_and_answer_counts_follow_the_rule(self):
        for seed in range(100):
            generator = random.Random(seed)
            answers = [f"a{number}" for number in range(generator.randrange(0, 9))]
            prompts = generator.randrange(0, 12)
            eof = min(max(prompts - len(answers), 0), 5)
            client = scripted(answers, [])
            with self.subTest(seed=seed, prompts=prompts, answers=answers), traced():
                for _ in range(prompts):
                    if not await client.reply(""):
                        break
                self.assertEqual(client.kc.sent, answers[:prompts] + [EOF] * eof)
                self.assertEqual(client.prompts, min(prompts, len(answers) + 5))
                self.assertEqual(client.answered, min(len(answers), prompts))
                self.assertEqual(client.km.shutdowns, [True] if prompts - len(answers) >= 5 else [])


class PollCase(unittest.IsolatedAsyncioTestCase):
    async def test_an_empty_poll_keeps_polling(self):
        items = [queue.Empty] * 3 + [message("input_request", "a: ")] + [queue.Empty]
        items += [message("input_request", f"{number}: ") for number in range(2, 8)]
        client = scripted(["one", "two"], items)
        with traced():
            await asyncio.wait_for(client.answer_inputs(), LIMIT_SECONDS)
        channel = client.kc.stdin_channel
        self.assertEqual((channel.polls, channel.timeouts), (11, [0.1] * 11))
        self.assertEqual(client.kc.sent, ["one", "two"] + [EOF] * 5)
        self.assertEqual(client.km.shutdowns, [True])

    async def test_a_message_that_is_not_an_input_request_is_skipped(self):
        items = [message("status"), message("input_reply", "x"), message("input_request", "a: ")]
        items += [message("status"), message("input_request", "b: ")]
        items += [message("input_request", "c: ") for _ in range(5)]
        client = scripted(["one", "two"], items)
        with traced() as out:
            await asyncio.wait_for(client.answer_inputs(), LIMIT_SECONDS)
        self.assertEqual(client.kc.stdin_channel.polls, 10)
        self.assertEqual(client.kc.sent, ["one", "two"] + [EOF] * 5)
        self.assertEqual(
            [line for line in out.getvalue().splitlines() if " name=prompt " in line],
            [f"{STEP}prompt number=1 text='a: '", f"{STEP}prompt number=2 text='b: '"]
            + [f"{STEP}prompt number={number} text='c: '" for number in range(3, 8)],
        )


class SetupCase(unittest.IsolatedAsyncioTestCase):
    async def test_the_kernel_setup_allows_stdin_and_stops_the_poller_at_the_end(self):
        prompts = [message("input_request", "name: "), message("input_request", "city: ")]
        client = scripted(["one", "two"], prompts)

        @contextlib.asynccontextmanager
        async def started(self, **kwargs):
            yield

        with mock.patch.object(notebook.NotebookClient, "async_setup_kernel", started), traced():
            async with asyncio.timeout(LIMIT_SECONDS), client.async_setup_kernel():
                self.assertIs(client.kc.allow_stdin, True)
                for _ in range(50):
                    if client.kc.sent:
                        break
                    await asyncio.sleep(0)
            for _ in range(5):
                await asyncio.sleep(0)
        self.assertEqual((client.kc.sent, client.kc.stdin_channel.polls), (["one"], 2))


class Run(NamedTuple):
    path: Path
    answers: Path | None
    code: int
    errors: str
    output: str
    saved: object


class RunCase(unittest.TestCase):
    def built(self, folder: Path, cells: list) -> Path:
        path = folder / "nb.ipynb"
        plan = write_source(folder, "plan.py", plan_source(cells))
        code, _, errors = called(["build", "--plan", str(plan), "--out", str(path)])
        self.assertEqual((code, errors), (0, ""))
        return path

    def run_saved(self, folder: Path, cells: list, answers: str | None = None) -> Run:
        path = self.built(folder, cells)
        file = None if answers is None else write_source(folder, "answers.txt", answers)
        options = [] if file is None else ["--answers", str(file)]
        code, output, errors = called(["run", str(path), *TIMEOUT, *options])
        return Run(path, file, code, errors, output, nbformat.read(str(path), as_version=4))

    def entry(self, path: Path, answers: Path | None, timeout: str = "20") -> str:
        return f"{ENTRY}command=run notebook={path} answers={answers} timeout={timeout}"

    def test_a_run_keeps_the_outputs_and_the_execution_counts(self):
        cells = [
            {"kind": "markdown", "source": "# Prompts"},
            {"kind": "code", "source": 'name = input("name: ")\nprint("hello", name)'},
            {"kind": "code", "source": 'city = input("city: ")\nprint("live", city)'},
        ]
        with tempfile.TemporaryDirectory() as temp:
            run = self.run_saved(Path(temp), cells, "ada\nlondon\n")
        self.assertEqual((run.code, run.errors), (0, ""))
        self.assertEqual([cell.execution_count for cell in run.saved.cells[1:]], [1, 2])
        self.assertIn("hello ada\n", stream_text(run.saved.cells[1]))
        self.assertIn("live london\n", stream_text(run.saved.cells[2]))
        lines = run.output.splitlines()
        self.assertEqual(lines[0], self.entry(run.path, run.answers))
        self.assertEqual(lines[1], f"{STEP}read kernel=python3 code_cells=2 answers=2")
        self.assertEqual(
            [line for line in lines if " state=run" in line],
            [f"{STEP}cell index=1 state=run", f"{STEP}cell index=2 state=run"],
        )
        self.assertEqual(
            [line for line in lines if " name=prompt " in line or " name=reply " in line],
            [
                f"{STEP}prompt number=1 text='name: '",
                f"{STEP}reply number=1 text='ada'",
                f"{STEP}prompt number=2 text='city: '",
                f"{STEP}reply number=2 text='london'",
            ],
        )
        self.assertEqual(lines[-1], f"{EXIT}code=0 code_cells=2 replies=2")

    def test_a_raising_cell_stops_the_run_with_1_and_saves_the_error_output(self):
        cells = [
            {"kind": "code", "source": 'print("before")'},
            {"kind": "code", "source": 'raise ValueError("boom")'},
            {"kind": "code", "source": 'print("after")'},
        ]
        with tempfile.TemporaryDirectory() as temp:
            run = self.run_saved(Path(temp), cells, "x\ny\n")
        self.assertEqual((run.code, run.errors), (1, ""))
        self.assertNotIn(NOTE, run.output)
        self.assertEqual([cell.execution_count for cell in run.saved.cells], [1, 2, None])
        self.assertEqual(stream_text(run.saved.cells[0]), "before\n")
        self.assertEqual(
            [(output["output_type"], output["ename"], output["evalue"]) for output in run.saved.cells[1].outputs],
            [("error", "ValueError", "boom")],
        )
        self.assertEqual(run.saved.cells[2].outputs, [])
        lines = run.output.splitlines()
        self.assertIn(f"{FAIL_CELL}index=1 error=ValueError: boom", lines)
        self.assertEqual([line for line in lines if " name=cell " in line and "index=2" in line], [])
        self.assertEqual(lines[-1], f"{EXIT}code=1")

    def test_more_prompts_than_answers_end_on_the_end_of_file(self):
        cells = [{"kind": "code", "source": 'a = input("a: ")\nb = input("b: ")\nc = input("c: ")\nprint(a, b, c)'}]
        with tempfile.TemporaryDirectory() as temp:
            run = self.run_saved(Path(temp), cells, "1\n2\n")
        self.assertEqual((run.code, run.errors), (1, ""))
        self.assertEqual(
            [line for line in run.output.splitlines() if " name=reply " in line],
            [f"{STEP}reply number=1 text='1'", f"{STEP}reply number=2 text='2'", f"{STEP}reply number=3 text={END}"],
        )
        self.assertIn(f"{FAIL_CELL}index=0 error=EOFError:", run.output.splitlines())
        outputs = run.saved.cells[0].outputs
        self.assertEqual((outputs[-1]["ename"], outputs[-1]["evalue"]), ("EOFError", ""))
        self.assertEqual(run.output.splitlines()[-1], f"{EXIT}code=1")

    def test_a_cell_past_the_timeout_stops_the_run_with_1(self):
        cells = [{"kind": "code", "source": "import time\ntime.sleep(30)"}]
        with tempfile.TemporaryDirectory() as temp:
            path = self.built(Path(temp), cells)
            code, output, errors = called(["run", str(path), "--timeout", "1"])
            saved = nbformat.read(str(path), as_version=4)
        self.assertEqual((code, errors), (1, ""))
        self.assertEqual((saved.cells[0].outputs, saved.cells[0].execution_count), ([], 1))
        timed_out = "A cell timed out while it was being executed, after 1 seconds."
        lines = output.splitlines()
        self.assertEqual(
            [line for line in lines if line.startswith(FAIL_CELL)],
            [f"{FAIL_CELL}index=0 error=CellTimeoutError: {timed_out}"],
        )
        self.assertEqual([line for line in lines if not line.startswith(PREFIX)], [])
        self.assertEqual(lines[-1], f"{EXIT}code=1")

    def test_the_strike_limit_stops_a_kernel_that_asks_again(self):
        cells = [
            {
                "kind": "code",
                "source": 'while True:\n    try:\n        input("again: ")\n    except EOFError:\n        pass',
            }
        ]
        with tempfile.TemporaryDirectory() as temp:
            run = self.run_saved(Path(temp), cells)
        self.assertEqual((run.code, run.errors), (1, ""))
        lines = run.output.splitlines()
        self.assertEqual(
            [line for line in lines if " name=reply " in line],
            [f"{STEP}reply number={number} text={END}" for number in range(1, 6)],
        )
        self.assertEqual(
            [line for line in lines if line.startswith(FAIL_INPUT)],
            [f"{FAIL_INPUT}{STRIKES}"],
        )
        self.assertTrue(any(line.startswith(f"{FAIL_CELL}index=0 error=DeadKernelError: ") for line in lines), lines)
        self.assertEqual(lines[-1], f"{EXIT}code=1")

    def test_a_run_reads_files_from_the_folder_of_the_notebook_and_notes_the_unused_answers(self):
        cells = [{"kind": "code", "source": 'name = input("name: ")\nprint(open("data.txt").read().strip(), name)'}]
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            write_source(folder, "data.txt", "hello file\n")
            run = self.run_saved(folder, cells, "ada\nlondon\nparis\n")
        self.assertEqual((run.code, run.errors), (0, ""))
        self.assertIn("hello file ada\n", stream_text(run.saved.cells[0]))
        self.assertEqual(
            run.output.splitlines()[-3:],
            [f"{STEP}write code_cells=1 replies=1", f"{NOTE}unused=2", f"{EXIT}code=0 code_cells=1 replies=1"],
        )

    def test_a_notebook_without_a_kernel_name_stops_the_run_with_1(self):
        runs = [([], "600"), (["--timeout", "1"], "1")]
        for options, timeout in runs:
            with self.subTest(options=options), tempfile.TemporaryDirectory() as temp:
                path = Path(temp) / "nb.ipynb"
                nbformat.write(new_notebook(), path)
                before = path.read_bytes()
                code, output, errors = called(["run", str(path), *options])
                self.assertEqual(path.read_bytes(), before)
                self.assertEqual((code, errors), (1, ""))
                self.assertEqual(
                    output,
                    f"{self.entry(path, None, timeout)}\n"
                    f"{FAIL}error=ValueError: the notebook {path} has no kernelspec name\n"
                    f"{EXIT}code=1\n",
                )

    def test_a_missing_answers_file_stops_the_run_with_1(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            path = self.built(folder, [{"kind": "code", "source": "print(1)"}])
            before = path.read_bytes()
            missing = folder / "missing.txt"
            code, output, errors = called(["run", str(path), "--answers", str(missing)])
            self.assertEqual(path.read_bytes(), before)
        self.assertEqual((code, errors), (1, ""))
        self.assertEqual(output.splitlines()[::2], [self.entry(path, missing, "600"), f"{EXIT}code=1"])
        self.assertIn(f"{FAIL}error=FileNotFoundError:", output)


if __name__ == "__main__":
    unittest.main()
