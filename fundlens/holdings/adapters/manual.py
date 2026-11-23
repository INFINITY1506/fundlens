"""AMCs whose portfolio files cannot be fetched by script (bot walls / tokenised JS APIs).

A human downloads the month-end portfolio workbook(s) and drops them, unrenamed, into
data/raw/holdings/<slug>/<YYYY-MM>/ (zips are fine). They are then parsed with the generic SEBI
parser. Layouts for these AMCs are UNVERIFIED until a real file has been parsed; check the
coverage report printed by `python -m fundlens.ingest holdings` after dropping files.
"""

from fundlens.holdings.sources import AmcSource

SOURCES: list[AmcSource] = [
    AmcSource(
        slug="hdfc",
        amc="HDFC Mutual Fund",
        manual_instructions=(
            "hdfcfund.com > Statutory Disclosure > Portfolio > Monthly Portfolio: the month-end "
            "file(s) for HDFC Flexi Cap, Mid Cap, Small Cap, Large Cap (or the all-schemes zip). "
            "Site returns 403 to scripts."
        ),
    ),
    AmcSource(
        slug="sbi",
        amc="SBI Mutual Fund",
        manual_instructions=(
            "sbimf.com/portfolios > Frequency: Monthly > month: the 'All Schemes' monthly "
            "portfolio workbook (or SBI Large Cap, Small Cap, Contra, Focused sheets). API needs "
            "a browser session token."
        ),
    ),
    AmcSource(
        slug="icici",
        amc="ICICI Prudential Mutual Fund",
        manual_instructions=(
            "icicipruamc.com > Downloads > Monthly Portfolio Disclosures: the month-end zip/xlsx "
            "(needs ICICI Prudential Large Cap, Value). Old URL redirects to a dead host."
        ),
    ),
    AmcSource(
        slug="kotak",
        amc="Kotak Mahindra Mutual Fund",
        manual_instructions=(
            "kotakmf.com > Information > Portfolios > Monthly: month-end workbook (Kotak Mid Cap, "
            "Flexi Cap, Small Cap, Large & Mid Cap). Radware bot wall blocks scripts."
        ),
    ),
    AmcSource(
        slug="axis",
        amc="Axis Mutual Fund",
        manual_instructions=(
            "axismf.com > Statutory Disclosures > Monthly Portfolio: month-end workbook "
            "(Axis Large Cap, Midcap, ELSS Tax Saver). Links are rendered by JavaScript."
        ),
    ),
    AmcSource(
        slug="mirae",
        amc="Mirae Asset Mutual Fund",
        manual_instructions=(
            "miraeassetmf.co.in/downloads/portfolio > Monthly: month-end workbook (Mirae Asset "
            "Large Cap, Large & Midcap). Links are fetched by a JS AJAX call."
        ),
    ),
    AmcSource(
        slug="uti",
        amc="UTI Mutual Fund",
        manual_instructions=(
            "utimf.com/downloads/consolidate-all-portfolio-disclosure: month-end consolidated "
            "portfolio (UTI Flexi Cap, UTI Nifty 50 Index). Links are rendered by JavaScript."
        ),
    ),
    AmcSource(
        slug="absl",
        amc="Aditya Birla Sun Life Mutual Fund",
        manual_instructions=(
            "mutualfund.adityabirlacapital.com/forms-and-downloads/portfolio > Monthly: month-end "
            "workbook (ABSL Large Cap). Links come from a session-bound API."
        ),
    ),
    AmcSource(
        slug="quant",
        amc="quant Mutual Fund",
        manual_instructions=(
            "quantmutual.com > Statutory Disclosures > Portfolio: month-end workbook "
            "(quant Small Cap). Static links on that page are commission files only."
        ),
    ),
    AmcSource(
        slug="motilal",
        amc="Motilal Oswal Mutual Fund",
        manual_instructions=(
            "motilaloswalmf.com/downloads/scheme-portfolio-details: month-end workbook "
            "(Motilal Oswal Midcap/Flexi Cap). Links are rendered by JavaScript."
        ),
    ),
]
