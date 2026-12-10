"""Input records for invoices and credit notes."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Sequence

from .money import ZERO


@dataclass(frozen=True)
class Line:
    """A line with a fractional quantity and an optional percentage discount."""

    description: str
    quantity: Decimal
    unit_price: Decimal
    discount_percent: Decimal | int = 0
    vat_rate: Decimal | int = 14
    withholding_kind: str = "none"


@dataclass(frozen=True)
class Invoice:
    """An invoice with an optional fixed discount in EGP."""

    lines: Sequence[Line]
    invoice_discount: Decimal | int = ZERO
