"""Regression tests for the audit gaps: multi-line strings, library false positives,
--fix safety and Dart support."""
import json
import subprocess
import sys

import pytest

from weekyear_check import apply_fixes, scan_paths, scan_text
from weekyear_check.__main__ import main

TQ = '"' * 3
BT = chr(96)


def rules(src, name):
    return [(f.rule, f.severity) for f in scan_text(src, name)]


# ---------------------------------------------------------------- multi-line strings
def test_java_text_block():
    src = 'var f = DateTimeFormatter.ofPattern(' + TQ + '\n    YYYY-MM-dd\n    ' + TQ + ');\n'
    fs = scan_text(src, "A.java")
    assert [(f.rule, f.severity) for f in fs] == [("WY001-ldml-YYYY", "error")]
    assert fs[0].line == 2 and fs[0].literal == "YYYY-MM-dd" and fs[0].fix == "yyyy-MM-dd"


def test_java_text_block_single_line_close():
    src = 'new SimpleDateFormat(' + TQ + '\ndd/MM/YYYY' + TQ + ')'
    assert rules(src, "A.java") == [("WY001-ldml-YYYY", "error")]


def test_kotlin_triple_quoted():
    src = 'val f = DateTimeFormatter.ofPattern(' + TQ + 'YYYY-MM-dd' + TQ + ')'
    fs = scan_text(src, "A.kt")
    assert [(f.rule, f.severity, f.fix) for f in fs] == [("WY001-ldml-YYYY", "error", "yyyy-MM-dd")]


def test_kotlin_multiline_triple_quoted():
    src = 'val f = DateTimeFormatter.ofPattern(\n    ' + TQ + '\n    YYYY-MM-dd\n    ' + TQ + '.trimIndent()\n)'
    fs = scan_text(src, "A.kt")
    assert [(f.rule, f.severity, f.line) for f in fs] == [("WY001-ldml-YYYY", "error", 3)]


def test_swift_multiline_string():
    src = 'f.dateFormat = ' + TQ + '\nYYYY-MM-dd\n' + TQ
    assert rules(src, "A.swift") == [("WY001-ldml-YYYY", "error")]


def test_js_multiline_template_literal():
    src = "import dayjs from 'dayjs';\nconst s = dayjs(d).format(" + BT + "\n  GGGG-MM-DD\n" + BT + ");\n"
    fs = scan_text(src, "a.js")
    assert [(f.rule, f.severity, f.line) for f in fs] == [("WY003-moment-GGGG", "error", 3)]
    assert fs[0].fix == "YYYY-MM-DD"


def test_ts_multiline_template_date_fns():
    src = "import { format } from 'date-fns';\nformat(d, " + BT + "\nYYYY-MM-dd\n" + BT + ");\n"
    assert rules(src, "a.ts") == [("WY002-date-fns-YYYY", "error")]


def test_js_template_literal_single_line_still_works():
    assert rules("const x = d.strftime(" + BT + "%G-%m-%d" + BT + ");", "a.js") == [("WY004-strftime-%G", "error")]


def test_python_implicit_concatenation():
    src = 'stamp = d.strftime("%G-"\n                   "%m-%d")\n'
    fs = scan_text(src, "a.py")
    assert [(f.rule, f.severity, f.line) for f in fs] == [("WY004-strftime-%G", "error", 1)]
    assert fs[0].fix == "%Y-%m-%d"


def test_python_percent_g_split_between_literals():
    src = 'x = d.strftime("%" "G-%m-%d")'
    fs = scan_text(src, "a.py")
    assert [f.rule for f in fs] == ["WY004-strftime-%G"] and fs[0].fix == "%Y-%m-%d"


def test_python_backslash_continuation_and_plus():
    assert rules('x = d.strftime("%G-" \\\n    "%m-%d")', "a.py") == [("WY004-strftime-%G", "error")]
    assert rules('x = d.strftime("%G-" + "%m-%d")', "a.py") == [("WY004-strftime-%G", "error")]


def test_python_triple_quoted():
    src = 'x = d.strftime(' + TQ + '%G-%m-%d' + TQ + ')'
    assert rules(src, "a.py") == [("WY004-strftime-%G", "error")]
    src = "x = d.strftime('''\n%G-%m\n-%d\n''')"
    fs = scan_text(src, "a.py")
    assert [(f.rule, f.severity, f.line) for f in fs] == [("WY004-strftime-%G", "error", 2)]


def test_python_multiline_week_date_is_clean():
    assert scan_text('x = d.strftime("%G-W%V-" \n "%u")', "a.py") == []
    assert scan_text('x = d.strftime("%G-" "%V")', "a.py") == []


def test_unrelated_adjacent_literals_do_not_merge_into_false_positive():
    assert scan_text('x = ["Your Year is ready", "dd"]', "a.py") == []


def test_multiline_ignore_comment():
    src = '# weekyear-check: ignore\nx = d.strftime("%G-"\n    "%m-%d")'
    assert scan_text(src, "a.py") == []


def test_multiline_fix_roundtrip(tmp_path):
    py = tmp_path / "a.py"
    py.write_text('x = d.strftime("%G-"\n    "%m-%d")\ny = d.strftime(' + TQ + '\n%G/%m\n' + TQ + ')\n')
    kt = tmp_path / "A.kt"
    kt.write_text('val f = DateTimeFormatter.ofPattern(' + TQ + '\nYYYY-MM-dd\n' + TQ + ')\n')
    fs = scan_paths([str(tmp_path)])
    assert len(fs) == 3 and all(f.severity == "error" for f in fs)
    assert apply_fixes(fs) == 3
    assert py.read_text() == 'x = d.strftime("%Y-"\n    "%m-%d")\ny = d.strftime(' + TQ + '\n%Y/%m\n' + TQ + ')\n'
    assert kt.read_text() == 'val f = DateTimeFormatter.ofPattern(' + TQ + '\nyyyy-MM-dd\n' + TQ + ')\n'
    assert scan_paths([str(tmp_path)]) == []


def test_crlf_files_fix_without_corruption(tmp_path):
    p = tmp_path / "A.java"
    p.write_bytes(b'int a = 1;\r\nvar f = ofPattern("YYYY-MM-dd");\r\n')
    fs = scan_paths([str(p)])
    assert [(f.line, f.col) for f in fs] == [(2, 20)]
    assert apply_fixes(fs) == 1
    assert p.read_bytes() == b'int a = 1;\r\nvar f = ofPattern("yyyy-MM-dd");\r\n'


# ---------------------------------------------------------------- false positives
MIXED = "import { format } from 'date-fns';\nimport dayjs from 'dayjs';\nimport moment from 'moment';\n"


@pytest.mark.parametrize("call", [
    "dayjs().format('YYYY-MM-DD')",
    "moment().format('YYYY-MM-DD')",
    "dayjs(d).format(\n  'YYYY-MM-DD HH:mm')",
    "moment.utc(d).format('YYYY-MM-DD')",
    "const s = dayjs(x).format(\"YYYY\" + '-MM-DD')",
])
def test_dayjs_moment_yyyy_not_flagged_when_date_fns_also_imported(call):
    assert scan_text(MIXED + call + ";\n", "a.ts") == []


def test_date_fns_yyyy_still_flagged_when_dayjs_also_imported():
    fs = scan_text(MIXED + "format(d, 'YYYY-MM-dd');\n", "a.ts")
    assert [(f.rule, f.severity) for f in fs] == [("WY002-date-fns-YYYY", "error")]
    # and in the same file as a dayjs call, only the date-fns call is reported
    fs = scan_text(MIXED + "dayjs().format('YYYY-MM-DD');\nformat(d, 'YYYY-MM-dd');\n", "a.ts")
    assert [(f.rule, f.line) for f in fs] == [("WY002-date-fns-YYYY", 5)]


def test_moment_week_year_still_flagged_in_mixed_file():
    fs = scan_text(MIXED + "dayjs().format('GGGG-MM-DD');\n", "a.ts")
    assert [(f.rule, f.severity) for f in fs] == [("WY003-moment-GGGG", "error")]


def test_mixed_file_unattributed_string_is_only_a_warning():
    fs = scan_text(MIXED + "const FMT = 'YYYY-MM-DD';\n", "a.ts")
    assert [(f.rule, f.severity) for f in fs] == [("WY002-date-fns-YYYY", "warning")]


def test_date_fns_only_file_unchanged():
    assert rules("import { format } from 'date-fns';\nformat(d, 'YYYY-MM-dd');", "a.ts") == [("WY002-date-fns-YYYY", "error")]


@pytest.mark.parametrize("src,name", [
    ('val pattern = "YYYY-MM-dd"', "A.kt"),
    ('private val PATTERN: String = "YYYY-MM-dd"', "A.kt"),
    ('val pattern =\n    "YYYY-MM-dd"', "A.kt"),
    ('String pattern = "YYYY-MM-dd";', "A.java"),
    ('let dateFormat = "YYYY-MM-dd"', "A.swift"),
])
def test_plain_variable_assignment_is_warning(src, name):
    assert rules(src, name) == [("WY001-ldml-YYYY", "warning")]


@pytest.mark.parametrize("src,name", [
    ('val f = DateTimeFormatter.ofPattern("YYYY-MM-dd")', "A.kt"),
    ('val f = DateTimeFormatter.ofPattern(pattern = "YYYY-MM-dd")', "A.kt"),
    ('val f = SimpleDateFormat("YYYY-MM-dd", Locale.US)', "A.kt"),
    ('formatter.dateFormat = "YYYY-MM-dd"', "A.swift"),
    ('val f = DateTimeFormatter.ofPattern(\n    "YYYY-MM-dd")', "A.kt"),
])
def test_real_formatter_calls_still_error(src, name):
    assert rules(src, name) == [("WY001-ldml-YYYY", "error")]


def test_plain_assignment_warning_exit_codes(tmp_path):
    (tmp_path / "A.kt").write_text('val pattern = "YYYY-MM-dd"\n')
    assert main([str(tmp_path)]) == 0
    assert main([str(tmp_path), "--strict"]) == 1


# ---------------------------------------------------------------- --fix safety
HELP = ('String DOC = "Format: \'YYYY-MM-DDTHH:mm:SS.sss\'";\n'
        'var f = ofPattern("YYYY-MM-dd");\n'
        'String p = "dd-MM-YYYY";\n')


def test_fix_default_rewrites_errors_only(tmp_path):
    p = tmp_path / "A.java"
    p.write_text(HELP)
    fs = scan_paths([str(p)])
    assert sorted(f.severity for f in fs) == ["error", "warning", "warning"]
    assert apply_fixes(fs) == 1
    assert p.read_text() == HELP.replace('ofPattern("YYYY', 'ofPattern("yyyy')
    left = scan_paths([str(p)])
    assert [f.severity for f in left] == ["warning", "warning"]


def test_fix_include_warnings_opt_in(tmp_path):
    p = tmp_path / "A.java"
    p.write_text(HELP)
    assert apply_fixes(scan_paths([str(p)]), include_warnings=True) == 3
    assert scan_paths([str(p)]) == []
    assert "'yyyy-MM-DDTHH:mm:SS.sss'" in p.read_text() and 'String p = "dd-MM-yyyy"' in p.read_text()


def test_cli_fix_leaves_warnings(tmp_path, capsys):
    p = tmp_path / "A.java"
    p.write_text(HELP)
    assert main([str(tmp_path), "--fix"]) == 0
    err = capsys.readouterr().err
    assert "fixed 1 pattern" in err and "left 2 warning(s) untouched" in err and "--fix-warnings" in err
    assert p.read_text().count("YYYY") == 2


def test_cli_fix_warnings_flag(tmp_path, capsys):
    p = tmp_path / "A.java"
    p.write_text(HELP)
    assert main([str(tmp_path), "--fix-warnings"]) == 0
    assert "fixed 3 pattern" in capsys.readouterr().err
    assert "YYYY" not in p.read_text()


def test_cli_fix_does_not_touch_help_text_in_py(tmp_path):
    p = tmp_path / "cli.py"
    p.write_text('parser.add_argument("--when", help="Use format %G-%m-%d like 2026-01-01")\n')
    assert main([str(tmp_path), "--fix"]) == 0
    assert "%G" in p.read_text()  # a warning: not rewritten by default
    assert main([str(tmp_path), "--fix-warnings"]) == 0
    assert "%G" not in p.read_text()


# ---------------------------------------------------------------- Dart
@pytest.mark.parametrize("src,fix", [
    ("final f = DateFormat('YYYY-MM-dd');", "yyyy-MM-dd"),
    ('final s = DateFormat("dd/MM/YYYY HH:mm").format(now);', "dd/MM/yyyy HH:mm"),
    ("final f = DateFormat('YYYYMMdd', 'en_US');", "yyyyMMdd"),
    ("final f = DateFormat('YYYY-MM-dd'\n  ' HH:mm');", "yyyy-MM-dd HH:mm"),
    ("final f = DateFormat(" + "'" * 3 + "\nYYYY-MM-dd\n" + "'" * 3 + ");", "yyyy-MM-dd"),
])
def test_dart_flagged(src, fix):
    fs = scan_text(src, "lib/a.dart")
    assert [(f.rule, f.severity) for f in fs] == [("WY007-dart-intl-YYYY", "error")]
    assert fs[0].fix == fix


@pytest.mark.parametrize("src", [
    "final f = DateFormat('yyyy-MM-dd');",
    "final f = DateFormat.yMd();",
    "final f = DateFormat('yyyy-MM-dd HH:mm');",
    "final s = 'Your Year is ready';",
])
def test_dart_clean(src):
    assert scan_text(src, "a.dart") == []


def test_dart_plain_string_is_warning_and_fix_roundtrip(tmp_path):
    p = tmp_path / "a.dart"
    p.write_text("const hint = 'YYYY-MM-dd';\nfinal f = DateFormat('YYYY-MM-dd');\n")
    fs = scan_paths([str(tmp_path)])
    assert sorted(f.severity for f in fs) == ["error", "warning"]
    assert apply_fixes(fs) == 1
    assert p.read_text() == "const hint = 'YYYY-MM-dd';\nfinal f = DateFormat('yyyy-MM-dd');\n"


def test_dart_message_is_accurate():
    f = scan_text("DateFormat('YYYY-MM-dd')", "a.dart")[0]
    assert "Dart intl" in f.message and "literal" in f.message


def test_dart_cli(tmp_path, capsys):
    (tmp_path / "a.dart").write_text("final f = DateFormat('YYYY-MM-dd');\n")
    assert main([str(tmp_path), "--format", "json"]) == 1
    assert json.loads(capsys.readouterr().out)[0]["rule"] == "WY007-dart-intl-YYYY"


def test_cli_text_output_multiline_literal(tmp_path, capsys):
    (tmp_path / "A.java").write_text('x(ofPattern(' + TQ + '\nYYYY-MM-dd\nHH:mm\n' + TQ + '))')
    assert main([str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "\\n" in out and out.count("\n") == 2


def test_module_entrypoint_multiline(tmp_path):
    (tmp_path / "a.py").write_text('x.strftime("%G-"\n  "%m-%d")\n')
    r = subprocess.run([sys.executable, "-m", "weekyear_check", str(tmp_path)], capture_output=True, text=True)
    assert r.returncode == 1 and "WY004" in r.stdout
