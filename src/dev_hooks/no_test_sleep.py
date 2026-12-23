"""Forbid sleep calls in Python tests."""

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

DEFAULT_EXCLUDES: tuple[str, ...] = (
    "**/migrations/versions/**",
    "**/alembic/versions/**",
    "**/generated/**",
)

_PYTHON = frozenset({".py", ".pyi"})


class _Aliases:
    def __init__(self) -> None:
        self.time_mods = {"time"}
        self.asyncio_mods = {"asyncio"}
        self.time_sleeps: set[str] = set()
        self.asyncio_sleeps: set[str] = set()


def python_findings(source: str, relative: str) -> list[str]:
    try:
        tree = ast.parse(source, filename=relative)
    except SyntaxError as exc:
        line = exc.lineno or 1
        message = exc.msg or "invalid syntax"
        return [f"{relative}:{line}: {message}"]
    aliases = _collect_aliases(tree)
    findings: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            findings.extend(_sleep_finding(node, relative, aliases))
    return findings


def _collect_aliases(tree: ast.AST) -> _Aliases:
    aliases = _Aliases()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            _bind_import(node, aliases)
        elif isinstance(node, ast.ImportFrom):
            _bind_import_from(node, aliases)
    return aliases


def _bind_import(node: ast.Import, aliases: _Aliases) -> None:
    for alias in node.names:
        bound = alias.asname or alias.name.split(".", maxsplit=1)[0]
        if alias.name == "time" or alias.name.startswith("time."):
            aliases.time_mods.add(alias.asname or "time")
        elif alias.name == "asyncio" or alias.name.startswith("asyncio."):
            aliases.asyncio_mods.add(alias.asname or "asyncio")
        elif alias.asname:
            aliases.time_mods.discard(bound)
            aliases.asyncio_mods.discard(bound)


def _bind_import_from(node: ast.ImportFrom, aliases: _Aliases) -> None:
    module = node.module or ""
    for alias in node.names:
        if alias.name != "sleep":
            continue
        bound = alias.asname or "sleep"
        aliases.time_sleeps.discard(bound)
        aliases.asyncio_sleeps.discard(bound)
        if module == "time":
            aliases.time_sleeps.add(bound)
        elif module == "asyncio":
            aliases.asyncio_sleeps.add(bound)


def _sleep_finding(node: ast.Call, relative: str, aliases: _Aliases) -> list[str]:
    kind = _sleep_kind(node.func, aliases)
    if kind is None:
        return []
    if kind == "asyncio" and _zero_delay(node):
        return []
    label = "asyncio.sleep" if kind == "asyncio" else "time.sleep"
    return [f"{relative}:{node.lineno}: {label} is forbidden in tests"]


def _sleep_kind(node: ast.AST, aliases: _Aliases) -> str | None:
    if isinstance(node, ast.Name):
        if node.id in aliases.asyncio_sleeps:
            return "asyncio"
        if node.id in aliases.time_sleeps:
            return "time"
        return None
    chain = _attr_chain(node)
    if chain is None or len(chain) != 2 or chain[1] != "sleep":
        return None
    if chain[0] in aliases.asyncio_mods:
        return "asyncio"
    if chain[0] in aliases.time_mods:
        return "time"
    return None


def _attr_chain(node: ast.AST) -> tuple[str, ...] | None:
    parts: list[str] = []
    current: ast.AST = node
    while isinstance(current, ast.Attribute):
        parts.append(current.attr)
        current = current.value
    if isinstance(current, ast.Name):
        parts.append(current.id)
        return tuple(reversed(parts))
    return None


def _zero_delay(node: ast.Call) -> bool:
    delay: ast.AST | None = None
    if node.args:
        delay = node.args[0]
    else:
        for keyword in node.keywords:
            if keyword.arg == "delay":
                delay = keyword.value
                break
    return isinstance(delay, ast.Constant) and delay.value in (0, 0.0)


def check_source(
    source: str,
    *,
    relative: str,
    excludes: Sequence[str] = (),
) -> list[str]:
    patterns = compile_globs(DEFAULT_EXCLUDES + tuple(excludes))
    if matches(relative, patterns):
        return []
    suffix = Path(relative).suffix.lower()
    if suffix in _PYTHON:
        return python_findings(source, relative)
    return []


def check_path(path: Path, root: Path, excludes: Sequence[str]) -> list[str]:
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
    return check_source(source, relative=relative, excludes=excludes)


def _read(path: Path) -> str:
    with tokenize.open(path) as handle:
        return handle.read()


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Forbid time.sleep and non-zero asyncio.sleep calls in tests."
    )
    parser.add_argument(
        "paths", nargs="*", help="Files to check. With no paths, succeed."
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
    root = Path.cwd()
    try:
        findings: list[str] = []
        for path in args.paths:
            findings.extend(check_path(Path(path), root, args.exclude))
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return report(findings)


if __name__ == "__main__":
    raise SystemExit(main())
