# weekyear-check

Find date patterns that use the **week-based year** by mistake and will print the wrong year around New Year.

On **Friday 1 January 2027**, a pattern like `YYYY-MM-dd` prints `2026-01-01` under ISO week rules (en-GB, de-DE and most of Europe) for three days. Under US week rules it breaks earlier: **Sunday 27 to Thursday 31 December 2026** print `2027`. No exception, no failing test, just invoices, filenames, log folders and cache keys stamped with the wrong year.

```
$ pipx run weekyear-check --window 2027
  2026-12-27 Sun  yyyy=2026  YYYY(ISO, en-GB/de)=2026  YYYY(US)=2027
  ...
  2027-01-01 Fri  yyyy=2027  YYYY(ISO, en-GB/de)=2026  YYYY(US)=2027
  2027-01-03 Sun  yyyy=2027  YYYY(ISO, en-GB/de)=2026  YYYY(US)=2027
```

`weekyear-check` scans a repo in one pass, across languages, with zero dependencies:

| Rule | Where | Trap | Safe |
| --- | --- | --- | --- |
| WY001 | Java, Kotlin, Scala, Groovy, Swift, Objective-C, logback/log4j/Spring config (XML, YAML, properties) | `YYYY` | `yyyy` |
| WY002 | JS/TS files that import date-fns | `YYYY` | `yyyy` |
| WY003 | JS/TS files that use moment or dayjs | `GGGG` / `gggg` | `YYYY` |
| WY004 | Python, Ruby, Rust, C/C++, PHP, shell, notebooks (strftime) | `%G` | `%Y` |
| WY005 | PHP `date()` / `->format()` | `o` | `Y` |
| WY006 | SQL (Postgres/Oracle `to_char`) | `IYYY` | `YYYY` |
| WY007 | Dart (`intl` `DateFormat`) | `YYYY` | `yyyy` |

A pattern is flagged only when it mixes the week-year with a month or day and has no week-of-year token, so real ISO week dates such as `YYYY-'W'ww-e` or `%G-W%V-%u` pass.

### What it understands

- **Multi-line strings.** Java text blocks and Kotlin/Swift/Python/Dart triple-quoted strings, multi-line JS/TS template literals, and patterns split over several literals (Python implicit concatenation `"%G-" "%m-%d"`, backslash continuations, `"a" + "b"`) are joined and checked as one pattern. Reported line numbers point at the pattern itself.
- **date-fns next to dayjs/moment.** `YYYY` is the *calendar* year in dayjs and moment (only `GGGG` is the week-year there) but the *week-year* in date-fns. In a file that imports both, `dayjs().format('YYYY-MM-DD')` / `moment().format(...)` is left alone and `format(date, 'YYYY-MM-dd')` (date-fns) is flagged. A `YYYY` string in such a file that is not passed to either library directly is reported as a warning.
- **Plain variables are warnings, not errors.** `val pattern = "YYYY-MM-dd"` (Kotlin), `String pattern = "..."` (Java), `let x = "..."` and similar assignments are warnings. Errors are reserved for strings passed to a real date formatter (`ofPattern(...)`, `SimpleDateFormat(...)`, `formatter.dateFormat = ...`, `DateFormat(...)`, `strftime(...)`, `format(...)`, `%d{...}`).
- **Dart.** `.dart` files are scanned for `DateFormat('YYYY-MM-dd')` (rule WY007). Dart's `intl` has no week-year field, so it does not print the ISO/US week-year: `YYYY` is not a pattern letter there and is printed as the literal text "YYYY" (for example `YYYY-12-13`). Either way it is wrong, and `yyyy` is the fix.

## Use

```
pipx run weekyear-check            # scan the current folder
weekyear-check src/ config/        # scan some folders
weekyear-check --fix               # rewrite flagged ERRORS in place (YYYY->yyyy, %G->%Y, ...)
weekyear-check --fix-warnings      # also rewrite warnings (review the diff first)
weekyear-check --format sarif > weekyear.sarif   # GitHub code scanning
weekyear-check --format github     # inline PR annotations
```

Exit code is 1 when there is an **error** (a pattern passed to a known formatter such as `ofPattern`, `SimpleDateFormat`, `dateFormat =`, `strftime`, `format(`, `%d{...}`). Patterns elsewhere are **warnings** (often help text like "Enter date as YYYY-MM-DD"); add `--strict` to fail on those too. Silence a line with a `weekyear-check: ignore` comment on it or on the line above.

### `--fix` is conservative

`--fix` rewrites **only errors**: high-confidence patterns passed to a real date formatter. It never touches warnings, because a warning is often help text, documentation, a placeholder such as `date="YYYY-MM-DD"`, or a string that is not a format at all, and rewriting those would corrupt them. It prints how many warnings it left alone. To rewrite warnings as well, opt in explicitly with `--fix-warnings` (which implies `--fix`) and review the diff. Fixes are exact character substitutions at the reported position, work across multi-line and concatenated strings, and keep CRLF line endings. Notebooks (`.ipynb`) are scanned but never rewritten.

## GitHub Action

```yaml
- uses: actions/checkout@v4
- uses: ysskrishna/weekyear-check@v0.1.0
  # with:
  #   paths: "src config"
  #   strict: "false"
```

## Why not existing linters?

They cover one language each: Error Prone [MisusedWeekYear](https://errorprone.info/bugpattern/MisusedWeekYear) and CodeQL's suspicious date format query for Java, clang-tidy [objc-nsdate-formatter](https://clang.llvm.org/extra/clang-tidy/checks/objc/nsdate-formatter.html) for Objective-C, and date-fns throws at runtime. Nothing scans Swift, Kotlin, logback configs, Python `%G`, PHP `o` and SQL together, without a build, in one command.

Real-world example: Apache Kafka fixed `YYYY` in its Java client date handling in [KAFKA-18400](https://github.com/apache/kafka/pull/18404) (January 2025).

## License

MIT
