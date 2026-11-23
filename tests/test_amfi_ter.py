import io
from datetime import date

import pandas as pd
import pytest

from fundlens.ingest.amfi_ter import (
    COLUMN_MAP,
    month_param,
    parse_ter_excel,
    previous_month,
    to_dataframe,
)

HEADERS = list(COLUMN_MAP)


def _row(code, name, day, reg, direct, reg_ber=None, direct_ber=None):
    return {
        "NSDL Scheme Code": code,
        "Scheme Name": name,
        "Scheme Type": "Open Ended",
        "Scheme Category": "Equity Scheme - Large Cap Fund",
        "TER Date": pd.Timestamp(day),
        "Regular Plan - Total TER (%)": reg,
        "Direct Plan - Total TER (%)": direct,
        "Regular Plan - Base Expense Ratio (BER) (%)": reg_ber,
        "Direct Plan - Base Expense Ratio (BER) (%)": direct_ber,
        # Extra column present in the real export that we ignore:
        "Regular Plan - Brokerage cost (%)": 0.03,
    }


def _xlsx(rows: list[dict]) -> bytes:
    buffer = io.BytesIO()
    pd.DataFrame(rows).to_excel(buffer, index=False, sheet_name="TER_Revised")
    return buffer.getvalue()


@pytest.fixture
def sample_bytes() -> bytes:
    rows = [
        _row("ALP/O/E/LCF/01/01/0001", "Alpha Bluechip Fund", "2026-11-01", 1.80, 0.90, 1.5, 0.7),
        _row("ALP/O/E/LCF/01/01/0001", "Alpha Bluechip Fund", "2026-11-20", 1.75, 0.85, 1.4, 0.6),
        _row("BET/O/E/ETF/01/01/0002", "Beta Nifty 50 ETF", "2026-11-20", None, 0.05),
        # Same name, second NSDL code with an older date -> dropped
        _row("ALP/O/E/LCF/09/09/0009", "Alpha  Bluechip Fund", "2026-11-05", 2.10, 1.10),
        # Disclaimer footer rows: no date
        {"NSDL Scheme Code": "Disclaimer :"},
        {"NSDL Scheme Code": "1. Base Expense Ratio (BER) as per Regulation 66(7)..."},
    ]
    return _xlsx(rows)


def test_keeps_latest_row_per_scheme_and_drops_footer(sample_bytes):
    frame = to_dataframe(parse_ter_excel(sample_bytes))
    assert list(frame["scheme_name_key"]) == ["alpha bluechip fund", "beta nifty 50 etf"]
    alpha = frame.iloc[0]
    assert alpha["nsdl_scheme_code"] == "ALP/O/E/LCF/01/01/0001"
    assert alpha["ter_date"] == date(2026, 11, 20)
    assert alpha["regular_ter_pct"] == pytest.approx(1.75)
    assert alpha["direct_ter_pct"] == pytest.approx(0.85)
    assert alpha["regular_ber_pct"] == pytest.approx(1.4)


def test_missing_plan_ter_is_none(sample_bytes):
    etf = next(r for r in parse_ter_excel(sample_bytes) if r.scheme_name == "Beta Nifty 50 ETF")
    assert etf.regular_ter_pct is None
    assert etf.direct_ter_pct == pytest.approx(0.05)


def test_renamed_columns_fail_loudly():
    content = _xlsx([{"Scheme Name": "X", "TER Date": pd.Timestamp("2026-11-01")}])
    with pytest.raises(ValueError, match="missing expected columns"):
        parse_ter_excel(content)


def test_month_helpers():
    assert month_param(date(2026, 3, 9)) == "03-2026"
    assert previous_month(date(2026, 11, 23)) == date(2026, 10, 1)
    assert previous_month(date(2027, 1, 15)) == date(2026, 12, 1)
