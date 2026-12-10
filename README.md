# حاسبة الفاتورة / Invoice totals

A freelancer in Egypt quotes 10,000 EGP for a month of consulting. She adds 14% VAT, sends an
invoice for 11,400, and the client transfers 11,100. The 300 EGP gap is withholding tax, and
most invoice templates never show it: they print a total that is not the amount that arrives.
This tool prints both, and refuses to print numbers that do not add up.

**One idea: withholding is charged on the net before VAT and only when the net passes a
threshold, so the invoice total and the amount you actually receive are two different numbers
that both have to be on the page.** It would be used for real by any Egyptian freelancer or
small studio issuing Form 41 invoices, and by the accountant who has to check them.

## The rules it applies

| Item | Rule used here |
| --- | --- |
| VAT | 14% standard, 10% and 0% selectable per line |
| Withholding: supplies / contracting | 1% of the net line amount, before VAT |
| Withholding: services | 3% of the net line amount, before VAT |
| Withholding: commission and professional fees | 5% of the net line amount, before VAT |
| Threshold | withheld only when the net is strictly above 300 EGP for supplies and services, 100 EGP for commission |
| Invoice discount | allocated across lines by largest remainder, so the parts add up to the whole cent |
| Reconciliation | the tool checks that the printed parts equal the printed totals, and fails loudly if they do not |

The rates are defaults, not legal advice. Confirm the current rate and threshold with an
accountant before relying on an invoice. Sources checked: NPI Egypt on Form 41
(<https://npiegypt.com/articles/tax-alerts/withholding-tax-form-41-egypt>), Cutme's worked
example (<https://cutme.org/guides/withholding-tax-egypt>), Deloitte's Egypt Tax Highlights 2026
(<https://www.deloitte.com/content/dam/assets-shared/docs/services/tax/2026/dttl-tax-egypt-highlights-2026.pdf>),
and Ecovis's Egypt tax guide (<https://global.ecovis.com/egypt/tax-guide/>).

## Command line

```bash
python3 invoice_totals.py data/example-invoice.json
python3 invoice_totals.py data/example-invoice.json --json
python3 invoice_totals.py data/example-invoice.json --csv
python3 invoice_totals.py data/example-invoice.json --lang ar
```

The example invoice prints a total of 11,400.00 EGP, 300.00 EGP withheld, and 11,100.00 EGP to
receive. A credit note is an invoice with negative quantities; a discount larger than the net is
refused instead of producing a negative total.

## The page

`docs/index.html` is the same calculator in a single page, with no build step and no network
calls. It opens on the worked example above, in Arabic right to left, with an English toggle.
Each line has a credit-note button, because a phone number keyboard has no minus sign, and the
page refuses to mix a positive line with a negative one instead of showing a total that means
nothing.

<!-- LIVE_URL: added in a follow-up commit once the page is serving -->

## Tests

```bash
python3 -m unittest discover -s tests -p 'test_*.py'   # 61 tests, Python engine
node tests/test_invoice_js.js                          # 107 checks, browser engine
```

The second suite replays `tests/expected-totals.json`, which the Python engine generated for twelve
invoices (threshold boundaries, fractional quantities, an awkward discount split, a credit note),
so the page and the command line cannot drift apart without a test failing.

## Licence

MIT.
