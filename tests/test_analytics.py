"""Analytics tests with hand-calculated expectations (fake funds, fake stocks).

Fund A (value ₹60,000, Regular, TER reg 1.5 / dir 0.5):  X 40%, Y 30%, Z 20%   -> equity 90%
Fund B (value ₹40,000, Direct,  TER reg 2.0 / dir 1.0):  X 10%, Y 50%, W 40%   -> equity 100%
Stocks: X, Y = Banks; Z = IT - Software; W = Pharma

Overlap(A,B) = min(40,10) + min(30,50) = 10 + 30 = 40
Look-through (total ₹100,000 -> shares 0.6 / 0.4):
  X = .6*40 + .4*10 = 28;  Y = .6*30 + .4*50 = 38;  Z = .6*20 = 12;  W = .4*40 = 16   (Σ 94)
  Cash, debt & other = .6*(100-90) + .4*(100-100) = 6                               (Σ 100)
Cost: A = 60,000*1.5% = 900; B = 40,000*1.0% = 400; total 1,300; weighted TER 1.3%
  Regular extra: A = 60,000*(1.5-0.5)% = 600; B is Direct -> 0
"""

from datetime import date

import pandas as pd
import pytest

from fundlens.analytics import (
    NON_EQUITY_LABEL,
    NOT_ANALYZED_LABEL,
    analyze,
    annual_cost,
    overlap_pct,
    redundancy_flags,
)
from fundlens.matching import MatchedBy, MatchedHolding
from fundlens.models import Plan

X, Y, Z, W = "INE000X01011", "INE000Y01019", "INE000Z01017", "INE000W01015"
SECTOR = {X: "Banks", Y: "Banks", Z: "IT - Software", W: "Pharma"}
NAME = {X: "X Bank", Y: "Y Bank", Z: "Z Tech", W: "W Pharma"}
AS_OF = date(2026, 11, 30)


def _holdings(portfolios: dict[str, dict[str, float]]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "scheme_name_key": key,
                "stock_isin": isin,
                "stock_name": NAME.get(isin, isin),
                "sector": SECTOR.get(isin, "Other"),
                "weight_pct": weight,
                "as_of": AS_OF,
            }
            for key, stocks in portfolios.items()
            for isin, weight in stocks.items()
        ]
    )


def _matched(
    key, value, plan=Plan.DIRECT, ter=(1.5, 0.5), has_holdings=True, matched_by=MatchedBy.ISIN
):
    regular, direct = ter
    plan_ter = regular if plan == Plan.REGULAR else direct
    return MatchedHolding(
        cas_isin=None,
        cas_scheme_name=f"{key} (as printed)",
        units=1,
        value_inr=value,
        matched_by=matched_by,
        scheme_name=None if matched_by == MatchedBy.NONE else key.title(),
        scheme_name_key=None if matched_by == MatchedBy.NONE else key,
        plan=plan,
        ter_pct=plan_ter,
        regular_ter_pct=regular,
        direct_ter_pct=direct,
        has_holdings=has_holdings,
    )


@pytest.fixture
def holdings() -> pd.DataFrame:
    return _holdings({"fund a": {X: 40, Y: 30, Z: 20}, "fund b": {X: 10, Y: 50, W: 40}})


@pytest.fixture
def two_funds() -> list[MatchedHolding]:
    return [
        _matched("fund a", 60_000, Plan.REGULAR, ter=(1.5, 0.5)),
        _matched("fund b", 40_000, Plan.DIRECT, ter=(2.0, 1.0)),
    ]


def test_overlap_hand_calculated(holdings, two_funds):
    result = analyze(two_funds, holdings)
    assert result.overlap.loc["Fund A", "Fund B"] == pytest.approx(40.0)
    assert result.overlap.loc["Fund B", "Fund A"] == pytest.approx(40.0)  # symmetric
    assert result.overlap.loc["Fund A", "Fund A"] == pytest.approx(90.0)  # diagonal = equity %
    assert list(result.overlap.index) == ["Fund A", "Fund B"]  # largest value first


def test_look_through_hand_calculated(holdings, two_funds):
    stocks = analyze(two_funds, holdings).look_through.set_index("stock_isin")
    assert stocks["weight_pct"].to_dict() == pytest.approx({X: 28.0, Y: 38.0, Z: 12.0, W: 16.0})
    assert list(stocks.index) == [Y, X, W, Z]  # sorted by weight
    assert stocks.loc[X, "n_funds"] == 2 and stocks.loc[Z, "n_funds"] == 1


def test_sector_exposure_sums_to_100_with_non_equity_slice(holdings, two_funds):
    sectors = analyze(two_funds, holdings).sectors.set_index("sector")["weight_pct"]
    assert sectors.to_dict() == pytest.approx(
        {"Banks": 66.0, "Pharma": 16.0, "IT - Software": 12.0, NON_EQUITY_LABEL: 6.0}
    )
    assert sectors.sum() == pytest.approx(100.0)


def test_cost_hand_calculated(two_funds):
    cost = annual_cost(two_funds)
    assert cost.total_annual_cost_inr == pytest.approx(1300.0)
    assert cost.regular_extra_inr == pytest.approx(600.0)
    assert cost.weighted_ter_pct == pytest.approx(1.3)
    assert cost.per_fund["annual_cost_inr"].tolist() == pytest.approx([900.0, 400.0])
    assert cost.unknown_ter_funds == []


def test_not_analyzed_fund_dilutes_exposure_and_is_listed(holdings, two_funds):
    # Fund C (₹100,000) matched but has no holdings data: total becomes ₹200,000, so every
    # look-through weight halves and 50% of the portfolio is "Not analyzed".
    portfolio = [*two_funds, _matched("fund c", 100_000, has_holdings=False)]
    result = analyze(portfolio, holdings)
    stocks = result.look_through.set_index("stock_isin")["weight_pct"]
    assert stocks.to_dict() == pytest.approx({X: 14.0, Y: 19.0, Z: 6.0, W: 8.0})
    sectors = result.sectors.set_index("sector")["weight_pct"]
    assert sectors[NOT_ANALYZED_LABEL] == pytest.approx(50.0)
    assert sectors[NON_EQUITY_LABEL] == pytest.approx(3.0)
    assert sectors.sum() == pytest.approx(100.0)
    assert [h.display_name for h in result.not_analyzed] == ["Fund C"]
    assert result.coverage_pct == pytest.approx(50.0)
    assert list(result.overlap.index) == ["Fund A", "Fund B"]  # C never enters the matrix


def test_unmatched_fund_is_not_analyzed_and_unknown_ter_not_zero(holdings, two_funds):
    unmatched = _matched("mystery fund", 50_000, matched_by=MatchedBy.NONE, has_holdings=False)
    unmatched = unmatched.model_copy(
        update={"ter_pct": None, "regular_ter_pct": None, "direct_ter_pct": None}
    )
    result = analyze([*two_funds, unmatched], holdings)
    assert [h.cas_scheme_name for h in result.not_analyzed] == ["mystery fund (as printed)"]
    assert result.cost.total_annual_cost_inr == pytest.approx(1300.0)  # not 1300 + 0
    assert result.cost.weighted_ter_pct == pytest.approx(1.3)  # unknown value excluded
    assert result.cost.unknown_ter_funds == ["mystery fund (as printed)"]


def test_regular_plan_with_unknown_direct_ter_adds_no_extra():
    h = _matched("fund a", 10_000, Plan.REGULAR).model_copy(update={"direct_ter_pct": None})
    assert annual_cost([h]).regular_extra_inr == 0.0


def test_two_plans_of_same_scheme_are_one_fund_for_overlap_but_two_cost_rows(holdings):
    portfolio = [
        _matched("fund a", 30_000, Plan.DIRECT),
        _matched("fund a", 30_000, Plan.REGULAR),
        _matched("fund b", 40_000, Plan.DIRECT, ter=(2.0, 1.0)),
    ]
    result = analyze(portfolio, holdings)
    assert [f.value_inr for f in result.funds] == [60_000, 40_000]
    # Same shares as the two-fund case -> same look-through
    assert result.look_through.set_index("stock_isin")["weight_pct"][X] == pytest.approx(28.0)
    assert len(result.cost.per_fund) == 3
    assert result.cost.regular_extra_inr == pytest.approx(30_000 * 1.0 / 100)


def test_identical_and_disjoint_funds():
    a = pd.Series({X: 60.0, Y: 40.0})
    assert overlap_pct(a, a.copy()) == pytest.approx(100.0)
    assert overlap_pct(a, pd.Series({Z: 50.0, W: 50.0})) == 0.0
    assert overlap_pct(a, pd.Series(dtype=float)) == 0.0


def test_redundancy_flags_strictly_above_threshold(holdings):
    matrix = pd.DataFrame(
        [[100, 50, 70], [50, 100, 20], [70, 20, 100]],
        index=["A", "B", "C"],
        columns=["A", "B", "C"],
        dtype=float,
    )
    flags = redundancy_flags(matrix, threshold_pct=50)
    assert [(f.fund_a, f.fund_b, f.overlap_pct) for f in flags] == [
        ("A", "C", 70.0)
    ]  # 50 is not above 50
    assert [f.fund_b for f in redundancy_flags(matrix, threshold_pct=10)] == ["C", "B", "C"]


def test_empty_portfolio_is_safe():
    result = analyze(
        [],
        _holdings({}).reindex(
            columns=["scheme_name_key", "stock_isin", "stock_name", "sector", "weight_pct", "as_of"]
        ),
    )
    assert result.funds == [] and result.redundancy == [] and result.look_through.empty
    assert result.coverage_pct == 0.0
