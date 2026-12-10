"""Formatting helpers for invoice totals: amounts, plain-text tables and CSV."""

from __future__ import annotations

import csv
import io
from decimal import Decimal
from typing import Any, Iterable

from .money import money

DESC_WIDTH = 34
COL_WIDTH = 10
TABLE_WIDTH = DESC_WIDTH + 4 * (COL_WIDTH + 1)  # 78 columns

LABELS: dict[str, dict[str, str]] = {
    "en": {
        "description": "Description",
        "net": "Net",
        "vat": "VAT",
        "withholding": "Withheld",
        "total": "Total",
        "subtotal": "Subtotal",
        "discounts": "Discounts",
        "net_total": "Net",
        "vat_total": "VAT",
        "invoice_total": "Invoice total",
        "amount_to_receive": "Amount to receive",
    },
    "ar": {
        "description": "البيان",
        "net": "الصافي",
        "vat": "الضريبة",
        "withholding": "الخصم",
        "total": "الإجمالي",
        "subtotal": "المجموع الفرعي",
        "discounts": "الخصومات",
        "net_total": "الصافي",
        "vat_total": "ضريبة القيمة المضافة",
        "invoice_total": "إجمالي الفاتورة",
        "amount_to_receive": "المبلغ المستحق القبض",
    },
}

KIND_LABELS: dict[str, dict[str, str]] = {
    "en": {
        "services": "Withholding (services)",
        "supplies": "Withholding (supplies)",
        "commission": "Withholding (commission)",
        "professions": "Withholding (profession, art. 70)",
    },
    "ar": {
        "services": "خصم تحت حساب الضريبة (خدمات)",
        "supplies": "خصم تحت حساب الضريبة (توريدات)",
        "commission": "خصم تحت حساب الضريبة (عمولة)",
        "professions": "خصم تحت حساب الضريبة (مهنة غير تجارية)",
    },
}


def _lang(lang: str) -> str:
    """Normalise a language code to 'en' or 'ar'."""
    return "ar" if lang == "ar" else "en"


def _number(amount: Decimal) -> str:
    """Format an amount with Western digits, thousands separators and 2 decimals."""
    # Round the same way the engine does, so a printed number never disagrees
    # with the amount it came from.
    return f"{money(Decimal(amount)):,.2f}"


def format_amount(amount: Decimal, lang: str = "en") -> str:
    """Format an amount in EGP, e.g. 'EGP 11,400.00' or '11,400.00 ج.م'."""
    number = _number(amount)
    return f"{number} ج.م" if _lang(lang) == "ar" else f"EGP {number}"


def _kind_label(kind: str, lang: str) -> str:
    """Return the label for a withholding kind, with a generic fallback."""
    known = KIND_LABELS[lang].get(kind)
    if known:
        return known
    return f"خصم ({kind})" if lang == "ar" else f"Withholding ({kind})"


def _summary_rows(result: Any, lang: str) -> list[tuple[str, Decimal]]:
    """Build (label, amount) summary rows, amount to receive last."""
    labels = LABELS[lang]
    rows: list[tuple[str, Decimal]] = [
        (labels["subtotal"], result["subtotal"]),
        (labels["discounts"], result["discount_total"]),
        (labels["net_total"], result["net_total"]),
        (labels["vat_total"], result["vat_total"]),
        (labels["invoice_total"], result["invoice_total"]),
    ]
    for kind, amount in (result["withholding_by_kind"] or {}).items():
        if Decimal(amount) != 0:
            rows.append((_kind_label(str(kind), lang), amount))
    rows.append((labels["amount_to_receive"], result["amount_to_receive"]))
    return rows


def _truncate(text: str, width: int) -> str:
    """Truncate text to width characters, marking the cut with '…'."""
    text = str(text)
    return text if len(text) <= width else text[: width - 1] + "…"


def _row(cells: Iterable[str]) -> str:
    """Render one fixed-width table row."""
    desc, *amounts = list(cells)
    parts = [f"{_truncate(desc, DESC_WIDTH):<{DESC_WIDTH}}"]
    parts += [f"{a:>{COL_WIDTH}}" for a in amounts]
    return " ".join(parts).rstrip()


def format_table(result: Any, lang: str = "en") -> str:
    """Render the invoice totals as a fixed-width table fitting 80 columns."""
    lang = _lang(lang)
    labels = LABELS[lang]
    header = _row([labels["description"], labels["net"], labels["vat"],
                   labels["withholding"][:COL_WIDTH], labels["total"]])
    out = [header, "-" * TABLE_WIDTH]
    for line in result["lines"]:
        out.append(_row([line["description"], _number(line["net"]), _number(line["vat"]),
                         _number(line["withholding"]), _number(line["total"])]))
    out.append("-" * TABLE_WIDTH)
    rows = _summary_rows(result, lang)
    for label, amount in rows[:-1]:
        out.append(_summary_line(label, amount, lang))
    out.append("=" * TABLE_WIDTH)
    label, amount = rows[-1]
    out.append(_summary_line(label, amount, lang))
    return "\n".join(out) + "\n"


def _summary_line(label: str, amount: Decimal, lang: str) -> str:
    """Render a label left and a formatted amount right within the table width."""
    value = format_amount(amount, lang)
    room = max(TABLE_WIDTH - len(value) - 1, 1)
    return f"{_truncate(label, room):<{room}} {value}"


def to_csv(result: Any) -> str:
    """Render lines and summary as CSV with \\r\\n line endings."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(["description", "net", "vat", "withholding", "total"])
    for line in result["lines"]:
        writer.writerow([line["description"], str(line["net"]), str(line["vat"]),
                         str(line["withholding"]), str(line["total"])])
    writer.writerow([])
    for label, amount in _summary_rows(result, "en"):
        writer.writerow([label, str(amount), "", "", ""])
    return buf.getvalue()
