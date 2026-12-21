"""The "Try sample portfolio" data: a fictional investor's holdings (fake ₹ values, real ISINs).

The story it tells: seven funds that look diversified, but three of them (a Nifty 50 index fund,
a large-cap fund and an ELSS fund) own mostly the same large caps, most money sits in Regular
plans, and one fund (HDFC) has no portfolio data yet so it shows as "not analyzed".
ISINs are Growth options taken from AMFI NAVAll; if a data refresh ever drops one, the test in
tests/test_sample.py fails and this list must be updated.
"""

from datetime import date

from fundlens.cas import Portfolio, PortfolioHolding
from fundlens.models import Plan

# (ISIN, scheme name as a statement would print it, plan, value in ₹)
SAMPLE_HOLDINGS: list[tuple[str, str, Plan, float]] = [
    ("INF879O01027", "Parag Parikh Flexi Cap Fund - Direct Plan - Growth", Plan.DIRECT, 300_000),
    ("INF204K01562", "Nippon India Large Cap Fund - Growth Plan", Plan.REGULAR, 250_000),
    ("INF740KA1MJ3", "DSP Nifty 50 Index Fund - Regular Plan - Growth", Plan.REGULAR, 150_000),
    ("INF740K01185", "DSP ELSS Tax Saver Fund - Regular Plan - Growth", Plan.REGULAR, 150_000),
    ("INF204K01489", "Nippon India Multi Cap Fund - Growth Plan", Plan.REGULAR, 100_000),
    ("INF204K01HY3", "Nippon India Small Cap Fund - Growth Plan", Plan.REGULAR, 100_000),
    ("INF179K01608", "HDFC Flexi Cap Fund - Regular Plan - Growth", Plan.REGULAR, 50_000),
]
SAMPLE_NAV = 100.0  # units are illustrative: value / a round NAV


def sample_portfolio(as_of: date | None = None) -> Portfolio:
    """A Portfolio shaped exactly like parse_cas() output, so it runs through the same pipeline."""
    return Portfolio(
        holdings=[
            PortfolioHolding(
                isin=isin,
                scheme_name=name,
                amc="",
                units=round(value / SAMPLE_NAV, 3),
                value_inr=value,
                plan=plan,
            )
            for isin, name, plan, value in SAMPLE_HOLDINGS
        ],
        source="SAMPLE",
        as_of=as_of,
    )
