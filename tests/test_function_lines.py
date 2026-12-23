from pathlib import Path

import pytest

from dev_hooks.function_lines import check_source, main


def _function(name: str, body_lines: int, *, async_: bool = False) -> str:
    keyword = "async def" if async_ else "def"
    body = "\n".join(f"    value_{index} = {index}" for index in range(body_lines))
    return f"{keyword} {name}():\n{body}\n"


def test_function_at_the_limit_passes() -> None:
    source = _function("work", 119)
    assert check_source(source, relative="mod.py", limit=120) == []


def test_function_over_the_limit_is_rejected() -> None:
    source = _function("work", 120)
    messages = check_source(source, relative="mod.py", limit=120)
    assert messages == ["mod.py:1: work has 121 nonblank lines (limit 120)"]


def test_blank_lines_do_not_count() -> None:
    lines = ["def work():"]
    for index in range(119):
        lines.append(f"    value_{index} = {index}")
        lines.append("")
    source = "\n".join(lines) + "\n"
    assert check_source(source, relative="mod.py", limit=120) == []


def test_async_function_over_the_limit_is_rejected() -> None:
    source = _function("fetch", 120, async_=True)
    messages = check_source(source, relative="mod.py", limit=120)
    assert messages == ["mod.py:1: fetch has 121 nonblank lines (limit 120)"]


def test_nested_function_is_checked_on_its_own() -> None:
    inner = "\n".join(f"        inner_{index} = {index}" for index in range(5))
    source = f"def outer():\n    def inner():\n{inner}\n    return inner\n"
    messages = check_source(source, relative="mod.py", limit=4)
    assert any("inner has" in message for message in messages)
    assert any("outer has" in message for message in messages)


def test_custom_limit_is_applied() -> None:
    source = _function("work", 4)
    assert check_source(source, relative="mod.py", limit=5) == []
    messages = check_source(source, relative="mod.py", limit=4)
    assert messages == ["mod.py:1: work has 5 nonblank lines (limit 4)"]


def test_syntax_error_is_reported() -> None:
    messages = check_source("def work(\n", relative="mod.py")
    assert len(messages) == 1
    assert messages[0].startswith("mod.py:")


def test_pyi_function_is_scanned() -> None:
    source = _function("work", 120)
    messages = check_source(source, relative="types.pyi", limit=120)
    assert messages[0].startswith("types.pyi:1: work has")


def test_migration_revisions_are_excluded() -> None:
    source = _function("work", 120)
    assert (
        check_source(source, relative="app/migrations/versions/0001_init.py", limit=1)
        == []
    )
    assert (
        check_source(source, relative="pkg/alembic/versions/0001_init.py", limit=1)
        == []
    )


def test_generated_module_is_excluded() -> None:
    source = _function("work", 120)
    assert check_source(source, relative="pkg/generated/models.py", limit=1) == []


def test_extra_exclude_skips_only_the_named_glob() -> None:
    source = _function("work", 120)
    assert (
        check_source(source, relative="notes/a.py", limit=1, excludes=("notes/**",))
        == []
    )
    messages = check_source(
        source, relative="src/a.py", limit=1, excludes=("notes/**",)
    )
    assert messages[0].startswith("src/a.py:1:")


def test_markdown_is_not_scanned() -> None:
    assert check_source(_function("work", 120), relative="README.md", limit=1) == []


def test_function_line_limit_hook_receives_python_files() -> None:
    text = (
        Path(__file__)
        .resolve()
        .parents[1]
        .joinpath(".pre-commit-hooks.yaml")
        .read_text(encoding="utf-8")
    )
    block = text.split("id: function-line-limit", maxsplit=1)[1].split(
        "id:", maxsplit=1
    )[0]
    assert "types_or: [python, pyi]" in block
    assert "entry: function-line-limit" in block


def test_cli_rejects_a_long_function(tmp_path: Path) -> None:
    target = tmp_path / "mod.py"
    target.write_text(_function("work", 120), encoding="utf-8")
    assert main([str(target)]) == 1


def test_cli_accepts_a_short_function(tmp_path: Path) -> None:
    target = tmp_path / "mod.py"
    target.write_text("def work():\n    return 1\n", encoding="utf-8")
    assert main([str(target)]) == 0


def test_cli_limit_flag_changes_the_ceiling(tmp_path: Path) -> None:
    target = tmp_path / "mod.py"
    target.write_text(_function("work", 4), encoding="utf-8")
    assert main(["--limit", "5", str(target)]) == 0
    assert main(["--limit", "4", str(target)]) == 1


def test_cli_exclude_skips_the_named_glob(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    notes = tmp_path / "notes"
    notes.mkdir()
    target = notes / "a.py"
    target.write_text(_function("work", 120), encoding="utf-8")
    assert main(["notes/a.py"]) == 1
    assert main(["--exclude", "notes/**", "notes/a.py"]) == 0


def test_cli_with_no_paths_succeeds() -> None:
    assert main([]) == 0
