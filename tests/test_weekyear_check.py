import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from weekyear_check import scan_text, scan_paths, apply_fixes, to_sarif
from weekyear_check.__main__ import main

BAD = [
    ("A.java", 'DateTimeFormatter f = DateTimeFormatter.ofPattern("YYYY-MM-dd");', "WY001-ldml-YYYY", "yyyy-MM-dd"),
    ("A.java", 'new SimpleDateFormat("dd/MM/YYYY HH:mm")', "WY001-ldml-YYYY", "dd/MM/yyyy HH:mm"),
    ("A.java", 'ofPattern("YYYY-MM-dd\'T\'HH:mm:ss")', "WY001-ldml-YYYY", "yyyy-MM-dd'T'HH:mm:ss"),
    ("A.kt", 'val f = DateTimeFormatter.ofPattern("YYYYMMdd")', "WY001-ldml-YYYY", "yyyyMMdd"),
    ("A.swift", 'formatter.dateFormat = "YYYY-MM-dd"', "WY001-ldml-YYYY", "yyyy-MM-dd"),
    ("A.m", 'formatter.dateFormat = @"MMM d, YYYY";', "WY001-ldml-YYYY", "MMM d, yyyy"),
    ("A.scala", "val f = DateTimeFormatter.ofPattern(\"YYYY/MM/dd\")", "WY001-ldml-YYYY", "yyyy/MM/dd"),
    ("a.ts", 'import { format } from "date-fns";\nformat(d, "YYYY-MM-dd")', "WY002-date-fns-YYYY", "yyyy-MM-dd"),
    ("a.ts", 'import { format } from "date-fns";\nconst sep = "-";\nformat(d, `YYYY-${sep}MM`)', "WY002-date-fns-YYYY", "yyyy-${sep}MM"),
    ("a.js", "const moment = require('moment');\nmoment().format('GGGG-MM-DD')", "WY003-moment-GGGG", "YYYY-MM-DD"),
    ("a.py", 'stamp = now.strftime("%G-%m-%d")', "WY004-strftime-%G", "%Y-%m-%d"),
    ("a.rb", "Time.now.strftime('%G/%m/%d')", "WY004-strftime-%G", "%Y/%m/%d"),
    ("a.php", "echo date('o-m-d');", "WY005-php-o", "Y-m-d"),
    ("a.php", '$d->format("d.m.o")', "WY005-php-o", "d.m.Y"),
    ("q.sql", "SELECT to_char(created_at, 'IYYY-MM-DD') FROM t;", "WY006-sql-IYYY", "YYYY-MM-DD"),
    ("logback.xml", "<fileNamePattern>app.%d{YYYY-MM-dd}.log</fileNamePattern>", "WY001-ldml-YYYY", "YYYY-MM-dd".replace("Y", "y")),
    ("application.yml", "  date-format: YYYY-MM-dd HH:mm:ss", "WY001-ldml-YYYY", "yyyy-MM-dd HH:mm:ss"),
]

GOOD = [
    ("A.java", 'DateTimeFormatter.ofPattern("yyyy-MM-dd")'),
    ("A.java", 'DateTimeFormatter.ofPattern("YYYY-\'W\'ww-e")'),  # real week date
    ("A.java", 'String help = "Your Year is ready";'),
    ("A.java", 'log("Expected YYYY but got something else entirely")'),
    ("A.java", 'ofPattern("yyyy-MM-dd \'YYYY\'")'),  # quoted literal text
    ("a.ts", 'import dayjs from "dayjs";\ndayjs().format("YYYY-MM-DD")'),  # dayjs YYYY is calendar year
    ("a.ts", 'format(d, "YYYY-MM-dd")'),  # no date-fns import: unknown library, skip
    ("a.js", "moment().format('GGGG-[W]WW')"),
    ("a.py", 'now.strftime("%G-W%V-%u")'),
    ("a.py", 'now.strftime("%Y-%m-%d")'),
    ("a.php", "echo date('Y-m-d');"),
    ("a.php", "echo date('o-\\WW');"),
    ("a.php", "echo 'hello world o m d';"),
    ("q.sql", "SELECT to_char(d, 'IYYY-IW') FROM t;"),
    ("logback.xml", "<fileNamePattern>app.%d{yyyy-MM-dd}.log</fileNamePattern>"),
    ("README.md", "YYYY-MM-dd"),  # markdown is not scanned
    ("A.java", '// weekyear-check: ignore\nofPattern("YYYY-MM-dd")'),
    ("A.java", 'ofPattern("YYYY-MM-dd") // weekyear-check: ignore'),
]


@pytest.mark.parametrize("name,src,rule,fix", BAD)
def test_flags_week_year(name, src, rule, fix):
    fs = scan_text(src, name)
    assert [f.rule for f in fs] == [rule], fs
    assert fs[0].fix == fix


@pytest.mark.parametrize("name,src", GOOD)
def test_leaves_correct_patterns(name, src):
    if name.endswith(".md"):
        assert scan_paths([]) == []
        return
    assert scan_text(src, name) == []


def test_severity_context():
    assert scan_text('ofPattern("YYYY-MM-dd")', "A.java")[0].severity == "error"
    assert scan_text('String s = "YYYY-MM-dd";', "A.java")[0].severity == "warning"


def test_fix_roundtrip(tmp_path):
    p = tmp_path / "A.java"
    p.write_text('var a = ofPattern("YYYY-MM-dd"); var b = new SimpleDateFormat("dd.MM.YYYY");\nint x = 1;\n')
    fs = scan_paths([str(tmp_path)])
    assert len(fs) == 2
    assert apply_fixes(fs) == 2
    assert p.read_text() == 'var a = ofPattern("yyyy-MM-dd"); var b = new SimpleDateFormat("dd.MM.yyyy");\nint x = 1;\n'
    assert scan_paths([str(tmp_path)]) == []


def test_skips_vendor_dirs(tmp_path):
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "A.java").write_text('ofPattern("YYYY-MM-dd")')
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "B.java").write_text('ofPattern("YYYY-MM-dd")')
    fs = scan_paths([str(tmp_path)])
    assert [os.path.basename(f.path) for f in fs] == ["B.java"]


def test_notebook(tmp_path):
    nb = {"cells": [{"cell_type": "code", "source": ["x = d.strftime('%G-%m-%d')\n"]}]}
    p = tmp_path / "n.ipynb"
    p.write_text(json.dumps(nb))
    assert [f.rule for f in scan_paths([str(p)])] == ["WY004-strftime-%G"]


def test_cli_exit_codes_and_formats(tmp_path, capsys):
    (tmp_path / "A.java").write_text('ofPattern("YYYY-MM-dd")\nString s = "dd-MM-YYYY";\n')
    assert main([str(tmp_path), "--format", "json"]) == 1
    data = json.loads(capsys.readouterr().out)
    assert {d["severity"] for d in data} == {"error", "warning"}
    assert main([str(tmp_path), "--format", "sarif"]) == 1
    sarif = json.loads(capsys.readouterr().out)
    assert sarif["version"] == "2.1.0" and len(sarif["runs"][0]["results"]) == 2
    assert main([str(tmp_path), "--format", "github"]) == 1
    assert capsys.readouterr().out.startswith("::error file=")
    (tmp_path / "A.java").write_text('String s = "dd-MM-YYYY";\n')
    assert main([str(tmp_path)]) == 0
    assert main([str(tmp_path), "--strict"]) == 1


def test_sarif_path_on_another_drive(tmp_path, monkeypatch):
    # Windows: os.path.relpath raises ValueError when the file and the cwd are on different drives
    (tmp_path / "A.java").write_text('ofPattern("YYYY-MM-dd")\n')
    findings = scan_paths([str(tmp_path)])

    def other_drive(path, start=None):
        raise ValueError("path is on mount 'C:', start on mount 'D:'")

    monkeypatch.setattr(os.path, "relpath", other_drive)
    uri = to_sarif(findings)["runs"][0]["results"][0]["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
    assert uri == (tmp_path / "A.java").as_posix()


def test_window_2027(capsys):
    assert main(["--window", "2027"]) == 0
    out = capsys.readouterr().out
    assert "2027-01-01 Fri  yyyy=2027  YYYY(ISO, en-GB/de)=2026  YYYY(US)=2027" in out
    assert "2026-12-27 Sun  yyyy=2026  YYYY(ISO, en-GB/de)=2026  YYYY(US)=2027" in out
    assert "2027-01-04" not in out


def test_iso_facts_match_python():
    import datetime as dt
    assert dt.date(2027, 1, 1).isocalendar()[0] == 2026
    assert dt.date(2027, 1, 3).isocalendar()[0] == 2026
    assert dt.date(2027, 1, 4).isocalendar()[0] == 2027
    assert dt.date(2027, 1, 1).strftime("%G-%m-%d") == "2026-01-01"


def test_module_entrypoint(tmp_path):
    (tmp_path / "a.py").write_text("x.strftime('%G-%m-%d')\n")
    r = subprocess.run([sys.executable, "-m", "weekyear_check", str(tmp_path)], capture_output=True, text=True)
    assert r.returncode == 1 and "WY004" in r.stdout


def test_help_text_is_a_warning_with_fix():
    src = 'String DOC = "Reset offsets to offset from datetime. Format: \'YYYY-MM-DDTHH:mm:SS.sss\'";'
    fs = scan_text(src, "A.java")
    assert len(fs) == 1 and fs[0].severity == "warning" and fs[0].literal == "YYYY-MM-DDTHH:mm:SS.sss"
    assert fs[0].fix == "yyyy-MM-DDTHH:mm:SS.sss"


def test_config_placeholder_is_warning():
    fs = scan_text('<release version="3.23.0" date="YYYY-MM-DD" description="x">', "changes.xml")
    assert len(fs) == 1 and fs[0].severity == "warning"


def test_exclude(tmp_path):
    (tmp_path / "src" / "test").mkdir(parents=True)
    (tmp_path / "src" / "test" / "T.java").write_text('ofPattern("YYYY-MM-dd")')
    (tmp_path / "src" / "M.java").write_text('ofPattern("YYYY-MM-dd")')
    fs = scan_paths([str(tmp_path)], exclude=["src/test/*"])
    assert [os.path.basename(f.path) for f in fs] == ["M.java"]
    assert main([str(tmp_path), "--exclude", "src/*"]) == 0
