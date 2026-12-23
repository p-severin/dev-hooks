from pathlib import Path

import pytest

from dev_hooks.pytest_skip_reason import check_source, main


def test_marker_with_reason_keyword_passes() -> None:
    source = """\
import pytest

@pytest.mark.skip(reason="needs network")
def test_remote() -> None:
    return None

@pytest.mark.skipif(True, reason="windows only")
def test_win() -> None:
    return None

@pytest.mark.xfail(reason="known bug")
def test_bug() -> None:
    return None
"""
    assert check_source(source, relative="tests/test_ok.py") == []


def test_runtime_skip_and_xfail_with_reason_pass() -> None:
    source = """\
import pytest

def test_runtime() -> None:
    pytest.skip("missing extra")
    pytest.xfail(reason="not implemented")
"""
    assert check_source(source, relative="tests/test_ok.py") == []


def test_bare_skip_marker_is_rejected() -> None:
    source = """\
import pytest

@pytest.mark.skip
def test_remote() -> None:
    return None
"""
    messages = check_source(source, relative="tests/test_skip.py")
    assert messages == [
        "tests/test_skip.py:3: pytest.mark.skip needs a non-empty reason="
    ]


def test_empty_skip_call_marker_is_rejected() -> None:
    source = """\
import pytest

@pytest.mark.skip()
def test_remote() -> None:
    return None
"""
    messages = check_source(source, relative="tests/test_skip.py")
    assert "pytest.mark.skip needs a non-empty reason=" in messages[0]


def test_skipif_without_reason_is_rejected() -> None:
    source = """\
import pytest

@pytest.mark.skipif(True)
def test_win() -> None:
    return None
"""
    messages = check_source(source, relative="tests/test_skip.py")
    assert "pytest.mark.skipif needs a non-empty reason=" in messages[0]


def test_bare_and_empty_xfail_markers_are_rejected() -> None:
    source = """\
import pytest

@pytest.mark.xfail
def test_one() -> None:
    return None

@pytest.mark.xfail()
def test_two() -> None:
    return None
"""
    messages = check_source(source, relative="tests/test_skip.py")
    assert len(messages) == 2
    assert all(
        "pytest.mark.xfail needs a non-empty reason=" in item for item in messages
    )


def test_positional_reason_on_marker_is_rejected() -> None:
    source = """\
import pytest

@pytest.mark.skip("later")
def test_remote() -> None:
    return None
"""
    messages = check_source(source, relative="tests/test_skip.py")
    assert "pytest.mark.skip needs a non-empty reason=" in messages[0]


def test_whitespace_reason_is_rejected() -> None:
    source = """\
import pytest

@pytest.mark.skip(reason="   ")
def test_remote() -> None:
    return None

def test_runtime() -> None:
    pytest.skip("")
    pytest.xfail(reason="\\t")
"""
    messages = check_source(source, relative="tests/test_skip.py")
    assert len(messages) == 3


def test_runtime_skip_without_reason_is_rejected() -> None:
    source = """\
import pytest

def test_runtime() -> None:
    pytest.skip()
    pytest.xfail()
"""
    messages = check_source(source, relative="tests/test_skip.py")
    assert messages == [
        "tests/test_skip.py:4: pytest.skip needs a non-empty reason",
        "tests/test_skip.py:5: pytest.xfail needs a non-empty reason",
    ]


def test_imported_aliases_are_checked() -> None:
    source = """\
import pytest as pt
from pytest import mark, skip, xfail
from pytest.mark import skip as skip_mark

@pt.mark.skip
def test_alias() -> None:
    return None

@mark.xfail()
def test_mark() -> None:
    return None

@skip_mark
def test_imported() -> None:
    return None

def test_runtime() -> None:
    skip()
    xfail(reason="later")
"""
    messages = check_source(source, relative="tests/test_skip.py")
    assert len(messages) == 4


def test_class_marker_is_checked() -> None:
    source = """\
import pytest

@pytest.mark.skip
class TestRemote:
    def test_one(self) -> None:
        return None
"""
    messages = check_source(source, relative="tests/test_skip.py")
    assert messages[0].startswith("tests/test_skip.py:3:")


def test_syntax_error_is_reported() -> None:
    messages = check_source("def test_broken(\n", relative="tests/test_skip.py")
    assert len(messages) == 1
    assert messages[0].startswith("tests/test_skip.py:")


def test_extra_exclude_skips_only_the_named_glob() -> None:
    source = "import pytest\npytest.skip()\n"
    assert (
        check_source(source, relative="tests/notes/a.py", excludes=("tests/notes/**",))
        == []
    )
    messages = check_source(source, relative="tests/a.py", excludes=("tests/notes/**",))
    assert messages[0].startswith("tests/a.py:")


def test_markdown_is_not_scanned() -> None:
    assert check_source("pytest.skip()\n", relative="README.md") == []


def test_pytest_skip_reason_hook_filters_test_files() -> None:
    text = (
        Path(__file__)
        .resolve()
        .parents[1]
        .joinpath(".pre-commit-hooks.yaml")
        .read_text(encoding="utf-8")
    )
    block = text.split("id: pytest-skip-reason", maxsplit=1)[1].split(
        "id:", maxsplit=1
    )[0]
    assert "types_or: [python, pyi]" in block
    assert r"files: (^|/)tests?/" in block
    assert "entry: pytest-skip-reason" in block


def test_cli_rejects_a_bare_skip(tmp_path: Path) -> None:
    target = tmp_path / "test_mod.py"
    target.write_text("import pytest\npytest.skip()\n", encoding="utf-8")
    assert main([str(target)]) == 1


def test_cli_accepts_a_skip_with_reason(tmp_path: Path) -> None:
    target = tmp_path / "test_mod.py"
    target.write_text('import pytest\npytest.skip("later")\n', encoding="utf-8")
    assert main([str(target)]) == 0


def test_cli_exclude_skips_the_named_glob(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    notes = tmp_path / "notes"
    notes.mkdir()
    target = notes / "test_a.py"
    target.write_text("import pytest\npytest.skip()\n", encoding="utf-8")
    assert main(["notes/test_a.py"]) == 1
    assert main(["--exclude", "notes/**", "notes/test_a.py"]) == 0


def test_cli_with_no_paths_succeeds() -> None:
    assert main([]) == 0
