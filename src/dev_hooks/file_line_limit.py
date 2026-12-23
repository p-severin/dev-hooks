"""Reject files whose physical line count exceeds the limit."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from dev_hooks.globs import compile_globs, matches, relative_of
from dev_hooks.tokens import DEFAULT_EXCLUDES

if TYPE_CHECKING:
    from collections.abc import Sequence

DEFAULT_MAX_LINES = 500
DEFAULT_MAX_TEST_LINES = 600

SKIP_SUFFIXES = frozenset(
    {
        ".cfg",
        ".conf",
        ".css",
        ".csv",
        ".htm",
        ".html",
        ".ini",
        ".json",
        ".jsonl",
        ".markdown",
        ".md",
        ".rst",
        ".scss",
        ".svg",
        ".toml",
        ".tsv",
        ".txt",
        ".xml",
        ".yaml",
        ".yml",
    }
)

SPLIT_GUIDANCE = (
    "Split by domain responsibility (models/types, parsing, I/O, CLI, orchestration).\n"
    "When a module grows past the limit, turn it into a package "
    "(<module>/__init__.py + cohesive submodules) while preserving its public API.\n"
    "Do NOT create grab-bag files (helpers.py, utils.py, misc.py, common.py, "
    "*_part2.py), mechanical re-export shims, or compress code onto single lines "
    "just to bypass the limit."
)


def split_advice(max_lines: int, max_test_lines: int) -> str:
    return (
        f"Source files fail above {max_lines} lines. "
        f"Test files fail above {max_test_lines} lines.\n"
        f"{SPLIT_GUIDANCE}"
    )


SPLIT_ADVICE = split_advice(DEFAULT_MAX_LINES, DEFAULT_MAX_TEST_LINES)


def skips_line_limit(relative: str) -> bool:
    parts = relative.replace("\\", "/").split("/")
    if "fixtures" in parts[:-1]:
        return True
    return Path(parts[-1]).suffix.lower() in SKIP_SUFFIXES


def is_test_file(relative: str) -> bool:
    parts = relative.replace("\\", "/").split("/")
    if "tests" in parts[:-1]:
        return True
    name = parts[-1]
    return name.endswith(".py") and (
        name.startswith("test_") or name.endswith("_test.py")
    )


def line_count(text: str) -> int:
    return len(text.splitlines())


def is_binary(data: bytes) -> bool:
    if b"\0" in data:
        return True
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return True
    return False


def limit_for(relative: str, max_lines: int, max_test_lines: int) -> int:
    if is_test_file(relative):
        return max_test_lines
    return max_lines


def check_file(
    candidate: Path,
    relative: str,
    *,
    max_lines: int,
    max_test_lines: int,
) -> list[str]:
    if not candidate.is_file():
        return [f"{relative}: not a file"]
    data = candidate.read_bytes()
    if is_binary(data):
        return []
    count = line_count(data.decode("utf-8"))
    limit = limit_for(relative, max_lines, max_test_lines)
    if count <= limit:
        return []
    return [f"{relative}: {count} lines (limit {limit})"]


def check_paths(
    paths: Sequence[Path],
    *,
    root: Path,
    max_lines: int = DEFAULT_MAX_LINES,
    max_test_lines: int = DEFAULT_MAX_TEST_LINES,
    excludes: Sequence[str] = (),
) -> list[str]:
    patterns = compile_globs(DEFAULT_EXCLUDES + tuple(excludes))
    findings: list[str] = []
    seen: set[str] = set()
    for path in paths:
        relative = relative_of(path, root)
        if relative in seen:
            continue
        seen.add(relative)
        if matches(relative, patterns) or skips_line_limit(relative):
            continue
        candidate = path if path.is_absolute() else root / path
        findings.extend(
            check_file(
                candidate,
                relative,
                max_lines=max_lines,
                max_test_lines=max_test_lines,
            )
        )
    return findings


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Reject a file whose physical line count exceeds the source limit, "
            "or the higher test-file limit."
        )
    )
    parser.add_argument(
        "paths", nargs="*", help="Files to check. With no paths, succeed."
    )
    parser.add_argument(
        "--max-lines",
        type=int,
        default=DEFAULT_MAX_LINES,
        help=f"Line ceiling for source and general files (default {DEFAULT_MAX_LINES}).",
    )
    parser.add_argument(
        "--max-test-lines",
        type=int,
        default=DEFAULT_MAX_TEST_LINES,
        help=f"Line ceiling for test files (default {DEFAULT_MAX_TEST_LINES}).",
    )
    parser.add_argument(
        "--exclude",
        action="append",
        default=[],
        help="Extra glob skipped in addition to the default skips.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.max_lines < 1:
        parser.error("--max-lines must be a positive integer")
    if args.max_test_lines < 1:
        parser.error("--max-test-lines must be a positive integer")
    root = Path.cwd()
    try:
        findings = check_paths(
            [Path(path) for path in args.paths],
            root=root,
            max_lines=args.max_lines,
            max_test_lines=args.max_test_lines,
            excludes=args.exclude,
        )
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    if not findings:
        return 0
    print("\n".join(findings), file=sys.stderr)
    print(file=sys.stderr)
    print(split_advice(args.max_lines, args.max_test_lines), file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
