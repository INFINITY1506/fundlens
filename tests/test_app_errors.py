"""UI error handling and edge cases, driven through the real upload form (fake data only)."""

import io
from pathlib import Path

import pytest
from pypdf import PdfWriter
from streamlit.testing.v1 import AppTest

from fundlens.cas import Portfolio, PortfolioHolding
from fundlens.models import Plan

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
TIMEOUT_S = 60
FAKE_PASSWORD = "ABCDE1234F"


def _encrypted_pdf(password: str) -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.encrypt(password)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def _submit(content: bytes | None, password: str) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=TIMEOUT_S).run()
    if content is not None:
        at.file_uploader[0].set_value(("statement.pdf", content, "application/pdf"))
    at.text_input[0].set_value(password)
    next(b for b in at.button if b.label == "Analyze").click().run()
    assert not at.exception
    return at


def _rendered_text(at: AppTest) -> str:
    parts = (
        [e.value for e in at.markdown] + [e.value for e in at.caption] + [e.value for e in at.error]
    )
    parts += (
        [e.value for e in at.info] + [e.value for e in at.warning] + [e.value for e in at.success]
    )
    parts += [df.value.to_string() for df in at.dataframe]
    return "\n".join(str(p) for p in parts)


def test_wrong_password_shows_friendly_error_and_no_results():
    at = _submit(_encrypted_pdf(FAKE_PASSWORD), "WRONGPASS1")
    assert any("Wrong password" in e.value for e in at.error)
    assert len(at.metric) == 0
    assert "WRONGPASS1" not in _rendered_text(at)


def test_non_pdf_upload_is_rejected():
    at = _submit(b"PK\x03\x04 this is a zip, not a pdf", "anything")
    assert any("could not be read" in e.value for e in at.error)
    assert len(at.metric) == 0


def test_pdf_that_is_not_a_cas_is_rejected():
    at = _submit(_encrypted_pdf(FAKE_PASSWORD), FAKE_PASSWORD)
    assert any("could not be read" in e.value for e in at.error)


def test_missing_file_or_password_asks_for_it():
    assert any("Choose your CAS PDF" in e.value for e in _submit(None, FAKE_PASSWORD).error)
    assert any("Enter the PDF password" in e.value for e in _submit(b"%PDF-1.7", "").error)


def _holding(
    name: str, isin: str | None, value: float, plan: Plan = Plan.REGULAR
) -> PortfolioHolding:
    return PortfolioHolding(
        isin=isin, scheme_name=name, amc="", units=value / 10, value_inr=value, plan=plan
    )


@pytest.fixture
def fake_parse(monkeypatch):
    """Make parse_cas return a chosen Portfolio (no real CAS is available to tests)."""

    def install(portfolio: Portfolio) -> None:
        monkeypatch.setattr("app.page.parse_cas", lambda pdf_bytes, password: portfolio)

    return install


def test_successful_upload_shows_results_and_releases_file_and_password(fake_parse):
    fake_parse(
        Portfolio(
            holdings=[
                _holding(
                    "Parag Parikh Flexi Cap Fund - Direct Plan - Growth",
                    "INF879O01027",
                    200_000,
                    Plan.DIRECT,
                ),
                _holding("Nippon India Large Cap Fund - Growth Plan", "INF204K01562", 100_000),
            ],
            source="CAMS",
        )
    )
    at = _submit(b"%PDF-1.7 pretend statement", FAKE_PASSWORD)
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Portfolio value"] == "₹3.0 L"
    assert metrics["Funds analyzed"] == "2 of 2"
    assert "CAMS statement" in _rendered_text(at)
    # Widget keys rotated: the new uploader and password field are empty
    assert at.file_uploader[0].value is None
    assert at.text_input[0].value == ""
    assert FAKE_PASSWORD not in _rendered_text(at)


def test_portfolio_where_nothing_can_be_analyzed_still_renders(fake_parse):
    fake_parse(
        Portfolio(
            holdings=[
                _holding("Some Unknown Fund - Growth", None, 50_000),
                _holding("HDFC Flexi Cap Fund - Regular Plan - Growth", "INF179K01608", 50_000),
            ],
            source="KFINTECH",
        )
    )
    at = _submit(b"%PDF-1.7 pretend statement", FAKE_PASSWORD)
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Funds analyzed"] == "0 of 2"
    text = _rendered_text(at)
    assert "At least two analyzed funds are needed" in text
    assert "Not found in the AMFI scheme list" in text
    assert "Portfolio data for this fund house isn't loaded yet" in text
    assert "TER unknown" in text  # the unmatched fund's cost is unknown, not ₹0


def test_single_fund_portfolio_has_no_heatmap_but_shows_exposure(fake_parse):
    fake_parse(
        Portfolio(
            holdings=[_holding("Nippon India Small Cap Fund", "INF204K01HY3", 75_000)],
            source="CAMS",
        )
    )
    at = _submit(b"%PDF-1.7 pretend statement", FAKE_PASSWORD)
    text = _rendered_text(at)
    assert "At least two analyzed funds are needed" in text
    assert {m.label: m.value for m in at.metric}["Overlapping pairs"] == "0"
