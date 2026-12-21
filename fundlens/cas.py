"""Parse a CAMS/KFintech (or NSDL/CDSL) CAS PDF **in memory** into an anonymous Portfolio.

Privacy rules (non-negotiable, see AGENTS.md):
- The PDF is only ever held as bytes and wrapped in io.BytesIO; nothing is written to disk.
  casparser threads one pypdfium2 document opened from that buffer through every parser.
- The returned Portfolio has no investor name, PAN, email, phone, address or folio number.
  Holdings of the same ISIN across folios are summed, so folios disappear entirely.
- Errors are re-raised as our own exceptions with fixed messages and `from None`, so no text
  from the statement can surface in a traceback. casparser's parse_warnings can quote raw
  statement lines, so only their count is kept.
- Nothing here logs.
"""

import io
from datetime import date, datetime
from decimal import Decimal

from casparser import read_cas_pdf
from casparser.exceptions import IncorrectPasswordError, ParserException
from casparser.types import CASData, NSDLCASData
from pydantic import BaseModel, Field

from fundlens.ingest.amfi_nav import parse_plan
from fundlens.models import ISIN_PATTERN, Plan

PDF_MAGIC = b"%PDF"
MAX_PDF_BYTES = 20_000_000  # CAS PDFs are typically < 2 MB


class CasError(Exception):
    """Base class for CAS problems. str(error) is safe to show to the user."""


class WrongPasswordError(CasError):
    def __init__(self) -> None:
        super().__init__(
            "Wrong password. CAMS/KFintech CAS PDFs use the password you chose when requesting "
            "the statement (often your PAN in capitals)."
        )


class UnsupportedCasError(CasError):
    def __init__(self, reason: str = "") -> None:
        detail = f" ({reason})" if reason else ""
        super().__init__(
            "This file could not be read as a CAMS, KFintech, NSDL or CDSL Consolidated Account "
            f"Statement{detail}. Try a CAMS/KFintech 'Detailed' or 'Summary' CAS."
        )


class EmptyPortfolioError(CasError):
    def __init__(self) -> None:
        super().__init__("The statement was read, but it has no mutual fund holdings with value.")


class PortfolioHolding(BaseModel):
    """One mutual fund position, aggregated across folios. Contains no personal data."""

    isin: str | None = Field(default=None, pattern=ISIN_PATTERN)
    scheme_name: str  # as printed on the statement
    amc: str = ""  # as printed on the statement ("" for demat holdings)
    units: float
    value_inr: float = Field(ge=0)
    plan: Plan  # inferred from the scheme name; matching may refine it


class Portfolio(BaseModel):
    holdings: list[PortfolioHolding]
    source: str  # "CAMS", "KFINTECH", "NSDL", "CDSL" or "SAMPLE"
    as_of: date | None = None  # statement end date
    parser_warning_count: int = 0  # casparser data-quality warnings (text deliberately dropped)

    @property
    def total_value_inr(self) -> float:
        return sum(h.value_inr for h in self.holdings)


def parse_cas(pdf_bytes: bytes, password: str) -> Portfolio:
    """Parse CAS PDF bytes with `password`. Raises a CasError subclass on any failure."""
    if len(pdf_bytes) > MAX_PDF_BYTES:
        raise UnsupportedCasError("file is larger than 20 MB")
    if not pdf_bytes.startswith(PDF_MAGIC):
        raise UnsupportedCasError("not a PDF file")
    try:
        data = read_cas_pdf(io.BytesIO(pdf_bytes), password, output="dict")
    except IncorrectPasswordError:
        raise WrongPasswordError() from None
    except ParserException:
        raise UnsupportedCasError() from None
    except Exception:  # pdfium / unexpected layout errors: never leak their text
        raise UnsupportedCasError("unexpected file layout") from None
    return portfolio_from_casdata(data)


def _to_float(value: Decimal | float | int | None) -> float:
    return float(value) if value is not None else 0.0


def _statement_end(text: str | None) -> date | None:
    for fmt in ("%d-%b-%Y", "%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime((text or "").strip(), fmt).date()
        except ValueError:
            continue
    return None


def _valid_isin(isin: str | None) -> str | None:
    cleaned = (isin or "").strip().upper()
    return cleaned if len(cleaned) == 12 and cleaned.startswith("IN") else None


def portfolio_from_casdata(data: CASData | NSDLCASData) -> Portfolio:
    """Reduce casparser output to anonymous holdings, summed per ISIN (or per name if no ISIN)."""
    rows: list[tuple[str | None, str, str, float, float]] = []
    if isinstance(data, CASData):
        source = str(data.file_type)
        for folio in data.folios:
            for scheme in folio.schemes:
                rows.append(
                    (
                        _valid_isin(scheme.isin),
                        scheme.scheme.strip(),
                        folio.amc.strip(),
                        _to_float(scheme.close),
                        _to_float(scheme.valuation.value),
                    )
                )
    else:
        source = str(data.file_type)
        for account in data.accounts:
            for fund in account.mutual_funds:
                rows.append(
                    (
                        _valid_isin(fund.isin),
                        (fund.name or fund.isin).strip(),
                        "",
                        _to_float(fund.balance),
                        _to_float(fund.value),
                    )
                )

    merged: dict[str, PortfolioHolding] = {}
    for isin, name, amc, units, value in rows:
        if value <= 0 or units <= 0:
            continue  # fully redeemed schemes still appear on detailed statements
        key = isin or f"name:{name.lower()}"
        if key in merged:
            merged[key].units += units
            merged[key].value_inr += value
        else:
            merged[key] = PortfolioHolding(
                isin=isin,
                scheme_name=name,
                amc=amc,
                units=units,
                value_inr=value,
                plan=parse_plan("", name),
            )

    if not merged:
        raise EmptyPortfolioError()
    holdings = sorted(merged.values(), key=lambda h: h.value_inr, reverse=True)
    return Portfolio(
        holdings=holdings,
        source=source.upper(),
        as_of=_statement_end(data.statement_period.to),
        parser_warning_count=len(data.parse_warnings),
    )
