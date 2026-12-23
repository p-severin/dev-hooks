from pathlib import Path

import pytest

from dev_hooks.no_test_sleep import check_source, main


def test_asyncio_sleep_zero_is_allowed() -> None:
    source = """\
import asyncio

async def test_yield() -> None:
    await asyncio.sleep(0)
    await asyncio.sleep(0.0)
    await asyncio.sleep(delay=0)
"""
    assert check_source(source, relative="tests/test_ok.py") == []


def test_time_sleep_is_rejected() -> None:
    source = """\
import time

def test_wait() -> None:
    time.sleep(0)
"""
    messages = check_source(source, relative="tests/test_sleep.py")
    assert messages == ["tests/test_sleep.py:4: time.sleep is forbidden in tests"]


def test_nonzero_asyncio_sleep_is_rejected() -> None:
    source = """\
import asyncio

async def test_wait() -> None:
    await asyncio.sleep(0.1)
"""
    messages = check_source(source, relative="tests/test_sleep.py")
    assert messages == ["tests/test_sleep.py:4: asyncio.sleep is forbidden in tests"]


def test_bare_sleep_from_time_is_rejected() -> None:
    source = """\
from time import sleep

def test_wait() -> None:
    sleep(1)
"""
    messages = check_source(source, relative="tests/test_sleep.py")
    assert messages == ["tests/test_sleep.py:4: time.sleep is forbidden in tests"]


def test_bare_sleep_from_asyncio_allows_zero_only() -> None:
    allowed = """\
from asyncio import sleep

async def test_yield() -> None:
    await sleep(0)
"""
    blocked = """\
from asyncio import sleep

async def test_wait() -> None:
    await sleep(1)
"""
    assert check_source(allowed, relative="tests/test_ok.py") == []
    messages = check_source(blocked, relative="tests/test_sleep.py")
    assert messages == ["tests/test_sleep.py:4: asyncio.sleep is forbidden in tests"]


def test_aliased_modules_and_functions_are_checked() -> None:
    source = """\
import time as clock
import asyncio as aio
from time import sleep as pause

def test_wait() -> None:
    clock.sleep(1)
    pause(1)

async def test_aio() -> None:
    await aio.sleep(2)
    await aio.sleep(0)
"""
    messages = check_source(source, relative="tests/test_sleep.py")
    assert messages == [
        "tests/test_sleep.py:6: time.sleep is forbidden in tests",
        "tests/test_sleep.py:7: time.sleep is forbidden in tests",
        "tests/test_sleep.py:10: asyncio.sleep is forbidden in tests",
    ]


def test_unrelated_sleep_is_ignored() -> None:
    source = """\
def sleep(delay: float) -> None:
    return None

def test_local() -> None:
    sleep(1)
"""
    assert check_source(source, relative="tests/test_ok.py") == []


def test_syntax_error_is_reported() -> None:
    messages = check_source("def test_broken(\n", relative="tests/test_sleep.py")
    assert len(messages) == 1
    assert messages[0].startswith("tests/test_sleep.py:")


def test_pyi_body_is_scanned() -> None:
    messages = check_source("import time\ntime.sleep(1)\n", relative="tests/api.pyi")
    assert messages[0].startswith("tests/api.pyi:2:")


def test_extra_exclude_skips_only_the_named_glob() -> None:
    source = "import time\ntime.sleep(1)\n"
    assert (
        check_source(source, relative="tests/notes/a.py", excludes=("tests/notes/**",))
        == []
    )
    messages = check_source(source, relative="tests/a.py", excludes=("tests/notes/**",))
    assert messages[0].startswith("tests/a.py:")


def test_markdown_is_not_scanned() -> None:
    assert check_source("time.sleep(1)\n", relative="README.md") == []


def test_no_test_sleep_hook_filters_test_files() -> None:
    text = (
        Path(__file__)
        .resolve()
        .parents[1]
        .joinpath(".pre-commit-hooks.yaml")
        .read_text(encoding="utf-8")
    )
    block = text.split("id: no-test-sleep", maxsplit=1)[1]
    if "id:" in block:
        block = block.split("id:", maxsplit=1)[0]
    assert "types_or: [python, pyi]" in block
    assert r"files: (^|/)tests?/" in block
    assert "entry: no-test-sleep" in block


def test_cli_rejects_time_sleep(tmp_path: Path) -> None:
    target = tmp_path / "test_mod.py"
    target.write_text("import time\ntime.sleep(1)\n", encoding="utf-8")
    assert main([str(target)]) == 1


def test_cli_accepts_asyncio_sleep_zero(tmp_path: Path) -> None:
    target = tmp_path / "test_mod.py"
    target.write_text("import asyncio\nasyncio.sleep(0)\n", encoding="utf-8")
    assert main([str(target)]) == 0


def test_cli_exclude_skips_the_named_glob(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    notes = tmp_path / "notes"
    notes.mkdir()
    target = notes / "test_a.py"
    target.write_text("import time\ntime.sleep(1)\n", encoding="utf-8")
    assert main(["notes/test_a.py"]) == 1
    assert main(["--exclude", "notes/**", "notes/test_a.py"]) == 0


def test_cli_with_no_paths_succeeds() -> None:
    assert main([]) == 0
