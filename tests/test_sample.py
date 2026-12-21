"""The sample portfolio must stay valid against the committed reference data.

These tests read data/processed/*.parquet (public AMFI/AMC data, no personal data). If a data
refresh breaks them, update SAMPLE_HOLDINGS in fundlens/sample.py.
"""

import pytest

from fundlens.analytics import analyze
from fundlens.matching import MatchedBy, match_portfolio
from fundlens.models import Plan
from fundlens.reference import load_reference
from fundlens.sample import SAMPLE_HOLDINGS, sample_portfolio


@pytest.fixture(scope="module")
def matched():
    return match_portfolio(sample_portfolio(), load_reference())


def test_every_sample_isin_matches_by_isin_with_expected_plan(matched):
    assert [m.matched_by for m in matched] == [MatchedBy.ISIN] * len(SAMPLE_HOLDINGS)
    assert [m.plan for m in matched] == [plan for _, _, plan, _ in SAMPLE_HOLDINGS]


def test_every_sample_fund_has_a_ter(matched):
    assert all(m.ter_pct is not None for m in matched)


def test_sample_shows_analyzed_and_not_analyzed_funds(matched):
    not_analyzed = [m.scheme_name for m in matched if not m.has_holdings]
    assert not_analyzed == ["HDFC Flexi Cap Fund"]  # deliberate "not analyzed" demo


def test_sample_is_mostly_regular_plans(matched):
    regular_value = sum(m.value_inr for m in matched if m.plan == Plan.REGULAR)
    assert regular_value / sum(m.value_inr for m in matched) > 0.5


def test_sample_portfolio_shape():
    portfolio = sample_portfolio()
    assert portfolio.source == "SAMPLE"
    assert portfolio.total_value_inr == 1_100_000


def test_sample_analysis_demonstrates_every_feature(matched):
    result = analyze(matched, load_reference().holdings)
    assert len(result.redundancy) >= 2  # several fund pairs above 50% overlap
    assert all(f.overlap_pct > 50 for f in result.redundancy)
    assert [h.scheme_name for h in result.not_analyzed] == ["HDFC Flexi Cap Fund"]
    assert 80 < result.coverage_pct < 100
    assert result.cost.regular_extra_inr > 0
    assert result.cost.unknown_ter_funds == []
    assert result.sectors["weight_pct"].sum() == pytest.approx(100.0)
    top = result.look_through.iloc[0]
    assert top["n_funds"] >= 4  # the top stock really is spread across many funds
