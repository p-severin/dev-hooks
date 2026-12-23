"""Reject duplicate level-2 headings in Markdown."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from dev_hooks.globs import relative_of
from dev_hooks.report import report

_MARKDOWN = frozenset({".md"})
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")


def duplicate_headings(text: str) -> list[tuple[int, str]]:
    seen: dict[str, int] = {}
    duplicates: list[tuple[int, str]] = []
    fence: str | None = None
    for line_no, line in enumerate(text.splitlines(), start=1):
        opened = _fence_marker(line)
        if fence is None:
            if opened is not None:
                fence = opened
                continue
        elif opened is not None and _closes(fence, opened, line):
            fence = None
            continue
        if fence is not None:
            continue
        if not line.startswith("## "):
            continue
        title = line[3:].strip()
        seen[title] = seen.get(title, 0) + 1
        if seen[title] == 2:
            duplicates.append((line_no, title))
    return duplicates


def _fence_marker(line: str) -> str | None:
    matched = _FENCE.match(line)
    if matched is None:
        return None
    return matched.group(1)


def _closes(opened: str, marker: str, line: str) -> bool:
    if marker[0] != opened[0] or len(marker) < len(opened):
        return False
    rest = line.lstrip()[len(marker) :]
    return rest.strip() == ""


def markdown_findings(source: str, relative: str) -> list[str]:
    return [
        f"{relative}:{line_no}: heading appears twice: {title}. Keep one section."
        for line_no, title in duplicate_headings(source)
    ]


def check_source(source: str, *, relative: str) -> list[str]:
    suffix = Path(relative).suffix.lower()
    if suffix in _MARKDOWN:
        return markdown_findings(source, relative)
    return []


def check_path(path: Path, root: Path) -> list[str]:
    relative = relative_of(path, root)
    candidate = path if path.is_absolute() else root / path
    suffix = Path(relative).suffix.lower()
    if suffix not in _MARKDOWN:
        return []
    if not candidate.is_file():
        return [f"{relative}: not a file"]
    try:
        source = candidate.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        return [f"{relative}: {exc}"]
    return check_source(source, relative=relative)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Reject duplicate level-2 headings in Markdown."
    )
    parser.add_argument(
        "paths", nargs="*", help="Files to check. With no paths, succeed."
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    root = Path.cwd()
    try:
        findings: list[str] = []
        for path in args.paths:
            findings.extend(check_path(Path(path), root))
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return report(findings)


if __name__ == "__main__":
    raise SystemExit(main())
