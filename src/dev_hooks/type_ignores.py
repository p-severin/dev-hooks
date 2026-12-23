"""Require typed type-ignore comments with a reason."""

from __future__ import annotations

import argparse
import io
import re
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
_FORM = (
    "Use # type: ignore[ty:<rule>] and a reason on the same line, "
    "or delete the comment."
)
_TY_NATIVE = "ty's ignore comment hides diagnostics and skips the reason. " + _FORM
_MARKER = re.compile(r"(?P<kind>type|ty)\s*:\s*ignore\b(?P<body>.*)")


def ignore_comments(text: str) -> list[tuple[str, str | None, str]]:
    found: list[tuple[str, str | None, str]] = []
    marker = text.find("#")
    while marker != -1:
        comment = text[marker + 1 :].lstrip()
        matched = _MARKER.match(comment)
        if matched is not None:
            kind = matched.group("kind")
            body = matched.group("body").lstrip()
            codes_text: str | None = None
            rest = body
            if body.startswith("["):
                end = body.find("]")
                if end == -1:
                    rest = ""
                else:
                    codes_text = body[1:end]
                    rest = body[end + 1 :]
            found.append((kind, codes_text, rest))
        marker = text.find("#", marker + 1)
    return found


def violation(text: str) -> str | None:
    for kind, codes_text, rest in ignore_comments(text):
        if kind == "ty":
            return _TY_NATIVE
        if codes_text is None:
            return f"bare type: ignore hides every ty diagnostic. {_FORM}"
        codes = [code.strip() for code in codes_text.split(",") if code.strip()]
        if not codes:
            return f"type: ignore[] names no rule. {_FORM}"
        foreign = [code for code in codes if not code.startswith("ty:")]
        if foreign:
            listed = ", ".join(foreign)
            return f"ty ignores {listed} because the code has no ty: prefix. {_FORM}"
        if not rest.strip():
            return f"type: ignore[ty:...] needs a reason after the bracket. {_FORM}"
    return None


def python_findings(source: str, relative: str) -> list[str]:
    try:
        tokens = tokenize.generate_tokens(io.StringIO(source).readline)
        findings: list[str] = []
        for token in tokens:
            if token.type != tokenize.COMMENT:
                continue
            message = violation(token.string)
            if message is not None:
                findings.append(f"{relative}:{token.start[0]}: {message}")
        return findings
    except (tokenize.TokenError, IndentationError, SyntaxError) as exc:
        return [f"{relative}: {exc}"]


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
        description=(
            "Require # type: ignore[ty:<rule>] and a reason. "
            "Reject bare type: ignore and ty: ignore."
        )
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
