"""Generic parser for the SEBI-format monthly portfolio sheet that most AMCs publish.

Layout (column order varies by AMC; we locate columns by header keywords):

    <scheme title, often with "(An open ended equity scheme ...)">
    Monthly Portfolio Statement as on October 31, 2026
    Name of the Instrument | ISIN | Industry / Rating | Quantity | Market Value | % to Net Assets
    Equity & Equity related                         <- section label (no ISIN)
    (a) Listed / awaiting listing on Stock Exchanges
    HDFC Bank Limited | INE040A01034 | Banks | ... | 0.0749
    Sub Total | | | | | 0.7525
    Arbitrage                                       <- hedged positions: skipped
    ...
    Debt Instruments / Money Market / TREPS / ...   <- end of equity: ignored
    GRAND TOTAL

Rules (decisions logged in AGENTS.md):
- Only rows inside equity sections (domestic and foreign) are kept.
- Arbitrage/hedged blocks and REIT/InvIT blocks are skipped until the next (Sub)Total row.
- Weights are stored on a 0–100 scale. Sheets that use fractions (sum ≤ 1.5) are scaled ×100.
- The same stock listed twice (e.g. listed + unlisted lots) is summed; zero weights are dropped.
"""

import re
from dataclasses import dataclass, field
from datetime import date, datetime

import pandas as pd

STOCK_ISIN_RE = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")
FRACTION_SUM_LIMIT = 1.5
WEIGHT_DECIMALS = 4
REIT_INVIT_SECURITY_TYPE = "25"
_FOOTNOTE_MARKS = re.compile(r"[*#$^~@]+\s*$")

_EQUITY_LABEL = re.compile(r"equity", re.I)
_SKIP_LABEL = re.compile(r"arbitrage|hedged|\breits?\b|\binvits?\b", re.I)
_TOTAL_LABEL = re.compile(r"^\s*(sub\s*-?\s*total|total)\b", re.I)
_END_LABEL = re.compile(
    r"debt|money market|treps|reverse repo|triparty|government securit|derivative|"
    r"mutual fund|^others?$|cash|net receivable|net current|grand total|bond|ncd|"
    r"certificate of deposit|commercial paper|treasury|t-?bill|margin|fixed deposit|"
    r"gold|silver|units of",
    re.I,
)
_AS_OF_RE = re.compile(
    r"as\s+(?:on|at)\s+([A-Za-z]+\s+\d{1,2}\s*,?\s*\d{4}|\d{1,2}[-/ ][A-Za-z]+[-/ ]\d{2,4})"
)


@dataclass
class RawHolding:
    stock_isin: str
    stock_name: str
    sector: str
    weight_pct: float  # 0–100 scale


@dataclass
class ParsedSheet:
    title: str  # first non-empty text cell (scheme name as the AMC writes it)
    as_of: date | None
    holdings: list[RawHolding] = field(default_factory=list)

    @property
    def equity_weight_pct(self) -> float:
        return sum(h.weight_pct for h in self.holdings)


def is_stock_isin(isin: str) -> bool:
    """True for share ISINs (Indian or foreign); False for MF units, G-secs/T-bills, REIT/InvIT.

    Indian ISINs: 'INF…' = MF units, 'IN0…'/'IN9…' = government securities. For issuer ISINs
    (INE…), characters 8–9 are the security type; '25' marks REIT/InvIT units, which some AMCs
    list inside the equity block without a REIT label.
    """
    if not STOCK_ISIN_RE.match(isin) or isin.startswith(("INF", "IN0", "IN9")):
        return False
    return not (isin.startswith("INE") and isin[7:9] == REIT_INVIT_SECURITY_TYPE)


def clean_scheme_title(title: str) -> str:
    """'Parag Parikh Flexi Cap Fund (An open-ended ...)' -> 'Parag Parikh Flexi Cap Fund'.

    Titles can wrap across lines ('Nifty 500 Momentum \\n50 Index Fund(An open-ended ...'), so
    whitespace is collapsed first, then everything from the first '(' is dropped.
    """
    one_line = " ".join(title.split())
    return re.sub(r"\s*\(.*$", "", one_line).strip()


def parse_as_of(text: str) -> date | None:
    """Find 'as on October 31, 2026' / 'as on 31-Oct-2026' style dates in a title cell."""
    match = _AS_OF_RE.search(text)
    if not match:
        return None
    raw = re.sub(r"\s+", " ", match.group(1).replace(",", ", ")).replace(" ,", ",").strip()
    for fmt in (
        "%B %d, %Y",
        "%b %d, %Y",
        "%d-%b-%Y",
        "%d-%B-%Y",
        "%d %B %Y",
        "%d %b %Y",
        "%d-%b-%y",
    ):
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return None


def _cell_text(value: object) -> str:
    return "" if pd.isna(value) else str(value).strip()  # type: ignore[arg-type]


def _parse_weight(value: object) -> tuple[float, bool] | None:
    """Return (number, is_percent_string) or None. Handles '$0.00%', 'NIL', '*'."""
    if isinstance(value, (int, float)) and not pd.isna(value):
        return float(value), False
    text = _cell_text(value).replace("$", "").replace(",", "")
    if not text:
        return None
    is_percent = text.endswith("%")
    try:
        return float(text.rstrip("%")), is_percent
    except ValueError:
        return None


def _find_header(frame: pd.DataFrame) -> tuple[int, dict[str, int]] | None:
    """Locate the header row and the name/isin/sector/weight column indices."""
    for row_idx in range(min(len(frame), 40)):
        cells = [" ".join(_cell_text(v).lower().split()) for v in frame.iloc[row_idx].tolist()]
        cols: dict[str, int] = {}
        for col_idx, cell in enumerate(cells):
            if not cell:
                continue
            if "isin" in cell and "isin" not in cols:
                cols["isin"] = col_idx
            elif (
                "name of" in cell or "instrument" in cell or "company" in cell
            ) and "name" not in cols:
                cols["name"] = col_idx
            elif (
                "industry" in cell or "sector" in cell or "rating" in cell
            ) and "sector" not in cols:
                cols["sector"] = col_idx
            elif "%" in cell and ("net asset" in cell or "nav" in cell or "aum" in cell):
                cols.setdefault("weight", col_idx)
        if {"isin", "name", "weight"} <= cols.keys():
            return row_idx, cols
    return None


def parse_portfolio_sheet(frame: pd.DataFrame) -> ParsedSheet:
    """Parse one scheme's sheet (read with header=None) into equity holdings."""
    texts = [_cell_text(v) for row in frame.head(6).itertuples(index=False) for v in row]
    texts = [t for t in texts if t]
    title = next((t for t in texts if not re.fullmatch(r"[A-Z0-9]{2,10}", t)), "")
    as_of = next((d for d in (parse_as_of(t) for t in texts) if d), None)
    sheet = ParsedSheet(title=title, as_of=as_of)

    header = _find_header(frame)
    if header is None:
        return sheet
    header_row, cols = header
    sector_col = cols.get("sector")

    in_equity = False
    skipping = False
    numbers: list[tuple[RawHolding, float, bool]] = []
    for row in frame.iloc[header_row + 1 :].itertuples(index=False):
        values = list(row)
        isin = _cell_text(values[cols["isin"]]).upper()
        name = _cell_text(values[cols["name"]])

        if not STOCK_ISIN_RE.match(isin):
            label = name or next((_cell_text(v) for v in values if _cell_text(v)), "")
            if not label:
                continue
            if re.search(r"grand total", label, re.I):
                break
            if _TOTAL_LABEL.match(label):
                skipping = False
            elif _SKIP_LABEL.search(label):
                skipping = True
            elif _EQUITY_LABEL.search(label) and not re.search(r"debt", label, re.I):
                in_equity, skipping = True, False
            elif _END_LABEL.search(label):
                in_equity = False
            continue

        if not in_equity or skipping or not is_stock_isin(isin):
            continue  # not equity, hedged, MF units / G-secs / T-bills, or REIT/InvIT units
        weight = _parse_weight(values[cols["weight"]])
        if weight is None:
            continue
        sector = _cell_text(values[sector_col]) if sector_col is not None else ""
        clean_name = _FOOTNOTE_MARKS.sub("", name).strip()
        numbers.append((RawHolding(isin, clean_name, sector, 0.0), weight[0], weight[1]))

    numeric_sum = sum(abs(n) for _, n, is_pct in numbers if not is_pct)
    fraction_scale = numeric_sum <= FRACTION_SUM_LIMIT
    merged: dict[str, RawHolding] = {}
    for holding, number, is_pct in numbers:
        holding.weight_pct = number if is_pct or not fraction_scale else number * 100
        if holding.stock_isin in merged:
            merged[holding.stock_isin].weight_pct += holding.weight_pct
        else:
            merged[holding.stock_isin] = holding
    for holding in merged.values():
        holding.weight_pct = round(holding.weight_pct, WEIGHT_DECIMALS)
    sheet.holdings = [h for h in merged.values() if h.weight_pct > 0]
    return sheet
