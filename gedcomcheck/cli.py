"""Command line interface for gedcomcheck."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional, Sequence

from .parser import GedcomInputError
from .render import render_json, render_text
from .rules import check_bytes
from .version import __version__


def _reconfigure_streams() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gedcomcheck",
        description="GEDCOM 5.5.1/7 常用结构的离线静态体检（不做家谱推断，不认证完整规范，不解 ANSEL）。",
    )
    parser.add_argument(
        "path",
        nargs="?",
        default="-",
        help="文本 .ged/.gedcom 文件路径；省略或 - 表示从 stdin 读取",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="输出机器可读 JSON（含 summary 与 findings）",
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    _reconfigure_streams()
    parser = build_parser()
    args = parser.parse_args(argv)

    source = "<stdin>" if args.path == "-" else args.path
    try:
        if args.path == "-":
            data = sys.stdin.buffer.read()
        else:
            data = Path(args.path).read_bytes()
        report = check_bytes(data, source=source)
    except GedcomInputError as exc:
        sys.stderr.write(f"gedcomcheck: 输入错误：{exc}\n")
        return 2
    except OSError as exc:
        sys.stderr.write(f"gedcomcheck: 读取失败：{exc}\n")
        return 2

    output = render_json(report) if args.json else render_text(report)
    sys.stdout.write(output + "\n")
    return report.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
