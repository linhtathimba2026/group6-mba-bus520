"""Section 03 – Interactive Markowitz Portfolio Optimization Dashboard.

Single source of truth: DHG_BMP_GMD_Markowitz_PV.xlsx ('Efficient Frontier' sheet).
Supports real-time portfolio weight rebalancing (DHG, BMP, GMD summing to 100%)
and dynamically updates Expected Return, Portfolio Variance, Standard Deviation,
Present Value (discounted at 11%), Projected Portfolio Value at Year 5,
Comparison & Allocation tables, and a 2x2 visualization grid.
"""

import html
from typing import Any, Dict, List
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from data_loader import (
    APPROVED_WEIGHTS,
    TICKERS,
    compute_portfolio_markowitz_pv,
    load_markowitz_frontier,
)

# -----------------------------------------------------------------------------
# Domain Metadata & Institutional Palette
# -----------------------------------------------------------------------------
STOCK_UNIVERSE: List[Dict[str, str]] = [
    {
        "ticker": "DHG",
        "company": "DHG Pharmaceutical JSC",
        "industry": "Healthcare & Pharmaceuticals",
        "color": "#1B4F72",
    },
    {
        "ticker": "BMP",
        "company": "Binh Minh Plastics JSC",
        "industry": "Construction Materials",
        "color": "#0D9488",
    },
    {
        "ticker": "GMD",
        "company": "Gemadept Corp.",
        "industry": "Logistics",
        "color": "#D97706",
    },
]

COMPANY_NAME_MAP: Dict[str, str] = {
    item["ticker"]: item["company"] for item in STOCK_UNIVERSE
}
COLOR_MAP: Dict[str, str] = {item["ticker"]: item["color"] for item in STOCK_UNIVERSE}
ORIG_COLOR = "#1B4F72"
USER_COLOR = "#D97706"
FRONTIER_COLOR = "#0F766E"

DEFAULT_PCT_WEIGHTS: Dict[str, float] = {
    "DHG": round(APPROVED_WEIGHTS["DHG"] * 100.0, 2),
    "BMP": round(APPROVED_WEIGHTS["BMP"] * 100.0, 2),
    "GMD": round(APPROVED_WEIGHTS["GMD"] * 100.0, 2),
}

STATE_KEYS: Dict[str, str] = {
    "DHG": "sec03_w_dhg",
    "BMP": "sec03_w_bmp",
    "GMD": "sec03_w_gmd",
}
PREV_KEY = "sec03_prev_weights"


# -----------------------------------------------------------------------------
# Controlled Session State & Automatic 100% Rebalancing Logic
# -----------------------------------------------------------------------------
def _init_weight_state() -> None:
    """Initialize interactive portfolio weights to the Original Markowitz benchmark."""
    if PREV_KEY not in st.session_state:
        st.session_state[PREV_KEY] = dict(DEFAULT_PCT_WEIGHTS)
    for ticker in TICKERS:
        key = STATE_KEYS[ticker]
        if key not in st.session_state:
            st.session_state[key] = DEFAULT_PCT_WEIGHTS[ticker]


def _on_weight_slider_change(changed_ticker: str) -> None:
    """Automatically rebalance the other two weights so total allocation stays 100.0%."""
    prev = st.session_state.get(PREV_KEY, dict(DEFAULT_PCT_WEIGHTS))
    raw_new = float(st.session_state[STATE_KEYS[changed_ticker]])
    new_val = round(min(max(raw_new, 0.0), 100.0), 2)
    remaining = round(100.0 - new_val, 2)

    others = [t for t in TICKERS if t != changed_ticker]
    t_a, t_b = others[0], others[1]

    if remaining <= 0.0:
        w_a, w_b = 0.0, 0.0
        new_val = 100.0
    else:
        prev_a = max(float(prev.get(t_a, 0.0)), 0.0)
        prev_b = max(float(prev.get(t_b, 0.0)), 0.0)
        prev_sum = prev_a + prev_b
        if prev_sum > 1e-6:
            w_a = round(remaining * (prev_a / prev_sum), 2)
            w_a = min(max(w_a, 0.0), remaining)
            w_b = round(remaining - w_a, 2)
        else:
            w_a = round(remaining / 2.0, 2)
            w_b = round(remaining - w_a, 2)

    updated = {
        changed_ticker: new_val,
        t_a: w_a,
        t_b: w_b,
    }
    for t in TICKERS:
        st.session_state[STATE_KEYS[t]] = updated[t]
    st.session_state[PREV_KEY] = dict(updated)


def _reset_to_original_weights() -> None:
    """Reset sliders to the fixed Original Markowitz Portfolio weights."""
    for ticker in TICKERS:
        st.session_state[STATE_KEYS[ticker]] = DEFAULT_PCT_WEIGHTS[ticker]
    st.session_state[PREV_KEY] = dict(DEFAULT_PCT_WEIGHTS)


def _get_current_weights_decimal() -> Dict[str, float]:
    """Return normalized decimal weights summing strictly to 1.0."""
    raw = {t: float(st.session_state[STATE_KEYS[t]]) for t in TICKERS}
    total = sum(raw.values())
    if total <= 0.0:
        return dict(APPROVED_WEIGHTS)
    return {t: raw[t] / total for t in TICKERS}


# -----------------------------------------------------------------------------
# Formatting Helpers
# -----------------------------------------------------------------------------
def _fmt_pct(val: float, decimals: int = 2, signed: bool = False) -> str:
    pct = val * 100.0
    if signed:
        if abs(pct) < 5e-4:
            return f"0.{'0' * decimals}%"
        return f"{pct:+.{decimals}f}%"
    return f"{pct:.{decimals}f}%"


def _fmt_vnd_bn(val_bn: float, decimals: int = 2, signed: bool = False) -> str:
    if signed:
        if abs(val_bn) < 5e-4:
            return f"VND 0.{'0' * decimals} bn"
        sign = "+" if val_bn > 0 else "-"
        return f"{sign}VND {abs(val_bn):,.{decimals}f} bn"
    return f"VND {val_bn:,.{decimals}f} bn"


def _fmt_full_vnd(val_vnd: float) -> str:
    return f"VND {val_vnd:,.0f}"


def _delta_badge_color(diff: float, higher_is_better: bool) -> str:
    if abs(diff) < 1e-6:
        return "#64748B"
    favorable = (diff > 0) if higher_is_better else (diff < 0)
    return "#15803D" if favorable else "#B91C1C"


# -----------------------------------------------------------------------------
# UI Component Renderers
# -----------------------------------------------------------------------------
def _inject_compact_styles() -> None:
    """Apply tight institutional dashboard spacing and clean typography."""
    st.markdown(
        """
        <style>
        .sec03-header {
            background: linear-gradient(90deg, #0F2942 0%, #1B4F72 100%);
            color: #FFFFFF;
            padding: 12px 18px;
            border-radius: 10px;
            margin-bottom: 10px;
            display: flex;
            flex-wrap: wrap;
            justify-content: space-between;
            align-items: center;
            gap: 8px;
        }
        .sec03-title {
            font-size: 18px;
            font-weight: 800;
            letter-spacing: 0.3px;
            margin: 0;
        }
        .sec03-sub {
            font-size: 12px;
            color: #CBD5E1;
            margin: 2px 0 0 0;
        }
        .sec03-pills {
            display: flex;
            flex-wrap: wrap;
            gap: 6px;
        }
        .sec03-pill {
            background: rgba(255, 255, 255, 0.14);
            border: 1px solid rgba(255, 255, 255, 0.24);
            color: #F8FAFC;
            padding: 3px 9px;
            border-radius: 999px;
            font-size: 11px;
            font-weight: 600;
            white-space: nowrap;
        }
        .univ-card {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 8px;
            padding: 8px 11px;
            margin-bottom: 6px;
        }
        .kpi-card {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 9px;
            padding: 10px 12px;
            height: 100%;
        }
        .kpi-label {
            font-size: 11px;
            font-weight: 700;
            color: #475569;
            text-transform: uppercase;
            letter-spacing: 0.35px;
            margin-bottom: 4px;
        }
        .kpi-main {
            font-size: 21px;
            font-weight: 800;
            color: #0F172A;
            line-height: 1.15;
            margin-bottom: 5px;
        }
        .kpi-sub-row {
            display: flex;
            justify-content: space-between;
            align-items: center;
            font-size: 11.5px;
            color: #64748B;
            border-top: 1px solid #F1F5F9;
            padding-top: 4px;
            gap: 4px;
        }
        .sec03-section-label {
            font-size: 13px;
            font-weight: 700;
            color: #1E293B;
            text-transform: uppercase;
            letter-spacing: 0.4px;
            margin: 6px 0 6px 0;
        }
        .sec03-table {
            width: 100%;
            border-collapse: collapse;
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 8px;
            overflow: hidden;
            font-size: 12.5px;
        }
        .sec03-table th {
            background: #F8FAFC;
            color: #334155;
            font-weight: 700;
            text-align: left;
            padding: 8px 10px;
            border-bottom: 1px solid #E2E8F0;
        }
        .sec03-table td {
            padding: 7px 10px;
            border-bottom: 1px solid #F1F5F9;
            color: #0F172A;
        }
        .sec03-table tr.total-row td {
            background: #F8FAFC;
            font-weight: 700;
            border-top: 1.5px solid #CBD5E1;
            border-bottom: none;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _render_top_banner(
    initial_capital_bn: float, horizon_years: int, discount_rate: float
) -> None:
    """Render compact header with investor profile parameters."""
    banner_html = (
        '<div class="sec03-header">'
        "<div>"
        '<div class="sec03-title">SECTION 03 – MARKOWITZ PORTFOLIO OPTIMIZATION</div>'
        '<div class="sec03-sub">Interactive Asset Allocation, Risk-Return Frontier &amp; Present Value Valuation</div>'
        "</div>"
        '<div class="sec03-pills">'
        f'<span class="sec03-pill">Capital: VND {initial_capital_bn:,.0f} bn</span>'
        f'<span class="sec03-pill">Horizon: {horizon_years} Years</span>'
        '<span class="sec03-pill">Risk Tolerance: Moderate</span>'
        f'<span class="sec03-pill">Target / Discount Rate: {discount_rate * 100:.1f}%</span>'
        "</div>"
        "</div>"
    )
    st.markdown(banner_html, unsafe_allow_html=True)


def _render_compact_universe() -> None:
    """Render compact stock cards for DHG, BMP, and GMD."""
    st.markdown(
        '<div class="sec03-section-label">Selected Investment Universe</div>',
        unsafe_allow_html=True,
    )
    for item in STOCK_UNIVERSE:
        t = html.escape(item["ticker"])
        comp = html.escape(item["company"])
        ind = html.escape(item["industry"])
        col = item["color"]
        card_html = (
            f'<div class="univ-card" style="border-left: 4px solid {col};">'
            f'<div style="display:flex;justify-content:space-between;align-items:baseline;gap:6px;">'
            f'<span style="font-size:14px;font-weight:800;color:{col};">{t}</span>'
            f'<span style="font-size:11px;font-weight:600;color:#475569;background:#F1F5F9;'
            f'padding:1px 7px;border-radius:10px;">{ind}</span>'
            f"</div>"
            f'<div style="font-size:12px;color:#334155;margin-top:2px;">{comp}</div>'
            f"</div>"
        )
        st.markdown(card_html, unsafe_allow_html=True)


def _render_weight_controls(orig_weights: Dict[str, float]) -> Dict[str, float]:
    """Render interactive weight sliders, visual allocation bar, and reset control."""
    header_col, btn_col = st.columns([2.3, 1.2], gap="small")
    with header_col:
        st.markdown(
            '<div class="sec03-section-label">Interactive Portfolio Weight Adjustment (Auto-Rebalanced to 100%)</div>',
            unsafe_allow_html=True,
        )
    with btn_col:
        st.button(
            "Reset to Original Markowitz",
            on_click=_reset_to_original_weights,
            use_container_width=True,
            type="secondary",
        )

    slider_cols = st.columns(3, gap="medium")
    for idx, item in enumerate(STOCK_UNIVERSE):
        ticker = item["ticker"]
        orig_pct = orig_weights[ticker] * 100.0
        with slider_cols[idx]:
            st.slider(
                label=f"{ticker} Weight (%)  |  Orig: {orig_pct:.1f}%",
                min_value=0.0,
                max_value=100.0,
                step=0.1,
                format="%.1f%%",
                key=STATE_KEYS[ticker],
                on_change=_on_weight_slider_change,
                args=(ticker,),
            )

    w_dec = _get_current_weights_decimal()
    w_dhg_pct = w_dec["DHG"] * 100.0
    w_bmp_pct = w_dec["BMP"] * 100.0
    w_gmd_pct = w_dec["GMD"] * 100.0
    total_pct = w_dhg_pct + w_bmp_pct + w_gmd_pct

    # Visual stacked allocation bar
    bar_html = (
        '<div style="margin-top:2px;">'
        '<div style="display:flex;justify-content:space-between;font-size:11.5px;font-weight:700;color:#334155;margin-bottom:3px;">'
        f"<span>DHG: {w_dhg_pct:.2f}% &nbsp;|&nbsp; BMP: {w_bmp_pct:.2f}% &nbsp;|&nbsp; GMD: {w_gmd_pct:.2f}%</span>"
        f'<span style="color:#15803D;">Total Allocation: {total_pct:.2f}%</span>'
        "</div>"
        '<div style="width:100%;height:12px;border-radius:6px;overflow:hidden;display:flex;background:#E2E8F0;">'
        f'<div style="width:{w_dhg_pct:.4f}%;background:{COLOR_MAP["DHG"]};" title="DHG: {w_dhg_pct:.2f}%"></div>'
        f'<div style="width:{w_bmp_pct:.4f}%;background:{COLOR_MAP["BMP"]};" title="BMP: {w_bmp_pct:.2f}%"></div>'
        f'<div style="width:{w_gmd_pct:.4f}%;background:{COLOR_MAP["GMD"]};" title="GMD: {w_gmd_pct:.2f}%"></div>'
        "</div>"
        "</div>"
    )
    st.markdown(bar_html, unsafe_allow_html=True)
    return w_dec


def _render_kpi_cards(
    orig_metrics: Dict[str, float], user_metrics: Dict[str, float]
) -> None:
    """Render the four dynamic portfolio KPI cards directly below the sliders."""
    kpi_specs = [
        {
            "title": "Expected Annualized Return",
            "user_str": _fmt_pct(user_metrics["Expected_Return"], 2),
            "orig_str": _fmt_pct(orig_metrics["Expected_Return"], 2),
            "diff": user_metrics["Expected_Return"] - orig_metrics["Expected_Return"],
            "diff_str": _fmt_pct(
                user_metrics["Expected_Return"] - orig_metrics["Expected_Return"],
                2,
                signed=True,
            ),
            "higher_is_better": True,
            "accent": "#1B4F72",
        },
        {
            "title": "Standard Deviation (Annualized)",
            "user_str": _fmt_pct(user_metrics["Volatility"], 2),
            "orig_str": _fmt_pct(orig_metrics["Volatility"], 2),
            "diff": user_metrics["Volatility"] - orig_metrics["Volatility"],
            "diff_str": _fmt_pct(
                user_metrics["Volatility"] - orig_metrics["Volatility"],
                2,
                signed=True,
            ),
            "higher_is_better": False,
            "accent": "#0D9488",
        },
        {
            "title": "Present Value (at 11% Discount)",
            "user_str": _fmt_vnd_bn(user_metrics["Present_Value_Bn"], 2),
            "orig_str": _fmt_vnd_bn(orig_metrics["Present_Value_Bn"], 2),
            "diff": user_metrics["Present_Value_Bn"] - orig_metrics["Present_Value_Bn"],
            "diff_str": _fmt_vnd_bn(
                user_metrics["Present_Value_Bn"] - orig_metrics["Present_Value_Bn"],
                2,
                signed=True,
            ),
            "higher_is_better": True,
            "accent": "#D97706",
        },
        {
            "title": "Projected Portfolio Value – Year 5",
            "user_str": _fmt_vnd_bn(user_metrics["Projected_Value_Yr5_Bn"], 2),
            "orig_str": _fmt_vnd_bn(orig_metrics["Projected_Value_Yr5_Bn"], 2),
            "diff": (
                user_metrics["Projected_Value_Yr5_Bn"]
                - orig_metrics["Projected_Value_Yr5_Bn"]
            ),
            "diff_str": _fmt_vnd_bn(
                user_metrics["Projected_Value_Yr5_Bn"]
                - orig_metrics["Projected_Value_Yr5_Bn"],
                2,
                signed=True,
            ),
            "higher_is_better": True,
            "accent": "#0F766E",
        },
    ]

    cols = st.columns(4, gap="small")
    for col, spec in zip(cols, kpi_specs):
        d_color = _delta_badge_color(spec["diff"], spec["higher_is_better"])
        with col:
            card_html = (
                f'<div class="kpi-card" style="border-top:3px solid {spec["accent"]};">'
                f'<div class="kpi-label">{html.escape(spec["title"])}</div>'
                f'<div class="kpi-main">{html.escape(spec["user_str"])}</div>'
                f'<div class="kpi-sub-row">'
                f'<span>Original: <b>{html.escape(spec["orig_str"])}</b></span>'
                f'<span style="font-weight:700;color:{d_color};">{html.escape(spec["diff_str"])}</span>'
                f"</div>"
                f"</div>"
            )
            st.markdown(card_html, unsafe_allow_html=True)


# -----------------------------------------------------------------------------
# 2x2 Portfolio Visualizations
# -----------------------------------------------------------------------------
def _build_chart_frontier(
    df_sim: pd.DataFrame,
    df_ef: pd.DataFrame,
    orig_metrics: Dict[str, float],
    user_metrics: Dict[str, float],
    discount_rate: float,
) -> go.Figure:
    """Chart 1: Expected Return vs. Standard Deviation with Efficient Frontier."""
    fig = go.Figure()

    if not df_sim.empty:
        fig.add_trace(
            go.Scatter(
                x=df_sim["Volatility"] * 100.0,
                y=df_sim["Expected_Return"] * 100.0,
                mode="markers",
                name="Feasible Portfolios (Excel Sim)",
                marker=dict(size=4.5, color="#CBD5E1", opacity=0.55),
                hovertemplate=(
                    "Std. Dev: %{x:.2f}%<br>"
                    "Expected Return: %{y:.2f}%<extra>Simulated</extra>"
                ),
            )
        )

    if not df_ef.empty:
        fig.add_trace(
            go.Scatter(
                x=df_ef["Volatility"] * 100.0,
                y=df_ef["Expected_Return"] * 100.0,
                mode="lines",
                name="Efficient Frontier",
                line=dict(color=FRONTIER_COLOR, width=2.5),
                hovertemplate=(
                    "Frontier Std. Dev: %{x:.2f}%<br>"
                    "Frontier E(R): %{y:.2f}%<extra>Efficient Frontier</extra>"
                ),
            )
        )

    orig_x = orig_metrics["Volatility"] * 100.0
    orig_y = orig_metrics["Expected_Return"] * 100.0
    fig.add_trace(
        go.Scatter(
            x=[orig_x],
            y=[orig_y],
            mode="markers+text",
            name="Original Markowitz",
            text=["Original"],
            textposition="bottom right",
            textfont=dict(size=11, color=ORIG_COLOR, family="Arial"),
            marker=dict(
                size=13,
                color=ORIG_COLOR,
                symbol="diamond",
                line=dict(color="#FFFFFF", width=1.5),
            ),
            hovertemplate=(
                f"<b>Original Markowitz Portfolio</b><br>"
                f"Std. Dev: {orig_x:.2f}%<br>"
                f"Expected Return: {orig_y:.2f}%<extra></extra>"
            ),
        )
    )

    user_x = user_metrics["Volatility"] * 100.0
    user_y = user_metrics["Expected_Return"] * 100.0
    fig.add_trace(
        go.Scatter(
            x=[user_x],
            y=[user_y],
            mode="markers+text",
            name="User-Adjusted",
            text=["Adjusted"],
            textposition="top left",
            textfont=dict(size=11, color="#B45309", family="Arial"),
            marker=dict(
                size=13,
                color=USER_COLOR,
                symbol="circle",
                line=dict(color="#FFFFFF", width=1.5),
            ),
            hovertemplate=(
                f"<b>User-Adjusted Portfolio</b><br>"
                f"Std. Dev: {user_x:.2f}%<br>"
                f"Expected Return: {user_y:.2f}%<extra></extra>"
            ),
        )
    )

    target_pct = discount_rate * 100.0
    fig.add_hline(
        y=target_pct,
        line_dash="dash",
        line_color="#DC2626",
        line_width=1.4,
        annotation_text=f"Target Return ({target_pct:.1f}%)",
        annotation_position="bottom right",
        annotation_font=dict(size=10.5, color="#DC2626"),
    )

    fig.update_layout(
        title=dict(
            text="1. Expected Return vs. Standard Deviation",
            font=dict(size=13.5, color="#0F172A"),
            x=0.0,
        ),
        xaxis=dict(
            title="Annualized Standard Deviation (%)",
            ticksuffix="%",
            gridcolor="#F1F5F9",
            zeroline=False,
        ),
        yaxis=dict(
            title="Expected Annualized Return (%)",
            ticksuffix="%",
            gridcolor="#F1F5F9",
            zeroline=False,
        ),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0.0,
            font=dict(size=10.5),
        ),
        height=315,
        margin=dict(l=45, r=18, t=58, b=42),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
    )
    return fig


def _build_chart_allocation_donut(
    user_weights: Dict[str, float], initial_capital_bn: float
) -> go.Figure:
    """Chart 2: User-Adjusted Portfolio Allocation Donut Chart."""
    labels = list(TICKERS)
    values = [user_weights[t] * 100.0 for t in labels]
    colors = [COLOR_MAP[t] for t in labels]
    amounts_bn = [user_weights[t] * initial_capital_bn for t in labels]

    fig = go.Figure(
        data=[
            go.Pie(
                labels=labels,
                values=values,
                hole=0.54,
                sort=False,
                marker=dict(colors=colors, line=dict(color="#FFFFFF", width=2)),
                textinfo="label+percent",
                textposition="outside",
                textfont=dict(size=11.5, color="#1E293B"),
                customdata=amounts_bn,
                hovertemplate=(
                    "<b>%{label}</b><br>"
                    "Weight: %{value:.2f}%<br>"
                    "Allocation: VND %{customdata:.3f} bn<extra></extra>"
                ),
            )
        ]
    )
    fig.update_layout(
        title=dict(
            text="2. User-Adjusted Portfolio Allocation",
            font=dict(size=13.5, color="#0F172A"),
            x=0.0,
        ),
        annotations=[
            dict(
                text=f"<b>VND {initial_capital_bn:,.0f} bn</b><br><span style='font-size:10px;color:#64748B;'>100.0%</span>",
                x=0.5,
                y=0.5,
                font=dict(size=12.5, color="#0F172A"),
                showarrow=False,
            )
        ],
        showlegend=True,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=-0.12,
            xanchor="center",
            x=0.5,
            font=dict(size=11),
        ),
        height=315,
        margin=dict(l=20, r=20, t=52, b=36),
        paper_bgcolor="#FFFFFF",
    )
    return fig


def _build_chart_weight_comparison(
    orig_weights: Dict[str, float], user_weights: Dict[str, float]
) -> go.Figure:
    """Chart 3: Grouped Horizontal Bar Chart of Original vs. User-Adjusted Weights."""
    tickers_rev = list(reversed(TICKERS))
    orig_vals = [orig_weights[t] * 100.0 for t in tickers_rev]
    user_vals = [user_weights[t] * 100.0 for t in tickers_rev]

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            y=tickers_rev,
            x=orig_vals,
            name="Original Markowitz",
            orientation="h",
            marker_color=ORIG_COLOR,
            text=[f"{v:.1f}%" for v in orig_vals],
            textposition="outside",
            textfont=dict(size=10.5, color=ORIG_COLOR),
            hovertemplate="%{y} Original: %{x:.2f}%<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            y=tickers_rev,
            x=user_vals,
            name="User-Adjusted",
            orientation="h",
            marker_color=USER_COLOR,
            text=[f"{v:.1f}%" for v in user_vals],
            textposition="outside",
            textfont=dict(size=10.5, color="#B45309"),
            hovertemplate="%{y} User-Adjusted: %{x:.2f}%<extra></extra>",
        )
    )

    max_x = max(max(orig_vals + user_vals) * 1.22, 70.0)
    fig.update_layout(
        title=dict(
            text="3. Original vs. User-Adjusted Portfolio Weights",
            font=dict(size=13.5, color="#0F172A"),
            x=0.0,
        ),
        barmode="group",
        xaxis=dict(
            title="Allocation Weight (%)",
            range=[0, min(max_x, 118.0)],
            ticksuffix="%",
            gridcolor="#F1F5F9",
        ),
        yaxis=dict(title=""),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0.0,
            font=dict(size=10.5),
        ),
        height=305,
        margin=dict(l=45, r=28, t=55, b=40),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
    )
    return fig


def _build_chart_pv_and_fv(
    orig_metrics: Dict[str, float],
    user_metrics: Dict[str, float],
    initial_capital_bn: float,
) -> go.Figure:
    """Chart 4: Present Value and Projected Year-5 Value Comparison."""
    categories = [
        "Present Value (at 11% Discount)",
        "Projected Portfolio Value (Year 5)",
    ]
    orig_vals = [
        orig_metrics["Present_Value_Bn"],
        orig_metrics["Projected_Value_Yr5_Bn"],
    ]
    user_vals = [
        user_metrics["Present_Value_Bn"],
        user_metrics["Projected_Value_Yr5_Bn"],
    ]

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=categories,
            y=orig_vals,
            name="Original Markowitz",
            marker_color=ORIG_COLOR,
            text=[f"VND {v:.2f} bn" for v in orig_vals],
            textposition="outside",
            textfont=dict(size=10.5, color=ORIG_COLOR),
            hovertemplate="%{x}<br>Original: VND %{y:.3f} bn<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            x=categories,
            y=user_vals,
            name="User-Adjusted",
            marker_color=USER_COLOR,
            text=[f"VND {v:.2f} bn" for v in user_vals],
            textposition="outside",
            textfont=dict(size=10.5, color="#B45309"),
            hovertemplate="%{x}<br>User-Adjusted: VND %{y:.3f} bn<extra></extra>",
        )
    )

    fig.add_hline(
        y=initial_capital_bn,
        line_dash="dot",
        line_color="#64748B",
        line_width=1.3,
        annotation_text=f"Initial Capital (VND {initial_capital_bn:.0f} bn)",
        annotation_position="top left",
        annotation_font=dict(size=10, color="#475569"),
    )

    top_y = max(orig_vals + user_vals + [initial_capital_bn]) * 1.24
    fig.update_layout(
        title=dict(
            text="4. Present Value & Projected Portfolio Value (Year 5)",
            font=dict(size=13.5, color="#0F172A"),
            x=0.0,
        ),
        barmode="group",
        xaxis=dict(title=""),
        yaxis=dict(
            title="Portfolio Value (VND billion)",
            range=[0, top_y],
            gridcolor="#F1F5F9",
        ),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0.0,
            font=dict(size=10.5),
        ),
        height=305,
        margin=dict(l=48, r=18, t=55, b=40),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
    )
    return fig


# -----------------------------------------------------------------------------
# Comparison & Investment Allocation Tables
# -----------------------------------------------------------------------------
def _render_comparison_and_allocation_tables(
    orig_weights: Dict[str, float],
    user_weights: Dict[str, float],
    orig_metrics: Dict[str, float],
    user_metrics: Dict[str, float],
    initial_capital_bn: float,
) -> None:
    """Render Portfolio Comparison Table and Investment Allocation Table."""
    col_comp, col_alloc = st.columns([1.45, 1.0], gap="medium")

    with col_comp:
        st.markdown(
            '<div class="sec03-section-label">Portfolio Comparison Table (Original Benchmark vs. User-Adjusted)</div>',
            unsafe_allow_html=True,
        )

        rows: List[Dict[str, Any]] = [
            {
                "Metric": "DHG Weight",
                "Original": _fmt_pct(orig_weights["DHG"], 2),
                "Adjusted": _fmt_pct(user_weights["DHG"], 2),
                "Difference": _fmt_pct(
                    user_weights["DHG"] - orig_weights["DHG"], 2, signed=True
                ),
                "_diff": user_weights["DHG"] - orig_weights["DHG"],
                "_sentiment": "neutral",
            },
            {
                "Metric": "BMP Weight",
                "Original": _fmt_pct(orig_weights["BMP"], 2),
                "Adjusted": _fmt_pct(user_weights["BMP"], 2),
                "Difference": _fmt_pct(
                    user_weights["BMP"] - orig_weights["BMP"], 2, signed=True
                ),
                "_diff": user_weights["BMP"] - orig_weights["BMP"],
                "_sentiment": "neutral",
            },
            {
                "Metric": "GMD Weight",
                "Original": _fmt_pct(orig_weights["GMD"], 2),
                "Adjusted": _fmt_pct(user_weights["GMD"], 2),
                "Difference": _fmt_pct(
                    user_weights["GMD"] - orig_weights["GMD"], 2, signed=True
                ),
                "_diff": user_weights["GMD"] - orig_weights["GMD"],
                "_sentiment": "neutral",
            },
            {
                "Metric": "Total Allocation",
                "Original": _fmt_pct(sum(orig_weights.values()), 2),
                "Adjusted": _fmt_pct(sum(user_weights.values()), 2),
                "Difference": _fmt_pct(
                    sum(user_weights.values()) - sum(orig_weights.values()),
                    2,
                    signed=True,
                ),
                "_diff": 0.0,
                "_sentiment": "neutral",
            },
            {
                "Metric": "Expected Annualized Return",
                "Original": _fmt_pct(orig_metrics["Expected_Return"], 2),
                "Adjusted": _fmt_pct(user_metrics["Expected_Return"], 2),
                "Difference": _fmt_pct(
                    user_metrics["Expected_Return"] - orig_metrics["Expected_Return"],
                    2,
                    signed=True,
                ),
                "_diff": user_metrics["Expected_Return"] - orig_metrics["Expected_Return"],
                "_sentiment": "higher",
            },
            {
                "Metric": "Portfolio Variance",
                "Original": _fmt_pct(orig_metrics["Variance"], 2),
                "Adjusted": _fmt_pct(user_metrics["Variance"], 2),
                "Difference": _fmt_pct(
                    user_metrics["Variance"] - orig_metrics["Variance"],
                    2,
                    signed=True,
                ),
                "_diff": user_metrics["Variance"] - orig_metrics["Variance"],
                "_sentiment": "lower",
            },
            {
                "Metric": "Standard Deviation",
                "Original": _fmt_pct(orig_metrics["Volatility"], 2),
                "Adjusted": _fmt_pct(user_metrics["Volatility"], 2),
                "Difference": _fmt_pct(
                    user_metrics["Volatility"] - orig_metrics["Volatility"],
                    2,
                    signed=True,
                ),
                "_diff": user_metrics["Volatility"] - orig_metrics["Volatility"],
                "_sentiment": "lower",
            },
            {
                "Metric": "Present Value (at 11%)",
                "Original": _fmt_vnd_bn(orig_metrics["Present_Value_Bn"], 2),
                "Adjusted": _fmt_vnd_bn(user_metrics["Present_Value_Bn"], 2),
                "Difference": _fmt_vnd_bn(
                    user_metrics["Present_Value_Bn"] - orig_metrics["Present_Value_Bn"],
                    2,
                    signed=True,
                ),
                "_diff": user_metrics["Present_Value_Bn"] - orig_metrics["Present_Value_Bn"],
                "_sentiment": "higher",
            },
            {
                "Metric": "Projected Portfolio Value – Year 5",
                "Original": _fmt_vnd_bn(orig_metrics["Projected_Value_Yr5_Bn"], 2),
                "Adjusted": _fmt_vnd_bn(user_metrics["Projected_Value_Yr5_Bn"], 2),
                "Difference": _fmt_vnd_bn(
                    user_metrics["Projected_Value_Yr5_Bn"]
                    - orig_metrics["Projected_Value_Yr5_Bn"],
                    2,
                    signed=True,
                ),
                "_diff": (
                    user_metrics["Projected_Value_Yr5_Bn"]
                    - orig_metrics["Projected_Value_Yr5_Bn"]
                ),
                "_sentiment": "higher",
            },
        ]

        comp_body_html = ""
        for r in rows:
            sentiment = r["_sentiment"]
            if sentiment == "neutral":
                diff_color = "#475569"
            else:
                diff_color = _delta_badge_color(r["_diff"], sentiment == "higher")

            comp_body_html += (
                "<tr>"
                f"<td><b>{html.escape(r['Metric'])}</b></td>"
                f"<td>{html.escape(r['Original'])}</td>"
                f"<td>{html.escape(r['Adjusted'])}</td>"
                f"<td style='font-weight:700;color:{diff_color};'>{html.escape(r['Difference'])}</td>"
                "</tr>"
            )

        comp_table_html = (
            '<table class="sec03-table">'
            "<thead><tr>"
            "<th>Metric</th>"
            "<th>Original Markowitz</th>"
            "<th>User-Adjusted</th>"
            "<th>Difference</th>"
            "</tr></thead>"
            f"<tbody>{comp_body_html}</tbody>"
            "</table>"
        )
        st.markdown(comp_table_html, unsafe_allow_html=True)

    with col_alloc:
        st.markdown(
            '<div class="sec03-section-label">User-Adjusted Capital Allocation</div>',
            unsafe_allow_html=True,
        )

        initial_capital_vnd = initial_capital_bn * 1e9
        alloc_body_html = ""
        for t in TICKERS:
            w = user_weights[t]
            cap_bn = w * initial_capital_bn
            cap_vnd = w * initial_capital_vnd
            col = COLOR_MAP[t]
            alloc_body_html += (
                "<tr>"
                f"<td><span style='font-weight:800;color:{col};'>{html.escape(t)}</span></td>"
                f"<td>{html.escape(COMPANY_NAME_MAP[t])}</td>"
                f"<td>{_fmt_pct(w, 2)}</td>"
                f"<td>{_fmt_vnd_bn(cap_bn, 3)}</td>"
                f"<td>{_fmt_full_vnd(cap_vnd)}</td>"
                "</tr>"
            )

        alloc_body_html += (
            '<tr class="total-row">'
            "<td>TOTAL</td>"
            "<td>Approved Portfolio</td>"
            f"<td>{_fmt_pct(sum(user_weights.values()), 2)}</td>"
            f"<td>{_fmt_vnd_bn(initial_capital_bn, 2)}</td>"
            f"<td>{_fmt_full_vnd(initial_capital_vnd)}</td>"
            "</tr>"
        )

        alloc_table_html = (
            '<table class="sec03-table">'
            "<thead><tr>"
            "<th>Ticker</th>"
            "<th>Company</th>"
            "<th>Weight</th>"
            "<th>Capital (Bn)</th>"
            "<th>Capital (VND)</th>"
            "</tr></thead>"
            f"<tbody>{alloc_body_html}</tbody>"
            "</table>"
        )
        st.markdown(alloc_table_html, unsafe_allow_html=True)


# -----------------------------------------------------------------------------
# Main Page Entry Point
# -----------------------------------------------------------------------------
def render_page_03() -> None:
    """Render Section 03 – Interactive Markowitz Portfolio Optimization Dashboard."""
    _inject_compact_styles()
    _init_weight_state()

    ef_bundle = load_markowitz_frontier()
    mu_vec = ef_bundle["mu_vec"]
    cov_mat = ef_bundle["cov_mat"]
    df_sim = ef_bundle["df_sim"]
    df_ef = ef_bundle["df_ef"]
    orig_weights = ef_bundle["orig_weights"]
    initial_capital_bn = float(ef_bundle["initial_capital_bn"])
    horizon_years = int(ef_bundle["horizon_years"])
    discount_rate = float(ef_bundle["discount_rate"])

    _render_top_banner(initial_capital_bn, horizon_years, discount_rate)

    col_univ, col_ctrl = st.columns([1.05, 2.25], gap="medium")
    with col_univ:
        _render_compact_universe()
    with col_ctrl:
        user_weights = _render_weight_controls(orig_weights)

    orig_metrics = compute_portfolio_markowitz_pv(
        weights=orig_weights,
        mu_vec=mu_vec,
        cov_mat=cov_mat,
        initial_capital_bn=initial_capital_bn,
        horizon_years=horizon_years,
        discount_rate=discount_rate,
    )
    user_metrics = compute_portfolio_markowitz_pv(
        weights=user_weights,
        mu_vec=mu_vec,
        cov_mat=cov_mat,
        initial_capital_bn=initial_capital_bn,
        horizon_years=horizon_years,
        discount_rate=discount_rate,
    )

    st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)
    _render_kpi_cards(orig_metrics, user_metrics)
    st.markdown("<div style='height:10px;'></div>", unsafe_allow_html=True)

    # 2x2 Visualization Grid
    r1_c1, r1_c2 = st.columns(2, gap="medium")
    with r1_c1:
        st.plotly_chart(
            _build_chart_frontier(
                df_sim, df_ef, orig_metrics, user_metrics, discount_rate
            ),
            use_container_width=True,
        )
    with r1_c2:
        st.plotly_chart(
            _build_chart_allocation_donut(user_weights, initial_capital_bn),
            use_container_width=True,
        )

    r2_c1, r2_c2 = st.columns(2, gap="medium")
    with r2_c1:
        st.plotly_chart(
            _build_chart_weight_comparison(orig_weights, user_weights),
            use_container_width=True,
        )
    with r2_c2:
        st.plotly_chart(
            _build_chart_pv_and_fv(orig_metrics, user_metrics, initial_capital_bn),
            use_container_width=True,
        )

    _render_comparison_and_allocation_tables(
        orig_weights=orig_weights,
        user_weights=user_weights,
        orig_metrics=orig_metrics,
        user_metrics=user_metrics,
        initial_capital_bn=initial_capital_bn,
    )


# Entry-point aliases for pages/__init__.py compatibility
render_section_03 = render_page_03
render = render_page_03
show = render_page_03
main = render_page_03

if __name__ == "__main__":
    render_page_03()
