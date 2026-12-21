"""CAS parsing tests. All data is fake; PDFs are generated in memory and never written."""

import io
from datetime import date

import pytest
from casparser.types import CASData, NSDLCASData
from pypdf import PdfWriter

from fundlens.cas import (
    EmptyPortfolioError,
    UnsupportedCasError,
    WrongPasswordError,
    parse_cas,
    portfolio_from_casdata,
)
from fundlens.models import Plan

FAKE_PAN = "ABCDE1234F"
FAKE_EMAIL = "investor@example.com"
FAKE_PHONE = "+919999999999"
FAKE_FOLIO = "12345678/90"


def _scheme(name: str, isin: str | None, units: str, value: str) -> dict:
    return {
        "scheme": name,
        "rta_code": "X1",
        "rta": "CAMS",
        "isin": isin,
        "amfi": "900001",
        "open": "0",
        "close": units,
        "close_calculated": units,
        "valuation": {"date": "2026-10-31", "nav": "10", "value": value},
        "transactions": [],
    }


def _cas(folios: list[dict], warnings: list[str] | None = None) -> CASData:
    return CASData.model_validate(
        {
            "statement_period": {"from": "01-Jan-2020", "to": "31-Oct-2026"},
            "folios": folios,
            "investor_info": {
                "name": "Fake Investor",
                "email": FAKE_EMAIL,
                "address": "1 Fake Street",
                "mobile": FAKE_PHONE,
            },
            "cas_type": "DETAILED",
            "file_type": "CAMS",
            "parse_warnings": warnings or [],
        }
    )


def _folio(amc: str, schemes: list[dict], folio: str = FAKE_FOLIO) -> dict:
    return {"folio": folio, "amc": amc, "PAN": FAKE_PAN, "schemes": schemes}


@pytest.fixture
def cas() -> CASData:
    return _cas(
        [
            _folio(
                "Alpha Mutual Fund",
                [
                    _scheme(
                        "Alpha Bluechip Fund - Direct Plan - Growth",
                        "INF000A01AA1",
                        "100",
                        "1,000.50",
                    ),
                    _scheme(
                        "Alpha Midcap Fund - Regular Plan - Growth", "INF000A02AA9", "50", "500"
                    ),
                    _scheme("Alpha Old Fund - Growth", "INF000A03AA7", "0", "0"),  # redeemed
                ],
            ),
            # Same ISIN in a second folio -> summed, folio dropped
            _folio(
                "Alpha Mutual Fund",
                [
                    _scheme(
                        "Alpha Bluechip Fund - Direct Plan - Growth", "INF000A01AA1", "10", "100.25"
                    )
                ],
                folio="99999999",
            ),
            _folio("Beta Mutual Fund", [_scheme("Beta Value Fund - Regular", None, "5", "50")]),
        ],
        warnings=[f"Alpha Bluechip Fund folio {FAKE_FOLIO}: closing unit balance mismatch"],
    )


def test_holdings_summed_per_isin_and_sorted_by_value(cas):
    portfolio = portfolio_from_casdata(cas)
    assert [h.isin for h in portfolio.holdings] == ["INF000A01AA1", "INF000A02AA9", None]
    alpha = portfolio.holdings[0]
    assert alpha.units == pytest.approx(110)
    assert alpha.value_inr == pytest.approx(1100.75)
    assert alpha.plan == Plan.DIRECT
    assert portfolio.holdings[1].plan == Plan.REGULAR
    assert portfolio.total_value_inr == pytest.approx(1650.75)


def test_metadata(cas):
    portfolio = portfolio_from_casdata(cas)
    assert portfolio.source == "CAMS"
    assert portfolio.as_of == date(2026, 10, 31)
    assert portfolio.parser_warning_count == 1


def test_portfolio_contains_no_personal_data(cas):
    dumped = portfolio_from_casdata(cas).model_dump_json()
    for secret in (
        FAKE_PAN,
        FAKE_EMAIL,
        FAKE_PHONE,
        FAKE_FOLIO,
        "99999999",
        "Fake Investor",
        "Fake Street",
    ):
        assert secret not in dumped
    assert "folio" not in dumped.lower()


def test_empty_portfolio_raises():
    with pytest.raises(EmptyPortfolioError):
        portfolio_from_casdata(
            _cas([_folio("Alpha Mutual Fund", [_scheme("X", "INF000A01AA1", "0", "0")])])
        )


def test_nsdl_demat_mutual_funds_are_read():
    data = NSDLCASData.model_validate(
        {
            "accounts": [
                {
                    "name": "Fake Investor",
                    "type": "NSDL",
                    "folios": 1,
                    "balance": "300",
                    "owners": [],
                    "equities": [],
                    "mutual_funds": [
                        {
                            "name": "Alpha Bluechip Fund",
                            "isin": "INF000A01AA1",
                            "balance": "3",
                            "nav": "100",
                            "value": "300",
                        }
                    ],
                }
            ],
            "statement_period": {"from": "01-Oct-2026", "to": "31-Oct-2026"},
            "investor_info": {
                "name": "Fake",
                "email": FAKE_EMAIL,
                "address": "x",
                "mobile": FAKE_PHONE,
            },
            "file_type": "NSDL",
        }
    )
    portfolio = portfolio_from_casdata(data)
    assert portfolio.source == "NSDL"
    assert [(h.isin, h.value_inr) for h in portfolio.holdings] == [("INF000A01AA1", 300.0)]


def _encrypted_pdf(password: str) -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.encrypt(password)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def test_wrong_password_raises_and_message_never_echoes_password():
    with pytest.raises(WrongPasswordError) as excinfo:
        parse_cas(_encrypted_pdf(FAKE_PAN), "WRONGPASS1")
    assert "WRONGPASS1" not in str(excinfo.value)
    assert excinfo.value.__cause__ is None and excinfo.value.__suppress_context__


def test_right_password_but_not_a_cas_is_unsupported():
    with pytest.raises(UnsupportedCasError):
        parse_cas(_encrypted_pdf(FAKE_PAN), FAKE_PAN)


@pytest.mark.parametrize("content", [b"PK\x03\x04 not a pdf", b"", b"%PDF-1.7 truncated garbage"])
def test_non_pdf_or_corrupt_bytes_are_unsupported(content):
    with pytest.raises(UnsupportedCasError):
        parse_cas(content, "anything")


def test_oversized_file_rejected_before_parsing():
    with pytest.raises(UnsupportedCasError, match="20 MB"):
        parse_cas(b"%PDF" + b"0" * 20_000_001, "x")
