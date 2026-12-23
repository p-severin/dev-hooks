"""Reject likely personal data in tests and fixtures."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from dev_hooks.globs import relative_of
from dev_hooks.pii.decode import decode_fixture
from dev_hooks.pii.detect import DEFAULT_GLOBS, check_text, pesel_ok, selected
from dev_hooks.report import report

if TYPE_CHECKING:
    from collections.abc import Sequence

__all__ = [
    "DEFAULT_GLOBS",
    "check_path",
    "check_text",
    "decode_fixture",
    "main",
    "pesel_ok",
]


def load_allowlist(path: Path) -> list[re.Pattern[str]]:
    patterns: list[re.Pattern[str]] = []
    for line_no, raw in enumerate(
        path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        try:
            patterns.append(re.compile(line))
        except re.error as exc:
            message = f"{path.as_posix()}:{line_no}: invalid regular expression: {exc}"
            raise ValueError(message) from exc
    return patterns


def check_path(
    path: Path,
    root: Path,
    *,
    globs: Sequence[str],
    excludes: Sequence[str],
    allow: Sequence[re.Pattern[str]],
) -> list[str]:
    relative = relative_of(path, root)
    if not selected(relative, globs, excludes):
        return []
    candidate = path if path.is_absolute() else root / path
    if not candidate.is_file():
        return [f"{relative}: not a file"]
    data = candidate.read_bytes()
    try:
        source = decode_fixture(data)
    except ValueError:
        return [f"{relative}: file cannot be decoded"]
    if source is None:
        return []
    return check_text(
        source,
        relative=relative,
        globs=globs,
        excludes=excludes,
        allow=allow,
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Reject emails, phone numbers, PESEL numbers, and personal names "
            "in tests and fixtures."
        )
    )
    parser.add_argument(
        "paths", nargs="*", help="Files to check. With no paths, succeed."
    )
    parser.add_argument(
        "--glob",
        action="append",
        default=[],
        help="Glob to scan. Replaces the default tests and fixtures globs when set.",
    )
    parser.add_argument(
        "--exclude",
        action="append",
        default=[],
        help="Glob to skip after the include globs match.",
    )
    parser.add_argument(
        "--allowlist",
        default=None,
        help="File of regular expressions. A matching value is ignored.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    root = Path.cwd()
    globs = tuple(args.glob) if args.glob else DEFAULT_GLOBS
    try:
        allow = load_allowlist(Path(args.allowlist)) if args.allowlist else []
        findings: list[str] = []
        for path in args.paths:
            findings.extend(
                check_path(
                    Path(path),
                    root,
                    globs=globs,
                    excludes=args.exclude,
                    allow=allow,
                )
            )
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return report(findings)
