"""
Section 04 – Portfolio Monitoring, Risk Ratios & Scenario Analysis
Group 6 Advisory | MBA BUS520
"""

from __future__ import annotations

import html
import re
from typing import Any

import numpy as np
import pandas as pd
import streamlit as st

try:
    import plotly.graph_objects as go

    HAS_PLOTLY = True
except ImportError:
    HAS_PLOTLY = False


# ==============================================================================
# 1. BRAND PALETTE & SEMANTIC CONDITIONAL COLORS
# ==============================================================================
BRAND_NAVY = "#0F2537"
BRAND_NAVY_MID = "#1E3A5F"
BRAND_ORANGE = "#E86C1F"
BRAND_ORANGE_SOFT = "#FFF7ED"
BRAND_ORANGE_BORDER = "#FDBA74"

NEUTRAL_BG = "#F8FAFC"
NEUTRAL_CARD = "#FFFFFF"
NEUTRAL_BORDER = "#E2E8F0"
TEXT_PRIMARY = "#0F172A"
TEXT_SECONDARY = "#334155"
TEXT_MUTED = "#64748B"

# Conditional Formatting Palette (< 0 Red, > 0 Green, = 0 Neutral Gray)
COLOR_POS = "#15803D"
BG_POS = "#F0FDF4"
COLOR_NEG = "#DC2626"
BG_NEG = "#FEF2F2"
COLOR_ZERO = "#64748B"
BG_ZERO = "#F1F5F9"
COLOR_WARN = "#D97706"
BG_WARN = "#FFFBEB"

ZERO_TOL = 1e-12

RATIO_EXPLANATIONS: dict[str, str] = {
    "Sharpe Ratio": "Measures the return earned relative to the portfolio's total risk.",
    "Jensen's Alpha": "Shows whether the portfolio outperformed or underperformed the return expected under CAPM.",
    "Information Ratio": "Measures how consistently the portfolio outperforms its benchmark relative to tracking error.",
    "Treynor Ratio": "Measures excess return relative to market risk.",
}


# ==============================================================================
# 2. DATA LOADER HOOK (PRESERVE EXISTING WORKBOOK & SHEET LOGIC HERE)
# ==============================================================================
def get_monitoring_bundle() -> dict[str, Any] | None:
    # Paste your original workbook-loading & calculation code here
    # (reading your Excel files and sheets exactly as before)
    ...
    return mon_bundle
def get_monitoring_bundle() -> dict[str, Any] | None:
    """
    Returns the precomputed `mon_bundle` dictionary without altering any
    workbook paths, worksheet names, or financial calculations.

    Integration note:
    If your existing file defines a loader function (e.g., `load_mon_bundle()`
    or `build_monitoring_bundle()`) above line 218, call it here or paste its
    body inside this function.
    """
    if isinstance(st.session_state.get("mon_bundle"), dict):
        return st.session_state["mon_bundle"]

    # Attempt automatic import from common project loader modules if present
    loader_candidates = [
        ("utils.monitoring_loader", "load_monitoring_bundle"),
        ("utils.monitoring_loader", "build_monitoring_bundle"),
        ("utils.data_loader", "load_monitoring_bundle"),
        ("services.portfolio_monitoring", "build_monitoring_bundle"),
        ("src.portfolio_monitoring", "build_monitoring_bundle"),
    ]
    for mod_name, fn_name in loader_candidates:
        try:
            mod = __import__(mod_name, fromlist=[fn_name])
            loader_fn = getattr(mod, fn_name, None)
            if callable(loader_fn):
                bundle = loader_fn()
                if isinstance(bundle, dict):
                    st.session_state["mon_bundle"] = bundle
                    return bundle
        except Exception:
            continue

    return None


# ==============================================================================
# 3. GLOBAL STYLES & UI SANITIZATION HELPERS
# ==============================================================================
def inject_section04_styles() -> None:
    st.markdown(
        f"""
        <style>
        .s04-hero {{
            background: linear-gradient(135deg, {BRAND_NAVY} 0%, {BRAND_NAVY_MID} 100%);
            border-bottom: 4px solid {BRAND_ORANGE};
            border-radius: 12px;
            padding: 20px 24px;
            margin-bottom: 1.25rem;
            color: #FFFFFF;
        }}
        .s04-hero-tag {{
            display: inline-block;
            background: rgba(232, 108, 31, 0.2);
            border: 1px solid {BRAND_ORANGE};
            color: #FED7AA;
            font-size: 0.75rem;
            font-weight: 700;
            letter-spacing: 0.05em;
            text-transform: uppercase;
            padding: 2px 10px;
            border-radius: 999px;
            margin-bottom: 8px;
        }}
        .s04-hero h1 {{
            color: #FFFFFF;
            font-size: 1.55rem;
            font-weight: 700;
            margin: 0 0 6px 0;
            line-height: 1.25;
        }}
        .s04-hero-meta {{
            color: #CBD5E1;
            font-size: 0.85rem;
            margin: 0;
        }}
        .s04-section-header {{
            border-left: 4px solid {BRAND_ORANGE};
            padding: 2px 0 2px 14px;
            margin: 1.5rem 0 0.85rem 0;
        }}
        .s04-section-header h3 {{
            color: {BRAND_NAVY};
            font-size: 1.15rem;
            font-weight: 700;
            margin: 0;
        }}
        .s04-section-caption {{
            color: {TEXT_MUTED};
            font-size: 0.83rem;
            margin-top: 3px;
        }}
        .s04-card {{
            background: {NEUTRAL_CARD};
            border: 1px solid {NEUTRAL_BORDER};
            border-top: 3px solid {BRAND_NAVY};
            border-radius: 10px;
            padding: 15px 16px;
            height: 100%;
            box-shadow: 0 1px 3px rgba(15, 37, 55, 0.05);
        }}
        .s04-card-label {{
            color: {TEXT_SECONDARY};
            font-size: 0.84rem;
            font-weight: 600;
            margin-bottom: 6px;
        }}
        .s04-card-value {{
            font-size: 1.55rem;
            font-weight: 700;
            line-height: 1.2;
            margin-bottom: 6px;
        }}
        .s04-card-sub {{
            color: {TEXT_MUTED};
            font-size: 0.81rem;
            line-height: 1.4;
        }}
        .s04-explainer {{
            background: {NEUTRAL_BG};
            border: 1px solid {NEUTRAL_BORDER};
            border-left: 4px solid {BRAND_NAVY_MID};
            border-radius: 8px;
            padding: 11px 15px;
            color: {TEXT_SECONDARY};
            font-size: 0.88rem;
            line-height: 1.45;
            margin-bottom: 12px;
        }}
        .s04-period-badge {{
            display: inline-flex;
            align-items: center;
            gap: 6px;
            background: {BRAND_ORANGE_SOFT};
            color: #9A3412;
            border: 1px solid {BRAND_ORANGE_BORDER};
            border-radius: 999px;
            padding: 4px 13px;
            font-size: 0.81rem;
            font-weight: 600;
            margin: 4px 0 12px 0;
        }}
        .s04-support-strip {{
            background: {NEUTRAL_BG};
            border: 1px solid {NEUTRAL_BORDER};
            border-radius: 10px;
            padding: 11px 16px;
            margin-top: 12px;
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(175px, 1fr));
            gap: 10px 16px;
        }}
        .s04-support-item {{
            font-size: 0.82rem;
            color: {TEXT_PRIMARY};
        }}
        .s04-support-item span {{
            display: block;
            color: {TEXT_MUTED};
            font-size: 0.76rem;
            font-weight: 500;
            margin-bottom: 1px;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def sanitize_ui_text(text: Any, fallback: str = "") -> str:
    """
    Strip Excel workbook filenames (.xlsx/.xls) and internal worksheet labels
    from any text displayed in the dashboard UI.
    """
    if text is None:
        return fallback
    cleaned = str(text)
    cleaned = re.sub(
        r"[\w\s\-\.\(\)\[\]\u00C0-\u024F]+\.(?:xlsx|xls|csv)\b",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"\b(?:4\.4\s*Benchmark|4\.2\s*-\s*4\.3|4\.2-4\.3|Sheet\s*\d+|Tab\s*\d+)\b",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" |:-–—•")
    return cleaned if cleaned else fallback


def render_section_header(title: str, caption: str) -> None:
    safe_title = html.escape(sanitize_ui_text(title, title))
    safe_caption = html.escape(sanitize_ui_text(caption, caption))
    st.markdown(
        f"""
        <div class="s04-section-header">
            <h3>{safe_title}</h3>
            <div class="s04-section-caption">{safe_caption}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ==============================================================================
# 4. CONDITIONAL FORMATTING & SCHEMA HELPERS
# ==============================================================================
def _to_float(val: Any) -> float | None:
    if val is None:
        return None
    if isinstance(val, (int, float, np.number)):
        f = float(val)
        return None if np.isnan(f) else f
    try:
        s = str(val).strip().replace(",", "").replace("%", "").replace("$", "")
        if not s or s in {"-", "—", "N/A", "nan", "None"}:
            return None
        return float(s)
    except ValueError:
        return None


def get_sign_color(val: Any) -> str:
    """< 0 -> Red, > 0 -> Green, == 0 or missing -> Neutral Gray."""
    num = _to_float(val)
    if num is None or abs(num) <= ZERO_TOL:
        return COLOR_ZERO
    return COLOR_POS if num > 0 else COLOR_NEG


def style_signed_cell(val: Any) -> str:
    color = get_sign_color(val)
    weight = "600" if color != COLOR_ZERO else "400"
    return f"color: {color}; font-weight: {weight};"


def style_financial_dataframe(
    df: pd.DataFrame,
    signed_cols: list[str] | None = None,
    format_map: dict[str, str] | None = None,
    extra_col_stylers: dict[str, Any] | None = None,
):
    """Apply consistent conditional formatting across Section 04 tables."""
    styler = df.style
    if signed_cols:
        valid_signed = [c for c in signed_cols if c in df.columns]
        if valid_signed:
            styler = styler.map(style_signed_cell, subset=valid_signed)

    if extra_col_stylers:
        for col_name, fn in extra_col_stylers.items():
            if col_name in df.columns:
                styler = styler.map(fn, subset=[col_name])

    if format_map:
        valid_fmt = {k: v for k, v in format_map.items() if k in df.columns}
        if valid_fmt:
            styler = styler.format(valid_fmt, na_rep="—")

    return styler


def render_kpi_card(
    label: str,
    value: Any,
    fmt: str = "{:+.2%}",
    subtitle: str = "",
    conditional: bool = True,
) -> None:
    """Render a KPI card with strict red/green/gray coloring when `conditional=True`."""
    num = _to_float(value)
    if num is None:
        display_val = "—"
        color = COLOR_ZERO
    else:
        clean_num = 0.0 if abs(num) <= ZERO_TOL else num
        display_val = fmt.format(clean_num)
        color = get_sign_color(clean_num) if conditional else BRAND_NAVY

    sub_html = (
        f'<div class="s04-card-sub">{html.escape(sanitize_ui_text(subtitle, subtitle))}</div>'
        if subtitle
        else ""
    )

    st.markdown(
        f"""
        <div class="s04-card">
            <div class="s04-card-label">{html.escape(label)}</div>
            <div class="s04-card-value" style="color: {color};">{html.escape(display_val)}</div>
            {sub_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def _pick_key(mapping: dict[str, Any], candidates: list[str], default: Any = None) -> Any:
    if not isinstance(mapping, dict):
        return default
    lower_lookup = {str(k).strip().lower(): v for k, v in mapping.items()}
    for cand in candidates:
        if cand in mapping:
            return mapping[cand]
        lc = cand.strip().lower()
        if lc in lower_lookup:
            return lower_lookup[lc]
    return default


def _pick_col(df: pd.DataFrame, candidates: list[str]) -> str | None:
    if df is None or df.empty:
        return None
    lower_cols = {str(c).strip().lower(): c for c in df.columns}
    for cand in candidates:
        if cand in df.columns:
            return cand
        lc = cand.strip().lower()
        if lc in lower_cols:
            return lower_cols[lc]
    return None


def _detect_signed_columns(df: pd.DataFrame, exclude: set[str] | None = None) -> list[str]:
    """Identify return, P&L, alpha, spread, and difference columns for red/green/gray styling."""
    exclude = exclude or set()
    keywords = (
        "return",
        "pnl",
        "p&l",
        "profit",
        "loss",
        "gain",
        "diff",
        "excess",
        "active",
        "alpha",
        "outperform",
        "relative",
        "change",
        "sharpe",
        "treynor",
        "information",
        "spread",
    )
    signed = []
    for col in df.columns:
        if col in exclude:
            continue
        col_l = str(col).lower()
        if any(kw in col_l for kw in keywords) and pd.api.types.is_numeric_dtype(df[col]):
            signed.append(col)
    return signed


def _infer_format_map(df: pd.DataFrame) -> dict[str, str]:
    fmt_map: dict[str, str] = {}
    for col in df.columns:
        if not pd.api.types.is_numeric_dtype(df[col]):
            continue
        col_l = str(col).lower()
        if any(k in col_l for k in ("return", "weight", "alloc", "pct", "%", "alpha", "vol", "error", "rate", "drawdown")):
            fmt_map[col] = "{:+.2%}" if any(s in col_l for s in ("return", "alpha", "excess", "diff", "gain")) else "{:.2%}"
        elif any(k in col_l for k in ("ratio", "beta", "sharpe", "treynor", "information")):
            fmt_map[col] = "{:+.2f}" if "beta" not in col_l else "{:.2f}"
        elif any(k in col_l for k in ("pnl", "p&l", "profit", "loss", "gain", "diff")):
            fmt_map[col] = "{:+,.2f}"
        else:
            fmt_map[col] = "{:,.2f}"
    return fmt_map


# ==============================================================================
# 5. SECTION A – PORTFOLIO PERFORMANCE OVERVIEW
# ==============================================================================
def render_section_a_overview(mon_bundle: dict[str, Any], df_weekly: pd.DataFrame) -> None:
    render_section_header(
        "A. Portfolio Performance Overview",
        "Monitoring Period: 26 Oct – 04 Dec 2026 | Data as of: 04 Dec 2026",
    )

    kpis = _pick_key(mon_bundle, ["kpis", "summary_kpis", "portfolio_kpis", "overview"], {}) or {}

    initial_val = _pick_key(kpis, ["initial_value", "Initial Value", "starting_capital", "Cost Basis"])
    current_val = _pick_key(kpis, ["current_value", "Current Value", "ending_value", "Portfolio Value"])
    total_pnl = _pick_key(kpis, ["total_pnl", "Portfolio Profit/Loss", "Profit/Loss", "PnL", "Net PnL"])
    cum_return = _pick_key(kpis, ["cumulative_return", "Portfolio Cumulative Return", "Cumulative Return", "Total Return"])
    bench_return = _pick_key(kpis, ["benchmark_return", "Benchmark Return", "Benchmark Cumulative Return"])
    rel_perf = _pick_key(kpis, ["excess_return", "Relative Performance", "Active Return", "Outperformance"])

    # Derive missing headline KPIs strictly from existing series if not pre-packaged in `kpis`
    if not df_weekly.empty:
        port_val_col = _pick_col(df_weekly, ["Portfolio Value", "portfolio_value", "NAV", "nav", "Equity Value"])
        port_ret_col = _pick_col(df_weekly, ["Portfolio Cumulative Return", "Cumulative Return", "portfolio_cum_return", "Portfolio Return"])
        bench_ret_col = _pick_col(df_weekly, ["Benchmark Cumulative Return", "Benchmark Return", "benchmark_cum_return"])

        if port_val_col:
            s_val = pd.to_numeric(df_weekly[port_val_col], errors="coerce").dropna()
            if len(s_val) >= 1:
                if initial_val is None:
                    initial_val = float(s_val.iloc[0])
                if current_val is None:
                    current_val = float(s_val.iloc[-1])
                if total_pnl is None and len(s_val) >= 2:
                    total_pnl = float(s_val.iloc[-1] - s_val.iloc[0])
        if cum_return is None and port_ret_col:
            s_ret = pd.to_numeric(df_weekly[port_ret_col], errors="coerce").dropna()
            if len(s_ret) >= 1:
                cum_return = float(s_ret.iloc[-1])
        if bench_return is None and bench_ret_col:
            s_b = pd.to_numeric(df_weekly[bench_ret_col], errors="coerce").dropna()
            if len(s_b) >= 1:
                bench_return = float(s_b.iloc[-1])

    if rel_perf is None and _to_float(cum_return) is not None and _to_float(bench_return) is not None:
        rel_perf = float(_to_float(cum_return) - _to_float(bench_return))

    c1, c2, c3, c4 = st.columns(4, gap="medium")
    with c1:
        render_kpi_card(
            label="Current Portfolio Value",
            value=current_val,
            fmt="{:,.2f}",
            subtitle=f"Initial Capital: {_to_float(initial_val):,.2f}" if _to_float(initial_val) is not None else "Active portfolio valuation",
            conditional=False,
        )
    with c2:
        render_kpi_card(
            label="Portfolio Profit / Loss",
            value=total_pnl,
            fmt="{:+,.2f}",
            subtitle="Net unrealized & realized gain/loss",
            conditional=True,
        )
    with c3:
        render_kpi_card(
            label="Portfolio Cumulative Return",
            value=cum_return,
            fmt="{:+.2%}",
            subtitle="Cumulative return over monitoring window",
            conditional=True,
        )
    with c4:
        render_kpi_card(
            label="Relative Performance vs. Benchmark",
            value=rel_perf,
            fmt="{:+.2%}",
            subtitle=f"Benchmark Return: {_to_float(bench_return):+.2%}" if _to_float(bench_return) is not None else "Active excess return",
            conditional=True,
        )

    # Weekly Cumulative Return Trajectory Chart
    if not df_weekly.empty:
        date_col = _pick_col(df_weekly, ["Date", "Week", "date", "week", "Period"])
        p_col = _pick_col(df_weekly, ["Portfolio Cumulative Return", "Cumulative Return", "portfolio_cum_return", "Portfolio Return"])
        b_col = _pick_col(df_weekly, ["Benchmark Cumulative Return", "Benchmark Return", "benchmark_cum_return"])

        if date_col and p_col and HAS_PLOTLY:
            fig = go.Figure()
            fig.add_trace(
                go.Scatter(
                    x=df_weekly[date_col],
                    y=df_weekly[p_col],
                    mode="lines+markers",
                    name="Portfolio Cumulative Return",
                    line=dict(color=BRAND_ORANGE, width=3),
                    marker=dict(size=7, color=BRAND_ORANGE),
                )
            )
            if b_col:
                fig.add_trace(
                    go.Scatter(
                        x=df_weekly[date_col],
                        y=df_weekly[b_col],
                        mode="lines+markers",
                        name="Benchmark Cumulative Return",
                        line=dict(color=BRAND_NAVY, width=2.5, dash="dash"),
                        marker=dict(size=6, color=BRAND_NAVY),
                    )
                )
            fig.add_hline(y=0, line_width=1, line_color=TEXT_MUTED, opacity=0.6)
            fig.update_layout(
                height=320,
                margin=dict(l=16, r=16, t=28, b=16),
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor=NEUTRAL_CARD,
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                yaxis=dict(tickformat=".2%", gridcolor=NEUTRAL_BORDER, title="Cumulative Return"),
                xaxis=dict(gridcolor=NEUTRAL_BORDER, title=""),
                hovermode="x unified",
            )
            st.plotly_chart(fig, use_container_width=True)


# ==============================================================================
# 6. SECTION B – STOCK-LEVEL PERFORMANCE & ATTRIBUTION
# ==============================================================================
def render_section_b_holdings(mon_bundle: dict[str, Any]) -> None:
    df_holdings = _pick_key(
        mon_bundle,
        ["df_holdings", "df_stocks", "stock_performance", "holdings", "df_positions"],
    )
    if not isinstance(df_holdings, pd.DataFrame) or df_holdings.empty:
        return

    render_section_header(
        "B. Stock-Level Performance & Return Attribution",
        "Monitoring Period: 26 Oct – 04 Dec 2026 | Data as of: 04 Dec 2026",
    )

    signed_cols = _detect_signed_columns(df_holdings)
    fmt_map = _infer_format_map(df_holdings)
    styled = style_financial_dataframe(df_holdings, signed_cols=signed_cols, format_map=fmt_map)
    st.dataframe(styled, use_container_width=True, hide_index=True)


# ==============================================================================
# 7. SECTION C – BENCHMARK COMPARISON & RELATIVE PERFORMANCE
# ==============================================================================
def render_section_c_benchmark(mon_bundle: dict[str, Any], df_weekly: pd.DataFrame) -> None:
    df_bench = _pick_key(
        mon_bundle,
        ["df_benchmark", "benchmark_comparison", "df_bench", "relative_performance"],
    )
    target_df = df_bench if (isinstance(df_bench, pd.DataFrame) and not df_bench.empty) else df_weekly
    if target_df is None or target_df.empty:
        return

    render_section_header(
        "C. Benchmark Comparison & Relative Performance",
        "Monitoring Period: 26 Oct – 04 Dec 2026 | Data as of: 04 Dec 2026",
    )

    signed_cols = _detect_signed_columns(target_df)
    fmt_map = _infer_format_map(target_df)
    styled = style_financial_dataframe(target_df, signed_cols=signed_cols, format_map=fmt_map)
    st.dataframe(styled, use_container_width=True, hide_index=True)


# ==============================================================================
# 8. SECTION D – SIMPLIFIED STOP-LOSS MONITORING
# ==============================================================================
def _normalize_sl_status(raw_status: Any) -> str:
    s = str(raw_status).strip().lower()
    if any(k in s for k in ("trigger", "breach", "hit", "sell", "below")):
        return "Triggered"
    if any(k in s for k in ("approach", "warn", "watch", "near", "close", "alert")):
        return "Approaching Stop-Loss"
    return "Safe"


def _style_sl_status_badge(val: str) -> str:
    if val == "Triggered":
        return f"color: {COLOR_NEG}; background-color: {BG_NEG}; font-weight: 700;"
    if val == "Approaching Stop-Loss":
        return f"color: {COLOR_WARN}; background-color: {BG_WARN}; font-weight: 700;"
    return f"color: {COLOR_POS}; background-color: {BG_POS}; font-weight: 600;"


def render_section_d_stop_loss(mon_bundle: dict[str, Any]) -> None:
    df_sl = _pick_key(
        mon_bundle,
        ["df_stop_loss", "stop_loss", "df_sl", "df_risk_monitoring", "df_drift_sl"],
    )
    df_sl_calib = _pick_key(
        mon_bundle,
        ["df_sl_calibration", "df_volatility_calibration", "df_risk_budget", "sl_calibration"],
    )

    if not isinstance(df_sl, pd.DataFrame) or df_sl.empty:
        return

    render_section_header(
        "D. Stop-Loss Monitoring",
        "Monitoring Period: 26 Oct – 04 Dec 2026 | Data as of: 04 Dec 2026",
    )

    st.markdown(
        """
        <div class="s04-explainer">
            Stop-loss is a predefined price level used to limit potential investment losses.
            If a stock reaches or falls below this level, the investor should review the position
            and consider the appropriate action.
        </div>
        """,
        unsafe_allow_html=True,
    )

    stock_col = _pick_col(df_sl, ["Stock", "Ticker", "Symbol", "Asset", "stock", "ticker"])
    entry_col = _pick_col(
        df_sl,
        ["Entry Price (Purchase Price)", "Entry Price", "Purchase Price", "Buy Price", "Cost Price", "entry_price"],
    )
    curr_col = _pick_col(df_sl, ["Current Price", "Market Price", "Last Price", "Price", "current_price"])
    sl_col = _pick_col(df_sl, ["Stop-Loss Price", "Stop Loss Price", "SL Price", "Stop-Loss", "stop_loss_price"])
    status_col = _pick_col(df_sl, ["Status", "SL Status", "Alert Status", "Signal", "status"])

    if all([stock_col, entry_col, curr_col, sl_col, status_col]):
        main_sl_df = pd.DataFrame(
            {
                "Stock": df_sl[stock_col],
                "Entry Price (Purchase Price)": df_sl[entry_col],
                "Current Price": df_sl[curr_col],
                "Stop-Loss Price": df_sl[sl_col],
                "Status": df_sl[status_col].apply(_normalize_sl_status),
            }
        )

        styled_sl = style_financial_dataframe(
            main_sl_df,
            signed_cols=[],
            format_map={
                "Entry Price (Purchase Price)": "{:,.2f}",
                "Current Price": "{:,.2f}",
                "Stop-Loss Price": "{:,.2f}",
            },
            extra_col_stylers={"Status": _style_sl_status_badge},
        )
        st.dataframe(styled_sl, use_container_width=True, hide_index=True)
    else:
        st.dataframe(df_sl, use_container_width=True, hide_index=True)

    # Preserve all technical buffers, drift metrics, and calibration tables inside a collapsed expander
    with st.expander("View Detailed Stop-Loss Calculation", expanded=False):
        st.caption("Technical stop-loss buffers, weight drift diagnostics, and volatility calibration parameters.")
        tech_signed = _detect_signed_columns(df_sl)
        tech_fmt = _infer_format_map(df_sl)
        st.dataframe(
            style_financial_dataframe(df_sl, signed_cols=tech_signed, format_map=tech_fmt),
            use_container_width=True,
            hide_index=True,
        )
        if isinstance(df_sl_calib, pd.DataFrame) and not df_sl_calib.empty:
            st.markdown("**Volatility Calibration & Risk Budget**")
            calib_signed = _detect_signed_columns(df_sl_calib)
            calib_fmt = _infer_format_map(df_sl_calib)
            st.dataframe(
                style_financial_dataframe(df_sl_calib, signed_cols=calib_signed, format_map=calib_fmt),
                use_container_width=True,
                hide_index=True,
            )


# ==============================================================================
# 9. SECTION E – SIMPLIFIED RISK-ADJUSTED PERFORMANCE RATIOS
# ==============================================================================
def render_section_e_risk_ratios(mon_bundle: dict[str, Any]) -> None:
    render_section_header(
        "E. Risk-Adjusted Performance Ratios",
        "Evaluation Period: 28 Daily Return Observations | Data as of: 04 Dec 2026",
    )

    risk_data = _pick_key(
        mon_bundle,
        ["risk_ratios", "df_risk_ratios", "ratios", "performance_ratios", "section_e"],
        {},
    )

    # Support multi-period dictionary or DataFrame while keeping existing methodology intact
    selected_period_label = "Short-Term Monitoring Window (28 Daily Observations)"
    active_metrics: dict[str, Any] = {}

    if isinstance(risk_data, dict):
        # Detect if keyed by evaluation period (e.g., short-term vs 5-year historical)
        period_keys = [
            k
            for k, v in risk_data.items()
            if isinstance(v, (dict, pd.DataFrame))
            and any(tag in str(k).lower() for tag in ("28", "short", "monitor", "5y", "5-year", "hist"))
        ]
        if len(period_keys) >= 2:
            clean_labels = {sanitize_ui_text(k, str(k)): k for k in period_keys}
            chosen_ui_label = st.radio(
                "Evaluation Period",
                options=list(clean_labels.keys()),
                horizontal=True,
                key="s04_risk_eval_period_selector",
            )
            selected_period_label = chosen_ui_label
            raw_slice = risk_data[clean_labels[chosen_ui_label]]
            if isinstance(raw_slice, pd.DataFrame) and not raw_slice.empty:
                active_metrics = raw_slice.iloc[0].to_dict()
            elif isinstance(raw_slice, dict):
                active_metrics = raw_slice
        else:
            active_metrics = risk_data
    elif isinstance(risk_data, pd.DataFrame) and not risk_data.empty:
        period_col = _pick_col(risk_data, ["Period", "Window", "Evaluation Period", "Horizon"])
        if period_col and risk_data[period_col].nunique() > 1:
            raw_periods = risk_data[period_col].dropna().unique().tolist()
            clean_map = {sanitize_ui_text(p, str(p)): p for p in raw_periods}
            chosen_ui_label = st.radio(
                "Evaluation Period",
                options=list(clean_map.keys()),
                horizontal=True,
                key="s04_risk_eval_period_df_selector",
            )
            selected_period_label = chosen_ui_label
            sub = risk_data[risk_data[period_col] == clean_map[chosen_ui_label]]
            active_metrics = sub.iloc[0].to_dict()
        else:
            active_metrics = risk_data.iloc[0].to_dict()

    # Clear active-window badge so short-term simulation is never confused with 5-year history
    st.markdown(
        f'<div class="s04-period-badge">Selected Evaluation Period: {html.escape(selected_period_label)}</div>',
        unsafe_allow_html=True,
    )

    ratio_configs = [
        ("Sharpe Ratio", ["Sharpe Ratio", "sharpe_ratio", "Sharpe"], "{:+.2f}"),
        ("Jensen's Alpha", ["Jensen's Alpha", "Jensens Alpha", "jensen_alpha", "Alpha"], "{:+.2%}"),
        ("Information Ratio", ["Information Ratio", "information_ratio", "IR"], "{:+.2f}"),
        ("Treynor Ratio", ["Treynor Ratio", "treynor_ratio", "Treynor"], "{:+.2f}"),
    ]

    cols = st.columns(4, gap="medium")
    for col, (display_name, candidates, fmt) in zip(cols, ratio_configs):
        val = _pick_key(active_metrics, candidates)
        if val is None:
            val = _pick_key(mon_bundle, candidates)
        with col:
            render_kpi_card(
                label=display_name,
                value=val,
                fmt=fmt,
                subtitle=RATIO_EXPLANATIONS[display_name],
                conditional=True,
            )

    # Compact secondary information row for supporting metrics
    beta_val = _to_float(_pick_key(active_metrics, ["Portfolio Beta", "Beta", "portfolio_beta"]))
    port_vol = _to_float(
        _pick_key(active_metrics, ["Annualized Portfolio Volatility", "Portfolio Volatility", "portfolio_volatility"])
    )
    bench_vol = _to_float(
        _pick_key(active_metrics, ["Benchmark Volatility", "Annualized Benchmark Volatility", "benchmark_volatility"])
    )
    te_val = _to_float(_pick_key(active_metrics, ["Tracking Error", "Annualized Tracking Error", "tracking_error"]))
    rf_val = _to_float(_pick_key(active_metrics, ["Risk-Free Rate", "Rf", "risk_free_rate"]))
    obs_val = _to_float(_pick_key(active_metrics, ["Observation Count", "Observations", "N", "obs_count"]))

    def _fmt_or_dash(v: float | None, f: str) -> str:
        return "—" if v is None else f.format(v)

    st.markdown(
        f"""
        <div class="s04-support-strip">
            <div class="s04-support-item"><span>Portfolio Beta</span><strong>{_fmt_or_dash(beta_val, "{:.2f}")}</strong></div>
            <div class="s04-support-item"><span>Annualized Portfolio Volatility</span><strong>{_fmt_or_dash(port_vol, "{:.2%}")}</strong></div>
            <div class="s04-support-item"><span>Benchmark Volatility</span><strong>{_fmt_or_dash(bench_vol, "{:.2%}")}</strong></div>
            <div class="s04-support-item"><span>Tracking Error</span><strong>{_fmt_or_dash(te_val, "{:.2%}")}</strong></div>
            <div class="s04-support-item"><span>Risk-Free Rate</span><strong>{_fmt_or_dash(rf_val, "{:.2%}")}</strong></div>
            <div class="s04-support-item"><span>Observation Count</span><strong>{_fmt_or_dash(obs_val, "{:.0f}")}</strong></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ==============================================================================
# 10. SECTION F – SCENARIO ANALYSIS (2026–2031)
# ==============================================================================
def render_section_f_scenarios(mon_bundle: dict[str, Any]) -> None:
    df_scen = _pick_key(
        mon_bundle,
        ["df_scenarios", "scenario_analysis", "df_scenario", "scenarios", "projection_scenarios"],
    )
    if not isinstance(df_scen, pd.DataFrame) or df_scen.empty:
        return

    render_section_header(
        "F. Forward Scenario Analysis",
        "Projection Period: 2026–2031 | Data as of: 04 Dec 2026",
    )

    signed_cols = _detect_signed_columns(df_scen)
    fmt_map = _infer_format_map(df_scen)
    styled = style_financial_dataframe(df_scen, signed_cols=signed_cols, format_map=fmt_map)
    st.dataframe(styled, use_container_width=True, hide_index=True)


# ==============================================================================
# 11. MAIN ENTRY POINT CALLED BY app.py
# ==============================================================================
def render_page() -> None:
    inject_section04_styles()

    st.markdown(
        """
        <div class="s04-hero">
            <div class="s04-hero-tag">Group 6 Advisory &bull; Section 04</div>
            <h1>Portfolio Monitoring, Risk Ratios &amp; Scenario Analysis</h1>
            <p class="s04-hero-meta">
                Monitoring Period: 26 Oct – 04 Dec 2026 &nbsp;|&nbsp;
                Evaluation Period: 28 Daily Return Observations &nbsp;|&nbsp;
                Projection Period: 2026–2031 &nbsp;|&nbsp;
                Data as of: 04 Dec 2026
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    mon_bundle = get_monitoring_bundle()
    if not isinstance(mon_bundle, dict) or not mon_bundle:
        st.warning(
            "Portfolio monitoring data is currently unavailable. "
            "Please ensure the portfolio dataset has been loaded for this session."
        )
        st.stop()

    df_weekly = _pick_key(mon_bundle, ["df_weekly", "weekly_df", "df_mon_weekly"], pd.DataFrame())
    if not isinstance(df_weekly, pd.DataFrame):
        df_weekly = pd.DataFrame()

    render_section_a_overview(mon_bundle, df_weekly)
    render_section_b_holdings(mon_bundle)
    render_section_c_benchmark(mon_bundle, df_weekly)
    render_section_d_stop_loss(mon_bundle)
    render_section_e_risk_ratios(mon_bundle)
    render_section_f_scenarios(mon_bundle)


if __name__ == "__main__":
    render_page()
