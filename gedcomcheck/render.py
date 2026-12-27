"""Human-readable Chinese report and stable JSON rendering."""

from __future__ import annotations

import json

from .model import Report

SEVERITY_LABELS = {"high": "高", "medium": "中", "low": "低", "info": "提示"}


def render_json(report: Report) -> str:
    return json.dumps(report.to_dict(), ensure_ascii=False, indent=2)


def render_text(report: Report) -> str:
    counts = report.severity_counts()
    summary = report.summary
    lines: list[str] = []
    lines.append("GEDCOM 静态体检报告")
    lines.append(f"来源：{report.source}")
    if report.exit_code == 1:
        lines.append(
            "结论：存在 high/medium 问题（退出码 1）；"
            f"共 {len(report.findings)} 条发现（高 {counts['high']} / 中 {counts['medium']} / 低 {counts['low']} / 提示 {counts['info']}）。"
        )
    else:
        lines.append(
            "结论：未发现 high/medium 问题（退出码 0）；"
            f"共 {len(report.findings)} 条发现（高 {counts['high']} / 中 {counts['medium']} / 低 {counts['low']} / 提示 {counts['info']}）。"
        )
    lines.append(
        "概览："
        f"记录 {summary.records} 条（个体 {summary.individuals} / 家庭 {summary.families} / 来源 {summary.sources} / 其他 {summary.other}）"
        f"｜已定义 xref {summary.defined_xrefs} 个"
        f"｜指针引用已解析 {summary.resolved_refs} / 未解析 {summary.unresolved_refs}"
        f"｜最大层级 {summary.max_depth}"
        f"｜物理行 {summary.lines}"
    )
    lines.append(
        "说明：高=结构错误，中=质量问题警告；二者均使退出码为 1，低/提示不影响退出码。"
    )
    lines.append("")
    if not report.findings:
        lines.append("未发现任何问题。")
    else:
        lines.append("发现：")
        for finding in report.findings:
            label = SEVERITY_LABELS.get(finding.severity, finding.severity)
            record = finding.record if finding.record is not None else "-"
            tag = finding.tag if finding.tag is not None else "-"
            lines.append(
                f"  [{label}] {finding.code} 第{finding.line}行 记录={record} 标签={tag}"
            )
            lines.append(f"        {finding.message}")
            lines.append(f"        → 建议：{finding.suggestion}")
    lines.append("")
    lines.append(
        "边界：本报告只是 GEDCOM 5.5.1/7 常用结构的静态启发式体检，不是完整规范认证；"
        "不做家谱推断/亲缘推导，仅接受 UTF-8/UTF-8-BOM 文本，不解码 ANSEL；"
        "日期检查不验证全部历法。"
    )
    return "\n".join(lines)
