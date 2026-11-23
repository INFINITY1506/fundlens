# Holdings drop folder

Raw AMC month-end portfolio files live here, one folder per AMC and month:

```
data/raw/holdings/<slug>/<YYYY-MM>/<files as downloaded>
```

Everything here except this README is gitignored. Downloaded `.zip` files are fine; their Excel
members are extracted next to them automatically.

## Automatic (no action needed)

`uv run python -m fundlens.ingest holdings` downloads these itself: `ppfas`, `nippon`, `dsp`.

## Manual: download in a browser and drop the files in

| slug | AMC | Where | Schemes we care about most |
|---|---|---|---|
| `hdfc` | HDFC Mutual Fund | hdfcfund.com → Statutory Disclosure → Portfolio → Monthly Portfolio | Flexi Cap, Mid Cap, Small Cap, Large Cap |
| `sbi` | SBI Mutual Fund | sbimf.com/portfolios → Frequency: Monthly | Large Cap, Small Cap, Contra, Focused |
| `icici` | ICICI Prudential | icicipruamc.com → Downloads → Monthly Portfolio Disclosures | Large Cap, Value |
| `kotak` | Kotak Mahindra | kotakmf.com → Information → Portfolios → Monthly | Mid Cap, Flexi Cap, Small Cap |
| `axis` | Axis | axismf.com → Statutory Disclosures → Monthly Portfolio | Large Cap, Midcap, ELSS Tax Saver |
| `mirae` | Mirae Asset | miraeassetmf.co.in/downloads/portfolio → Monthly | Large Cap, Large & Midcap |
| `uti` | UTI | utimf.com/downloads/consolidate-all-portfolio-disclosure | Flexi Cap, Nifty 50 Index |
| `absl` | Aditya Birla Sun Life | mutualfund.adityabirlacapital.com/forms-and-downloads/portfolio | Large Cap |
| `quant` | quant | quantmutual.com → Statutory Disclosures → Portfolio | Small Cap |
| `motilal` | Motilal Oswal | motilaloswalmf.com/downloads/scheme-portfolio-details | Midcap, Flexi Cap |

Example: the October 2026 HDFC file goes in `data/raw/holdings/hdfc/2026-10/`.
Then run `uv run python -m fundlens.ingest holdings --portfolio-month 2026-10 --offline` and check
the printed status counts and `data/processed/holdings_report.csv` (`unmatched` rows need an alias
in that AMC's adapter; `weight_out_of_range` means the sheet layout needs adapter work).
