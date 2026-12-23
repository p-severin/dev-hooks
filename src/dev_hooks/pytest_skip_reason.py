"""Require a non-empty reason on pytest skip and xfail."""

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
_MARKERS = frozenset({"skip", "skipif", "xfail"})
_RUNTIME = frozenset({"skip", "xfail"})


class _Aliases:
    def __init__(self) -> None:
        self.pytest_mods = {"pytest"}
        self.mark_mods: set[str] = set()
        self.marker_funcs: dict[str, str] = {}
        self.runtime_funcs: dict[str, str] = {}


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
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            for decorator in node.decorator_list:
                findings.extend(_decorator_finding(decorator, relative, aliases))
        if isinstance(node, ast.Call):
            findings.extend(_runtime_finding(node, relative, aliases))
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
        bound = alias.asname or alias.name
        if alias.name == "pytest":
            aliases.pytest_mods.add(bound)
        elif alias.name == "pytest.mark":
            aliases.mark_mods.add(bound)


def _bind_import_from(node: ast.ImportFrom, aliases: _Aliases) -> None:
    module = node.module or ""
    for alias in node.names:
        bound = alias.asname or alias.name
        if module == "pytest" and alias.name == "mark":
            aliases.mark_mods.add(bound)
        elif module == "pytest" and alias.name in _RUNTIME:
            aliases.runtime_funcs[bound] = alias.name
        elif module == "pytest.mark" and alias.name in _MARKERS:
            aliases.marker_funcs[bound] = alias.name


def _decorator_finding(
    decorator: ast.expr, relative: str, aliases: _Aliases
) -> list[str]:
    target = decorator.func if isinstance(decorator, ast.Call) else decorator
    kind = _marker_kind(target, aliases)
    if kind is None:
        return []
    if isinstance(decorator, ast.Call) and _keyword_reason(decorator):
        return []
    line = decorator.lineno
    return [f"{relative}:{line}: pytest.mark.{kind} needs a non-empty reason="]


def _runtime_finding(node: ast.Call, relative: str, aliases: _Aliases) -> list[str]:
    kind = _runtime_kind(node.func, aliases)
    if kind is None or _runtime_reason(node):
        return []
    return [f"{relative}:{node.lineno}: pytest.{kind} needs a non-empty reason"]


def _marker_kind(node: ast.AST, aliases: _Aliases) -> str | None:
    if isinstance(node, ast.Name):
        return aliases.marker_funcs.get(node.id)
    chain = _attr_chain(node)
    if chain is None or len(chain) < 2 or chain[-1] not in _MARKERS:
        return None
    if len(chain) == 2 and chain[0] in aliases.mark_mods:
        return chain[-1]
    if len(chain) == 3 and chain[0] in aliases.pytest_mods and chain[1] == "mark":
        return chain[-1]
    return None


def _runtime_kind(node: ast.AST, aliases: _Aliases) -> str | None:
    if isinstance(node, ast.Name):
        return aliases.runtime_funcs.get(node.id)
    chain = _attr_chain(node)
    if (
        chain is not None
        and len(chain) == 2
        and chain[0] in aliases.pytest_mods
        and chain[1] in _RUNTIME
    ):
        return chain[1]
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


def _keyword_reason(node: ast.Call) -> bool:
    for keyword in node.keywords:
        if keyword.arg == "reason":
            return _nonempty_string(keyword.value)
    return False


def _runtime_reason(node: ast.Call) -> bool:
    if _keyword_reason(node):
        return True
    return bool(node.args) and _nonempty_string(node.args[0])


def _nonempty_string(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and bool(node.value.strip())
    )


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
        description="Require a non-empty reason on pytest skip and xfail."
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
