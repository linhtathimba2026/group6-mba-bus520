"""Section 03 – Interactive Markowitz Portfolio Optimization & Historical Price Comparison.

Single source of truth: DHG_BMP_GMD_Markowitz_PV.xlsx ('Efficient Frontier' sheet).
Tab 1: Portfolio Optimization (real-time weight rebalancing, KPIs, 2x2 chart grid, tables).
Tab 2: Historical Stock Price Comparison (5Y, 3Y, 1Y, 6M, 1M, Custom Range; Actual vs Normalized).
"""

import datetime as dt
import html
from typing import Any, Dict, List, Tuple
import numpy as np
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
        "company": "DHG Pharmaceutical",
        "industry": "Healthcare & Pharmaceuticals",
        "color": "#1B4F72",
    },
    {
        "ticker": "BMP",
        "company": "Binh Minh Plastics",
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

# Optimization-only session state keys (isolated from Historical tab)
STATE_KEYS: Dict[str, str] = {
    "DHG": "sec03_w_dhg",
    "BMP": "sec03_w_bmp",
    "GMD": "sec03_w_gmd",
}
PREV_KEY = "sec03_prev_weights"

# Historical-tab-only session state keys (isolated from Markowitz benchmark)
HIST_PERIOD_KEY = "sec03_hist_period"
HIST_MODE_KEY = "sec03_hist_view_mode"
HIST_CUSTOM_RANGE_KEY = "sec03_hist_custom_dates"

HIST_PERIOD_OPTIONS: List[str] = [
    "5 Years (5Y)",
    "3 Years (3Y)",
    "1 Year (1Y)",
    "6 Months (6M)",
    "1 Month (1M)",
    "Custom Date Range",
]

HIST_VIEW_MODES: List[str] = [
    "Actual Stock Price (VND/share)",
    "Normalized Price Performance (Base = 100)",
]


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
# UI Component Renderers & Sidebar Historical Date Range Contrast Fix
# -----------------------------------------------------------------------------
def _inject_compact_styles() -> None:
    """Apply institutional dashboard spacing and fix sidebar Date Range contrast."""
    st.markdown(
        """
        <style>
        /* Task 1: High-contrast styling for Historical Date Range in orange left sidebar */
        section[data-testid="stSidebar"] [data-testid="stDateInput"] label,
        section[data-testid="stSidebar"] [data-testid="stDateInput"] label p,
        section[data-testid="stSidebar"] [data-testid="stDateInput"] label span {
            color: #FFFFFF !important;
            font-weight: 700 !important;
        }
        section[data-testid="stSidebar"] [data-testid="stDateInput"] [data-baseweb="input"],
        section[data-testid="stSidebar"] [data-testid="stDateInput"] [data-baseweb="base-input"],
        section[data-testid="stSidebar"] [data-testid="stDateInput"] > div > div {
            background-color: #FFFFFF !important;
            border: 1px solid #CBD5E1 !important;
            border-radius: 6px !important;
        }
        section[data-testid="stSidebar"] [data-testid="stDateInput"] input,
        section[data-testid="stSidebar"] [data-baseweb="input"] input {
            color: #0F172A !important;
            -webkit-text-fill-color: #0F172A !important;
            background-color: #FFFFFF !important;
            font-weight: 600 !important;
            opacity: 1 !important;
        }
        section[data-testid="stSidebar"] [data-testid="stDateInput"] svg,
        section[data-testid="stSidebar"] [data-baseweb="input"] svg {
            color: #334155 !important;
            fill: #334155 !important;
        }
        /* Keep BaseWeb calendar dropdown popover legible */
        [data-baseweb="calendar"],
        [data-baseweb="popover"] [data-baseweb="calendar"] {
            background-color: #FFFFFF !important;
            color: #0F172A !important;
        }
        [data-baseweb="calendar"] button,
        [data-baseweb="calendar"] div {
            color: #0F172A !important;
        }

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
        '<div class="sec03-sub">Interactive Asset Allocation, Risk-Return Frontier &amp; Historical Stock Price Comparison</div>'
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
# 2x2 Portfolio Visualizations (Task 2: Full-Curve Efficient Frontier & Scaling)
# -----------------------------------------------------------------------------
def _build_chart_frontier(
    df_sim: pd.DataFrame,
    df_ef: pd.DataFrame,
    orig_weights: Dict[str, float],
    user_weights: Dict[str, float],
    orig_metrics: Dict[str, float],
    user_metrics: Dict[str, float],
    discount_rate: float,
) -> go.Figure:
    """Chart 1: Markowitz Efficient Frontier with data-driven scaling and clear markers."""
    fig = go.Figure()

    all_x: List[float] = []
    all_y: List[float] = []

    # 1. Simulated feasible portfolios as subtle light-grey background reference points
    if not df_sim.empty:
        sim_x = df_sim["Volatility"].to_numpy(dtype=float) * 100.0
        sim_y = df_sim["Expected_Return"].to_numpy(dtype=float) * 100.0
        all_x.extend(sim_x.tolist())
        all_y.extend(sim_y.tolist())

        sim_custom = np.column_stack(
            [
                df_sim["w_DHG"].to_numpy(dtype=float) * 100.0,
                df_sim["w_BMP"].to_numpy(dtype=float) * 100.0,
                df_sim["w_GMD"].to_numpy(dtype=float) * 100.0,
            ]
        )
        fig.add_trace(
            go.Scatter(
                x=sim_x,
                y=sim_y,
                mode="markers",
                name="Simulated Portfolios",
                marker=dict(size=4, color="#CBD5E1", opacity=0.45),
                customdata=sim_custom,
                hovertemplate=(
                    "<b>Simulated Portfolio</b><br>"
                    "Expected Return: %{y:.2f}%<br>"
                    "Std. Deviation: %{x:.2f}%<br>"
                    "Weights: DHG %{customdata[0]:.1f}% | BMP %{customdata[1]:.1f}% | GMD %{customdata[2]:.1f}%"
                    "<extra></extra>"
                ),
            )
        )

    # 2. Full continuous Efficient Frontier curve from GMVP to maximum-return portfolio
    if not df_ef.empty:
        ef_x = df_ef["Volatility"].to_numpy(dtype=float) * 100.0
        ef_y = df_ef["Expected_Return"].to_numpy(dtype=float) * 100.0
        all_x.extend(ef_x.tolist())
        all_y.extend(ef_y.tolist())

        ef_custom = np.column_stack(
            [
                df_ef["w_DHG"].to_numpy(dtype=float) * 100.0,
                df_ef["w_BMP"].to_numpy(dtype=float) * 100.0,
                df_ef["w_GMD"].to_numpy(dtype=float) * 100.0,
            ]
        )
        fig.add_trace(
            go.Scatter(
                x=ef_x,
                y=ef_y,
                mode="lines",
                name="Efficient Frontier",
                line=dict(color=FRONTIER_COLOR, width=3.2),
                customdata=ef_custom,
                hovertemplate=(
                    "<b>Efficient Frontier (Optimal)</b><br>"
                    "Expected Return: %{y:.2f}%<br>"
                    "Std. Deviation: %{x:.2f}%<br>"
                    "Weights: DHG %{customdata[0]:.1f}% | BMP %{customdata[1]:.1f}% | GMD %{customdata[2]:.1f}%"
                    "<extra></extra>"
                ),
            )
        )

    orig_x = orig_metrics["Volatility"] * 100.0
    orig_y = orig_metrics["Expected_Return"] * 100.0
    user_x = user_metrics["Volatility"] * 100.0
    user_y = user_metrics["Expected_Return"] * 100.0
    target_pct = discount_rate * 100.0

    all_x.extend([orig_x, user_x])
    all_y.extend([orig_y, user_y, target_pct])

    # Prevent label collision when Original and User-Adjusted points overlap or sit close together
    same_point = abs(orig_x - user_x) < 0.30 and abs(orig_y - user_y) < 0.40
    orig_text_pos = "bottom right"
    user_text_pos = "top left" if user_y >= orig_y else "bottom left"

    # 3. Original Markowitz Portfolio (Dark blue diamond)
    fig.add_trace(
        go.Scatter(
            x=[orig_x],
            y=[orig_y],
            mode="markers+text",
            name="Original Markowitz",
            text=["Original"],
            textposition=orig_text_pos,
            textfont=dict(size=11, color=ORIG_COLOR, family="Arial"),
            marker=dict(
                size=14,
                color=ORIG_COLOR,
                symbol="diamond",
                line=dict(color="#FFFFFF", width=1.8),
            ),
            hovertemplate=(
                "<b>Original Markowitz Portfolio</b><br>"
                f"Expected Return: {orig_y:.2f}%<br>"
                f"Std. Deviation: {orig_x:.2f}%<br>"
                f"Weights: DHG {orig_weights['DHG']*100:.1f}% | "
                f"BMP {orig_weights['BMP']*100:.1f}% | "
                f"GMD {orig_weights['GMD']*100:.1f}%"
                "<extra></extra>"
            ),
        )
    )

    # 4. User-Adjusted Portfolio (Orange circle)
    fig.add_trace(
        go.Scatter(
            x=[user_x],
            y=[user_y],
            mode="markers" if same_point else "markers+text",
            name="User-Adjusted",
            text=None if same_point else ["Adjusted"],
            textposition=user_text_pos,
            textfont=dict(size=11, color="#B45309", family="Arial"),
            marker=dict(
                size=12,
                color=USER_COLOR,
                symbol="circle",
                line=dict(color="#FFFFFF", width=1.8),
            ),
            hovertemplate=(
                "<b>User-Adjusted Portfolio</b><br>"
                f"Expected Return: {user_y:.2f}%<br>"
                f"Std. Deviation: {user_x:.2f}%<br>"
                f"Weights: DHG {user_weights['DHG']*100:.1f}% | "
                f"BMP {user_weights['BMP']*100:.1f}% | "
                f"GMD {user_weights['GMD']*100:.1f}%"
                "<extra></extra>"
            ),
        )
    )

    # 5. Target Return of 11% dashed horizontal reference line
    fig.add_hline(
        y=target_pct,
        line_dash="dash",
        line_color="#DC2626",
        line_width=1.5,
        annotation_text=f"Target Return ({target_pct:.1f}%)",
        annotation_position="top right",
        annotation_font=dict(size=10.5, color="#DC2626"),
    )

    # Data-driven axis scaling with proportional padding (never forced to 0-100%)
    x_min_raw, x_max_raw = min(all_x), max(all_x)
    y_min_raw, y_max_raw = min(all_y), max(all_y)
    x_span = max(x_max_raw - x_min_raw, 2.5)
    y_span = max(y_max_raw - y_min_raw, 4.0)

    x_range = [max(0.0, x_min_raw - 0.14 * x_span), x_max_raw + 0.16 * x_span]
    y_range = [y_min_raw - 0.14 * y_span, y_max_raw + 0.16 * y_span]

    fig.update_layout(
        title=dict(
            text="1. Markowitz Efficient Frontier (Risk–Return Trade-Off)",
            font=dict(size=14, color="#0F172A"),
            x=0.0,
            xanchor="left",
            y=0.98,
            yanchor="top",
        ),
        xaxis=dict(
            title=dict(
                text="Annualized Standard Deviation (%)",
                font=dict(size=11.5, color="#334155"),
                standoff=8,
            ),
            range=x_range,
            tickformat=".1f",
            ticksuffix="%",
            tickfont=dict(size=10.5, color="#475569"),
            gridcolor="#F1F5F9",
            zeroline=False,
            automargin=True,
        ),
        yaxis=dict(
            title=dict(
                text="Expected Annualized Return (%)",
                font=dict(size=11.5, color="#334155"),
                standoff=8,
            ),
            range=y_range,
            tickformat=".1f",
            ticksuffix="%",
            tickfont=dict(size=10.5, color="#475569"),
            gridcolor="#F1F5F9",
            zeroline=False,
            automargin=True,
        ),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0.0,
            font=dict(size=10.5, color="#1E293B"),
            itemwidth=30,
            bgcolor="rgba(255,255,255,0.9)",
        ),
        height=380,
        margin=dict(l=64, r=26, t=88, b=54),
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
            font=dict(size=14, color="#0F172A"),
            x=0.0,
            y=0.98,
            yanchor="top",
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
            y=-0.10,
            xanchor="center",
            x=0.5,
            font=dict(size=1
