# حاسبة الفاتورة / Invoice totals

A freelancer in Egypt quotes 10,000 EGP for a month of consulting, adds VAT, sends an invoice for
11,400, and the client transfers 11,100. The 300 EGP gap is withholding on account of tax, and
most invoice templates never show it: they print a total that is not the amount that arrives.
This tool prints both, and refuses to print numbers that do not add up.

Those figures are one illustrative case, with the line set to services at 14% VAT. A different
withholding category, or the 10% VAT that applies to professional services, gives different
numbers. The tool does not decide either for you.

**One idea: withholding is charged on the net before VAT and only when the net passes a
threshold, so the invoice total and the amount you actually receive are two different numbers
that both have to be on the page.** It would be used for real by a freelancer checking what a
client will actually pay, and by the accountant on the paying side, who has to withhold and
remit on Form 41.

## The rules it applies

| Item | Rule used here |
| --- | --- |
| VAT | 14% standard, 10% for professional services, 0% selectable per line |
| Withholding: contracting, supplies and purchases | 1% |
| Withholding: services | 3% |
| Withholding: commission and brokerage | 5% |
| Withholding: non-commercial professions | 5% |
| Threshold | withheld only when the line net is strictly above 300 EGP for the first three, and strictly above 100 EGP for the professions |
| Base | each line's net after its own discount, before VAT |
| Invoice discount | allocated across lines by largest remainder, so the parts add up to the whole cent |
| Reconciliation | the tool checks that the printed parts equal the printed totals, and fails loudly if they do not |

Which category an invoice falls into is the user's decision, not the tool's: the category sets
both the rate and the threshold, and it is the classification an accountant argues about. Every
line starts at "none", and nothing is withheld until a category is chosen.

What the rates rest on, checked on 10 December 2026:

- Article 59 of the Income Tax Law (Law 91 of 2005, as substituted by Law 53 of 2014) withholds
  from every amount above 300 EGP paid as commission, brokerage, or consideration for purchases,
  supplies, contracting or services; the rates come from the Minister of Finance decree issued
  under it (Decree 405 of 2018). <https://fahmqanon.com/laws/91-2005/59>
- Article 70 withholds 5% from every amount above 100 EGP paid to the non-commercial professions
  it designates, and fixes that 5% itself rather than leaving it to a decree.
  <https://fahmqanon.com/laws/91-2005/70>
- The ETA's e-invoicing validation rules compute withholding on each line at its rate, on the net
  line amount after trade discounts and without VAT.
  <https://npiegypt.com/articles/tax-alerts/withholding-tax-form-41-egypt>
- VAT is 14% standard, with professional services on a 10% schedule rate; exports and free-zone
  supplies are zero-rated.
  <https://www.deloitte.com/content/dam/assets-shared/docs/services/tax/2026/dttl-tax-egypt-highlights-2026.pdf>

Three things the tool does not do, and you should know:

- Commission or brokerage paid to an individual outside the exercise of their profession is
  taxed at 20% under articles 56 and 57 of the same law, not withheld on account.
- Enterprises covered by Law 6 of 2025 (annual turnover up to EGP 20 million) sit outside the
  withholding system in both directions.
- Form 41 is filed by the payer, not by the freelancer. The payer withholds and remits by the end
  of April, July, October and January, and the freelancer gets the withheld amount back as an
  advance against their own income tax. Below the threshold nothing is withheld, but the payer
  still reports dealings above EGP 300 on Form 46 each quarter.

The rates and thresholds are set by decree and change. Confirm them, and your own category, with
an accountant before relying on an invoice.

## Command line

```bash
python3 invoice_totals.py data/example-invoice.json
python3 invoice_totals.py data/example-invoice.json --json
python3 invoice_totals.py data/example-invoice.json --csv
python3 invoice_totals.py data/example-invoice.json --lang ar
```

The bundled example is a freelance web developer's month: two service lines and one supplies
line, one of them with a 10% discount, all at 14% VAT. It prints a subtotal of 31,000.00 EGP, a
2,000.00 discount, 29,000.00 net, 4,060.00 VAT, an invoice total of 33,060.00, 810.00 withheld,
and 32,250.00 to receive. A credit note is an invoice with negative quantities; a discount larger
than the net is refused instead of producing a negative total.

## The page

`docs/index.html` is the same calculator in a single page, with no build step and no network
calls. It opens on the worked example above, in Arabic right to left, with an English toggle.
Each line has a credit-note button, because a phone number keyboard has no minus sign, and the
page refuses to mix a positive line with a negative one instead of showing a total that means
nothing.

Live: <https://hamza44ahmed55.github.io/03-invoice-totals/>

## Tests

```bash
python3 -m unittest discover -s tests -p 'test_*.py'   # 64 tests, Python engine
node tests/test_invoice_js.js                          # 124 checks, browser engine
```

The second suite replays `tests/expected-totals.json`, which the Python engine generated for
fourteen invoices (threshold boundaries for every category, fractional quantities, an awkward
discount split, a credit note), so the page and the command line cannot drift apart without a
test failing.

## Licence

MIT.
