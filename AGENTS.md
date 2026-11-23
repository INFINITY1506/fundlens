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

- **Phase:** Day 1 of 7 complete. Next: Day 2 (holdings adapters).
- **Summary:** Scaffold, CI workflow, scheme master (18,288 ISINs) and TER (2,190 schemes) ingest
  are working and tested (32 tests). No GitHub remote yet, so CI has not run on GitHub.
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
uv run python -m fundlens.ingest all     # refresh AMFI scheme master + TER (~15 s, network)
uv run python -m fundlens.ingest all --offline        # re-parse cached data/raw/amfi/* only
```

The Streamlit app does not exist yet (Day 5). Always run commands from the repo root.

## Architecture

```
AGENTS.md / CLAUDE.md      handoff docs (CLAUDE.md just imports this file)
pyproject.toml, uv.lock    deps (py3.12 pinned via .python-version), ruff + pytest config
.github/workflows/ci.yml   GitHub Actions: uv sync --locked, ruff check, ruff format --check, pytest
fundlens/                  pure core package, no UI code
  config.py                data paths (override root with FUNDLENS_DATA_DIR), HTTP user agent
  models.py                pydantic models: SchemeRecord, TerRecord; enums Plan, OptionKind, IsinKind
  text.py                  name_key(): scheme-name normalization used as the cross-source join key
  reference.py             load processed parquet; attach_ter() joins TER onto scheme master by plan
  ingest/
    __main__.py            CLI: python -m fundlens.ingest {nav,ter,all} [--month MM-YYYY] [--offline]
    amfi_nav.py            fetch + parse AMFI NAVAll.txt -> SchemeRecord (one per ISIN)
    amfi_ter.py            fetch + parse AMFI TER Excel export -> TerRecord (latest per scheme)
tests/                     pytest; synthetic fixtures only (fake ISINs INF000…, fake scheme names)
  fixtures/navall_sample.txt  CRLF NAVAll sample covering every parser quirk
data/
  raw/                     gitignored downloads (amfi/NAVAll.txt, amfi/ter_MM-YYYY.xlsx, holdings/)
  processed/               committed parquet the app reads: scheme_master.parquet, ter.parquet
```

**Data flow (current):** AMFI NAVAll.txt → `amfi_nav.parse_navall` → `scheme_master.parquet`;
AMFI TER xlsx → `amfi_ter.parse_ter_excel` → `ter.parquet`; at runtime
`reference.attach_ter(master, ter)` gives each ISIN its plan's TER plus both regular and direct TER.
**Planned flow:** CAS PDF (bytes, in memory) → casparser → holdings by ISIN → join scheme master
+ TER + AMC portfolio holdings → analytics (overlap, look-through, cost, redundancy) → Streamlit.

## Data sources

| Source | Location | Refresh | As-of | Output |
|---|---|---|---|---|
| AMFI scheme master + NAV | https://portal.amfiindia.com/spages/NAVAll.txt | `python -m fundlens.ingest nav` (daily file) | NAV date 2026-11-24 | `data/processed/scheme_master.parquet` |
| AMFI TER | https://www.amfiindia.com/api/populate-te-rdata-revised?MF_ID=All&Month=MM-YYYY&strCat=-1&strType=-1&excel=true (backs https://www.amfiindia.com/ter-of-mf-schemes) | `python -m fundlens.ingest ter [--month MM-YYYY]` | TER date 2026-11-24 (Nov-2026 file) | `data/processed/ter.parquet` |
| AMC monthly holdings | not started (Day 2) | — | — | — |

**NAVAll.txt quirks:** 8 semicolon fields
(`Scheme Code;ISIN Payout/Growth;ISIN Reinvestment;Scheme Name;Plan;Option;NAV;Date`), CRLF.
Section headers look like `Open Ended Schemes(Equity Scheme - Large Cap Fund)` (may contain nested
parens); any other non-`;` line is an AMC name (one, `IL&FS Mutual Fund (IDF)`, contains parens).
~40% of rows have empty Plan/Option (ETFs, FMPs, legacy plans): plan is inferred from the name, else
`Unknown`. Missing ISINs are `-`. Option text is free-form with typos (`IDWC`, `DCW PAYOUT`).
Category labels are inconsistent (`Equity Scheme - …` vs `Equity Schemes - …`). Matured schemes
stay listed with an old NAV date. Overnight/liquid funds publish **next-day** NAV dates.

**TER quirks:** No ISIN and no AMC column; join on `name_key(scheme_name)`. One row per scheme per
day; we keep the latest date. Total TER = BER + brokerage + transaction cost + statutory levies (new
SEBI 2026 BER regime); we store total and BER for both plans. Bottom ~13 rows are a disclaimer.
ETFs have only one plan's TER. The JSON (non-excel) variant is capped at 100 rows/page and takes
20–30 s per page — do not use it. Excel export of a full month takes ~11 s.

## Decisions

| Date | Decision | Why |
|---|---|---|
| 2026-11-23 | Installed `uv` via Homebrew on the dev machine | Stack mandates uv; it was not installed |
| 2026-11-23 | Commit `data/processed/*.parquet` (~600 KB total); keep `data/raw/` gitignored | Streamlit Cloud app must run without network ingest; raw files are big, third-party, regenerable |
| 2026-11-23 | Scheme master is one row per **ISIN** (payout and reinvestment ISINs exploded) | CAS statements identify holdings by the exact ISIN of the option held |
| 2026-11-23 | Duplicate ISINs: keep the row with the latest NAV date | A few ISINs repeat across sections; latest is the live one |
| 2026-11-23 | TER joined by normalized scheme name (`name_key`), not fuzzy matching | TER file has no ISIN; exact normalized match covers 795/796 open-ended equity schemes and no name key is shared across AMCs. `merge(validate="many_to_one")` guards this |
| 2026-11-23 | Use the AMFI TER **Excel** export, current month with fallback to previous month | One fast request vs ~450 slow paginated JSON calls |
| 2026-11-23 | TER uses **Total TER** (incl. brokerage + levies), not BER alone | That is what the investor actually pays |
| 2026-11-23 | Unknown plan with both TERs published → `ter_pct` NaN | Never guess; UI should show "TER unknown" |
| 2026-11-23 | Fetch code is separate from pure `parse_*` functions | Parsers are unit-testable offline with synthetic fixtures |
| 2026-11-23 | pytest `pythonpath = ["."]` | Editable-install `.pth` gets hidden on this macOS machine (see Known issues) |

## Done / In progress / Next up

### Done
- [x] `AGENTS.md` + `CLAUDE.md`; privacy `.gitignore` (blocks `*.pdf` everywhere, `data/raw/**`)
- [x] Scaffold: uv project, `fundlens/` package, ruff + pytest config, CI workflow file
- [x] Scheme master ingest (`fundlens/ingest/amfi_nav.py`) + tests
- [x] TER ingest (`fundlens/ingest/amfi_ter.py`) + `reference.attach_ter` + tests
- [x] Processed parquet committed (as of 2026-11-24)

### In progress
- (nothing)

### Next up
1. [ ] **Push to GitHub and confirm CI is green** (needs the user's OK to create the repo; `gh` is
       logged in). Then add a CI badge to README.
2. [ ] Day 2: pick ~25 popular equity schemes across the largest AMCs (SBI, ICICI Prudential, HDFC,
       Nippon India, Kotak, Aditya Birla Sun Life, Axis, UTI, Mirae Asset, DSP, + PPFAS for Parag
       Parikh Flexi Cap). Record the chosen list with ISINs in `docs/holdings-coverage.md`.
3. [ ] Day 2: add `HoldingRecord` model (scheme_isin, stock_isin, stock_name, sector, weight_pct,
       as_of) and `fundlens/holdings/` with one adapter per AMC + a shared normalizer; output
       `data/processed/holdings.parquet`. Try downloading AMC monthly portfolio Excel files; if
       blocked, tell the user exactly which files to put in `data/raw/holdings/<amc>/`.
4. [ ] Day 2: adapter tests on small synthetic Excel files mimicking each AMC's layout (built in-test
       with pandas, like `tests/test_amfi_ter.py`). Validate weights sum to ~90–100% per scheme.
5. [ ] Day 3: evaluate casparser on a synthetic CAS; parse to holdings model in memory; ISIN match
       to scheme master, fuzzy name fallback (rapidfuzz); synthetic sample portfolio.
6. [ ] Day 4: analytics core (overlap, look-through, cost, redundancy) + hand-calculated tests.
7. [ ] Day 5: Streamlit UI (upload, sample button, heatmap, exposure charts, cost card, as-of dates).
8. [ ] Day 6: error handling (wrong password, unsupported CAS, unknown funds), deploy, screenshots.
9. [ ] Day 7: README, polish, 150-word LinkedIn draft.

## Known issues & gotchas

- **Hidden `.pth` on macOS:** on the dev machine (repo under `~/Desktop`), the editable-install file
  `.venv/lib/python3.12/site-packages/_editable_impl_fundlens.pth` gets the macOS `hidden` flag,
  and Python 3.12 skips hidden `.pth` files, so `import fundlens` fails outside the repo root. Tests
  are immune (`pythonpath`); `python -m …` from the repo root works because cwd is on `sys.path`.
  Fix if needed: `chflags nohidden .venv/lib/python3.12/site-packages/*.pth`. Not an issue on Linux/CI.
- TER unmatched open-ended equity schemes (2026-11): `Tata Quant Fund` (absent from TER file) and
  `NAVI ELSS TAX SAVER NIFTY50 INDEX FUND` (TER spells it `Nifty 50`). They get `ter_pct = NaN`.
- `latest NAV date` can be **tomorrow** (overnight funds publish ahead); this is real, not a bug.
- `.gitignore` ignores everything under `data/raw/` except `.gitkeep` and `holdings/README.md`.
- In pandas, use `df["isin"]`, never `df.isin` (that is the DataFrame method).

## Session log

| Date | Agent | Changed | Left |
|---|---|---|---|
| 2026-11-23 | Claude Code | Day 1: repo, AGENTS.md/CLAUDE.md, .gitignore, uv scaffold, CI workflow, NAVAll + TER ingest with tests, processed parquet | Push to GitHub to run CI; Day 2 holdings |
