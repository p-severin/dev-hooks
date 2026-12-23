from pathlib import Path

from dev_hooks.agents_headings import check_source, duplicate_headings, main


def test_unique_level_two_headings_pass() -> None:
    source = "# Title\n\n## Setup\n\n## Usage\n"
    assert check_source(source, relative="AGENTS.md") == []


def test_duplicate_level_two_heading_is_rejected() -> None:
    source = "## Setup\n\ntext\n\n## Setup\n"
    messages = check_source(source, relative="AGENTS.md")
    assert messages == ["AGENTS.md:5: heading appears twice: Setup. Keep one section."]


def test_third_copy_is_not_reported_again() -> None:
    source = "## Setup\n## Setup\n## Setup\n"
    assert len(duplicate_headings(source)) == 1


def test_level_three_headings_are_not_level_two() -> None:
    source = "### Setup\n### Setup\n"
    assert check_source(source, relative="AGENTS.md") == []


def test_heading_inside_backtick_fence_is_ignored() -> None:
    source = """\
## Setup

```
## Setup
```

## Usage
"""
    assert check_source(source, relative="AGENTS.md") == []


def test_heading_inside_tilde_fence_is_ignored() -> None:
    source = """\
## Setup

~~~
## Setup
~~~
"""
    assert check_source(source, relative="AGENTS.md") == []


def test_duplicate_outside_the_fence_still_fails() -> None:
    source = """\
## Setup

```
## Other
```

## Setup
"""
    messages = check_source(source, relative="docs/AGENTS.md")
    assert messages == [
        "docs/AGENTS.md:7: heading appears twice: Setup. Keep one section."
    ]


def test_python_file_is_not_scanned() -> None:
    assert check_source("## Setup\n## Setup\n", relative="mod.py") == []


def test_agents_headings_hook_defaults_to_agents_md() -> None:
    text = (
        Path(__file__)
        .resolve()
        .parents[1]
        .joinpath(".pre-commit-hooks.yaml")
        .read_text(encoding="utf-8")
    )
    block = text.split("id: agents-headings", maxsplit=1)[1].split("id:", maxsplit=1)[0]
    assert r"files: (^|/)AGENTS\.md$" in block
    assert "entry: agents-headings" in block


def test_cli_rejects_duplicate_headings(tmp_path: Path) -> None:
    target = tmp_path / "AGENTS.md"
    target.write_text("## Setup\n## Setup\n", encoding="utf-8")
    assert main([str(target)]) == 1


def test_cli_accepts_unique_headings(tmp_path: Path) -> None:
    target = tmp_path / "notes.md"
    target.write_text("## Setup\n## Usage\n", encoding="utf-8")
    assert main([str(target)]) == 0


def test_cli_with_no_paths_succeeds() -> None:
    assert main([]) == 0
