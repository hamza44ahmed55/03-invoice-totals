"""Decimal validation and cent rounding."""

from decimal import Decimal, ROUND_HALF_UP, localcontext

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
HUNDRED = Decimal("100")


def decimal_input(value: object, name: str, *, allow_int: bool = False) -> Decimal:
    """Accept finite Decimals and, where requested, plain integers."""
    if allow_int and type(value) is int:
        value = Decimal(value)
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError(f"{name} must be a finite Decimal")
    return value


def money(value: Decimal) -> Decimal:
    """Round an amount to cents, normalizing negative zero."""
    # quantize needs room for every digit plus the two new ones, whatever
    # precision the caller's context happens to be using.
    with localcontext() as ctx:
        width = max(len(value.as_tuple().digits), value.adjusted() + 1)
        ctx.prec = max(28, width + 4)
        rounded = value.quantize(CENT, rounding=ROUND_HALF_UP)
    return rounded if rounded else ZERO


def precision_for(values: list[Decimal]) -> int:
    """Leave enough precision for products, cent rounding, and invoice sums."""
    width = max(
        max(len(value.as_tuple().digits), value.adjusted() + 1)
        for value in values
    )
    return 4 * width + 20
