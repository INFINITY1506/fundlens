"""Pydantic data models shared across FundLens. Each maps 1:1 to a processed parquet table."""

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, Field


class Plan(StrEnum):
    DIRECT = "Direct"
    REGULAR = "Regular"
    UNKNOWN = "Unknown"  # ETFs, matured FMPs, and rows where AMFI gives no plan


class OptionKind(StrEnum):
    GROWTH = "Growth"
    IDCW = "IDCW"  # Income Distribution cum Capital Withdrawal (formerly "dividend")
    BONUS = "Bonus"
    OTHER = "Other"


class IsinKind(StrEnum):
    PAYOUT_OR_GROWTH = "payout_or_growth"  # NAVAll column 2
    REINVESTMENT = "reinvestment"  # NAVAll column 3


ISIN_PATTERN = r"^IN[A-Z0-9]{10}$"


class SchemeRecord(BaseModel):
    """One row of data/processed/scheme_master.parquet: a single ISIN of a scheme plan/option."""

    isin: str = Field(pattern=ISIN_PATTERN)
    isin_kind: IsinKind
    scheme_code: int  # AMFI scheme code; shared by the payout and reinvestment ISINs
    scheme_name: str  # as published by AMFI
    scheme_name_key: str  # fundlens.text.name_key(scheme_name); join key to TER
    amc: str
    scheme_type: str  # e.g. "Open Ended Schemes"
    category: str  # e.g. "Equity Scheme - Large Cap Fund"
    plan: Plan
    option: str  # raw AMFI option text ("" if absent)
    option_kind: OptionKind
    nav: float | None
    nav_date: date


class TerRecord(BaseModel):
    """One row of data/processed/ter.parquet: latest TER disclosure for one scheme (both plans)."""

    nsdl_scheme_code: str
    scheme_name: str
    scheme_name_key: str
    scheme_type: str
    category: str
    ter_date: date
    regular_ter_pct: float | None  # Total TER (%) incl. BER, brokerage, levies; None if no plan
    direct_ter_pct: float | None
    regular_ber_pct: float | None  # Base Expense Ratio component
    direct_ber_pct: float | None
