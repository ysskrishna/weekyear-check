"""Find week-based-year date patterns (YYYY, %G, GGGG, IYYY, PHP 'o') that print the wrong year
around New Year. Zero dependencies."""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, asdict, field
from functools import lru_cache
from pathlib import Path

__version__ = "1.0.2"

LDML_EXT = {".java", ".kt", ".kts", ".scala", ".sc", ".groovy", ".gradle", ".swift", ".m", ".mm", ".h", ".clj", ".cljs", ".fs"}
JS_EXT = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".mts", ".cts", ".vue", ".svelte", ".astro"}
STRFTIME_EXT = {".py", ".pyi", ".rb", ".rs", ".c", ".cc", ".cpp", ".cxx", ".hpp", ".php", ".pl", ".lua", ".ex", ".exs", ".jl", ".r", ".R", ".sh", ".bash", ".zsh"}
PHP_EXT = {".php"}
DART_EXT = {".dart"}
SQL_EXT = {".sql"}
CONFIG_EXT = {".xml", ".properties", ".yml", ".yaml", ".conf", ".json", ".toml", ".ini", ".cfg", ".env", ".hocon", ".tf"}
NOTEBOOK_EXT = {".ipynb"}
ALL_EXT = LDML_EXT | DART_EXT | JS_EXT | STRFTIME_EXT | PHP_EXT | SQL_EXT | CONFIG_EXT | NOTEBOOK_EXT

SKIP_DIRS = {".git", ".hg", ".svn", "node_modules", "vendor", "bower_components", "dist", "build", "out", "target",
             ".venv", "venv", "env", "__pycache__", ".tox", ".mypy_cache", ".pytest_cache", "Pods", "Carthage",
             ".gradle", ".idea", ".next", ".nuxt", "coverage", "site-packages", ".terraform", "DerivedData"}
MAX_BYTES = 2_000_000

IGNORE_MARK = re.compile(r"weekyear-check\s*:\s*ignore|weekyear:\s*ignore", re.I)
# --- string tokenizers -------------------------------------------------------------------------
_TDQ = r'"""[\s\S]*?"""'
_TSQ = r"'''[\s\S]*?'''"
_DQ = r'"(?:[^"\\\n]|\\.)*"'
_SQ = r"'(?:[^'\\\n]|\\.)*'"
_ADQ = r'@"(?:[^"\\\n]|\\.)*"'
_BT = r'\x60(?:[^\x60\\\n]|\\.)*\x60'
_BTM = r'\x60(?:[^\x60\\]|\\[\s\S])*\x60'  # JS/TS template literals may span lines
DQ_ONLY_EXT = {".java", ".kt", ".kts", ".swift", ".m", ".mm", ".h", ".fs"}
TRIPLE_SQ_EXT = {".py", ".pyi", ".dart", ".groovy", ".gradle"}


@lru_cache(maxsize=None)
def _string_re(ext: str):
    if ext in DQ_ONLY_EXT:
        alts = [_TDQ, _ADQ, _DQ]
    else:
        alts = [_TDQ] + ([_TSQ] if ext in TRIPLE_SQ_EXT else []) + [_DQ, _SQ, _BTM if ext in JS_EXT else _BT]
    return re.compile("|".join(alts))


LDML_LETTERS = set("GyYuUrQqMLlwWdDFgEecabBhHKkjJCmsSAzZOvVXx")
# A call that makes a string a real date format (strong context -> "error").
FORMAT_CTX = re.compile(r"(ofPattern|SimpleDateFormat|DateTimeFormatter|DateFormatter|\bDateFormat\b|dateFormat|setDateFormat|addPattern|"
                        r"withPattern|forPattern|DateTimeFormat|FastDateFormat|DateFormatUtils|formatDate|parseDate|"
                        r"strftime|strptime|\bformat\s*\(|\bparse\s*\(|toFormat|to_char|to_date|date_format|"
                        r"createFromFormat|\bdate\s*\(|pattern|Pattern|fileNamePattern|%d\{|%date\{|format\s*[:=])")
# "val pattern = <string>" style declarations / plain assignments are not formatter calls.
ASSIGN_STMT = re.compile(r"^\s*(?P<decl>(?:(?:val|var|let|const|final|static|private|public|protected|internal|lateinit|override|open|readonly|volatile|def|auto|my)\s+)*"
                         r"(?:[\w.<>\[\]?,]+\s+)?)(?P<lhs>[\w.$]+)\s*(?::\s*[\w.<>\[\]?]+\s*)?=\s*$")
DATE_FNS = re.compile(r"""from\s+['"]date-fns|require\(\s*['"]date-fns|['"]date-fns(-tz)?/""")
MOMENT = re.compile(r"""from\s+['"](moment|dayjs)|require\(\s*['"](moment|dayjs)|\bmoment\s*\(|\bdayjs\s*\(""")
# In a file that uses both date-fns and moment/dayjs, decide which library a YYYY string belongs to.
DATE_FNS_CALL = re.compile(r"(?<![.\w])(?:format|parse|lightFormat|formatInTimeZone|isMatch)\s*\(")
MOMENT_CALL = re.compile(r"\.format\s*\(\s*$|(?<![\w.])(?:dayjs|moment)\b")
GAP_RE = re.compile(r"\s*(?:\\\s*|\+\s*)?[rRbBfFuU]{0,2}")  # implicit concatenation or "a" + "b"
CONT_END = ("(", ",", "+", "=", "\\", ".", ":")

EMBEDDED_RE = re.compile(r"(?<![A-Za-z])(?:Y{2,4}[-/.]?(?:MM|MMM)[-/.]?(?:dd|DD|d)|(?:dd|DD|d)[-/.](?:MM|MMM)[-/.]Y{2,4}|(?:MM|M)[-/.](?:dd|DD|d)[-/.]Y{2,4})(?:[T ']*[Hh]{1,2}:mm(?::ss|:SS)?(?:\.(?:SSS|sss))?)?(?![A-Za-z])")
LDML_MSG = "YYYY is the week-based year: Dec 27-31 or Jan 1-3 can print the wrong year. Use yyyy."
DART_MSG = ("Dart intl DateFormat has no week-year field: 'Y' is not a pattern letter, so YYYY is printed as the literal text "
            "\"YYYY\" (e.g. \"YYYY-12-13\"), and the same string breaks again in any Unicode-based formatter where YYYY is the "
            "week-based year. Use yyyy for the calendar year.")


@dataclass
class Finding:
    path: str
    line: int
    col: int
    rule: str
    severity: str  # "error" or "warning"
    literal: str
    message: str
    fix: str | None = None
    _edits: list = field(default_factory=list, repr=False)  # [(absolute offset, old char, new char)]

    def public(self) -> dict:
        d = asdict(self)
        d.pop("_edits", None)
        return d


def _strip_ldml_quotes(p: str) -> str:
    return re.sub(r"'[^']*'", " ", p)


def ldml_week_year(p: str) -> bool:
    """True when an LDML/Unicode pattern uses week-year Y with month/day and no week-of-year w."""
    core = _strip_ldml_quotes(p)
    letters = set(ch for ch in core if ch.isalpha())
    if "Y" not in letters or "w" in letters:
        return False
    if not ({"M", "L", "d", "D"} & letters):
        return False
    if not letters <= LDML_LETTERS:
        return False
    if not re.search(r"Y{2,4}", core):
        return False
    # reject prose: a pattern word is runs of repeated letters, at most 4 distinct letters glued together
    for word in re.findall(r"[A-Za-z]+", core):
        if len(set(word)) > 4:
            return False
    return True


def ldml_fix(p: str) -> str:
    out, i = [], 0
    for m in re.finditer(r"'[^']*'", p):
        out.append(p[i:m.start()].replace("Y", "y")); out.append(m.group(0)); i = m.end()
    out.append(p[i:].replace("Y", "y"))
    return "".join(out)


def strftime_week_year(p: str) -> bool:
    toks = set(re.findall(r"%[-_0^#]?([A-Za-z])", p))
    return "G" in toks and bool({"m", "d", "b", "B", "j", "e"} & toks) and not ({"V", "U", "W"} & toks)


def moment_week_year(p: str) -> bool:
    core = re.sub(r"\[[^\]]*\]", " ", p)
    letters = set(ch for ch in core if ch.isalpha())
    if not re.search(r"GGGG|gggg|(?<![A-Za-z])(GG|gg)(?![A-Za-z])", core):
        return False
    for word in re.findall(r"[A-Za-z]+", core):
        if len(set(word)) > 4:
            return False
    return bool({"M", "D"} & letters) and not ({"W", "w"} & letters)


def sql_week_year(p: str) -> bool:
    u = p.upper()
    return "IYYY" in u and ("MM" in u or "DD" in u or "MON" in u) and "IW" not in u


def _php_unescaped(p: str) -> str:
    chars, i = [], 0
    while i < len(p):
        if p[i] == "\\":
            i += 2; continue
        chars.append(p[i]); i += 1
    return "".join(chars)


def php_week_year(p: str) -> bool:
    u = _php_unescaped(p)
    s = set(u)
    return "o" in s and bool({"m", "n", "d", "j", "M", "F", "z"} & s) and "W" not in s and not re.search(r"[A-Za-z]{2,}", u)


def php_fix(p: str) -> str:
    out, i = [], 0
    while i < len(p):
        if p[i] == "\\":
            out.append(p[i:i + 2]); i += 2; continue
        out.append("Y" if p[i] == "o" else p[i]); i += 1
    return "".join(out)


def _line_bounds(text: str, pos: int):
    ls = text.rfind("\n", 0, pos) + 1
    le = text.find("\n", pos)
    return ls, (len(text) if le < 0 else le)


def _ignored(text: str, pos: int) -> bool:
    ls, le = _line_bounds(text, pos)
    if IGNORE_MARK.search(text[ls:le]):
        return True
    if ls > 0:
        pls = text.rfind("\n", 0, ls - 1) + 1
        return bool(IGNORE_MARK.search(text[pls:ls - 1]))
    return False


def _js_template_for_ldml(body: str) -> str:
    """Replace ``${...}`` in a template literal with ``-`` so week-year LDML rules still match."""
    out: list[str] = []
    i = 0
    while i < len(body):
        if body[i : i + 2] == "${":
            depth = 1
            i += 2
            while i < len(body) and depth:
                if body[i] == "{":
                    depth += 1
                elif body[i] == "}":
                    depth -= 1
                i += 1
            out.append("-")
            continue
        out.append(body[i])
        i += 1
    return "".join(out)


def _prefix(text: str, pos: int) -> str:
    """Source before a string on its line; when the string starts its own line of a continued
    call (the previous line ends in ( , + = ...), that previous line is prepended."""
    ls = text.rfind("\n", 0, pos) + 1
    pre = text[ls:pos]
    if pre.strip() == "":
        cur = ls
        for _ in range(3):
            if cur == 0:
                break
            pls = text.rfind("\n", 0, cur - 1) + 1
            prev = text[pls:cur - 1].rstrip("\r")
            if prev.strip() == "":
                cur = pls
                continue
            if prev.rstrip().endswith(CONT_END):
                pre = prev + " " + pre
            break
    return pre


def _plain_assignment(pre: str) -> bool:
    """True for 'val pattern = "..."' / 'String s = "..."' / 'fmt = "..."': a string stored in a variable,
    not handed to a date formatter. 'formatter.dateFormat = "..."' (a real formatter property) is not plain."""
    m = ASSIGN_STMT.match(pre)
    if not m:
        return False
    last = m.group("lhs").rsplit(".", 1)[-1].lower()
    if not m.group("decl").strip() and last == "dateformat":
        return False
    return True


class _Tok:
    __slots__ = ("qs", "bs", "be", "qe", "body")

    def __init__(self, qs, bs, be, qe, body):
        self.qs, self.bs, self.be, self.qe, self.body = qs, bs, be, qe, body


def _tokens(text: str, ext: str) -> list:
    out = []
    for m in _string_re(ext).finditer(text):
        raw = m.group(0)
        if raw[:3] in ('"""', "'''") and len(raw) >= 6:
            ql, qr = 3, 3
        elif raw.startswith('@"'):
            ql, qr = 2, 1
        else:
            ql, qr = 1, 1
        out.append(_Tok(m.start(), m.start() + ql, m.end() - qr, m.end(), raw[ql:len(raw) - qr]))
    return out


def _classify(ext, body, pre, date_fns, moment):
    """Return [(rule, message, fixed_body, is_error, lo, hi)] for one (possibly joined) string body.
    lo/hi (optional) narrow the reported literal inside body."""
    plain = _plain_assignment(pre)
    ctx = (not plain) and bool(FORMAT_CTX.search(pre[-100:]))
    if ext in DART_EXT and ldml_week_year(body):
        return [("WY007-dart-intl-YYYY", DART_MSG, ldml_fix(body), ctx, None, None)]
    if ext in LDML_EXT and ldml_week_year(body):
        return [("WY001-ldml-YYYY", LDML_MSG, ldml_fix(body), ctx, None, None)]
    if (ext in LDML_EXT or ext in DART_EXT) and "Y" in body and EMBEDDED_RE.search(body):
        res = []
        for em in EMBEDDED_RE.finditer(body):
            lit = em.group(0)
            res.append(("WY001-ldml-YYYY",
                        "Help or doc text shows YYYY (week-based year); users who copy it get the wrong year. Use yyyy.",
                        body[:em.start()] + ldml_fix(lit) + body[em.end():], False, em.start(), em.end()))
        return res
    js_pattern = _js_template_for_ldml(body) if ext in JS_EXT and "${" in body else body
    if ext in JS_EXT and date_fns and ldml_week_year(js_pattern):
        if moment:
            # file uses date-fns AND moment/dayjs: YYYY is only wrong when it is a date-fns argument
            stmt = pre[-100:].rsplit(";", 1)[-1]
            if DATE_FNS_CALL.search(stmt):
                is_err = True
            elif MOMENT_CALL.search(stmt):
                return []  # dayjs/moment: YYYY is the calendar year
            else:
                return [("WY002-date-fns-YYYY",
                         "YYYY is the week-based year in date-fns (calendar year in moment/dayjs); this file uses both and the "
                         "string is not passed to either directly. If it reaches date-fns, use yyyy.",
                         ldml_fix(body), False, None, None)]
        else:
            is_err = ctx
        return [("WY002-date-fns-YYYY",
                 "date-fns YYYY is the week-based year (it throws unless useAdditionalWeekYearTokens is set, then prints the wrong year). Use yyyy.",
                 ldml_fix(body), is_err, None, None)]
    if ext in JS_EXT and moment and moment_week_year(body):
        return [("WY003-moment-GGGG", "moment/dayjs GGGG/gggg is the week-based year. Use YYYY for the calendar year.",
                 re.sub(r"\[[^\]]*\]|G{2,4}|g{2,4}", lambda k: k.group(0) if k.group(0)[0] == "[" else "Y" * len(k.group(0)), body),
                 ctx, None, None)]
    if (ext in STRFTIME_EXT or ext in JS_EXT) and strftime_week_year(body):
        return [("WY004-strftime-%G", "%G is the ISO week-based year: Jan 1-3, 2027 print 2026. Use %Y.",
                 re.sub(r"%([-_0^#]?)G", r"%\1Y", body), ctx, None, None)]
    if ext in PHP_EXT and php_week_year(body) and re.search(r"(\bdate|->format|date_format|createFromFormat|\bformat)\s*\(\s*$", pre):
        return [("WY005-php-o", "PHP 'o' is the ISO week-numbering year. Use Y.", php_fix(body), True, None, None)]
    if ext not in SQL_EXT and sql_week_year(body):
        return [("WY006-sql-IYYY", "IYYY is the ISO week-numbering year. Use YYYY.", re.sub("(?i)IYYY", "YYYY", body), ctx, None, None)]
    return []


def scan_text(text: str, path: str = "<text>") -> list:
    ext = os.path.splitext(path)[1]
    if ext in NOTEBOOK_EXT:
        try:
            nb = json.loads(text)
            text = "\n".join("".join(c.get("source", [])) for c in nb.get("cells", []) if c.get("cell_type") == "code")
            ext = ".py"
        except Exception:
            return []
    findings = []
    date_fns = ext in JS_EXT and bool(DATE_FNS.search(text))
    moment = ext in JS_EXT and bool(MOMENT.search(text))

    def emit(segs, joined, fixed, rule, msg, error, lo=0, hi=None):
        """segs: [(index in joined, absolute offset, length)] maps the joined string back to the file."""
        hi = len(joined) if hi is None else hi
        if "\n" in joined[lo:hi]:  # multi-line literal: drop the surrounding whitespace
            seg = joined[lo:hi]
            lo, hi = lo + len(seg) - len(seg.lstrip()), lo + len(seg.rstrip())
            if hi <= lo:
                return

        def absolute(i):
            for js, a, ln in segs:
                if js <= i < js + ln:
                    return a + (i - js)
            return None

        pos = absolute(lo)
        if pos is None or _ignored(text, pos):
            return
        edits = []
        ok = fixed is not None and len(fixed) == len(joined)
        if ok:
            for i, (o, n) in enumerate(zip(joined, fixed)):
                if o != n:
                    a = absolute(i)
                    if a is None:
                        ok = False
                        break
                    edits.append((a, o, n))
        line = text.count("\n", 0, pos) + 1
        col = pos - (text.rfind("\n", 0, pos) + 1) + 1
        findings.append(Finding(path, line, col, rule, "error" if error else "warning", joined[lo:hi], msg,
                                fixed[lo:hi] if ok else None, edits if ok else []))

    if ext in CONFIG_EXT:
        off = 0
        for line in text.split("\n"):
            base = off
            off += len(line) + 1
            if len(line) > 4000:
                continue
            for m in re.finditer(r"[YyMdHhmsSaEDwuzZXx'\-/:._ T,]{6,}", line):
                lit = m.group(0).strip(" ,.:")
                if "Y" not in lit:
                    continue
                s = m.start() + m.group(0).index(lit)
                if ldml_week_year(lit):
                    emit([(0, base + s, len(lit))], lit, ldml_fix(lit), "WY001-ldml-YYYY", LDML_MSG, bool(FORMAT_CTX.search(line)))
        findings.sort(key=lambda f: (f.line, f.col))
        return findings

    toks = _tokens(text, ext)
    groups, cur = [], []
    for t in toks:
        if cur and len(cur) < 50 and GAP_RE.fullmatch(text[cur[-1].qe:t.qs]):
            cur.append(t)
        else:
            if cur:
                groups.append(cur)
            cur = [t]
    if cur:
        groups.append(cur)

    def too_long(t):
        ls, le = _line_bounds(text, t.qs)
        return (le - ls > 4000 and "\n" not in t.body) or len(t.body) > 50000

    for g in groups:
        g = [t for t in g if not too_long(t)]
        if not g:
            continue
        if len(g) > 1:  # implicit concatenation or "a" + "b": judge the joined pattern
            segs, joined, js = [], "", 0
            for t in g:
                segs.append((js, t.bs, len(t.body)))
                joined += t.body
                js += len(t.body)
            res = _classify(ext, joined, _prefix(text, g[0].qs), date_fns, moment)
            if res:
                for rule, msg, fixed, err, lo, hi in res:
                    emit(segs, joined, fixed, rule, msg, err, lo or 0, hi)
                continue
        for t in g:
            for rule, msg, fixed, err, lo, hi in _classify(ext, t.body, _prefix(text, t.qs), date_fns, moment):
                emit([(0, t.bs, len(t.body))], t.body, fixed, rule, msg, err, lo or 0, hi)

    if ext in SQL_EXT:
        for m in re.finditer(r"'([^'\n]*)'", text):
            if sql_week_year(m.group(1)) and len(m.group(1)) < 4000:
                emit([(0, m.start(1), len(m.group(1)))], m.group(1), re.sub("(?i)IYYY", "YYYY", m.group(1)),
                     "WY006-sql-IYYY", "IYYY is the ISO week-numbering year. Use YYYY.", True)
    findings.sort(key=lambda f: (f.line, f.col))
    return findings


def iter_files(paths, exclude=()):
    import fnmatch

    def skipped(p):
        rel = p.replace(os.sep, "/")
        return any(fnmatch.fnmatch(rel, g) or fnmatch.fnmatch(rel, "*/" + g) for g in exclude)

    for root in paths:
        if os.path.isfile(root):
            yield root
            continue
        for d, dirs, files in os.walk(root):
            dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS and not x.endswith(".egg-info"))
            for f in sorted(files):
                p = os.path.join(d, f)
                if os.path.splitext(f)[1] in ALL_EXT and not skipped(p):
                    yield p


def scan_paths(paths, exclude=()) -> list:
    out = []
    for p in iter_files(paths, exclude):
        try:
            if os.path.getsize(p) > MAX_BYTES:
                continue
            with open(p, "rb") as fh:
                data = fh.read()
        except OSError:
            continue
        if b"\0" in data[:4096]:
            continue
        out.extend(scan_text(data.decode("utf-8", "surrogateescape"), p))
    return out


def apply_fixes(findings, include_warnings: bool = False) -> int:
    """Rewrite flagged patterns in place and return how many findings were fixed.

    By default only high-confidence **errors** (patterns passed to a real date-formatter call) are
    rewritten; warnings (help text, placeholders, plain variables) are left alone unless
    include_warnings=True, because a warning may be documentation or a deliberate string."""
    by_file = {}
    for f in findings:
        if f.severity != "error" and not include_warnings:
            continue
        if f._edits and not f.path.endswith(".ipynb"):
            by_file.setdefault(f.path, []).append(f)
    changed = 0
    for path, fs in by_file.items():
        with open(path, "rb") as fh:
            text = fh.read().decode("utf-8", "surrogateescape")
        chars = list(text)
        for f in fs:
            if all(a < len(chars) and chars[a] == o for a, o, _ in f._edits):
                for a, _, n in f._edits:
                    chars[a] = n
                changed += 1
        with open(path, "wb") as fh:
            fh.write("".join(chars).encode("utf-8", "surrogateescape"))
    return changed


def _sarif_uri(path: str) -> str:
    """Relative URI when possible; the path as given (POSIX slashes) when it is on another drive (Windows)."""
    try:
        return os.path.relpath(path).replace(os.sep, "/")
    except ValueError:
        return Path(path).as_posix()


def to_sarif(findings) -> dict:
    rules = sorted({f.rule for f in findings})
    return {
        "version": "2.1.0",
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "runs": [{
            "tool": {"driver": {"name": "weekyear-check", "version": __version__,
                                "informationUri": "https://github.com/ysskrishna/weekyear-check",
                                "rules": [{"id": r, "shortDescription": {"text": r}} for r in rules]}},
            "results": [{
                "ruleId": f.rule, "level": f.severity,
                "message": {"text": f"{f.message} Pattern: {f.literal}"},
                "locations": [{"physicalLocation": {
                    "artifactLocation": {"uri": _sarif_uri(f.path)},
                    "region": {"startLine": f.line, "startColumn": f.col}}}],
            } for f in findings],
        }],
    }
