# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed

- Removed CLAUDE.md, which only pointed at AGENTS.md, so Claude Code loads the repository rules.

## [1.0.2] - 2026-12-22

### Added

- Add Context7 and DeepWiki documentation badges to the README.

### Fixed

- Detect week-year tokens in date-fns format strings written as template literals with substitutions.

## [1.0.1] - 2026-12-13

### Changed

- Use the Title Case product name in the Action and package listings

## [1.0.0] - 2026-12-13

### Added

- Scanner for date patterns that use the week-based year by mistake, across languages in one pass:
  - WY001: `YYYY` in Java, Kotlin, Scala, Groovy, Swift, Objective-C and logback/log4j/Spring config
  - WY002: `YYYY` in JS/TS files that import date-fns
  - WY003: `GGGG` / `gggg` in JS/TS files that use moment or dayjs
  - WY004: `%G` in strftime-style code (Python, Ruby, Rust, C/C++, PHP, shell, notebooks)
  - WY005: PHP `o` in `date()` / `->format()`
  - WY006: `IYYY` in SQL `to_char`
  - WY007: `YYYY` in Dart `intl` `DateFormat`
- Real ISO week dates (`YYYY-'W'ww-e`, `%G-W%V-%u`) are not flagged
- Multi-line and concatenated strings are joined and checked as one pattern
- Errors for patterns passed to a real formatter, warnings for plain variables and help text; `--strict` fails on warnings too
- `--fix` rewrites errors in place, `--fix-warnings` also rewrites warnings
- `--format text|json|sarif|github`, `--exclude`, `--window YEAR`, `--version`
- `weekyear-check: ignore` comment to silence a line
- GitHub Action (`ysskrishna/weekyear-check@v1`) with `paths` and `strict` inputs
- Zero runtime dependencies
- Python 3.9+

[Unreleased]: https://github.com/ysskrishna/weekyear-check/compare/v1.0.2...HEAD
[1.0.2]: https://github.com/ysskrishna/weekyear-check/compare/v1.0.1...v1.0.2
[1.0.1]: https://github.com/ysskrishna/weekyear-check/releases/tag/v1.0.1
[1.0.0]: https://github.com/ysskrishna/weekyear-check/releases/tag/v1.0.0
