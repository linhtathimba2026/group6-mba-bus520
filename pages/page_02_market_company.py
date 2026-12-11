"""Section 02 – Market & Company Analysis (Interactive Industry Peer Comparison).

Reads directly from 'Step 3.1 Main comparison.xlsx' across 3 industry sheets:
  - Healthcare & Pharmaceuticals ('DHG-TRA-IMP'): DHG, TRA, IMP
  - Construction Materials ('BMP-HT1-VGC'): BMP, HT1, VGC
  - Logistics & Port Operations ('GMD-VSC-PDN'): GMD, VSC, PDN
"""

import html
from typing import Any, Dict, List
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from data_loader import (
    APPROVED_WEIGHTS,
    INDUSTRY_COMPANIES,
    INDUSTRY_METRIC_CATALOG,
    INDUSTRY_REPORTING_PERIODS,
    load_industry_comparison,
)

INDUSTRY_ORDER: List[str] = [
    "Healthcare & Pharmaceuticals",
    "Construction Materials",
    "Logistics & Port Operations",
]

PERIOD_CATEGORIES: List[str] = [str(p) for p in INDUSTRY_REPORTING_PERIODS]

PERIOD_DISPLAY_LABELS: Dict[str, str] = {
    "2021": "FY 2021 (Full Year)",
    "2022": "FY 2022 (Full Year)",
    "2023": "FY 2023 (Full Year)",
    "2024": "FY 2024 (Full Year)",
    "2025": "FY 2025 (Full Year)",
    "9M/2026": "9M/2026 (Q1–Q3 Cumulative, Unannualized)",
}

OVERVIEW_KPI_SPECS: List[Dict[str, str]] = [
    {
        "excel_label": "Net Revenue",
        "short_label": "Revenue",
        "full_tooltip": "Net Revenue (VND billion, 9M/2026 cumulative)",
        "unit": "VND bn",
    },
    {
        "excel_label": "Net Profit After Tax",
        "short_label": "NPAT",
        "full_tooltip": "Net Profit After Tax (VND billion, 9M/2026 cumulative)",
        "unit": "VND bn",
    },
    {
        "excel_label": "Gross Profit Margin (GPM, %)",
        "short_label": "GPM",
        "full_tooltip": "Gross Profit Margin (%, 9M/2026)",
        "unit": "%",
    },
    {
        "excel_label": "Net Profit Margin (NPM, %)",
        "short_label": "NPM",
        "full_tooltip": "Net Profit Margin (%, 9M/2026)",
        "unit": "%",
    },
    {
        "excel_label": "Return on Average Equity (ROAE, %)",
        "short_label": "ROAE",
        "full_tooltip": "Return on Average Equity (%, 9M/2026 unannualized)",
        "unit": "%",
    },
    {
        "excel_label": "Current Ratio (CR, x)",
        "short_label": "Current Ratio",
        "full_tooltip": "Current Ratio (multiple x, as of 9M/2026)",
        "unit": "x",
    },
]


def _get_val(df_ind: pd.DataFrame, metric: str, ticker: str, period: str) -> float:
    """Retrieve a single scalar value from the active industry DataFrame."""
    sub = df_ind[(df_ind["Metric"] == metric) & (df_ind["Ticker"] == ticker)]
    if sub.empty or period not in sub.columns:
        return np.nan
    val = sub.iloc[0][period]
    return float(val) if pd.notna(val) else np.nan


def _fmt_metric_val(val: Any, unit: str, pct_decimals: int = 1) -> str:
    """Format an Excel metric value cleanly according to its unit without altering raw data."""
    if val is None or pd.isna(val):
        return "N/A"
    num = float(val)
    if unit == "VND bn":
        return f"{num:,.0f}" if abs(num - round(num)) < 1e-6 else f"{num:,.1f}"
    if unit == "%":
        return f"{num:,.{pct_decimals}f}%"
    if unit == "x":
        return f"{num:,.2f}x"
    if unit == "VND":
        return f"{num:,.0f}" if abs(num - round(num)) < 1e-4 else f"{num:,.2f}"
    return f"{num:,.2f}"


def _format_overview_kpi_value(val: float, unit: str) -> str:
    """Format Section A KPI numbers with full digits, thousands separators, and max 1% decimal."""
    if val is None or pd.isna(val):
        return "N/A"
    num = float(val)
    if unit == "VND bn":
        return f"{num:,.0f}" if abs(num - round(num)) < 1e-6 else f"{num:,.1f}"
    if unit == "%":
        return f"{num:,.1f}%"
    if unit == "x":
        return f"{num:,.2f}x"
    return f"{num:,.2f}"


def _build_company_overview_card_html(
    df_ind: pd.DataFrame,
    ticker: str,
    company_name: str,
    accent_color: str,
    is_holding: bool,
    weight_pct: float,
) -> str:
    """Build a responsive, non-truncating HTML KPI card for one company."""
    badge_text = (
        f"Portfolio Holding ({weight_pct:.1f}%)" if is_holding else "Industry Peer"
    )
    badge_bg = accent_color if is_holding else "#E2E8F0"
    badge_fg = "#FFFFFF" if is_holding else "#334155"

    tile_html_parts: List[str] = []
    for spec in OVERVIEW_KPI_SPECS:
        raw_val = _get_val(df_ind, spec["excel_label"], ticker, "9M/2026")
        display_val = _format_overview_kpi_value(raw_val, spec["unit"])
        exact_note = (
            f"Exact: {raw_val:,.2f}" if pd.notna(raw_val) else "Missing value"
        )
        tooltip_attr = html.escape(f"{spec['full_tooltip']} — {exact_note}")
        label_html = html.escape(spec["short_label"])
        unit_html = html.escape(spec["unit"])
        val_html = html.escape(display_val)

        tile_html_parts.append(
            f"""
            <div title="{tooltip_attr}" style="
                background: #F8FAFC;
                border: 1px solid #E2E8F0;
                border-radius: 8px;
                padding: 8px 6px;
                min-width: 0;
                display: flex;
                flex-direction: column;
                justify-content: space-between;
            ">
                <div style="
                    font-size: 12.5px;
                    font-weight: 600;
                    color: #334155;
                    line-height: 1.25;
                    min-height: 2.5em;
                    white-space: normal;
                    overflow-wrap: break-word;
                    word-break: normal;
                ">{label_html}</div>
                <div style="
                    font-size: clamp(18px, 1.3vw, 22px);
                    font-weight: 700;
                    color: #0F172A;
                    line-height: 1.2;
                    margin: 4px 0 2px 0;
                    white-space: nowrap;
                    overflow: visible;
                    text-overflow: clip;
                    font-variant-numeric: tabular-nums;
                ">{val_html}</div>
                <div style="
                    font-size: 11px;
                    font-weight: 500;
                    color: #64748B;
                    line-height: 1.1;
                ">{unit_html}</div>
            </div>
            """
        )

    tiles_joined = "".join(tile_html_parts)
    safe_ticker = html.escape(ticker)
    safe_name = html.escape(company_name)
    safe_badge = html.escape(badge_text)

    return f"""
    <div style="
        border: 1px solid #CBD5E1;
        border-top: 4px solid {accent_color};
        border-radius: 10px;
        padding: 14px 14px 12px 14px;
        background-color: #FFFFFF;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
        height: 100%;
    ">
        <div style="display:flex; justify-content:space-between; align-items:center; gap:8px;">
            <span style="font-size:21px; font-weight:800; color:{accent_color}; letter-spacing:0.2px;">
                {safe_ticker}
            </span>
            <span style="
                background-color:{badge_bg};
                color:{badge_fg};
                padding:3px 9px;
                border-radius:12px;
                font-size:11px;
                font-weight:600;
                white-space:nowrap;
            ">{safe_badge}</span>
        </div>
        <div style="font-size:13px; font-weight:500; color:#475569; margin-top:2px;">
            {safe_name}
        </div>
        <div style="font-size:11px; color:#64748B; margin:4px 0 10px 0;">
            Reporting Period: <b>9M/2026 (Q1–Q3 Cumulative)</b>
        </div>
        <div style="
            display: grid;
            grid-template-columns: repeat(3, minmax(0, 1fr));
            gap: 8px 6px;
        ">
            {tiles_joined}
        </div>
    </div>
    """


def _prepare_profitability_trend_df(
    df_ind: pd.DataFrame,
    metric_label: str,
    tickers: List[str],
) -> pd.DataFrame:
    """Build and validate a tidy long-form DataFrame (Ticker, Period, Value) for line plotting."""
    sub = df_ind[df_ind["Metric"] == metric_label].copy()
    ordered_tickers = [str(t) for t in tickers]
    records: List[Dict[str, Any]] = []

    for t in ordered_tickers:
        row_t = sub[sub["Ticker"].astype(str) == t]
        for p in PERIOD_CATEGORIES:
            raw_val = (
                row_t.iloc[0][p]
                if (not row_t.empty and p in row_t.columns)
                else np.nan
            )
            num_val = pd.to_numeric(raw_val, errors="coerce")
            records.append(
                {
                    "Ticker": t,
                    "Period": str(p),
                    "Value": float(num_val) if pd.notna(num_val) else np.nan,
                }
            )

    df_plot = pd.DataFrame(records)
    df_plot["Ticker"] = pd.Categorical(
        df_plot["Ticker"], categories=ordered_tickers, ordered=True
    )
    df_plot["Period"] = pd.Categorical(
        df_plot["Period"], categories=PERIOD_CATEGORIES, ordered=True
    )
    df_plot = df_plot.sort_values(["Ticker", "Period"]).reset_index(drop=True)
    return df_plot


def _make_period_bar_chart(
    df_ind: pd.DataFrame,
    metric_label: str,
    unit: str,
    tickers: List[str],
    colors: Dict[str, str],
    period: str,
    chart_title: str,
) -> go.Figure:
    """Build a single-period 3-company comparison bar chart with categorical X-axis."""
    ordered_tickers = [str(t) for t in tickers]
    vals = [_get_val(df_ind, metric_label, t, period) for t in ordered_tickers]
    y_clean = [float(v) if pd.notna(v) else None for v in vals]
    text_labels = [_fmt_metric_val(v, unit, pct_decimals=1) for v in vals]

    fig = go.Figure(
        data=[
            go.Bar(
                x=ordered_tickers,
                y=y_clean,
                marker_color=[colors[t] for t in ordered_tickers],
                text=text_labels,
                textposition="outside",
                cliponaxis=False,
                hovertemplate=(
                    "<b>%{x}</b><br>"
                    f"{metric_label} ({period}): "
                    "%{text}<extra></extra>"
                ),
            )
        ]
    )
    finite_vals = [v for v in vals if pd.notna(v)]
    y_max = max(finite_vals) * 1.22 if finite_vals and max(finite_vals) > 0 else None

    fig.update_xaxes(
        type="category",
        categoryorder="array",
        categoryarray=ordered_tickers,
        title_text=None,
    )
    fig.update_yaxes(
        title_text=unit,
        range=[0, y_max] if y_max else None,
        gridcolor="rgba(148,163,184,0.2)",
    )
    fig.update_layout(
        title=dict(text=chart_title, font=dict(size=14)),
        margin=dict(l=16, r=16, t=46, b=24),
        height=305,
        showlegend=False,
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
    )
    return fig


def _make_trend_line_chart(
    df_ind: pd.DataFrame,
    metric_label: str,
    unit: str,
    tickers: List[str],
    colors: Dict[str, str],
    chart_title: str,
) -> go.Figure:
    """Build a 2021–9M/2026 profitability line chart with explicit categorical X-axis."""
    ordered_tickers = [str(t) for t in tickers]
    df_plot = _prepare_profitability_trend_df(df_ind, metric_label, ordered_tickers)

    fig = go.Figure()
    for t in ordered_tickers:
        sub_t = df_plot[df_plot["Ticker"] == t].sort_values("Period")
        x_periods = [str(p) for p in sub_t["Period"].tolist()]
        y_values = [
            float(v) if pd.notna(v) else None for v in sub_t["Value"].tolist()
        ]

        fig.add_trace(
            go.Scatter(
                x=x_periods,
                y=y_values,
                mode="lines+markers",
                name=t,
                connectgaps=False,
                line=dict(color=colors[t], width=2.6),
                marker=dict(size=8, color=colors[t]),
                hovertemplate=(
                    f"<b>{t}</b><br>"
                    "Reporting Period: %{x}<br>"
                    f"{metric_label}: %{{y:.2f}}%<extra></extra>"
                ),
            )
        )

    fig.update_xaxes(
        type="category",
        categoryorder="array",
        categoryarray=PERIOD_CATEGORIES,
        tickmode="array",
        tickvals=PERIOD_CATEGORIES,
        ticktext=PERIOD_CATEGORIES,
        title_text=None,
    )
    fig.update_yaxes(
        title_text=unit,
        ticksuffix="%",
        gridcolor="rgba(148,163,184,0.2)",
    )
    fig.update_layout(
        title=dict(text=chart_title, font=dict(size=14), x=0.0, xanchor="left"),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1.0,
        ),
        margin=dict(l=20, r=20, t=58, b=28),
        height=325,
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
    )
    return fig


def _build_formatted_slice_table(
    df_ind: pd.DataFrame,
    metrics: List[str],
    tickers: List[str],
    period: str,
) -> pd.DataFrame:
    """Create a cleanly formatted comparison table for a subset of metrics in one period."""
    rows = []
    for m in metrics:
        sub = df_ind[df_ind["Metric"] == m]
        if sub.empty:
            continue
        unit = sub.iloc[0]["Unit"]
        row_dict: Dict[str, Any] = {"Indicator": m, "Unit": unit}
        for t in tickers:
            val = _get_val(df_ind, m, t, period)
            row_dict[t] = _fmt_metric_val(val, unit, pct_decimals=1)
        rows.append(row_dict)
    return pd.DataFrame(rows)


def _generate_industry_insights(
    industry_name: str,
    df_ind: pd.DataFrame,
    tickers: List[str],
    company_names: Dict[str, str],
) -> Dict[str, Any]:
    """Generate objective, data-grounded analytical insights strictly from Excel numbers."""
    rev_9m = {t: _get_val(df_ind, "Net Revenue", t, "9M/2026") for t in tickers}
    npat_9m = {t: _get_val(df_ind, "Net Profit After Tax", t, "9M/2026") for t in tickers}
    assets_9m = {t: _get_val(df_ind, "Total Assets", t, "9M/2026") for t in tickers}
    rev_25 = {t: _get_val(df_ind, "Net Revenue", t, "2025") for t in tickers}
    rev_21 = {t: _get_val(df_ind, "Net Revenue", t, "2021") for t in tickers}

    rev_leader = max(tickers, key=lambda t: rev_9m[t])
    npat_leader = max(tickers, key=lambda t: npat_9m[t])
    asset_leader = max(tickers, key=lambda t: assets_9m[t])

    gpm_9m = {t: _get_val(df_ind, "Gross Profit Margin (GPM, %)", t, "9M/2026") for t in tickers}
    npm_9m = {t: _get_val(df_ind, "Net Profit Margin (NPM, %)", t, "9M/2026") for t in tickers}
    roae_9m = {t: _get_val(df_ind, "Return on Average Equity (ROAE, %)", t, "9M/2026") for t in tickers}
    roaa_9m = {t: _get_val(df_ind, "Return on Average Assets (ROAA, %)", t, "9M/2026") for t in tickers}

    gpm_leader = max(tickers, key=lambda t: gpm_9m[t])
    npm_leader = max(tickers, key=lambda t: npm_9m[t])
    roae_leader = max(tickers, key=lambda t: roae_9m[t])
    roaa_leader = max(tickers, key=lambda t: roaa_9m[t])

    cr_9m = {t: _get_val(df_ind, "Current Ratio (CR, x)", t, "9M/2026") for t in tickers}
    da_9m = {t: _get_val(df_ind, "Debt-to-Total Assets Ratio (D/A, %)", t, "9M/2026") for t in tickers}
    de_9m = {t: _get_val(df_ind, "Debt-to-Equity Ratio (D/E, %)", t, "9M/2026") for t in tickers}
    icr_9m = {t: _get_val(df_ind, "Interest Coverage Ratio (ICR, x)", t, "9M/2026") for t in tickers}

    cr_leader = max(tickers, key=lambda t: cr_9m[t])
    da_lowest = min(tickers, key=lambda t: da_9m[t])
    de_lowest = min(tickers, key=lambda t: de_9m[t])

    pe_9m = {t: _get_val(df_ind, "Price-to-Earnings Ratio (P/E, x)", t, "9M/2026") for t in tickers}
    pb_9m = {t: _get_val(df_ind, "Price-to-Book Value Ratio (P/B, x)", t, "9M/2026") for t in tickers}
    eps_9m = {t: _get_val(df_ind, "Earnings per Share (EPS, VND)", t, "9M/2026") for t in tickers}
    bvps_9m = {t: _get_val(df_ind, "Book Value per Share (BVPS, VND)", t, "9M/2026") for t in tickers}

    pe_low = min(tickers, key=lambda t: pe_9m[t])
    pe_high = max(tickers, key=lambda t: pe_9m[t])
    pb_low = min(tickers, key=lambda t: pb_9m[t])
    pb_high = max(tickers, key=lambda t: pb_9m[t])

    rev_growth_21_25 = {
        t: ((rev_25[t] - rev_21[t]) / rev_21[t] * 100.0) if rev_21[t] else np.nan
        for t in tickers
    }
    fastest_rev_21_25 = max(tickers, key=lambda t: rev_growth_21_25[t])

    validation_flags: List[str] = []
    for _, row in df_ind.iterrows():
        t = row["Ticker"]
        m = row["Metric"]
        u = row["Unit"]
        for p in PERIOD_CATEGORIES:
            val = row[p]
            if pd.isna(val):
                validation_flags.append(f"**{t} – {m} ({p})**: Missing value (`NaN`).")
            elif val == 0:
                validation_flags.append(
                    f"**{t} – {m} ({p})**: Reported as `0` (verify whether zero interest expense or zero debt balance applies)."
                )
            elif u == "x" and val >= 1000:
                validation_flags.append(
                    f"**{t} – {m} ({p})**: Extreme multiple (`{val:,.2f}x`), typically caused by minimal denominator (e.g., negligible interest expense)."
                )
            elif "P/E" in m and val >= 100:
                validation_flags.append(
                    f"**{t} – {m} ({p})**: Elevated P/E (`{val:,.2f}x`), reflecting depressed trailing earnings in that period."
                )

    bullets = [
        (
            f"**Scale vs. Efficiency ({industry_name}):** **{rev_leader}** ({company_names[rev_leader]}) leads on top-line and bottom-line scale in 9M/2026 "
            f"(Net Revenue: **{rev_9m[rev_leader]:,.0f} VND bn**; NPAT: **{npat_9m[npat_leader]:,.0f} VND bn**; Total Assets: **{assets_9m[asset_leader]:,.0f} VND bn**). "
            f"However, scale does not automatically translate into the highest capital efficiency: **{gpm_leader}** leads Gross Profit Margin (**{gpm_9m[gpm_leader]:.1f}%**), "
            f"**{npm_leader}** leads Net Profit Margin (**{npm_9m[npm_leader]:.1f}%**), and **{roae_leader}** leads ROAE (**{roae_9m[roae_leader]:.1f}%**) and ROAA (**{roaa_9m[roaa_leader]:.1f}%**) in 9M/2026."
        ),
        (
            f"**Liquidity Position:** **{cr_leader}** maintains the highest short-term liquidity buffer in 9M/2026 with a Current Ratio of **{cr_9m[cr_leader]:.2f}x**, "
            f"compared with "
            + ", ".join(f"**{t}** ({cr_9m[t]:.2f}x)" for t in tickers if t != cr_leader)
            + "."
        ),
        (
            f"**Debt Structure & Solvency:** **{da_lowest}** exhibits the lowest Debt-to-Total Assets ratio in 9M/2026 (**{da_9m[da_lowest]:.1f}%**), while **{de_lowest}** carries the lowest Debt-to-Equity ratio (**{de_9m[de_lowest]:.1f}%**). "
            f"Across the peer group in 9M/2026, D/E ranges from **{min(de_9m.values()):.1f}%** to **{max(de_9m.values()):.1f}%**, and ICR stands at "
            + ", ".join(f"**{t}**: {icr_9m[t]:,.2f}x" for t in tickers)
            + "."
        ),
        (
            f"**Market Valuation & Per-Share Metrics (9M/2026):** Trailing P/E multiples span from **{pe_low}** (**{pe_9m[pe_low]:.2f}x**) to **{pe_high}** (**{pe_9m[pe_high]:.2f}x**), "
            f"while P/B multiples range from **{pb_low}** (**{pb_9m[pb_low]:.2f}x**) to **{pb_high}** (**{pb_9m[pb_high]:.2f}x**). "
            f"Trailing 4-quarter EPS is highest at **{max(tickers, key=lambda t: eps_9m[t])}** (**{max(eps_9m.values()):,.0f} VND**), and BVPS is highest at **{max(tickers, key=lambda t: bvps_9m[t])}** (**{max(bvps_9m.values()):,.0f} VND**)."
        ),
        (
            f"**Multi-Year Trajectory (FY 2021 – FY 2025 & 9M/2026):** Over the full-year 2021–2025 window, **{fastest_rev_21_25}** recorded the largest cumulative Net Revenue expansion "
            f"(**{rev_growth_21_25[fastest_rev_21_25]:+.1f}%**, from {rev_21[fastest_rev_21_25]:,.0f} to {rev_25[fastest_rev_21_25]:,.0f} VND bn). "
            f"Note that 9M/2026 figures reflect three quarters (Q1–Q3/2026) and are kept unannualized for direct comparison."
        ),
    ]

    return {
        "bullets": bullets,
        "validation_flags": validation_flags,
    }


def render_page() -> None:
    """Render Section 02 – Market & Company Analysis."""
    dataset = load_industry_comparison()
    source_file = dataset["source_file"]

    st.title("Section 02 – Market & Company Analysis")
    st.caption(
        f"Source: `{source_file}` | Interactive cross-company peer benchmarking across 3 industries "
        f"(FY 2021–2025 full-year figures and unannualized 9M/2026 Q1–Q3 figures)."
    )

    # -------------------------------------------------------------------------
    # Industry Selection Control (3 highlighted buttons; default = Healthcare)
    # -------------------------------------------------------------------------
    if "s02_selected_industry" not in st.session_state:
        st.session_state["s02_selected_industry"] = INDUSTRY_ORDER[0]

    btn_cols = st.columns(3)
    for idx, industry_name in enumerate(INDUSTRY_ORDER):
        cfg = INDUSTRY_COMPANIES[industry_name]
        tickers_str = " · ".join(cfg["tickers"])
        is_selected = st.session_state["s02_selected_industry"] == industry_name
        btn_label = f"{'✓ ' if is_selected else ''}{industry_name} ({tickers_str})"
        with btn_cols[idx]:
            if st.button(
                btn_label,
                key=f"s02_ind_btn_{idx}",
                type="primary" if is_selected else "secondary",
                use_container_width=True,
            ):
                st.session_state["s02_selected_industry"] = industry_name
                st.rerun()

    selected_industry: str = st.session_state["s02_selected_industry"]
    ind_cfg = INDUSTRY_COMPANIES[selected_industry]
    tickers: List[str] = ind_cfg["tickers"]
    company_names: Dict[str, str] = ind_cfg["company_names"]
    colors: Dict[str, str] = ind_cfg["colors"]
    holding_ticker: str = ind_cfg["portfolio_holding"]
    df_ind: pd.DataFrame = dataset["by_industry"][selected_industry]
    sheet_meta: Dict[str, str] = dataset["sheet_meta"][selected_industry]

    st.divider()

    # -------------------------------------------------------------------------
    # Section A – Industry Overview
    # -------------------------------------------------------------------------
    st.subheader(f"Section A – Industry Overview: {selected_industry}")
    st.caption(
        f"Worksheet: `{sheet_meta['sheet']}` | Companies: **{', '.join(tickers)}** | "
        "Latest Reporting Period: **9M/2026 (Q1–Q3/2026 Cumulative, Unannualized)** — "
        "Units: Revenue & NPAT in **VND bn**; GPM, NPM & ROAE in **%**; Current Ratio in **x**."
    )

    card_cols = st.columns(3, gap="medium")
    for idx, ticker in enumerate(tickers):
        with card_cols[idx]:
            is_holding = ticker == holding_ticker
            weight_pct = APPROVED_WEIGHTS.get(ticker, 0.0) * 100.0
            card_html = _build_company_overview_card_html(
                df_ind=df_ind,
                ticker=ticker,
                company_name=company_names[ticker],
                accent_color=colors[ticker],
                is_holding=is_holding,
                weight_pct=weight_pct,
            )
            st.markdown(card_html, unsafe_allow_html=True)

    st.divider()

    # -------------------------------------------------------------------------
    # Section B – Financial Performance Comparison
    # -------------------------------------------------------------------------
    st.subheader("Section B – Financial Performance Comparison (VND billion)")
    perf_ctrl_col1, perf_ctrl_col2 = st.columns([1.4, 2.6])
    with perf_ctrl_col1:
        perf_period = st.selectbox(
            "Select Reporting Period (Financial Scale)",
            options=PERIOD_CATEGORIES,
            index=len(PERIOD_CATEGORIES) - 1,
            key="s02_perf_period",
        )
    with perf_ctrl_col2:
        st.info(
            f"Showing **{PERIOD_DISPLAY_LABELS[perf_period]}** in **VND billion**. "
            + (
                "9M/2026 reflects cumulative Q1–Q3/2026 performance and is not annualized."
                if perf_period == "9M/2026"
                else "Full-year audited/reported financial figures."
            )
        )

    perf_metrics = [
        ("Net Revenue", f"1. Net Revenue ({perf_period})"),
        ("Gross Profit", f"2. Gross Profit ({perf_period})"),
        ("Net Profit After Tax", f"3. Net Profit After Tax ({perf_period})"),
        ("Total Assets", f"4. Total Assets ({perf_period})"),
    ]
    b_row1 = st.columns(2)
    b_row2 = st.columns(2)
    b_grid = [b_row1[0], b_row1[1], b_row2[0], b_row2[1]]
    for idx, (m_name, c_title) in enumerate(perf_metrics):
        with b_grid[idx]:
            fig_b = _make_period_bar_chart(
                df_ind=df_ind,
                metric_label=m_name,
                unit="VND bn",
                tickers=tickers,
                colors=colors,
                period=perf_period,
                chart_title=c_title,
            )
            st.plotly_chart(fig_b, use_container_width=True)

    st.divider()

    # -------------------------------------------------------------------------
    # Section C – Profitability Analysis (2021 – 9M/2026)
    # -------------------------------------------------------------------------
    st.subheader("Section C – Profitability Analysis (2021 – 9M/2026)")
    st.caption(
        "Multi-year profitability trajectory across FY 2021–2025 and 9M/2026 (Q1–Q3, Unannualized). "
        "Note: ROAE and ROAA in 9M/2026 reflect 9-month unannualized return ratios as reported in Excel."
    )

    prof_metrics = [
        ("Gross Profit Margin (GPM, %)", "Gross Profit Margin (GPM, %)"),
        ("Net Profit Margin (NPM, %)", "Net Profit Margin (NPM, %)"),
        ("Return on Average Equity (ROAE, %)", "Return on Average Equity (ROAE, %)"),
        ("Return on Average Assets (ROAA, %)", "Return on Average Assets (ROAA, %)"),
    ]
    c_row1 = st.columns(2)
    c_row2 = st.columns(2)
    c_grid = [c_row1[0], c_row1[1], c_row2[0], c_row2[1]]
    for idx, (m_name, c_title) in enumerate(prof_metrics):
        with c_grid[idx]:
            fig_c = _make_trend_line_chart(
                df_ind=df_ind,
                metric_label=m_name,
                unit="%",
                tickers=tickers,
                colors=colors,
                chart_title=c_title,
            )
            st.plotly_chart(fig_c, use_container_width=True)

    prof_table_rows = []
    for m_name, _ in prof_metrics:
        for t in tickers:
            r_obj: Dict[str, Any] = {"Profitability Ratio": m_name, "Company": t}
            for p in PERIOD_CATEGORIES:
                r_obj[p] = _fmt_metric_val(
                    _get_val(df_ind, m_name, t, p), "%", pct_decimals=1
                )
            prof_table_rows.append(r_obj)
    st.dataframe(
        pd.DataFrame(prof_table_rows),
        use_container_width=True,
        hide_index=True,
    )

    st.divider()

    # -------------------------------------------------------------------------
    # Section D – Liquidity & Solvency Analysis
    # -------------------------------------------------------------------------
    st.subheader("Section D – Liquidity & Solvency Analysis")
    solv_ctrl1, solv_ctrl2 = st.columns([1.4, 2.6])
    with solv_ctrl1:
        solv_period = st.selectbox(
            "Select Reporting Period (Liquidity & Solvency)",
            options=PERIOD_CATEGORIES,
            index=len(PERIOD_CATEGORIES) - 1,
            key="s02_solv_period",
        )
    with solv_ctrl2:
        st.caption(
            "**Unit & Directionality Note:** Current Ratio (CR) and Interest Coverage Ratio (ICR) are "
            "measured in **multiples (x)**, whereas Debt-to-Total Assets (D/A) and Debt-to-Equity (D/E) are "
            "measured in **percentages (%)**. Higher CR and ICR indicate stronger short-term liquidity and "
            "interest-servicing capacity (though very high CR may also reflect conservative working-capital deployment), "
            "whereas **lower D/A and D/E** indicate lower financial leverage and a more conservative balance sheet."
        )

    d_row1 = st.columns(2)
    with d_row1[0]:
        st.plotly_chart(
            _make_period_bar_chart(
                df_ind=df_ind,
                metric_label="Current Ratio (CR, x)",
                unit="x",
                tickers=tickers,
                colors=colors,
                period=solv_period,
                chart_title=f"Current Ratio (CR, x) – {solv_period}",
            ),
            use_container_width=True,
        )
    with d_row1[1]:
        icr_vals = [_get_val(df_ind, "Interest Coverage Ratio (ICR, x)", t, solv_period) for t in tickers]
        pos_icr = [v for v in icr_vals if pd.notna(v) and v > 0]
        use_log_icr = len(pos_icr) >= 2 and (max(pos_icr) / min(pos_icr) > 50)
        fig_icr = _make_period_bar_chart(
            df_ind=df_ind,
            metric_label="Interest Coverage Ratio (ICR, x)",
            unit="x",
            tickers=tickers,
            colors=colors,
            period=solv_period,
            chart_title=(
                f"Interest Coverage Ratio (ICR, x) – {solv_period}"
                + (" [Log Scale]" if use_log_icr else "")
            ),
        )
        if use_log_icr:
            fig_icr.update_yaxes(type="log", range=None)
        st.plotly_chart(fig_icr, use_container_width=True)

    d_row2 = st.columns(2)
    with d_row2[0]:
        st.plotly_chart(
            _make_period_bar_chart(
                df_ind=df_ind,
                metric_label="Debt-to-Total Assets Ratio (D/A, %)",
                unit="%",
                tickers=tickers,
                colors=colors,
                period=solv_period,
                chart_title=f"Debt-to-Total Assets Ratio (D/A, %) – {solv_period}",
            ),
            use_container_width=True,
        )
    with d_row2[1]:
        st.plotly_chart(
            _make_period_bar_chart(
                df_ind=df_ind,
                metric_label="Debt-to-Equity Ratio (D/E, %)",
                unit="%",
                tickers=tickers,
                colors=colors,
                period=solv_period,
                chart_title=f"Debt-to-Equity Ratio (D/E, %) – {solv_period}",
            ),
            use_container_width=True,
        )

    df_solv_tbl = _build_formatted_slice_table(
        df_ind=df_ind,
        metrics=[
            "Current Ratio (CR, x)",
            "Interest Coverage Ratio (ICR, x)",
            "Debt-to-Total Assets Ratio (D/A, %)",
            "Debt-to-Equity Ratio (D/E, %)",
        ],
        tickers=tickers,
        period=solv_period,
    )
    st.dataframe(df_solv_tbl, use_container_width=True, hide_index=True)

    st.divider()

    # -------------------------------------------------------------------------
    # Section E – Market Valuation & Per-Share Indicators
    # -------------------------------------------------------------------------
    st.subheader("Section E – Market Valuation & Per-Share Indicators")
    val_ctrl1, val_ctrl2 = st.columns([1.4, 2.6])
    with val_ctrl1:
        val_period = st.selectbox(
            "Select Reporting Period (Valuation & Per-Share)",
            options=PERIOD_CATEGORIES,
            index=len(PERIOD_CATEGORIES) - 1,
            key="s02_val_period",
        )
    with val_ctrl2:
        st.caption(
            "**Valuation Interpretation Note:** P/E and P/B are expressed in **multiples (x)**, while EPS "
            "(trailing 4 quarters) and BVPS are expressed in **VND/share**. A lower P/E or P/B multiple does "
            "not automatically indicate undervaluation—multiples must be assessed alongside ROAE, earnings "
            "growth consistency, and leverage risk."
        )

    e_row1 = st.columns(2)
    with e_row1[0]:
        st.plotly_chart(
            _make_period_bar_chart(
                df_ind=df_ind,
                metric_label="Price-to-Earnings Ratio (P/E, x)",
                unit="x",
                tickers=tickers,
                colors=colors,
                period=val_period,
                chart_title=f"Price-to-Earnings Ratio (P/E, x) – {val_period}",
            ),
            use_container_width=True,
        )
    with e_row1[1]:
        st.plotly_chart(
            _make_period_bar_chart(
                df_ind=df_ind,
                metric_label="Price-to-Book Value Ratio (P/B, x)",
                unit="x",
                tickers=tickers,
                colors=colors,
                period=val_period,
                chart_title=f"Price-to-Book Value Ratio (P/B, x) – {val_period}",
            ),
            use_container_width=True,
        )

    e_row2 = st.columns(2)
    with e_row2[0]:
        st.plotly_chart(
            _make_period_bar_chart(
                df_ind=df_ind,
                metric_label="Earnings per Share (EPS, VND)",
                unit="VND",
                tickers=tickers,
                colors=colors,
                period=val_period,
                chart_title=f"Earnings per Share (EPS, VND) – {val_period}",
            ),
            use_container_width=True,
        )
    with e_row2[1]:
        st.plotly_chart(
            _make_period_bar_chart(
                df_ind=df_ind,
                metric_label="Book Value per Share (BVPS, VND)",
                unit="VND",
                tickers=tickers,
                colors=colors,
                period=val_period,
                chart_title=f"Book Value per Share (BVPS, VND) – {val_period}",
            ),
            use_container_width=True,
        )

    df_val_tbl = _build_formatted_slice_table(
        df_ind=df_ind,
        metrics=[
            "Price-to-Earnings Ratio (P/E, x)",
            "Price-to-Book Value Ratio (P/B, x)",
            "Earnings per Share (EPS, VND)",
            "Book Value per Share (BVPS, VND)",
        ],
        tickers=tickers,
        period=val_period,
    )
    st.dataframe(df_val_tbl, use_container_width=True, hide_index=True)

    st.divider()

    # -------------------------------------------------------------------------
    # Section F – Detailed Financial Comparison Table (All 18 Indicators)
    # -------------------------------------------------------------------------
    st.subheader("Section F – Detailed Financial Comparison Table (All 18 Indicators)")
    f_ctrl1, f_ctrl2 = st.columns([1.4, 2.6])
    with f_ctrl1:
        detail_period = st.selectbox(
            "Select Reporting Period (Full 18-Metric Matrix)",
            options=PERIOD_CATEGORIES,
            index=len(PERIOD_CATEGORIES) - 1,
            key="s02_detail_period",
        )
    with f_ctrl2:
        st.caption(
            f"Showing all 18 indicators across 5 categories for **{PERIOD_DISPLAY_LABELS[detail_period]}**. "
            "Green cell shading highlights the strongest peer value only where directionally unambiguous "
            "(higher revenue/profit/margins/ROAE/ROAA/CR/ICR/EPS/BVPS; lower D/A and D/E). Balance sheet "
            "totals and valuation multiples (P/E, P/B) are left unshaded because higher or lower values are "
            "not automatically superior."
        )

    raw_rows = []
    disp_rows = []
    for item in INDUSTRY_METRIC_CATALOG:
        m_label = item["label"]
        grp = item["group"]
        unit = item["unit"]
        direction = item["direction"]

        num_vals = {t: _get_val(df_ind, m_label, t, detail_period) for t in tickers}
        valid_nums = {t: v for t, v in num_vals.items() if pd.notna(v)}

        winner_ticker = ""
        if valid_nums and direction in {"higher", "lower"}:
            if direction == "higher":
                best_val = max(valid_nums.values())
            else:
                best_val = min(valid_nums.values())
            winners = [
                t
                for t, v in valid_nums.items()
                if np.isclose(v, best_val, rtol=1e-9, atol=1e-9)
            ]
            if len(winners) == 1:
                winner_ticker = winners[0]

        d_row: Dict[str, Any] = {
            "Category": grp,
            "Financial Indicator": m_label,
            "Unit": unit,
        }
        r_row: Dict[str, Any] = {
            "Category": grp,
            "Financial Indicator": m_label,
            "Unit": unit,
            "_winner": winner_ticker,
        }
        for t in tickers:
            d_row[t] = _fmt_metric_val(num_vals[t], unit, pct_decimals=1)
            r_row[t] = num_vals[t]

        disp_rows.append(d_row)
        raw_rows.append(r_row)

    df_disp_18 = pd.DataFrame(disp_rows)
    df_raw_18 = pd.DataFrame(raw_rows)

    def _highlight_strongest(row: pd.Series) -> List[str]:
        styles = [""] * len(row)
        win = df_raw_18.loc[row.name, "_winner"]
        if win and win in row.index:
            col_idx = list(row.index).index(win)
            styles[col_idx] = (
                "background-color: rgba(22, 163, 74, 0.16); font-weight: 700;"
            )
        return styles

    styled_18 = df_disp_18.style.apply(_highlight_strongest, axis=1)
    st.dataframe(
        styled_18,
        use_container_width=True,
        hide_index=True,
        height=690,
    )

    st.divider()

    # -------------------------------------------------------------------------
    # Analytical Insights (Strictly Grounded in Excel Figures)
    # -------------------------------------------------------------------------
    st.subheader(f"Analytical Insights – {selected_industry}")
    insights = _generate_industry_insights(
        industry_name=selected_industry,
        df_ind=df_ind,
        tickers=tickers,
        company_names=company_names,
    )
    for bullet in insights["bullets"]:
        st.markdown(f"- {bullet}")

    if insights["validation_flags"]:
        with st.expander(
            f"Data Validation & Extreme/Zero Figure Flags ({len(insights['validation_flags'])} noted in `{sheet_meta['sheet']}`)",
            expanded=True,
        ):
            st.caption(
                "Zero and extreme figures from the Excel source are preserved without alteration and flagged below for analytical validation:"
            )
            for flag in insights["validation_flags"]:
                st.markdown(f"- {flag}")


render = render_page


def main() -> None:
    render_page()


if __name__ == "__main__":
    main()
