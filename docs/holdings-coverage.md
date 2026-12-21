# Holdings coverage

Source of truth: `data/processed/holdings_report.csv` (one row per parsed sheet, with status) and
`data/processed/holdings.parquet`. This page is a snapshot for humans.

## Snapshot: portfolios as of 2026-11-30 (ingested 2026-12-21)

- **123 schemes, 7,431 holdings, 931 distinct stocks** from 3 AMCs (PPFAS 5, Nippon India 63, DSP 55).
- Sheet statuses: 123 `ok`, 83 `no_equity` (debt / liquid / FoF / index sheets), 2 `excluded_category`
  (arbitrage funds).

### Popular-scheme target list (31 schemes)

Covered (9): Parag Parikh Flexi Cap (Oct: 37 stocks, 85.3% equity, rest is debt/cash/arbitrage),
Parag Parikh ELSS Tax Saver, Nippon India Small Cap (259), Large Cap, Growth Mid Cap, Multi Cap,
DSP Midcap, DSP ELSS Tax Saver, DSP Flexi Cap.

Missing (22), waiting on manual file drops (see `data/raw/holdings/README.md`):
HDFC Flexi Cap / Mid Cap / Small Cap / Large Cap; SBI Large Cap / Small Cap / Contra / Focused;
ICICI Prudential Large Cap / Value; Kotak Mid Cap / Flexi Cap; Axis Large Cap / Midcap / ELSS Tax
Saver; Mirae Asset Large Cap / Large & Midcap; UTI Nifty 50 Index / Flexi Cap; ABSL Large Cap;
quant Small Cap; Motilal Oswal Flexi Cap.

## Why each AMC is automatic or manual (probed 2026-11-23)

| AMC | Result |
|---|---|
| PPFAS | Static page lists one `.xlsx` per scheme per month |
| Nippon India | Static page lists `NIMF-MONTHLY-PORTFOLIO-<d>-<Mon>-<yy>.xls` (actually xlsx) |
| DSP | Static page lists a month-end `.zip` (names vary a lot month to month) |
| HDFC | 403 to scripts |
| Kotak | Radware bot wall |
| ICICI Prudential | Redirects to `archive.icicipruamc.com`, which does not resolve |
| SBI | Portfolio API needs a browser-session access token |
| Mirae, ABSL | Links fetched by session-bound AJAX calls |
| Axis, UTI, Motilal | Links rendered by JavaScript, no static file links |
| quant | Static links are commission disclosures only |

We do not try to get around bot protection.
