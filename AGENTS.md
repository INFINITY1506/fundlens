# AGENTS.md — FundLens

> Single source of truth for this project. Any agent (Claude Code, Codex, …) must be able to
> continue from this file + `git log` alone. Describe the code **as it is**, not as planned.
> Keep under ~400 lines; long reference material goes in `docs/`.

## Project

FundLens is an Indian mutual fund **overlap and cost analyzer**. A retail investor uploads their
password-protected CAMS/KFintech Consolidated Account Statement (CAS) PDF and sees: (1) a pairwise
overlap heatmap between their equity funds, (2) look-through exposure — their real top-20 stocks and
sector split across all funds combined, (3) annual cost in ₹ (Σ value × TER) plus the extra ₹ paid
for regular plans vs direct, and (4) redundancy flags for fund pairs whose overlap exceeds a
threshold (default 50%). A "Try sample portfolio" button works with no upload.
**Target user:** Indian retail investors holding 4–6 equity funds who believe they are diversified.
**Done means:** live Streamlit Cloud demo works with the sample portfolio; ruff + pytest pass in
GitHub Actions; README explains the project to a recruiter in 60 s; this file lets Codex take over cold.
**Out of scope (v1):** debt fund analysis, fund recommendations, user accounts, storing portfolios.
The UI must show: "Informational only, not investment advice."

Formulas (stocks matched by ISIN, weights in %):
- `Overlap(A,B) = Σ_{s ∈ A∩B} min(w_A(s), w_B(s))`
- `LookThrough(s) = Σ_f (value_f / total_value) × w_f(s)`
- `AnnualCost = Σ_f value_f × TER_f / 100`; `RegularPlanExtra = Σ_{f regular} value_f × (TER_reg − TER_dir) / 100`

## Status

- **Phase:** Day 2 of 7 complete. Next: Day 3 (CAS parsing, scheme matching, sample portfolio).
- **Summary:** Reference data (scheme master, TER) and holdings for 123 schemes from PPFAS, Nippon
  India and DSP (as of 2026-10-31) are ingested and tested (74 tests). The other 10 big AMCs block
  scripts and wait on manual file drops. Repo: https://github.com/INFINITY1506/fundlens
  (private for now); CI is green on GitHub.
- **Last updated:** 2026-11-23

## Resume protocol

1. Read this whole file.
2. `git status` and `git log --oneline -15`.
3. `uv sync` then `uv run pytest -q`, `uv run ruff check .`, `uv run ruff format --check .`;
   all must pass before new work. If they don't, fixing that is the first task.
4. Continue the **first unchecked item in Next up**. Commit small (`feat:`, `fix:`, `docs:`, `test:`).
5. After each milestone and before ending a session: update Status, checklists, Known issues,
   Session log; commit AGENTS.md together with the code it describes.

## Quickstart

```bash
brew install uv                          # or: curl -LsSf https://astral.sh/uv/install.sh | sh
uv sync                                  # installs Python 3.12 + deps into .venv
uv run pytest -q                         # tests
uv run ruff check . && uv run ruff format --check .   # lint
uv run python -m fundlens.ingest all     # refresh scheme master + TER + holdings (network)
uv run python -m fundlens.ingest holdings --portfolio-month 2026-10 --offline  # re-parse raw files
```

The Streamlit app does not exist yet (Day 5). Always run commands from the repo root.

## Architecture

```
AGENTS.md / CLAUDE.md      handoff docs (CLAUDE.md just imports this file)
pyproject.toml, uv.lock    deps (py3.12 pinned via .python-version), ruff + pytest config
.github/workflows/ci.yml   GitHub Actions: uv sync --locked, ruff check, ruff format --check, pytest
docs/holdings-coverage.md  which schemes/AMCs are covered and why others are manual
fundlens/                  pure core package, no UI code
  config.py                data paths (override root with FUNDLENS_DATA_DIR), HTTP user agent
  models.py                pydantic: SchemeRecord, TerRecord, HoldingRecord; enums Plan, OptionKind, IsinKind
  text.py                  name_key(): scheme-name normalization used as the cross-source join key
  reference.py             load processed parquet; attach_ter() joins TER onto scheme master by plan
  ingest/
    __main__.py            CLI: python -m fundlens.ingest {nav,ter,holdings,all} [--month MM-YYYY]
                           [--portfolio-month YYYY-MM] [--amc slug,...] [--offline]
    amfi_nav.py            fetch + parse AMFI NAVAll.txt -> SchemeRecord (one per ISIN)
    amfi_ter.py            fetch + parse AMFI TER Excel export -> TerRecord (latest per scheme)
  holdings/
    sebi.py                generic parser for the SEBI month-end portfolio sheet -> ParsedSheet
    sources.py             AmcSource dataclass; page link scraping, download, safe zip extract
    normalize.py           match sheet titles to scheme master, quality gates, harmonize labels
    adapters/              one module per AMC: ppfas.py, nippon.py, dsp.py (auto download),
                           manual.py (10 manual-drop AMCs); __init__.py holds REGISTRY
tests/                     pytest; synthetic fixtures only (fake ISINs INE000…/INF000…, fake names)
  holdings_fixtures.py     builders for synthetic SEBI-format sheets
data/
  raw/                     gitignored downloads (amfi/…, holdings/<slug>/<YYYY-MM>/…)
  raw/holdings/README.md   exact instructions for manual file drops (tracked)
  processed/               committed outputs the app reads:
                           scheme_master.parquet, ter.parquet, holdings.parquet, holdings_report.csv
```

**Data flow (current):**
- AMFI NAVAll.txt → `amfi_nav.parse_navall` → `scheme_master.parquet`
- AMFI TER xlsx → `amfi_ter.parse_ter_excel` → `ter.parquet`; `reference.attach_ter` adds TER per ISIN
- AMC portfolio xlsx/zip → `sources.excel_files` → every sheet → `sebi.parse_portfolio_sheet` →
  `normalize.normalize_amc` (title → scheme master match, status per sheet) → `harmonize_labels` →
  `holdings.parquet` + `holdings_report.csv`

**Join keys:** a CAS gives an ISIN → `scheme_master` row → `scheme_name_key` → holdings rows and
TER row. All plans/options of one scheme share one portfolio, so holdings are keyed by
`scheme_name_key`; `holdings.scheme_isin` is just the canonical Direct-Growth ISIN for display.

**Planned flow:** CAS PDF (bytes, in memory) → casparser → holdings by ISIN → join the above →
analytics (overlap, look-through, cost, redundancy) → Streamlit.

## Data sources

| Source | Location | Refresh | As-of | Output |
|---|---|---|---|---|
| AMFI scheme master + NAV | https://portal.amfiindia.com/spages/NAVAll.txt | `python -m fundlens.ingest nav` | NAV date 2026-11-24 | `scheme_master.parquet` |
| AMFI TER | https://www.amfiindia.com/api/populate-te-rdata-revised?MF_ID=All&Month=MM-YYYY&strCat=-1&strType=-1&excel=true | `python -m fundlens.ingest ter` | TER date 2026-11-24 | `ter.parquet` |
| PPFAS portfolios | https://amc.ppfas.com/downloads/portfolio-disclosure/ (one xlsx per scheme) | `ingest holdings` (auto) | 2026-10-31 | `holdings.parquet` |
| Nippon India portfolios | https://mf.nipponindiaim.com/investor-service/downloads/factsheet-portfolio-and-other-disclosures | auto | 2026-10-31 | `holdings.parquet` |
| DSP portfolios | https://www.dspim.com/mandatory-disclosures/portfolio-disclosures (month-end zip) | auto | 2026-10-31 | `holdings.parquet` |
| HDFC, SBI, ICICI, Kotak, Axis, Mirae, UTI, ABSL, quant, Motilal | manual drop, see `data/raw/holdings/README.md` | drop files, run `--offline` | — | — |

Holdings cover 123 schemes / 941 stocks; 9 of the 31 target popular schemes. Details and the
per-AMC probe results: [docs/holdings-coverage.md](docs/holdings-coverage.md).

**NAVAll.txt quirks:** 8 semicolon fields
(`Scheme Code;ISIN Payout/Growth;ISIN Reinvestment;Scheme Name;Plan;Option;NAV;Date`), CRLF.
Section headers look like `Open Ended Schemes(Equity Scheme - Large Cap Fund)` (may contain nested
parens); any other non-`;` line is an AMC name (one, `IL&FS Mutual Fund (IDF)`, contains parens).
~40% of rows have empty Plan/Option (ETFs, FMPs, legacy plans): plan is inferred from the name, else
`Unknown`. Missing ISINs are `-`. Option text is free-form with typos (`IDWC`, `DCW PAYOUT`).
Some AMFI names carry suffixes like `(Existing Number of Segregated Portfolios - 2)` or
`(erstwhile Bluechip Fund)`. Overnight/liquid funds publish **next-day** NAV dates.

**TER quirks:** No ISIN and no AMC column; join on `name_key(scheme_name)`. One row per scheme per
day; we keep the latest date. Total TER = BER + brokerage + transaction cost + statutory levies.
Bottom ~13 rows are a disclaimer. ETFs have only one plan's TER. Don't use the paginated JSON
variant (100 rows/page, 20–30 s per page); the Excel export takes ~11 s for the whole month.

**AMC portfolio quirks:** All three auto AMCs use the SEBI template (title, "as on <date>", header
row with ISIN / Name of the Instrument / Industry / % to Net Assets or % to NAV) but differ in
column order, header line breaks (`% to Net\n Assets`), `Sub Total` vs `Subtotal`, and weights as
fractions (0.0749) or strings (`$0.00%`). Titles wrap across lines. Nippon's `.xls` is really xlsx
and has an `Index` sheet (skipped, no table). DSP zip names change format every month and DSP lists
REITs inside the equity block with no label. PPFAS also publishes a combined `.xls` we ignore.
DSP abbreviates "Quality" as "Qlty" (alias in `adapters/dsp.py`).

## Decisions

| Date | Decision | Why |
|---|---|---|
| 2026-11-23 | Installed `uv` via Homebrew on the dev machine | Stack mandates uv; it was not installed |
| 2026-11-23 | Commit `data/processed/*` (~700 KB total); keep `data/raw/` gitignored | Streamlit Cloud app must run without network ingest; raw files are big, third-party, regenerable |
| 2026-11-23 | Scheme master is one row per **ISIN** (payout and reinvestment ISINs exploded) | CAS statements identify holdings by the exact ISIN of the option held |
| 2026-11-23 | Duplicate ISINs: keep the row with the latest NAV date | A few ISINs repeat across sections; latest is the live one |
| 2026-11-23 | TER joined by normalized scheme name (`name_key`), not fuzzy matching | TER file has no ISIN; exact match covers 795/796 open-ended equity schemes; `validate="many_to_one"` guards it |
| 2026-11-23 | Use the AMFI TER **Excel** export, current month with fallback to previous | One fast request vs ~450 slow paginated JSON calls |
| 2026-11-23 | TER uses **Total TER** (incl. brokerage + levies), not BER alone | That is what the investor actually pays |
| 2026-11-23 | Unknown plan with both TERs published → `ter_pct` NaN | Never guess; UI should show "TER unknown" |
| 2026-11-23 | Fetch code separate from pure `parse_*` functions | Parsers are unit-testable offline with synthetic fixtures |
| 2026-11-23 | pytest `pythonpath = ["."]` | Editable-install `.pth` gets hidden on this macOS machine (see Known issues) |
| 2026-11-23 | One generic SEBI-sheet parser; per-AMC adapters only add download, aliases, instructions | All observed AMC files share the SEBI template; per-AMC parsers would duplicate logic. Add AMC-specific parsing only when a real file needs it |
| 2026-11-23 | Holdings = equity sections only (domestic + foreign); arbitrage blocks excluded | Arbitrage positions are hedged with short futures, so no real stock exposure |
| 2026-11-23 | REIT/InvIT units excluded (label blocks + ISIN security type `25`) | "Top stocks" should be stocks; DSP lists REITs unlabelled inside equity |
| 2026-11-23 | Schemes in AMFI "Arbitrage" categories excluded entirely | Their equity is fully hedged; exposure would mislead |
| 2026-11-23 | Holdings keyed by `scheme_name_key`; `scheme_isin` = Direct-Growth ISIN | All plans/options share one portfolio; spec asked for scheme_isin |
| 2026-11-23 | Title matching: exact key → spaces-removed key → AMFI-parenthetical-stripped key, only if unique in the AMC; else `unmatched`. No fuzzy matching | Fuzzy matches like "Nifty 50" vs "Nifty Next 50" would silently attach wrong holdings |
| 2026-11-23 | One sector and one name per stock ISIN (most common across AMCs; case-insensitive spelling) | Sector chart must not split "Banks" by AMC spelling; foreign stocks get one taxonomy |
| 2026-11-23 | Weights stored 0–100; sheet sums ≤ 1.5 treated as fractions; sheets > 105% rejected | Robust scale detection; > 105% means a mis-parse |
| 2026-11-23 | Do not bypass bot protection (HDFC 403, Kotak Radware, token APIs); use manual drops | Spec allows manual drops; bypassing is fragile and inappropriate |
| 2026-11-23 | GitHub repo created **private**; user will make it public later | User's instruction |
| 2026-11-23 | CI pins `actions/checkout@v7`, `astral-sh/setup-uv@v10.3.3` (exact; setup-uv has no moving major tag) | v4/v6 ran on deprecated Node 20; v10.4.0 was only 3 days old |
| 2026-11-23 | Portfolio month default = previous month end | AMCs publish month-end portfolios ~10 days after month end |

## Done / In progress / Next up

### Done
- [x] `AGENTS.md` + `CLAUDE.md`; privacy `.gitignore` (blocks `*.pdf` everywhere, `data/raw/**`)
- [x] Scaffold: uv project, `fundlens/` package, ruff + pytest config, CI workflow file
- [x] Scheme master ingest + tests; TER ingest + `reference.attach_ter` + tests
- [x] Day 2: `HoldingRecord`, generic SEBI parser, PPFAS/Nippon/DSP auto adapters, 10 manual-drop
      AMC entries, normalizer with status report, `ingest holdings` CLI, 42 holdings tests
- [x] Processed data committed: scheme master + TER (2026-11-24), holdings (2026-10-31)
- [x] GitHub repo `INFINITY1506/fundlens` (private), CI green, CI badge in README

### In progress
- (nothing)

### Next up
1. [ ] Day 3: add `casparser` dependency; write `fundlens/cas.py` with
       `parse_cas(pdf_bytes: bytes, password: str) -> Portfolio` (pydantic: list of
       `PortfolioHolding(isin, scheme_name, units, value_inr, plan)`), all in memory. casparser
       may require a file path. If it does, check whether it accepts a file-like `BytesIO`
       before considering any temp file (temp files are forbidden by the privacy rules). Drop
       PAN/email/phone/folio fields right after parsing. Fall back to pdfplumber if casparser
       can't read bytes.
2. [ ] Day 3: CAS tests: build a synthetic CAS-like structure (casparser's output dict) with fake
       data; do not commit any PDF. Test wrong password → clear error type.
3. [ ] Day 3: `fundlens/matching.py`: map CAS holdings to scheme master by ISIN; fallback fuzzy
       name match (add `rapidfuzz`) restricted to same AMC, with score threshold, flagged
       `matched_by="name"` in the result so the UI can show it.
4. [ ] Day 3: `fundlens/sample.py`: synthetic sample portfolio of 5 **covered** funds so overlap
       is visible, e.g. Parag Parikh Flexi Cap (Direct), Nippon India Large Cap (Regular),
       Nippon India Multi Cap (Regular), DSP Flexi Cap (Direct), Nippon India Small Cap
       (Regular), with fake ₹ values. Use ISINs from `scheme_master.parquet`.
5. [ ] Day 4: analytics core (overlap, look-through, cost, redundancy) + hand-calculated tests.
       Funds whose `scheme_name_key` is not in holdings → "not analyzed" (never guess).
6. [ ] Day 5: Streamlit UI (upload, sample button, heatmap, exposure charts, cost card, as-of dates).
7. [ ] Day 6: error handling (wrong password, unsupported CAS, unknown funds), deploy, screenshots.
       Streamlit Community Cloud needs the repo to be **public** (or a paid plan); ask the user
       to flip visibility before deploying.
8. [ ] Day 7: README, polish, 150-word LinkedIn draft.
9. [ ] Any time: when the user drops HDFC/SBI/ICICI/Kotak/… files, run
        `python -m fundlens.ingest holdings --offline`, fix `unmatched` (aliases) or
        `weight_out_of_range` (layout) rows in `holdings_report.csv`, update docs/holdings-coverage.md.

## Known issues & gotchas

- **Hidden `.pth` on macOS:** on the dev machine (repo under `~/Desktop`), the editable-install file
  `.venv/lib/python3.12/site-packages/_editable_impl_fundlens.pth` gets the macOS `hidden` flag,
  and Python 3.12 skips hidden `.pth` files, so `import fundlens` fails outside the repo root. Tests
  are immune (`pythonpath`); `python -m …` and `python -` from the repo root work because cwd is on
  `sys.path` (but `python -I` does not). Fix if needed: `chflags nohidden .venv/lib/python3.12/site-packages/*.pth`.
- **Coverage gap:** only 9/31 target popular schemes have holdings (no HDFC/SBI/ICICI/Kotak/Axis/
  Mirae/UTI/ABSL/quant/Motilal) until the user drops files. Manual-AMC layouts are **unverified**.
- **Hybrid/BAF equity is overstated when an AMC doesn't separate hedged stock** (e.g. Nippon India
  Balanced Advantage shows ~73% equity with no arbitrage block). Pure equity funds are unaffected.
- Equity % below 100 for funds holding cash/debt/arbitrage is correct (e.g. Parag Parikh Flexi Cap
  85.3%); look-through must use weights as-is and not rescale them to 100.
- TER unmatched open-ended equity schemes (2026-11): `Tata Quant Fund` (absent from TER file) and
  `NAVI ELSS TAX SAVER NIFTY50 INDEX FUND` (TER spells it `Nifty 50`). They get `ter_pct = NaN`.
- `latest NAV date` can be **tomorrow** (overnight funds publish ahead); this is real, not a bug.
- `.gitignore` ignores everything under `data/raw/` except `.gitkeep` and `holdings/README.md`.
- In pandas, use `df["col"]`, never `df.col`, for columns named `isin`, `eq`, etc. (DataFrame methods).

## Session log

| Date | Agent | Changed | Left |
|---|---|---|---|
| 2026-11-23 | Claude Code | Created private GitHub repo, pushed, CI green; bumped CI actions to Node 24 versions; README CI badge | Day 3 |
| 2026-11-23 | Claude Code | Day 2: generic SEBI parser, PPFAS/Nippon/DSP adapters, manual-drop registry, normalizer + report, holdings.parquet (123 schemes), 42 tests, coverage doc | GitHub push (awaiting OK); manual AMC files; Day 3 |
| 2026-11-23 | Claude Code | Day 1: repo, AGENTS.md/CLAUDE.md, .gitignore, uv scaffold, CI workflow, NAVAll + TER ingest with tests, processed parquet | — |
