from datetime import date

import pandas as pd
import pytest

from fundlens.holdings.sebi import (
    clean_scheme_title,
    is_stock_isin,
    parse_as_of,
    parse_portfolio_sheet,
)
from tests.holdings_fixtures import (
    ALPHA,
    BETA,
    BOND,
    FOREIGN,
    GAMMA,
    REIT,
    holding,
    label,
    sheet,
)


def weights(parsed) -> dict[str, float]:
    return {h.stock_isin: h.weight_pct for h in parsed.holdings}


def test_basic_equity_fraction_weights_scaled_to_percent():
    parsed = parse_portfolio_sheet(
        sheet(
            [
                label("Equity & Equity related"),
                label("(a) Listed / awaiting listing on Stock Exchanges"),
                holding("Alpha Ltd", ALPHA, 0.0749),
                holding("Beta Ltd", BETA, 0.05),
                label("Sub Total", 0.1249),
                label("GRAND TOTAL", 1),
            ]
        )
    )
    assert weights(parsed) == {ALPHA: pytest.approx(7.49), BETA: pytest.approx(5.0)}
    assert parsed.as_of == date(2026, 10, 31)
    assert clean_scheme_title(parsed.title) == "Alpha Bluechip Fund"
    assert parsed.holdings[0].sector == "Banks"


def test_percent_scale_weights_kept_as_is():
    parsed = parse_portfolio_sheet(
        sheet([label("Equity"), holding("Alpha Ltd", ALPHA, 60.0), holding("Beta Ltd", BETA, 35.5)])
    )
    assert weights(parsed) == {ALPHA: 60.0, BETA: 35.5}


def test_arbitrage_and_reit_blocks_skipped_until_subtotal():
    parsed = parse_portfolio_sheet(
        sheet(
            [
                label("Equity & Equity related"),
                holding("Alpha Ltd", ALPHA, 0.50),
                label("Sub Total", 0.50),
                label("Arbitrage"),
                holding("Beta Ltd (hedged)", BETA, 0.10),
                label("Sub Total", 0.10),
                label("(b) Reits"),
                holding("Some Office Trust", "INE000T01015", 0.05),
                label("Sub Total", 0.05),
                label("(c) Unlisted"),
                holding("Gamma Ltd", GAMMA, 0.02),
            ]
        )
    )
    assert set(weights(parsed)) == {ALPHA, GAMMA}


def test_reit_isin_excluded_even_without_reit_label():
    parsed = parse_portfolio_sheet(
        sheet(
            [label("EQUITY & EQUITY RELATED"), holding("A", ALPHA, 0.9), holding("R", REIT, 0.05)]
        )
    )
    assert set(weights(parsed)) == {ALPHA}


def test_foreign_equity_included_debt_and_cash_excluded():
    parsed = parse_portfolio_sheet(
        sheet(
            [
                label("Equity & Equity related"),
                holding("Alpha Ltd", ALPHA, 0.70),
                label("Total", 0.70),
                label("Equity & Equity related Foreign Investments"),
                holding("Foreign Inc", FOREIGN, 0.10, sector="Software"),
                label("Total", 0.10),
                label("Debt Instruments"),
                holding("Alpha NCD", BOND, 0.10, sector="CRISIL AAA"),
                label("Money Market Instruments"),
                holding("Some T-Bill", "IN002026Y279", 0.05, sector="Sovereign"),
                label("Others"),
                label("Mutual Fund Units"),
                holding("Liquid Fund", "INF000A01AA1", 0.05),
                label("GRAND TOTAL", 1),
                # After GRAND TOTAL nothing is read, even rows that look like equity
                label("Equity & Equity related"),
                holding("Gamma Ltd", GAMMA, 0.5),
            ]
        )
    )
    assert weights(parsed) == {ALPHA: pytest.approx(70.0), FOREIGN: pytest.approx(10.0)}


def test_string_weights_zero_weights_and_duplicates():
    parsed = parse_portfolio_sheet(
        sheet(
            [
                label("Equity"),
                holding("Alpha Ltd", ALPHA, 0.30),
                holding("Alpha Ltd (locked-in lot)", ALPHA, 0.02),
                holding("Beta Ltd", BETA, "$0.00%"),
                holding("Gamma Ltd**", GAMMA, "NIL"),
            ]
        )
    )
    assert weights(parsed) == {ALPHA: pytest.approx(32.0)}  # zero/NIL dropped, lots summed


def test_footnote_marks_stripped_from_names():
    parsed = parse_portfolio_sheet(sheet([label("Equity"), holding("Gamma Ltd**", GAMMA, 0.5)]))
    assert parsed.holdings[0].stock_name == "Gamma Ltd"


def test_column_order_and_header_wording_vary():
    frame = pd.DataFrame(
        [
            ["RLMF001", "Beta Fund (An open-ended equity scheme)", None, None, None],
            [None, "Monthly Portfolio Statement as on October 31,2026", None, None, None],
            [None, "ISIN", "Name of the Instrument", "Industry / Rating", "% to NAV"],
            [None, None, "Equity & Equity related", None, None],
            ["X", ALPHA, "Alpha Ltd", "Banks", 0.6],
            [None, None, "Subtotal", None, 0.6],
        ]
    )
    parsed = parse_portfolio_sheet(frame)
    assert weights(parsed) == {ALPHA: pytest.approx(60.0)}
    assert clean_scheme_title(parsed.title) == "Beta Fund"  # code cell RLMF001 skipped


def test_sheet_without_holdings_table_is_empty():
    frame = pd.DataFrame([["INDEX", None], ["GF", "Some Fund (An open-ended scheme)"]])
    assert parse_portfolio_sheet(frame).holdings == []


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Nippon Nifty 500 Momentum \n50 Index Fund(An open-ended scheme)", "Nippon Nifty 500 Momentum 50 Index Fund"),
        ("Alpha Fund", "Alpha Fund"),
        ("  Alpha   Fund (erstwhile Beta Fund)", "Alpha Fund"),
    ],
)  # fmt: skip
def test_clean_scheme_title(raw, expected):
    assert clean_scheme_title(raw) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Monthly Portfolio Statement as on October 31, 2026", date(2026, 10, 31)),
        ("Monthly Portfolio Statement as on October 31,2026", date(2026, 10, 31)),
        ("Portfolio as on 31-Oct-2026", date(2026, 10, 31)),
        ("Portfolio Statement", None),
    ],
)
def test_parse_as_of(text, expected):
    assert parse_as_of(text) == expected


@pytest.mark.parametrize(
    ("isin", "expected"),
    [
        (ALPHA, True),
        (FOREIGN, True),
        (REIT, False),
        ("INF000A01AA1", False),
        ("IN0020260001", False),
    ],
)
def test_is_stock_isin(isin, expected):
    assert is_stock_isin(isin) is expected
