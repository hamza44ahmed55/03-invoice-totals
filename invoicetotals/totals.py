"""Compute invoice totals from rounded line amounts.

VAT and withholding use the net after both discounts, before VAT is added.
Withholding applies only when the net is strictly above its threshold. The rates and thresholds
are fixed in WITHHOLDING_RULES at the values current when this was written; they are set by decree
and change, so confirm them with an accountant before issuing a real invoice.
"""

from decimal import Decimal, Inexact, Rounded, localcontext, MAX_EMAX, MIN_EMIN
from typing import TypedDict

from .model import Invoice, Line
from .money import HUNDRED, ZERO, decimal_input, money, precision_for

VAT_RATES = frozenset((0, 10, 14))
# kind -> (rate, minimum taxable net in EGP)
# Article 59 of the Income Tax Law (91/2005) withholds from every amount above
# EGP 300 paid as commission, brokerage, or consideration for purchases,
# supplies, contracting or services; the rates come from the Minister of Finance
# decree issued under it. Article 70 withholds 5% from every amount above EGP 100
# paid to the non-commercial professions it designates. Which category a given
# invoice falls in is the user's call, not this module's.
WITHHOLDING_RULES = {
    "none": (ZERO, ZERO),
    "supplies": (Decimal("0.01"), Decimal("300.00")),
    "services": (Decimal("0.03"), Decimal("300.00")),
    "commission": (Decimal("0.05"), Decimal("300.00")),
    "professions": (Decimal("0.05"), Decimal("100.00")),
}


class LineTotal(TypedDict):
    description: str
    net: Decimal
    vat: Decimal
    withholding: Decimal
    total: Decimal


class Reconciliation(TypedDict):
    exact: bool
    difference: Decimal


class InvoiceTotal(TypedDict):
    lines: list[LineTotal]
    subtotal: Decimal
    discount_total: Decimal
    net_total: Decimal
    vat_total: Decimal
    invoice_total: Decimal
    withholding_total: Decimal
    amount_to_receive: Decimal
    withholding_by_kind: dict[str, Decimal]
    reconciliation: Reconciliation


def _validated_line(line: Line) -> Line:
    quantity = decimal_input(line.quantity, "quantity")
    unit_price = decimal_input(line.unit_price, "unit_price")
    discount = decimal_input(line.discount_percent, "discount_percent", allow_int=True)
    vat = decimal_input(line.vat_rate, "vat_rate", allow_int=True)
    if unit_price < ZERO:
        raise ValueError("unit_price must not be negative; use a negative quantity for a credit note")
    if not ZERO <= discount <= HUNDRED:
        raise ValueError("discount_percent must be between 0 and 100")
    if vat not in VAT_RATES:
        raise ValueError("vat_rate must be 0, 10, or 14")
    if not isinstance(line.withholding_kind, str) or line.withholding_kind not in WITHHOLDING_RULES:
        raise ValueError(f"unknown withholding_kind: {line.withholding_kind!r}")
    return Line(line.description, quantity, unit_price, discount, vat, line.withholding_kind)


def _line_amounts(line: Line) -> tuple[Decimal, Decimal, Decimal]:
    gross = money(line.quantity * line.unit_price)
    discount = money(gross * line.discount_percent / HUNDRED)
    return gross, discount, money(gross - discount)


def _allocate(discount: Decimal, nets: list[Decimal]) -> list[Decimal]:
    """Allocate whole cents by largest remainder, breaking ties in line order."""
    if not discount:
        return [ZERO] * len(nets)

    cents = int(discount.scaleb(2))
    weights = [int(net.scaleb(2)) for net in nets]
    denominator = sum(weights)
    quotients = [divmod(cents * weight, denominator) for weight in weights]
    shares = [quotient for quotient, _ in quotients]
    order = sorted(range(len(nets)), key=lambda i: (-quotients[i][1], i))
    for i in order[:cents - sum(shares)]:
        shares[i] += 1
    return [money(Decimal(share).scaleb(-2)) for share in shares]


def _taxed_line(line: Line, net: Decimal) -> LineTotal:
    """Apply VAT and threshold-based withholding to the final pre-VAT net."""
    vat = money(net * line.vat_rate / HUNDRED)
    rate, minimum = WITHHOLDING_RULES[line.withholding_kind]
    # The article withholds on an amount that EXCEEDS the minimum, so a line of
    # exactly 300.00 EGP is not withheld and 300.01 EGP is.
    withholding = money(net * rate) if net > minimum else ZERO
    return LineTotal(
        description=line.description,
        net=net,
        vat=vat,
        withholding=withholding,
        total=money(net + vat),
    )


def compute(invoice: Invoice) -> InvoiceTotal:
    """Return rounded invoice totals and reconcile the sum of line receipts.

    Subtotal is gross, and discount_total includes both kinds of discount.
    A line's total includes VAT but does not subtract withholding. A zero
    invoice discount is valid for credit notes; a positive one requires
    enough pre-VAT net to cover it.
    """
    if not invoice.lines:
        raise ValueError("invoice must contain at least one line")
    if len(invoice.lines) > 1000:
        raise ValueError("invoice cannot contain more than 1000 lines")

    lines = [_validated_line(line) for line in invoice.lines]
    negative = [line.quantity < ZERO for line in lines]
    if any(negative) and not all(negative):
        raise ValueError("negative quantity requires every line to have negative quantity")

    requested = decimal_input(invoice.invoice_discount, "invoice_discount", allow_int=True)
    if requested < ZERO:
        raise ValueError("invoice_discount must not be negative")

    values = [requested]
    for line in lines:
        values.extend((line.quantity, line.unit_price,
                       Decimal(line.discount_percent), Decimal(line.vat_rate)))

    with localcontext() as ctx:
        ctx.prec = precision_for(values)
        # Rounding here is deliberate, and an invoice must not fail because the
        # caller's context traps Inexact or carries a narrow exponent range.
        ctx.traps[Inexact] = False
        ctx.traps[Rounded] = False
        ctx.Emax = MAX_EMAX
        ctx.Emin = MIN_EMIN
        amounts = [_line_amounts(line) for line in lines]
        nets = [net for _, _, net in amounts]
        if requested and requested > sum(nets, ZERO):
            raise ValueError("invoice_discount exceeds the sum of line nets")
        discount = money(requested)
        shares = _allocate(discount, nets)
        results = [
            _taxed_line(line, money(net - share))
            for line, net, share in zip(lines, nets, shares)
        ]

        subtotal = money(sum((gross for gross, _, _ in amounts), ZERO))
        discount_total = money(sum((off for _, off, _ in amounts), discount))
        net_total = money(sum((result["net"] for result in results), ZERO))
        vat_total = money(sum((result["vat"] for result in results), ZERO))
        invoice_total = money(net_total + vat_total)

        by_kind = dict.fromkeys(WITHHOLDING_RULES, ZERO)
        for line, result in zip(lines, results):
            kind = line.withholding_kind
            by_kind[kind] = money(by_kind[kind] + result["withholding"])
        withholding_total = money(sum(by_kind.values(), ZERO))
        amount_to_receive = money(invoice_total - withholding_total)
        line_receipts = sum(
            (money(result["total"] - result["withholding"]) for result in results),
            ZERO,
        )
        difference = money(amount_to_receive - line_receipts)
        # The discounts must also explain the net exactly: gross minus every
        # discount is the net the tax was charged on.
        parts = money(subtotal - discount_total - net_total)

        return InvoiceTotal(
            lines=results,
            subtotal=subtotal,
            discount_total=discount_total,
            net_total=net_total,
            vat_total=vat_total,
            invoice_total=invoice_total,
            withholding_total=withholding_total,
            amount_to_receive=amount_to_receive,
            withholding_by_kind=by_kind,
            reconciliation=Reconciliation(
                exact=difference == ZERO and parts == ZERO,
                difference=money(difference + parts),
            ),
        )
