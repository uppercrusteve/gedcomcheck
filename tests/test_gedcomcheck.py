"""Offline unittest suite for gedcomcheck (stdlib only, no network)."""

from __future__ import annotations

import codecs
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

from gedcomcheck import __version__
from gedcomcheck import check_bytes, check_file, check_text, render_json
from gedcomcheck.cli import main
from gedcomcheck.parser import GedcomInputError, parse_entries


ROOT = Path(__file__).resolve().parents[1]

CLEAN = """0 HEAD
1 SOUR gedcomcheck-test-fixture
2 NAME Synthetic offline fixture
1 GEDC
2 VERS 5.5.1
2 FORM GEDCOM
1 CHAR UTF-8
1 SUBM @M1@
0 @I1@ INDI
1 NAME Li Lei /测试/
1 SEX M
1 BIRT
2 DATE 3 JAN 1900
1 DEAT
2 DATE 12 DEC 1975
1 NOTE @N1@
1 SOUR @S1@
1 OBJE @O1@
0 @I2@ INDI
1 NAME Wang Fang /测试/
1 SEX F
0 @I3@ INDI
1 NAME Li Jie /测试/
0 @F1@ FAM
1 HUSB @I1@
1 WIFE @I2@
1 CHIL @I3@
1 MARR
2 DATE ABT 1925
0 @F2@ FAM
1 HUSB @I1@
1 WIFE @I2@
0 @N1@ NOTE A plain synthetic note.
0 @S1@ SOUR
1 TITL 测试来源
1 REPO @R1@
0 @R1@ REPO
1 NAME 测试仓库
0 @O1@ OBJE
1 FILE example.jpg
1 FORM jpg
0 @M1@ SUBM
1 NAME 测试提交者
0 TRLR
"""


def codes_of(report):
    return {finding.code for finding in report.findings}


def first_finding(report, code):
    matches = [finding for finding in report.findings if finding.code == code]
    return matches[0] if matches else None


def run_cli(argv, stdin_bytes=b""):
    stdin = sys.stdin
    try:
        sys.stdin = type("Stdin", (), {"buffer": io.BytesIO(stdin_bytes)})()
        buf = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
            try:
                code = main(argv)
            except SystemExit as exc:
                code = exc.code if isinstance(exc.code, int) else 2
        return code, buf.getvalue(), err.getvalue()
    finally:
        sys.stdin = stdin


class TestCleanAndEncoding(unittest.TestCase):
    def test_minimal_head_trlr_is_valid(self):
        report = check_text("0 HEAD\n0 TRLR\n")
        self.assertEqual([], report.findings)
        self.assertEqual(0, report.exit_code)
        self.assertEqual(
            (2, 0, 0, 0, 2, 0),
            (
                report.summary.records,
                report.summary.individuals,
                report.summary.families,
                report.summary.sources,
                report.summary.other,
                report.summary.max_depth,
            ),
        )

    def test_clean_example_has_no_findings_and_exit_zero(self):
        report = check_text(CLEAN)
        self.assertEqual([], report.findings)
        self.assertEqual(0, report.exit_code)

    def test_utf8_bom_and_crlf_accepted(self):
        data = codecs.BOM_UTF8 + CLEAN.replace("\n", "\r\n").encode("utf-8")
        report = check_bytes(data)
        self.assertEqual([], report.findings)
        self.assertEqual(0, report.exit_code)

    def test_strict_utf8_rejects_invalid_bytes(self):
        with self.assertRaises(GedcomInputError):
            check_bytes(b"0 HEAD\n1 NAME \xb2\xe2\xca\xd4\n0 TRLR\n")

    def test_utf16_bom_rejected(self):
        data = codecs.BOM_UTF16_LE + CLEAN.encode("utf-16-le")
        with self.assertRaises(GedcomInputError):
            check_bytes(data)

    def test_empty_and_blank_input_exit_two(self):
        with self.assertRaises(GedcomInputError):
            check_text("")
        with self.assertRaises(GedcomInputError):
            check_text("   \r\n\t\n")

    def test_bom_only_input_rejected(self):
        data = codecs.BOM_UTF8 + b"\r\n"
        with self.assertRaises(GedcomInputError):
            check_bytes(data)

    def test_nul_bytes_rejected_as_binary(self):
        with self.assertRaises(GedcomInputError):
            check_bytes(b"0 HEAD\x00\n0 TRLR\n")

    def test_library_file_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.ged"
            path.write_text(CLEAN, encoding="utf-8")
            report = check_file(path)
        self.assertEqual(0, report.exit_code)
        self.assertEqual("sample.ged", Path(report.source).name)

    def test_library_missing_file_raises_oserror(self):
        with self.assertRaises(OSError):
            check_file("D:/definitely/missing/file.ged")


class TestStructureRules(unittest.TestCase):
    def test_missing_head_is_high(self):
        report = check_text("0 @I1@ INDI\n1 NAME A /B/\n0 TRLR\n")
        self.assertIn("MISSING_HEAD", codes_of(report))
        self.assertEqual("high", first_finding(report, "MISSING_HEAD").severity)
        self.assertEqual(1, report.exit_code)

    def test_head_not_first_when_head_exists_later(self):
        report = check_text("0 @I1@ INDI\n1 NAME A /B/\n0 HEAD\n0 TRLR\n")
        self.assertIn("HEAD_NOT_FIRST", codes_of(report))
        self.assertEqual("high", first_finding(report, "HEAD_NOT_FIRST").severity)
        self.assertNotIn("MISSING_HEAD", codes_of(report))

    def test_missing_trlr_is_high(self):
        report = check_text("0 HEAD\n1 CHAR UTF-8\n")
        self.assertIn("MISSING_TRLR", codes_of(report))
        self.assertEqual("high", first_finding(report, "MISSING_TRLR").severity)

    def test_duplicate_head_is_high(self):
        report = check_text("0 HEAD\n0 HEAD\n0 TRLR\n")
        self.assertIn("DUPLICATE_HEAD", codes_of(report))

    def test_duplicate_trlr_is_high(self):
        report = check_text("0 HEAD\n0 TRLR\n0 TRLR\n")
        self.assertIn("DUPLICATE_TRLR", codes_of(report))

    def test_content_after_trlr_is_high(self):
        report = check_text(
            "0 HEAD\n0 @I1@ INDI\n1 NAME A /B/\n0 TRLR\n0 @I2@ INDI\n1 NAME C /D/\n"
        )
        self.assertIn("CONTENT_AFTER_TRLR", codes_of(report))
        finding = first_finding(report, "CONTENT_AFTER_TRLR")
        self.assertEqual(5, finding.line)
        self.assertEqual("@I2@", finding.record)

    def test_first_line_level_not_zero_is_high(self):
        report = check_text("1 HEAD\n0 TRLR\n")
        self.assertIn("FIRST_LINE_NOT_LEVEL0", codes_of(report))

    def test_level_jump_is_high(self):
        report = check_text("0 HEAD\n0 @I1@ INDI\n2 NAME A /B/\n0 TRLR\n")
        self.assertIn("LEVEL_JUMP", codes_of(report))
        finding = first_finding(report, "LEVEL_JUMP")
        self.assertEqual(3, finding.line)

    def test_negative_level_is_high_and_still_scanned(self):
        report = check_text("0 HEAD\n0 @I1@ INDI\n-1 NAME A /B/\n0 TRLR\n")
        self.assertIn("NEGATIVE_LEVEL", codes_of(report))
        self.assertIn("INDI_MISSING_NAME", codes_of(report))

    def test_malformed_lines_are_high(self):
        report = check_text("0 HEAD\nbad line here\n1 123 INDI\n0 TRLR\n")
        malformed = [f for f in report.findings if f.code == "MALFORMED_LINE"]
        self.assertGreaterEqual(len(malformed), 2)
        self.assertTrue(all(f.severity == "high" for f in malformed))

    def test_empty_line_is_low_only_and_keeps_exit_zero(self):
        report = check_text("0 HEAD\n\n0 TRLR\n")
        empty = first_finding(report, "EMPTY_LINE")
        self.assertIsNotNone(empty)
        self.assertEqual("low", empty.severity)
        self.assertEqual(2, empty.line)
        self.assertEqual(0, report.exit_code)

    def test_leading_whitespace_is_low_finding(self):
        report = check_text("0 HEAD\n 1 CHAR UTF-8\n0 TRLR\n")
        ws = first_finding(report, "LEADING_WHITESPACE")
        self.assertIsNotNone(ws)
        self.assertEqual("low", ws.severity)
        self.assertEqual(0, report.exit_code)


class TestXrefAndPointers(unittest.TestCase):
    def test_duplicate_xref_is_high(self):
        report = check_text(
            "0 HEAD\n0 @I1@ INDI\n1 NAME A /B/\n0 @I1@ INDI\n1 NAME C /D/\n0 TRLR\n"
        )
        self.assertIn("DUPLICATE_XREF", codes_of(report))
        self.assertEqual("high", first_finding(report, "DUPLICATE_XREF").severity)

    def test_invalid_xref_is_high(self):
        report = check_text("0 HEAD\n0 @ INDI\n0 @I1@ INDI\n1 NAME A /B/\n0 TRLR\n")
        self.assertIn("INVALID_XREF", codes_of(report))
        self.assertEqual("high", first_finding(report, "INVALID_XREF").severity)

    def test_dangling_reference_is_medium(self):
        report = check_text("0 HEAD\n0 @F1@ FAM\n1 HUSB @I9@\n0 TRLR\n")
        self.assertIn("DANGLING_REFERENCE", codes_of(report))
        finding = first_finding(report, "DANGLING_REFERENCE")
        self.assertEqual("medium", finding.severity)
        self.assertEqual("@F1@", finding.record)
        self.assertEqual("HUSB", finding.tag)
        self.assertEqual(1, report.summary.unresolved_refs)

    def test_malformed_pointer_is_medium_and_counted(self):
        report = check_text("0 HEAD\n0 @F1@ FAM\n1 HUSB I9\n0 TRLR\n")
        self.assertIn("MALFORMED_POINTER", codes_of(report))
        self.assertEqual("medium", first_finding(report, "MALFORMED_POINTER").severity)
        self.assertEqual(1, report.summary.unresolved_refs)
        self.assertEqual(1, report.exit_code)

    def test_child_pointing_to_family_is_type_mismatch(self):
        report = check_text(
            "0 HEAD\n0 @F1@ FAM\n0 @I1@ INDI\n1 NAME A /B/\n0 @F2@ FAM\n1 CHIL @F1@\n0 TRLR\n"
        )
        self.assertIn("REFERENCE_TYPE_MISMATCH", codes_of(report))
        finding = first_finding(report, "REFERENCE_TYPE_MISMATCH")
        self.assertIn("CHIL", finding.message)
        self.assertIn("INDI", finding.message)
        self.assertEqual("medium", finding.severity)

    def test_famc_pointing_to_individual_is_type_mismatch(self):
        report = check_text(
            "0 HEAD\n0 @I1@ INDI\n1 NAME A /B/\n0 @I2@ INDI\n1 NAME C /D/\n1 FAMC @I1@\n0 TRLR\n"
        )
        self.assertIn("REFERENCE_TYPE_MISMATCH", codes_of(report))
        self.assertEqual("FAMC", first_finding(report, "REFERENCE_TYPE_MISMATCH").tag)

    def test_dangling_sour_pointer_is_medium(self):
        report = check_text(
            "0 HEAD\n0 @I1@ INDI\n1 NAME A /B/\n1 SOUR @S404@\n0 TRLR\n"
        )
        self.assertIn("DANGLING_REFERENCE", codes_of(report))
        self.assertEqual("SOUR", first_finding(report, "DANGLING_REFERENCE").tag)

    def test_resolved_references_are_counted(self):
        report = check_text(CLEAN)
        self.assertEqual(10, report.summary.resolved_refs)
        self.assertEqual(0, report.summary.unresolved_refs)

    def test_same_individual_may_be_referenced_repeatedly(self):
        report = check_text(
            "0 HEAD\n0 @I1@ INDI\n1 NAME A /B/\n0 @F1@ FAM\n1 HUSB @I1@\n1 CHIL @I1@\n0 @F2@ FAM\n1 WIFE @I1@\n0 TRLR\n"
        )
        self.assertEqual(3, report.summary.resolved_refs)
        self.assertEqual([], report.findings)

    def test_repeated_famc_and_fams_on_same_individual_allowed(self):
        report = check_text(
            "0 HEAD\n"
            "0 @I1@ INDI\n1 NAME A /B/\n1 FAMS @F1@\n1 FAMS @F2@\n1 FAMC @F1@\n1 FAMC @F2@\n"
            "0 @I2@ INDI\n1 NAME C /D/\n"
            "0 @F1@ FAM\n1 HUSB @I1@\n1 WIFE @I2@\n"
            "0 @F2@ FAM\n1 HUSB @I1@\n1 WIFE @I2@\n"
            "0 TRLR\n"
        )
        self.assertEqual([], report.findings)
        self.assertEqual(8, report.summary.resolved_refs)
        self.assertEqual(0, report.exit_code)

    def test_repo_pointing_to_individual_is_type_mismatch(self):
        report = check_text(
            "0 HEAD\n0 @I1@ INDI\n1 NAME A /B/\n0 @S1@ SOUR\n1 TITL X\n1 REPO @I1@\n0 TRLR\n"
        )
        mismatch = first_finding(report, "REFERENCE_TYPE_MISMATCH")
        self.assertIsNotNone(mismatch)
        self.assertEqual("REPO", mismatch.tag)


class TestRecordStructureHeuristics(unittest.TestCase):
    def test_individual_without_name_is_medium(self):
        report = check_text("0 HEAD\n0 @I1@ INDI\n1 SEX M\n0 TRLR\n")
        self.assertIn("INDI_MISSING_NAME", codes_of(report))
        self.assertEqual("medium", first_finding(report, "INDI_MISSING_NAME").severity)
        self.assertEqual(1, report.exit_code)

    def test_empty_individual_missing_name_is_medium(self):
        report = check_text("0 HEAD\n0 @I1@ INDI\n0 TRLR\n")
        self.assertIn("INDI_MISSING_NAME", codes_of(report))
        self.assertEqual(1, report.exit_code)

    def test_multiple_name_lines_are_allowed(self):
        report = check_text(
            "0 HEAD\n0 @I1@ INDI\n1 NAME A /B/\n1 NAME Alternate /B/\n0 TRLR\n"
        )
        self.assertEqual([], report.findings)

    def test_empty_family_is_medium(self):
        report = check_text("0 HEAD\n0 @F1@ FAM\n1 MARR\n0 TRLR\n")
        self.assertIn("FAM_EMPTY", codes_of(report))
        self.assertEqual("medium", first_finding(report, "FAM_EMPTY").severity)

    def test_family_with_child_only_is_not_empty(self):
        report = check_text(
            "0 HEAD\n0 @I1@ INDI\n1 NAME A /B/\n0 @F1@ FAM\n1 CHIL @I1@\n0 TRLR\n"
        )
        self.assertEqual([], report.findings)

    def test_duplicate_single_tag_is_medium(self):
        report = check_text(
            "0 HEAD\n0 @I1@ INDI\n1 NAME A /B/\n1 SEX M\n1 SEX F\n0 TRLR\n"
        )
        self.assertIn("DUPLICATE_TAG", codes_of(report))
        self.assertEqual("medium", first_finding(report, "DUPLICATE_TAG").severity)

    def test_unknown_non_custom_record_is_medium(self):
        report = check_text("0 HEAD\n0 @X1@ FAMILY\n1 NAME A /B/\n0 TRLR\n")
        self.assertIn("UNKNOWN_RECORD", codes_of(report))
        self.assertEqual("medium", first_finding(report, "UNKNOWN_RECORD").severity)

    def test_custom_record_and_tag_are_info(self):
        report = check_text("0 HEAD\n0 @_CUSTOM@ _CUSTOMREC\n1 _FOO bar\n0 TRLR\n")
        custom = [f for f in report.findings if f.code == "CUSTOM_TAG"]
        self.assertGreaterEqual(len(custom), 2)
        self.assertTrue(all(f.severity == "info" for f in custom))
        self.assertEqual(0, report.exit_code)
        self.assertNotIn("UNKNOWN_RECORD", codes_of(report))
        self.assertNotIn("UNCOMMON_TAG", codes_of(report))

    def test_uncommon_standard_looking_tag_is_medium(self):
        report = check_text(
            "0 HEAD\n0 @I1@ INDI\n1 NAME A /B/\n1 FAKE custom text\n0 TRLR\n"
        )
        self.assertIn("UNCOMMON_TAG", codes_of(report))
        self.assertEqual("medium", first_finding(report, "UNCOMMON_TAG").severity)

    def test_inline_note_text_is_not_a_pointer_error(self):
        report = check_text("0 HEAD\n0 @N1@ NOTE Plain inline note text.\n0 TRLR\n")
        self.assertEqual([], report.findings)


class TestDates(unittest.TestCase):
    def test_valid_common_date_forms_have_no_findings(self):
        report = check_text(
            "0 HEAD\n"
            "0 @I1@ INDI\n1 NAME A /B/\n"
            "1 BIRT\n2 DATE 12 MAR 1900\n"
            "1 CHR\n2 DATE ABT MAR 1900\n"
            "1 DEAT\n2 DATE BEF 1975\n"
            "1 BURI\n2 DATE 1975\n"
            "1 EVEN\n2 DATE EST 2026\n"
            "1 EVEN\n2 DATE CAL 1 JAN 2000\n"
            "1 EVEN\n2 DATE INT 1900 (old style)\n"
            "1 EVEN\n2 DATE BET 1900 AND 1910\n"
            "0 TRLR\n"
        )
        self.assertEqual([], report.findings)

    def test_clearly_bad_day_month_or_year_is_medium(self):
        report = check_text(
            "0 HEAD\n0 @I1@ INDI\n1 NAME A /B/\n"
            "1 BIRT\n2 DATE 32 FOO 2020\n"
            "1 DEAT\n2 DATE 30 FEB 1900\n"
            "1 EVEN\n2 DATE BET 1900 AND FOO\n"
            "0 TRLR\n"
        )
        dates = [f for f in report.findings if f.code == "INVALID_DATE"]
        self.assertEqual(3, len(dates))
        self.assertTrue(all(f.severity == "medium" for f in dates))
        self.assertEqual(1, report.exit_code)

    def test_leap_february_accepts_only_valid_day(self):
        leap = check_text(
            "0 HEAD\n0 @I1@ INDI\n1 NAME A /B/\n1 BIRT\n2 DATE 29 FEB 2000\n0 TRLR\n"
        )
        self.assertEqual([], leap.findings)
        common = check_text(
            "0 HEAD\n0 @I1@ INDI\n1 NAME A /B/\n1 BIRT\n2 DATE 29 FEB 1900\n0 TRLR\n"
        )
        self.assertIn("INVALID_DATE", codes_of(common))


class TestSummaryJsonAndExitCodes(unittest.TestCase):
    def test_summary_counts_follow_contract(self):
        summary = check_text(CLEAN).summary
        self.assertEqual(
            (12, 3, 2, 1, 6, 10, 10, 0, 2, 44),
            (
                summary.records,
                summary.individuals,
                summary.families,
                summary.sources,
                summary.other,
                summary.defined_xrefs,
                summary.resolved_refs,
                summary.unresolved_refs,
                summary.max_depth,
                summary.lines,
            ),
        )

    def test_json_output_is_utf8_machine_readable(self):
        report = check_text(CLEAN)
        data = json.loads(render_json(report))
        self.assertEqual(__version__, data["version"])
        self.assertEqual("gedcomcheck", data["tool"])
        self.assertEqual(0, data["exit_code"])
        self.assertEqual(
            {
                "records",
                "individuals",
                "families",
                "sources",
                "other",
                "defined_xrefs",
                "resolved_refs",
                "unresolved_refs",
                "max_depth",
                "lines",
            },
            set(data["summary"]),
        )
        self.assertEqual([], data["findings"])
        self.assertIn("静态启发式", "".join(data["limitations"]))
        self.assertIn("ANSEL", "".join(data["limitations"]))

    def test_cli_json_and_chinese_text(self):
        code, out, err = run_cli(["--json", "-"], CLEAN.encode("utf-8"))
        self.assertEqual(0, code)
        payload = json.loads(out)
        self.assertEqual(12, payload["summary"]["records"])
        code2, out2, _ = run_cli(["-"], CLEAN.encode("utf-8"))
        self.assertEqual(0, code2)
        self.assertIn("GEDCOM 静态体检报告", out2)
        self.assertIn("退出码 0", out2)

    def test_cli_exit_zero_for_low_only(self):
        code, out, _ = run_cli(["--json", "-"], "0 HEAD\n\n0 TRLR\n".encode("utf-8"))
        self.assertEqual(0, code)
        self.assertIn("EMPTY_LINE", out)

    def test_cli_exit_one_for_medium(self):
        code, out, _ = run_cli(
            ["--json", "-"], "0 HEAD\n0 @I1@ INDI\n1 SEX M\n0 TRLR\n".encode("utf-8")
        )
        self.assertEqual(1, code)
        self.assertIn("INDI_MISSING_NAME", out)

    def test_cli_exit_two_for_missing_file(self):
        code, out, err = run_cli(["--json", "D:/definitely/missing/file.ged"])
        self.assertEqual(2, code)
        self.assertIn("读取失败", err)

    def test_cli_exit_two_for_invalid_encoding(self):
        code, out, err = run_cli(["--json", "-"], b"0 HEAD\n1 NAME \xff\xfe\n0 TRLR\n")
        self.assertEqual(2, code)
        self.assertIn("输入错误", err)

    def test_cli_exit_two_for_empty_stdin(self):
        code, out, err = run_cli(["--json", "-"], b"")
        self.assertEqual(2, code)
        self.assertIn("输入错误", err)

    def test_cli_reads_example_file(self):
        code, out, err = run_cli(["--json", str(ROOT / "examples" / "example.ged")])
        self.assertEqual(0, code, err)
        self.assertEqual(12, json.loads(out)["summary"]["records"])

    def test_cli_version_flag(self):
        code, out, err = run_cli(["--version"])
        self.assertEqual(0, code)
        self.assertIn(__version__, out + err)

    def test_cli_exit_two_for_unknown_argument(self):
        code, out, err = run_cli(["--definitely-not-an-option"])
        self.assertEqual(2, code)
        self.assertNotEqual("", err)


class TestParserUnits(unittest.TestCase):
    def test_parse_entry_normal_line(self):
        entry = parse_entries("0 @I1@ INDI")[0]
        self.assertEqual(
            (0, "@I1@", True, "INDI", True, ""),
            (
                entry.level,
                entry.xref,
                entry.xref_valid,
                entry.tag,
                entry.tag_valid,
                entry.value,
            ),
        )
        self.assertEqual([], entry.issues)

    def test_parse_entry_value_with_spaces_kept_verbatim(self):
        entry = parse_entries("1 NAME Li Lei /测试/")[0]
        self.assertEqual("Li Lei /测试/", entry.value)

    def test_parse_entries_line_numbers(self):
        entries = parse_entries("0 HEAD\n1 CHAR UTF-8\n0 TRLR\n")
        self.assertEqual([1, 2, 3], [e.line_no for e in entries])


if __name__ == "__main__":
    unittest.main()
