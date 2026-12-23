"""Reject Python functions over a nonblank line limit."""

from __future__ import annotations

import argparse
import ast
import sys
import tokenize
from pathlib import Path
from typing import TYPE_CHECKING

from dev_hooks.globs import compile_globs, matches, relative_of
from dev_hooks.report import report

if TYPE_CHECKING:
    from collections.abc import Sequence

DEFAULT_LIMIT = 120
DEFAULT_EXCLUDES: tuple[str, ...] = (
    "**/migrations/versions/**",
    "**/alembic/versions/**",
    "**/generated/**",
)

_PYTHON = frozenset({".py", ".pyi"})


def nonblank_count(lines: Sequence[bool], start: int, end: int) -> int:
    return sum(lines[start - 1 : end])


def python_findings(source: str, relative: str, limit: int) -> list[str]:
    try:
        tree = ast.parse(source, filename=relative)
    except SyntaxError as exc:
        line = exc.lineno or 1
        message = exc.msg or "invalid syntax"
        return [f"{relative}:{line}: {message}"]
    flags = [bool(line.strip()) for line in source.splitlines()]
    findings: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        end = node.end_lineno or node.lineno
        count = nonblank_count(flags, node.lineno, end)
        if count > limit:
            findings.append(
                f"{relative}:{node.lineno}: {node.name} has {count} "
                f"nonblank lines (limit {limit})"
            )
    return findings


def check_source(
    source: str,
    *,
    relative: str,
    limit: int = DEFAULT_LIMIT,
    excludes: Sequence[str] = (),
) -> list[str]:
    patterns = compile_globs(DEFAULT_EXCLUDES + tuple(excludes))
    if matches(relative, patterns):
        return []
    suffix = Path(relative).suffix.lower()
    if suffix in _PYTHON:
        return python_findings(source, relative, limit)
    return []


def check_path(
    path: Path, root: Path, excludes: Sequence[str], limit: int
) -> list[str]:
    relative = relative_of(path, root)
    candidate = path if path.is_absolute() else root / path
    suffix = Path(relative).suffix.lower()
    if suffix not in _PYTHON:
        return []
    if not candidate.is_file():
        return [f"{relative}: not a file"]
    try:
        source = _read(candidate)
    except (OSError, SyntaxError, UnicodeError) as exc:
        return [f"{relative}: {exc}"]
    return check_source(source, relative=relative, limit=limit, excludes=excludes)


def _read(path: Path) -> str:
    with tokenize.open(path) as handle:
        return handle.read()


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Reject Python functions whose nonblank line count exceeds the limit."
    )
    parser.add_argument(
        "paths", nargs="*", help="Files to check. With no paths, succeed."
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=DEFAULT_LIMIT,
        help=f"Maximum nonblank lines in a function (default {DEFAULT_LIMIT}).",
    )
    parser.add_argument(
        "--exclude",
        action="append",
        default=[],
        help="Extra glob skipped in addition to migrations and generated files.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.limit < 1:
        parser.error("--limit must be a positive integer")
    root = Path.cwd()
    try:
        findings: list[str] = []
        for path in args.paths:
            findings.extend(check_path(Path(path), root, args.exclude, args.limit))
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return report(findings)


if __name__ == "__main__":
    raise SystemExit(main())
