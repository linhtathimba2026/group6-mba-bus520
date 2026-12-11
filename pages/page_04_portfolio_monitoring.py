"""Page 04 – PORTFOLIO MONITORING: Live valuation, stop-loss, benchmark, 4 ratios & scenarios."""

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from data_loader import (
    compute_performance_ratios,
    load_five_year_history,
    load_monitoring_and_scenarios,
)
from portfolio_config import (
    APPROVED_ALLOCATION_VND,
    APPROVED_WEIGHTS,
    ASSET_COLORS,
    COLORS,
    HORIZON_YEARS,
    INITIAL_CAPITAL_VND,
    RISK_FREE_RATE_ANNUAL,
    STOP_LOSS_THRESHOLDS,
    TICKERS,
    format_pct,
    format_vnd,
    format_vnd_bn,
)
from ui_components import (
    apply_plotly_theme,
    render_approved_allocation_strip,
    render_kpi_card,
    render_section_header,
)


def render() -> None:
    """Render Page 04 – PORTFOLIO MONITORING."""
    render_section_header("04 – Portfolio Monitoring, Risk Ratios & Scenario Analysis")
    render_approved_allocation_strip()

    mon = load_monitoring_and_scenarios()
    df_stop = mon["df_stop"]
    df_bench = mon["df_bench"]
    shares = mon["shares"]
    residual_cash = mon["residual_cash"]
    df_5y, _ = load_five_year_history()

    # Latest mark-to-market snapshot
    latest = df_stop.iloc[-1]
    latest_date_str = latest["DATE"].strftime("%d/%m/%Y")
    latest_val = float(latest["Portfolio_Value_VND"])
    latest_pnl = float(latest["Portfolio_PnL_VND"])
    latest_ret = float(latest["Portfolio_Cum_Return"])

    # Compute 5-year standardized risk-adjusted ratios using APPROVED_WEIGHTS (58.7%/23.2%/18.1%)
    ratios_5y = compute_performance_ratios(df_5y)

    # Top Monitoring KPI Row
    k1, k2, k3, k4 = st.columns(4, gap="medium")
    with k1:
        render_kpi_card(
            f"Portfolio Value ({latest_date_str})",
            format_vnd_bn(latest_val),
            f"P&L: {latest_pnl:+,.0f} VND ({latest_ret * 100:+.1f}%)",
            "navy",
        )
    with k2:
        render_kpi_card(
            "Sharpe Ratio (5Y)",
            f"{ratios_5y['sharpe_p']:.3f}",
            f"VN-Index: {ratios_5y['sharpe_m']:.3f} | Rf: {format_pct(RISK_FREE_RATE_ANNUAL)}",
            "sage",
        )
    with k3:
        render_kpi_card(
            "Jensen's Alpha (5Y)",
            f"{ratios_5y['jensens_alpha'] * 100:+.1f}%",
            f"Portfolio Beta: {ratios_5y['beta_p']:.3f}",
            "sage",
        )
    with k4:
        render_kpi_card(
            "Information Ratio (5Y)",
            f"{ratios_5y['info_ratio']:.3f}",
            f"Treynor: {ratios_5y['treynor_p']:.3f} | TE: {format_pct(ratios_5y['ann_te'])}",
            "",
        )

    tab_perf, tab_stoploss, tab_ratios, tab_scenarios = st.tabs(
        [
            "Portfolio Value & Benchmark Comparison",
            "Stop-Loss & Drift Monitoring",
            "4 Risk-Adjusted Ratios (5Y)",
            "5-Year Scenario Analysis (2026–2031)",
        ]
    )

    # --------------------------------------------------------------------------
    # TAB 1: PORTFOLIO VALUE & BENCHMARK COMPARISON
    # --------------------------------------------------------------------------
    with tab_perf:
        col_a, col_b = st.columns(2, gap="large")

        with col_a:
            fig_val = go.Figure()
            fig_val.add_trace(
                go.Scatter(
                    x=df_stop["DATE"],
                    y=df_stop["Portfolio_Value_VND"] / 1e9,
                    mode="lines+markers",
                    name="Portfolio Value (VND Bn)",
                    line=dict(color=COLORS["navy_blue"], width=2.5),
                    marker=dict(size=5, color=COLORS["terracotta"]),
                )
            )
            fig_val.add_hline(
                y=INITIAL_CAPITAL_VND / 1e9,
                line_dash="dash",
                line_color=COLORS["terracotta"],
                annotation_text="Initial Capital (VND 5.000B)",
            )
            apply_plotly_theme(fig_val, title="Daily Mark-to-Market Portfolio Value (VND Billion)", height=360)
            fig_val.update_yaxes(title_text="Portfolio Value (VND Bn)")
            st.plotly_chart(fig_val, use_container_width=True)

        with col_b:
            fig_bm = go.Figure()
            fig_bm.add_trace(
                go.Scatter(
                    x=df_bench["Date"],
                    y=df_bench["Portfolio_100"],
                    mode="lines+markers",
                    name="Approved Portfolio (58.7%/23.2%/18.1%)",
                    line=dict(color=COLORS["navy_blue"], width=2.5),
                    marker=dict(size=5),
                )
            )
            fig_bm.add_trace(
                go.Scatter(
                    x=df_bench["Date"],
                    y=df_bench["VNIndex_100"],
                    mode="lines+markers",
                    name="VN-Index Benchmark",
                    line=dict(color=COLORS["sage_green"], width=2.3, dash="dot"),
                    marker=dict(size=5),
                )
            )
            apply_plotly_theme(
                fig_bm,
                title="Live Monitoring Window: Portfolio vs. VN-Index (Base 100)",
                height=360,
            )
            fig_bm.update_yaxes(title_text="Indexed Value (Base 100)")
            st.plotly_chart(fig_bm, use_container_width=True)

    # --------------------------------------------------------------------------
    # TAB 2: STOP-LOSS & WEIGHT DRIFT MONITORING
    # --------------------------------------------------------------------------
    with tab_stoploss:
        fig_sl = go.Figure()
        for t in TICKERS:
            fig_sl.add_trace(
                go.Scatter(
                    x=df_stop["DATE"],
                    y=df_stop[f"{t}_cum_chg"] * 100.0,
                    mode="lines+markers",
                    name=f"{t} Cumulative % Change",
                    line=dict(color=ASSET_COLORS[t], width=2.3),
                    marker=dict(size=5),
                )
            )
        fig_sl.add_hline(
            y=-10.0,
            line_dash="dash",
            line_color=COLORS["terracotta"],
            annotation_text="DHG / BMP Stop-Loss (-10.0%)",
        )
        fig_sl.add_hline(
            y=-15.0,
            line_dash="dot",
            line_color=COLORS["navy_blue"],
            annotation_text="GMD Stop-Loss (-15.0%)",
        )
        apply_plotly_theme(
            fig_sl,
            title="Cumulative Drawdown vs. Approved Stop-Loss Thresholds",
            height=370,
        )
        fig_sl.update_yaxes(title_text="Cumulative Change from Entry (%)")
        st.plotly_chart(fig_sl, use_container_width=True)

        # Latest Position-Level Status & Weight Drift Table
        pos_rows = []
        total_equity_now = sum(float(latest[t]) * 1000.0 * shares[t] for t in TICKERS)
        for t in TICKERS:
            entry_px = float(df_stop.loc[0, t]) * 1000.0
            curr_px = float(latest[t]) * 1000.0
            curr_val = curr_px * shares[t]
            init_val = entry_px * shares[t]
            pnl_vnd = curr_val - init_val
            cum_chg = float(latest[f"{t}_cum_chg"])
            curr_wt = curr_val / total_equity_now
            pos_rows.append(
                {
                    "Ticker": t,
                    "Approved Weight": format_pct(APPROVED_WEIGHTS[t]),
                    "Current Equity Weight": format_pct(curr_wt),
                    "Drift": f"{(curr_wt - APPROVED_WEIGHTS[t]) * 100:+.1f}%",
                    "Shares": f"{int(shares[t]):,}",
                    "Entry Price (VND)": f"{entry_px:,.0f}",
                    "Latest Price (VND)": f"{curr_px:,.0f}",
                    "Market Value (VND)": format_vnd(curr_val),
                    "Position P&L (VND)": f"{pnl_vnd:+,.0f}",
                    "Cum. Return": f"{cum_chg * 100:+.1f}%",
                    "Stop-Loss Limit": format_pct(STOP_LOSS_THRESHOLDS[t]),
                    "Status": str(latest[f"{t}_status"]),
                }
            )
        st.dataframe(pd.DataFrame(pos_rows), use_container_width=True, hide_index=True)

    # --------------------------------------------------------------------------
    # TAB 3: FOUR RISK-ADJUSTED RATIOS (SHARPE, TREYNOR, JENSEN'S ALPHA, IR)
    # --------------------------------------------------------------------------
    with tab_ratios:
        st.caption(
            "Computed over the 5-year sample (1,240 daily returns, n = 252 trading days/year, "
            "Rf = 5.5%) using standardized weights: DHG 58.7%, BMP 23.2%, GMD 18.1%."
        )
        ratio_table = pd.DataFrame(
            [
                {
                    "Metric": "Annualized Return (Rp / Rm)",
                    "Approved Portfolio": format_pct(ratios_5y["ann_rp"]),
                    "VN-Index Benchmark": format_pct(ratios_5y["ann_rm"]),
                    "Formula": "(1 + avg daily return)^252 - 1",
                },
                {
                    "Metric": "Annualized Volatility (σ)",
                    "Approved Portfolio": format_pct(ratios_5y["ann_vol_p"]),
                    "VN-Index Benchmark": format_pct(ratios_5y["ann_vol_m"]),
                    "Formula": "STDEV(daily r) × √252",
                },
                {
                    "Metric": "Portfolio Beta (β)",
                    "Approved Portfolio": f"{ratios_5y['beta_p']:.3f}",
                    "VN-Index Benchmark": "1.000",
                    "Formula": "SLOPE(Rp, Rm)",
                },
                {
                    "Metric": "Annualized Tracking Error (TE)",
                    "Approved Portfolio": format_pct(ratios_5y["ann_te"]),
                    "VN-Index Benchmark": "0.0%",
                    "Formula": "STDEV(Rp - Rm) × √252",
                },
                {
                    "Metric": "Sharpe Ratio",
                    "Approved Portfolio": f"{ratios_5y['sharpe_p']:.3f}",
                    "VN-Index Benchmark": f"{ratios_5y['sharpe_m']:.3f}",
                    "Formula": "(Rp - Rf) / σp",
                },
                {
                    "Metric": "Treynor Ratio",
                    "Approved Portfolio": f"{ratios_5y['treynor_p']:.3f}",
                    "VN-Index Benchmark": f"{ratios_5y['treynor_m']:.3f}",
                    "Formula": "(Rp - Rf) / βp",
                },
                {
                    "Metric": "Jensen's Alpha (α)",
                    "Approved Portfolio": f"{ratios_5y['jensens_alpha'] * 100:+.1f}%",
                    "VN-Index Benchmark": "0.0%",
                    "Formula": "Rp - [Rf + βp × (Rm - Rf)]",
                },
                {
                    "Metric": "Information Ratio (IR)",
                    "Approved Portfolio": f"{ratios_5y['info_ratio']:.3f}",
                    "VN-Index Benchmark": "—",
                    "Formula": "(Rp - Rm) / TE",
                },
            ]
        )
        st.dataframe(ratio_table, use_container_width=True, hide_index=True)

    # --------------------------------------------------------------------------
    # TAB 4: 5-YEAR SCENARIO ANALYSIS (2026 - 2031)
    # --------------------------------------------------------------------------
    with tab_scenarios:
        selected_scen = st.selectbox(
            "Select Macroeconomic Scenario",
            options=["Bear Case", "Base Case", "Bull Case"],
            index=1,
            key="scenario_selector",
        )

        cagr_map = mon["cagr_map"]
        port_cagr = mon["portfolio_cagrs"][selected_scen]
        vn_cagr = cagr_map["VN-INDEX"][selected_scen]

        years = list(range(2026, 2026 + HORIZON_YEARS + 1))
        proj_records = []
        for idx_yr, yr in enumerate(years):
            dhg_val = APPROVED_ALLOCATION_VND["DHG"] * ((1.0 + cagr_map["DHG"][selected_scen]) ** idx_yr)
            bmp_val = APPROVED_ALLOCATION_VND["BMP"] * ((1.0 + cagr_map["BMP"][selected_scen]) ** idx_yr)
            gmd_val = APPROVED_ALLOCATION_VND["GMD"] * ((1.0 + cagr_map["GMD"][selected_scen]) ** idx_yr)
            port_comp_val = INITIAL_CAPITAL_VND * ((1.0 + port_cagr) ** idx_yr)
            vn_val = INITIAL_CAPITAL_VND * ((1.0 + vn_cagr) ** idx_yr)
            proj_records.append(
                {
                    "Year": yr,
                    "Portfolio_Bn": port_comp_val / 1e9,
                    "VNIndex_Bn": vn_val / 1e9,
                    "DHG_Bn": dhg_val / 1e9,
                    "BMP_Bn": bmp_val / 1e9,
                    "GMD_Bn": gmd_val / 1e9,
                }
            )
        df_proj = pd.DataFrame(proj_records)

        s1, s2, s3 = st.columns(3, gap="medium")
        with s1:
            render_kpi_card(
                f"{selected_scen} Portfolio CAGR",
                format_pct(port_cagr),
                f"VN-Index CAGR: {format_pct(vn_cagr)}",
                "sage",
            )
        with s2:
            end_port_vnd = df_proj["Portfolio_Bn"].iloc[-1] * 1e9
            render_kpi_card(
                "2031 Projected Portfolio Value",
                format_vnd_bn(end_port_vnd),
                f"5Y Net Gain: +{format_vnd_bn(end_port_vnd - INITIAL_CAPITAL_VND)}",
                "navy",
            )
        with s3:
            end_vn_vnd = df_proj["VNIndex_Bn"].iloc[-1] * 1e9
            render_kpi_card(
                "2031 Projected Outperformance",
                f"+{format_vnd_bn(end_port_vnd - end_vn_vnd)}",
                f"vs. VN-Index ({format_vnd_bn(end_vn_vnd)})",
                "",
            )

        fig_scen = go.Figure()
        fig_scen.add_trace(
            go.Scatter(
                x=df_proj["Year"],
                y=df_proj["Portfolio_Bn"],
                mode="lines+markers",
                name=f"Approved Portfolio ({format_pct(port_cagr)} CAGR)",
                line=dict(color=COLORS["navy_blue"], width=3.0),
                marker=dict(size=7, color=COLORS["terracotta"]),
            )
        )
        fig_scen.add_trace(
            go.Scatter(
                x=df_proj["Year"],
                y=df_proj["VNIndex_Bn"],
                mode="lines+markers",
                name=f"VN-Index ({format_pct(vn_cagr)} CAGR)",
                line=dict(color=COLORS["sage_green"], width=2.4, dash="dash"),
                marker=dict(size=6),
            )
        )
        apply_plotly_theme(
            fig_scen,
            title=f"5-Year Wealth Projection (2026–2031) — {selected_scen}",
            height=360,
        )
        fig_scen.update_yaxes(title_text="Projected Value (VND Billion)")
        fig_scen.update_xaxes(dtick=1)
        st.plotly_chart(fig_scen, use_container_width=True)

        # Formatted Projection Table
        fmt_proj = pd.DataFrame(
            {
                "Year": df_proj["Year"],
                "Portfolio (VND)": df_proj["Portfolio_Bn"].map(lambda x: format_vnd(x * 1e9)),
                "VN-Index (VND)": df_proj["VNIndex_Bn"].map(lambda x: format_vnd(x * 1e9)),
                "DHG 58.7% (VND)": df_proj["DHG_Bn"].map(lambda x: format_vnd(x * 1e9)),
                "BMP 23.2% (VND)": df_proj["BMP_Bn"].map(lambda x: format_vnd(x * 1e9)),
                "GMD 18.1% (VND)": df_proj["GMD_Bn"].map(lambda x: format_vnd(x * 1e9)),
            }
        )
        st.dataframe(fmt_proj, use_container_width=True, hide_index=True)
