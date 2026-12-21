"""Headless UI tests (streamlit.testing) and chart-builder tests. Uses committed public data."""

import math
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from app.charts import (
    fold_sectors,
    overlap_heatmap,
    sector_chart,
    short_fund_name,
    top_stocks_chart,
)
from fundlens.analytics import NON_EQUITY_LABEL, NOT_ANALYZED_LABEL, analyze
from fundlens.matching import match_portfolio
from fundlens.reference import load_reference
from fundlens.sample import sample_portfolio

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
TIMEOUT_S = 60


def _all_text(at: AppTest) -> str:
    parts = [e.value for e in at.markdown] + [e.value for e in at.caption]
    parts += (
        [e.value for e in at.info] + [e.value for e in at.warning] + [e.value for e in at.success]
    )
    return "\n".join(str(p) for p in parts)


def test_landing_page_shows_disclaimer_and_inputs():
    at = AppTest.from_file(APP, default_timeout=TIMEOUT_S).run()
    assert not at.exception
    assert "Informational only, not investment advice." in _all_text(at)
    assert at.button(key="sample_button")
    assert len(at.metric) == 0  # no results before a portfolio is loaded


def test_sample_portfolio_renders_full_analysis():
    at = AppTest.from_file(APP, default_timeout=TIMEOUT_S).run()
    at.button(key="sample_button").click().run()
    assert not at.exception
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Portfolio value"] == "₹11.0 L"
    assert metrics["Funds analyzed"] == "6 of 7"
    assert metrics["Extra for Regular plans"].endswith("/yr")
    assert int(metrics["Overlapping pairs"]) == len(at.warning) >= 2
    text = _all_text(at)
    assert "Sample portfolio (fictional)" in text
    assert "Informational only, not investment advice." in text
    assert "Fund holdings as of" in text
    assert any("HDFC Flexi Cap Fund" in df.value.to_string() for df in at.dataframe)


def test_threshold_slider_changes_flags():
    at = AppTest.from_file(APP, default_timeout=TIMEOUT_S).run()
    at.button(key="sample_button").click().run()
    at.slider[0].set_value(90).run()
    assert not at.exception
    assert {m.label: m.value for m in at.metric}["Overlapping pairs"] == "0"
    assert len(at.success) == 1


def test_clear_results_returns_to_landing():
    at = AppTest.from_file(APP, default_timeout=TIMEOUT_S).run()
    at.button(key="sample_button").click().run()
    at.button(key="clear_button").click().run()
    assert not at.exception
    assert len(at.metric) == 0


@pytest.fixture(scope="module")
def sample_result():
    reference = load_reference()
    return analyze(match_portfolio(sample_portfolio(), reference), reference.holdings)


def test_heatmap_blanks_diagonal_and_uses_fixed_scale(sample_result):
    fig = overlap_heatmap(sample_result.overlap)
    z = fig.data[0].z
    assert all(math.isnan(z[i][i]) for i in range(len(z)))
    assert (fig.data[0].zmin, fig.data[0].zmax) == (0, 100)
    n = len(sample_result.funds)
    assert len(fig.layout.annotations) == n * n - n  # one label per off-diagonal cell


def test_top_stocks_chart_has_twenty_bars(sample_result):
    fig = top_stocks_chart(sample_result.look_through, 20)
    assert len(fig.data[0].y) == 20
    assert fig.data[0].text[0].endswith("%")


def test_sector_chart_folds_tail_and_keeps_special_slices_gray(sample_result):
    folded = fold_sectors(sample_result.sectors, top_n=10)
    assert folded["weight_pct"].sum() == pytest.approx(100.0)
    assert "Other sectors" in set(folded["sector"])
    assert list(folded["sector"])[-2:] == [NON_EQUITY_LABEL, NOT_ANALYZED_LABEL]
    colors = sector_chart(sample_result.sectors).data[0].marker.color
    assert colors[-1] == colors[-2] != colors[0]


def test_fold_sectors_without_tail():
    sectors = pd.DataFrame({"sector": ["Banks", NON_EQUITY_LABEL], "weight_pct": [90.0, 10.0]})
    assert list(fold_sectors(sectors)["sector"]) == ["Banks", NON_EQUITY_LABEL]


def test_short_fund_name():
    assert short_fund_name("Nippon India Large Cap Fund") == "Nippon India Large Cap"
    assert short_fund_name("Fundamental Equity") == "Fundamental Equity"


def test_sample_query_param_opens_sample_directly():
    at = AppTest.from_file(APP, default_timeout=TIMEOUT_S)
    at.query_params["sample"] = "1"
    at.run()
    assert not at.exception
    assert {m.label: m.value for m in at.metric}["Portfolio value"] == "₹11.0 L"
