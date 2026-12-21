"""Load processed reference tables and join TER onto the scheme master."""

from datetime import date
from pathlib import Path

import pandas as pd

from fundlens.config import HOLDINGS_PATH, SCHEME_MASTER_PATH, TER_PATH
from fundlens.matching import ReferenceData
from fundlens.models import Plan


def load_scheme_master(path: Path = SCHEME_MASTER_PATH) -> pd.DataFrame:
    return pd.read_parquet(path)


def load_ter(path: Path = TER_PATH) -> pd.DataFrame:
    return pd.read_parquet(path)


def _plan_ter(row: pd.Series) -> float | None:
    """TER applicable to this ISIN's plan. For Unknown plan, use the only TER published (if any)."""
    regular, direct = row["regular_ter_pct"], row["direct_ter_pct"]
    if row["plan"] == Plan.REGULAR:
        return None if pd.isna(regular) else float(regular)
    if row["plan"] == Plan.DIRECT:
        return None if pd.isna(direct) else float(direct)
    if pd.isna(regular) and not pd.isna(direct):
        return float(direct)
    if pd.isna(direct) and not pd.isna(regular):
        return float(regular)
    return None


def attach_ter(master: pd.DataFrame, ter: pd.DataFrame) -> pd.DataFrame:
    """Left-join TER onto scheme master rows by scheme_name_key.

    Adds: ter_pct (for this ISIN's plan), regular_ter_pct, direct_ter_pct, ter_date. Rows with no
    TER match keep NaN/None; callers must treat that as "TER unknown", never as zero.
    """
    ter_cols = ["scheme_name_key", "regular_ter_pct", "direct_ter_pct", "ter_date"]
    merged = master.merge(ter[ter_cols], on="scheme_name_key", how="left", validate="many_to_one")
    merged["ter_pct"] = merged.apply(_plan_ter, axis=1).astype("float64")
    return merged


def load_holdings(path: Path = HOLDINGS_PATH) -> pd.DataFrame:
    return pd.read_parquet(path)


def load_reference() -> ReferenceData:
    """Scheme master with TER attached + holdings, from data/processed/. Cache this in the UI."""
    return ReferenceData(
        schemes=attach_ter(load_scheme_master(), load_ter()),
        holdings=load_holdings(),
    )


def data_as_of(reference: ReferenceData) -> dict[str, date | None]:
    """Dates to show in the UI: holdings month end, TER disclosure date, typical NAV date."""

    def _latest(series: pd.Series) -> date | None:
        series = series.dropna()
        return None if series.empty else pd.Timestamp(series.max()).date()

    nav_dates = reference.schemes["nav_date"].dropna()
    return {
        "holdings": _latest(reference.holdings["as_of"]),
        "ter": _latest(reference.schemes["ter_date"]),
        "nav": None if nav_dates.empty else pd.Timestamp(nav_dates.mode().iloc[0]).date(),
    }
