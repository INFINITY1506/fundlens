"""Portfolio analytics: overlap, look-through exposure, annual cost, redundancy flags.

All functions are pure. Inputs are `MatchedHolding`s (from fundlens.matching) and the holdings
frame (data/processed/holdings.parquet, weights on a 0–100 scale). Formulas (AGENTS.md):

    Overlap(A,B)      = Σ_{s ∈ A∩B} min(w_A(s), w_B(s))                    (stocks matched by ISIN)
    LookThrough(s)    = Σ_f (value_f / total_value) × w_f(s)
    AnnualCost        = Σ_f value_f × TER_f / 100
    RegularPlanExtra  = Σ_{f in Regular plans} value_f × (TER_regular − TER_direct) / 100

Rules:
- A fund is *analyzed* only if it matched the scheme master and has portfolio holdings. Others are
  listed as not analyzed; their holdings are never guessed.
- Fund weights are used as published (an 85%-equity fund is not scaled to 100%).
- total_value in LookThrough is the whole portfolio, including not-analyzed funds, so exposure is
  never overstated; sector_exposure() adds explicit "Cash, debt & other" and "Not analyzed" slices.
- Several CAS holdings of the same scheme (e.g. Direct + Regular) are one fund for overlap and
  look-through, but stay separate for cost (their TERs differ).
- Unknown TER is reported, never treated as 0%.
"""

from dataclasses import dataclass, field
from datetime import date
from itertools import combinations

import pandas as pd

from fundlens.matching import MatchedBy, MatchedHolding
from fundlens.models import Plan

DEFAULT_REDUNDANCY_THRESHOLD_PCT = 50.0
NON_EQUITY_LABEL = "Cash, debt & other"
NOT_ANALYZED_LABEL = "Not analyzed"


@dataclass(frozen=True)
class Fund:
    """One analyzed scheme (CAS holdings of the same scheme combined)."""

    key: str  # scheme_name_key
    name: str
    value_inr: float
    equity_pct: float  # Σ stock weights in its portfolio
    as_of: date | None


@dataclass(frozen=True)
class RedundancyFlag:
    fund_a: str
    fund_b: str
    overlap_pct: float


@dataclass
class CostSummary:
    per_fund: pd.DataFrame  # name, plan, value_inr, ter_pct, annual_cost_inr, regular_extra_inr
    total_annual_cost_inr: float  # over funds with known TER
    regular_extra_inr: float  # extra paid by Regular plans vs Direct, per year
    weighted_ter_pct: float | None  # total cost / value of funds with known TER
    unknown_ter_funds: list[str] = field(default_factory=list)


@dataclass
class AnalysisResult:
    funds: list[Fund]
    not_analyzed: list[MatchedHolding]
    total_value_inr: float
    analyzed_value_inr: float
    overlap: pd.DataFrame  # fund name x fund name, %
    look_through: pd.DataFrame  # stock_isin, stock_name, sector, weight_pct, n_funds
    sectors: pd.DataFrame  # sector, weight_pct (sums to ~100 incl. non-equity + not analyzed)
    cost: CostSummary
    redundancy: list[RedundancyFlag]
    threshold_pct: float

    @property
    def coverage_pct(self) -> float:
        """Share of portfolio value that could be analyzed."""
        return 100 * self.analyzed_value_inr / self.total_value_inr if self.total_value_inr else 0.0


def is_analyzable(holding: MatchedHolding) -> bool:
    return holding.matched_by != MatchedBy.NONE and holding.has_holdings


def build_funds(matched: list[MatchedHolding], holdings: pd.DataFrame) -> list[Fund]:
    """Combine analyzable CAS holdings per scheme, largest value first."""
    values: dict[str, float] = {}
    names: dict[str, str] = {}
    for h in matched:
        if is_analyzable(h) and h.scheme_name_key:
            values[h.scheme_name_key] = values.get(h.scheme_name_key, 0.0) + h.value_inr
            names.setdefault(h.scheme_name_key, h.display_name)
    subset = holdings[holdings["scheme_name_key"].isin(list(values))]
    equity = subset.groupby("scheme_name_key")["weight_pct"].sum()
    as_of = subset.groupby("scheme_name_key")["as_of"].max()
    funds = [
        Fund(
            key=key,
            name=names[key],
            value_inr=value,
            equity_pct=float(equity.get(key, 0.0)),
            as_of=as_of.get(key),
        )
        for key, value in values.items()
    ]
    return sorted(funds, key=lambda f: f.value_inr, reverse=True)


def fund_weights(holdings: pd.DataFrame, key: str) -> pd.Series:
    """Stock ISIN -> weight % for one scheme."""
    rows = holdings[holdings["scheme_name_key"] == key]
    return rows.groupby("stock_isin")["weight_pct"].sum()


def overlap_pct(weights_a: pd.Series, weights_b: pd.Series) -> float:
    """Σ over common stocks of min(w_a, w_b)."""
    common = weights_a.index.intersection(weights_b.index)
    if common.empty:
        return 0.0
    return float(pd.concat([weights_a[common], weights_b[common]], axis=1).min(axis=1).sum())


def overlap_matrix(funds: list[Fund], holdings: pd.DataFrame) -> pd.DataFrame:
    """Symmetric fund × fund overlap in %. Diagonal = the fund's own equity % (formula with A=B)."""
    weights = {f.key: fund_weights(holdings, f.key) for f in funds}
    names = [f.name for f in funds]
    matrix = pd.DataFrame(0.0, index=names, columns=names)
    for f in funds:
        matrix.loc[f.name, f.name] = overlap_pct(weights[f.key], weights[f.key])
    for a, b in combinations(funds, 2):
        value = overlap_pct(weights[a.key], weights[b.key])
        matrix.loc[a.name, b.name] = matrix.loc[b.name, a.name] = value
    return matrix


def look_through(funds: list[Fund], holdings: pd.DataFrame, total_value_inr: float) -> pd.DataFrame:
    """Per-stock exposure as % of total portfolio value, largest first."""
    columns = ["stock_isin", "stock_name", "sector", "weight_pct", "n_funds"]
    if not funds or total_value_inr <= 0:
        return pd.DataFrame(columns=columns)
    share = pd.Series({f.key: f.value_inr / total_value_inr for f in funds})
    rows = holdings[holdings["scheme_name_key"].isin(share.index)].copy()
    rows["contribution"] = rows["weight_pct"] * rows["scheme_name_key"].map(share)
    grouped = rows.groupby("stock_isin").agg(
        stock_name=("stock_name", "first"),
        sector=("sector", "first"),
        weight_pct=("contribution", "sum"),
        n_funds=("scheme_name_key", "nunique"),
    )
    out = grouped.reset_index().sort_values(["weight_pct", "stock_name"], ascending=[False, True])
    return out[columns].reset_index(drop=True)


def sector_exposure(
    stocks: pd.DataFrame, funds: list[Fund], total_value_inr: float
) -> pd.DataFrame:
    """Sector split of the whole portfolio plus non-equity and not-analyzed slices (Σ = 100)."""
    sectors = stocks.groupby("sector", as_index=False)["weight_pct"].sum()
    sectors = sectors.sort_values(["weight_pct", "sector"], ascending=[False, True])
    if total_value_inr <= 0:
        return sectors.reset_index(drop=True)
    analyzed_value = sum(f.value_inr for f in funds)
    non_equity = sum(f.value_inr * (100 - f.equity_pct) for f in funds) / total_value_inr
    not_analyzed = 100 * (total_value_inr - analyzed_value) / total_value_inr
    extra = pd.DataFrame(
        {"sector": [NON_EQUITY_LABEL, NOT_ANALYZED_LABEL], "weight_pct": [non_equity, not_analyzed]}
    )
    extra = extra[extra["weight_pct"].abs() > 1e-9]
    return pd.concat([sectors, extra], ignore_index=True)


def annual_cost(matched: list[MatchedHolding]) -> CostSummary:
    """Yearly ₹ cost from TER, and the extra paid for Regular plans over Direct."""
    rows = []
    for h in matched:
        cost = None if h.ter_pct is None else h.value_inr * h.ter_pct / 100
        extra = 0.0
        if h.plan == Plan.REGULAR and None not in (h.regular_ter_pct, h.direct_ter_pct):
            extra = h.value_inr * (h.regular_ter_pct - h.direct_ter_pct) / 100  # type: ignore[operator]
        rows.append(
            {
                "name": h.display_name,
                "plan": str(h.plan),
                "value_inr": h.value_inr,
                "ter_pct": h.ter_pct,
                "direct_ter_pct": h.direct_ter_pct,
                "annual_cost_inr": cost,
                "regular_extra_inr": extra,
            }
        )
    per_fund = pd.DataFrame(rows)
    known = per_fund[per_fund["annual_cost_inr"].notna()] if rows else per_fund
    total_cost = float(known["annual_cost_inr"].sum()) if rows else 0.0
    known_value = float(known["value_inr"].sum()) if rows else 0.0
    return CostSummary(
        per_fund=per_fund,
        total_annual_cost_inr=total_cost,
        regular_extra_inr=float(per_fund["regular_extra_inr"].sum()) if rows else 0.0,
        weighted_ter_pct=100 * total_cost / known_value if known_value else None,
        unknown_ter_funds=[h.display_name for h in matched if h.ter_pct is None],
    )


def redundancy_flags(
    matrix: pd.DataFrame, threshold_pct: float = DEFAULT_REDUNDANCY_THRESHOLD_PCT
) -> list[RedundancyFlag]:
    """Fund pairs whose overlap is above `threshold_pct`, highest first."""
    names = list(matrix.index)
    flags = [
        RedundancyFlag(a, b, float(matrix.loc[a, b]))
        for a, b in combinations(names, 2)
        if matrix.loc[a, b] > threshold_pct
    ]
    return sorted(flags, key=lambda f: f.overlap_pct, reverse=True)


def analyze(
    matched: list[MatchedHolding],
    holdings: pd.DataFrame,
    threshold_pct: float = DEFAULT_REDUNDANCY_THRESHOLD_PCT,
) -> AnalysisResult:
    """Run every analysis on a matched portfolio."""
    total_value = sum(h.value_inr for h in matched)
    funds = build_funds(matched, holdings)
    matrix = overlap_matrix(funds, holdings)
    stocks = look_through(funds, holdings, total_value)
    return AnalysisResult(
        funds=funds,
        not_analyzed=[h for h in matched if not is_analyzable(h)],
        total_value_inr=total_value,
        analyzed_value_inr=sum(f.value_inr for f in funds),
        overlap=matrix,
        look_through=stocks,
        sectors=sector_exposure(stocks, funds, total_value),
        cost=annual_cost(matched),
        redundancy=redundancy_flags(matrix, threshold_pct),
        threshold_pct=threshold_pct,
    )


_OUT_OF_SCOPE_CATEGORY_WORDS = (
    "debt",
    "liquid",
    "money market",
    "overnight",
    "gilt",
    "income",
    "fund of funds",
    "gold",
    "silver",
)


def not_analyzed_reason(holding: MatchedHolding) -> str:
    """Plain-language reason a holding is left out of overlap and exposure."""
    if holding.matched_by == MatchedBy.NONE:
        return "Not found in the AMFI scheme list"
    category = (holding.category or "").lower()
    if any(word in category for word in _OUT_OF_SCOPE_CATEGORY_WORDS):
        return "Not an equity fund (out of scope)"
    return "Portfolio data for this fund house isn't loaded yet"
