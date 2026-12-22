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

- **Phase:** All 7 days done. **Live:** https://fundlens-783086777020.asia-south1.run.app/?sample=1 (Google Cloud Run, deployed commit
  2e3acdb). Remaining: user trial with a real CAS, more AMC holdings files.
- **Summary:** End-to-end app works locally: CAS upload (in memory) or sample → matching → analytics
  → Streamlit UI with heatmap, top-20 stocks, sectors, cost, not-analyzed list (146 tests, incl.
  headless AppTest driving the real upload form). Dockerfile builds and runs (CI smoke-tests it). Holdings cover 123 schemes (PPFAS, Nippon India, DSP; as of 2026-11-30);
  10 big AMCs wait on manual file drops. casparser not yet run on a real CAS (agent has none).
  Repo: https://github.com/INFINITY1506/fundlens (**public** since 2026-12-21); CI green.
- **Last updated:** 2026-12-21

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
uv run streamlit run streamlit_app.py    # app at http://localhost:8501 ; add ?sample=1 to auto-load sample
docker build -t fundlens . && docker run --rm -p 8501:8501 fundlens   # same app in a container
```

Always run commands from the repo root.

## Architecture

```
AGENTS.md / CLAUDE.md      handoff docs (CLAUDE.md just imports this file)
pyproject.toml, uv.lock    deps (py3.12 pinned via .python-version), ruff + pytest config
.github/workflows/ci.yml   GitHub Actions: job lint-and-test (uv sync --locked, ruff, pytest) and job
                           docker-build (build image, wait for HEALTHCHECK, curl /_stcore/health)
Dockerfile, .dockerignore  2-stage uv build (deps only), non-root user, data/processed baked in,
                           no tests/docs/raw data/PDFs in the image (~1 GB, mostly pandas/pyarrow)
docs/holdings-coverage.md  which schemes/AMCs are covered and why others are manual
fundlens/                  pure core package, no UI code
  config.py                data paths (override root with FUNDLENS_DATA_DIR), HTTP user agent
  models.py                pydantic: SchemeRecord, TerRecord, HoldingRecord; enums Plan, OptionKind, IsinKind
  text.py                  name_key(): scheme-name normalization used as the cross-source join key
  reference.py             load processed parquet; attach_ter() joins TER onto scheme master by plan;
                           load_reference() -> ReferenceData (schemes+TER, holdings)
  cas.py                   parse_cas(pdf_bytes, password) -> Portfolio, in memory; CasError subclasses
                           WrongPasswordError / UnsupportedCasError / EmptyPortfolioError
  matching.py              ReferenceData; match_portfolio() -> list[MatchedHolding] (ISIN, then
                           guarded name fallback); adds plan, TER, has_holdings
  sample.py                sample_portfolio(): fictional 7-fund Portfolio with real ISINs, fake values
  analytics.py             analyze() -> AnalysisResult: overlap matrix, look_through, sector_exposure,
                           annual_cost, redundancy_flags, not_analyzed_reason (pure, hand-tested)
  formatting.py            ₹ with Indian grouping (₹11,00,000), compact (₹11.0 L / ₹2.30 Cr), %
streamlit_app.py           Streamlit entry point (repo root, Streamlit Cloud default): calls app.page.main
app/                       UI only, no analysis logic
  page.py                  layout, upload form, sample button (+ ?sample=1), session state, sections
  charts.py                Plotly builders: overlap_heatmap, top_stocks_chart, sector_chart (pure)
.streamlit/config.toml     20 MB upload cap, no telemetry, no browser tracebacks, light/dark accent
docs/screenshots/          README images of the fictional sample (light): overview, exposure, cost
docs/linkedin-post.md      150-word LinkedIn post, links filled in, ready to post
scripts/deploy_cloud_run.sh  deploy HEAD to Cloud Run (git archive → Cloud Build → service `fundlens`)
scripts/deploy_hf_space.sh   alternative: deploy HEAD to a Hugging Face Docker Space (unused so far)
README.md                  recruiter-facing overview: problem, screenshots, run, how it works, privacy,
                           limitations, engineering. Its numbers were checked against code on 2026-12-21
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
tests/                     pytest; synthetic fixtures only (fake ISINs INE000…/INF000…, fake names);
                           test_sample.py is the one test that reads data/processed (public data)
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

- CAS PDF bytes + password → `cas.parse_cas` (casparser on a BytesIO) → `Portfolio` (anonymous,
  summed per ISIN) — or `sample.sample_portfolio()` → `matching.match_portfolio(portfolio,
  load_reference())` → `list[MatchedHolding]` (plan, TER, `has_holdings`)

- `analytics.analyze(matched, reference.holdings, threshold)` → `AnalysisResult` → `app/page.py`
  renders it (charts from `app/charts.py`). `load_reference()` is the only cached object.

## Data sources

| Source | Location | Refresh | As-of | Output |
|---|---|---|---|---|
| AMFI scheme master + NAV | https://portal.amfiindia.com/spages/NAVAll.txt | `python -m fundlens.ingest nav` | NAV date 2026-12-21 | `scheme_master.parquet` |
| AMFI TER | https://www.amfiindia.com/api/populate-te-rdata-revised?MF_ID=All&Month=MM-YYYY&strCat=-1&strType=-1&excel=true | `python -m fundlens.ingest ter` | TER date 2026-12-21 (Dec-2026 file) | `ter.parquet` |
| PPFAS portfolios | https://amc.ppfas.com/downloads/portfolio-disclosure/ (one xlsx per scheme) | `ingest holdings` (auto) | 2026-11-30 | `holdings.parquet` |
| Nippon India portfolios | https://mf.nipponindiaim.com/investor-service/downloads/factsheet-portfolio-and-other-disclosures | auto | 2026-11-30 | `holdings.parquet` |
| DSP portfolios | https://www.dspim.com/mandatory-disclosures/portfolio-disclosures (month-end zip) | auto | 2026-11-30 | `holdings.parquet` |
| HDFC, SBI, ICICI, Kotak, Axis, Mirae, UTI, ABSL, quant, Motilal | manual drop, see `data/raw/holdings/README.md` | drop files, run `--offline` | — | — |

Holdings cover 123 schemes / 931 stocks; 9 of the 31 target popular schemes. The Oct→Nov refresh
ran with no code changes. Details and the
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
| 2026-12-21 | Repo made **public** (user approved) after an audit: no PDFs/secrets; only fake PII in tests | Portfolio project; needed for the LinkedIn repo link |
| 2026-12-21 | Rewrote all commit emails `pradyumansingh@pradyuman.local` → `172903966+INFINITY1506@users.noreply.github.com` and force-pushed (user approved); repo-local `git config user.email` set to it | Machine-local email meant GitHub didn't attribute commits to the user's profile; noreply keeps real email private |
| 2026-11-23 | CI pins `actions/checkout@v7`, `astral-sh/setup-uv@v10.3.3` (exact; setup-uv has no moving major tag) | v4/v6 ran on deprecated Node 20; v10.4.0 was only 3 days old |
| 2026-12-21 | casparser 1.5 for CAS parsing (no pdfplumber fallback needed) | Accepts a file-like object; every parser reuses one pypdfium2 document opened from it, so `BytesIO` keeps parsing in memory. Backend is pypdfium2 (Apache/BSD), not AGPL PyMuPDF. Parsing code writes no files, does no logging and no network I/O (only its CLIs do) |
| 2026-12-21 | `cas.py` raises our own CasError subclasses with fixed messages, `from None` | casparser/pdfium messages could quote statement text; tracebacks must not leak it |
| 2026-12-21 | Keep only the *count* of casparser `parse_warnings` | Warning text can include raw statement lines |
| 2026-12-21 | Portfolio holdings summed per ISIN; zero-unit/zero-value rows dropped | Removes folio numbers entirely; detailed CAS lists fully redeemed schemes |
| 2026-12-21 | Name fallback: AMC-restricted; exact → compact → rapidfuzz ≥ 90 only if differing tokens are near-spellings and best beats runner-up by ≥ 2; ambiguous plan-word collisions → unmatched | "Nifty 50" scores 90.9 vs "Nifty Next 50"; a wrong match silently attaches the wrong portfolio |
| 2026-12-21 | In the name fallback, a CAS name without "Direct" is a Regular plan | Since 2013 schemes have only Direct and Regular plans and statements always label Direct |
| 2026-12-21 | Sample = 7 funds, ₹11 lakh, mostly Regular, 3 heavily overlapping large-cap-ish funds + 1 HDFC fund without holdings | Shows every feature: overlap flags, regular-plan cost, "not analyzed" state |
| 2026-12-21 | `pypdf` as a dev-only dependency | Tests build encrypted PDFs in memory; no PDF fixtures are committed |
| 2026-12-21 | Look-through % is of **total** portfolio value; sectors add "Cash, debt & other" and "Not analyzed" slices (Σ = 100) | Never overstate exposure when some funds lack data; the unknown stays visible |
| 2026-12-21 | Same scheme held in two plans = one fund for overlap/look-through, separate rows for cost | Portfolio is shared; TER differs per plan |
| 2026-12-21 | Redundancy flag is strictly `>` threshold (default 50, slider 20–90) | Spec says "above" |
| 2026-12-21 | Overlap matrix diagonal = fund's own equity % (formula with A=B); UI blanks it | Keeps the function formula-pure; a self-overlap cell is noise in the chart |
| 2026-12-21 | Entry point `streamlit_app.py` at repo root, UI in `app/` | Streamlit Cloud default name; script dir on sys.path avoids the hidden-.pth problem |
| 2026-12-21 | Charts: one sequential blue (0–100 fixed scale) heatmap; ranked horizontal bars for stocks and sectors; non-sector slices neutral gray; "Other sectors" lighter blue; top 12 sectors | dataviz skill: no pie for > 6 parts, color never the only cue, aggregates must not read as a sector |
| 2026-12-21 | Theme via `[theme.light]` / `[theme.dark]` accents only | A plain `[theme]` section pins Streamlit to light and ignores the viewer's dark setting |
| 2026-12-21 | After a successful upload, form/uploader/password keys are rotated (`upload_nonce`) | Makes Streamlit drop the uploaded file and password from widget state |
| 2026-12-21 | `?sample=1` query param auto-loads the sample | Shareable demo link for README/LinkedIn; also lets headless screenshots work |
| 2026-12-21 | Docker image installs only third-party deps (`--no-install-project`) and copies `fundlens/` as files next to `streamlit_app.py` | `config.REPO_ROOT` is derived from the package path; a site-packages install would look for data/ in the wrong place |
| 2026-12-21 | Docker uses uv 0.13.9 (dev machine's version), not 0.14.0 | 0.14.0 was 4 days old |
| 2026-12-22 | Host on **Google Cloud Run** (`asia-south1`, project `project-9ef87aa0-80d4-4a73-830`, service `fundlens`), not Vercel / Streamlit Cloud / HF | User asked the agent to deploy itself; Vercel is serverless and can't hold Streamlit's websockets; Streamlit Cloud and HF needed the user's login; gcloud was already authenticated with billing |
| 2026-12-22 | Cloud Run: min 0 / max 1 instance, 1 vCPU, 1 GiB, concurrency 40, timeout 3600 s, session affinity, public (`--allow-unauthenticated`) | Near-zero cost when idle; websockets need long request timeouts and sticky sessions |
| 2026-12-22 | Deploys ship `git archive HEAD` of only the image's inputs | Uncommitted files, .venv, data/raw and PDFs can never be uploaded |
| 2026-12-21 | Streamlit Cloud: rely on `uv.lock` (no requirements.txt) | Cloud picks uv.lock first among dependency files; Python defaults to 3.12 (docs checked 2026-12-21) |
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
- [x] Day 3: `cas.py` (in-memory casparser wrapper, anonymous Portfolio, safe errors), `matching.py`
      (ISIN + guarded name fallback, ReferenceData), `sample.py`, 30 new tests
- [x] Data refresh 2026-12-21: NAV/TER Dec-2026, holdings 2026-11-30
- [x] Day 4: `analytics.py` + hand-calculated tests; real-data sample check in test_sample.py
- [x] Day 5: Streamlit UI (`streamlit_app.py`, `app/`), formatting helpers, AppTest + chart tests,
      light/dark visual check, README screenshots
- [x] Day 7: README (screenshots, mermaid flow verified with mermaid-cli, numbers verified against
      data), LinkedIn draft (150 words), screenshots re-cropped
- [x] Day 6: UI error tests through the real form (`tests/test_app_errors.py`: wrong password via a
      real encrypted PDF, non-PDF, non-CAS PDF, missing inputs, nothing analyzable, single fund,
      widget reset after upload); Dockerfile + .dockerignore, built and run locally; CI docker job

### In progress
- (nothing)

### Next up
1. [ ] Ask the user to try one real CAS (live app or local): the agent has never seen one. If
       casparser fails, capture only the exception *type* (never content).
2. [ ] Any time: when the user drops HDFC/SBI/ICICI/Kotak/… files, run
       `python -m fundlens.ingest holdings --offline`, fix `unmatched` (aliases) or
       `weight_out_of_range` (layout) rows in `holdings_report.csv`, update docs/holdings-coverage.md,
       commit, then redeploy with `scripts/deploy_cloud_run.sh`.
3. [ ] Monthly (~10th): `uv run python -m fundlens.ingest all`, check status counts and
       `tests/test_sample.py`, commit data/processed, redeploy. If sample figures change, update
       README + docs/linkedin-post.md (4 pairs 53–62%, HDFC Bank in all 6 analyzed funds, ₹5,280/yr).
4. [ ] Optional: continuous deploy from GitHub Actions (needs a GCP service account + Workload
       Identity Federation set up by the user); optional: clean old images in Artifact Registry repo
       `cloud-run-source-deploy` (asia-south1) to keep storage cost near zero.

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
- **casparser is untested on a real CAS** here: unit tests cover the wrapper (synthetic CASData,
  in-memory encrypted PDFs), not casparser's layout parsing. First real run happens with the user.
- **Renamed schemes can't be matched by name** (e.g. "PPFAS Long Term Equity Fund" → "Parag Parikh
  Flexi Cap"; "ICICI Prudential Bluechip" → "Large Cap (erstwhile Bluechip)"); they show as
  unmatched. Real CAS rows carry ISINs, so the ISIN path normally covers them.
- `strip_plan_words` also removes "growth" inside names ("Nippon India Growth Mid Cap" → "nippon
  india mid cap"); applied to both sides, and collisions are treated as ambiguous (none among equity
  schemes as of 2026-12).
- `test_sample.py` depends on committed data: if a refresh breaks it, update `SAMPLE_HOLDINGS`.
- AppTest *can* drive `st.file_uploader` in Streamlit 1.68 (`at.file_uploader[0].set_value((name,
  bytes, mime))`); successful parses are simulated by monkeypatching `app.page.parse_cas` because no
  real CAS exists in this repo (and none may be committed).
- Chart bar color is the light-mode blue `#2a78d6` in both themes (Plotly can't read the Streamlit
  theme); it still clears contrast on the dark surface. Heatmap cell text switches dark/white by
  cell value, not by theme.
- Headless screenshots: Chrome's `--screenshot` only captures Streamlit's loading skeleton; use
  Playwright with `channel="chrome"`, wait for `.js-plotly-plot`, and a tall viewport (Streamlit
  scrolls an inner container, so `full_page` alone stops at the viewport).
- History was rewritten on 2026-12-21 (author emails only; trees identical). A local branch
  `backup/pre-email-rewrite` holds the old history; old SHAs in any notes no longer exist on GitHub.
- **Pushing to GitHub does not redeploy.** Run `scripts/deploy_cloud_run.sh` (≈3 min, Cloud Build).
  Live URL https://fundlens-783086777020.asia-south1.run.app (legacy alias https://fundlens-cd536idu7a-el.a.run.app). After idle, the first
  request cold-starts (~10 s). Verify with `curl $URL/_stcore/health` and open `?sample=1`.
- When gating a commit on checks, chain them with `&&` and never pipe one through `tail`/`head`:
  the pipe hides the exit code (this let a ruff-format failure reach CI on 2026-12-21).
- `.gitignore` ignores everything under `data/raw/` except `.gitkeep` and `holdings/README.md`.
- In pandas, use `df["col"]`, never `df.col`, for columns named `isin`, `eq`, etc. (DataFrame methods).

## Session log

| Date | Agent | Changed | Left |
|---|---|---|---|
| 2026-12-22 | Claude Code | Deployed to Cloud Run (scripts for Cloud Run + HF Spaces); verified live sample, live upload (wrong-password path) and that logs hold no upload data; README + LinkedIn links | Real-CAS trial (user), more AMC files |
| 2026-12-21 | Claude Code | Audited repo, rewrote commit emails to GitHub noreply (force-push), made repo public, filled LinkedIn repo link | Deploy + demo link (user), real-CAS trial (user) |
| 2026-12-21 | Claude Code | Day 7: README, LinkedIn draft, screenshots; verified README figures and diagram | Deploy + demo link (user), real-CAS trial (user) |
| 2026-12-21 | Claude Code | Day 6: UI error tests via real form, Dockerfile (built + run locally, healthy, non-root, no dev deps), CI docker job; checked Streamlit Cloud docs | Deploy (needs user login), real-CAS trial, Day 7 |
| 2026-12-21 | Claude Code | Day 4 analytics (+hand tests); Day 5 Streamlit UI, charts, formatting, AppTest, light/dark check, screenshots | Day 6: errors, Dockerfile, deploy (needs public repo) |
| 2026-12-21 | Claude Code | Day 3: cas.py (casparser, in memory), matching.py, sample.py, 30 tests; data refresh (holdings 2026-11-30) | Day 4 analytics |
| 2026-11-23 | Claude Code | Created private GitHub repo, pushed, CI green; bumped CI actions to Node 24 versions; README CI badge | Day 3 |
| 2026-11-23 | Claude Code | Day 2: generic SEBI parser, PPFAS/Nippon/DSP adapters, manual-drop registry, normalizer + report, holdings.parquet (123 schemes), 42 tests, coverage doc | GitHub push (awaiting OK); manual AMC files; Day 3 |
| 2026-11-23 | Claude Code | Day 1: repo, AGENTS.md/CLAUDE.md, .gitignore, uv scaffold, CI workflow, NAVAll + TER ingest with tests, processed parquet | — |
