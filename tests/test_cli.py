"""The command line and the printed output, tested through the real entry point."""

from __future__ import annotations

import csv
import io
import json
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from invoicetotals.formatting import format_amount, format_table, to_csv  # noqa: E402
from invoicetotals.model import Invoice, Line  # noqa: E402
from invoicetotals.totals import compute  # noqa: E402

EXAMPLE = ROOT / "data" / "example-invoice.json"


def sample():
    return compute(
        Invoice(
            [
                Line("Design", Decimal("1"), Decimal("8000"), 0, 14, "services"),
                Line("Hosting", Decimal("1"), Decimal("3000"), 0, 14, "supplies"),
            ]
        )
    )


class FormattingTests(unittest.TestCase):
    def test_commission_has_its_own_label(self):
        result = compute(Invoice([Line("Sales", Decimal("1"), Decimal("5000"), 0, 14, "commission")]))
        self.assertIn("Withholding (commission)", format_table(result))
        self.assertIn("عمولة", format_table(result, "ar"))

    def test_a_wide_amount_formats_instead_of_crashing(self):
        self.assertEqual(format_amount(Decimal("1E+26"), "en"), "EGP 100,000,000,000,000,000,000,000,000.00")

    def test_english_amount(self):
        self.assertEqual(format_amount(Decimal("11400.00"), "en"), "EGP 11,400.00")

    def test_arabic_amount_keeps_western_digits(self):
        text = format_amount(Decimal("11400.00"), "ar")
        self.assertIn("11,400.00", text)
        self.assertIn("ج.م", text)

    def test_table_shows_the_amount_to_receive(self):
        table = format_table(sample())
        self.assertIn("12,270.00", table.replace("EGP ", ""))
        self.assertIn("Amount to receive", table)

    def test_table_lines_fit_a_terminal(self):
        for line in format_table(sample()).splitlines():
            self.assertLessEqual(len(line), 90, line)

    def test_arabic_table_uses_arabic_labels(self):
        table = format_table(sample(), "ar")
        self.assertRegex(table, "[\u0600-\u06FF]")

    def test_csv_parses_back_to_the_same_numbers(self):
        rows = list(csv.reader(io.StringIO(to_csv(sample()))))
        self.assertEqual(rows[0], ["description", "net", "vat", "withholding", "total"])
        self.assertEqual(rows[1][1], "8000.00")
        self.assertEqual(rows[1][2], "1120.00")


class CommandLineTests(unittest.TestCase):
    def run_cli(self, args):
        return subprocess.run(
            [sys.executable, str(ROOT / "invoice_totals.py")] + args,
            capture_output=True,
            text=True,
        )

    def test_example_invoice_prints_a_table_and_exits_zero(self):
        done = self.run_cli([str(EXAMPLE)])
        self.assertEqual(done.returncode, 0)
        self.assertIn("Amount to receive", done.stdout)

    def test_json_output_is_parseable_and_has_no_floats(self):
        done = self.run_cli([str(EXAMPLE), "--json"])
        self.assertEqual(done.returncode, 0)
        data = json.loads(done.stdout)
        self.assertIsInstance(data["amount_to_receive"], str)
        self.assertNotIn("e-", done.stdout.lower())

    def test_csv_output_starts_with_a_header(self):
        done = self.run_cli([str(EXAMPLE), "--csv"])
        self.assertEqual(done.returncode, 0)
        self.assertTrue(done.stdout.startswith("description,net,vat,withholding,total"))

    def test_arabic_language_flag(self):
        done = self.run_cli([str(EXAMPLE), "--lang", "ar"])
        self.assertEqual(done.returncode, 0)
        self.assertRegex(done.stdout, "[\u0600-\u06FF]")

    def test_a_missing_file_is_reported_without_a_traceback(self):
        done = self.run_cli(["does-not-exist.json"])
        self.assertEqual(done.returncode, 2)
        self.assertNotIn("Traceback", done.stderr)
        self.assertIn("not found", done.stderr)

    def test_broken_json_is_reported_without_a_traceback(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            handle.write("{not json")
            path = handle.name
        try:
            done = self.run_cli([path])
        finally:
            Path(path).unlink()
        self.assertEqual(done.returncode, 2)
        self.assertNotIn("Traceback", done.stderr)

    def test_a_bad_invoice_is_reported_without_a_traceback(self):
        payload = {"lines": [{"description": "x", "quantity": "1", "unit_price": "10",
                              "discount_percent": "0", "vat_rate": 7,
                              "withholding_kind": "none"}]}
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump(payload, handle)
            path = handle.name
        try:
            done = self.run_cli([path])
        finally:
            Path(path).unlink()
        self.assertEqual(done.returncode, 2)
        self.assertIn("vat_rate", done.stderr)
        self.assertNotIn("Traceback", done.stderr)

    def test_unknown_option_is_named(self):
        done = self.run_cli([str(EXAMPLE), "--nope"])
        self.assertEqual(done.returncode, 2)
        self.assertIn("--nope", done.stderr)

    def test_check_passes_on_a_reconciled_invoice(self):
        done = self.run_cli([str(EXAMPLE), "--check"])
        self.assertEqual(done.returncode, 0)


if __name__ == "__main__":
    unittest.main()


class RangeTests(unittest.TestCase):
    def test_a_number_far_out_of_range_is_refused_by_the_cli(self):
        payload = {"lines": [{"description": "x", "quantity": "1", "unit_price": "1e999999",
                              "discount_percent": "0", "vat_rate": 14, "withholding_kind": "none"}]}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "invoice.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            done = subprocess.run([sys.executable, str(ROOT / "invoice_totals.py"), str(path)],
                                  capture_output=True, text=True)
        self.assertEqual(done.returncode, 2)
        self.assertIn("out of range", done.stderr)
        self.assertNotIn("Traceback", done.stderr)
