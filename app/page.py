"""FundLens Streamlit page. All analysis lives in the `fundlens` package; this file only renders.

Privacy (AGENTS.md > Privacy): the uploaded PDF and password are read once inside the submit
handler, passed to fundlens.cas.parse_cas as bytes, and dropped. Nothing touching the PDF is
cached (no st.cache_* on it). Only the anonymous Portfolio (scheme names, units, ₹ values) is kept
in st.session_state for this browser session. After a successful parse the uploader and password
widgets are reset so Streamlit releases the file from memory.
"""

import pandas as pd
import streamlit as st
from streamlit.runtime.uploaded_file_manager import UploadedFile

from app.charts import overlap_heatmap, sector_chart, short_fund_name, top_stocks_chart
from fundlens.analytics import AnalysisResult, analyze, not_analyzed_reason
from fundlens.cas import CasError, Portfolio, parse_cas
from fundlens.formatting import format_inr, format_inr_compact, format_pct
from fundlens.matching import MatchedBy, MatchedHolding, ReferenceData, match_portfolio
from fundlens.reference import data_as_of, load_reference
from fundlens.sample import sample_portfolio

DISCLAIMER = "Informational only, not investment advice."
CAMS_CAS_URL = "https://www.camsonline.com/Investors/Statements/Consolidated-Account-Statement"
KFINTECH_CAS_URL = "https://mfs.kfintech.com/investor/General/ConsolidatedAccountStatement"
TOP_STOCKS = 20
DEFAULT_THRESHOLD_PCT = 50


@st.cache_resource(show_spinner="Loading fund data…")
def get_reference() -> ReferenceData:
    """Public reference data only (AMFI + AMC disclosures). Never cache anything user-provided."""
    return load_reference()


def _init_state() -> None:
    st.session_state.setdefault("portfolio", None)
    st.session_state.setdefault("upload_nonce", 0)
    st.session_state.setdefault("threshold", DEFAULT_THRESHOLD_PCT)


def _handle_upload(uploaded: UploadedFile | None, password: str) -> None:
    if uploaded is None:
        st.error("Choose your CAS PDF first.")
        return
    if not password:
        st.error("Enter the PDF password.")
        return
    try:
        with st.spinner("Reading your statement in memory…"):
            portfolio = parse_cas(uploaded.getvalue(), password)
    except CasError as error:
        st.error(str(error))
        return
    st.session_state["portfolio"] = portfolio
    st.session_state["upload_nonce"] += 1  # new widget keys -> file and password are released
    st.rerun()


def render_inputs() -> None:
    upload_col, sample_col = st.columns([3, 2], gap="large")
    with upload_col:
        nonce = st.session_state["upload_nonce"]
        with st.form(f"cas_form_{nonce}", clear_on_submit=True, border=True):
            st.markdown("**Analyze your CAS**")
            uploaded = st.file_uploader(
                "CAMS / KFintech Consolidated Account Statement (PDF)",
                type=["pdf"],
                key=f"cas_file_{nonce}",
            )
            password = st.text_input(
                "PDF password", type="password", key=f"cas_pw_{nonce}", autocomplete="off"
            )
            submitted = st.form_submit_button("Analyze", type="primary")
        if submitted:
            _handle_upload(uploaded, password)
        st.caption(
            "🔒 Processed in memory only: never saved, logged or shared. "
            "Name, PAN, email, phone and folio numbers are discarded right after reading."
        )
    with sample_col:
        st.markdown("**No statement handy?**")
        st.write("See FundLens on a fictional 7-fund portfolio worth ₹11 lakh.")
        if st.button("Try sample portfolio", key="sample_button"):
            st.session_state["portfolio"] = sample_portfolio()
            st.rerun()
        with st.expander("How do I get my CAS?"):
            st.markdown(
                f"Request a **Detailed** CAS from [CAMS]({CAMS_CAS_URL}) or "
                f"[KFintech]({KFINTECH_CAS_URL}). It arrives by email as a PDF protected "
                "with the password you choose."
            )


def render_summary(result: AnalysisResult, portfolio: Portfolio) -> None:
    cost = result.cost
    n_total = len(result.funds) + len(
        {h.scheme_name_key or h.cas_scheme_name for h in result.not_analyzed}
    )
    cols = st.columns(5)
    cols[0].metric("Portfolio value", format_inr_compact(result.total_value_inr))
    cols[1].metric(
        "Funds analyzed",
        f"{len(result.funds)} of {n_total}",
        help=f"{format_pct(result.coverage_pct)} of your portfolio value has holdings data.",
    )
    cols[2].metric(
        "Annual cost",
        f"{format_inr(cost.total_annual_cost_inr)}/yr",
        help=f"Σ value × expense ratio (TER). Weighted TER {format_pct(cost.weighted_ter_pct, 2)}.",
    )
    cols[3].metric(
        "Extra for Regular plans",
        f"{format_inr(cost.regular_extra_inr)}/yr",
        help="What the same money would cost less per year in the Direct plan of each fund.",
    )
    cols[4].metric(
        "Overlapping pairs",
        str(len(result.redundancy)),
        help=f"Fund pairs sharing more than {result.threshold_pct:.0f}% of their holdings.",
    )
    source = (
        "Sample portfolio (fictional)"
        if portfolio.source == "SAMPLE"
        else f"{portfolio.source} statement"
    )
    as_of = f", as of {portfolio.as_of:%d %b %Y}" if portfolio.as_of else ""
    st.caption(f"{source}{as_of}.")


def render_redundancy(result: AnalysisResult) -> None:
    st.subheader("Redundant fund pairs")
    st.slider(
        "Flag pairs that overlap more than",
        min_value=20,
        max_value=90,
        step=5,
        format="%d%%",
        key="threshold",
        width=360,
    )
    if not result.redundancy:
        st.success(f"✅ No pair of funds overlaps by more than {result.threshold_pct:.0f}%.")
        return
    for flag in result.redundancy:
        st.warning(
            f"**{short_fund_name(flag.fund_a)}** and **{short_fund_name(flag.fund_b)}** share "
            f"**{flag.overlap_pct:.0f}%** of their holdings.",
            icon="⚠️",
        )
    st.caption(
        "Overlap = Σ over common stocks of the smaller of the two weights. Two funds above "
        f"{result.threshold_pct:.0f}% behave much like one fund."
    )


def render_overlap(result: AnalysisResult) -> None:
    st.subheader("Overlap between your funds")
    if len(result.funds) < 2:
        st.info("At least two analyzed funds are needed for an overlap matrix.")
        return
    st.plotly_chart(
        overlap_heatmap(result.overlap), width="stretch", config={"displayModeBar": False}
    )
    with st.expander("Table view"):
        table = result.overlap.round(1).copy()
        for name in table.index:
            table.loc[name, name] = float("nan")
        st.dataframe(table.rename(index=short_fund_name, columns=short_fund_name), width="stretch")


def render_exposure(result: AnalysisResult) -> None:
    st.subheader("What you really own")
    st.caption(
        "Look-through exposure: each fund's holdings weighted by how much you hold in that fund."
    )
    stocks_col, sectors_col = st.columns(2, gap="large")
    with stocks_col:
        st.markdown(f"**Top {TOP_STOCKS} stocks** · % of total portfolio")
        if result.look_through.empty:
            st.info("No analyzed funds.")
        else:
            st.plotly_chart(top_stocks_chart(result.look_through, TOP_STOCKS), width="stretch",
                            config={"displayModeBar": False})  # fmt: skip
    with sectors_col:
        st.markdown("**Sector split** · % of total portfolio")
        if not result.sectors.empty:
            st.plotly_chart(
                sector_chart(result.sectors), width="stretch", config={"displayModeBar": False}
            )
    with st.expander("Table view: all stocks"):
        table = result.look_through.rename(
            columns={
                "stock_name": "Stock",
                "sector": "Sector",
                "weight_pct": "% of portfolio",
                "n_funds": "Held via funds",
            }
        ).drop(columns=["stock_isin"])
        st.dataframe(table.round(3), width="stretch", hide_index=True)


def render_cost(result: AnalysisResult) -> None:
    st.subheader("What your funds cost per year")
    per_fund = result.cost.per_fund.copy()
    per_fund["Fund"] = per_fund["name"].map(short_fund_name)
    table = pd.DataFrame(
        {
            "Fund": per_fund["Fund"],
            "Plan": per_fund["plan"],
            "Value": per_fund["value_inr"].map(format_inr),
            "TER": per_fund["ter_pct"].map(lambda v: format_pct(None if pd.isna(v) else v, 2)),
            "Direct-plan TER": per_fund["direct_ter_pct"].map(
                lambda v: format_pct(None if pd.isna(v) else v, 2)
            ),
            "Cost / yr": per_fund["annual_cost_inr"].map(
                lambda v: "unknown" if pd.isna(v) else format_inr(v)
            ),
            "Extra vs Direct / yr": per_fund["regular_extra_inr"].map(format_inr),
        }
    )
    st.dataframe(table, width="stretch", hide_index=True)
    if result.cost.unknown_ter_funds:
        st.caption(
            "TER unknown (left out of the totals, not counted as zero): "
            + ", ".join(result.cost.unknown_ter_funds)
        )


def render_not_analyzed(matched: list[MatchedHolding], result: AnalysisResult) -> None:
    name_matched = [m for m in matched if m.matched_by == MatchedBy.NAME]
    if result.not_analyzed:
        st.subheader("Not analyzed")
        rows = [
            {
                "Fund": h.display_name,
                "Value": format_inr(h.value_inr),
                "Why": not_analyzed_reason(h),
            }
            for h in result.not_analyzed
        ]
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
        st.caption(
            "FundLens never guesses holdings. These funds are excluded from overlap and exposure."
        )
    if name_matched:
        st.caption(
            "Matched by name (no ISIN on the statement): "
            + ", ".join(f"{m.display_name} ({m.match_score:.0f}% match)" for m in name_matched)
        )


def render_footer(reference: ReferenceData) -> None:
    dates = data_as_of(reference)
    parts = [
        f"Fund holdings as of {dates['holdings']:%d %b %Y}" if dates["holdings"] else None,
        f"expense ratios (AMFI) as of {dates['ter']:%d %b %Y}" if dates["ter"] else None,
        f"scheme list (AMFI) as of {dates['nav']:%d %b %Y}" if dates["nav"] else None,
    ]
    st.divider()
    st.caption(" · ".join(p for p in parts if p) + ".")
    st.caption(
        f"**{DISCLAIMER}** FundLens does not recommend funds. Data: AMFI and AMC disclosures."
    )


def main() -> None:
    st.set_page_config(page_title="FundLens", page_icon="🔍", layout="wide")
    _init_state()
    st.title("FundLens")
    st.markdown("See how much your mutual funds really overlap, and what they cost you every year.")
    st.info(DISCLAIMER, icon="ℹ️")

    reference = get_reference()
    if st.session_state["portfolio"] is None and st.query_params.get("sample") == "1":
        st.session_state["portfolio"] = sample_portfolio()  # shareable demo link: ?sample=1
    render_inputs()

    portfolio: Portfolio | None = st.session_state["portfolio"]
    if portfolio is None:
        render_footer(reference)
        return

    # The slider is drawn inside render_redundancy(); its keyed value is already in session_state
    threshold = st.session_state["threshold"]
    matched = match_portfolio(portfolio, reference)
    result = analyze(matched, reference.holdings, threshold_pct=float(threshold))

    st.divider()
    render_summary(result, portfolio)
    render_redundancy(result)
    render_overlap(result)
    render_exposure(result)
    render_cost(result)
    render_not_analyzed(matched, result)
    if st.button("Clear results", key="clear_button"):
        st.session_state["portfolio"] = None
        st.rerun()
    render_footer(reference)
