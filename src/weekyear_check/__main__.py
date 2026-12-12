"""weekyear-check command line."""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import sys

from . import __version__, apply_fixes, scan_paths, to_sarif


def _window(year: int) -> str:
    """Show the days around 1 Jan of year where ISO and US week-years differ from the calendar year."""
    rows = []
    for off in range(-6, 7):
        d = _dt.date(year, 1, 1) + _dt.timedelta(days=off)
        iso_y = d.isocalendar()[0]
        # US rule: weeks start Sunday and week 1 holds 1 Jan, so a day belongs to the year of its week's Saturday
        us_y = (d + _dt.timedelta(days=(5 - d.weekday()) % 7)).year
        if iso_y != d.year or us_y != d.year:
            rows.append(f"  {d.isoformat()} {d.strftime('%a')}  yyyy={d.year}  YYYY(ISO, en-GB/de)={iso_y}  YYYY(US)={us_y}")
    return "\n".join(rows) or "  (no difference around this New Year)"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="weekyear-check",
                                description="Find date patterns that use the week-based year (YYYY, %G, GGGG, IYYY, PHP 'o') "
                                            "and print the wrong year around New Year.")
    p.add_argument("paths", nargs="*", default=["."], help="files or folders to scan (default: .)")
    p.add_argument("--format", choices=["text", "json", "sarif", "github"], default="text")
    p.add_argument("--fix", action="store_true",
                   help="rewrite flagged ERRORS in place (YYYY->yyyy, %%G->%%Y, ...); warnings (help text, docs, plain variables) are left alone")
    p.add_argument("--fix-warnings", action="store_true",
                   help="with --fix behaviour, ALSO rewrite warnings (implies --fix); review the diff, it can change help text and docs")
    p.add_argument("--strict", action="store_true", help="exit 1 on warnings too (patterns outside a known formatter call)")
    p.add_argument("--exclude", action="append", default=[], metavar="GLOB", help="skip paths matching GLOB (repeatable), e.g. --exclude 'src/test/*'")
    p.add_argument("--window", type=int, metavar="YEAR", help="print the dates around 1 Jan YEAR where week-year != year, then exit")
    p.add_argument("--version", action="version", version=f"weekyear-check {__version__}")
    a = p.parse_args(argv)

    if a.window:
        print(f"Dates where the week-based year differs from the calendar year around 1 Jan {a.window}:")
        print(_window(a.window))
        return 0

    findings = scan_paths(a.paths, a.exclude)
    if a.fix or a.fix_warnings:
        n = apply_fixes(findings, include_warnings=a.fix_warnings)
        skipped = 0 if a.fix_warnings else sum(f.severity == "warning" and bool(f.fix) for f in findings)
        note = f"; left {skipped} warning(s) untouched (use --fix-warnings to rewrite them too)" if skipped else ""
        print(f"weekyear-check: fixed {n} pattern(s){note}", file=sys.stderr)
        findings = scan_paths(a.paths, a.exclude)

    if a.format == "json":
        print(json.dumps([f.public() for f in findings], indent=2))
    elif a.format == "sarif":
        print(json.dumps(to_sarif(findings), indent=2))
    elif a.format == "github":
        for f in findings:
            kind = "error" if f.severity == "error" else "warning"
            msg = f"{f.message} Pattern: {f.literal}".replace("%", "%25").replace("\n", "%0A")
            print(f"::{kind} file={f.path},line={f.line},col={f.col},title={f.rule}::{msg}")
    else:
        for f in findings:
            lit = f.literal.replace("\n", "\\n")
            fix = "  -> " + f.fix.replace("\n", "\\n") if f.fix else ""
            print(f"{f.path}:{f.line}:{f.col}: {f.severity} {f.rule}: \"{lit}\"{fix}")
            print(f"    {f.message}")
        errs = sum(f.severity == "error" for f in findings)
        print(f"weekyear-check: {errs} error(s), {len(findings) - errs} warning(s)", file=sys.stderr)

    bad = [f for f in findings if f.severity == "error" or a.strict]
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
