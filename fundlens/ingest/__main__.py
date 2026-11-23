"""Refresh reference data.

uv run python -m fundlens.ingest nav             # AMFI NAVAll.txt -> scheme_master.parquet
uv run python -m fundlens.ingest ter             # AMFI TER (current month) -> ter.parquet
uv run python -m fundlens.ingest ter --month 10-2026
uv run python -m fundlens.ingest holdings          # AMC portfolios (last month end)
uv run python -m fundlens.ingest holdings --portfolio-month 2026-10 --offline
uv run python -m fundlens.ingest all
uv run python -m fundlens.ingest nav --offline   # re-parse the cached raw file only
"""

import argparse
from datetime import date

from fundlens.config import (
    HOLDINGS_PATH,
    HOLDINGS_REPORT_PATH,
    PROCESSED_DIR,
    RAW_DIR,
    SCHEME_MASTER_PATH,
    TER_PATH,
)
from fundlens.holdings.adapters import REGISTRY
from fundlens.holdings.normalize import normalize_amc, records_to_frame, reports_to_frame
from fundlens.holdings.sources import excel_files, month_end_for, month_folder, previous_month_end
from fundlens.ingest import amfi_nav, amfi_ter
from fundlens.reference import load_scheme_master

AMFI_RAW_DIR = RAW_DIR / "amfi"
NAVALL_RAW = AMFI_RAW_DIR / "NAVAll.txt"


def refresh_nav(offline: bool) -> None:
    AMFI_RAW_DIR.mkdir(parents=True, exist_ok=True)
    if offline:
        text = NAVALL_RAW.read_text(encoding="utf-8-sig")
    else:
        text = amfi_nav.fetch_navall()
        NAVALL_RAW.write_text(text, encoding="utf-8")
    frame = amfi_nav.to_dataframe(amfi_nav.parse_navall(text))
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(SCHEME_MASTER_PATH, index=False)
    print(
        f"scheme_master: {len(frame)} ISINs, {frame['amc'].nunique()} AMCs, "
        f"latest NAV date {frame['nav_date'].max()} -> {SCHEME_MASTER_PATH}"
    )


def refresh_ter(month: str | None, offline: bool) -> None:
    AMFI_RAW_DIR.mkdir(parents=True, exist_ok=True)
    today = date.today()
    candidates = [month] if month else [amfi_ter.month_param(today)]
    if not month:
        candidates.append(amfi_ter.month_param(amfi_ter.previous_month(today)))

    for candidate in candidates:
        raw_path = AMFI_RAW_DIR / f"ter_{candidate}.xlsx"
        if offline:
            if not raw_path.exists():
                continue
            content = raw_path.read_bytes()
        else:
            content = amfi_ter.fetch_ter_excel(candidate)
            raw_path.write_bytes(content)
        records = amfi_ter.parse_ter_excel(content)
        if records:
            frame = amfi_ter.to_dataframe(records)
            PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
            frame.to_parquet(TER_PATH, index=False)
            print(
                f"ter: {len(frame)} schemes for {candidate}, "
                f"latest TER date {frame['ter_date'].max()} -> {TER_PATH}"
            )
            return
        print(f"ter: no rows for {candidate}, trying the previous month")
    raise SystemExit(f"ter: no TER data found for {candidates}")


def refresh_holdings(month: str | None, offline: bool, only: list[str] | None) -> None:
    """Download (where possible) and parse every AMC folder for one month end."""
    month_end = month_end_for(month) if month else previous_month_end(date.today())
    master = load_scheme_master()
    all_records, all_reports, waiting = [], [], []

    for slug, source in REGISTRY.items():
        folder = month_folder(slug, month_end)
        if not offline and source.download and (only is None or slug in only):
            folder.mkdir(parents=True, exist_ok=True)
            try:
                fetched = source.download(folder, month_end)
                print(f"holdings[{slug}]: downloaded {len(fetched)} file(s)")
            except Exception as exc:  # network/site errors must not kill other AMCs
                print(f"holdings[{slug}]: download failed: {exc!r}")
        files = excel_files(folder)
        if not files:
            waiting.append(source)
            continue
        records, reports = normalize_amc(source, files, master, month_end)
        all_records += records
        all_reports += reports
        ok = sum(r.status == "ok" for r in reports)
        print(f"holdings[{slug}]: {ok} schemes, {len(records)} rows from {len(files)} file(s)")

    if not all_records:
        raise SystemExit(f"holdings: no portfolio files found for {month_end:%Y-%m}")
    holdings = records_to_frame(all_records)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    holdings.to_parquet(HOLDINGS_PATH, index=False)
    report = reports_to_frame(all_reports)
    report.to_csv(HOLDINGS_REPORT_PATH, index=False)
    print(
        f"holdings: {holdings['scheme_name_key'].nunique()} schemes, {len(holdings)} rows, "
        f"as of {holdings['as_of'].max()} -> {HOLDINGS_PATH}"
    )
    print("holdings: sheet status counts:", report["status"].value_counts().to_dict())
    for source in waiting:
        if source.manual_instructions:
            print(
                f"  waiting for files in {month_folder(source.slug, month_end)}: "
                f"{source.manual_instructions}"
            )


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m fundlens.ingest", description=__doc__)
    parser.add_argument("source", choices=["nav", "ter", "holdings", "all"])
    parser.add_argument("--month", help="TER month as MM-YYYY (default: current, then previous)")
    parser.add_argument("--portfolio-month", help="holdings month end as YYYY-MM (default: last)")
    parser.add_argument("--amc", help="comma-separated AMC slugs to download (default: all)")
    parser.add_argument("--offline", action="store_true", help="re-parse cached raw files")
    args = parser.parse_args()

    if args.source in ("nav", "all"):
        refresh_nav(args.offline)
    if args.source in ("ter", "all"):
        refresh_ter(args.month, args.offline)
    if args.source in ("holdings", "all"):
        only = args.amc.split(",") if args.amc else None
        refresh_holdings(args.portfolio_month, args.offline, only)


if __name__ == "__main__":
    main()
