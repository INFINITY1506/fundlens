from datetime import date

import pandas as pd
import pytest

from fundlens.holdings.normalize import (
    SheetStatus,
    build_scheme_index,
    harmonize_labels,
    match_title,
    normalize_amc,
    records_to_frame,
)
from fundlens.holdings.sources import AmcSource
from fundlens.text import name_key
from tests.holdings_fixtures import ALPHA, BETA, GAMMA, holding, label, sheet

AMC = "Alpha Mutual Fund"


def _master_row(isin, name, plan="Direct", option="Growth", kind="payout_or_growth", **kw):
    return {
        "isin": isin,
        "isin_kind": kind,
        "scheme_name": name,
        "scheme_name_key": name_key(name),
        "amc": kw.get("amc", AMC),
        "scheme_type": kw.get("scheme_type", "Open Ended Schemes"),
        "category": kw.get("category", "Equity Scheme - Large Cap Fund"),
        "plan": plan,
        "option_kind": option,
    }


@pytest.fixture
def master() -> pd.DataFrame:
    return pd.DataFrame(
        [
            _master_row("INF000A01AB9", "Alpha Bluechip Fund", plan="Regular"),
            _master_row("INF000A01AA1", "Alpha Bluechip Fund"),  # canonical: Direct-Growth
            _master_row("INF000A01AC7", "Alpha Bluechip Fund", option="IDCW"),
            _master_row("INF000A02AA9", "Alpha Midcap Fund"),
            _master_row("INF000A03AA7", "Alpha Hybrid Fund (Existing Number of Segregated Portfolios - 1)"),
            _master_row("INF000A04AA5", "Alpha Arbitrage Fund", category="Hybrid Scheme - Arbitrage Fund"),
            # Two schemes that collapse to the same compact key -> compact variant unusable
            _master_row("INF000A05AA2", "Alpha Value Fund"),
            _master_row("INF000A06AA0", "Alpha ValueFund"),
            # Other AMC / closed-ended rows are never candidates
            _master_row("INF000Z01AA3", "Alpha Smallcap Fund", amc="Zeta Mutual Fund"),
            _master_row("INF000A07AA8", "Alpha Smallcap Fund", scheme_type="Close Ended Schemes"),
        ]
    )  # fmt: skip


def test_index_prefers_direct_growth_isin(master):
    index = build_scheme_index(master, AMC)
    assert index["alpha bluechip fund"].scheme_isin == "INF000A01AA1"


@pytest.mark.parametrize(
    ("title", "expected_isin"),
    [
        ("Alpha Bluechip Fund (An open ended equity scheme)", "INF000A01AA1"),
        ("ALPHA BLUECHIP FUND", "INF000A01AA1"),
        ("Alpha Mid Cap Fund", "INF000A02AA9"),  # compact key: 'alphamidcapfund'
        ("Alpha Hybrid Fund", "INF000A03AA7"),  # AMFI parenthetical stripped
        ("Alpha Smallcap Fund", None),  # only exists for another AMC / closed-ended
        ("Alpha Value Fund", "INF000A05AA2"),  # exact key still works
    ],
)
def test_match_title(master, title, expected_isin):
    match = match_title(title, build_scheme_index(master, AMC), aliases={})
    assert (match.scheme_isin if match else None) == expected_isin


def test_ambiguous_compact_variant_is_not_indexed(master):
    index = build_scheme_index(master, AMC)
    assert "alphavaluefund" not in index  # both 'Alpha Value Fund' and 'Alpha ValueFund' map here
    assert match_title("Alpha Val ue Fund", index, aliases={}) is None


def test_alias_applied_before_lookup(master):
    index = build_scheme_index(master, AMC)
    match = match_title("Alpha Blue Chip Fd", index, {"alpha blue chip fd": "alpha bluechip fund"})
    assert match is not None and match.scheme_isin == "INF000A01AA1"


def _write_book(path, sheets: dict[str, pd.DataFrame]) -> None:
    with pd.ExcelWriter(path) as writer:
        for name, frame in sheets.items():
            frame.to_excel(writer, sheet_name=name, header=False, index=False)


def test_normalize_amc_statuses_and_records(tmp_path, master):
    equity = [label("Equity & Equity related"), holding("Alpha Ltd", ALPHA, 0.6)]
    book = tmp_path / "alpha.xlsx"
    _write_book(
        book,
        {
            "BLUECHIP": sheet([*equity, holding("Beta Ltd", BETA, 0.3)], "Alpha Bluechip Fund"),
            "BLUECHIP2": sheet(equity, "Alpha Bluechip Fund"),  # fewer holdings -> duplicate
            "MID": sheet(equity, "Alpha Mid Cap Fund (An open-ended scheme)"),
            "ARB": sheet(equity, "Alpha Arbitrage Fund"),
            "GHOST": sheet(equity, "Alpha Unknown Fund"),
            "BAD": sheet(
                [label("Equity"), holding("A", ALPHA, 80.0), holding("B", BETA, 40.0)],
                "Alpha Midcap Fund",
            ),  # equity > 105% -> mis-parse
            "DEBT": sheet([label("Debt Instruments")], "Alpha Liquid Fund"),
        },
    )
    source = AmcSource(slug="alpha", amc=AMC)
    records, reports = normalize_amc(source, [book], master, fallback_as_of=date(2026, 10, 31))

    status = {r.sheet: r.status for r in reports}
    assert status == {
        "BLUECHIP": SheetStatus.OK,
        "BLUECHIP2": SheetStatus.DUPLICATE,
        "MID": SheetStatus.OK,
        "ARB": SheetStatus.EXCLUDED_CATEGORY,
        "GHOST": SheetStatus.UNMATCHED,
        "BAD": SheetStatus.WEIGHT_OUT_OF_RANGE,
        "DEBT": SheetStatus.NO_EQUITY,
    }
    frame = records_to_frame(records)
    bluechip = frame[frame["scheme_name_key"] == "alpha bluechip fund"]
    assert set(bluechip["stock_isin"]) == {ALPHA, BETA}
    assert set(bluechip["scheme_isin"]) == {"INF000A01AA1"}
    assert bluechip["weight_pct"].sum() == pytest.approx(90.0)
    assert set(frame["as_of"]) == {date(2026, 10, 31)}


def test_harmonize_labels_unifies_sector_spelling_and_per_isin_labels():
    frame = pd.DataFrame(
        {
            "stock_isin": [ALPHA, ALPHA, ALPHA, BETA, GAMMA],
            "stock_name": ["Alpha Ltd", "Alpha Limited", "Alpha Limited", "Beta Ltd", "Gamma"],
            "sector": ["Food & other Products", "Food & Other Products", "Food & other Products",
                       "Food & Other  products", ""],
        }
    )  # fmt: skip
    out = harmonize_labels(frame)
    assert set(out.loc[out["stock_isin"] == ALPHA, "stock_name"]) == {"Alpha Limited"}
    assert set(out["sector"][:4]) == {"Food & other Products"}
    assert out.loc[4, "sector"] == "Unclassified"
