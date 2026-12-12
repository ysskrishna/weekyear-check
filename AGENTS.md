# AGENTS.md

## Scope

weekyear-check finds date patterns that use the week-based year by mistake (`YYYY`, `%G`, `GGGG`, `IYYY`, PHP `o`) and print the wrong year around New Year. It ships as a Python CLI on PyPI (`weekyear-check`) and as a GitHub Action (`ysskrishna/weekyear-check@v1`). Runtime code uses the Python standard library only and must keep working on Python 3.9.

## Architecture

- `src/weekyear_check/__init__.py`: the scanner. String tokenizers per language, the `*_week_year()` predicates, `_classify()` (rule and severity), `scan_text()`, `scan_paths()`, `apply_fixes()` and `to_sarif()`.
- `src/weekyear_check/__main__.py`: the CLI (`weekyear-check`), output formats, `--fix`, `--window`.
- `action.yml`: composite action. Runs `python3 -m weekyear_check --format github` with `PYTHONPATH` set to the action's `src`; it installs nothing.
- `tests/`: pytest suite; `tests/fixtures/action/` holds the clean and broken samples for the action self-test.

## Checks

```bash
uv sync --locked --dev
uv run pytest
uv build && uvx twine check --strict dist/*
```

CI (`.github/workflows/test.yml`) runs the tests on Python 3.9 to 3.14 (Linux, plus macOS and Windows on the latest), builds the package, installs the wheel in a fresh venv, and runs the action from the repo on the clean fixture (must pass) and the broken fixture (must fail).

## Releases

1. Bump `version` in `pyproject.toml` and `__version__` in `src/weekyear_check/__init__.py`.
2. Move `[Unreleased]` entries in `CHANGELOG.md` under the new version with the date, and update the compare links.
3. Merge to `main`, then push a `vX.Y.Z` tag. `.github/workflows/publish.yml` builds, publishes to PyPI with trusted publishing (environment `pypi`, no tokens), and creates the GitHub Release from the changelog.
4. Move the `v1` tag to the new release so `ysskrishna/weekyear-check@v1` picks it up.
