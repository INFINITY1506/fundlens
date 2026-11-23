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

Formulas (stocks matched by ISIN):
- `Overlap(A,B) = Σ_{s ∈ A∩B} min(w_A(s), w_B(s))`
- `LookThrough(s) = Σ_f (value_f / total_value) × w_f(s)`

## Status

- **Phase:** Day 1 of 7: scaffold, CI, scheme master + TER ingest
- **Summary:** Repo just initialised; handoff files written. No code yet.
- **Last updated:** 2026-11-23

## Resume protocol

1. Read this whole file.
2. `git status` and `git log --oneline -15`.
3. `uv sync` then `uv run pytest -q` and `uv run ruff check .`; all must pass before new work.
4. Continue the **first unchecked item in Next up**. Commit small (`feat:`, `fix:`, `docs:`, `test:`).
5. Before ending a session: update Status, Done/In progress/Next up, Session log; commit.

## Quickstart

_Not yet runnable; filled in as soon as the scaffold lands._

## Architecture

_Nothing exists yet._

## Data sources

_None ingested yet._

## Decisions

| Date | Decision | Why |
|---|---|---|
| 2026-11-23 | Installed `uv` via Homebrew on the dev machine | Stack mandates uv; it was not installed |

## Done / In progress / Next up

### Done
- [x] `AGENTS.md` + `CLAUDE.md` created

### In progress
- [ ] Day 1 scaffold

### Next up
1. [ ] Scaffold: `pyproject.toml` (py3.12, uv), `fundlens/` package, ruff + pytest config, `.gitignore`
2. [ ] CI: GitHub Actions running ruff + pytest
3. [ ] Scheme master ingest from AMFI NAVAll.txt → `data/processed/scheme_master.parquet`
4. [ ] TER ingest from AMFI → `data/processed/ter.parquet`
5. [ ] Day 2: holdings adapters (8–10 largest AMCs, ~25 schemes)
6. [ ] Day 3: CAS parsing (casparser eval), scheme matching, synthetic sample portfolio
7. [ ] Day 4: analytics core + hand-calculated tests
8. [ ] Day 5: Streamlit UI
9. [ ] Day 6: error handling, deploy, screenshots
10. [ ] Day 7: README, polish, LinkedIn draft

## Known issues & gotchas

_None yet._

## Session log

| Date | Agent | Changed | Left |
|---|---|---|---|
| 2026-11-23 | Claude Code | Created AGENTS.md, CLAUDE.md, git repo | Rest of Day 1 |
