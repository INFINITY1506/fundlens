"""AMFI NAVAll.txt -> scheme master (one row per ISIN).

File layout (semicolon separated, CRLF, UTF-8), as of Nov 2026:

    Scheme Code;ISIN Div Payout/ ISIN Growth;ISIN Div Reinvestment;Scheme Name;Plan;Option;NAV;Date
    <blank>
    Open Ended Schemes(Equity Scheme - Large Cap Fund)      <- section header: type + category
    <blank>
    Axis Mutual Fund                                        <- AMC header
    <blank>
    120465;INF846K01DP8;-;Axis Large Cap Fund;Direct Plan;Growth;61.23;23-Nov-2026

Quirks handled here (see AGENTS.md > Data sources):
- ~40% of rows have empty Plan/Option (ETFs, matured FMPs); plan is inferred from the name.
- Missing ISINs are written as "-"; NAV can be non-numeric ("N.A.").
- Some AMC names contain parentheses, e.g. "IL&FS Mutual Fund (IDF)", so section headers are
  recognised by their "... Schemes(" prefix, not by parentheses alone.
- Matured schemes keep their last NAV with an old date; we keep them (a CAS may still list them).
"""

import re
from datetime import date, datetime

import httpx
import pandas as pd

from fundlens.config import HTTP_USER_AGENT
from fundlens.models import IsinKind, OptionKind, Plan, SchemeRecord
from fundlens.text import name_key

NAVALL_URL = "https://portal.amfiindia.com/spages/NAVAll.txt"
EXPECTED_FIELDS = 8

_SECTION_RE = re.compile(r"^(?P<type>.+? Schemes?)\s*\((?P<category>.*)\)\s*$")
_ISIN_RE = re.compile(r"^IN[A-Z0-9]{10}$")
_GROWTH_WORDS = ("growth", "cumulative")
# "idwc" and "dcw" are real AMFI typos; "payout"/"reinvest" alone mean an IDCW sub-option.
_IDCW_WORDS = ("idcw", "idwc", "dcw", "dividend", "income distribution", "payout", "reinvest")


def fetch_navall(timeout_s: float = 60.0) -> str:
    """Download the current NAVAll.txt and return it as text."""
    response = httpx.get(
        NAVALL_URL,
        timeout=timeout_s,
        headers={"User-Agent": HTTP_USER_AGENT},
        follow_redirects=True,
    )
    response.raise_for_status()
    return response.content.decode("utf-8-sig")


def parse_plan(plan_field: str, scheme_name: str) -> Plan:
    """Map AMFI's Plan column (or, if empty, the scheme name) to a Plan."""
    text = (plan_field or scheme_name).lower()
    if "direct" in text:
        return Plan.DIRECT
    if "regular" in text:
        return Plan.REGULAR
    return Plan.UNKNOWN


def parse_option_kind(option_field: str, scheme_name: str) -> OptionKind:
    """Classify AMFI's free-text Option column (or the name if empty)."""
    text = (option_field or scheme_name).lower()
    if any(word in text for word in _GROWTH_WORDS):
        return OptionKind.GROWTH
    if any(word in text for word in _IDCW_WORDS):
        return OptionKind.IDCW
    if "bonus" in text:
        return OptionKind.BONUS
    return OptionKind.OTHER


def _parse_nav(value: str) -> float | None:
    try:
        return float(value)
    except ValueError:
        return None


def parse_navall(text: str) -> list[SchemeRecord]:
    """Parse NAVAll.txt content into one SchemeRecord per ISIN (payout/growth and reinvestment)."""
    records: list[SchemeRecord] = []
    scheme_type = ""
    category = ""
    amc = ""

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        if ";" not in line:
            section = _SECTION_RE.match(line)
            if section:
                scheme_type = section.group("type").strip()
                category = section.group("category").strip()
            else:
                amc = line
            continue

        fields = [field.strip() for field in line.split(";")]
        if len(fields) != EXPECTED_FIELDS or not fields[0].isdigit():
            continue  # header row or malformed line

        code, isin_payout, isin_reinvest, name, plan, option, nav, nav_date = fields
        parsed_date: date = datetime.strptime(nav_date, "%d-%b-%Y").date()
        for isin, kind in (
            (isin_payout, IsinKind.PAYOUT_OR_GROWTH),
            (isin_reinvest, IsinKind.REINVESTMENT),
        ):
            if not _ISIN_RE.match(isin):
                continue
            records.append(
                SchemeRecord(
                    isin=isin,
                    isin_kind=kind,
                    scheme_code=int(code),
                    scheme_name=name,
                    scheme_name_key=name_key(name),
                    amc=amc,
                    scheme_type=scheme_type,
                    category=category,
                    plan=parse_plan(plan, name),
                    option=option,
                    option_kind=parse_option_kind(option, name),
                    nav=_parse_nav(nav),
                    nav_date=parsed_date,
                )
            )
    return records


def to_dataframe(records: list[SchemeRecord]) -> pd.DataFrame:
    """Records -> DataFrame, de-duplicated so each ISIN appears once (latest NAV date wins)."""
    columns = list(SchemeRecord.model_fields)
    frame = pd.DataFrame([r.model_dump(mode="json") for r in records], columns=columns)
    frame["nav_date"] = pd.to_datetime(frame["nav_date"]).dt.date
    frame = frame.sort_values(["isin", "nav_date"]).drop_duplicates("isin", keep="last")
    return frame.reset_index(drop=True)
