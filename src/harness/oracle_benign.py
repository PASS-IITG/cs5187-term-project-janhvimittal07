"""Shared by the DuckDB and PostgreSQL oracle triage (no third-party imports: runs under any python)."""
from __future__ import annotations


# ---- triage helpers: reasons a reproducible TLP / NoREC difference is not (yet) evidence of a bug ----------------------------
import re as _re

ORDER_DEP = _re.compile(r"\b(row_number|ntile|first_value|last_value|nth_value|lag|lead|first|last|any_value|arg_min|arg_max|"
                        r"min_by|max_by|string_agg|array_agg|list|group_concat|listagg)\s*\(|\blimit\b|\boffset\b|\bfetch\s+first\b|"
                        r"\bdistinct\s+on\b|\btablesample\b|\busing\s+sample\b", _re.I)
_PICKS = _re.compile(r"\b(distinct|group\s+by|union|intersect|except)\b", _re.I)
_TO_TEXT = _re.compile(r"::\s*(text|varchar|char|string)\b|\bas\s+(text|varchar|string)\b|\bconcat(_ws)?\s*\(|\|\||\bto_char\s*\(|"
                       r"\bformat\s*\(|\bprintf\s*\(", _re.I)
_EQ_BUT_DIFFERENT = _re.compile(r"'-0(\.0*)?'|-0\.0\b|\bround\s*\(|\b(numeric|decimal|jsonb?|float[48]?|double|real)\b", _re.I)
_NEG0 = _re.compile(r"(?<![\w.])-(0(?:\.0*)?(?:e[+-]?\d+)?)(?![\w.])", _re.I)
_TRAIL = _re.compile(r"(\d)\.(\d*?)0+(?![\d])")


_BPCHAR = _re.compile(r"\b(char|character|bpchar)\s*(\(|\b(?!\s+varying))", _re.I)


def _same_unpadded(res: list) -> bool:
    """the result sets agree once trailing blanks inside quoted values are removed (TLP: whole vs parts; else pairwise)"""
    unpad = lambda rows: sorted(_re.sub(r" +'", "'", str(x)) for x in rows)  # noqa: E731
    if len(res) >= 3:                                   # TLP: whole, parts...
        return unpad(res[0][1]) == unpad([x for _, v in res[1:] for x in v])
    return unpad(res[0][1]) == unpad(res[1][1])


def canon(v: str) -> str:
    """Erase differences between values that compare EQUAL but print differently (-0 / 0, 4 / 4.0 / 4.00)."""
    v = _NEG0.sub(r"\1", v)
    v = _TRAIL.sub(lambda m: m.group(1) + ("." + m.group(2) if m.group(2) else ""), v)
    return v


def benign_reason(kind: str, res: list, sqls: list[str], setup: str = "") -> str | None:
    """res: [[status, rows-as-strings], ...] for the variants (TLP: whole, parts...; NoREC: opt, ref).
    Returns why the difference may be legitimate, else None. Such hits are kept as low_priority, not dropped: the
    -0.0 / 0.0 merge (duckdb #28566) and row_number() rewrites (#27811) are real bugs that look exactly like this."""
    if ORDER_DEP.search(" ".join(sqls)):
        return "order-dependent query (row_number/first/LIMIT/... over possibly tied keys): any answer among ties is legal"
    if _PICKS.search(" ".join(sqls)) and _TO_TEXT.search(" ".join(sqls)) and _EQ_BUT_DIFFERENT.search(setup or ""):
        return "representation: DISTINCT/GROUP BY/set operation picks one of several equal values (-0/0, 4/4.00) and the " \
               "query turns it into text, so which one is printed (and grouped) is legally plan-dependent"
    if _PICKS.search(" ".join(sqls)) and _BPCHAR.search((setup or "") + " " + " ".join(sqls)) and res and len(res) >= 2 \
            and all(st == "ok" for st, _ in res) and _same_unpadded(res):
        return "representation: char(n) / bpchar ignores trailing spaces, so DISTINCT/GROUP BY/UNION may keep 'a' or 'a  ' " \
               "(equal values that print differently): which one is legally plan-dependent"
    if kind == "tlp_diff" and res and all(st == "ok" for st, _ in res):
        whole = sorted(canon(x) for x in res[0][1])
        parts = sorted(canon(x) for _, v in res[1:] for x in v)
        if whole == parts:
            return "representation: only values that are equal but print differently differ (-0/0, 4/4.00); a group or " \
                   "DISTINCT may keep either one"
    return None
