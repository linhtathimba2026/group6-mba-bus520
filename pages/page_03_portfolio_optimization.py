"""Section 03 – Interactive Markowitz Portfolio Optimization.

Single Source of Truth: DHG_BMP_GMD_Markowitz_PV.xlsx ('Efficient Frontier' sheet).
Implements interactive weight adjustments (DHG + BMP + GMD = 100%), dynamic
recalculation of Expected Return, Portfolio Variance, Portfolio Standard Deviation,
VND 5 billion Capital Allocation, Present Value / Portfolio Value using the
workbook's exact discount-rate formula, and interactive visualizations.
"""

from typing import Any, Dict, List
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from data_loader import load_markowitz_frontier

STOCK_META: List[Dict[str, str]] = [
    {
        "ticker": "DHG",
        "sector": "Healthcare & Pharmaceuticals",
        "label": "DHG – Healthcare & Pharmaceuticals",
        "color": "#1B4F72",
    },
    {
        "ticker": "BMP",
        "sector": "Construction Materials",
        "label": "BMP – Construction Materials",
        "color": "#D68910",
    },
    {
        "ticker": "GMD",
        "sector": "Logistics",
        "label": "GMD – Logistics",
        "color": "#16A085",
    },
]

DEFAULT_WEIGHTS_PCT: Dict[str, float] = {
    "DHG": 58.7,
    "BMP": 23.2,
    "GMD": 18.1,
}


def _compute_portfolio_metrics(
    weights: Dict[str, float],
    mu_vec: np.ndarray,
    cov_mat_daily: np.ndarray,
    trading_days: int,
    initial_capital_bn: float,
    horizon_years: int,
    required_return: float,
) -> Dict[str, float]:
    """Recompute portfolio metrics using exact Efficient Frontier formulas."""
    w = np.array([weights["DHG"], weights["BMP"], weights["GMD"]], dtype=float)
    expected_return = float(w @ mu_vec)
    daily_variance = float(w @ cov_mat_daily @ w)
    annual_variance = daily_variance * float(trading_days)
    annual_std_dev = float(np.sqrt(max(annual_variance, 0.0)))

    # Workbook formula (col U): =W3 * ((1 + E(Rp)) / (1 + W5))^W4
    pv_bn = initial_capital_bn * (
        ((1.0 + expected_return) / (1.0 + required_return)) ** horizon_years
    )
    fv_bn = initial_capital_bn * ((1.0 + expected_return) ** horizon_years)

    return {
        "expected_return": expected_return,
        "daily_variance": daily_variance,
        "annual_variance": annual_variance,
        "annual_std_dev": annual_std_dev,
        "pv_bn": pv_bn,
        "fv_bn": fv_bn,
    }


def _init_session_state(default_req_return_pct: float, default_horizon: int) -> None:
    """Initialize interactive weights and valuation assumption states."""
    if "sec03_w_dhg" not in st.session_state:
        st.session_state["sec03_w_dhg"] = DEFAULT_WEIGHTS_PCT["DHG"]
    if "sec03_w_bmp" not in st.session_state:
        st.session_state["sec03_w_bmp"] = DEFAULT_WEIGHTS_PCT["BMP"]
    if "sec03_w_gmd" not in st.session_state:
        st.session_state["sec03_w_gmd"] = DEFAULT_WEIGHTS_PCT["GMD"]
    if "sec03_req_return_pct" not in st.session_state:
        st.session_state["sec03_req_return_pct"] = round(default_req_return_pct, 2)
    if "sec03_horizon_years" not in st.session_state:
        st.session_state["sec03_horizon_years"] = int(default_horizon)


def _sync_from_dhg() -> None:
    """Keep DHG + BMP + GMD = 100.0% when DHG slider changes."""
    dhg = round(float(np.clip(st.session_state["sec03_w_dhg"], 0.0, 100.0)), 1)
    bmp = round(float(st.session_state["sec03_w_bmp"]), 1)
    if dhg + bmp > 100.0:
        bmp = round(100.0 - dhg, 1)
    gmd = round(100.0 - dhg - bmp, 1)
    st.session_state["sec03_w_dhg"] = dhg
    st.session_state["sec03_w_bmp"] = bmp
    st.session_state["sec03_w_gmd"] = gmd


def _sync_from_bmp() -> None:
    """Keep DHG + BMP + GMD = 100.0% when BMP slider changes."""
    bmp = round(float(np.clip(st.session_state["sec03_w_bmp"], 0.0, 100.0)), 1)
    dhg = round(float(st.session_state["sec03_w_dhg"]), 1)
    if dhg + bmp > 100.0:
        dhg = round(100.0 - bmp, 1)
    gmd = round(100.0 - dhg - bmp, 1)
    st.session_state["sec03_w_dhg"] = dhg
    st.session_state["sec03_w_bmp"] = bmp
    st.session_state["sec03_w_gmd"] = gmd


def _sync_from_gmd() -> None:
    """Keep DHG + BMP + GMD = 100.0% when GMD slider changes."""
    gmd = round(float(np.clip(st.session_state["sec03_w_gmd"], 0.0, 100.0)), 1)
    dhg = round(float(st.session_state["sec03_w_dhg"]), 1)
    if dhg + gmd > 100.0:
        dhg = round(100.0 - gmd, 1)
    bmp = round(100.0 - dhg - gmd, 1)
    st.session_state["sec03_w_dhg"] = dhg
    st.session_state["sec03_w_bmp"] = bmp
    st.session_state["sec03_w_gmd"] = gmd


def _reset_to_original(default_req_return_pct: float, default_horizon: int) -> None:
    """Restore the Original Selected Moderate-Risk Portfolio and workbook defaults."""
    st.session_state["sec03_w_dhg"] = DEFAULT_WEIGHTS_PCT["DHG"]
    st.session_state["sec03_w_bmp"] = DEFAULT_WEIGHTS_PCT["BMP"]
    st.session_state["sec03_w_gmd"] = DEFAULT_WEIGHTS_PCT["GMD"]
    st.session_state["sec03_req_return_pct"] = round(default_req_return_pct, 2)
    st.session_state["sec03_horizon_years"] = int(default_horizon)


def render() -> None:
    """Render Section 03 – Interactive Markowitz Portfolio Optimization."""
    data = load_markowitz_frontier()

    init_cap_bn: float = float(data["initial_capital_bn"])  # VND 5.0 billion (W3)
    wb_horizon_years: int = int(data["horizon_years"])  # 5 years (W4)
    wb_req_return: float = float(data["required_return"])  # 11.0% (W5)
    trading_days: int = int(data["trading_days"])  # 252 (M1)

    mu_vec = np.array(
        [
            data["asset_expected_returns"]["DHG"],
            data["asset_expected_returns"]["BMP"],
            data["asset_expected_returns"]["GMD"],
        ],
        dtype=float,
    )
    cov_mat_daily = np.array(data["cov_matrix_daily"], dtype=float)
    df_sim: pd.DataFrame = data["df_sim"]

    _init_session_state(wb_req_return * 100.0, wb_horizon_years)

    st.header("Section 03 – Interactive Markowitz Portfolio Optimization")
    st.caption(
        f"Source of Truth: {data['source_file']} ('{data['sheet_name']}' worksheet) | "
        f"n = {trading_days} trading days/year"
    )

    # -------------------------------------------------------------------------
    # 1. INVESTMENT INFORMATION
    # -------------------------------------------------------------------------
    st.subheader("1. Investment Information")
    info_df = pd.DataFrame(
        [
            {
                "Parameter": "Initial Capital",
                "Value": f"VND {init_cap_bn:,.2f} billion (VND {init_cap_bn * 1e9:,.0f})",
                "Parameter ": "Selected Stocks",
                "Value ": "DHG, BMP, GMD",
            },
            {
                "Parameter": "Investment Horizon",
                "Value": f"{wb_horizon_years} years",
                "Parameter ": "Provisional Target Annualized Return",
                "Value ": f"{wb_req_return * 100:.2f}%",
            },
            {
                "Parameter": "Risk Tolerance",
                "Value": "Moderate",
                "Parameter ": "Asset Expected Returns (Workbook M3:O3)",
                "Value ": (
                    f"DHG: {mu_vec[0] * 100:.2f}% | "
                    f"BMP: {mu_vec[1] * 100:.2f}% | "
                    f"GMD: {mu_vec[2] * 100:.2f}%"
                ),
            },
        ]
    )
    st.dataframe(info_df, use_container_width=True, hide_index=True)

    # -------------------------------------------------------------------------
    # 2. INTERACTIVE PORTFOLIO WEIGHT ADJUSTMENT
    # -------------------------------------------------------------------------
    st.subheader("2. Interactive Portfolio Weight Adjustment")
    ctrl_col1, ctrl_col2 = st.columns([3, 1])
    with ctrl_col1:
        st.markdown(
            "Adjust weights for **DHG**, **BMP**, and **GMD**. "
            "Weights automatically rebalance so that **DHG + BMP + GMD = 100.0%**."
        )
    with ctrl_col2:
        st.button(
            "Reset to Original Portfolio",
            on_click=_reset_to_original,
            args=(wb_req_return * 100.0, wb_horizon_years),
            use_container_width=True,
        )

    w_col1, w_col2, w_col3 = st.columns(3)
    with w_col1:
        st.slider(
            "DHG – Healthcare & Pharmaceuticals (%)",
            min_value=0.0,
            max_value=100.0,
            step=0.1,
            key="sec03_w_dhg",
            on_change=_sync_from_dhg,
        )
    with w_col2:
        st.slider(
            "BMP – Construction Materials (%)",
            min_value=0.0,
            max_value=100.0,
            step=0.1,
            key="sec03_w_bmp",
            on_change=_sync_from_bmp,
        )
    with w_col3:
        st.slider(
            "GMD – Logistics (%)",
            min_value=0.0,
            max_value=100.0,
            step=0.1,
            key="sec03_w_gmd",
            on_change=_sync_from_gmd,
        )

    user_weights_pct = {
        "DHG": round(float(st.session_state["sec03_w_dhg"]), 1),
        "BMP": round(float(st.session_state["sec03_w_bmp"]), 1),
        "GMD": round(float(st.session_state["sec03_w_gmd"]), 1),
    }
    total_weight_pct = round(sum(user_weights_pct.values()), 1)

    user_weights = {k: v / 100.0 for k, v in user_weights_pct.items()}
    orig_weights = {k: v / 100.0 for k, v in DEFAULT_WEIGHTS_PCT.items()}

    # Active valuation assumptions (workbook defaults W4 = 5 yrs, W5 = 11%)
    active_req_return = float(st.session_state["sec03_req_return_pct"]) / 100.0
    active_horizon = int(st.session_state["sec03_horizon_years"])

    # -------------------------------------------------------------------------
    # 3. DYNAMIC PORTFOLIO CALCULATIONS
    # -------------------------------------------------------------------------
    orig_wb_metrics = _compute_portfolio_metrics(
        weights=orig_weights,
        mu_vec=mu_vec,
        cov_mat_daily=cov_mat_daily,
        trading_days=trading_days,
        initial_capital_bn=init_cap_bn,
        horizon_years=wb_horizon_years,
        required_return=wb_req_return,
    )
    user_wb_metrics = _compute_portfolio_metrics(
        weights=user_weights,
        mu_vec=mu_vec,
        cov_mat_daily=cov_mat_daily,
        trading_days=trading_days,
        initial_capital_bn=init_cap_bn,
        horizon_years=wb_horizon_years,
        required_return=wb_req_return,
    )

    # -------------------------------------------------------------------------
    # 4. PORTFOLIO COMPARISON (ORIGINAL BENCHMARK VS. USER-ADJUSTED)
    # -------------------------------------------------------------------------
    st.subheader("3. Portfolio Comparison: Original Markowitz Selected vs. User-Adjusted")
    comparison_df = pd.DataFrame(
        [
            {
                "Metric": "DHG Weight",
                "Original Portfolio": f"{DEFAULT_WEIGHTS_PCT['DHG']:.1f}%",
                "User-Adjusted Portfolio": f"{user_weights_pct['DHG']:.1f}%",
            },
            {
                "Metric": "BMP Weight",
                "Original Portfolio": f"{DEFAULT_WEIGHTS_PCT['BMP']:.1f}%",
                "User-Adjusted Portfolio": f"{user_weights_pct['BMP']:.1f}%",
            },
            {
                "Metric": "GMD Weight",
                "Original Portfolio": f"{DEFAULT_WEIGHTS_PCT['GMD']:.1f}%",
                "User-Adjusted Portfolio": f"{user_weights_pct['GMD']:.1f}%",
            },
            {
                "Metric": "Total Allocation",
                "Original Portfolio": "100.0%",
                "User-Adjusted Portfolio": f"{total_weight_pct:.1f}%",
            },
            {
                "Metric": "Expected Return (Annualized)",
                "Original Portfolio": f"{orig_wb_metrics['expected_return'] * 100:.2f}%",
                "User-Adjusted Portfolio": f"{user_wb_metrics['expected_return'] * 100:.2f}%",
            },
            {
                "Metric": "Portfolio Variance (Annualized)",
                "Original Portfolio": f"{orig_wb_metrics['annual_variance'] * 100:.2f}%",
                "User-Adjusted Portfolio": f"{user_wb_metrics['annual_variance'] * 100:.2f}%",
            },
            {
                "Metric": "Standard Deviation (Annualized)",
                "Original Portfolio": f"{orig_wb_metrics['annual_std_dev'] * 100:.2f}%",
                "User-Adjusted Portfolio": f"{user_wb_metrics['annual_std_dev'] * 100:.2f}%",
            },
            {
                "Metric": f"Present Value at {wb_req_return * 100:.0f}% Discount Rate (VND bn)",
                "Original Portfolio": f"VND {orig_wb_metrics['pv_bn']:,.2f} billion",
                "User-Adjusted Portfolio": f"VND {user_wb_metrics['pv_bn']:,.2f} billion",
            },
            {
                "Metric": f"Projected Portfolio Value at Year {wb_horizon_years} (VND bn)",
                "Original Portfolio": f"VND {orig_wb_metrics['fv_bn']:,.2f} billion",
                "User-Adjusted Portfolio": f"VND {user_wb_metrics['fv_bn']:,.2f} billion",
            },
        ]
    )
    st.dataframe(comparison_df, use_container_width=True, hide_index=True)

    # -------------------------------------------------------------------------
    # 5. INVESTMENT ALLOCATION (VND 5 BILLION)
    # -------------------------------------------------------------------------
    st.subheader("4. Investment Allocation (Initial Capital: VND 5 Billion)")
    alloc_rows = []
    for meta in STOCK_META:
        t = meta["ticker"]
        w_pct = user_weights_pct[t]
        amt_bn = (w_pct / 100.0) * init_cap_bn
        amt_vnd = amt_bn * 1e9
        alloc_rows.append(
            {
                "Stock": f"{t} ({meta['sector']})",
                "Weight": f"{w_pct:.1f}%",
                "Investment Amount (VND billion)": f"VND {amt_bn:,.3f} billion",
                "Investment Amount (VND)": f"VND {amt_vnd:,.0f}",
            }
        )
    alloc_rows.append(
        {
            "Stock": "Total",
            "Weight": f"{total_weight_pct:.1f}%",
            "Investment Amount (VND billion)": f"VND {init_cap_bn:,.3f} billion",
            "Investment Amount (VND)": f"VND {init_cap_bn * 1e9:,.0f}",
        }
    )
    st.dataframe(pd.DataFrame(alloc_rows), use_container_width=True, hide_index=True)

    # -------------------------------------------------------------------------
    # 6. PORTFOLIO VISUALIZATIONS
    # -------------------------------------------------------------------------
    st.subheader("5. Portfolio Visualizations")

    viz_row1_col1, viz_row1_col2 = st.columns(2)

    # Chart 1: Portfolio Allocation Pie Chart
    with viz_row1_col1:
        pie_labels = [m["label"] for m in STOCK_META]
        pie_values = [user_weights_pct[m["ticker"]] for m in STOCK_META]
        pie_colors = [m["color"] for m in STOCK_META]
        pie_custom = [
            f"VND {(user_weights_pct[m['ticker']] / 100.0) * init_cap_bn:,.3f} bn"
            for m in STOCK_META
        ]

        fig_pie = go.Figure(
            data=[
                go.Pie(
                    labels=pie_labels,
                    values=pie_values,
                    hole=0.38,
                    marker=dict(colors=pie_colors, line=dict(color="#FFFFFF", width=2)),
                    textinfo="label+percent",
                    customdata=pie_custom,
                    hovertemplate=(
                        "<b>%{label}</b><br>"
                        "Weight: %{value:.1f}%<br>"
                        "Allocation: %{customdata}<extra></extra>"
                    ),
                )
            ]
        )
        fig_pie.update_layout(
            title="User-Adjusted Portfolio Allocation (VND 5 Billion)",
            height=410,
            margin=dict(l=20, r=20, t=55, b=20),
            legend=dict(orientation="h", yanchor="bottom", y=-0.22, xanchor="center", x=0.5),
        )
        st.plotly_chart(fig_pie, use_container_width=True)

    # Chart 2: Expected Return vs. Standard Deviation (Efficient Frontier)
    with viz_row1_col2:
        fig_ef = go.Figure()

        # Monte Carlo portfolios from workbook (cols S, T, U)
        fig_ef.add_trace(
            go.Scatter(
                x=df_sim["Volatility"] * 100.0,
                y=df_sim["Expected_Return"] * 100.0,
                mode="markers",
                name="Simulated Portfolios (1,230)",
                marker=dict(
                    size=5,
                    color=df_sim["PV_at_11pct_Bn"],
                    colorscale="Viridis",
                    opacity=0.65,
                    colorbar=dict(title="PV @ 11%<br>(VND bn)", thickness=12),
                ),
                customdata=np.stack(
                    [
                        df_sim["Weight_DHG"] * 100.0,
                        df_sim["Weight_BMP"] * 100.0,
                        df_sim["Weight_GMD"] * 100.0,
                        df_sim["PV_at_11pct_Bn"],
                    ],
                    axis=-1,
                ),
                hovertemplate=(
                    "Std. Dev.: %{x:.2f}%<br>"
                    "Expected Return: %{y:.2f}%<br>"
                    "Weights (DHG/BMP/GMD): %{customdata[0]:.1f}% / %{customdata[1]:.1f}% / %{customdata[2]:.1f}%<br>"
                    "PV at 11%: VND %{customdata[3]:.2f} bn<extra></extra>"
                ),
            )
        )

        # Individual assets (workbook M3:O4)
        asset_vols = [
            data["asset_annual_std"]["DHG"] * 100.0,
            data["asset_annual_std"]["BMP"] * 100.0,
            data["asset_annual_std"]["GMD"] * 100.0,
        ]
        asset_rets = [r * 100.0 for r in mu_vec]
        fig_ef.add_trace(
            go.Scatter(
                x=asset_vols,
                y=asset_rets,
                mode="markers+text",
                name="Individual Stocks",
                text=["DHG", "BMP", "GMD"],
                textposition="top center",
                marker=dict(size=10, color="#34495E", symbol="diamond"),
                hovertemplate=(
                    "<b>%{text}</b><br>"
                    "Std. Dev.: %{x:.2f}%<br>"
                    "Expected Return: %{y:.2f}%<extra></extra>"
                ),
            )
        )

        # Original Selected Portfolio (Benchmark)
        fig_ef.add_trace(
            go.Scatter(
                x=[orig_wb_metrics["annual_std_dev"] * 100.0],
                y=[orig_wb_metrics["expected_return"] * 100.0],
                mode="markers+text",
                name="Original Selected Portfolio",
                text=["Original"],
                textposition="bottom right",
                marker=dict(size=14, color="#1B4F72", symbol="star"),
                hovertemplate=(
                    "<b>Original Selected Portfolio</b><br>"
                    "Weights: 58.7% / 23.2% / 18.1%<br>"
                    "Std. Dev.: %{x:.2f}%<br>"
                    "Expected Return: %{y:.2f}%<extra></extra>"
                ),
            )
        )

        # User-Adjusted Portfolio (Dynamic)
        fig_ef.add_trace(
            go.Scatter(
                x=[user_wb_metrics["annual_std_dev"] * 100.0],
                y=[user_wb_metrics["expected_return"] * 100.0],
                mode="markers+text",
                name="User-Adjusted Portfolio",
                text=["User-Adjusted"],
                textposition="top left",
                marker=dict(
                    size=14,
                    color="#E74C3C",
                    symbol="circle",
                    line=dict(color="#FFFFFF", width=2),
                ),
                hovertemplate=(
                    "<b>User-Adjusted Portfolio</b><br>"
                    f"Weights: {user_weights_pct['DHG']:.1f}% / {user_weights_pct['BMP']:.1f}% / {user_weights_pct['GMD']:.1f}%<br>"
                    "Std. Dev.: %{x:.2f}%<br>"
                    "Expected Return: %{y:.2f}%<extra></extra>"
                ),
            )
        )

        fig_ef.update_layout(
            title="Expected Return vs. Standard Deviation (Efficient Frontier)",
            xaxis_title="Portfolio Standard Deviation (Annualized, %)",
            yaxis_title="Expected Portfolio Return (Annualized, %)",
            height=410,
            margin=dict(l=20, r=20, t=55, b=20),
            legend=dict(orientation="h", yanchor="bottom", y=-0.28, xanchor="center", x=0.5),
        )
        st.plotly_chart(fig_ef, use_container_width=True)

    viz_row2_col1, viz_row2_col2 = st.columns(2)

    # Chart 3: Original Portfolio vs. User-Adjusted Portfolio Comparison
    with viz_row2_col1:
        comp_categories = [
            "DHG Weight",
            "BMP Weight",
            "GMD Weight",
            "Expected Return",
            "Portfolio Variance",
            "Std. Deviation",
        ]
        orig_comp_vals = [
            DEFAULT_WEIGHTS_PCT["DHG"],
            DEFAULT_WEIGHTS_PCT["BMP"],
            DEFAULT_WEIGHTS_PCT["GMD"],
            orig_wb_metrics["expected_return"] * 100.0,
            orig_wb_metrics["annual_variance"] * 100.0,
            orig_wb_metrics["annual_std_dev"] * 100.0,
        ]
        user_comp_vals = [
            user_weights_pct["DHG"],
            user_weights_pct["BMP"],
            user_weights_pct["GMD"],
            user_wb_metrics["expected_return"] * 100.0,
            user_wb_metrics["annual_variance"] * 100.0,
            user_wb_metrics["annual_std_dev"] * 100.0,
        ]

        fig_comp = go.Figure()
        fig_comp.add_trace(
            go.Bar(
                name="Original Portfolio",
                x=comp_categories,
                y=orig_comp_vals,
                marker_color="#1B4F72",
                text=[f"{v:.2f}%" for v in orig_comp_vals],
                textposition="outside",
            )
        )
        fig_comp.add_trace(
            go.Bar(
                name="User-Adjusted Portfolio",
                x=comp_categories,
                y=user_comp_vals,
                marker_color="#D68910",
                text=[f"{v:.2f}%" for v in user_comp_vals],
                textposition="outside",
            )
        )
        max_y_comp = max(orig_comp_vals + user_comp_vals) * 1.18
        fig_comp.update_layout(
            title="Original Portfolio vs. User-Adjusted Portfolio (%)",
            barmode="group",
            yaxis=dict(title="Percentage (%)", range=[0, max_y_comp]),
            height=410,
            margin=dict(l=20, r=20, t=55, b=20),
            legend=dict(orientation="h", yanchor="bottom", y=-0.25, xanchor="center", x=0.5),
        )
        st.plotly_chart(fig_comp, use_container_width=True)

    # Chart 4: Portfolio Value / Present Value Comparison
    with viz_row2_col2:
        val_categories = [
            "Initial Capital",
            f"Present Value (@ {wb_req_return * 100:.0f}% Discount Rate)",
            f"Projected Portfolio Value (Year {wb_horizon_years})",
        ]
        orig_val_bars = [
            init_cap_bn,
            orig_wb_metrics["pv_bn"],
            orig_wb_metrics["fv_bn"],
        ]
        user_val_bars = [
            init_cap_bn,
            user_wb_metrics["pv_bn"],
            user_wb_metrics["fv_bn"],
        ]

        fig_pv = go.Figure()
        fig_pv.add_trace(
            go.Bar(
                name="Original Portfolio",
                x=val_categories,
                y=orig_val_bars,
                marker_color="#1B4F72",
                text=[f"VND {v:.2f} bn" for v in orig_val_bars],
                textposition="outside",
            )
        )
        fig_pv.add_trace(
            go.Bar(
                name="User-Adjusted Portfolio",
                x=val_categories,
                y=user_val_bars,
                marker_color="#16A085",
                text=[f"VND {v:.2f} bn" for v in user_val_bars],
                textposition="outside",
            )
        )
        max_y_pv = max(orig_val_bars + user_val_bars) * 1.18
        fig_pv.update_layout(
            title="Portfolio Value & Present Value Comparison (VND Billion)",
            barmode="group",
            yaxis=dict(title="VND Billion", range=[0, max_y_pv]),
            height=410,
            margin=dict(l=20, r=20, t=55, b=20),
            legend=dict(orientation="h", yanchor="bottom", y=-0.25, xanchor="center", x=0.5),
        )
        st.plotly_chart(fig_pv, use_container_width=True)

    # -------------------------------------------------------------------------
    # 7. SCENARIO / VALUATION ASSUMPTION SENSITIVITY (WORKBOOK INPUTS ONLY)
    # -------------------------------------------------------------------------
    st.subheader("6. Workbook Valuation & Scenario Assumptions")
    st.info(
        "Workbook Scope Note: DHG_BMP_GMD_Markowitz_PV.xlsx ('Efficient Frontier') "
        "defines valuation inputs—Initial Capital = VND 5 billion (cell W3), "
        "Investment Horizon = 5 years (cell W4), and Required Return / Discount Rate = 11% "
        "(cell W5)—alongside 1,230 simulated portfolio outcomes, and does not include "
        "separate Bear, Base, or Bull scenario tables. Adjust the existing workbook "
        "valuation inputs below to test Present Value and Projected Portfolio Value sensitivity."
    )

    scen_col1, scen_col2 = st.columns(2)
    with scen_col1:
        st.slider(
            "Required Return / Discount Rate (%, Workbook Cell W5 = 11.0%)",
            min_value=1.0,
            max_value=30.0,
            step=0.5,
            key="sec03_req_return_pct",
        )
    with scen_col2:
        st.slider(
            "Investment Horizon (Years, Workbook Cell W4 = 5)",
            min_value=1,
            max_value=15,
            step=1,
            key="sec03_horizon_years",
        )

    orig_sens = _compute_portfolio_metrics(
        weights=orig_weights,
        mu_vec=mu_vec,
        cov_mat_daily=cov_mat_daily,
        trading_days=trading_days,
        initial_capital_bn=init_cap_bn,
        horizon_years=active_horizon,
        required_return=active_req_return,
    )
    user_sens = _compute_portfolio_metrics(
        weights=user_weights,
        mu_vec=mu_vec,
        cov_mat_daily=cov_mat_daily,
        trading_days=trading_days,
        initial_capital_bn=init_cap_bn,
        horizon_years=active_horizon,
        required_return=active_req_return,
    )

    # Present the workbook's exact valuation output across the selected inputs
    # plus the workbook's simulated PV distribution bounds (min, median, max from col U)
    pv_sim_min = float(df_sim["PV_at_11pct_Bn"].min())
    pv_sim_med = float(df_sim["PV_at_11pct_Bn"].median())
    pv_sim_max = float(df_sim["PV_at_11pct_Bn"].max())

    val_sens_df = pd.DataFrame(
        [
            {
                "Valuation Case (Workbook Formula)": (
                    f"Active Inputs (Horizon = {active_horizon} yrs, "
                    f"Discount Rate = {active_req_return * 100:.1f}%)"
                ),
                "Original Portfolio PV": f"VND {orig_sens['pv_bn']:,.2f} billion",
                "User-Adjusted Portfolio PV": f"VND {user_sens['pv_bn']:,.2f} billion",
                "Original Projected Value": f"VND {orig_sens['fv_bn']:,.2f} billion",
                "User-Adjusted Projected Value": f"VND {user_sens['fv_bn']:,.2f} billion",
            },
            {
                "Valuation Case (Workbook Formula)": (
                    f"Workbook Baseline (W4 = {wb_horizon_years} yrs, "
                    f"W5 = {wb_req_return * 100:.1f}%)"
                ),
                "Original Portfolio PV": f"VND {orig_wb_metrics['pv_bn']:,.2f} billion",
                "User-Adjusted Portfolio PV": f"VND {user_wb_metrics['pv_bn']:,.2f} billion",
                "Original Projected Value": f"VND {orig_wb_metrics['fv_bn']:,.2f} billion",
                "User-Adjusted Projected Value": f"VND {user_wb_metrics['fv_bn']:,.2f} billion",
            },
            {
                "Valuation Case (Workbook Formula)": (
                    "Workbook 1,230 Simulations Reference (Col U: Low / Median / High PV @ 11%)"
                ),
                "Original Portfolio PV": (
                    f"Low: {pv_sim_min:.2f} | Med: {pv_sim_med:.2f} | High: {pv_sim_max:.2f} bn"
                ),
                "User-Adjusted Portfolio PV": (
                    f"Current User PV @ 11%: VND {user_wb_metrics['pv_bn']:,.2f} billion"
                ),
                "Original Projected Value": "Formula: W3 × (1 + E(Rp))^W4",
                "User-Adjusted Projected Value": "Formula: W3 × ((1 + E(Rp)) / (1 + W5))^W4",
            },
        ]
    )
    st.dataframe(val_sens_df, use_container_width=True, hide_index=True)


show = render
main = render

if __name__ in {"__main__", "__page__"}:
    render()
