# Add the shared hooks

Use this repo when a Python project should run the same pre-commit checks as the others. You add one `repo` entry and pin `rev`. Pass `args` only for the limits, globs, and allow lists that belong to that repo. Leave hooks that are specific to one service in that repo.

Keep the consumer config in `.pre-commit-config.yaml`. Both `prek` and `pre-commit` read that file. This repo runs the hooks with `prek`.

## Add the config

Replace `pin-this-to-a-commit` with the full commit SHA or tag you want to run.

```yaml
repos:
  - repo: https://github.com/p-severin/dev-hooks
    rev: pin-this-to-a-commit
    hooks:
      - id: file-line-limit
      - id: comment-ban
      - id: pii-fixtures
      - id: forbid-env-files
      - id: type-ignore-codes
      - id: agents-headings
      - id: function-line-limit
      - id: pytest-skip-reason
      - id: no-test-sleep

  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.17.4
    hooks:
      - id: ruff
        args: [--fix, --exit-non-zero-on-fix]
      - id: ruff-format

  - repo: https://github.com/astral-sh/uv-pre-commit
    rev: 0.13.7
    hooks:
      - id: uv-lock

  - repo: https://github.com/gitleaks/gitleaks
    rev: v8.9.0
    hooks:
      - id: gitleaks

  - repo: https://github.com/pre-commit/pre-commit-hooks
    rev: v6.0.0
    hooks:
      - id: detect-private-key
      - id: debug-statements
      - id: check-merge-conflict
      - id: check-case-conflict
      - id: check-added-large-files
        args: ["--maxkb=1024"]
        exclude: '(^|/)fixtures/.*\.(html|htm)$'
      - id: trailing-whitespace
        exclude: '(^|/)fixtures/.*\.(html|htm)$'
      - id: end-of-file-fixer
        exclude: '(^|/)fixtures/.*\.(html|htm)$'
      - id: mixed-line-ending
        args: ["--fix=lf"]
      - id: check-yaml
      - id: check-json
      - id: check-toml
      - id: check-ast
```

In CI, run:

```bash
prek run --all-files
```

A consumer that still uses `pre-commit` can run `pre-commit run --all-files` against the same config.

The gitleaks hook from that repo runs `gitleaks protect --staged`. A commit scans staged changes. On a clean checkout, `prek run --all-files` and `pre-commit run --all-files` do not scan older git history. `detect-private-key` still checks the files the runner passes.

`check-added-large-files` allows files up to 1024 KB and skips HTML fixtures. `end-of-file-fixer` and `trailing-whitespace` skip those fixtures too, because captured pages often have trailing spaces.

## Extend the Ruff config

Copy `ruff.shared.toml` into the consumer repo. Ruff `extend` reads a file path. It does not fetch this git repo.

```toml
[tool.ruff]
extend = "ruff.shared.toml"
```

The shared file adds three rules on top of the rules you already select.

`C901` fails a function whose cyclomatic complexity is above 15. `E722` fails a bare `except`. `BLE001` fails `except Exception`.

An existing violation stays out of the build when you name the file and the code. Do not ignore a code for the whole repo.

```toml
[tool.ruff.lint.per-file-ignores]
"src/legacy_parser.py" = ["C901"]
"src/old_client.py" = ["E722", "BLE001"]
```

## file-line-limit

This is the default file-size guardrail. The count is the number of physical lines: `len(text.splitlines())`.

A checked file fails when the count is over `--max-lines`. The default is `500`. A test file fails when the count is over `--max-test-lines`. The default is `600`. A test file is a path under a `tests/` directory, or a Python file named `test_*.py` or `*_test.py`.

The hook skips binary files, lockfiles, paths under `generated`, migration revisions in `migrations/versions` and `alembic/versions`, and `*_pb2.py` modules.

The hook also skips a path when any directory segment is `fixtures`. The filename itself does not count, so `src/fixtures.py` is still checked.

The hook also skips a file whose suffix, compared without regard to case, is one of `.md`, `.markdown`, `.rst`, `.txt`, `.json`, `.jsonl`, `.html`, `.htm`, `.xml`, `.svg`, `.css`, `.scss`, `.toml`, `.yaml`, `.yml`, `.csv`, `.tsv`, `.ini`, `.cfg`, or `.conf`.

`--exclude` adds a glob.

A failing run prints `<path>: <N> lines (limit <M>)` for each file, then one split instruction. Split by domain responsibility. When a module grows past the limit, turn it into a package and keep the public API. Do not hide the extra lines in `helpers.py`, `utils.py`, `misc.py`, `common.py`, or `*_part2.py`.

`file-token-limit` stays in this repo so an older pin can keep using it. New configs should run `file-line-limit`.

## file-token-limit

The count is `ceil(bytes / 4)`. The default limit is 5000.

A path missing from the baseline fails when the count is over the limit. A path present in the baseline fails when the count is over the recorded number. The file may shrink. It may not grow. A recorded count under 5000 is still that file's ceiling.

The hook reads staged renames with `git diff --cached --find-renames=20%`. A rename keeps the old path's baseline. A rewrite that git does not report as a rename counts as a new file, and that path has no recorded baseline.

The runner (`prek` or `pre-commit`) passes staged paths on commit. `prek run --all-files` and `pre-commit run --all-files` pass every tracked file. The hook checks the paths it receives.

`--limit` sets the ceiling for a path that is not in the baseline. The default is `5000`.

`--baseline` is a JSON object of repo-relative path to token count. The default path is `.file-token-baseline.json`. The file must exist when the hook has a path to check. An empty object is valid.

`--exclude` adds a glob. The hook already skips lockfiles, paths under `generated`, migration revisions in `migrations/versions` and `alembic/versions`, and `*_pb2.py` modules.

The error tells you how to split the file. For Markdown it tells you to link sub-documents.

```json
{
  "src/app.py": 6200
}
```

## comment-ban

The hook rejects comments in Python. Docstrings stay, because they are strings.

`--no-docstrings` also rejects docstrings, and any other string that stands alone as a statement:

```yaml
      - id: comment-ban
        args: [--no-docstrings]
```

Some libraries read docstrings at run time, for example to describe a CLI command, an API endpoint, or an agent tool. Pass that text as an argument instead, or skip the file with `--exclude`.

A comment stays when its text starts with `noqa`, `type: ignore`, `pyright:`, `pragma:`, `fmt:`, `ruff:`, `isort:`, or `pylint:`. A shebang on line 1 stays. A coding cookie stays only when all three are true. The comment is the whole line. The line is line 1 or line 2. The line matches PEP 263, which is `coding` followed by `:` or `=` and an encoding name. An inline note such as `x = 1  # coding: utf-8 note` fails.

Checked suffixes are `.py` and `.pyi`. JavaScript and TypeScript are not checked.

`--exclude` adds a glob. The hook already skips migration revisions and paths under `generated`.

## type-ignore-codes

The hook reads `# type: ignore` and `# ty: ignore` comments in `.py` and `.pyi` files.

A comment stays when it uses `# type: ignore[ty:<rule>]` and a reason on the same line. Several codes may share one pair of brackets when each code starts with `ty:`. Example: `import ujson  # type: ignore[ty:unresolved-import] optional C extension`.

The hook rejects `# ty: ignore`, a bare `# type: ignore`, empty `# type: ignore[]`, a code without the `ty:` prefix, and a typed ignore with no reason after `]`.

`--exclude` adds a glob. The hook already skips migration revisions and paths under `generated`.

## agents-headings

The hook rejects a level-2 heading (`## Title`) that appears twice in a Markdown file. The runner (`prek` or `pre-commit`) passes `AGENTS.md` by default. The CLI checks any path you pass.

A `##` line inside a fenced code block is ignored, including fences that use backticks or tildes.

## function-line-limit

The hook parses `.py` and `.pyi` files and counts nonblank lines in every `def` and `async def`, from the `def` line through the last line of the function.

A function fails when that count is over `--limit`. The default limit is `120`. Blank lines do not count. Nested functions are counted on their own span and also sit inside the outer span.

`--exclude` adds a glob. The hook already skips migration revisions and paths under `generated`.

## pytest-skip-reason

The hook parses `.py` and `.pyi` files. The runner (`prek` or `pre-commit`) passes paths under `test/` or `tests/`.

A skip or xfail stays when it names a non-empty reason. For `@pytest.mark.skip`, `@pytest.mark.skipif`, and `@pytest.mark.xfail`, that reason must be the `reason=` keyword. For `pytest.skip(...)` and `pytest.xfail(...)`, a non-empty first positional string or a non-empty `reason=` keyword is enough. Example: `pytest.skip("optional extra missing")`.

The hook rejects a bare marker, an empty call, a blank reason, and a runtime call with no reason.

`--exclude` adds a glob. The hook already skips migration revisions and paths under `generated`.

## no-test-sleep

The hook parses `.py` and `.pyi` files. The runner (`prek` or `pre-commit`) passes paths under `test/` or `tests/`.

The hook rejects `time.sleep(...)`, `asyncio.sleep(...)`, and a bare `sleep(...)` imported from `time` or `asyncio`. `asyncio.sleep(0)` and `asyncio.sleep(0.0)` stay allowed, including `delay=0`.

`--exclude` adds a glob. The hook already skips migration revisions and paths under `generated`.

## pii-fixtures

The default globs are `tests/**`, `**/tests/**`, and `**/fixtures/**`.

The hook reports four kinds of hit.

An email is reported unless the domain is `example.com`, `example.org`, `example.net`, `example.edu`, `localhost`, `invalid`, or `test`, or the domain ends in `.example`, `.invalid`, `.test`, or `.localhost`.

A PESEL is an 11-digit number with a real date and a valid checksum.

A phone is a `+` number, a `00` international number, or a number on a line that contains `phone`, `telefon`, `tel`, or `mobile`. A number whose last nine digits are all the same is ignored.

A name is a listed first name followed by a capitalized surname. A value on `name`, `first_name`, `last_name`, `full_name`, `imię`, `imie`, or `nazwisko` is also a name when it starts with a listed first name. `Jane Doe` is ignored. A single capitalized word in ordinary prose is ignored.

A line that contains the token `pii-ok` is ignored. `--allowlist` points at a text file with one regular expression per line. A blank line is ignored. A line that starts with `#` is ignored. A finding whose text matches a line is ignored.

`--glob`, when set, replaces the default globs. Repeat it for more than one glob. `--exclude` skips a glob after the include list matches.

Street addresses are not detected. A street line matches too much ordinary text.

## forbid-env-files

The hook rejects `run.env`, `.env`, any `.env.*` file, and `.claude/settings.local.json`. It also rejects a path whose directory is named `.env`, `run.env`, or `secrets`. Matching ignores case. `.env.example` and `.env.sample` stay allowed.

`--allow` adds an allow glob. `--deny` adds a deny glob. An allow match wins over a deny match.

## What you still keep in the consumer repo

Keep exclude globs that are specific to one repo, and keep local hooks that are not these ten.

If a pin still runs `file-token-limit`, keep `.file-token-baseline.json` in the repo. That hook reads the file and does not write it. Keep any CI that publishes a lower baseline, reads a pull request label, or classifies `github.event.before`. Those steps know the repo's branches and labels. This repo does not ship them. Keep a same-commit guard if you still want to stop a baseline count from rising in the commit that grows the file. That hook treats the baseline it reads as the ceiling. It does not compare that file with `HEAD`.
