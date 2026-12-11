"""Section 04 – Portfolio Monitoring, Risk Ratios & Scenario Analysis.

Tracks approved portfolio performance against VN-Index (26 Oct 2026 – 04 Dec 2026),
stop-loss calibration and weight drift status, standardized risk-adjusted performance
ratios (Sharpe, Jensen's Alpha, Information Ratio, Treynor Ratio), and 5-year
hypothetical scenario projections (2026–2031).
"""

import html
from typing import Any, Dict, List
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from data_loader import (
    APPROVED_WEIGHTS,
    INITIAL_CAPITAL_VND,
    MONITORING_END_DATE,
    MONITORING_START_DATE,
    RISK_FREE_RATE_ANNUAL,
    STOP_LOSS_THRESHOLDS,
    TICKERS,
    compute_performance_ratios,
    load_five_year_history,
    load_section04_data,
)

STOCK_COLORS: Dict[str, str] = {
    "DHG": "#1B4F72",
    "BMP": "#0D9488",
    "GMD": "#D97706",
}

STOCK_INDUSTRIES: Dict[str, str] = {
    "DHG": "Healthcare & Pharmaceuticals",
    "BMP": "Construction Materials",
    "GMD": "Logistics & Port Operations",
}


def _inject_sec04_styles() -> None:
    """Apply clean institutional styling matching the dashboard theme."""
    st.markdown(
        """
        <style>
        .sec04-header {
            background: linear-gradient(90deg, #0F2942 0%, #1B4F72 100%);
            color: #FFFFFF;
            padding: 18px 22px;
            border-radius: 10px;
            margin-bottom: 14px;
            display: flex;
            flex-wrap: wrap;
            justify-content: space-between;
            align-items: center;
            gap: 10px;
            box-shadow: 0 2px 6px rgba(15, 41, 66, 0.14);
        }
        .sec04-title {
            font-size: 20px;
            font-weight: 800;
            letter-spacing: 0.35px;
            margin: 0;
            color: #FFFFFF;
        }
        .sec04-sub {
            font-size: 13px;
            color: #DBEAFE;
            margin: 4px 0 0 0;
        }
        .sec04-pill {
            background: rgba(255, 255, 255, 0.14);
            border: 1px solid rgba(255, 255, 255, 0.28);
            color: #F8FAFC;
            padding: 4px 11px;
            border-radius: 999px;
            font-size: 11.5px;
            font-weight: 600;
            white-space: nowrap;
        }
        .sec04-section-label {
            font-size: 13px;
            font-weight: 700;
            color: #1E293B;
            text-transform: uppercase;
            letter-spacing: 0.45px;
            margin: 16px 0 8px 0;
        }
        .kpi-card {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 10px;
            padding: 13px 15px;
            height: 100%;
            box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
        }
        .kpi-label {
            font-size: 11px;
            font-weight: 700;
            color: #64748B;
            text-transform: uppercase;
            letter-spacing: 0.38px;
            margin-bottom: 4px;
        }
        .kpi-val {
            font-size: 18px;
            font-weight: 800;
            color: #0F172A;
            line-height: 1.25;
            font-variant-numeric: tabular-nums;
        }
        .kpi-sub {
            font-size: 11.5px;
            color: #475569;
            margin-top: 4px;
        }
        .sec04-table {
            width: 100%;
            border-collapse: collapse;
            font-size: 13px;
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 8px;
            overflow: hidden;
        }
        .sec04-table th {
            background: #F8FAFC;
            color: #1E293B;
            font-weight: 700;
            text-align: left;
            padding: 9px 12px;
            border-bottom: 1px solid #CBD5E1;
        }
        .sec04-table td {
            padding: 9px 12px;
            border-bottom: 1px solid #F1F5F9;
            color: #0F172A;
            font-variant-numeric: tabular-nums;
        }
        .sec04-table tr:last-child td {
            border-bottom: none;
        }
        .status-safe {
            background: #DCFCE7;
            color: #166534;
            border: 1px solid #86EFAC;
            padding: 3px 10px;
            border-radius: 999px;
            font-size: 11.5px;
            font-weight: 700;
            display: inline-block;
        }
        .status-warn {
            background: #FEF3C7;
            color: #92400E;
            border: 1px solid #FCD34D;
            padding: 3px 10px;
            border-radius: 999px;
            font-size: 11.5px;
            font-weight: 700;
            display: inline-block;
        }
        .status-trigger {
            background: #FEE2E2;
            color: #991B1B;
            border: 1px solid #FCA5A5;
            padding: 3px 10px;
            border-radius: 999px;
            font-size: 11.5px;
            font-weight: 700;
            display: inline-block;
        }
        .hypothetical-banner {
            background: #EFF6FF;
            border-left: 4px solid #1D4ED8;
            color: #1E3A8A;
            padding: 9px 14px;
            border-radius: 6px;
            font-size: 12.5px;
            margin-bottom: 12px;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _fmt_signed_vnd(val: float) -> str:
    sign = "+" if val > 0 else ("-" if val < 0 else "")
    return f"{sign}VND {abs(val):,.0f}"


def _fmt_signed_pct(val: float, decimals: int = 2) -> str:
    pct = val * 100.0
    sign = "+" if pct > 0 else ("-" if pct < 0 else "")
    return f"{sign}{abs(pct):.{decimals}f}%"


def render_page() -> None:
    """Render Section 04 – Portfolio Monitoring, Risk Ratios & Scenario Analysis."""
    _inject_sec04_styles()

    try:
        sec04_bundle = load_section04_data()
        df_hist, hist_meta = load_five_year_history()
    except Exception as exc:
        st.error("Unable to load Section 04 portfolio monitoring or ratio workbooks.")
        st.exception(exc)
        return

    ratios_bundle: Dict[str, Any] = sec04_bundle["ratios"]
    mon_bundle: Dict[str, Any] = sec04_bundle["monitoring"]

    sim_metrics: Dict[str, Any] = ratios_bundle["metrics"]
    df_stop: pd.DataFrame = mon_bundle["df_stop"]
    df_exec: pd.DataFrame = mon_bundle["df_exec"]
    df_weekly: pd.DataFrame = mon_bundle["df_weekly"]
    df_calib: pd.DataFrame = mon_bundle["df_calib"]
    calib_by_ticker: Dict[str, Dict[str, Any]] = mon_bundle["calib_by_ticker"]
    stop_thresholds: Dict[str, float] = mon_bundle.get(
        "stop_loss_thresholds", dict(STOP_LOSS_THRESHOLDS)
    )
    weights: Dict[str, float] = mon_bundle.get("weights", dict(APPROVED_WEIGHTS))
    shares: Dict[str, float] = mon_bundle["shares"]
    residual_cash: float = float(mon_bundle["residual_cash"])
    df_bench: pd.DataFrame = mon_bundle["df_bench"]
    cagr_map: Dict[str, Dict[str, float]] = mon_bundle["cagr_map"]
    portfolio_cagrs: Dict[str, float] = mon_bundle["portfolio_cagrs"]
    scenario_projections: Dict[str, pd.DataFrame] = mon_bundle["scenario_projections"]

    mon_source: str = mon_bundle.get("source_file", "LINH - STEP 4 UPDATE .xlsx")
    ratios_source: str = ratios_bundle.get("source_file", "4.4B CHÂU ĐÃ LÀM LẠI.xlsx")
    ratios_sheet: str = ratios_bundle.get("sheet_name", "4.4B")

    cap_vnd = float(mon_bundle.get("initial_capital_vnd", INITIAL_CAPITAL_VND))
    cap_bn = cap_vnd / 1e9

    latest_stop_row = df_stop.iloc[-1]
    first_stop_row = df_stop.iloc[0]
    start_mon_date_str = pd.to_datetime(first_stop_row["DATE"]).strftime("%Y-%m-%d")
    latest_mon_date_str = pd.to_datetime(latest_stop_row["DATE"]).strftime("%Y-%m-%d")
    window_label = (
        f"{MONITORING_START_DATE.strftime('%d/%m/%Y')} – "
        f"{MONITORING_END_DATE.strftime('%d/%m/%Y')}"
    )

    latest_port_val_vnd = float(latest_stop_row["Portfolio_Value_VND"])
    latest_port_pnl_vnd = float(latest_stop_row["Portfolio_PnL_VND"])
    latest_port_ret = float(latest_stop_row["Portfolio_Cum_Return"])

    bench_start_date_str = pd.to_datetime(df_bench["Date"].iloc[0]).strftime("%Y-%m-%d")
    bench_end_date_str = pd.to_datetime(df_bench["Date"].iloc[-1]).strftime("%Y-%m-%d")
    bench_cum_ret = (float(df_bench["VNIndex_100"].iloc[-1]) - 100.0) / 100.0
    bench_port_norm_ret = (float(df_bench["Portfolio_100"].iloc[-1]) - 100.0) / 100.0
    active_cum_spread = latest_port_ret - bench_cum_ret

    # Header Banner
    st.markdown(
        '<div class="sec04-header">'
        '<div>'
        '<div class="sec04-title">SECTION 04 – PORTFOLIO MONITORING, RISK RATIOS &amp; SCENARIO ANALYSIS</div>'
        '<div class="sec04-sub">Live Position Tracking, Stop-Loss Calibration, Risk-Adjusted Ratios &amp; 2026–2031 Hypothetical Projections</div>'
        '</div>'
        '<div style="display:flex;flex-wrap:wrap;gap:7px;">'
        f'<span class="sec04-pill">Monitoring Window: {html.escape(window_label)} ({len(df_stop)} days)</span>'
        f'<span class="sec04-pill">Capital: VND {cap_bn:,.3f} bn</span>'
        '</div>'
        '</div>',
        unsafe_allow_html=True,
    )

    # A. Approved Portfolio Allocation & Lot Execution
    st.markdown(
        '<div class="sec04-section-label">A. Approved Portfolio Allocation &amp; Lot Execution (26 Oct 2026)</div>',
        unsafe_allow_html=True,
    )

    exec_by_ticker = (
        df_exec[df_exec["Stock"].isin(TICKERS)].set_index("Stock").to_dict(orient="index")
    )

    alloc_cols = st.columns(4, gap="medium")
    for col, t in zip(alloc_cols[:3], TICKERS):
        w = float(weights[t])
        alloc_bn = w * cap_bn
        t_color = STOCK_COLORS.get(t, "#1B4F72")
        ex_info = exec_by_ticker.get(t, {})
        exec_px = float(ex_info.get("Price on 26/10", float(first_stop_row[t]) * 1000.0))
        exec_val = float(ex_info.get("Value", exec_px * shares.get(t, 0.0)))
        with col:
            st.markdown(
                f'<div class="kpi-card" style="border-top:3px solid {t_color};">'
                f'<div class="kpi-label">{html.escape(t)} &bull; {html.escape(STOCK_INDUSTRIES[t])}</div>'
                f'<div class="kpi-val" style="color:{t_color};">{w * 100.0:.1f}% &ndash; VND {alloc_bn:,.3f} bn</div>'
                f'<div class="kpi-sub">{shares.get(t, 0):,.0f} shs @ VND {exec_px:,.0f} (VND {exec_val:,.0f})</div>'
                '</div>',
                unsafe_allow_html=True,
            )

    invested_total_vnd = cap_vnd - residual_cash
    with alloc_cols[3]:
        st.markdown(
            '<div class="kpi-card" style="border-top:3px solid #15803D;">'
            '<div class="kpi-label">Total Approved Capital</div>'
            f'<div class="kpi-val" style="color:#15803D;">100.0% &ndash; VND {cap_bn:,.3f} bn</div>'
            f'<div class="kpi-sub">Invested: VND {invested_total_vnd:,.0f} &bull; Cash: VND {residual_cash:,.0f}</div>'
            '</div>',
            unsafe_allow_html=True,
        )

    # B. Portfolio Performance Overview
    st.markdown(
        '<div class="sec04-section-label">B. Portfolio Performance Overview (26 Oct 2026 – 04 Dec 2026)</div>',
        unsafe_allow_html=True,
    )

    pnl_color = "#15803D" if latest_port_pnl_vnd >= 0 else "#B91C1C"
    ret_color = "#15803D" if latest_port_ret >= 0 else "#B91C1C"
    bench_color = "#15803D" if bench_cum_ret >= 0 else "#B91C1C"

    perf_cols = st.columns(4, gap="medium")
    with perf_cols[0]:
        st.markdown(
            '<div class="kpi-card" style="border-left:4px solid #1B4F72;">'
            '<div class="kpi-label">Latest Portfolio Value</div>'
            f'<div class="kpi-val">VND {latest_port_val_vnd:,.0f}</div>'
            f'<div class="kpi-sub">VND {latest_port_val_vnd / 1e9:,.3f} bn as of {html.escape(latest_mon_date_str)}</div>'
            '</div>',
            unsafe_allow_html=True,
        )
    with perf_cols[1]:
        st.markdown(
            f'<div class="kpi-card" style="border-left:4px solid {pnl_color};">'
            '<div class="kpi-label">Portfolio Profit / Loss (VND)</div>'
            f'<div class="kpi-val" style="color:{pnl_color};">{html.escape(_fmt_signed_vnd(latest_port_pnl_vnd))}</div>'
            f'<div class="kpi-sub">Since {html.escape(start_mon_date_str)} ({html.escape(mon_source)})</div>'
            '</div>',
            unsafe_allow_html=True,
        )
    with perf_cols[2]:
        st.markdown(
            f'<div class="kpi-card" style="border-left:4px solid {ret_color};">'
            '<div class="kpi-label">Portfolio Cumulative Return (%)</div>'
            f'<div class="kpi-val" style="color:{ret_color};">{html.escape(_fmt_signed_pct(latest_port_ret))}</div>'
            f'<div class="kpi-sub">Normalized return (4.4 Benchmark): {html.escape(_fmt_signed_pct(bench_port_norm_ret))}</div>'
            '</div>',
            unsafe_allow_html=True,
        )
    with perf_cols[3]:
        st.markdown(
            f'<div class="kpi-card" style="border-left:4px solid {bench_color};">'
            '<div class="kpi-label">VN-Index Benchmark Return (%)</div>'
            f'<div class="kpi-val" style="color:{bench_color};">{html.escape(_fmt_signed_pct(bench_cum_ret))}</div>'
            f'<div class="kpi-sub">Outperformance vs. VN-Index: {html.escape(_fmt_signed_pct(active_cum_spread))}</div>'
            '</div>',
            unsafe_allow_html=True,
        )

    # C. Portfolio Value & Benchmark Comparison
    st.markdown(
        '<div class="sec04-section-label">C. Portfolio Value &amp; Benchmark Comparison</div>',
        unsafe_allow_html=True,
    )

    chart_horizon = st.radio(
        "Select Performance View",
        options=[
            "Live Monitoring Window (26 Oct – 04 Dec 2026, Base = 100)",
            "Weekly Portfolio Valuation & P&L Trajectory (VND bn)",
            "5-Year Pre-Investment Historical Reference (2021–2026, Base = 100)",
        ],
        index=0,
        horizontal=True,
        key="sec04_perf_horizon",
    )

    if chart_horizon.startswith("Live Monitoring"):
        fig_mon = go.Figure()
        fig_mon.add_trace(
            go.Scatter(
                x=df_bench["Date"],
                y=df_bench["Portfolio_100"],
                mode="lines+markers",
                name="Approved Portfolio (Base = 100)",
                line=dict(color="#1B4F72", width=2.8),
                marker=dict(size=6),
            )
        )
        fig_mon.add_trace(
            go.Scatter(
                x=df_bench["Date"],
                y=df_bench["VNIndex_100"],
                mode="lines+markers",
                name="VN-Index Benchmark (Base = 100)",
                line=dict(color="#D97706", width=2.4, dash="dash"),
                marker=dict(size=6),
            )
        )
        fig_mon.add_hline(y=100.0, line_dash="dot", line_color="#CBD5E1")
        fig_mon.update_layout(
            title=f"Approved Portfolio vs. VN-Index (Monitoring Window: {bench_start_date_str} to {bench_end_date_str})",
            yaxis_title="Normalized Index (Base = 100)",
            xaxis_title="Monitoring Date",
            height=410,
            margin=dict(t=52, b=35, l=50, r=25),
            legend=dict(
                orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0.0
            ),
            hovermode="x unified",
            plot_bgcolor="#FFFFFF",
            paper_bgcolor="#FFFFFF",
        )
        st.plotly_chart(fig_mon, use_container_width=True)
        st.caption(
            f"Source: {mon_source} (Sheet '4.4 Benchmark') | "
            f"Date Range: {bench_start_date_str} to {bench_end_date_str} | Trading Days: {len(df_bench)}."
        )

    elif chart_horizon.startswith("Weekly Portfolio"):
        fig_wk = go.Figure()
        fig_wk.add_trace(
            go.Scatter(
                x=df_stop["DATE"],
                y=df_stop["Portfolio_Value_VND"] / 1e9,
                mode="lines",
                name="Daily Portfolio Value (VND bn)",
                line=dict(color="#93C5FD", width=1.8),
            )
        )
        if not df_weekly.empty:
            fig_wk.add_trace(
                go.Scatter(
                    x=df_weekly["Date"],
                    y=df_weekly["Portfolio Value (VND)"] / 1e9,
                    mode="lines+markers+text",
                    name="Weekly Snapshot Value (VND bn)",
                    line=dict(color="#1B4F72", width=2.8),
                    marker=dict(size=8, color="#1B4F72"),
                    text=[f"{v / 1e9:.3f}" for v in df_weekly["Portfolio Value (VND)"]],
                    textposition="top center",
                )
            )
        fig_wk.add_hline(
            y=cap_bn,
            line_dash="dot",
            line_color="#64748B",
            annotation_text=f"Initial Capital (VND {cap_bn:.2f} bn)",
        )
        fig_wk.update_layout(
            title=f"Daily & Weekly Portfolio Valuation Trajectory ({start_mon_date_str} to {latest_mon_date_str})",
            yaxis_title="Portfolio Value (VND Billion)",
            xaxis_title="Date",
            height=410,
            margin=dict(t=52, b=35, l=50, r=25),
            legend=dict(
                orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0.0
            ),
            hovermode="x unified",
            plot_bgcolor="#FFFFFF",
            paper_bgcolor="#FFFFFF",
        )
        st.plotly_chart(fig_wk, use_container_width=True)
        st.caption(
            f"Source: {mon_source} (Sheet '4.2-4.3') | Includes VND {residual_cash:,.0f} uninvested residual cash."
        )

    else:
        hist_start_str = pd.to_datetime(hist_meta["start_date"]).strftime("%Y-%m-%d")
        hist_end_str = pd.to_datetime(hist_meta["end_date"]).strftime("%Y-%m-%d")
        hist_obs = int(hist_meta["obs_count"])

        fig_perf = go.Figure()
        fig_perf.add_trace(
            go.Scatter(
                x=df_hist["Date"],
                y=df_hist["Portfolio_100"],
                mode="lines",
                name="Approved Portfolio (Base = 100)",
                line=dict(color="#1B4F72", width=2.8),
            )
        )
        fig_perf.add_trace(
            go.Scatter(
                x=df_hist["Date"],
                y=df_hist["VNIndex_100"],
                mode="lines",
                name="VN-Index Benchmark (Base = 100)",
                line=dict(color="#94A3B8", width=2.2, dash="dash"),
            )
        )
        fig_perf.add_hline(y=100.0, line_dash="dot", line_color="#CBD5E1")
        fig_perf.update_layout(
            title=f"Approved Portfolio vs. VN-Index (5-Year Pre-Investment History: {hist_start_str} to {hist_end_str})",
            yaxis_title="Normalized Index (Base = 100)",
            xaxis_title="Date",
            height=410,
            margin=dict(t=52, b=35, l=50, r=25),
            legend=dict(
                orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0.0
            ),
            hovermode="x unified",
            plot_bgcolor="#FFFFFF",
            paper_bgcolor="#FFFFFF",
        )
        st.plotly_chart(fig_perf, use_container_width=True)
        st.caption(
            f"Source: {ratios_source} (Sheet '{ratios_sheet}') | "
            f"Date Range: {hist_start_str} to {hist_end_str} | Daily Return Observations: {hist_obs:,}."
        )

    # D. Stop-Loss & Drift Monitoring
    st.markdown(
        '<div class="sec04-section-label">D. Stop-Loss &amp; Weight Drift Monitoring</div>',
        unsafe_allow_html=True,
    )

    stop_rows_html: List[str] = []
    for t in TICKERS:
        entry_px = float(first_stop_row[t])
        latest_px = float(latest_stop_row[t])
        cum_chg = float(latest_stop_row[f"{t}_cum_chg"])
        thresh = float(stop_thresholds[t])
        sl_price = float(latest_stop_row[f"{t}_sl_price"])
        buffer_pct = (cum_chg - thresh) * 100.0
        raw_status = str(latest_stop_row[f"{t}_status"])

        triggered = ("TRIGGER" in raw_status.upper()) or (cum_chg <= thresh)
        is_warning = (not triggered) and ("WARNING" in raw_status.upper())
        if triggered:
            status_label = "Stop-Loss Triggered (Sell)"
            status_cls = "status-trigger"
        elif is_warning:
            status_label = "Warning (Near Threshold)"
            status_cls = "status-warn"
        else:
            status_label = "Safe – Hold"
            status_cls = "status-safe"

        chg_color = "#B91C1C" if cum_chg < 0 else "#15803D"
        target_w = float(weights[t])
        actual_w = float(latest_stop_row[f"{t}_actual_weight"])
        drift_pct = (actual_w - target_w) * 100.0

        stop_rows_html.append(
            "<tr>"
            f"<td style='font-weight:800;color:{STOCK_COLORS.get(t, '#1B4F72')};'>{html.escape(t)}</td>"
            f"<td style='text-align:right;'>{entry_px:,.2f}</td>"
            f"<td style='text-align:right;font-weight:700;'>{latest_px:,.2f}</td>"
            f"<td style='text-align:right;font-weight:700;color:{chg_color};'>{html.escape(_fmt_signed_pct(cum_chg))}</td>"
            f"<td style='text-align:right;font-weight:600;'>{thresh * 100.0:.1f}% ({sl_price:,.2f})</td>"
            f"<td style='text-align:right;'>{buffer_pct:+.2f}%</td>"
            f"<td style='text-align:right;'>{target_w * 100.0:.1f}% &rarr; {actual_w * 100.0:.2f}% ({drift_pct:+.2f}%)</td>"
            f"<td><span class='{status_cls}'>{html.escape(status_label)}</span></td>"
            "</tr>"
        )

    stop_table_html = (
        '<table class="sec04-table">'
        "<thead><tr>"
        "<th>Stock</th>"
        f"<th style='text-align:right;'>Entry ({html.escape(start_mon_date_str)}, k VND)</th>"
        f"<th style='text-align:right;'>Latest ({html.escape(latest_mon_date_str)}, k VND)</th>"
        "<th style='text-align:right;'>Cum. Return</th>"
        "<th style='text-align:right;'>Stop-Loss (Price)</th>"
        "<th style='text-align:right;'>Buffer to SL</th>"
        "<th style='text-align:right;'>Equity Weight Drift</th>"
        "<th>Status</th>"
        "</tr></thead>"
        f"<tbody>{''.join(stop_rows_html)}</tbody>"
        "</table>"
    )
    st.markdown(stop_table_html, unsafe_allow_html=True)
    st.caption(
        f"Source: {mon_source} (Sheet '4.2-4.3'). Prices are in thousands of VND/share; "
        f"equity weights sum to 100.0% across holdings (uninvested residual cash: VND {residual_cash:,.0f})."
    )

    with st.expander("View Stop-Loss Volatility Calibration & Risk Budget (1-Year Pre-Investment)"):
        if not df_calib.empty:
            calib_disp = pd.DataFrame(
                {
                    "Stock": df_calib["Stock"],
                    "1Y Daily Stdev": df_calib["1Y Daily Stdev"].map(lambda x: f"{x * 100:.2f}%"),
                    "10D Vol (1σ)": df_calib["10D Vol (1σ)"].map(lambda x: f"{x * 100:.2f}%"),
                    "1.5σ": df_calib["1.5σ"].map(lambda x: f"{x * 100:.2f}%"),
                    "2.0σ": df_calib["2σ"].map(lambda x: f"{x * 100:.2f}%"),
                    "2.5σ": df_calib["2.5σ"].map(lambda x: f"{x * 100:.2f}%"),
                    "Final Stop-Loss": df_calib["Final Stop-Loss"].map(lambda x: f"-{abs(x) * 100:.1f}%"),
                    "Entry Price (k VND)": df_calib["Entry Price"].map(lambda x: f"{x:,.2f}"),
                    "Stop-Loss Price (k VND)": df_calib["Stop-Loss Price"].map(lambda x: f"{x:,.2f}"),
                    "Max Loss (VND)": df_calib["Max Loss (VND)"].map(lambda x: f"VND {x:,.0f}"),
                    "Portfolio DD Contrib.": df_calib["Portfolio DD Contrib."].map(lambda x: f"{x * 100:.2f}%"),
                }
            )
            st.dataframe(calib_disp, use_container_width=True, hide_index=True)
            total_max_loss = float(df_calib["Max Loss (VND)"].sum())
            total_dd_contrib = float(df_calib["Portfolio DD Contrib."].sum())
            st.caption(
                f"Combined Maximum Stop-Loss Drawdown Budget: VND {total_max_loss:,.0f} "
                f"({total_dd_contrib * 100:.2f}% of invested equity)."
            )

    # E. Risk-Adjusted Performance Ratios
    st.markdown(
        '<div class="sec04-section-label">E. Risk-Adjusted Performance Ratios</div>',
        unsafe_allow_html=True,
    )

    ratio_period_choice = st.radio(
        "Select Ratio Evaluation Window",
        options=[
            "Live Simulation Period (26 Oct – 04 Dec 2026, 4.4B Workbook Exact)",
            "5-Year Pre-Investment Reference Period (2021–2026)",
        ],
        index=0,
        horizontal=True,
        key="sec04_ratio_window",
    )

    if ratio_period_choice.startswith("Live Simulation"):
        ratios = {
            "obs_count": int(sim_metrics["sim_obs"]),
            "ann_rp": float(sim_metrics["ann_rp"]),
            "ann_rm": float(sim_metrics["ann_rm"]),
            "ann_vol_p": float(sim_metrics["ann_vol_p"]),
            "ann_vol_m": float(sim_metrics["ann_vol_m"]),
            "beta_p": float(sim_metrics["beta_p"]),
            "beta_p_pre": float(sim_metrics["beta_p_pre"]),
            "ann_te": float(sim_metrics["ann_te"]),
            "sharpe_p": float(sim_metrics["sharpe_p"]),
            "sharpe_m": float(sim_metrics["sharpe_m"]),
            "treynor_p": float(sim_metrics["treynor_p"]),
            "treynor_m": float(sim_metrics["treynor_m"]),
            "jensens_alpha": float(sim_metrics["jensens_alpha"]),
            "info_ratio": float(sim_metrics["info_ratio"]),
        }
        rf_pct = float(sim_metrics.get("rf_annual", RISK_FREE_RATE_ANNUAL)) * 100.0
        ratio_caption = (
            f"Source: {ratios_source} (Sheet '{ratios_sheet}') | Simulation Window: "
            f"{pd.to_datetime(sim_metrics['sim_start_date']).strftime('%Y-%m-%d')} to "
            f"{pd.to_datetime(sim_metrics['sim_end_date']).strftime('%Y-%m-%d')} "
            f"(N = {ratios['obs_count']} daily return observations; Jensen's Alpha uses pre-investment "
            f"portfolio Beta βp,pre = {ratios['beta_p_pre']:.3f})."
        )
    else:
        ratios = compute_performance_ratios(
            df_hist, beta_pre=float(sim_metrics["beta_p_pre"])
        )
        rf_pct = float(RISK_FREE_RATE_ANNUAL) * 100.0
        ratio_caption = (
            f"Source: {ratios_source} (Sheet '{ratios_sheet}') | Pre-Investment Window: "
            f"{pd.to_datetime(sim_metrics['pre_start_date']).strftime('%Y-%m-%d')} to "
            f"{pd.to_datetime(sim_metrics['pre_end_date']).strftime('%Y-%m-%d')} "
            f"(N = {int(ratios.get('obs_count', 0)):,} daily return observations)."
        )

    if not ratios:
        st.warning(
            "Insufficient return observations to compute risk-adjusted performance ratios."
        )
    else:
        obs_cnt = int(ratios["obs_count"])

        r_cols = st.columns(4, gap="medium")
        with r_cols[0]:
            st.markdown(
                '<div class="kpi-card" style="border-top:3px solid #1B4F72;">'
                '<div class="kpi-label">1. Sharpe Ratio</div>'
                f'<div class="kpi-val">{ratios["sharpe_p"]:.3f}</div>'
                f'<div class="kpi-sub">Excess return / total vol &bull; VN-Index: {ratios["sharpe_m"]:.3f}</div>'
                '</div>',
                unsafe_allow_html=True,
            )
        with r_cols[1]:
            st.markdown(
                '<div class="kpi-card" style="border-top:3px solid #0D9488;">'
                '<div class="kpi-label">2. Jensen&#39;s Alpha (Annualized)</div>'
                f'<div class="kpi-val">{html.escape(_fmt_signed_pct(ratios["jensens_alpha"]))}</div>'
                f'<div class="kpi-sub">CAPM excess return (&beta;<sub>pre</sub> = {ratios["beta_p_pre"]:.3f})</div>'
                '</div>',
                unsafe_allow_html=True,
            )
        with r_cols[2]:
            st.markdown(
                '<div class="kpi-card" style="border-top:3px solid #D97706;">'
                '<div class="kpi-label">3. Information Ratio</div>'
                f'<div class="kpi-val">{ratios["info_ratio"]:.3f}</div>'
                f'<div class="kpi-sub">Active return ({_fmt_signed_pct(ratios["ann_rp"] - ratios["ann_rm"])}) / TE</div>'
                '</div>',
                unsafe_allow_html=True,
            )
        with r_cols[3]:
            st.markdown(
                '<div class="kpi-card" style="border-top:3px solid #0F766E;">'
                '<div class="kpi-label">4. Treynor Ratio</div>'
                f'<div class="kpi-val">{ratios["treynor_p"] * 100.0:.2f}%</div>'
                f'<div class="kpi-sub">Excess return / Beta &bull; VN-Index: {ratios["treynor_m"] * 100.0:.2f}%</div>'
                '</div>',
                unsafe_allow_html=True,
            )

        st.markdown("<div style='height: 8px;'></div>", unsafe_allow_html=True)

        sup_cols = st.columns(6, gap="small")
        supporting_items = [
            ("Portfolio Beta (βp)", f"{ratios['beta_p']:.3f}"),
            ("Ann. Portfolio Vol", f"{ratios['ann_vol_p'] * 100.0:.2f}%"),
            ("Ann. Benchmark Vol", f"{ratios['ann_vol_m'] * 100.0:.2f}%"),
            ("Tracking Error (Ann.)", f"{ratios['ann_te'] * 100.0:.2f}%"),
            ("Risk-Free Rate (Rf)", f"{rf_pct:.2f}% / yr"),
            ("Observation Count", f"{obs_cnt:,} days"),
        ]
        for s_col, (s_lbl, s_val) in zip(sup_cols, supporting_items):
            with s_col:
                st.markdown(
                    '<div class="kpi-card" style="padding:9px 11px;">'
                    f'<div class="kpi-label" style="font-size:10px;">{html.escape(s_lbl)}</div>'
                    f'<div class="kpi-val" style="font-size:14.5px;">{html.escape(s_val)}</div>'
                    '</div>',
                    unsafe_allow_html=True,
                )
        st.caption(ratio_caption)

    # F. 5-Year Scenario Analysis (2026–2031)
    st.markdown(
        '<div class="sec04-section-label">F. 5-Year Scenario Analysis (2026–2031)</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="hypothetical-banner">'
        '<strong>Hypothetical Projection Notice:</strong> All 2026–2031 values below are '
        '<strong>hypothetical scenario projections</strong> derived from the CAGR assumptions in '
        f'<strong>{html.escape(mon_source)}</strong> (Sheet <em>Scenerio Analysis</em>) and are '
        '<strong>not guaranteed returns</strong>.'
        '</div>',
        unsafe_allow_html=True,
    )

    scenario_names = ["Bear Case", "Base Case", "Bull Case"]
    selected_scenario = st.radio(
        "Select 5-Year Projection Scenario (2026–2031)",
        options=scenario_names,
        index=1,
        horizontal=True,
        key="sec04_selected_scenario",
    )

    df_proj_sel = scenario_projections[selected_scenario]
    years_axis = df_proj_sel["YEAR"].tolist()
    sel_port_cagr = float(portfolio_cagrs[selected_scenario])
    sel_port_2031_vnd = float(df_proj_sel["Portfolio (VND)"].iloc[-1])
    sel_port_gain_vnd = sel_port_2031_vnd - cap_vnd

    has_vnindex_scen = "VN-INDEX" in cagr_map
    sel_vni_cagr = (
        float(cagr_map["VN-INDEX"][selected_scenario]) if has_vnindex_scen else np.nan
    )
    sel_vni_2031_vnd = (
        float(df_proj_sel["VN-Index (VND)"].iloc[-1]) if has_vnindex_scen else np.nan
    )

    sc_cols = st.columns(4, gap="medium")
    with sc_cols[0]:
        st.markdown(
            '<div class="kpi-card" style="border-top:3px solid #1B4F72;">'
            f'<div class="kpi-label">Portfolio CAGR ({html.escape(selected_scenario)})</div>'
            f'<div class="kpi-val">{sel_port_cagr * 100.0:.2f}% / yr</div>'
            '<div class="kpi-sub">Weighted CAGR across DHG, BMP, GMD</div>'
            '</div>',
            unsafe_allow_html=True,
        )
    with sc_cols[1]:
        st.markdown(
            '<div class="kpi-card" style="border-top:3px solid #0D9488;">'
            '<div class="kpi-label">Projected Portfolio Value (2031)</div>'
            f'<div class="kpi-val">VND {sel_port_2031_vnd / 1e9:,.3f} bn</div>'
            f'<div class="kpi-sub">Hypothetical: VND {sel_port_2031_vnd:,.0f}</div>'
            '</div>',
            unsafe_allow_html=True,
        )
    with sc_cols[2]:
        gain_clr = "#15803D" if sel_port_gain_vnd >= 0 else "#B91C1C"
        st.markdown(
            f'<div class="kpi-card" style="border-top:3px solid {gain_clr};">'
            '<div class="kpi-label">Projected 5-Year Gain (2026–2031)</div>'
            f'<div class="kpi-val" style="color:{gain_clr};">{html.escape(_fmt_signed_vnd(sel_port_gain_vnd))}</div>'
            f'<div class="kpi-sub">{html.escape(_fmt_signed_pct((sel_port_2031_vnd / cap_vnd) - 1.0))} cumulative over 5 yrs</div>'
            '</div>',
            unsafe_allow_html=True,
        )
    with sc_cols[3]:
        if has_vnindex_scen:
            vni_diff_bn = (sel_port_2031_vnd - sel_vni_2031_vnd) / 1e9
            st.markdown(
                '<div class="kpi-card" style="border-top:3px solid #D97706;">'
                f'<div class="kpi-label">VN-Index Comparison ({html.escape(selected_scenario)})</div>'
                f'<div class="kpi-val">CAGR {sel_vni_cagr * 100.0:.2f}% &rarr; VND {sel_vni_2031_vnd / 1e9:,.3f} bn</div>'
                f'<div class="kpi-sub">Portfolio vs. VN-Index: {vni_diff_bn:+.3f} bn VND</div>'
                '</div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                '<div class="kpi-card" style="border-top:3px solid #94A3B8;">'
                '<div class="kpi-label">VN-Index Benchmark Assumption</div>'
                '<div class="kpi-val">N/A</div>'
                '<div class="kpi-sub">VN-Index scenario CAGR not provided in workbook</div>'
                '</div>',
                unsafe_allow_html=True,
            )

    # 5-Year Projected Wealth Chart (2026–2031)
    port_wealth_path_bn = (df_proj_sel["Portfolio (VND)"] / 1e9).tolist()

    fig_scen = go.Figure()
    fig_scen.add_trace(
        go.Scatter(
            x=years_axis,
            y=port_wealth_path_bn,
            mode="lines+markers+text",
            name=f"Approved Portfolio – {selected_scenario} (Hypothetical)",
            line=dict(color="#1B4F72", width=3.0),
            marker=dict(size=8),
            text=[f"{v:.2f}" for v in port_wealth_path_bn],
            textposition="top center",
        )
    )

    if has_vnindex_scen:
        vni_wealth_path_bn = (df_proj_sel["VN-Index (VND)"] / 1e9).tolist()
        fig_scen.add_trace(
            go.Scatter(
                x=years_axis,
                y=vni_wealth_path_bn,
                mode="lines+markers+text",
                name=f"VN-Index Benchmark – {selected_scenario} (Hypothetical)",
                line=dict(color="#D97706", width=2.5, dash="dash"),
                marker=dict(size=7),
                text=[f"{v:.2f}" for v in vni_wealth_path_bn],
                textposition="bottom center",
            )
        )

    fig_scen.update_layout(
        title=f"Hypothetical 5-Year Projected Wealth Trajectory (2026–2031) – {selected_scenario}",
        xaxis_title="Projection Year (Hypothetical)",
        yaxis_title="Projected Wealth (VND Billion)",
        xaxis=dict(tickmode="array", tickvals=years_axis),
        height=400,
        margin=dict(t=55, b=35, l=50, r=25),
        legend=dict(
            orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0.0
        ),
        plot_bgcolor="#FFFFFF",
        paper_bgcolor="#FFFFFF",
    )
    st.plotly_chart(fig_scen, use_container_width=True)

    # Scenario Summary Comparison Table across Bear, Base, Bull
    scen_summary_rows: List[Dict[str, str]] = []
    for sc_name in scenario_names:
        df_sc_item = scenario_projections[sc_name]
        p_cagr = float(portfolio_cagrs[sc_name])
        p_2031_bn = float(df_sc_item["Portfolio (VND)"].iloc[-1]) / 1e9
        p_gain_bn = p_2031_bn - cap_bn
        row_entry: Dict[str, str] = {
            "Scenario (2026–2031 Hypothetical)": sc_name,
            "DHG CAGR (58.7%)": f"{cagr_map['DHG'][sc_name] * 100.0:.2f}%",
            "BMP CAGR (23.2%)": f"{cagr_map['BMP'][sc_name] * 100.0:.2f}%",
            "GMD CAGR (18.1%)": f"{cagr_map['GMD'][sc_name] * 100.0:.2f}%",
            "Portfolio CAGR": f"{p_cagr * 100.0:.2f}%",
            "Projected 2031 Value (VND bn)": f"VND {p_2031_bn:,.3f} bn",
            "Projected 5-Yr Gain (VND bn)": f"{p_gain_bn:+,.3f} bn",
        }
        if has_vnindex_scen:
            v_cagr = float(cagr_map["VN-INDEX"][sc_name])
            v_2031_bn = float(df_sc_item["VN-Index (VND)"].iloc[-1]) / 1e9
            row_entry["VN-Index CAGR"] = f"{v_cagr * 100.0:.2f}%"
            row_entry["VN-Index 2031 Value (VND bn)"] = f"VND {v_2031_bn:,.3f} bn"
        scen_summary_rows.append(row_entry)

    st.dataframe(
        pd.DataFrame(scen_summary_rows),
        use_container_width=True,
        hide_index=True,
    )


if __name__ == "__main__":
    render_page()
