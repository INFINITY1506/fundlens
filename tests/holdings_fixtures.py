"""Builders for synthetic SEBI-format portfolio sheets (fake ISINs, fake companies)."""

import pandas as pd

# Fake stock ISINs: INE + 4-char issuer + security type (01 = equity, 25 = REIT/InvIT) + 3 chars
ALPHA = "INE000A01011"
BETA = "INE000B01019"
GAMMA = "INE000C01017"
REIT = "INE000R25019"
FOREIGN = "US0000000001"
BOND = "INE000A07016"


def sheet(rows: list[list[object]], title: str = "Alpha Bluechip Fund (An open ended scheme)"):
    """A sheet as pandas reads it with header=None: title rows, header row, then `rows`.

    Columns: code | name | isin | industry | qty | value | weight
    """
    header = ["", "Name of the Instrument", "ISIN", "Industry / Rating", "Quantity",
              "Market Value", "% to Net\n Assets"]  # fmt: skip
    body = [
        ["", title, "", "", "", "", ""],
        ["", "Monthly Portfolio Statement as on October 31, 2026", "", "", "", "", ""],
        header,
        *rows,
    ]
    return pd.DataFrame(body).replace("", float("nan"))


def holding(name: str, isin: str, weight: object, sector: str = "Banks") -> list[object]:
    return ["X01", name, isin, sector, 100, 1000.0, weight]


def label(text: str, weight: object = "") -> list[object]:
    return ["", text, "", "", "", "", weight]
