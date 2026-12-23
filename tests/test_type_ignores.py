from pathlib import Path

import pytest

from dev_hooks.type_ignores import check_source, main, violation


def test_valid_typed_ignore_with_reason_passes() -> None:
    source = (
        "import missing  # type: ignore[ty:unresolved-import] optional C extension\n"
    )
    assert check_source(source, relative="mod.py") == []


def test_multiple_ty_codes_with_reason_pass() -> None:
    source = (
        "value = call()  # type: ignore[ty:unresolved-import, ty:invalid-assignment] "
        "third-party stub gap\n"
    )
    assert check_source(source, relative="mod.py") == []


def test_bare_type_ignore_is_rejected() -> None:
    messages = check_source("value = 1  # type: ignore\n", relative="mod.py")
    assert len(messages) == 1
    assert messages[0].startswith("mod.py:1: bare type: ignore")


def test_empty_brackets_are_rejected() -> None:
    messages = check_source("value = 1  # type: ignore[]\n", relative="mod.py")
    assert len(messages) == 1
    assert "names no rule" in messages[0]


def test_ty_native_ignore_is_rejected() -> None:
    messages = check_source(
        "value = 1  # ty: ignore[invalid-assignment]\n", relative="mod.py"
    )
    assert len(messages) == 1
    assert "ty's ignore comment" in messages[0]


def test_code_without_ty_prefix_is_rejected() -> None:
    messages = check_source(
        "value = 1  # type: ignore[attr-defined] missing stub\n",
        relative="mod.py",
    )
    assert len(messages) == 1
    assert "attr-defined" in messages[0]
    assert "no ty: prefix" in messages[0]


def test_missing_reason_is_rejected() -> None:
    messages = check_source(
        "value = 1  # type: ignore[ty:unresolved-import]\n",
        relative="mod.py",
    )
    assert len(messages) == 1
    assert "needs a reason" in messages[0]


def test_hash_inside_a_string_is_not_an_ignore() -> None:
    source = 'note = "# type: ignore"\n'
    assert check_source(source, relative="mod.py") == []


def test_plain_comment_is_ignored_by_this_hook() -> None:
    assert check_source("value = 1  # keep going\n", relative="mod.py") == []


def test_pyi_body_is_scanned() -> None:
    messages = check_source("value: int  # type: ignore\n", relative="types.pyi")
    assert messages[0].startswith("types.pyi:1:")


def test_migration_revisions_are_excluded() -> None:
    source = "value = 1  # type: ignore\n"
    assert check_source(source, relative="app/migrations/versions/0001_init.py") == []
    assert check_source(source, relative="pkg/alembic/versions/0001_init.py") == []


def test_generated_module_is_excluded() -> None:
    source = "value = 1  # type: ignore\n"
    assert check_source(source, relative="pkg/generated/models.py") == []


def test_extra_exclude_skips_only_the_named_glob() -> None:
    source = "value = 1  # type: ignore\n"
    assert check_source(source, relative="notes/a.py", excludes=("notes/**",)) == []
    messages = check_source(source, relative="src/a.py", excludes=("notes/**",))
    assert messages[0].startswith("src/a.py:1:")


def test_markdown_is_not_scanned() -> None:
    assert check_source("# type: ignore\n", relative="README.md") == []


def test_unclosed_string_is_reported() -> None:
    messages = check_source('value = "open\n', relative="mod.py")
    assert len(messages) == 1
    assert messages[0].startswith("mod.py:")


def test_unclosed_bracket_is_treated_as_bare_ignore() -> None:
    message = violation("# type: ignore[ty:unresolved-import")
    assert message is not None
    assert "bare type: ignore" in message


def test_type_ignore_codes_hook_receives_python_files() -> None:
    text = (
        Path(__file__)
        .resolve()
        .parents[1]
        .joinpath(".pre-commit-hooks.yaml")
        .read_text(encoding="utf-8")
    )
    block = text.split("id: type-ignore-codes", maxsplit=1)[1].split("id:", maxsplit=1)[
        0
    ]
    assert "types_or: [python, pyi]" in block
    assert "entry: type-ignore-codes" in block


def test_cli_rejects_a_bare_ignore(tmp_path: Path) -> None:
    target = tmp_path / "mod.py"
    target.write_text("value = 1  # type: ignore\n", encoding="utf-8")
    assert main([str(target)]) == 1


def test_cli_accepts_a_typed_ignore_with_reason(tmp_path: Path) -> None:
    target = tmp_path / "mod.py"
    target.write_text(
        "import missing  # type: ignore[ty:unresolved-import] optional extra\n",
        encoding="utf-8",
    )
    assert main([str(target)]) == 0


def test_cli_exclude_skips_the_named_glob(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    notes = tmp_path / "notes"
    notes.mkdir()
    target = notes / "a.py"
    target.write_text("value = 1  # type: ignore\n", encoding="utf-8")
    assert main(["notes/a.py"]) == 1
    assert main(["--exclude", "notes/**", "notes/a.py"]) == 0


def test_cli_with_no_paths_succeeds() -> None:
    assert main([]) == 0
