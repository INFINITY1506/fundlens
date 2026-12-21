"""Match CAS holdings to the AMFI scheme master (ISIN first, guarded name fallback).

Name fallback, only when the CAS gives no usable ISIN or an ISIN AMFI doesn't list:
1. candidates = schemes of the AMC whose name best matches the CAS AMC label (all AMCs if none)
2. plan/option words are stripped from both names ("- Direct Plan - Growth Option")
3. exact key, then spaces-removed key, then rapidfuzz token_sort_ratio ≥ 90 **and** the two
   names differ only by near-spellings (so "Nifty 50" never matches "Nifty Next 50") **and** the
   best key beats the runner-up by ≥ 2 points.
Name matches are flagged `matched_by="name"` with their score so the UI can show them.
"""

import re
from dataclasses import dataclass
from enum import StrEnum

import pandas as pd
from pydantic import BaseModel
from rapidfuzz import fuzz, process

from fundlens.cas import Portfolio, PortfolioHolding
from fundlens.ingest.amfi_nav import parse_option_kind
from fundlens.models import OptionKind, Plan
from fundlens.text import name_key

NAME_SCORE_CUTOFF = 90.0
NAME_SCORE_MARGIN = 2.0
AMC_SCORE_CUTOFF = 85.0
TOKEN_TYPO_RATIO = 80.0

_PLAN_OPTION_WORDS = re.compile(
    r"\b(direct|regular|plan|growth|option|idcw|dividend|payout|reinvestment|reinvest|"
    r"income distribution cum capital withdrawal|non demat|demat)\b"
)
_FORMERLY = re.compile(r"\((formerly|erstwhile)[^)]*\)", re.I)


class MatchedBy(StrEnum):
    ISIN = "isin"
    NAME = "name"
    NONE = "none"


class MatchedHolding(BaseModel):
    """A CAS holding enriched with scheme master, TER and holdings-coverage information."""

    cas_isin: str | None
    cas_scheme_name: str
    units: float
    value_inr: float
    matched_by: MatchedBy
    match_score: float | None = None  # rapidfuzz score for name matches
    isin: str | None = None  # scheme master ISIN used
    scheme_name: str | None = None  # AMFI name
    scheme_name_key: str | None = None
    amc: str | None = None
    category: str | None = None
    plan: Plan = Plan.UNKNOWN
    ter_pct: float | None = None  # TER of this holding's plan
    regular_ter_pct: float | None = None
    direct_ter_pct: float | None = None
    has_holdings: bool = False  # portfolio disclosure available -> can be analyzed

    @property
    def display_name(self) -> str:
        return self.scheme_name or self.cas_scheme_name


@dataclass(frozen=True)
class ReferenceData:
    """Everything matching and analytics need. Build once (the UI caches it)."""

    schemes: pd.DataFrame  # scheme master with TER attached (reference.attach_ter)
    holdings: pd.DataFrame  # holdings.parquet

    @property
    def analyzed_keys(self) -> frozenset[str]:
        return frozenset(self.holdings["scheme_name_key"].unique())


def strip_plan_words(key: str) -> str:
    """'alpha bluechip fund direct plan growth option' -> 'alpha bluechip fund'."""
    return " ".join(_PLAN_OPTION_WORDS.sub(" ", key).split())


def _cas_name_key(name: str) -> str:
    return strip_plan_words(name_key(_FORMERLY.sub(" ", name)))


def _tokens_align(a: str, b: str) -> bool:
    """True if a and b differ only by misspelt tokens, never by added or removed words."""
    tokens_a, tokens_b = set(a.split()), set(b.split())
    only_a, only_b = tokens_a - tokens_b, tokens_b - tokens_a
    if len(only_a) != len(only_b):
        return False
    return all(any(fuzz.ratio(x, y) >= TOKEN_TYPO_RATIO for y in only_b) for x in only_a)


def _candidate_schemes(schemes: pd.DataFrame, cas_amc: str) -> pd.DataFrame:
    amcs = list(schemes["amc"].unique())
    if cas_amc:
        best = process.extractOne(
            name_key(cas_amc), [name_key(a) for a in amcs], scorer=fuzz.token_set_ratio
        )
        if best and best[1] >= AMC_SCORE_CUTOFF:
            return schemes[schemes["amc"] == amcs[best[2]]]
    return schemes


def _best_key(query: str, keys: list[str]) -> tuple[str, float] | None:
    """Exact, then compact, then guarded fuzzy match of `query` among cleaned `keys`."""
    if query in keys:
        return query, 100.0
    compact = query.replace(" ", "")
    compact_hits = {k for k in keys if k.replace(" ", "") == compact}
    if len(compact_hits) == 1:
        return compact_hits.pop(), 100.0
    ranked = process.extract(query, keys, scorer=fuzz.token_sort_ratio, limit=5)
    if not ranked or ranked[0][1] < NAME_SCORE_CUTOFF:
        return None
    best_key, best_score = ranked[0][0], ranked[0][1]
    runner_up = next((score for key, score, _ in ranked[1:] if key != best_key), 0.0)
    if best_score - runner_up < NAME_SCORE_MARGIN or not _tokens_align(query, best_key):
        return None
    return best_key, float(best_score)


def _pick_row(rows: pd.DataFrame, plan: Plan, option: OptionKind) -> pd.Series:
    """Among one scheme's ISIN rows, prefer the CAS holding's plan and option."""
    rank = (
        (rows["plan"] != plan).astype(int) * 4
        + (rows["option_kind"] != option).astype(int) * 2
        + (rows["isin_kind"] != "payout_or_growth").astype(int)
    )
    return rows.loc[rank.sort_values(kind="stable").index[0]]


def _optional(value: object) -> float | None:
    return None if pd.isna(value) else float(value)  # type: ignore[arg-type]


def _enrich(
    holding: PortfolioHolding,
    row: pd.Series,
    matched_by: MatchedBy,
    score: float | None,
    analyzed: frozenset[str],
) -> MatchedHolding:
    plan = Plan(row["plan"])
    if plan == Plan.UNKNOWN:
        plan = holding.plan
    return MatchedHolding(
        cas_isin=holding.isin,
        cas_scheme_name=holding.scheme_name,
        units=holding.units,
        value_inr=holding.value_inr,
        matched_by=matched_by,
        match_score=score,
        isin=row["isin"],
        scheme_name=row["scheme_name"],
        scheme_name_key=row["scheme_name_key"],
        amc=row["amc"],
        category=row["category"],
        plan=plan,
        ter_pct=_optional(row["ter_pct"]),
        regular_ter_pct=_optional(row["regular_ter_pct"]),
        direct_ter_pct=_optional(row["direct_ter_pct"]),
        has_holdings=row["scheme_name_key"] in analyzed,
    )


def match_holding(holding: PortfolioHolding, reference: ReferenceData) -> MatchedHolding:
    schemes = reference.schemes
    analyzed = reference.analyzed_keys
    if holding.isin:
        hit = schemes[schemes["isin"] == holding.isin]
        if not hit.empty:
            return _enrich(holding, hit.iloc[0], MatchedBy.ISIN, None, analyzed)

    candidates = _candidate_schemes(schemes, holding.amc)
    cleaned = candidates["scheme_name_key"].map(strip_plan_words)
    best = _best_key(_cas_name_key(holding.scheme_name), sorted(set(cleaned)))
    if best is None:
        return _unmatched(holding)
    key, score = best
    rows = candidates[cleaned == key]
    if rows["scheme_name_key"].nunique() > 1:
        return _unmatched(holding)  # stripping plan words merged two schemes: ambiguous
    option = parse_option_kind("", holding.scheme_name)
    # Since 2013 every scheme has only Direct and Regular plans, and statements always say
    # "Direct" for direct plans, so a name without "Direct" is a Regular-plan holding.
    plan = Plan.DIRECT if holding.plan == Plan.DIRECT else Plan.REGULAR
    return _enrich(holding, _pick_row(rows, plan, option), MatchedBy.NAME, score, analyzed)


def _unmatched(holding: PortfolioHolding) -> MatchedHolding:
    return MatchedHolding(
        cas_isin=holding.isin,
        cas_scheme_name=holding.scheme_name,
        units=holding.units,
        value_inr=holding.value_inr,
        matched_by=MatchedBy.NONE,
        plan=holding.plan,
    )


def match_portfolio(portfolio: Portfolio, reference: ReferenceData) -> list[MatchedHolding]:
    return [match_holding(h, reference) for h in portfolio.holdings]
