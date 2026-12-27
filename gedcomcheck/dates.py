"""Heuristic date validation for GEDCOM DATE values.

This is intentionally small: common Gregorian day/month/year forms, the usual
qualifier prefixes and BET ... AND ... ranges. It is not a calendar engine and
does not validate every GEDCOM date form or every calendar.
"""

from __future__ import annotations

import re

MONTH_LENGTHS = {
    "JAN": 31,
    "FEB": 29,
    "MAR": 31,
    "APR": 30,
    "MAY": 31,
    "JUN": 30,
    "JUL": 31,
    "AUG": 31,
    "SEP": 30,
    "OCT": 31,
    "NOV": 30,
    "DEC": 31,
}
PREFIXES = ("ABT", "BEF", "AFT", "EST", "CAL", "INT")
YEAR_RE = re.compile(r"\d{1,4}")
DAY_RE = re.compile(r"\d{1,2}")
_INT_PHRASE_RE = re.compile(r"(.+?)[ \t]*\([^()]*\)$")


def _is_leap(year: int) -> bool:
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def _parse_simple(text: str) -> tuple[bool, str]:
    """Validate YYYY, MON YYYY or DAY MON YYYY (single spaces)."""
    parts = text.split()
    if not parts:
        return False, "缺少日期值"
    if len(parts) == 1:
        year = parts[0]
        if not YEAR_RE.fullmatch(year):
            return False, f"无法识别日期 {text!r}，应为 日 MON YYYY、MON YYYY 或 YYYY"
        if not 1 <= int(year) <= 9999:
            return False, f"年份 {year!r} 超出本工具启发式范围 1..9999"
        return True, ""

    if len(parts) not in (2, 3):
        return False, f"无法识别日期 {text!r}，应为 日 MON YYYY、MON YYYY 或 YYYY"

    if len(parts) == 2:
        mon, year = parts
        day = None
    else:
        day, mon, year = parts
        if not DAY_RE.fullmatch(day):
            return False, f"日 {day!r} 不是 1–2 位数字"
        if not 1 <= int(day) <= 31:
            return False, f"日 {day!r} 超出 1..31 的范围"
    mon_u = mon.upper()
    if mon_u not in MONTH_LENGTHS:
        return False, f"无法识别的月份 {mon!r}，英文月份应为 JAN–DEC"
    if not YEAR_RE.fullmatch(year):
        return False, f"年份 {year!r} 不是 1–4 位数字"
    year_i = int(year)
    if not 1 <= year_i <= 9999:
        return False, f"年份 {year!r} 超出本工具启发式范围 1..9999"
    if day is not None:
        day_i = int(day)
        limit = MONTH_LENGTHS[mon_u]
        if mon_u == "FEB" and _is_leap(year_i):
            limit = 29
        elif mon_u == "FEB":
            limit = 28
        if day_i > limit:
            return False, f"{year_i} 年 {mon_u} 月最多 {limit} 天，却写了 {day_i} 日"
    return True, ""


def validate_date_value(value: str) -> tuple[bool, str]:
    """Return (ok, reason). Reason is a short Chinese explanation when invalid."""
    text = " ".join(value.split())
    if not text:
        return False, "缺少日期值"
    upper = text.upper()

    # Free-form date phrase in parentheses: accept and leave to human review.
    if text.startswith("(") and text.endswith(")") and len(text) > 2:
        return True, ""

    if upper.startswith("BET "):
        match = re.fullmatch(
            r"BET[ \t]+(.+?)[ \t]+AND[ \t]+(.+)", text, flags=re.IGNORECASE
        )
        if not match:
            return False, "BET 范围应写成 BET <日期> AND <日期>"
        ok1, reason1 = _parse_simple(match.group(1))
        if not ok1:
            return False, f"BET 起始日期无效：{reason1}"
        ok2, reason2 = _parse_simple(match.group(2))
        if not ok2:
            return False, f"BET 结束日期无效：{reason2}"
        return True, ""

    if upper.startswith("FROM "):
        match = re.fullmatch(
            r"FROM[ \t]+(.+?)[ \t]+TO[ \t]+(.+)", text, flags=re.IGNORECASE
        )
        if match:
            ok1, reason1 = _parse_simple(match.group(1))
            if not ok1:
                return False, f"FROM 起始日期无效：{reason1}"
            ok2, reason2 = _parse_simple(match.group(2))
            if not ok2:
                return False, f"FROM 结束日期无效：{reason2}"
            return True, ""
        ok, reason = _parse_simple(text[len("FROM") :].strip())
        return (True, "") if ok else (False, f"FROM 日期无效：{reason}")

    if upper.startswith("TO "):
        ok, reason = _parse_simple(text[len("TO") :].strip())
        return (True, "") if ok else (False, f"TO 日期无效：{reason}")

    for prefix in PREFIXES:
        if upper == prefix:
            return False, f"{prefix} 后缺少日期"
        if upper.startswith(prefix + " "):
            rest = text[len(prefix) :].strip()
            if prefix == "INT":
                cleaned = _INT_PHRASE_RE.fullmatch(rest)
                if cleaned:
                    rest = cleaned.group(1).strip()
            ok, reason = _parse_simple(rest)
            return (True, "") if ok else (False, f"{prefix} 修饰的日期无效：{reason}")

    return _parse_simple(text)
