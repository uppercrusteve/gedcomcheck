"""gedcomcheck: zero-dependency static health checks for text GEDCOM files."""

from .model import Finding, Report, Summary
from .parser import Entry, GedcomInputError
from .render import render_json, render_text
from .rules import check_bytes, check_file, check_text
from .version import __version__

__all__ = [
    "__version__",
    "Finding",
    "Summary",
    "Report",
    "Entry",
    "GedcomInputError",
    "check_text",
    "check_bytes",
    "check_file",
    "render_text",
    "render_json",
]
