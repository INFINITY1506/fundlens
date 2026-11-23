from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from fundlens.ingest.amfi_nav import parse_navall, parse_option_kind, parse_plan, to_dataframe
from fundlens.models import IsinKind, OptionKind, Plan

FIXTURE = Path(__file__).parent / "fixtures" / "navall_sample.txt"


@pytest.fixture
def records():
    return parse_navall(FIXTURE.read_text(encoding="utf-8"))


@pytest.fixture
def by_isin(records):
    frame = to_dataframe(records)
    return {row.isin: row for row in frame.itertuples()}


def test_parses_section_header_and_amc(by_isin):
    row = by_isin["INF000A01AB9"]
    assert row.scheme_type == "Open Ended Schemes"
    assert row.category == "Equity Scheme - Large Cap Fund"
    assert row.amc == "Alpha Mutual Fund"
    assert row.plan == Plan.REGULAR
    assert row.option_kind == OptionKind.GROWTH
    assert row.nav == pytest.approx(55.1)
    assert row.scheme_name_key == "alpha bluechip fund"


def test_nested_parentheses_in_category_and_amc_name(by_isin):
    row = by_isin["INF000B01AA0"]
    assert row.category == "Exchange Traded Funds (ETFs) - Equity ETF"
    assert row.amc == "Beta & Gamma Mutual Fund (IDF)"  # AMC line, not a section header


def test_reinvestment_isin_becomes_its_own_row(by_isin):
    payout = by_isin["INF000A01AC7"]
    reinvest = by_isin["INF000A01AD5"]
    assert payout.scheme_code == reinvest.scheme_code == 900003
    assert payout.isin_kind == IsinKind.PAYOUT_OR_GROWTH
    assert reinvest.isin_kind == IsinKind.REINVESTMENT
    assert reinvest.option_kind == OptionKind.IDCW


def test_missing_isins_are_skipped(records):
    assert all(r.scheme_code != 900011 for r in records)


def test_empty_plan_inferred_from_name_and_non_numeric_nav(by_isin):
    old = by_isin["INF000B01AB8"]
    assert old.plan == Plan.DIRECT
    assert old.option_kind == OptionKind.GROWTH
    assert pd.isna(old.nav)  # "N.A." -> None -> NaN in the DataFrame
    assert old.nav_date == date(2018, 7, 2)
    assert by_isin["INF000B01AA0"].plan == Plan.UNKNOWN  # ETF with no plan info


def test_duplicate_isin_keeps_latest_nav_date(records, by_isin):
    assert sum(r.isin == "INF000A01AA1" for r in records) == 2
    row = by_isin["INF000A01AA1"]
    assert row.nav_date == date(2026, 11, 23)
    assert row.scheme_code == 900001


def test_dataframe_has_one_row_per_isin(records):
    frame = to_dataframe(records)
    assert frame["isin"].is_unique
    assert len(frame) == 6


@pytest.mark.parametrize(
    ("plan", "name", "expected"),
    [
        ("Direct Plan", "X Fund", Plan.DIRECT),
        ("Regular Plan", "X Fund", Plan.REGULAR),
        ("", "X Fund - REGULAR PLAN - Growth", Plan.REGULAR),
        ("", "X ETF", Plan.UNKNOWN),
    ],
)
def test_parse_plan(plan, name, expected):
    assert parse_plan(plan, name) == expected


@pytest.mark.parametrize(
    ("option", "expected"),
    [
        ("GROWTH OPTION", OptionKind.GROWTH),
        ("Payout of Income Distribution cum capital withdrawal option", OptionKind.IDCW),
        ("Monthly Dividend", OptionKind.IDCW),
        ("Payout/Reinvestment", OptionKind.IDCW),
        ("IDWC Option", OptionKind.IDCW),
        ("DCW PAYOUT", OptionKind.IDCW),
        ("Cumulative", OptionKind.GROWTH),
        ("Bonus Option", OptionKind.BONUS),
        ("Unclaimed", OptionKind.OTHER),
    ],
)
def test_parse_option_kind(option, expected):
    assert parse_option_kind(option, "X Fund") == expected
