"""Parsed AMC sheets -> HoldingRecord rows matched to the AMFI scheme master, plus a report.

Matching (never guesses):
1. name_key(clean title), after applying the adapter's alias map
2. same key with spaces removed ("dsp mid cap fund" == "dsp midcap fund")
Only open-ended schemes of the same AMC are candidates. Unmatched sheets are reported, not stored.
"""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from pathlib import Path

import pandas as pd

from fundlens.holdings.sebi import ParsedSheet, clean_scheme_title, parse_portfolio_sheet
from fundlens.holdings.sources import AmcSource, iter_sheets
from fundlens.models import HoldingRecord
from fundlens.text import name_key

MAX_EQUITY_WEIGHT_PCT = 105.0  # above this the sheet was mis-parsed
EXCLUDED_CATEGORY_WORDS = ("arbitrage",)  # equity is fully hedged; exposure would mislead


class SheetStatus(StrEnum):
    OK = "ok"
    NO_EQUITY = "no_equity"  # debt/FoF/index sheet or no holdings table
    UNMATCHED = "unmatched"  # title not found in scheme master
    EXCLUDED_CATEGORY = "excluded_category"
    WEIGHT_OUT_OF_RANGE = "weight_out_of_range"
    DUPLICATE = "duplicate"  # same scheme already taken from another sheet with more holdings


@dataclass(frozen=True)
class SchemeMatch:
    scheme_name_key: str
    scheme_name: str
    scheme_isin: str
    category: str


@dataclass
class SheetReport:
    amc: str
    source_file: str
    sheet: str
    title: str
    status: SheetStatus
    scheme_name: str = ""
    scheme_isin: str = ""
    n_holdings: int = 0
    equity_weight_pct: float = 0.0
    as_of: date | None = None


def _compact(key: str) -> str:
    return key.replace(" ", "")


def build_scheme_index(master: pd.DataFrame, amc: str) -> dict[str, SchemeMatch]:
    """Map name keys of an AMC's open-ended schemes to a canonical (Direct-Growth) ISIN.

    Besides the exact key, each scheme is indexed under looser variants (spaces removed; AMFI
    parenthetical such as "(Existing Number of Segregated Portfolios - 2)" removed), but a
    variant is only used if exactly one scheme of the AMC produces it.
    """
    subset = master[(master["amc"] == amc) & (master["scheme_type"] == "Open Ended Schemes")].copy()
    subset["_rank"] = (
        (subset["plan"] != "Direct").astype(int) * 4
        + (subset["option_kind"] != "Growth").astype(int) * 2
        + (subset["isin_kind"] != "payout_or_growth").astype(int)
    )
    canonical = subset.sort_values(["_rank", "isin"]).drop_duplicates("scheme_name_key")

    index: dict[str, SchemeMatch] = {}
    variant_owners: dict[str, set[str]] = {}
    matches: list[tuple[SchemeMatch, set[str]]] = []
    for row in canonical.itertuples(index=False):
        match = SchemeMatch(row.scheme_name_key, row.scheme_name, row.isin, row.category)
        index[row.scheme_name_key] = match
        stripped = name_key(clean_scheme_title(row.scheme_name))
        variants = {_compact(row.scheme_name_key), stripped, _compact(stripped)}
        variants.discard(row.scheme_name_key)
        matches.append((match, variants))
        for variant in variants:
            variant_owners.setdefault(variant, set()).add(row.scheme_name_key)
    for match, variants in matches:
        for variant in variants:
            if len(variant_owners[variant]) == 1:
                index.setdefault(variant, match)
    return index


def match_title(
    title: str, index: dict[str, SchemeMatch], aliases: dict[str, str]
) -> SchemeMatch | None:
    key = name_key(clean_scheme_title(title))
    key = aliases.get(key, key)
    return index.get(key) or index.get(_compact(key))


def _report_for(
    sheet: ParsedSheet,
    source: AmcSource,
    path: Path,
    sheet_name: str,
    index: dict[str, SchemeMatch],
) -> tuple[SheetReport, SchemeMatch | None]:
    report = SheetReport(
        amc=source.amc,
        source_file=path.name,
        sheet=sheet_name,
        title=clean_scheme_title(sheet.title) if sheet.title else "",
        status=SheetStatus.OK,
        n_holdings=len(sheet.holdings),
        equity_weight_pct=round(sheet.equity_weight_pct, 2),
        as_of=sheet.as_of,
    )
    if not sheet.holdings:
        report.status = SheetStatus.NO_EQUITY
        return report, None
    match = match_title(sheet.title, index, source.aliases)
    if match is None:
        report.status = SheetStatus.UNMATCHED
        return report, None
    report.scheme_name, report.scheme_isin = match.scheme_name, match.scheme_isin
    if any(word in match.category.lower() for word in EXCLUDED_CATEGORY_WORDS):
        report.status = SheetStatus.EXCLUDED_CATEGORY
    elif sheet.equity_weight_pct > MAX_EQUITY_WEIGHT_PCT:
        report.status = SheetStatus.WEIGHT_OUT_OF_RANGE
    return report, match


def normalize_amc(
    source: AmcSource,
    files: list[Path],
    master: pd.DataFrame,
    fallback_as_of: date,
) -> tuple[list[HoldingRecord], list[SheetReport]]:
    """Parse every sheet of every file for one AMC into holdings + a per-sheet report."""
    index = build_scheme_index(master, source.amc)
    reports: list[SheetReport] = []
    best: dict[str, tuple[ParsedSheet, SchemeMatch, SheetReport]] = {}

    for path in files:
        for sheet_name, frame in iter_sheets(path):
            sheet = parse_portfolio_sheet(frame)
            report, match = _report_for(sheet, source, path, sheet_name, index)
            reports.append(report)
            if report.status != SheetStatus.OK or match is None:
                continue
            previous = best.get(match.scheme_name_key)
            if previous and len(previous[0].holdings) >= len(sheet.holdings):
                report.status = SheetStatus.DUPLICATE
                continue
            if previous:
                previous[2].status = SheetStatus.DUPLICATE
            best[match.scheme_name_key] = (sheet, match, report)

    records = [
        HoldingRecord(
            scheme_isin=match.scheme_isin,
            scheme_name_key=match.scheme_name_key,
            scheme_name=match.scheme_name,
            amc=source.amc,
            stock_isin=h.stock_isin,
            stock_name=h.stock_name,
            sector=h.sector,
            weight_pct=h.weight_pct,
            as_of=sheet.as_of or fallback_as_of,
        )
        for sheet, match, _ in best.values()
        for h in sheet.holdings
    ]
    return records, reports


def _most_common(values: pd.Series) -> str:
    """Most frequent non-empty value; ties broken alphabetically for determinism."""
    counts = values[values != ""].value_counts()
    if counts.empty:
        return ""
    top = counts[counts == counts.max()].index
    return str(sorted(top)[0])


def harmonize_labels(frame: pd.DataFrame) -> pd.DataFrame:
    """Give each stock ISIN one name and one sector across all AMCs.

    AMCs spell the same AMFI industry differently ('& other' vs '& Other') and label foreign
    stocks with their own taxonomies. Sector spellings are first unified case-insensitively,
    then each ISIN takes its most common sector and name.
    """
    out = frame.copy()
    sector_key = out["sector"].str.lower().str.split().str.join(" ")
    spelling = out.groupby(sector_key)["sector"].agg(_most_common)
    out["sector"] = sector_key.map(spelling).fillna("")
    out["sector"] = out.groupby("stock_isin")["sector"].transform(_most_common)
    out["stock_name"] = out.groupby("stock_isin")["stock_name"].transform(_most_common)
    out.loc[out["sector"] == "", "sector"] = "Unclassified"
    return out


def records_to_frame(records: list[HoldingRecord]) -> pd.DataFrame:
    columns = list(HoldingRecord.model_fields)
    frame = pd.DataFrame([r.model_dump(mode="json") for r in records], columns=columns)
    frame["as_of"] = pd.to_datetime(frame["as_of"]).dt.date
    frame = harmonize_labels(frame)
    return frame.sort_values(
        ["scheme_name_key", "weight_pct"], ascending=[True, False]
    ).reset_index(drop=True)


def reports_to_frame(reports: list[SheetReport]) -> pd.DataFrame:
    frame = pd.DataFrame([vars(r) for r in reports])
    if not frame.empty:
        frame["status"] = frame["status"].astype(str)
    return frame
