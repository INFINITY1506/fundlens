import pandas as pd
import pytest

from fundlens.reference import attach_ter


@pytest.fixture
def master() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "isin": [
                "INF000A01AA1",
                "INF000A01AB9",
                "INF000B01AA0",
                "INF000C01AA8",
                "INF000D01AA6",
            ],
            "scheme_name_key": ["alpha fund", "alpha fund", "beta etf", "gamma fund", "delta fund"],
            "plan": ["Direct", "Regular", "Unknown", "Regular", "Unknown"],
        }
    )


@pytest.fixture
def ter() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "scheme_name_key": ["alpha fund", "beta etf", "delta fund"],
            "regular_ter_pct": [1.75, None, 2.0],
            "direct_ter_pct": [0.85, 0.05, 1.0],
            "ter_date": ["2026-11-20"] * 3,
        }
    )


def test_plan_specific_ter(master, ter):
    out = attach_ter(master, ter).set_index("isin")
    assert out.loc["INF000A01AA1", "ter_pct"] == pytest.approx(0.85)
    assert out.loc["INF000A01AB9", "ter_pct"] == pytest.approx(1.75)
    # Both rows carry both TERs so the regular-vs-direct gap can be computed
    assert out.loc["INF000A01AB9", "direct_ter_pct"] == pytest.approx(0.85)


def test_unknown_plan_uses_only_published_ter(master, ter):
    out = attach_ter(master, ter).set_index("isin")
    assert out.loc["INF000B01AA0", "ter_pct"] == pytest.approx(0.05)


def test_unknown_plan_with_two_ters_is_unknown_not_guessed(master, ter):
    out = attach_ter(master, ter).set_index("isin")
    assert pd.isna(out.loc["INF000D01AA6", "ter_pct"])


def test_unmatched_scheme_keeps_nan_not_zero(master, ter):
    out = attach_ter(master, ter).set_index("isin")
    assert pd.isna(out.loc["INF000C01AA8", "ter_pct"])
    assert len(out) == len(master)


def test_duplicate_ter_keys_are_rejected(master, ter):
    with pytest.raises(pd.errors.MergeError):
        attach_ter(master, pd.concat([ter, ter]))
