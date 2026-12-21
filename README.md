# Weekyear Check

[![Tests](https://github.com/ysskrishna/weekyear-check/actions/workflows/test.yml/badge.svg)](https://github.com/ysskrishna/weekyear-check/actions/workflows/test.yml)
[![GitHub Release](https://img.shields.io/github/v/release/ysskrishna/weekyear-check)](https://github.com/ysskrishna/weekyear-check/releases)
[![GitHub Marketplace](https://img.shields.io/badge/Marketplace-Weekyear%20Check-blue?logo=github)](https://github.com/marketplace/actions/weekyear-check)
[![PyPI](https://img.shields.io/pypi/v/weekyear-check)](https://pypi.org/project/weekyear-check/)
[![PyPI Downloads](https://static.pepy.tech/personalized-badge/weekyear-check?period=total&units=INTERNATIONAL_SYSTEM&left_color=GREY&right_color=BLUE&left_text=downloads)](https://pepy.tech/projects/weekyear-check)
[![Context7](https://img.shields.io/badge/Context7-docs-18181B)](https://context7.com/ysskrishna/weekyear-check)
[![Ask DeepWiki](https://img.shields.io/badge/DeepWiki-ask-18181B)](https://deepwiki.com/ysskrishna/weekyear-check)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](https://github.com/ysskrishna/weekyear-check/blob/main/LICENSE)
[![Author site](https://img.shields.io/badge/author-ysskrishna.space-informational)](https://ysskrishna.space)

Find date patterns that use the **week-based year** by mistake and will print the wrong year around New Year.

On **Friday 1 January 2027**, a pattern like `YYYY-MM-dd` prints `2026-01-01` under ISO week rules (en-GB, de-DE and most of Europe) for three days. Under US week rules it breaks earlier: **Sunday 27 to Thursday 31 December 2026** print `2027`. No exception, no failing test, just invoices, filenames, log folders and cache keys stamped with the wrong year.

```
$ pipx run weekyear-check --window 2027
Dates where the week-based year differs from the calendar year around 1 Jan 2027:
  2026-12-27 Sun  yyyy=2026  YYYY(ISO, en-GB/de)=2026  YYYY(US)=2027
  ...
  2027-01-01 Fri  yyyy=2027  YYYY(ISO, en-GB/de)=2026  YYYY(US)=2027
  2027-01-03 Sun  yyyy=2027  YYYY(ISO, en-GB/de)=2026  YYYY(US)=2027
```

## Features

- **One pass, many languages**: Java, Kotlin, Scala, Groovy, Swift, Objective-C, logback/log4j/Spring config, JS/TS (date-fns, moment, dayjs), Python, Ruby, Rust, C/C++, PHP, shell, notebooks, SQL and Dart
- **No false alarms on real week dates**: a pattern is flagged only when it mixes the week-year with a month or day and has no week-of-year token, so `YYYY-'W'ww-e` and `%G-W%V-%u` pass
- **Errors vs warnings**: strings passed to a real date formatter are errors; plain variables and help text are warnings
- **Safe `--fix`**: rewrites errors in place (`YYYY` to `yyyy`, `%G` to `%Y`, ...) and leaves warnings alone unless you ask
- **CI ready**: GitHub Action, inline PR annotations and SARIF for code scanning
- **Zero dependencies**: only the Python standard library, Python 3.9+

### Rules

| Rule | Where | Trap | Safe |
| --- | --- | --- | --- |
| WY001 | Java, Kotlin, Scala, Groovy, Swift, Objective-C, logback/log4j/Spring config (XML, YAML, properties) | `YYYY` | `yyyy` |
| WY002 | JS/TS files that import date-fns | `YYYY` | `yyyy` |
| WY003 | JS/TS files that use moment or dayjs | `GGGG` / `gggg` | `YYYY` |
| WY004 | Python, Ruby, Rust, C/C++, PHP, shell, notebooks (strftime) | `%G` | `%Y` |
| WY005 | PHP `date()` / `->format()` | `o` | `Y` |
| WY006 | SQL (Postgres/Oracle `to_char`) | `IYYY` | `YYYY` |
| WY007 | Dart (`intl` `DateFormat`) | `YYYY` | `yyyy` |

### What it understands

- **Multi-line strings.** Java text blocks and Kotlin/Swift/Python/Dart triple-quoted strings, multi-line JS/TS template literals, and patterns split over several literals (Python implicit concatenation `"%G-" "%m-%d"`, backslash continuations, `"a" + "b"`) are joined and checked as one pattern. Reported line numbers point at the pattern itself.
- **date-fns next to dayjs/moment.** `YYYY` is the *calendar* year in dayjs and moment (only `GGGG` is the week-year there) but the *week-year* in date-fns. In a file that imports both, `dayjs().format('YYYY-MM-DD')` / `moment().format(...)` is left alone and `format(date, 'YYYY-MM-dd')` (date-fns) is flagged. A `YYYY` string in such a file that is not passed to either library directly is reported as a warning.
- **Plain variables are warnings, not errors.** `val pattern = "YYYY-MM-dd"` (Kotlin), `String pattern = "..."` (Java), `let x = "..."` and similar assignments are warnings. Errors are reserved for strings passed to a real date formatter (`ofPattern(...)`, `SimpleDateFormat(...)`, `formatter.dateFormat = ...`, `DateFormat(...)`, `strftime(...)`, `format(...)`, `%d{...}`).
- **Dart.** `.dart` files are scanned for `DateFormat('YYYY-MM-dd')` (rule WY007). Dart's `intl` has no week-year field, so it does not print the ISO/US week-year: `YYYY` is not a pattern letter there and is printed as the literal text "YYYY" (for example `YYYY-12-13`). Either way it is wrong, and `yyyy` is the fix.

## Installation

```bash
pip install weekyear-check
```

Or run it without installing:

```bash
pipx run weekyear-check
```

## Usage

```bash
weekyear-check                     # scan the current folder
weekyear-check src/ config/        # scan some folders
weekyear-check --fix               # rewrite flagged ERRORS in place (YYYY->yyyy, %G->%Y, ...)
weekyear-check --fix-warnings      # also rewrite warnings (review the diff first)
weekyear-check --format sarif > weekyear.sarif   # GitHub code scanning
weekyear-check --format github     # inline PR annotations
weekyear-check --window 2027       # show the days where the week-year differs
```

```
$ weekyear-check src/
src/Invoice.java:4:72: error WY001-ldml-YYYY: "YYYY-MM-dd"  -> yyyy-MM-dd
    YYYY is the week-based year: Dec 27-31 or Jan 1-3 can print the wrong year. Use yyyy.
weekyear-check: 1 error(s), 0 warning(s)
```

Exit code is 1 when there is an **error** (a pattern passed to a known formatter such as `ofPattern`, `SimpleDateFormat`, `dateFormat =`, `strftime`, `format(`, `%d{...}`). Patterns elsewhere are **warnings** (often help text like "Enter date as YYYY-MM-DD"); add `--strict` to fail on those too. Silence a line with a `weekyear-check: ignore` comment on it or on the line above.

### `--fix` is conservative

`--fix` rewrites **only errors**: high-confidence patterns passed to a real date formatter. It never touches warnings, because a warning is often help text, documentation, a placeholder such as `date="YYYY-MM-DD"`, or a string that is not a format at all, and rewriting those would corrupt them. It prints how many warnings it left alone. To rewrite warnings as well, opt in explicitly with `--fix-warnings` (which implies `--fix`) and review the diff. Fixes are exact character substitutions at the reported position, work across multi-line and concatenated strings, and keep CRLF line endings. Notebooks (`.ipynb`) are scanned but never rewritten.

### GitHub Action

Also listed on the [GitHub Marketplace](https://github.com/marketplace/actions/weekyear-check).

```yaml
jobs:
  weekyear:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - uses: ysskrishna/weekyear-check@v1
        # with:
        #   paths: "src config"
        #   strict: "false"
```

Findings show up as annotations on the pull request, and the step fails on any error.

| Input | Default | Description |
|-------|---------|-------------|
| `paths` | `.` | Space-separated files or folders to scan |
| `strict` | `false` | Also fail on warnings (patterns outside a known formatter call) |

The action runs with the runner's `python3` (3.9 or newer) and installs nothing.

### Why not existing linters?

They cover one language each: Error Prone [MisusedWeekYear](https://errorprone.info/bugpattern/MisusedWeekYear) and CodeQL's suspicious date format query for Java, clang-tidy [objc-nsdate-formatter](https://clang.llvm.org/extra/clang-tidy/checks/objc/nsdate-formatter.html) for Objective-C, and date-fns throws at runtime. Nothing scans Swift, Kotlin, logback configs, Python `%G`, PHP `o` and SQL together, without a build, in one command.

Real-world example: Apache Kafka fixed `YYYY` in its Java client date handling in [KAFKA-18400](https://github.com/apache/kafka/pull/18404) (January 2025).

## Development

```bash
git clone https://github.com/ysskrishna/weekyear-check.git
cd weekyear-check
uv sync --locked --dev
uv run pytest
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for how to change a rule.

## Project links

- [PyPI package](https://pypi.org/project/weekyear-check/)
- [Source code](https://github.com/ysskrishna/weekyear-check)
- [Issue tracker](https://github.com/ysskrishna/weekyear-check/issues)
- [Changelog](CHANGELOG.md)

## Built and maintained by

Weekyear Check is built and maintained by:

| | Name | GitHub | Role |
|---|------|--------|------|
| <img src="https://github.com/ysskrishna.png?size=120" width="60" height="60" alt="Y. Siva Sai Krishna"> | **Y. Siva Sai Krishna** | [@ysskrishna](https://github.com/ysskrishna) | Creator |

## Changelog

See [CHANGELOG](CHANGELOG.md) for release history.

## Support

If you find this tool helpful:

- ⭐ Star the repository
- 🐛 [Report issues](https://github.com/ysskrishna/weekyear-check/issues)
- 🔀 Submit pull requests
- 💝 [Sponsor on GitHub](https://github.com/sponsors/ysskrishna)

## License

MIT © [Y. Siva Sai Krishna](https://github.com/ysskrishna) - see [LICENSE](LICENSE) for details.

---

<p align="left">
  <a href="https://github.com/ysskrishna">Author's GitHub</a> •
  <a href="https://linkedin.com/in/ysskrishna">Author's LinkedIn</a> •
  <a href="https://ysskrishna.space">Author's site</a> •
  <a href="https://pypi.org/project/weekyear-check/">Package on PyPI</a> •
  <a href="https://github.com/ysskrishna/weekyear-check/issues">Report Issues</a>
</p>
