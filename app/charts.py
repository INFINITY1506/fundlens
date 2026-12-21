"""Plotly figure builders for the Streamlit app (pure: data in, figure out).

Visual rules (dataviz skill, reference palette):
- Overlap heatmap: one sequential hue (blue 100 -> 700) on a fixed 0-100% scale; diagonal blank.
- Ranked horizontal bars in a single hue; value at the bar tip; bars capped thin.
- Non-sector slices ("Cash, debt & other", "Not analyzed") use a neutral gray so they never
  read as a sector. Every bar is named on its axis, so color is never the only cue.
- Backgrounds are transparent so the Streamlit theme (light or dark) provides the surface.
"""

import pandas as pd
import plotly.graph_objects as go

from fundlens.analytics import NON_EQUITY_LABEL, NOT_ANALYZED_LABEL

BLUE = "#2a78d6"
BLUE_LIGHT = "#86b6ef"  # same hue, lighter step: an aggregate ("Other sectors")
NEUTRAL = "#898781"
GRID = "rgba(137,135,129,0.25)"
FONT = "system-ui, -apple-system, 'Segoe UI', sans-serif"
# Sequential blue ramp, steps 100 -> 700 of the reference palette
SEQUENTIAL_BLUE = [
    "#cde2fb", "#b7d3f6", "#9ec5f4", "#86b6ef", "#6da7ec", "#5598e7", "#3987e5",
    "#2a78d6", "#256abf", "#1c5cab", "#184f95", "#104281", "#0d366b",
]  # fmt: skip
DARK_CELL_THRESHOLD_PCT = 55.0  # cells at or above this get white text
BAR_THICKNESS_PX = 18
ROW_HEIGHT_PX = 26


def short_fund_name(name: str) -> str:
    """Trim boilerplate so axis labels fit: 'X Large Cap Fund' -> 'X Large Cap'."""
    for suffix in (" Fund", " Scheme"):
        if name.endswith(suffix):
            name = name[: -len(suffix)]
    return name


def _base_layout(fig: go.Figure, height: int) -> go.Figure:
    fig.update_layout(
        height=height,
        margin={"l": 8, "r": 48, "t": 8, "b": 8},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"family": FONT, "size": 13},
        hoverlabel={"font": {"family": FONT}},
        showlegend=False,
    )
    return fig


def overlap_heatmap(matrix: pd.DataFrame) -> go.Figure:
    """Fund × fund overlap %, diagonal blanked (a fund always overlaps itself)."""
    labels = [short_fund_name(n) for n in matrix.index]
    values = matrix.to_numpy(dtype=float, copy=True)
    for i in range(len(values)):
        values[i, i] = float("nan")
    text = [["" if v != v else f"{v:.0f}%" for v in row] for row in values]
    colorscale = [[i / (len(SEQUENTIAL_BLUE) - 1), c] for i, c in enumerate(SEQUENTIAL_BLUE)]
    fig = go.Figure(
        go.Heatmap(
            z=values,
            x=labels,
            y=labels,
            zmin=0,
            zmax=100,
            colorscale=colorscale,
            xgap=2,
            ygap=2,
            hoverongaps=False,
            colorbar={"ticksuffix": "%", "thickness": 12, "len": 0.9},
            hovertemplate="%{y}<br>%{x}<br><b>%{z:.1f}% overlap</b><extra></extra>",
        )
    )
    # Cell labels: dark ink on light cells, white on dark cells (text never wears the data color)
    for i, row in enumerate(values):
        for j, v in enumerate(row):
            if v == v:
                fig.add_annotation(
                    x=labels[j],
                    y=labels[i],
                    text=text[i][j],
                    showarrow=False,
                    font={
                        "color": "#ffffff" if v >= DARK_CELL_THRESHOLD_PCT else "#0b0b0b",
                        "size": 12,
                    },
                )
    size = max(320, 90 + 64 * len(labels))
    _base_layout(fig, size)
    fig.update_xaxes(side="bottom", tickangle=-30, showgrid=False)
    fig.update_yaxes(autorange="reversed", showgrid=False)
    return fig


def ranked_bars(
    labels: list[str],
    values: list[float],
    hover: list[str],
    colors: list[str] | None = None,
    value_suffix: str = "%",
) -> go.Figure:
    """Horizontal bars, largest at the top, value printed at each tip."""
    fig = go.Figure(
        go.Bar(
            x=values,
            y=labels,
            orientation="h",
            marker={"color": colors or BLUE, "cornerradius": 4},
            width=0.7,
            text=[f"{v:.1f}{value_suffix}" for v in values],
            textposition="outside",
            cliponaxis=False,
            customdata=hover,
            hovertemplate="%{customdata}<extra></extra>",
        )
    )
    height = 24 + ROW_HEIGHT_PX * max(len(labels), 1)
    _base_layout(fig, height)
    fig.update_layout(bargap=0.3)
    fig.update_xaxes(
        showgrid=True, gridcolor=GRID, gridwidth=1, ticksuffix=value_suffix, zeroline=False
    )
    fig.update_yaxes(autorange="reversed", showgrid=False, automargin=True)
    return fig


def top_stocks_chart(look_through: pd.DataFrame, n: int = 20) -> go.Figure:
    top = look_through.head(n)
    hover = [
        f"<b>{r.stock_name}</b><br>{r.sector}<br>{r.weight_pct:.2f}% of your portfolio"
        f"<br>held via {r.n_funds} fund{'s' if r.n_funds != 1 else ''}"
        for r in top.itertuples()
    ]
    return ranked_bars(list(top["stock_name"]), list(top["weight_pct"]), hover)


OTHER_SECTORS_LABEL = "Other sectors"


def fold_sectors(sectors: pd.DataFrame, top_n: int = 12) -> pd.DataFrame:
    """Top `top_n` sectors, the rest folded into 'Other sectors', then the non-sector slices."""
    special = sectors["sector"].isin([NON_EQUITY_LABEL, NOT_ANALYZED_LABEL])
    real = sectors[~special].sort_values("weight_pct", ascending=False)
    head, tail = real.head(top_n), real.iloc[top_n:]
    parts = [head]
    if not tail.empty:
        parts.append(
            pd.DataFrame(
                {"sector": [OTHER_SECTORS_LABEL], "weight_pct": [tail["weight_pct"].sum()]}
            )
        )
    parts.append(sectors[special])
    return pd.concat(parts, ignore_index=True)


def sector_chart(sectors: pd.DataFrame, top_n: int = 12) -> go.Figure:
    folded = fold_sectors(sectors, top_n)
    special = {NON_EQUITY_LABEL, NOT_ANALYZED_LABEL}
    colors = [
        NEUTRAL if s in special else BLUE_LIGHT if s == OTHER_SECTORS_LABEL else BLUE
        for s in folded["sector"]
    ]
    hover = [
        f"<b>{r.sector}</b><br>{r.weight_pct:.1f}% of your portfolio" for r in folded.itertuples()
    ]
    return ranked_bars(list(folded["sector"]), list(folded["weight_pct"]), hover, colors)
