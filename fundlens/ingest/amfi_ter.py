"""AMFI TER disclosure -> one row per scheme with the latest regular + direct Total TER.

Source: the Excel export behind https://www.amfiindia.com/ter-of-mf-schemes
(`/api/populate-te-rdata-revised?...&excel=true`). One request returns every scheme for a month
with one row per scheme per *day*. The paginated JSON variant of the same endpoint is capped at
100 rows/page and takes ~20-30 s per page, so we only use the Excel export.

Quirks handled here (see AGENTS.md > Data sources):
- No ISIN and no AMC column; join to the scheme master on fundlens.text.name_key(scheme name).
- Trailing disclaimer rows at the bottom of the sheet (no date) are dropped.
- Direct-only/regular-only schemes (mostly ETFs) have a blank TER for the missing plan.
- The same scheme name can appear under 2 NSDL codes; the latest TER date wins.
"""

import io
from datetime import date

import httpx
import pandas as pd

from fundlens.config import HTTP_USER_AGENT
from fundlens.models import TerRecord
from fundlens.text import name_key

TER_EXPORT_URL = "https://www.amfiindia.com/api/populate-te-rdata-revised"

# Excel header -> our column name. Exact headers as of Nov 2026; parsing fails loudly if renamed.
COLUMN_MAP: dict[str, str] = {
    "NSDL Scheme Code": "nsdl_scheme_code",
    "Scheme Name": "scheme_name",
    "Scheme Type": "scheme_type",
    "Scheme Category": "category",
    "TER Date": "ter_date",
    "Regular Plan - Total TER (%)": "regular_ter_pct",
    "Direct Plan - Total TER (%)": "direct_ter_pct",
    "Regular Plan - Base Expense Ratio (BER) (%)": "regular_ber_pct",
    "Direct Plan - Base Expense Ratio (BER) (%)": "direct_ber_pct",
}


def month_param(day: date) -> str:
    """AMFI's month parameter format, e.g. date(2026, 11, 5) -> '11-2026'."""
    return f"{day.month:02d}-{day.year}"


def previous_month(day: date) -> date:
    """First day of the month before `day`."""
    return date(day.year - 1, 12, 1) if day.month == 1 else date(day.year, day.month - 1, 1)


def fetch_ter_excel(month: str, timeout_s: float = 300.0) -> bytes:
    """Download the all-AMC, all-category TER Excel export for `month` ('MM-YYYY')."""
    params = {
        "MF_ID": "All",
        "Month": month,
        "strCat": "-1",
        "strType": "-1",
        "excel": "true",
    }
    response = httpx.get(
        TER_EXPORT_URL,
        params=params,
        timeout=timeout_s,
        headers={"User-Agent": HTTP_USER_AGENT},
        follow_redirects=True,
    )
    response.raise_for_status()
    return response.content


def _optional_float(value: object) -> float | None:
    return None if pd.isna(value) else float(value)  # type: ignore[arg-type]


def parse_ter_excel(content: bytes) -> list[TerRecord]:
    """Parse the TER Excel export into one TerRecord per scheme (latest TER date wins)."""
    raw = pd.read_excel(io.BytesIO(content), sheet_name=0)
    missing = [col for col in COLUMN_MAP if col not in raw.columns]
    if missing:
        raise ValueError(f"TER export is missing expected columns: {missing}")

    frame = raw[list(COLUMN_MAP)].rename(columns=COLUMN_MAP)
    frame["ter_date"] = pd.to_datetime(frame["ter_date"], errors="coerce")
    frame = frame.dropna(subset=["ter_date", "scheme_name", "nsdl_scheme_code"])
    frame["scheme_name"] = frame["scheme_name"].astype(str).str.strip()
    frame["scheme_name_key"] = frame["scheme_name"].map(name_key)

    latest = (
        frame.sort_values(["ter_date", "nsdl_scheme_code"])
        .drop_duplicates("nsdl_scheme_code", keep="last")
        .drop_duplicates("scheme_name_key", keep="last")
    )

    return [
        TerRecord(
            nsdl_scheme_code=str(row.nsdl_scheme_code).strip(),
            scheme_name=row.scheme_name,
            scheme_name_key=row.scheme_name_key,
            scheme_type=str(row.scheme_type).strip(),
            category=str(row.category).strip(),
            ter_date=row.ter_date.date(),
            regular_ter_pct=_optional_float(row.regular_ter_pct),
            direct_ter_pct=_optional_float(row.direct_ter_pct),
            regular_ber_pct=_optional_float(row.regular_ber_pct),
            direct_ber_pct=_optional_float(row.direct_ber_pct),
        )
        for row in latest.itertuples(index=False)
    ]


def to_dataframe(records: list[TerRecord]) -> pd.DataFrame:
    """Records -> DataFrame sorted by scheme name key (one row per key)."""
    columns = list(TerRecord.model_fields)
    frame = pd.DataFrame([r.model_dump(mode="json") for r in records], columns=columns)
    frame["ter_date"] = pd.to_datetime(frame["ter_date"]).dt.date
    return frame.sort_values("scheme_name_key").reset_index(drop=True)
