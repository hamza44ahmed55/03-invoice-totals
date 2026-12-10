"""Public compatibility imports for the invoice calculator."""

from invoicetotals import Invoice, Line, compute

__all__ = ["compute", "Invoice", "Line"]


if __name__ == "__main__":
    from invoicetotals.cli import main

    raise SystemExit(main())
