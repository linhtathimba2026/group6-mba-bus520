"""Section 04 – Portfolio Monitoring, Risk Ratios & Scenario Analysis.

Reads directly from the two updated source-of-truth workbooks:
  1. '4.4B CHÂU ĐÃ LÀM LẠI.xlsx' (sheet '4.4B'):
       - Simulation period (28 daily return obs) & Pre-investment period (1,240 daily return obs)
       - Annualized return, standard deviation, beta, pre-investment beta, tracking error
       - Sharpe Ratio, Treynor Ratio, Jensen's Alpha, Information Ratio (Rf = 5.5%, n = 252)
  2. 'LINH - STEP 4 UPDATE (2).xlsx' (sheets 'LichSuGia', 'Sheet1', '4.2-4.3', '4.4 Benchmark', 'Scenerio Analysis'):
       - Live portfolio valuation, P&L, drift, and stop-loss monitoring
       - 1-year pre-investment stop-loss calibration & risk budgeting
       - Portfolio vs. VN-Index cumulative performance
       - 5-Year Scenario Analysis (2026–2031: Bear, Base, Bull)
"""

import html
from typing import Any, Dict, List
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from data_loader import TICKERS, load_section04_data

ASSET_COLORS: Dict[str, str] = {
    "Portfolio": "#1B4F72",
    "VN-Index": "#D68910",
    "DHG": "#1B4F72",
    "BMP": "#2E86C1",
    "GMD": "#16A085",
}

ASSET_NAMES: Dict[str, str] = {
    "DHG": "DHG Pharmaceutical JSC",
    "BMP": "Binh Minh Plastics JSC",
    "GMD": "Gemadept Corp.",
}


def _fmt_vnd_bn(val_vnd: float) -> str:
    """Format VND amount cleanly in billions (e.g., VND 4.763 bn)."""
    if val_vnd is None or pd.isna(val_vnd):
        return "N/A"
    return f"VND {val_vnd / 1e9:,.3f} bn"


def _fmt_vnd_full(val_vnd: float, signed: bool = False) -> str:
    """Format exact VND figure with thousands separators."""
    if val_vnd is None or pd.isna(val_vnd):
        return "N/A"
    prefix = "+" if (signed and val_vnd > 0) else ""
    return f"{prefix}{val_vnd:,.0f} VND"


def _fmt_pct(val: float, decimals: int = 2, signed: bool = False) -> str:
    """Format decimal return/ratio as percentage."""
    if val is None or pd.isna(val):
        return "N/A"
    pct = val * 100.0
    prefix = "+" if (signed and pct > 0) else ""
    return f"{prefix}{pct:,.{decimals}f}%"


def _fmt_ratio(val: float, decimals: int = 2, signed: bool = False) -> str:
    """Format dimensionless ratio cleanly."""
    if val is None or pd.isna(val):
        return "N/A"
    prefix = "+" if (signed and val > 0) else ""
    return f"{prefix}{val:,.{decimals}f}"


def _build_scenario_projection(
    mon: Dict[str, Any], scenario_name: str
) -> Dict[str, Any]:
    """Replicate exact Excel formulas from 'Scenerio Analysis' (rows 8-18) for 2026-2031."""
    weights = mon["weights"]
    init_cap_map = mon["init_cap_map"]
    cagr_map = mon["cagr_map"]
    port_cagr = mon["portfolio_cagrs"][scenario_name]
    vn_cagr = cagr_map["VN-INDEX"][scenario_name]

    init_port = float(init_cap_map["TOTAL PORTFOLIO"])
    init_vn = float(init_cap_map["VN-INDEX"])
    init_dhg = float(init_cap_map["DHG"])
    init_bmp = float(init_cap_map["BMP"])
    init_gmd = float(init_cap_map["GMD"])

    dhg_cagr = cagr_map["DHG"][scenario_name]
    bmp_cagr = cagr_map["BMP"][scenario_name]
    gmd_cagr = cagr_map["GMD"][scenario_name]

    years = list(range(2026, 2032))
    rows: List[Dict[str, Any]] = []
    for idx, yr in enumerate(years):
        # Exact Excel formulas: $J$11*(1+$J$9)^t and $C$i*(1+CAGR_i)^t
        port_val = init_port * ((1.0 + port_cagr) ** idx)
        vn_val = init_vn * ((1.0 + vn_cagr) ** idx)
        dhg_val = init_dhg * ((1.0 + dhg_cagr) ** idx)
        bmp_val = init_bmp * ((1.0 + bmp_cagr) ** idx)
        gmd_val = init_gmd * ((1.0 + gmd_cagr) ** idx)
        rows.append(
            {
                "Year": yr,
                "Portfolio_VND": port_val,
                "VNIndex_VND": vn_val,
                "DHG_VND": dhg_val,
                "BMP_VND": bmp_val,
                "GMD_VND": gmd_val,
                "Outperformance_VND": port_val - vn_val,
            }
        )

    df_proj = pd.DataFrame(rows)
    final_row = df_proj.iloc[-1]

    port_2031 = float(final_row["Portfolio_VND"])
    vn_2031 = float(final_row["VNIndex_VND"])
    net_gain_2031 = port_2031 - init_port
    total_ret_2031 = net_gain_2031 / init_port
    vn_total_ret_2031 = (vn_2031 - init_vn) / init_vn
    outperf_vnd_2031 = port_2031 - vn_2031
    outperf_pct_2031 = total_ret_2031 - vn_total_ret_2031

    return {
        "scenario": scenario_name,
        "weights": weights,
        "port_cagr": port_cagr,
        "vn_cagr": vn_cagr,
        "asset_cagrs": {"DHG": dhg_cagr, "BMP": bmp_cagr, "GMD": gmd_cagr},
        "init_port": init_port,
        "port_2031": port_2031,
        "vn_2031": vn_2031,
        "net_gain_2031": net_gain_2031,
        "total_ret_2031": total_ret_2031,
        "vn_total_ret_2031": vn_total_ret_2031,
        "outperf_vnd_2031": outperf_vnd_2031,
        "outperf_pct_2031": outperf_pct_2031,
        "df_proj": df_proj,
    }


def _render_kpi_card(
    title: str,
    main_value: str,
    sub_line_1: str,
    sub_line_2: str,
    accent_color: str = "#1B4F72",
    value_color: str = "#0F172A",
    tooltip: str = "",
) -> None:
    """Render a compact, readable institutional KPI card with consistent height."""
    safe_title = html.escape(title)
    safe_val = html.escape(main_value)
    safe_s1 = html.escape(sub_line_1)
    safe_s2 = html.escape(sub_line_2)
    safe_tip = html.escape(tooltip or f"{title}: {main_value}")

    card_html = (
        f'<div title="{safe_tip}" style="background:#FFFFFF;border:1px solid #E2E8F0;'
        f'border-top:3.5px solid {accent_color};border-radius:8px;padding:11px 12px;'
        f'height:100%;box-shadow:0 1px 2px rgba(15,23,42,0.04);">'
        f'<div style="font-size:11.5px;font-weight:700;color:#475569;text-transform:uppercase;'
        f'letter-spacing:0.35px;margin-bottom:4px;">{safe_title}</div>'
        f'<div style="font-size:20px;font-weight:800;color:{value_color};line-height:1.2;'
        f'font-variant-numeric:tabular-nums;white-space:nowrap;margin-bottom:5px;">{safe_val}</div>'
        f'<div style="font-size:11.5px;font-weight:600;color:#334155;line-height:1.3;">{safe_s1}</div>'
        f'<div style="font-size:11px;color:#64748B;line-height:1.3;margin-top:2px;">{safe_s2}</div>'
        f'</div>'
    )
    st.markdown(card_html, unsafe_allow_html=True)


def _render_top_summary(ratios_bundle: Dict[str, Any], mon: Dict[str, Any]) -> None:
    """Render Top Dashboard: Approved Portfolio Allocation + Five KPI Cards."""
    m = ratios_bundle["metrics"]
    df_stop = mon["df_stop"]
    weights = mon["weights"]
    init_cap = mon["initial_capital_vnd"]

    latest_row = df_stop.iloc[-1]
    latest_date_str = pd.Timestamp(latest_row["DATE"]).strftime("%Y-%m-%d")
    entry_date_str = pd.Timestamp(df_stop.iloc[0]["DATE"]).strftime("%Y-%m-%d")

    curr_val_vnd = float(latest_row["Portfolio_Value_VND"])
    curr_pnl_vnd = float(latest_row["Portfolio_PnL_VND"])
    curr_ret = float(latest_row["Portfolio_Cum_Return"])

    sim_start_str = pd.Timestamp(m["sim_start_date"]).strftime("%Y-%m-%d")
    sim_end_str = pd.Timestamp(m["sim_end_date"]).strftime("%Y-%m-%d")
    pre_start_str = pd.Timestamp(m["pre_start_date"]).strftime("%Y-%m-%d")
    pre_end_str = pd.Timestamp(m["pre_end_date"]).strftime("%Y-%m-%d")

    st.markdown("### Section 04 – Portfolio Monitoring, Risk Ratios & Scenario Analysis")
    st.caption(
        f"Data Sources: `{ratios_bundle['source_file']}` (Sheet `{ratios_bundle['sheet_name']}`) & "
        f"`{mon['source_file']}` | Live Monitoring Window: **{entry_date_str} → {latest_date_str}** "
        f"({m['sim_obs']} daily return obs) | Pre-Investment Window: **{pre_start_str} → {pre_end_str}** "
        f"({m['pre_obs']:,} daily return obs)"
    )

    # Approved Portfolio Allocation Strip
    alloc_cols = st.columns(4, gap="small")
    alloc_items = [
        (
            "Initial Capital",
            _fmt_vnd_bn(init_cap),
            f"{init_cap:,.0f} VND | Cash Rem: {mon['residual_cash']:,.0f} VND",
            "#0F172A",
        ),
        (
            f"DHG ({weights['DHG'] * 100:.1f}%)",
            _fmt_vnd_bn(init_cap * weights["DHG"]),
            f"{int(mon['shares']['DHG']):,} shares @ {df_stop.iloc[0]['DHG'] * 1000:,.0f} VND",
            ASSET_COLORS["DHG"],
        ),
        (
            f"BMP ({weights['BMP'] * 100:.1f}%)",
            _fmt_vnd_bn(init_cap * weights["BMP"]),
            f"{int(mon['shares']['BMP']):,} shares @ {df_stop.iloc[0]['BMP'] * 1000:,.0f} VND",
            ASSET_COLORS["BMP"],
        ),
        (
            f"GMD ({weights['GMD'] * 100:.1f}%)",
            _fmt_vnd_bn(init_cap * weights["GMD"]),
            f"{int(mon['shares']['GMD']):,} shares @ {df_stop.iloc[0]['GMD'] * 1000:,.0f} VND",
            ASSET_COLORS["GMD"],
        ),
    ]
    for col, (lbl, val_str, sub_str, color) in zip(alloc_cols, alloc_items):
        with col:
            st.markdown(
                f'<div style="background:#F8FAFC;border:1px solid #E2E8F0;border-left:4px solid {color};'
                f'border-radius:6px;padding:8px 10px;margin-bottom:8px;">'
                f'<div style="font-size:11px;font-weight:700;color:#475569;">{html.escape(lbl)}</div>'
                f'<div style="font-size:16px;font-weight:800;color:#0F172A;font-variant-numeric:tabular-nums;">'
                f'{html.escape(val_str)}</div>'
                f'<div style="font-size:10.5px;color:#64748B;">{html.escape(sub_str)}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

    # Five KPI Cards in One Clean Row
    kpi_cols = st.columns(5, gap="small")
    pnl_color = "#16A34A" if curr_pnl_vnd >= 0 else "#DC2626"

    with kpi_cols[0]:
        _render_kpi_card(
            title="Current Portfolio Value",
            main_value=_fmt_vnd_bn(curr_val_vnd),
            sub_line_1=f"P&L: {_fmt_vnd_full(curr_pnl_vnd, signed=True)} ({_fmt_pct(curr_ret, signed=True)})",
            sub_line_2=f"As of {latest_date_str} (vs. {entry_date_str})",
            accent_color="#1B4F72",
            value_color=pnl_color,
            tooltip=f"Exact Value: {curr_val_vnd:,.0f} VND | Initial Capital: {init_cap:,.0f} VND",
        )

    with kpi_cols[1]:
        _render_kpi_card(
            title="Sharpe Ratio",
            main_value=_fmt_ratio(m["sharpe_p"], 2),
            sub_line_1=f"Rp = {_fmt_pct(m['ann_rp'])} | σp = {_fmt_pct(m['ann_vol_p'])}",
            sub_line_2=f"Rf = {_fmt_pct(m['rf_annual'], 1)} | Sim ({sim_start_str}–{sim_end_str})",
            accent_color="#2E86C1",
            value_color="#DC2626" if m["sharpe_p"] < 0 else "#16A34A",
            tooltip="Sharpe = (Rp - Rf) / σp (annualized from 28 daily returns, n=252)",
        )

    with kpi_cols[2]:
        _render_kpi_card(
            title="Treynor Ratio",
            main_value=_fmt_ratio(m["treynor_p"], 2),
            sub_line_1=f"Beta (βp) = {_fmt_ratio(m['beta_p'], 4)} | Rf = {_fmt_pct(m['rf_annual'], 1)}",
            sub_line_2=f"Benchmark Treynor = {_fmt_ratio(m['treynor_m'], 2)} | Sim (N={m['sim_obs']})",
            accent_color="#2E86C1",
            value_color="#DC2626" if m["treynor_p"] < 0 else "#16A34A",
            tooltip="Treynor = (Rp - Rf) / βp using simulation portfolio beta vs. VN-Index",
        )

    with kpi_cols[3]:
        _render_kpi_card(
            title="Jensen's Alpha (α)",
            main_value=_fmt_pct(m["jensens_alpha"], 2, signed=True),
            sub_line_1=f"βp,pre = {_fmt_ratio(m['beta_p_pre'], 4)} (5Y N={m['pre_obs']:,})",
            sub_line_2=f"Rm = {_fmt_pct(m['ann_rm'])} | Rf = {_fmt_pct(m['rf_annual'], 1)}",
            accent_color="#8E44AD",
            value_color="#DC2626" if m["jensens_alpha"] < 0 else "#16A34A",
            tooltip="Jensen's Alpha = Rp - [Rf + βp,pre × (Rm - Rf)]",
        )

    with kpi_cols[4]:
        _render_kpi_card(
            title="Information Ratio",
            main_value=_fmt_ratio(m["info_ratio"], 2, signed=True),
            sub_line_1=f"Tracking Error (TE) = {_fmt_pct(m['ann_te'])}",
            sub_line_2=f"Active Return (Rp−Rm) = {_fmt_pct(m['ann_rp'] - m['ann_rm'], 2, signed=True)}",
            accent_color="#16A085",
            value_color="#16A34A" if m["info_ratio"] >= 0 else "#DC2626",
            tooltip="Information Ratio = (Rp - Rm) / TE (annualized from 28 daily active returns)",
        )


def _render_tab1_performance(mon: Dict[str, Any]) -> None:
    """TAB 1 – Portfolio Value & Benchmark Comparison (4.2-4.3 & 4.4 Benchmark)."""
    df_stop = mon["df_stop"]
    df_bench = mon["df_bench"]
    init_cap = mon["initial_capital_vnd"]

    start_str = pd.Timestamp(df_stop.iloc[0]["DATE"]).strftime("%Y-%m-%d")
    end_str = pd.Timestamp(df_stop.iloc[-1]["DATE"]).strftime("%Y-%m-%d")

    latest_val_vnd = float(df_stop.iloc[-1]["Portfolio_Value_VND"])
    latest_pnl_vnd = float(df_stop.iloc[-1]["Portfolio_PnL_VND"])
    port_cum_ret_actual = float(df_stop.iloc[-1]["Portfolio_Cum_Return"])
    port_cum_ret_idx = float(df_bench.iloc[-1]["Portfolio_Cum_Return"])
    vn_cum_ret = float(df_bench.iloc[-1]["VNIndex_Cum_Return"])
    outperf_actual = port_cum_ret_actual - vn_cum_ret
    outperf_idx = port_cum_ret_idx - vn_cum_ret

    st.caption(
        f"Historical Monitoring Range: **{start_str} to {end_str}** ({len(df_stop)} trading days / "
        f"{len(df_stop) - 1} daily return observations) | Sources: `4.2-4.3` & `4.4 Benchmark`"
    )

    k1, k2, k3, k4 = st.columns(4, gap="small")
    with k1:
        _render_kpi_card(
            title="Latest Portfolio Value",
            main_value=_fmt_vnd_bn(latest_val_vnd),
            sub_line_1=f"P&L: {_fmt_vnd_full(latest_pnl_vnd, signed=True)}",
            sub_line_2=f"Initial Capital: {_fmt_vnd_bn(init_cap)}",
            accent_color="#1B4F72",
            value_color="#16A34A" if latest_pnl_vnd >= 0 else "#DC2626",
        )
    with k2:
        _render_kpi_card(
            title="Total Portfolio Return",
            main_value=_fmt_pct(port_cum_ret_actual, 2, signed=True),
            sub_line_1=f"Weighted Index Return: {_fmt_pct(port_cum_ret_idx, 2, signed=True)}",
            sub_line_2=f"Rebased Index: {df_bench.iloc[-1]['Portfolio_100']:.2f} (Base 100)",
            accent_color="#2E86C1",
            value_color="#16A34A" if port_cum_ret_actual >= 0 else "#DC2626",
        )
    with k3:
        _render_kpi_card(
            title="VN-Index Return",
            main_value=_fmt_pct(vn_cum_ret, 2, signed=True),
            sub_line_1=f"Close: {df_bench.iloc[-1]['VN-INDEX']:,.2f} pts (from {df_bench.iloc[0]['VN-INDEX']:,.2f})",
            sub_line_2=f"Rebased Index: {df_bench.iloc[-1]['VNIndex_100']:.2f} (Base 100)",
            accent_color="#D68910",
            value_color="#16A34A" if vn_cum_ret >= 0 else "#DC2626",
        )
    with k4:
        _render_kpi_card(
            title="Outperformance vs. VN-Index",
            main_value=_fmt_pct(outperf_actual, 2, signed=True),
            sub_line_1=f"Active Spread: {outperf_actual * 10000:+.0f} bps (Lot-based)",
            sub_line_2=f"Index-based Spread: {_fmt_pct(outperf_idx, 2, signed=True)} ({outperf_idx * 10000:+.0f} bps)",
            accent_color="#16A085",
            value_color="#16A34A" if outperf_actual >= 0 else "#DC2626",
        )

    st.markdown("")
    view_mode = st.radio(
        "Chart Metric View",
        options=["Cumulative Return (%)", "Rebased Wealth Index (Base = 100)", "Portfolio Value (VND Billion)"],
        horizontal=True,
        key="sec04_tab1_chart_mode",
    )

    dates_dt = pd.to_datetime(df_bench["Date"])
    fig = go.Figure()

    if view_mode == "Cumulative Return (%)":
        port_series = df_stop["Portfolio_Cum_Return"] * 100.0
        vn_series = df_bench["VNIndex_Cum_Return"] * 100.0
        fig.add_trace(
            go.Scatter(
                x=dates_dt,
                y=port_series,
                mode="lines+markers",
                name="Approved Portfolio (Lot-Based)",
                line=dict(color=ASSET_COLORS["Portfolio"], width=2.8),
                marker=dict(size=5),
                hovertemplate="<b>Approved Portfolio</b><br>Date: %{x|%Y-%m-%d}<br>Cum. Return: %{y:+.2f}%<extra></extra>",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=dates_dt,
                y=vn_series,
                mode="lines+markers",
                name="VN-Index Benchmark",
                line=dict(color=ASSET_COLORS["VN-Index"], width=2.5, dash="dash"),
                marker=dict(size=5),
                hovertemplate="<b>VN-Index</b><br>Date: %{x|%Y-%m-%d}<br>Cum. Return: %{y:+.2f}%<extra></extra>",
            )
        )
        fig.add_hline(y=0.0, line_dash="dot", line_color="#94A3B8", line_width=1)
        y_title = "Cumulative Return (%)"
        chart_title = f"Approved Portfolio vs. VN-Index Cumulative Return ({start_str} – {end_str})"
    elif view_mode == "Rebased Wealth Index (Base = 100)":
        fig.add_trace(
            go.Scatter(
                x=dates_dt,
                y=df_bench["Portfolio_100"],
                mode="lines+markers",
                name="Approved Portfolio (Index = 100)",
                line=dict(color=ASSET_COLORS["Portfolio"], width=2.8),
                marker=dict(size=5),
                hovertemplate="<b>Approved Portfolio</b><br>Date: %{x|%Y-%m-%d}<br>Index: %{y:.2f}<extra></extra>",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=dates_dt,
                y=df_bench["VNIndex_100"],
                mode="lines+markers",
                name="VN-Index Benchmark (Index = 100)",
                line=dict(color=ASSET_COLORS["VN-Index"], width=2.5, dash="dash"),
                marker=dict(size=5),
                hovertemplate="<b>VN-Index</b><br>Date: %{x|%Y-%m-%d}<br>Index: %{y:.2f}<extra></extra>",
            )
        )
        fig.add_hline(y=100.0, line_dash="dot", line_color="#94A3B8", line_width=1)
        y_title = "Rebased Index (Oct 26, 2026 = 100)"
        chart_title = f"Portfolio vs. VN-Index Rebased Performance ({start_str} – {end_str})"
    else:
        port_bn = df_stop["Portfolio_Value_VND"] / 1e9
        vn_equiv_bn = (df_bench["VNIndex_100"] / 100.0) * (init_cap / 1e9)
        fig.add_trace(
            go.Scatter(
                x=dates_dt,
                y=port_bn,
                mode="lines+markers",
                name="Approved Portfolio (VND bn)",
                line=dict(color=ASSET_COLORS["Portfolio"], width=2.8),
                marker=dict(size=5),
                hovertemplate="<b>Approved Portfolio</b><br>Date: %{x|%Y-%m-%d}<br>Value: VND %{y:.3f} bn<extra></extra>",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=dates_dt,
                y=vn_equiv_bn,
                mode="lines+markers",
                name="VN-Index Equivalent (VND bn)",
                line=dict(color=ASSET_COLORS["VN-Index"], width=2.5, dash="dash"),
                marker=dict(size=5),
                hovertemplate="<b>VN-Index Equivalent</b><br>Date: %{x|%Y-%m-%d}<br>Value: VND %{y:.3f} bn<extra></extra>",
            )
        )
        fig.add_hline(y=init_cap / 1e9, line_dash="dot", line_color="#94A3B8", line_width=1)
        y_title = "Portfolio Value (VND Billion)"
        chart_title = f"Daily Portfolio Valuation vs. VN-Index Equivalent ({start_str} – {end_str})"

    fig.update_layout(
        title=dict(text=chart_title, font=dict(size=15)),
        xaxis=dict(title="Date", gridcolor="rgba(148,163,184,0.2)"),
        yaxis=dict(title=y_title, gridcolor="rgba(148,163,184,0.2)"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1.0),
        margin=dict(l=16, r=16, t=54, b=24),
        height=370,
        hovermode="x unified",
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
    )
    st.plotly_chart(fig, use_container_width=True)

    with st.expander("Daily Portfolio Valuation & Benchmark Log (29 Trading Days)", expanded=False):
        df_log = pd.DataFrame(
            {
                "Date": pd.to_datetime(df_stop["DATE"]).dt.strftime("%Y-%m-%d"),
                "Portfolio Value (VND)": df_stop["Portfolio_Value_VND"].map(lambda x: f"{x:,.0f}"),
                "Portfolio P&L (VND)": df_stop["Portfolio_PnL_VND"].map(lambda x: f"{x:+,.0f}"),
                "Portfolio Cum. Return": df_stop["Portfolio_Cum_Return"].map(lambda x: _fmt_pct(x, 2, signed=True)),
                "VN-Index Close": df_bench["VN-INDEX"].map(lambda x: f"{x:,.2f}"),
                "VN-Index Cum. Return": df_bench["VNIndex_Cum_Return"].map(lambda x: _fmt_pct(x, 2, signed=True)),
                "Active Outperformance": (df_stop["Portfolio_Cum_Return"] - df_bench["VNIndex_Cum_Return"]).map(
                    lambda x: _fmt_pct(x, 2, signed=True)
                ),
            }
        )
        st.dataframe(df_log, use_container_width=True, hide_index=True, height=340)


def _render_tab2_stoploss_drift(mon: Dict[str, Any]) -> None:
    """TAB 2 – Stop-Loss & Drift Monitoring (4.2-4.3 & Sheet1)."""
    df_stop = mon["df_stop"]
    df_calib = mon["df_calib"]
    calib_by_ticker = mon["calib_by_ticker"]
    weights = mon["weights"]

    first_row = df_stop.iloc[0]
    latest_row = df_stop.iloc[-1]
    entry_date_str = pd.Timestamp(first_row["DATE"]).strftime("%Y-%m-%d")
    latest_date_str = pd.Timestamp(latest_row["DATE"]).strftime("%Y-%m-%d")

    st.markdown("#### Position Stop-Loss & Drawdown Monitor")
    st.caption(
        f"Entry Date: **{entry_date_str}** | Latest Monitoring Date: **{latest_date_str}** | "
        f"Stop-loss thresholds calibrated from 1-year pre-investment data (`Sheet1`, N = 246 return obs): "
        f"**DHG −10.0%**, **BMP −10.0%**, **GMD −15.0%**."
    )

    sl_rows: List[Dict[str, Any]] = []
    for t in TICKERS:
        entry_px_k = float(first_row[t])
        latest_px_k = float(latest_row[t])
        daily_ret = float(latest_row[f"{t}_daily_ret"])
        cum_ret = float(latest_row[f"{t}_cum_chg"])
        sl_thresh = float(latest_row[f"{t}_sl_thresh"])  # negative, e.g. -0.10 or -0.15
        sl_px_k = float(latest_row[f"{t}_sl_price"])
        buffer_pct = cum_ret - sl_thresh
        max_loss_vnd = float(calib_by_ticker[t]["Max Loss (VND)"])
        dd_contrib = float(calib_by_ticker[t]["Portfolio DD Contrib."])
        status_str = str(latest_row[f"{t}_status"])

        sl_rows.append(
            {
                "Stock": t,
                "Entry Price (VND)": f"{entry_px_k * 1000:,.0f}",
                "Latest Price (VND)": f"{latest_px_k * 1000:,.0f}",
                "Stop-Loss Price (VND)": f"{sl_px_k * 1000:,.0f}",
                "Daily Return": _fmt_pct(daily_ret, 2, signed=True),
                "Cumulative Return": _fmt_pct(cum_ret, 2, signed=True),
                "Stop-Loss Threshold": _fmt_pct(sl_thresh, 1),
                "Buffer Remaining": _fmt_pct(buffer_pct, 2, signed=True),
                "Max Potential Loss (VND)": f"{max_loss_vnd:,.0f}",
                "Portfolio DD Contrib.": _fmt_pct(dd_contrib, 2),
                "Status": status_str,
            }
        )

    df_sl_disp = pd.DataFrame(sl_rows)

    def _style_status(val: str) -> str:
        if "Triggered" in val:
            return "background-color: rgba(220, 38, 38, 0.16); color: #991B1B; font-weight: 700;"
        if "Warning" in val:
            return "background-color: rgba(217, 119, 6, 0.18); color: #92400E; font-weight: 700;"
        return "background-color: rgba(22, 163, 74, 0.14); color: #166534; font-weight: 700;"

    st.dataframe(
        df_sl_disp.style.map(_style_status, subset=["Status"]),
        use_container_width=True,
        hide_index=True,
    )

    st.markdown("")
    col_left, col_right = st.columns([1.05, 1.15], gap="medium")

    with col_left:
        st.markdown("#### Allocation Drift Monitor")
        drift_rows: List[Dict[str, Any]] = []
        for t in TICKERS:
            target_w = weights[t]
            init_actual_w = float(
                mon["df_exec"].loc[mon["df_exec"]["Stock"] == t, "Actual Weight"].iloc[0]
            )
            latest_w = float(latest_row[f"{t}_actual_weight"])
            drift_vs_target = latest_w - target_w
            pos_val_vnd = float(latest_row[f"{t}_val_VND"])
            pos_pnl_vnd = float(latest_row[f"{t}_pnl_VND"])

            drift_rows.append(
                {
                    "Stock": t,
                    "Target Weight": _fmt_pct(target_w, 2),
                    "Initial Weight": _fmt_pct(init_actual_w, 2),
                    f"Latest Weight ({latest_date_str})": _fmt_pct(latest_w, 2),
                    "Drift vs. Target": f"{drift_vs_target * 100:+.2f}% ({drift_vs_target * 10000:+.0f} bps)",
                    "Market Value (VND)": f"{pos_val_vnd:,.0f}",
                    "Unrealized P&L (VND)": f"{pos_pnl_vnd:+,.0f}",
                }
            )
        st.dataframe(pd.DataFrame(drift_rows), use_container_width=True, hide_index=True)

        # Compact Weight Comparison Bar Chart
        fig_drift = go.Figure(
            data=[
                go.Bar(
                    name="Approved Target Weight",
                    x=TICKERS,
                    y=[weights[t] * 100.0 for t in TICKERS],
                    marker_color="#94A3B8",
                    text=[f"{weights[t] * 100:.2f}%" for t in TICKERS],
                    textposition="outside",
                ),
                go.Bar(
                    name=f"Latest Market Weight ({latest_date_str})",
                    x=TICKERS,
                    y=[float(latest_row[f"{t}_actual_weight"]) * 100.0 for t in TICKERS],
                    marker_color="#1B4F72",
                    text=[f"{float(latest_row[f'{t}_actual_weight']) * 100:.2f}%" for t in TICKERS],
                    textposition="outside",
                ),
            ]
        )
        fig_drift.update_layout(
            barmode="group",
            title=dict(text="Target vs. Current Portfolio Weight (%)", font=dict(size=13.5)),
            yaxis=dict(title="Weight (%)", range=[0, 72], gridcolor="rgba(148,163,184,0.2)"),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1.0),
            margin=dict(l=12, r=12, t=46, b=16),
            height=245,
            plot_bgcolor="rgba(0,0,0,0)",
            paper_bgcolor="rgba(0,0,0,0)",
        )
        st.plotly_chart(fig_drift, use_container_width=True)

    with col_right:
        st.markdown("#### Stop-Loss Calibration & Risk Budgeting (`Sheet1`, 1Y N = 246)")
        df_rb_disp = pd.DataFrame(
            {
                "Stock": df_calib["Stock"],
                "1Y Daily Stdev": df_calib["1Y Daily Stdev"].map(lambda x: _fmt_pct(x, 2)),
                "10D Vol (1σ)": df_calib["10D Vol (1σ)"].map(lambda x: _fmt_pct(x, 2)),
                "1.5σ": df_calib["1.5σ"].map(lambda x: _fmt_pct(x, 2)),
                "2.0σ": df_calib["2σ"].map(lambda x: _fmt_pct(x, 2)),
                "2.5σ": df_calib["2.5σ"].map(lambda x: _fmt_pct(x, 2)),
                "Calibrated SL": df_calib["Final Stop-Loss"].map(lambda x: f"-{x * 100:.1f}%"),
                "SL Price (VND)": df_calib["Stop-Loss Price"].map(lambda x: f"{x * 1000:,.0f}"),
                "Max Loss (VND)": df_calib["Max Loss (VND)"].map(lambda x: f"{x:,.0f}"),
                "DD Contrib.": df_calib["Portfolio DD Contrib."].map(lambda x: _fmt_pct(x, 2)),
            }
        )
        st.dataframe(df_rb_disp, use_container_width=True, hide_index=True)

        tot_max_loss = float(df_calib["Max Loss (VND)"].sum())
        tot_dd_contrib = float(df_calib["Portfolio DD Contrib."].sum())
        st.info(
            f"**Total Portfolio Stop-Loss Risk Budget:** If all three positions simultaneously hit their "
            f"calibrated stop-loss thresholds (DHG −10%, BMP −10%, GMD −15%), maximum equity loss is "
            f"**{tot_max_loss:,.0f} VND** ({_fmt_vnd_bn(tot_max_loss)}), representing a **{tot_dd_contrib * 100:.2f}%** "
            f"drawdown on initial invested capital."
        )


def _render_tab3_risk_ratios(ratios_bundle: Dict[str, Any]) -> None:
    """TAB 3 – Risk-Adjusted Ratios (4.4B CHÂU ĐÃ LÀM LẠI.xlsx)."""
    m = ratios_bundle["metrics"]
    sim_start = pd.Timestamp(m["sim_start_date"]).strftime("%Y-%m-%d")
    sim_end = pd.Timestamp(m["sim_end_date"]).strftime("%Y-%m-%d")
    pre_start = pd.Timestamp(m["pre_start_date"]).strftime("%Y-%m-%d")
    pre_end = pd.Timestamp(m["pre_end_date"]).strftime("%Y-%m-%d")

    st.caption(
        f"Source: `{ratios_bundle['source_file']}` (Worksheet `{ratios_bundle['sheet_name']}`) | "
        f"Annualization Basis: **n = {m['trading_days']} trading days/year** | "
        f"Risk-Free Rate ($R_f$): **{_fmt_pct(m['rf_annual'], 2)}** | "
        f"Simulation Sample: **{m['sim_obs']} daily returns** ({sim_start} – {sim_end}) | "
        f"Pre-Investment Sample: **{m['pre_obs']:,} daily returns** ({pre_start} – {pre_end})"
    )

    ratio_cards = [
        {
            "title": "1. Sharpe Ratio",
            "value": _fmt_ratio(m["sharpe_p"], 2),
            "bench": f"VN-Index: {_fmt_ratio(m['sharpe_m'], 2)}",
            "formula": "Sharpe = (Rp − Rf) / σp",
            "inputs": (
                f"Annualized Portfolio Return (Rp): {_fmt_pct(m['ann_rp'])} | "
                f"Risk-Free Rate (Rf): {_fmt_pct(m['rf_annual'], 2)} | "
                f"Annualized Portfolio Std Dev (σp): {_fmt_pct(m['ann_vol_p'])}"
            ),
            "interp": (
                "Measures excess return per unit of total volatility (σp). Negative over the 28-day "
                "simulation window due to broad market pullback, though portfolio volatility (13.26%) "
                "remained materially lower than VN-Index (17.60%)."
            ),
            "color": "#1B4F72",
        },
        {
            "title": "2. Treynor Ratio",
            "value": _fmt_ratio(m["treynor_p"], 2),
            "bench": f"VN-Index: {_fmt_ratio(m['treynor_m'], 2)}",
            "formula": "Treynor = (Rp − Rf) / βp",
            "inputs": (
                f"Annualized Portfolio Return (Rp): {_fmt_pct(m['ann_rp'])} | "
                f"Risk-Free Rate (Rf): {_fmt_pct(m['rf_annual'], 2)} | "
                f"Simulation Portfolio Beta (βp): {_fmt_ratio(m['beta_p'], 4)}"
            ),
            "interp": (
                "Measures excess return per unit of systematic market risk (βp = 0.3421). "
                "Low beta reflects defensive positioning in DHG (58.7%) and BMP (23.2%) relative to the VN-Index."
            ),
            "color": "#2E86C1",
        },
        {
            "title": "3. Jensen's Alpha (α)",
            "value": _fmt_pct(m["jensens_alpha"], 2, signed=True),
            "bench": "VN-Index: 0.00% (by construction)",
            "formula": "Jensen's α = Rp − [Rf + βp,pre × (Rm − Rf)]",
            "inputs": (
                f"Annualized Portfolio Return (Rp): {_fmt_pct(m['ann_rp'])} | "
                f"Risk-Free Rate (Rf): {_fmt_pct(m['rf_annual'], 2)} | "
                f"Pre-Investment Beta (βp,pre): {_fmt_ratio(m['beta_p_pre'], 4)} | "
                f"VN-Index Annualized Return (Rm): {_fmt_pct(m['ann_rm'])}"
            ),
            "interp": (
                "Evaluates actual return versus CAPM-expected return anchored by the 5-year pre-investment "
                "portfolio beta (βp,pre = 0.5277 across 1,240 daily observations)."
            ),
            "color": "#8E44AD",
        },
        {
            "title": "4. Information Ratio",
            "value": _fmt_ratio(m["info_ratio"], 2, signed=True),
            "bench": "VN-Index: N/A",
            "formula": "Information Ratio = (Rp − Rm) / TE",
            "inputs": (
                f"Portfolio Annualized Return (Rp): {_fmt_pct(m['ann_rp'])} | "
                f"VN-Index Annualized Return (Rm): {_fmt_pct(m['ann_rm'])} | "
                f"Annualized Tracking Error (TE): {_fmt_pct(m['ann_te'])}"
            ),
            "interp": (
                "Positive (+0.53) active return per unit of tracking error, demonstrating consistent "
                "benchmark outperformance (+8.76% annualized active spread) during the live monitoring window."
            ),
            "color": "#16A085",
        },
    ]

    for row_pair in (ratio_cards[:2], ratio_cards[2:]):
        cols = st.columns(2, gap="medium")
        for col, card in zip(cols, row_pair):
            with col:
                val_color = "#16A34A" if not card["value"].startswith("-") else "#DC2626"
                card_html = (
                    f'<div style="background:#FFFFFF;border:1px solid #E2E8F0;'
                    f'border-left:4px solid {card["color"]};border-radius:8px;padding:12px 14px;'
                    f'margin-bottom:10px;box-shadow:0 1px 2px rgba(15,23,42,0.04);">'
                    f'<div style="display:flex;justify-content:space-between;align-items:baseline;">'
                    f'<span style="font-size:14px;font-weight:800;color:#0F172A;">{html.escape(card["title"])}</span>'
                    f'<span style="font-size:11.5px;font-weight:600;color:#64748B;">{html.escape(card["bench"])}</span>'
                    f'</div>'
                    f'<div style="display:flex;align-items:baseline;gap:12px;margin:4px 0 6px 0;">'
                    f'<span style="font-size:22px;font-weight:800;color:{val_color};font-variant-numeric:tabular-nums;">'
                    f'{html.escape(card["value"])}</span>'
                    f'<code style="background:#F1F5F9;color:#1E293B;padding:2px 7px;border-radius:4px;font-size:11.5px;">'
                    f'{html.escape(card["formula"])}</code>'
                    f'</div>'
                    f'<div style="font-size:11.5px;font-weight:600;color:#334155;background:#F8FAFC;'
                    f'border:1px solid #E2E8F0;border-radius:5px;padding:6px 8px;margin-bottom:6px;">'
                    f'{html.escape(card["inputs"])}</div>'
                    f'<div style="font-size:12px;color:#475569;line-height:1.4;">{html.escape(card["interp"])}</div>'
                    f'</div>'
                )
                st.markdown(card_html, unsafe_allow_html=True)

    st.markdown("#### Supporting Return, Volatility & Beta Inputs (`4.4B` Methodology)")
    df_support = pd.DataFrame(
        [
            {
                "Metric": "Annualized Return",
                "Portfolio": _fmt_pct(m["ann_rp"], 2, signed=True),
                "VN-Index": _fmt_pct(m["ann_rm"], 2, signed=True),
            },
            {
                "Metric": "Annualized Standard Deviation",
                "Portfolio": _fmt_pct(m["ann_vol_p"], 2),
                "VN-Index": _fmt_pct(m["ann_vol_m"], 2),
            },
            {
                "Metric": "Beta (Simulation Period, N = 28)",
                "Portfolio": _fmt_ratio(m["beta_p"], 4),
                "VN-Index": "1.0000",
            },
            {
                "Metric": "Beta (Pre-Investment 5Y Period, N = 1,240)",
                "Portfolio": _fmt_ratio(m["beta_p_pre"], 4),
                "VN-Index": "1.0000",
            },
            {
                "Metric": "Tracking Error",
                "Portfolio": _fmt_pct(m["ann_te"], 2),
                "VN-Index": "N/A",
            },
            {
                "Metric": "Risk-free Rate",
                "Portfolio": _fmt_pct(m["rf_annual"], 2),
                "VN-Index": _fmt_pct(m["rf_annual"], 2),
            },
        ]
    )
    st.dataframe(df_support, use_container_width=True, hide_index=True)


def _render_tab4_scenarios(mon: Dict[str, Any]) -> None:
    """TAB 4 – 5-Year Scenario Analysis (2026–2031) from 'Scenerio Analysis'."""
    if "sec04_selected_scenario" not in st.session_state:
        st.session_state["sec04_selected_scenario"] = "Base Case"

    selected_scenario = st.radio(
        "Select Hypothetical 5-Year Scenario (2026–2031)",
        options=["Bear Case", "Base Case", "Bull Case"],
        horizontal=True,
        key="sec04_selected_scenario",
    )

    proj = _build_scenario_projection(mon, selected_scenario)
    df_proj = proj["df_proj"]

    # Three KPI Cards updated dynamically by scenario selector
    s1, s2, s3 = st.columns(3, gap="small")
    with s1:
        _render_kpi_card(
            title=f"Selected Scenario Portfolio CAGR ({selected_scenario})",
            main_value=_fmt_pct(proj["port_cagr"], 2),
            sub_line_1=f"VN-Index CAGR: {_fmt_pct(proj['vn_cagr'], 2)} | Spread: {_fmt_pct(proj['port_cagr'] - proj['vn_cagr'], 2, signed=True)}",
            sub_line_2=(
                f"DHG {_fmt_pct(proj['asset_cagrs']['DHG'], 1)} | "
                f"BMP {_fmt_pct(proj['asset_cagrs']['BMP'], 1)} | "
                f"GMD {_fmt_pct(proj['asset_cagrs']['GMD'], 1)}"
            ),
            accent_color="#1B4F72",
            value_color="#1B4F72",
        )
    with s2:
        _render_kpi_card(
            title="Projected Portfolio Value in 2031",
            main_value=_fmt_vnd_bn(proj["port_2031"]),
            sub_line_1=f"Projected Net Gain: {_fmt_vnd_full(proj['net_gain_2031'], signed=True)}",
            sub_line_2=f"5Y Cumulative Return: {_fmt_pct(proj['total_ret_2031'], 2, signed=True)} (from VND 5.000 bn)",
            accent_color="#16A085",
            value_color="#16A34A",
        )
    with s3:
        _render_kpi_card(
            title="Projected Outperformance vs. VN-Index (2031)",
            main_value=_fmt_vnd_bn(proj["outperf_vnd_2031"]),
            sub_line_1=f"VN-Index 2031 Value: {_fmt_vnd_bn(proj['vn_2031'])} ({_fmt_pct(proj['vn_total_ret_2031'], 2, signed=True)})",
            sub_line_2=f"5Y Cumulative Return Spread: {_fmt_pct(proj['outperf_pct_2031'], 2, signed=True)}",
            accent_color="#D68910",
            value_color="#16A34A" if proj["outperf_vnd_2031"] >= 0 else "#DC2626",
        )

    st.markdown("")

    # 5-Year Wealth Projection Line Chart (2026–2031)
    years_cat = [str(y) for y in df_proj["Year"]]
    fig = go.Figure()

    fig.add_trace(
        go.Scatter(
            x=years_cat,
            y=df_proj["Portfolio_VND"] / 1e9,
            mode="lines+markers+text",
            name=f"Approved Portfolio ({selected_scenario})",
            line=dict(color=ASSET_COLORS["Portfolio"], width=3.2),
            marker=dict(size=7),
            text=[f"{v / 1e9:.2f}" for v in df_proj["Portfolio_VND"]],
            textposition="top center",
            hovertemplate="<b>Approved Portfolio</b><br>Year: %{x}<br>Projected Value: VND %{y:.3f} bn<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=years_cat,
            y=df_proj["VNIndex_VND"] / 1e9,
            mode="lines+markers",
            name=f"VN-Index Benchmark ({selected_scenario})",
            line=dict(color=ASSET_COLORS["VN-Index"], width=2.8, dash="dash"),
            marker=dict(size=6),
            hovertemplate="<b>VN-Index Benchmark</b><br>Year: %{x}<br>Projected Value: VND %{y:.3f} bn<extra></extra>",
        )
    )

    # Holding value contributions (DHG, BMP, GMD)
    for t in TICKERS:
        w_pct = mon["weights"][t] * 100.0
        fig.add_trace(
            go.Scatter(
                x=years_cat,
                y=df_proj[f"{t}_VND"] / 1e9,
                mode="lines+markers",
                name=f"{t} Contribution ({w_pct:.1f}%)",
                line=dict(color=ASSET_COLORS[t], width=1.8, dash="dot"),
                marker=dict(size=5),
                hovertemplate=f"<b>{t} Value Contribution</b><br>Year: %{{x}}<br>Projected Value: VND %{{y:.3f}} bn<extra></extra>",
            )
        )

    fig.update_xaxes(type="category", title_text="Projection Year (Hypothetical)")
    fig.update_yaxes(title_text="Projected Value (VND Billion)", gridcolor="rgba(148,163,184,0.2)")
    fig.update_layout(
        title=dict(
            text=f"Hypothetical 5-Year Wealth Projection (2026–2031) — {selected_scenario}",
            font=dict(size=15),
        ),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1.0),
        margin=dict(l=16, r=16, t=56, b=24),
        height=395,
        hovermode="x unified",
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
    )
    st.plotly_chart(fig, use_container_width=True)

    # Scenario Assumptions & 2031 Projection Summary Table
    st.markdown("#### Scenario CAGR Assumptions & Projected 2031 Outcomes (`Scenerio Analysis`)")
    df_scen = mon["df_scen"]
    summary_rows: List[Dict[str, Any]] = []
    for _, r in df_scen.iterrows():
        name = str(r["Stock / Benchmark"]).strip()
        init_v = float(r["Initial Capital (VND)"])
        cagr_sel = float(r[selected_scenario])
        val_2031 = init_v * ((1.0 + cagr_sel) ** 5)
        gain_2031 = val_2031 - init_v
        w_val = r["Weight"]
        summary_rows.append(
            {
                "Stock / Benchmark": name,
                "Weight": _fmt_pct(float(w_val), 1) if pd.notna(w_val) else "Benchmark",
                "Initial Capital (2026)": f"{init_v:,.0f} VND",
                "Bear CAGR": _fmt_pct(float(r["Bear Case"]), 2),
                "Base CAGR": _fmt_pct(float(r["Base Case"]), 2),
                "Bull CAGR": _fmt_pct(float(r["Bull Case"]), 2),
                f"Projected 2031 ({selected_scenario})": f"{val_2031:,.0f} VND",
                "Projected Net Gain (VND)": f"{gain_2031:+,.0f} VND",
                "5Y Total Return": _fmt_pct((val_2031 - init_v) / init_v, 2, signed=True),
            }
        )
    st.dataframe(pd.DataFrame(summary_rows), use_container_width=True, hide_index=True)

    st.caption(
        "Hypothetical Projection Disclaimer: All 2026–2031 figures are illustrative scenario projections "
        "computed directly from the Bear, Base, and Bull CAGR assumptions in worksheet `Scenerio Analysis` "
        "of `LINH - STEP 4 UPDATE (2).xlsx` and do not represent guaranteed future performance."
    )


def render_page() -> None:
    """Main entry point for Section 04 – Portfolio Monitoring, Risk Ratios & Scenario Analysis."""
    sec04 = load_section04_data()
    ratios_bundle = sec04["ratios"]
    mon = sec04["monitoring"]

    _render_top_summary(ratios_bundle, mon)

    st.markdown("")
    tab1, tab2, tab3, tab4 = st.tabs(
        [
            "1. Portfolio Value & Benchmark Comparison",
            "2. Stop-Loss & Drift Monitoring",
            "3. Risk-Adjusted Ratios",
            "4. 5-Year Scenario Analysis (2026–2031)",
        ]
    )

    with tab1:
        _render_tab1_performance(mon)

    with tab2:
        _render_tab2_stoploss_drift(mon)

    with tab3:
        _render_tab3_risk_ratios(ratios_bundle)

    with tab4:
        _render_tab4_scenarios(mon)


render = render_page


def main() -> None:
    render_page()


if __name__ == "__main__":
    main()
