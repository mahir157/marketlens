"""Visual identity: one palette, one stylesheet, one Plotly styling helper.

Colour roles (validated with the dataviz palette checker):
  * identity   - stock = blue, benchmark = orange, extra overlays = violet
  * polarity   - gains = blue, losses = red, neutral = light grey (never red/green only:
                 every coloured number also carries a +/- sign)
  * brand      - navy, used for headings and chrome only, never for data series
"""

from __future__ import annotations

import streamlit as st

NAVY = "#0B2545"
BLUE = "#257de0"        # series 1 / gains
ORANGE = "#f47230"      # series 2 / benchmark
VIOLET = "#6a4ce2"      # series 7 / long overlays
RED = "#dc3c3d"         # losses
GREY = "#666666"
GRID = "#E6E9EE"
NEUTRAL = "#efefef"
TEXT = "#191919"
FONT = "Inter, -apple-system, 'Segoe UI', Roboto, sans-serif"

GAIN, LOSS = BLUE, RED

# Diverging scale for returns: red <-> grey <-> blue
DIVERGING = [[0.0, RED], [0.5, NEUTRAL], [1.0, BLUE]]

_CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
html, body, [class*="css"], [data-testid="stAppViewContainer"] {{ font-family: {FONT}; color: {TEXT}; }}
.block-container {{ padding-top: 2rem; max-width: 1280px; }}
h1, h2, h3 {{ font-weight: 600 !important; letter-spacing: -0.01em; color: {NAVY} !important; }}
h1 {{ font-size: 1.9rem !important; }}
h3 {{ font-size: 1.05rem !important; margin-top: 0.6rem; }}
[data-testid="stSidebar"] {{ border-right: 1px solid {GRID}; }}
[data-testid="stMetric"] {{ background: #FFFFFF; border: 1px solid {GRID}; border-radius: 6px; padding: 12px 14px; }}
[data-testid="stMetricLabel"] p {{
    color: {GREY}; font-size: 0.72rem; font-weight: 600; text-transform: uppercase; letter-spacing: 0.06em;
}}
[data-testid="stMetricValue"] {{
    font-variant-numeric: tabular-nums; font-weight: 600; color: {NAVY};
    font-size: clamp(1.0rem, 1.45vw, 1.4rem) !important;
}}
[data-testid="stMetricValue"], [data-testid="stMetricValue"] *,
[data-testid="stMetricDelta"], [data-testid="stMetricDelta"] * {{
    overflow: visible !important; text-overflow: clip !important; white-space: normal !important;
}}
[data-testid="stMetricDelta"] {{ font-size: 0.78rem !important; }}
.stTabs [data-baseweb="tab-list"] {{ gap: 4px; border-bottom: 1px solid {GRID}; }}
.ml-note {{ color: {GREY}; font-size: 0.85rem; line-height: 1.45; }}
.ml-pill {{ display:inline-block; padding:2px 10px; border-radius:999px; font-size:0.78rem; font-weight:600;
            border:1px solid {GRID}; color:{NAVY}; background:#F5F7FA; }}
#MainMenu, footer {{ visibility: hidden; }}
</style>
"""


def inject_css() -> None:
    st.markdown(_CSS, unsafe_allow_html=True)


def style_fig(fig, title: str | None = None, height: int | None = None, hover: str | None = "x unified"):
    """Apply the shared chart style to a Plotly figure."""
    fig.update_layout(
        template="plotly_white",
        title=dict(text=title, x=0, font=dict(size=14, color=NAVY)) if title else None,
        font=dict(family=FONT, size=12, color=TEXT),
        margin=dict(l=10, r=10, t=48 if title else 16, b=10),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        hovermode=hover,
        legend=dict(orientation="h", y=1.04, x=1, xanchor="right"),
        height=height,
    )
    fig.update_xaxes(gridcolor=GRID, zeroline=False)
    fig.update_yaxes(gridcolor=GRID, zeroline=False)
    return fig
