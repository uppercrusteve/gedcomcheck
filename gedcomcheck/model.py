"""Data model for a gedcomcheck report."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from .version import __version__

SEVERITIES = ("high", "medium", "low", "info")
SEVERITY_RANK = {name: idx for idx, name in enumerate(SEVERITIES)}


@dataclass(frozen=True)
class Finding:
    """One static finding. ``record`` may be None for file-level issues."""

    code: str
    severity: str
    line: int
    record: Optional[str]
    tag: Optional[str]
    message: str
    suggestion: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "line": self.line,
            "record": self.record,
            "tag": self.tag,
            "message": self.message,
            "suggestion": self.suggestion,
        }


@dataclass
class Summary:
    """Machine-readable counters. ``other`` closes the record arithmetic."""

    records: int = 0
    individuals: int = 0
    families: int = 0
    sources: int = 0
    other: int = 0
    defined_xrefs: int = 0
    resolved_refs: int = 0
    unresolved_refs: int = 0
    max_depth: int = 0
    lines: int = 0

    def to_dict(self) -> dict[str, int]:
        return {
            "records": self.records,
            "individuals": self.individuals,
            "families": self.families,
            "sources": self.sources,
            "other": self.other,
            "defined_xrefs": self.defined_xrefs,
            "resolved_refs": self.resolved_refs,
            "unresolved_refs": self.unresolved_refs,
            "max_depth": self.max_depth,
            "lines": self.lines,
        }


@dataclass
class Report:
    """Result of checking one GEDCOM text."""

    source: str
    findings: list[Finding] = field(default_factory=list)
    summary: Summary = field(default_factory=Summary)
    tool: str = "gedcomcheck"
    version: str = __version__

    @property
    def exit_code(self) -> int:
        """0 when only low/info findings exist, 1 when high/medium exist."""
        return 1 if any(f.severity in ("high", "medium") for f in self.findings) else 0

    def severity_counts(self) -> dict[str, int]:
        counts = {name: 0 for name in SEVERITIES}
        for finding in self.findings:
            counts[finding.severity] = counts.get(finding.severity, 0) + 1
        return counts

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool": self.tool,
            "version": self.version,
            "source": self.source,
            "exit_code": self.exit_code,
            "summary": self.summary.to_dict(),
            "findings": [f.to_dict() for f in self.findings],
            "limitations": [
                "静态启发式体检，不是完整 GEDCOM 5.5.1/7 规范认证。",
                "不做家谱推断、亲缘关系推导或同名人物合并。",
                "仅支持 UTF-8 / UTF-8-BOM 文本；不解码 ANSEL、Latin-1、UTF-16 等编码。",
                "DATE 仅做常见公历写法的启发式检查，不验证全部历法或所有日期形式。",
            ],
        }
