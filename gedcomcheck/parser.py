"""Line-level GEDCOM parsing and UTF-8 byte decoding.

The parser deliberately accepts only text GEDCOM. It does not transcode
ANSEL/Latin-1/UTF-16 and never raises on a malformed line: syntax issues are
attached to the parsed entry so the rule engine can keep scanning.
"""

from __future__ import annotations

import codecs
import re
from dataclasses import dataclass, field
from typing import Optional

XREF_RE = re.compile(r"@[^\s@]+@")
TAG_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
LEVEL_RE = re.compile(r"\d+")
NEG_LEVEL_RE = re.compile(r"-\d+")
_TOKEN_RE = re.compile(r"(\S+)(?:[ \t]+(.*))?$")


class GedcomInputError(ValueError):
    """Unreadable, empty, binary, or non-UTF-8 input (CLI exit code 2)."""


@dataclass
class SyntaxIssue:
    code: str
    severity: str
    message: str
    suggestion: str
    tag: Optional[str] = None


@dataclass
class Entry:
    line_no: int
    raw: str
    level: Optional[int] = None
    xref: Optional[str] = None
    xref_valid: bool = False
    tag: Optional[str] = None
    tag_valid: bool = False
    value: str = ""
    is_blank: bool = False
    record: Optional[str] = None
    issues: list[SyntaxIssue] = field(default_factory=list)


def decode_bytes(data: bytes) -> str:
    """Decode strict UTF-8, optionally with a leading UTF-8 BOM."""
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        raise GedcomInputError(
            "检测到 UTF-16 BOM；仅支持 UTF-8 / UTF-8-BOM 文本，本工具不做转码"
        )
    body = data[len(codecs.BOM_UTF8) :] if data.startswith(codecs.BOM_UTF8) else data
    if b"\x00" in body:
        raise GedcomInputError(
            "输入包含 NUL 字节，疑似二进制或 UTF-16；仅支持 UTF-8 / UTF-8-BOM 文本"
        )
    try:
        return body.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise GedcomInputError(
            "不是有效的 UTF-8 文本（常见原因是 ANSEL、Latin-1 等旧编码；本工具只体检、不转码）"
        ) from exc


def _looks_like_xref(token: str) -> bool:
    return token.startswith("@") or token.endswith("@")


def parse_entry(raw: str, line_no: int) -> Entry:
    """Parse one physical line into an Entry, collecting non-fatal syntax issues."""
    entry = Entry(line_no=line_no, raw=raw)
    if raw.strip() == "":
        entry.is_blank = True
        entry.issues.append(
            SyntaxIssue(
                "EMPTY_LINE",
                "low",
                "存在空行或仅含空白的行；GEDCOM 逻辑行通常不应为空。",
                "删除空行，或确认它只是导出工具产生的排版噪声。",
            )
        )
        return entry

    work = raw.rstrip()
    if work[:1].isspace():
        work = work.lstrip()
        entry.issues.append(
            SyntaxIssue(
                "LEADING_WHITESPACE",
                "low",
                "行首存在多余空白；标准 GEDCOM 行应从 level 数字直接开始。",
                "删除行首空白；本工具仍会继续解析该行。",
            )
        )

    first = _TOKEN_RE.match(work)
    assert first is not None
    level_token = first.group(1)
    rest = first.group(2) or ""

    if NEG_LEVEL_RE.fullmatch(level_token):
        entry.issues.append(
            SyntaxIssue(
                "NEGATIVE_LEVEL",
                "high",
                f"level 不能为负数（实际为 {level_token}）。",
                "将 level 改为从 0 开始的非负整数；顶层记录应为 0。",
            )
        )
        # Keep scanning the remainder for tag context, but level stays invalid.
    elif LEVEL_RE.fullmatch(level_token):
        entry.level = int(level_token)
    else:
        entry.issues.append(
            SyntaxIssue(
                "MALFORMED_LINE",
                "high",
                f"行首 level 非法：{level_token!r}；每行应以非负整数 level 开始（level [xref] tag [value]）。",
                "修正该行格式，或把非 GEDCOM 文本移出文件。",
            )
        )
        return entry

    if rest == "":
        entry.issues.append(
            SyntaxIssue(
                "MALFORMED_LINE",
                "high",
                "该行只有 level，缺少 tag。",
                "补充 GEDCOM 标签（如 NAME、DATE、TRLR）或删除残缺行。",
            )
        )
        return entry

    second = _TOKEN_RE.match(rest)
    assert second is not None
    token2 = second.group(1)
    tail = second.group(2) or ""

    if _looks_like_xref(token2):
        entry.xref = token2
        if XREF_RE.fullmatch(token2):
            entry.xref_valid = True
        else:
            entry.issues.append(
                SyntaxIssue(
                    "INVALID_XREF",
                    "high",
                    f"xref 形式非法：{token2!r}；应为 @...@，@ 之间至少有一个非空白字符且不能再含 @。",
                    "改为类似 @I1@、@F1@ 的非空唯一标识，并检查两端的 @。",
                )
            )
        if tail == "":
            entry.issues.append(
                SyntaxIssue(
                    "MALFORMED_LINE",
                    "high",
                    "xref 之后缺少 tag。",
                    "在该 xref 后补充记录类型（如 INDI、FAM、SOUR），或删除残缺行。",
                )
            )
            entry.xref_valid = False
            return entry
        third = _TOKEN_RE.match(tail)
        assert third is not None
        tag_token = third.group(1)
        entry.value = third.group(2) or ""
    else:
        tag_token = token2
        entry.value = tail

    if TAG_RE.fullmatch(tag_token):
        entry.tag = tag_token
        entry.tag_valid = True
    else:
        entry.tag = tag_token
        entry.issues.append(
            SyntaxIssue(
                "MALFORMED_LINE",
                "high",
                f"tag 非法：{tag_token!r}；tag 应为字母/下划线开头的字母数字下划线串（如 INDI、_MYTAG）。",
                "修正标签拼写；私有扩展请使用 _ 开头的自定义标签。",
            )
        )
    return entry


def parse_entries(text: str) -> list[Entry]:
    """Split text into physical lines and parse each without stopping on errors."""
    lines = text.splitlines()
    return [parse_entry(raw, idx) for idx, raw in enumerate(lines, start=1)]
