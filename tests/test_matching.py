import pandas as pd
import pytest

from fundlens.cas import Portfolio, PortfolioHolding
from fundlens.matching import (
    MatchedBy,
    ReferenceData,
    match_holding,
    match_portfolio,
    strip_plan_words,
)
from fundlens.models import Plan
from fundlens.text import name_key


def _row(
    isin,
    name,
    amc="Alpha Mutual Fund",
    plan="Direct",
    option="Growth",
    kind="payout_or_growth",
    ter=(1.5, 0.5),
):
    regular, direct = ter
    return {
        "isin": isin,
        "isin_kind": kind,
        "scheme_name": name,
        "scheme_name_key": name_key(name),
        "amc": amc,
        "category": "Equity Scheme - Large Cap Fund",
        "plan": plan,
        "option_kind": option,
        "regular_ter_pct": regular,
        "direct_ter_pct": direct,
        "ter_pct": direct if plan == "Direct" else regular if plan == "Regular" else None,
    }


@pytest.fixture
def reference() -> ReferenceData:
    schemes = pd.DataFrame(
        [
            _row("INF000A01AA1", "Alpha Bluechip Fund"),
            _row("INF000A01AB9", "Alpha Bluechip Fund", plan="Regular"),
            _row("INF000A01AC7", "Alpha Bluechip Fund", plan="Regular", option="IDCW"),
            _row("INF000A02AA9", "Alpha Midcap Fund"),
            _row("INF000A03AA7", "Alpha Nifty Next 50 Index Fund"),
            _row("INF000B01AA0", "Beta Flexi Cap Fund", amc="Beta Mutual Fund", ter=(2.0, 1.0)),
            _row(
                "INF000B02AA8",
                "Beta Legacy Fund - Regular Plan - Growth",
                amc="Beta Mutual Fund",
                plan="Unknown",
            ),
        ]
    )
    holdings = pd.DataFrame(
        {"scheme_name_key": ["alpha bluechip fund"], "stock_isin": ["INE000A01011"]}
    )
    return ReferenceData(schemes=schemes, holdings=holdings)


def _holding(name, isin=None, amc="Alpha Mutual Fund", plan=Plan.UNKNOWN, value=1000.0):
    return PortfolioHolding(
        isin=isin, scheme_name=name, amc=amc, units=10, value_inr=value, plan=plan
    )


def test_isin_match_carries_plan_ter_and_coverage(reference):
    m = match_holding(_holding("whatever the CAS prints", isin="INF000A01AB9"), reference)
    assert m.matched_by == MatchedBy.ISIN
    assert (m.plan, m.ter_pct, m.direct_ter_pct, m.regular_ter_pct) == (Plan.REGULAR, 1.5, 0.5, 1.5)
    assert m.has_holdings is True
    assert m.display_name == "Alpha Bluechip Fund"


def test_name_fallback_strips_plan_words_and_picks_plan_and_option(reference):
    h = _holding("Alpha Bluechip Fund - Regular Plan - IDCW Option", plan=Plan.REGULAR)
    m = match_holding(h, reference)
    assert m.matched_by == MatchedBy.NAME
    assert m.isin == "INF000A01AC7"
    assert m.match_score == 100.0


def test_name_fallback_handles_spacing_and_formerly(reference):
    m = match_holding(
        _holding(
            "Alpha Mid Cap Fund (formerly Alpha Emerging Fund) Direct Growth", plan=Plan.DIRECT
        ),
        reference,
    )
    assert (m.matched_by, m.isin) == (MatchedBy.NAME, "INF000A02AA9")
    assert m.has_holdings is False  # matched, but no portfolio disclosure -> "not analyzed"


def test_name_without_direct_is_treated_as_regular_plan(reference):
    m = match_holding(_holding("Alpha Bluechip Fund - Growth Option"), reference)
    assert (m.isin, m.plan, m.ter_pct) == ("INF000A01AB9", Plan.REGULAR, 1.5)


def test_typo_fuzzy_match_allowed(reference):
    m = match_holding(
        _holding("Alpha Bluechp Fund - Direct Plan - Growth", plan=Plan.DIRECT), reference
    )
    assert (m.matched_by, m.isin) == (MatchedBy.NAME, "INF000A01AA1")
    assert 90 <= m.match_score < 100


def test_extra_word_never_fuzzy_matched(reference):
    # Scores ~91 against "Alpha Nifty Next 50 Index Fund" but differs by a whole word
    m = match_holding(_holding("Alpha Nifty 50 Index Fund - Direct Growth"), reference)
    assert m.matched_by == MatchedBy.NONE
    assert m.isin is None and m.has_holdings is False


def test_amc_label_restricts_candidates(reference):
    m = match_holding(_holding("Bluechip Fund", amc="Beta Mutual Fund"), reference)
    assert m.matched_by == MatchedBy.NONE  # Alpha's Bluechip is not a Beta scheme


def test_unknown_isin_falls_back_to_name(reference):
    m = match_holding(
        _holding("Beta Flexi Cap Fund Direct Growth", isin="INF999Z99ZZ9", amc="BETA MUTUAL FUND"),
        reference,
    )
    assert (m.matched_by, m.isin, m.cas_isin) == (MatchedBy.NAME, "INF000B01AA0", "INF999Z99ZZ9")


def test_unknown_master_plan_falls_back_to_cas_plan(reference):
    m = match_holding(
        _holding("Beta Legacy Fund", isin="INF000B02AA8", plan=Plan.REGULAR), reference
    )
    assert m.plan == Plan.REGULAR


def test_plan_word_stripping_collision_is_ambiguous_not_guessed(reference):
    schemes = pd.concat(
        [reference.schemes, pd.DataFrame([_row("INF000A09AA3", "Alpha Growth Bluechip Fund")])],
        ignore_index=True,
    )
    ref = ReferenceData(schemes=schemes, holdings=reference.holdings)
    # Both "alpha bluechip fund" and "alpha growth bluechip fund" clean to "alpha bluechip fund"
    m = match_holding(_holding("Alpha Bluechip Fund Direct"), ref)
    assert m.matched_by == MatchedBy.NONE


def test_match_portfolio_keeps_order_and_values(reference):
    portfolio = Portfolio(
        holdings=[
            _holding("Alpha Bluechip Fund", isin="INF000A01AA1", value=2000),
            _holding("Nope Fund", value=10),
        ],
        source="CAMS",
    )
    matched = match_portfolio(portfolio, reference)
    assert [(m.matched_by, m.value_inr) for m in matched] == [
        (MatchedBy.ISIN, 2000),
        (MatchedBy.NONE, 10),
    ]


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        ("alpha bluechip fund direct plan growth option", "alpha bluechip fund"),
        ("alpha fund regular plan income distribution cum capital withdrawal option", "alpha fund"),
        ("alpha growth fund", "alpha fund"),  # known trade-off, see AGENTS.md
    ],
)
def test_strip_plan_words(key, expected):
    assert strip_plan_words(key) == expected
