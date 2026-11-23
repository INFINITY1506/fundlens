"""Refresh reference data.

uv run python -m fundlens.ingest nav             # AMFI NAVAll.txt -> scheme_master.parquet
uv run python -m fundlens.ingest ter             # AMFI TER (current month) -> ter.parquet
uv run python -m fundlens.ingest ter --month 10-2026
uv run python -m fundlens.ingest all
uv run python -m fundlens.ingest nav --offline   # re-parse the cached raw file only
"""

import argparse
from datetime import date

from fundlens.config import PROCESSED_DIR, RAW_DIR, SCHEME_MASTER_PATH, TER_PATH
from fundlens.ingest import amfi_nav, amfi_ter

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


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m fundlens.ingest", description=__doc__)
    parser.add_argument("source", choices=["nav", "ter", "all"])
    parser.add_argument("--month", help="TER month as MM-YYYY (default: current, then previous)")
    parser.add_argument("--offline", action="store_true", help="re-parse cached raw files")
    args = parser.parse_args()

    if args.source in ("nav", "all"):
        refresh_nav(args.offline)
    if args.source in ("ter", "all"):
        refresh_ter(args.month, args.offline)


if __name__ == "__main__":
    main()
