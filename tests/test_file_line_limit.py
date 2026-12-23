from pathlib import Path

import pytest

from dev_hooks.file_line_limit import (
    DEFAULT_MAX_LINES,
    DEFAULT_MAX_TEST_LINES,
    SPLIT_ADVICE,
    check_paths,
    is_test_file,
    line_count,
    main,
)


def _write_lines(root: Path, relative: str, count: int) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(f"line {index}\n" for index in range(count)), encoding="utf-8"
    )
    return path


def _check(
    root: Path,
    relative: str,
    *,
    max_lines: int = DEFAULT_MAX_LINES,
    max_test_lines: int = DEFAULT_MAX_TEST_LINES,
    excludes: tuple[str, ...] = (),
) -> list[str]:
    return check_paths(
        [root / relative],
        root=root,
        max_lines=max_lines,
        max_test_lines=max_test_lines,
        excludes=excludes,
    )


def test_line_count_uses_physical_splitlines() -> None:
    assert line_count("") == 0
    assert line_count("one") == 1
    assert line_count("one\n") == 1
    assert line_count("one\ntwo\n") == 2
    assert line_count("one\n\ntwo") == 3


def test_default_source_limit_is_500() -> None:
    assert DEFAULT_MAX_LINES == 500
    assert DEFAULT_MAX_TEST_LINES == 600


def test_source_file_at_500_lines_passes(tmp_path: Path) -> None:
    _write_lines(tmp_path, "src/app.py", 500)
    assert _check(tmp_path, "src/app.py") == []


def test_source_file_at_501_lines_fails(tmp_path: Path) -> None:
    _write_lines(tmp_path, "src/app.py", 501)
    assert _check(tmp_path, "src/app.py") == ["src/app.py: 501 lines (limit 500)"]


def test_file_under_tests_uses_the_test_limit(tmp_path: Path) -> None:
    _write_lines(tmp_path, "tests/test_app.py", 600)
    assert _check(tmp_path, "tests/test_app.py") == []
    _write_lines(tmp_path, "pkg/tests/helpers.py", 600)
    assert _check(tmp_path, "pkg/tests/helpers.py") == []


def test_test_file_at_601_lines_fails(tmp_path: Path) -> None:
    _write_lines(tmp_path, "tests/test_app.py", 601)
    assert _check(tmp_path, "tests/test_app.py") == [
        "tests/test_app.py: 601 lines (limit 600)"
    ]


def test_test_name_patterns_use_the_test_limit(tmp_path: Path) -> None:
    _write_lines(tmp_path, "src/test_parser.py", 501)
    assert _check(tmp_path, "src/test_parser.py") == []
    _write_lines(tmp_path, "src/parser_test.py", 501)
    assert _check(tmp_path, "src/parser_test.py") == []
    _write_lines(tmp_path, "src/test_parser.py", 601)
    assert _check(tmp_path, "src/test_parser.py") == [
        "src/test_parser.py: 601 lines (limit 600)"
    ]


def test_is_test_file_matches_directory_and_name() -> None:
    assert is_test_file("tests/conftest.py")
    assert is_test_file("pkg/tests/unit/case.py")
    assert is_test_file("src/test_app.py")
    assert is_test_file("src/app_test.py")
    assert not is_test_file("src/app.py")
    assert not is_test_file("src/testing.py")
    assert not is_test_file("test/app.py")


def test_custom_max_lines_and_max_test_lines(tmp_path: Path) -> None:
    _write_lines(tmp_path, "src/app.py", 11)
    _write_lines(tmp_path, "tests/test_app.py", 21)
    assert _check(tmp_path, "src/app.py", max_lines=11) == []
    assert _check(tmp_path, "src/app.py", max_lines=10) == [
        "src/app.py: 11 lines (limit 10)"
    ]
    assert _check(tmp_path, "tests/test_app.py", max_test_lines=21) == []
    assert _check(tmp_path, "tests/test_app.py", max_test_lines=20) == [
        "tests/test_app.py: 21 lines (limit 20)"
    ]


def test_lockfile_codegen_and_migration_are_skipped(tmp_path: Path) -> None:
    relatives = (
        "uv.lock",
        "pkg/generated/models.py",
        "app/migrations/versions/0001_init.py",
        "pkg/alembic/versions/0001_init.py",
        "src/models_pb2.py",
        "assets/logo.png",
    )
    for relative in relatives:
        _write_lines(tmp_path, relative, 501)
        assert _check(tmp_path, relative) == []


def test_binary_file_is_skipped(tmp_path: Path) -> None:
    target = tmp_path / "src" / "blob.dat"
    target.parent.mkdir()
    target.write_bytes(b"\x00\x01" * 500)
    assert _check(tmp_path, "src/blob.dat") == []
    latin = tmp_path / "src" / "legacy.txt"
    latin.write_bytes(b"\xff\xfe not utf-8\n" * 501)
    assert _check(tmp_path, "src/legacy.txt") == []


def test_extra_exclude_skips_only_that_glob(tmp_path: Path) -> None:
    _write_lines(tmp_path, "notes/big.py", 501)
    _write_lines(tmp_path, "src/big.py", 501)
    assert _check(tmp_path, "notes/big.py", excludes=("notes/**",)) == []
    assert _check(tmp_path, "src/big.py", excludes=("notes/**",))


def test_fixtures_directory_files_are_skipped(tmp_path: Path) -> None:
    relatives = (
        "tests/fixtures/page.py",
        "tests/fixtures/page.html",
        "tests/fixtures/data.json",
    )
    for relative in relatives:
        _write_lines(tmp_path, relative, 601)
        assert _check(tmp_path, relative) == []


def test_nested_fixtures_directory_is_skipped(tmp_path: Path) -> None:
    relative = "scraping/tests/fixtures/capture.py"
    _write_lines(tmp_path, relative, 601)
    assert _check(tmp_path, relative) == []
    py_relative = "src/fixtures/app.py"
    _write_lines(tmp_path, py_relative, 501)
    assert _check(tmp_path, py_relative) == []


def test_fixtures_filename_still_enforces_source_limit(tmp_path: Path) -> None:
    _write_lines(tmp_path, "src/fixtures.py", 500)
    assert _check(tmp_path, "src/fixtures.py") == []
    _write_lines(tmp_path, "src/fixtures.py", 501)
    assert _check(tmp_path, "src/fixtures.py") == [
        "src/fixtures.py: 501 lines (limit 500)"
    ]


def test_non_code_suffixes_are_skipped(tmp_path: Path) -> None:
    relatives = (
        "docs/guide.md",
        "docs/guide.MD",
        "data/payload.json",
        "data/payload.JSON",
        "pages/index.html",
        "static/app.css",
        "config/app.toml",
        "config/app.yml",
    )
    for relative in relatives:
        _write_lines(tmp_path, relative, 501)
        assert _check(tmp_path, relative) == []


def test_source_py_and_sh_use_the_source_limit(tmp_path: Path) -> None:
    _write_lines(tmp_path, "src/app.py", 500)
    assert _check(tmp_path, "src/app.py") == []
    _write_lines(tmp_path, "src/app.py", 501)
    assert _check(tmp_path, "src/app.py") == ["src/app.py: 501 lines (limit 500)"]
    _write_lines(tmp_path, "scripts/run.sh", 500)
    assert _check(tmp_path, "scripts/run.sh") == []
    _write_lines(tmp_path, "scripts/run.sh", 501)
    assert _check(tmp_path, "scripts/run.sh") == [
        "scripts/run.sh: 501 lines (limit 500)"
    ]


def test_tests_py_still_uses_the_test_limit(tmp_path: Path) -> None:
    _write_lines(tmp_path, "tests/test_app.py", 600)
    assert _check(tmp_path, "tests/test_app.py") == []
    _write_lines(tmp_path, "tests/test_app.py", 601)
    assert _check(tmp_path, "tests/test_app.py") == [
        "tests/test_app.py: 601 lines (limit 600)"
    ]


def test_cli_prints_counts_and_split_advice(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    _write_lines(tmp_path, "src/app.py", 501)
    _write_lines(tmp_path, "src/ok.py", 500)
    assert main(["src/app.py", "src/ok.py"]) == 1
    err = capsys.readouterr().err
    assert "src/app.py: 501 lines (limit 500)" in err
    assert "src/ok.py" not in err
    assert err.count(SPLIT_ADVICE) == 1
    assert "Source files fail above 500 lines" in err
    assert "Test files fail above 600 lines" in err
    assert "helpers.py" in err
    assert "utils.py" in err
    assert "misc.py" in err
    assert "common.py" in err
    assert "*_part2.py" in err
    assert "mechanical re-export shims" in err
    assert "models/types, parsing, I/O, CLI, orchestration" in err
    assert "<module>/__init__.py" in err


def test_cli_custom_limits(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    _write_lines(tmp_path, "src/app.py", 11)
    _write_lines(tmp_path, "tests/test_app.py", 21)
    assert main(["--max-lines", "11", "src/app.py"]) == 0
    assert main(["--max-lines", "10", "src/app.py"]) == 1
    assert main(["--max-test-lines", "21", "tests/test_app.py"]) == 0
    assert main(["--max-test-lines", "20", "tests/test_app.py"]) == 1


def test_cli_with_no_paths_succeeds() -> None:
    assert main([]) == 0


def test_file_line_limit_hook_is_registered() -> None:
    text = (
        Path(__file__)
        .resolve()
        .parents[1]
        .joinpath(".pre-commit-hooks.yaml")
        .read_text(encoding="utf-8")
    )
    block = text.split("id: file-line-limit", maxsplit=1)[1].split("id:", maxsplit=1)[0]
    assert "entry: file-line-limit" in block
    assert "types: [file]" in block
