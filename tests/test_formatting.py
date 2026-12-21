import pytest

from fundlens.formatting import format_inr, format_inr_compact, format_pct, group_indian


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0, "0"),
        (999, "999"),
        (1000, "1,000"),
        (100000, "1,00,000"),
        (1100000, "11,00,000"),
        (123456789, "12,34,56,789"),
        (-54321, "-54,321"),
    ],
)
def test_group_indian(value, expected):
    assert group_indian(value) == expected


def test_format_inr_rounds_to_rupee():
    assert format_inr(12909.6) == "₹12,910"
    assert format_inr(-5280) == "-₹5,280"


@pytest.mark.parametrize(
    ("value", "expected"),
    [(12910, "₹12,910"), (99999, "₹99,999"), (1_100_000, "₹11.0 L"), (23_000_000, "₹2.30 Cr")],
)
def test_format_inr_compact(value, expected):
    assert format_inr_compact(value) == expected


def test_format_pct():
    assert format_pct(1.1666) == "1.2%"
    assert format_pct(None) == "—"
