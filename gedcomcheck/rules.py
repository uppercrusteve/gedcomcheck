"""Static GEDCOM health rules for gedcomcheck.

Deliberately a heuristic, dependency-free checker for common GEDCOM 5.5.1/7
structures. It never infers genealogy, merges people, or certifies conformance.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Union

from .dates import validate_date_value
from .model import SEVERITY_RANK, Finding, Report, Summary
from .parser import (
    XREF_RE,
    Entry,
    GedcomInputError,
    decode_bytes,
    parse_entries,
)

# Record-level types recognised for statistics. The task contract names nine;
# SUBN (5.5.1) and SNOTE (7.x) are accepted as known compatibility extras.
RECORD_TYPES = frozenset(
    {
        "HEAD",
        "TRLR",
        "INDI",
        "FAM",
        "SOUR",
        "NOTE",
        "SNOTE",
        "REPO",
        "OBJE",
        "SUBM",
        "SUBN",
    }
)

# Common nested tags in GEDCOM 5.5.1 / 7.x. A non-underscore tag outside this
# list gets a heuristic "uncommon tag" warning, never a hard parse error.
STANDARD_TAGS = frozenset(
    {
        # header / submitter / repository / source
        "SOUR",
        "VERS",
        "NAME",
        "CORP",
        "ADDR",
        "ADR1",
        "ADR2",
        "ADR3",
        "CITY",
        "STAE",
        "POST",
        "CTRY",
        "PHON",
        "EMAIL",
        "FAX",
        "WWW",
        "GEDC",
        "FORM",
        "CHAR",
        "LANG",
        "PLAC",
        "MEDI",
        "FILE",
        "TRAN",
        "MIME",
        "DEST",
        "DATE",
        "TIME",
        "SUBM",
        "SUBN",
        "COPR",
        "PUBL",
        "BIBL",
        "AUTH",
        "TITL",
        "ABBR",
        "TEXT",
        "DATA",
        "CALN",
        "QUAY",
        "REPO",
        "NOTE",
        "SNOTE",
        "CONT",
        "CONC",
        "OBJE",
        "BLOB",
        "SCHMA",
        "TAG",
        "EXT",
        "CREA",
        "CHAN",
        "CHANGE",
        "EXID",
        "UID",
        "PHRASE",
        "ENUM",
        "MIME",
        "LOC",
        # name structures
        "NPFX",
        "GIVN",
        "NICK",
        "SPFX",
        "SURN",
        "NSFX",
        "ROMN",
        "FONE",
        # individual events, attributes and facts
        "SEX",
        "BIRT",
        "DEAT",
        "BURI",
        "CREM",
        "BAPM",
        "BARM",
        "BASM",
        "BLES",
        "CHR",
        "CHRA",
        "ADOP",
        "CONF",
        "FCOM",
        "ORDN",
        "NATU",
        "EMIG",
        "IMMI",
        "CENS",
        "PROB",
        "WILL",
        "GRAD",
        "RETI",
        "EVEN",
        "CAST",
        "DSCR",
        "EDUC",
        "IDNO",
        "NATI",
        "NCHI",
        "NMR",
        "OCCU",
        "PROP",
        "RELI",
        "RESI",
        "SSN",
        "FACT",
        "RESN",
        "BAPL",
        "CONL",
        "ENDL",
        "SLGC",
        "SLGS",
        "TEMP",
        "STAT",
        # family events and links (also pointer tags handled below)
        "HUSB",
        "WIFE",
        "CHIL",
        "MARR",
        "DIV",
        "DIVF",
        "ENGA",
        "MARB",
        "MARC",
        "MARL",
        "MARS",
        "ANUL",
        "FAMC",
        "FAMS",
        "ANCI",
        "DESI",
        "ASSO",
        "ALIA",
        # citations and multimedia details
        "PAGE",
        "ROLE",
        "RELA",
        "REFN",
        "RIN",
        "RFN",
        "AFN",
        "VALUE",
        "TYPE",
        "QUAY",
        "CROP",
        "TOP",
        "LEFT",
        "HEIGHT",
        "WIDTH",
        "SDATE",
        "NO",
        "PEDI",
        "ADDR",
    }
)

# Tags whose value is required to be an @xref@ pointer.
MANDATORY_POINTER_TAGS = frozenset(
    {
        "HUSB",
        "WIFE",
        "CHIL",
        "SUBM",
        "ANCI",
        "DESI",
        "ASSO",
        "ALIA",
        "FAMC",
        "FAMS",
        "REPO",
    }
)
# Tags that are pointers only when the value has pointer shape; plain text is
# legal inline notes / source descriptions / embedded objects.
OPTIONAL_POINTER_TAGS = frozenset({"SOUR", "NOTE", "OBJE"})
POINTER_TAGS = MANDATORY_POINTER_TAGS | OPTIONAL_POINTER_TAGS

# Type checks that are unambiguous for this heuristic. ANCI/DESI are checked
# for existence only because their target semantics vary across dialects.
EXPECTED_TARGET = {
    "HUSB": "INDI",
    "WIFE": "INDI",
    "CHIL": "INDI",
    "FAMC": "FAM",
    "FAMS": "FAM",
    "ALIA": "INDI",
    "ASSO": "INDI",
    "SUBM": "SUBM",
    "SOUR": "SOUR",
    "NOTE": "NOTE",
    "OBJE": "OBJE",
    "REPO": "REPO",
}

# Conservative cardinality heuristic: repeated occurrences in one record get a
# warning. Pointer tags (HUSB/WIFE/CHIL/FAMC/FAMS/SOUR/NOTE/OBJE/REPO/...) and
# repeatable tags such as NAME are intentionally excluded.
SINGLE_TAGS_BY_RECORD = {
    "INDI": frozenset({"SEX", "BIRT", "DEAT", "BURI", "CREM"}),
    "FAM": frozenset(
        {"MARR", "DIV", "DIVF", "ENGA", "MARB", "MARC", "MARL", "MARS", "ANUL"}
    ),
}


def _record_label(entry: Entry) -> Optional[str]:
    if entry.xref and entry.xref_valid:
        return entry.xref
    if entry.tag and entry.tag_valid:
        return entry.tag
    return None


def check_text(text: str, source: str = "<memory>") -> Report:
    """Check decoded GEDCOM text and return a Report.

    Raises GedcomInputError for empty/whitespace-only input or NUL bytes.
    """
    if text.startswith("\ufeff"):
        text = text[1:]
    if not text.strip():
        raise GedcomInputError("输入为空（至少需要 0 HEAD 与 0 TRLR 才能体检）")
    if "\x00" in text:
        raise GedcomInputError(
            "输入包含 NUL 字符，疑似二进制或 UTF-16；仅支持 UTF-8 / UTF-8-BOM 文本"
        )

    entries = parse_entries(text)
    findings: list[Finding] = []

    def add(
        code: str,
        severity: str,
        line: int,
        record: Optional[str],
        tag: Optional[str],
        message: str,
        suggestion: str,
    ) -> None:
        findings.append(Finding(code, severity, line, record, tag, message, suggestion))

    # Attach each entry to its enclosing top-level record and emit syntax issues.
    current_record: Optional[str] = None
    for entry in entries:
        if entry.level == 0:
            current_record = _record_label(entry)
            entry.record = current_record
        else:
            entry.record = current_record
    for entry in entries:
        for issue in entry.issues:
            add(
                issue.code,
                issue.severity,
                entry.line_no,
                entry.record,
                issue.tag if issue.tag is not None else entry.tag,
                issue.message,
                issue.suggestion,
            )

    # Level numeric rules: first logical line level 0, no rise greater than +1.
    prev_level: Optional[int] = None
    seen_valid_level = False
    for entry in entries:
        if entry.level is None:
            continue
        if not seen_valid_level:
            seen_valid_level = True
            if entry.level != 0:
                add(
                    "FIRST_LINE_NOT_LEVEL0",
                    "high",
                    entry.line_no,
                    entry.record,
                    entry.tag,
                    f"首个有效逻辑行的 level 应为 0，实际为 {entry.level}。",
                    "确保文件以 0 HEAD 开始；修正首行 level，或把孤立子行放回所属记录。",
                )
        elif entry.level > prev_level + 1:  # type: ignore[operator]
            add(
                "LEVEL_JUMP",
                "high",
                entry.line_no,
                entry.record,
                entry.tag,
                f"level 从上一行的 {prev_level} 跳到 {entry.level}，单行最多只能上升 1 级。",
                "补齐中间层级，或把本行 level 改为不超过上一行 level + 1。",
            )
        prev_level = entry.level

    max_depth = max((e.level for e in entries if e.level is not None), default=0)
    tops = [e for e in entries if e.level == 0]

    # HEAD: exactly one and first top-level record.
    heads = [e for e in tops if e.tag == "HEAD"]
    if not heads:
        first_line = entries[0].line_no if entries else 1
        add(
            "MISSING_HEAD",
            "high",
            first_line,
            None,
            "HEAD",
            "缺少 HEAD 顶层记录；文件应以唯一的 0 HEAD 记录开头。",
            "在文件首行添加 0 HEAD 以及必要的 GEDC/CHAR 等头部子结构。",
        )
    else:
        if tops and tops[0].tag != "HEAD":
            add(
                "HEAD_NOT_FIRST",
                "high",
                tops[0].line_no,
                tops[0].record,
                "HEAD",
                f"首个顶层记录应为 HEAD，实际为 {tops[0].tag or '无法识别的记录'}。",
                "把唯一的 HEAD 记录移到所有其他顶层记录之前。",
            )
        for duplicate in heads[1:]:
            add(
                "DUPLICATE_HEAD",
                "high",
                duplicate.line_no,
                duplicate.record,
                "HEAD",
                f"HEAD 记录重复（首次出现在第 {heads[0].line_no} 行）；顶层必须仅有一个 HEAD。",
                "删除多余的 HEAD 记录，只保留文件开头的一个。",
            )

    # TRLR: exactly one, last top-level record, nothing non-blank after it.
    trlrs = [e for e in tops if e.tag == "TRLR"]
    if not trlrs:
        last_line = entries[-1].line_no if entries else 1
        add(
            "MISSING_TRLR",
            "high",
            last_line,
            None,
            "TRLR",
            "缺少 TRLR 顶层记录；文件应以唯一的 0 TRLR 记录结束。",
            "在文件末尾添加 0 TRLR；不要在其后保留其他记录或子行。",
        )
    else:
        first_trlr = trlrs[0]
        for duplicate in trlrs[1:]:
            add(
                "DUPLICATE_TRLR",
                "high",
                duplicate.line_no,
                duplicate.record,
                "TRLR",
                f"TRLR 记录重复（首次出现在第 {first_trlr.line_no} 行）；顶层必须仅有一个 TRLR。",
                "只保留文件末尾的一个 TRLR，删除多余结尾记录。",
            )
        start_idx = entries.index(first_trlr)
        for entry in entries[start_idx + 1 :]:
            if entry.is_blank:
                continue
            if entry.level == 0 and entry.tag == "TRLR":
                continue
            add(
                "CONTENT_AFTER_TRLR",
                "high",
                entry.line_no,
                entry.record,
                entry.tag,
                f"TRLR（第 {first_trlr.line_no} 行）之后仍存在非空内容；TRLR 必须是最后一个顶层记录。",
                "把该内容移回 TRLR 之前的所属记录，或删除 TRLR 后的残留文本。",
            )

    # xref definitions: valid form, globally unique.
    xref_defs: dict[str, Entry] = {}
    for entry in entries:
        if not (entry.xref and entry.xref_valid and entry.tag_valid and entry.tag):
            continue
        if entry.xref in xref_defs:
            first = xref_defs[entry.xref]
            add(
                "DUPLICATE_XREF",
                "high",
                entry.line_no,
                entry.record,
                entry.tag,
                f"xref {entry.xref} 重复定义（首次定义在第 {first.line_no} 行）；xref 必须全局唯一。",
                "为每条记录分配不同的 @...@ 标识，并同步修正指向旧标识的引用。",
            )
        else:
            xref_defs[entry.xref] = entry

    # Pointer resolution and target type checks.
    resolved_refs = 0
    unresolved_refs = 0
    for entry in entries:
        # Level-0 lines define records (e.g. 0 @R1@ REPO); pointer validation
        # applies to nested lines that reference those records.
        if entry.level is None or entry.level == 0:
            continue
        if not (entry.tag_valid and entry.tag in POINTER_TAGS):
            continue
        tag = entry.tag
        value = entry.value.strip()
        if tag in OPTIONAL_POINTER_TAGS:
            # Plain values are inline note text / HEAD source text / embedded object.
            if not value or not (value.startswith("@") or value.endswith("@")):
                continue
        if not value or not XREF_RE.fullmatch(value):
            unresolved_refs += 1
            add(
                "MALFORMED_POINTER",
                "medium",
                entry.line_no,
                entry.record,
                tag,
                f"{tag} 需要 @...@ 形式的指针，当前值 {value!r} 为空或格式非法。",
                "改为指向已定义记录的 @...@ 引用（如 @I1@），并检查 @ 是否成对、是否混入多余文本。",
            )
            continue
        target_def = xref_defs.get(value)
        if target_def is None:
            unresolved_refs += 1
            add(
                "DANGLING_REFERENCE",
                "medium",
                entry.line_no,
                entry.record,
                tag,
                f"{tag} 引用了未定义的 xref {value}（悬空引用）。",
                "确认目标记录是否缺失或 xref 大小写/拼写不一致；补全目标记录或修正引用。",
            )
            continue
        resolved_refs += 1
        expected = EXPECTED_TARGET.get(tag)
        actual = (target_def.tag or "").upper() if target_def.tag_valid else ""
        if expected is not None and actual != expected:
            add(
                "REFERENCE_TYPE_MISMATCH",
                "medium",
                entry.line_no,
                entry.record,
                tag,
                f"{tag} 应指向 {expected} 记录，但 {value} 指向的是 {actual or '未知类型'} 记录。",
                f"把 {tag} 改为指向 {expected} 记录，或修正被引用记录的类型。",
            )

    # Per-record substructure heuristics.
    top_positions = [idx for idx, e in enumerate(entries) if e.level == 0]
    for order, start in enumerate(top_positions):
        rec = entries[start]
        end = (
            top_positions[order + 1] if order + 1 < len(top_positions) else len(entries)
        )
        direct = [e for e in entries[start + 1 : end] if e.level == 1 and e.tag_valid]

        if rec.tag == "INDI" and not any(e.tag == "NAME" for e in direct):
            add(
                "INDI_MISSING_NAME",
                "medium",
                rec.line_no,
                rec.record,
                "NAME",
                f"INDI 记录 {rec.record or '(无 xref)'} 建议至少包含一个 1 NAME 子结构，当前未找到。",
                "补充 1 NAME <姓名>；姓名缺失不会使文件必然无法解析，但会降低可读性与交换质量。",
            )

        if rec.tag == "FAM" and not any(
            e.tag in {"HUSB", "WIFE", "CHIL"} for e in direct
        ):
            add(
                "FAM_EMPTY",
                "medium",
                rec.line_no,
                rec.record,
                "FAM",
                f"FAM 记录 {rec.record or '(无 xref)'} 未包含 HUSB/WIFE/CHIL 任一成员指针，疑似空家庭。",
                "补充至少一个成员指针（如 1 HUSB @I1@、1 WIFE @I2@ 或 1 CHIL @I3@），或删除空 FAM。",
            )

        single_tags = SINGLE_TAGS_BY_RECORD.get(rec.tag, frozenset())
        counts: dict[str, int] = {}
        for child in direct:
            if child.tag in single_tags:
                counts[child.tag] = counts.get(child.tag, 0) + 1
                if counts[child.tag] > 1:
                    add(
                        "DUPLICATE_TAG",
                        "medium",
                        child.line_no,
                        child.record,
                        child.tag,
                        f"同一 {rec.tag} 记录内第 {counts[child.tag]} 次出现通常唯一的标签 {child.tag}。",
                        "如非有意记录多个同类事件，请合并或删除重复结构；本项是启发式基数提醒，不覆盖全部规范约束。",
                    )

    # Custom tags / unknown records / uncommon standard-looking tags.
    for entry in entries:
        if entry.is_blank or not entry.tag_valid or not entry.tag:
            continue
        tag = entry.tag
        if tag.startswith("_"):
            add(
                "CUSTOM_TAG",
                "info",
                entry.line_no,
                entry.record,
                tag,
                f"识别到自定义扩展标签 {tag}，按约定放行（不视为错误）。",
                "如为有意扩展可保留；与其它工具交换前请确认对方支持该扩展。",
            )
        elif entry.level == 0:
            if tag not in RECORD_TYPES:
                add(
                    "UNKNOWN_RECORD",
                    "medium",
                    entry.line_no,
                    entry.record,
                    tag,
                    f"未知的顶层记录类型 {tag}（非 _ 开头的自定义标签）。",
                    "检查记录类型拼写；若为私有扩展请使用 _ 开头的自定义记录标签。",
                )
        elif tag not in STANDARD_TAGS:
            add(
                "UNCOMMON_TAG",
                "medium",
                entry.line_no,
                entry.record,
                tag,
                f"标签 {tag} 不在本工具的常见 GEDCOM 5.5.1/7 标签清单中。",
                "检查拼写；自定义扩展建议使用 _ 开头。本工具不认证全部标准标签，该提醒为启发式。",
            )

    # Basic DATE heuristic.
    for entry in entries:
        if entry.tag_valid and entry.tag == "DATE":
            ok, reason = validate_date_value(entry.value)
            if not ok:
                add(
                    "INVALID_DATE",
                    "medium",
                    entry.line_no,
                    entry.record,
                    "DATE",
                    f"DATE 值 {entry.value!r} 疑似无效：{reason}（启发式检查仅覆盖常见公历日期写法，不验证全部历法）",
                    "改为支持的写法，如 12 MAR 1900、MAR 1900、1900、ABT 1900、BET 1900 AND 1910；"
                    "若为特殊历法、双日期或自由文本，请人工核对。",
                )

    findings.sort(
        key=lambda f: (
            f.line,
            SEVERITY_RANK.get(f.severity, 99),
            f.code,
            f.record or "",
            f.tag or "",
        )
    )
    individuals = sum(1 for e in tops if e.tag == "INDI")
    families = sum(1 for e in tops if e.tag == "FAM")
    sources = sum(1 for e in tops if e.tag == "SOUR")
    summary = Summary(
        records=len(tops),
        individuals=individuals,
        families=families,
        sources=sources,
        other=len(tops) - individuals - families - sources,
        defined_xrefs=len(xref_defs),
        resolved_refs=resolved_refs,
        unresolved_refs=unresolved_refs,
        max_depth=max_depth,
        lines=len(entries),
    )
    return Report(source=source, findings=findings, summary=summary)


def check_bytes(data: bytes, source: str = "<memory>") -> Report:
    """Decode strict UTF-8 (optional BOM) bytes and run check_text."""
    return check_text(decode_bytes(data), source=source)


def check_file(path: Union[str, Path], source: Optional[str] = None) -> Report:
    """Read a .ged/.gedcom text file as bytes and check it.

    OSError from reading propagates to the caller; encoding/empty problems raise
    GedcomInputError. CLI maps both to exit code 2.
    """
    label = source if source is not None else str(path)
    return check_bytes(Path(path).read_bytes(), source=label)
