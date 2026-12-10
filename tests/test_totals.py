"""Standard-library tests for invoice arithmetic and validation."""

import unittest
from decimal import Decimal as D, Inexact, ROUND_DOWN, localcontext

from invoicetotals.money import money

from invoice_totals import Invoice, Line, compute


def line(price, *, quantity="1", discount=0, vat=14, kind="none", name="Item"):
    return Line(name, D(quantity), D(price), discount, vat, kind)


class TotalsTests(unittest.TestCase):
    def test_worked_service_example(self):
        result = compute(Invoice([line("10000", kind="services")]))
        self.assertEqual(result["net_total"], D("10000.00"))
        self.assertEqual(result["vat_total"], D("1400.00"))
        self.assertEqual(result["invoice_total"], D("11400.00"))
        self.assertEqual(result["withholding_total"], D("300.00"))
        self.assertEqual(result["amount_to_receive"], D("11100.00"))

    def test_supply_just_above_threshold(self):
        result = compute(Invoice([line("300.01", kind="supplies")]))
        self.assertEqual(result["withholding_total"], D("3.00"))

    def test_supply_at_threshold_is_not_withheld(self):
        result = compute(Invoice([line("300.00", kind="supplies")]))
        self.assertEqual(result["withholding_total"], D("0.00"))

    def test_service_just_above_threshold(self):
        result = compute(Invoice([line("300.01", kind="services")]))
        self.assertEqual(result["withholding_total"], D("9.00"))

    def test_service_at_threshold_is_not_withheld(self):
        result = compute(Invoice([line("300.00", kind="services")]))
        self.assertEqual(result["withholding_total"], D("0.00"))

    def test_commission_just_above_threshold(self):
        # Article 59 puts commission in the same above-300 group as supplies and services.
        result = compute(Invoice([line("300.01", kind="commission")]))
        self.assertEqual(result["withholding_total"], D("15.00"))

    def test_commission_at_threshold_is_not_withheld(self):
        result = compute(Invoice([line("300.00", kind="commission")]))
        self.assertEqual(result["withholding_total"], D("0.00"))

    def test_profession_just_above_threshold(self):
        # Article 70: 5% above 100 EGP for the non-commercial professions.
        result = compute(Invoice([line("100.01", kind="professions")]))
        self.assertEqual(result["withholding_total"], D("5.00"))

    def test_profession_at_threshold_is_not_withheld(self):
        result = compute(Invoice([line("100.00", kind="professions")]))
        self.assertEqual(result["withholding_total"], D("0.00"))

    def test_profession_between_the_two_thresholds_is_withheld(self):
        result = compute(Invoice([line("250.00", kind="professions")]))
        self.assertEqual(result["withholding_total"], D("12.50"))

    def test_fractional_quantity_rounds_gross(self):
        result = compute(Invoice([line("10.01", quantity="0.5")]))
        self.assertEqual(result["subtotal"], D("5.01"))
        self.assertEqual(result["lines"][0]["vat"], D("0.70"))

    def test_round_gross_before_discount(self):
        result = compute(Invoice([line("1.005", discount=50)]))
        self.assertEqual(result["subtotal"], D("1.01"))
        self.assertEqual(result["discount_total"], D("0.51"))
        self.assertEqual(result["net_total"], D("0.50"))

    def test_fractional_discount_percent(self):
        result = compute(Invoice([line("100", discount=D("12.345"))]))
        self.assertEqual(result["discount_total"], D("12.35"))
        self.assertEqual(result["net_total"], D("87.65"))

    def test_vat_rounds_half_up(self):
        result = compute(Invoice([line("0.05", vat=10)]))
        self.assertEqual(result["vat_total"], D("0.01"))

    def test_vat_totals_sum_rounded_lines(self):
        result = compute(Invoice([line("0.05", vat=10)] * 2))
        self.assertEqual(result["vat_total"], D("0.02"))
        self.assertEqual(result["invoice_total"], D("0.12"))

    def test_zero_vat(self):
        result = compute(Invoice([line("100", vat=0)]))
        self.assertEqual(result["invoice_total"], D("100.00"))

    def test_full_line_discount(self):
        result = compute(Invoice([line("500", discount=100, kind="supplies")]))
        self.assertEqual(result["discount_total"], D("500.00"))
        self.assertEqual(result["invoice_total"], D("0.00"))
        self.assertEqual(result["withholding_total"], D("0.00"))

    def test_allocation_full_discount(self):
        invoice = Invoice([line("33.33"), line("33.33"), line("33.34")], D("100.00"))
        result = compute(invoice)
        self.assertEqual(result["discount_total"], D("100.00"))
        self.assertEqual([row["net"] for row in result["lines"]], [D("0.00")] * 3)
        self.assertEqual(result["invoice_total"], D("0.00"))

    def test_largest_remainder_favors_largest_residue(self):
        invoice = Invoice([line("33.33"), line("33.33"), line("33.34")], D("0.01"))
        result = compute(invoice)
        self.assertEqual([row["net"] for row in result["lines"]], [D("33.33")] * 3)
        self.assertEqual(result["net_total"], D("99.99"))

    def test_largest_remainder_tie_uses_line_order(self):
        result = compute(Invoice([line("1"), line("1"), line("1")], D("0.02")))
        self.assertEqual([row["net"] for row in result["lines"]],
                         [D("0.99"), D("0.99"), D("1.00")])

    def test_allocation_uses_discounted_nets(self):
        result = compute(Invoice([line("100", discount=50), line("100")], D("30")))
        self.assertEqual([row["net"] for row in result["lines"]], [D("40.00"), D("80.00")])
        self.assertEqual(result["discount_total"], D("80.00"))

    def test_invoice_discount_changes_vat_and_withholding(self):
        result = compute(Invoice([line("301", kind="services")], D("1.01")))
        self.assertEqual(result["net_total"], D("299.99"))
        self.assertEqual(result["vat_total"], D("42.00"))
        self.assertEqual(result["withholding_total"], D("0.00"))

    def test_invoice_discount_rounds_half_up(self):
        result = compute(Invoice([line("1")], D("0.005")))
        self.assertEqual(result["discount_total"], D("0.01"))
        self.assertEqual(result["net_total"], D("0.99"))

    def test_withholding_is_pre_vat_and_grouped(self):
        result = compute(Invoice([
            line("300.01", kind="supplies"),
            line("300.01", kind="services"),
            line("300.01", kind="commission"),
            line("100.01", kind="professions"),
            line("1000"),
        ]))
        self.assertEqual(result["withholding_by_kind"], {
            "none": D("0.00"),
            "supplies": D("3.00"),
            "services": D("9.00"),
            "commission": D("15.00"),
            "professions": D("5.00"),
        })
        self.assertEqual(result["withholding_total"], D("32.00"))

    def test_withholding_rounds_half_up(self):
        result = compute(Invoice([line("100.10", kind="professions")]))
        self.assertEqual(result["withholding_total"], D("5.01"))

    def test_credit_note(self):
        result = compute(Invoice([
            line("400", quantity="-1", discount=10, kind="services"),
            line("10", quantity="-0.5", vat=0),
        ]))
        self.assertEqual(result["subtotal"], D("-405.00"))
        self.assertEqual(result["discount_total"], D("-40.00"))
        self.assertEqual(result["net_total"], D("-365.00"))
        self.assertEqual(result["vat_total"], D("-50.40"))
        self.assertEqual(result["withholding_total"], D("0.00"))
        self.assertEqual(result["amount_to_receive"], D("-415.40"))

    def test_empty_invoice(self):
        with self.assertRaisesRegex(ValueError, "at least one line"):
            compute(Invoice([]))

    def test_too_many_lines(self):
        with self.assertRaisesRegex(ValueError, "more than 1000"):
            compute(Invoice([line("1")] * 1001))

    def test_a_201_line_invoice_is_accepted(self):
        result = compute(Invoice([line("1", vat=0)] * 201))
        self.assertEqual(result["invoice_total"], D("201.00"))
        self.assertTrue(result["reconciliation"]["exact"])

    def test_negative_unit_price_is_refused(self):
        with self.assertRaisesRegex(ValueError, "unit_price must not be negative"):
            compute(Invoice([Line("x", D("-1"), D("-400"), 0, 14, "services")]))

    def test_money_survives_a_trapped_caller_context(self):
        # A caller that traps Inexact must not make ordinary rounding fail.
        with localcontext() as ctx:
            ctx.traps[Inexact] = True
            result = compute(Invoice([line("1.005")]))
        self.assertEqual(result["subtotal"], D("1.01"))

    def test_a_narrow_caller_exponent_range_does_not_overflow(self):
        with localcontext() as ctx:
            ctx.Emax = 3
            ctx.Emin = -3
            result = compute(Invoice([line("1000", discount=10, vat=0)]))
        self.assertEqual(result["net_total"], D("900.00"))

    def test_money_rounds_a_value_wider_than_default_precision(self):
        self.assertEqual(money(D("1E+26")), D("100000000000000000000000000.00"))

    def test_mixed_negative_and_positive_quantities(self):
        with self.assertRaisesRegex(ValueError, "negative quantity"):
            compute(Invoice([line("1"), line("1", quantity="-1")]))

    def test_mixed_negative_and_zero_quantities(self):
        with self.assertRaisesRegex(ValueError, "negative quantity"):
            compute(Invoice([line("1", quantity="0"), line("1", quantity="-1")]))

    def test_zero_quantity(self):
        result = compute(Invoice([line("100", quantity="0")]))
        self.assertEqual(result["invoice_total"], D("0.00"))

    def test_line_discount_below_range(self):
        with self.assertRaisesRegex(ValueError, "discount_percent"):
            compute(Invoice([line("1", discount=-1)]))

    def test_line_discount_above_range(self):
        with self.assertRaisesRegex(ValueError, "discount_percent"):
            compute(Invoice([line("1", discount=101)]))

    def test_invalid_vat_rate(self):
        with self.assertRaisesRegex(ValueError, "vat_rate"):
            compute(Invoice([line("1", vat=12)]))

    def test_unknown_withholding_kind(self):
        with self.assertRaisesRegex(ValueError, "unknown withholding_kind"):
            compute(Invoice([line("1", kind="other")]))

    def test_invoice_discount_above_net(self):
        with self.assertRaisesRegex(ValueError, "exceeds the sum of line nets"):
            compute(Invoice([line("100", discount=50)], D("50.01")))

    def test_negative_invoice_discount(self):
        with self.assertRaisesRegex(ValueError, "must not be negative"):
            compute(Invoice([line("1")], D("-0.01")))

    def test_nonfinite_quantity(self):
        with self.assertRaisesRegex(ValueError, "quantity.*finite Decimal"):
            compute(Invoice([line("1", quantity="NaN")]))

    def test_exact_reconciliation(self):
        result = compute(Invoice([
            line("300.57", kind="supplies", name="Parts"),
            line("812.13", discount=7, vat=10, kind="services", name="Labor"),
            line("0.05", vat=10, name="Fee"),
        ], D("0.17")))
        rows = result["lines"]
        self.assertEqual([r["description"] for r in rows], ["Parts", "Labor", "Fee"])
        self.assertEqual(result["subtotal"] - result["discount_total"], result["net_total"])
        self.assertEqual(sum(r["total"] for r in rows), result["invoice_total"])
        self.assertEqual(sum(r["total"] - r["withholding"] for r in rows),
                         result["amount_to_receive"])
        self.assertIs(result["reconciliation"]["exact"], True)
        self.assertEqual(str(result["reconciliation"]["difference"]), "0.00")

    def test_no_floats_and_all_amounts_have_two_decimal_places(self):
        def check(value):
            self.assertNotIsInstance(value, float)
            if isinstance(value, D):
                self.assertEqual(value.as_tuple().exponent, -2)
            elif isinstance(value, dict):
                for child in value.values():
                    check(child)
            elif isinstance(value, list):
                for child in value:
                    check(child)

        check(compute(Invoice([line("100.007", kind="professions")], D("0.002"))))

    def test_caller_precision_and_rounding_do_not_change_results(self):
        with localcontext() as ctx:
            ctx.prec = 2
            ctx.rounding = ROUND_DOWN
            result = compute(Invoice([line("12345.675", vat=0)]))
        self.assertEqual(result["invoice_total"], D("12345.68"))


if __name__ == "__main__":
    unittest.main()
