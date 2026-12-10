"""Command-line interface: python invoice_totals.py invoice.json [--json] [--csv] [--lang ar|en] [--check]"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Optional, Sequence

from invoicetotals.formatting import format_table, to_csv
from invoicetotals.model import Invoice, Line
from invoicetotals.totals import compute

USAGE = "usage: python invoice_totals.py invoice.json [--json] [--csv] [--lang ar|en] [--check]"
REQUIRED_KEYS = ("description", "quantity", "unit_price", "discount_percent",
                 "vat_rate", "withholding_kind")


class CliError(Exception):
    """A user-facing error that exits with status 2."""


@dataclass
class Options:
    """Parsed command-line options."""
    path: str
    as_json: bool = False
    as_csv: bool = False
    lang: str = "en"
    check: bool = False


def parse_args(argv: Sequence[str]) -> Options:
    """Parse argv by hand so unknown options can be named precisely."""
    path: Optional[str] = None
    opts = {"as_json": False, "as_csv": False, "lang": "en", "check": False}
    args = list(argv)
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--json":
            opts["as_json"] = True
        elif arg == "--csv":
            opts["as_csv"] = True
        elif arg == "--check":
            opts["check"] = True
        elif arg == "--lang" or arg.startswith("--lang="):
            if arg == "--lang":
                i += 1
                if i >= len(args):
                    raise CliError("--lang requires a value: ar or en")
                value = args[i]
            else:
                value = arg.split("=", 1)[1]
            if value not in ("ar", "en"):
                raise CliError(f"--lang must be ar or en, got {value!r}")
            opts["lang"] = value
        elif arg.startswith("-") and arg != "-":
            raise CliError(f"unknown option: {arg}")
        elif path is None:
            path = arg
        else:
            raise CliError(f"unexpected extra argument: {arg}")
        i += 1
    if path is None:
        raise CliError(f"no invoice file given. {USAGE}")
    if opts["as_json"] and opts["as_csv"]:
        raise CliError("choose only one of --json and --csv")
    return Options(path=path, **opts)


def load_json(path: str) -> Any:
    """Read and parse a JSON file, converting failures to CliError."""
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        raise CliError(f"file not found: {path}") from None
    except IsADirectoryError:
        raise CliError(f"not a file: {path}") from None
    except UnicodeDecodeError:
        raise CliError(f"file is not UTF-8 text: {path}") from None
    except json.JSONDecodeError as exc:
        raise CliError(f"file is not valid JSON: {path} (line {exc.lineno})") from None
    except OSError as exc:
        raise CliError(f"cannot read {path}: {exc.strerror}") from None


def to_decimal(value: Any, field: str, where: str) -> Decimal:
    """Parse a string or number as a finite Decimal."""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise CliError(f"{where}: {field} is not a number: {value!r}")
    try:
        number = Decimal(str(value).strip())
    except InvalidOperation:
        raise CliError(f"{where}: {field} is not a number: {value!r}") from None
    if not number.is_finite():
        raise CliError(f"{where}: {field} is not a finite number: {value!r}")
    # A value this size is a typo or a probe, not an invoice amount; carrying it
    # into the arithmetic would only make the numbers unreadable.
    if number and (number.adjusted() > 12 or number.adjusted() < -12):
        raise CliError(f"{where}: {field} is out of range: {value!r}")
    return number


def build_line(raw: Any, index: int) -> Line:
    """Validate one raw JSON line and build a Line."""
    where = f"line {index}"
    if not isinstance(raw, dict):
        raise CliError(f"{where}: must be an object")
    for key in REQUIRED_KEYS:
        if key not in raw:
            raise CliError(f"{where}: missing required key {key!r}")
    return Line(
        description=str(raw["description"]),
        quantity=to_decimal(raw["quantity"], "quantity", where),
        unit_price=to_decimal(raw["unit_price"], "unit_price", where),
        discount_percent=to_decimal(raw["discount_percent"], "discount_percent", where),
        vat_rate=to_decimal(raw["vat_rate"], "vat_rate", where),
        withholding_kind=str(raw["withholding_kind"]),
    )


def build_invoice(data: Any) -> Invoice:
    """Validate the top-level JSON document and build an Invoice."""
    if not isinstance(data, dict):
        raise CliError("invoice JSON must be an object")
    if "lines" not in data:
        raise CliError('invoice JSON is missing "lines"')
    if not isinstance(data["lines"], list):
        raise CliError('"lines" must be a list')
    lines = [build_line(raw, i) for i, raw in enumerate(data["lines"], start=1)]
    discount = to_decimal(data.get("invoice_discount", "0"), "invoice_discount", "invoice")
    return Invoice(lines=lines, invoice_discount=discount)


def render(result: Any, opts: Options) -> str:
    """Render the result in the requested output format."""
    if opts.as_json:
        return json.dumps(result, default=str, ensure_ascii=False, indent=2) + "\n"
    if opts.as_csv:
        return to_csv(result)
    return format_table(result, opts.lang)


def run(opts: Options) -> int:
    """Load, compute, print, and optionally check reconciliation."""
    invoice = build_invoice(load_json(opts.path))
    try:
        result = compute(invoice)
    except (ValueError, TypeError, ArithmeticError) as exc:
        raise CliError(f"invalid invoice: {exc}") from None
    sys.stdout.write(render(result, opts))
    if opts.check:
        rec = result["reconciliation"]
        if not rec["exact"]:
            print(f"check failed: totals do not reconcile (difference {rec['difference']})",
                  file=sys.stderr)
            return 1
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Entry point; returns the process exit status and never prints a traceback."""
    try:
        opts = parse_args(sys.argv[1:] if argv is None else argv)
        return run(opts)
    except CliError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("error: interrupted", file=sys.stderr)
        return 2
    except Exception as exc:  # last-resort guard: never show a traceback
        print(f"error: unexpected failure: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
