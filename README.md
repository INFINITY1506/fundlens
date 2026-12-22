# FundLens

[![CI](https://github.com/INFINITY1506/fundlens/actions/workflows/ci.yml/badge.svg)](https://github.com/INFINITY1506/fundlens/actions/workflows/ci.yml)

**See how much your Indian mutual funds really overlap, and what they cost you every year.**

Many retail investors hold 4–6 equity funds and believe they are diversified. Often those funds own
mostly the same large-cap stocks, and the investor pays Regular-plan fees without realizing it.
FundLens reads your CAMS/KFintech account statement and shows you, in a few seconds:

- **Overlap:** how much each pair of your funds holds in common, as a heatmap
- **What you really own:** your top 20 stocks and sector split across all funds combined
- **Cost:** what your funds charge per year in ₹, and the extra you pay for Regular vs Direct plans
- **Redundancy flags:** fund pairs that overlap more than 50%, so they behave much like one fund

> **Live demo:** [fundlens-783086777020.asia-south1.run.app/?sample=1](https://fundlens-783086777020.asia-south1.run.app/?sample=1) (sample portfolio pre-loaded; first load after idle can take ~10 s)

![Summary, redundancy flags and overlap heatmap for the sample portfolio](docs/screenshots/overview.png)

<details>
<summary>More screenshots</summary>

![Top 20 stocks and sector split across all funds](docs/screenshots/exposure.png)
![Annual cost per fund, Regular vs Direct](docs/screenshots/cost.png)

</details>

The screenshots use the built-in **sample portfolio**: a fictional investor with 7 funds worth
₹11 lakh. FundLens finds 4 fund pairs that overlap 53–62%, HDFC Bank held through all six analyzed
funds, and ₹5,280 a year paid extra for Regular plans.

_Informational only, not investment advice. FundLens does not recommend funds._

## Run it

```bash
brew install uv            # or: curl -LsSf https://astral.sh/uv/install.sh | sh
uv sync
uv run streamlit run streamlit_app.py
# open http://localhost:8501/?sample=1
```

Or with Docker: `docker build -t fundlens . && docker run --rm -p 8501:8501 fundlens`.
Deployed on Google Cloud Run with `scripts/deploy_cloud_run.sh`.

To analyze your own portfolio, request a **Detailed CAS** from
[CAMS](https://www.camsonline.com/Investors/Statements/Consolidated-Account-Statement) or
[KFintech](https://mfs.kfintech.com/investor/General/ConsolidatedAccountStatement), then upload the
PDF with the password you chose.

## How it works

```mermaid
flowchart LR
    CAS["CAS PDF + password<br/>(in memory only)"] --> P["casparser<br/>→ holdings by ISIN"]
    P --> M["Match to AMFI<br/>scheme list"]
    AMFI["AMFI scheme list<br/>+ expense ratios"] --> M
    AMC["AMC monthly<br/>portfolio files"] --> A
    M --> A["Analytics:<br/>overlap, look-through,<br/>cost, redundancy"]
    A --> UI["Streamlit + Plotly"]
```

1. **Reference data** is ingested ahead of time from public sources and committed as parquet:
   AMFI's scheme list (18k ISINs), AMFI's expense-ratio (TER) disclosure, and each fund house's
   month-end portfolio workbook. One parser handles the SEBI portfolio template that the fund houses
   share; small per-house adapters handle downloads and naming quirks.
2. **Your statement** is parsed in memory. Each holding is matched to the scheme list by ISIN; a
   name-based fallback only accepts near-exact matches within the same fund house, so "Nifty 50"
   can never match "Nifty Next 50".
3. **Analytics** use standard definitions, with stocks matched by ISIN:
   - Overlap(A, B) = Σ over common stocks of min(weight in A, weight in B)
   - Look-through weight of a stock = Σ over funds of (fund value / portfolio value) × weight in fund
   - Annual cost = Σ fund value × TER; Regular-plan extra = Σ value × (Regular TER − Direct TER)

Funds without portfolio data are shown as **not analyzed**. Their holdings are never guessed.

## Privacy

- The PDF and password are only ever held in memory. Nothing is written to disk, logged or cached.
- Name, PAN, email, phone, address and folio numbers are discarded right after parsing; holdings are
  summed per fund, so folios disappear entirely.
- Errors show fixed messages, so no text from your statement can leak into an error.
- The repository's tests use only synthetic data; encrypted test PDFs are generated in memory.

## Data coverage and limitations

- **Portfolio data covers 123 schemes from 3 fund houses** (PPFAS, Nippon India, DSP), refreshed
  monthly with one command. HDFC, SBI, ICICI Prudential, Kotak, Axis and others block automated
  downloads; their files can be added by hand ([how](data/raw/holdings/README.md)). Funds from those
  houses currently show as "not analyzed". See [coverage](docs/holdings-coverage.md).
- Portfolios are month-end snapshots (currently 30 Nov 2026); expense ratios are AMFI's latest.
- Equity exposure only: debt holdings, arbitrage positions and REITs are excluded. Hybrid funds
  that don't separate their hedged positions can show more equity than they economically hold.
- Statement parsing relies on [casparser](https://github.com/codereverser/casparser); unusual
  statement layouts may not be readable.

## Engineering

- **Python 3.12, uv**, pandas, pydantic, casparser, rapidfuzz, Streamlit, Plotly.
- **`fundlens/`** is a pure library with no UI code: ingest, matching, analytics.
  **`app/`** only renders.
- **146 tests** (pytest): parsers on synthetic fixtures for every data quirk found, analytics
  checked against hand-calculated cases, and headless UI tests that drive the real upload form
  (wrong password, non-PDF, nothing analyzable). Ruff for lint and format.
- **GitHub Actions** runs lint, tests and a Docker build with a health-check smoke test.
- **Hosted on Google Cloud Run** (Mumbai region): the same Docker image, scales to zero when idle.
- Design decisions and their reasons are logged in [AGENTS.md](AGENTS.md).

```text
fundlens/ingest/     AMFI scheme list + expense ratios → parquet
fundlens/holdings/   AMC portfolio workbooks → normalized holdings (one adapter per fund house)
fundlens/cas.py      CAS PDF → anonymous portfolio (in memory)
fundlens/matching.py portfolio → AMFI schemes (ISIN, guarded name fallback)
fundlens/analytics.py overlap, look-through, sectors, cost, redundancy
app/                 Streamlit page and Plotly charts
```

Refresh the data: `uv run python -m fundlens.ingest all`.
