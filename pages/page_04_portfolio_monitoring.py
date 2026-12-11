"""
Section 04 – Portfolio Monitoring, Risk Ratios & Scenario Analysis
Group 6 Advisory | MBA BUS520
"""

from __future__ import annotations

import html
import inspect
import re
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import streamlit as st

try:
    import plotly.graph_objects as go

    HAS_PLOTLY = True
except ImportError:
    HAS_PLOTLY = False

# Ensure repository root is on sys.path so `data_loader.py` always resolves
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import data_loader  # noqa: E402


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

PERIOD_LABEL_SHORT = "Short-Term Simulation (28 Daily Observations)"
PERIOD_LABEL_HIST = "5-Year Historical Reference"


# ==============================================================================
# 2. DIRECT DATA_LOADER INTEGRATION (RESTORES ORIGINAL WORKING DATA FLOW)
# ==============================================================================
def _invoke_loader_fn(fn: Any, available_args: dict[str, Any]) -> Any:
    """Call an existing `data_loader` function using its exact parameter signature."""
    sig = inspect.signature(fn)
    kwargs: dict[str, Any] = {}
    pos_args: list[Any] = []

    for param_name, param in sig.parameters.items():
        if param.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
            continue
        if param_name in available_args and available_args[param_name] is not None:
            if param.kind == inspect.Parameter.POSITIONAL_ONLY:
                pos_args.append(available_args[param_name])
            else:
                kwargs[param_name] = available_args[param_name]
        elif param.default is inspect.Parameter.empty:
            for fallback_val in available_args.values():
                if fallback_val is not None:
                    if param.kind == inspect.Parameter.POSITIONAL_ONLY:
                        pos_args.append(fallback_val)
                    else:
                        kwargs[param_name] = fallback_val
                    break

    return fn(*pos_args, **kwargs)


def _absorb_payload(payload: Any, target: dict[str, Any], prefix: str = "item") -> None:
    """Unpack dicts, tuples, lists, or DataFrames returned by `data_loader` without mutating values."""
    if payload is None:
        return
    if isinstance(payload, dict):
        for k, v in payload.items():
            if k in {"xl_cached"}:
                continue
            if isinstance(v, dict) and k in {"mon_bundle", "monitoring", "section04"}:
                _absorb_payload(v, target, prefix=str(k))
            elif k not in target or target[k] is None:
                target[k] = v
            elif isinstance(target[k], pd.DataFrame) and target[k].empty and isinstance(v, pd.DataFrame) and not v.empty:
                target[k] = v
    elif isinstance(payload, (tuple, list)):
        for idx, item in enumerate(payload):
            _absorb_payload(item, target, prefix=f"{prefix}_{idx}")
    elif isinstance(payload, pd.DataFrame):
        target[f"{prefix}_df"] = payload


def load_section04_context() -> dict[str, Any]:
    """
    Load Section 04 data directly from `data_loader.py` using the existing functions:
      - load_monitoring_and_scenarios()
      - load_44b_ratios_and_periods()
      - load_section04_data()
    """
    context: dict[str, Any] = {}

    mon_raw = None
    if hasattr(data_loader, "load_monitoring_and_scenarios"):
        mon_raw = _invoke_loader_fn(data_loader.load_monitoring_and_scenarios, {})
        context["_mon_raw"] = mon_raw
        _absorb_payload(mon_raw, context, prefix="mon")

    ratios_raw = None
    if hasattr(data_loader, "load_44b_ratios_and_periods"):
        ratios_raw = _invoke_loader_fn(
            data_loader.load_44b_ratios_and_periods,
            {"mon_bundle": mon_raw, "monitoring": mon_raw},
        )
        context["_ratios_raw"] = ratios_raw
        _absorb_payload(ratios_raw, context, prefix="ratios")

    sec04_raw = None
    if hasattr(data_loader, "load_section04_data"):
        sec04_raw = _invoke_loader_fn(
            data_loader.load_section04_data,
            {
                "mon_bundle": mon_raw,
                "monitoring": mon_raw,
                "ratios_bundle": ratios_raw,
                "ratios": ratios_raw,
                "ratios_periods": ratios_raw,
            },
        )
        context["_sec04_raw"] = sec04_raw
        _absorb_payload(sec04_raw, context, prefix="sec04")

    for ss_key in ("sec04_data", "section04_data", "mon_bundle", "ratios_bundle"):
        ss_val = st.session_state.get(ss_key)
        if isinstance(ss_val, dict):
            _absorb_payload(ss_val, context, prefix=ss_key)

    return context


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
    Strip Excel workbook filenames (.xlsx/.xls) and internal worksheet/variable names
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
        r"\b(?:4\.4\s*Benchmark|4\.4\s*Ratios|4\.4B|4\.2\s*-\s*4\.3|4\.2-4\.3|Sheet\s*\d+|Tab\s*\d+|xl_cached|df_sim|df_pre)\b",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" |:-–—•_")
    return cleaned if cleaned else fallback


def sanitize_dataframe_labels(df: pd.DataFrame) -> pd.DataFrame:
    """Return a shallow copy of `df` with Excel filenames/sheet references stripped from column headers."""
    out = df.copy()
    out.columns = [sanitize_ui_text(c, str(c)) for c in out.columns]
    return out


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
# 4. CONDITIONAL FORMATTING & DATA EXTRACTION HELPERS
# ==============================================================================
def _to_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float, np.number)):
        f = float(val)
        return None if np.isnan(f) else f
    try:
        s = str(val).strip().replace(",", "").replace("$", "").replace("VND", "").strip()
        is_pct = s.endswith("%")
        s = s.rstrip("%").strip()
        if not s or s.lower() in {"-", "—", "n/a", "nan", "none", "null"}:
            return None
        num = float(s)
        return num / 100.0 if is_pct else num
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
    clean_df = sanitize_dataframe_labels(df)
    # Replace Python None / string 'None' with NaN so formatters render '—'
    clean_df = clean_df.replace({None: np.nan, "None": np.nan, "nan": np.nan})
    styler = clean_df.style

    if signed_cols:
        valid_signed = [c for c in signed_cols if c in clean_df.columns]
        if valid_signed:
            styler = styler.map(style_signed_cell, subset=valid_signed)

    if extra_col_stylers:
        for col_name, fn in extra_col_stylers.items():
            if col_name in clean_df.columns:
                styler = styler.map(fn, subset=[col_name])

    if format_map:
        valid_fmt = {k: v for k, v in format_map.items() if k in clean_df.columns}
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


def _norm_token(s: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def _pick_key(mapping: dict[str, Any], candidates: list[str], default: Any = None) -> Any:
    """Flexible key lookup supporting exact match, case-insensitive match, and normalized match."""
    if not isinstance(mapping, dict):
        return default
    lower_lookup = {str(k).strip().lower(): v for k, v in mapping.items()}
    norm_lookup = {_norm_token(k): v for k, v in mapping.items()}

    for cand in candidates:
        if cand in mapping and mapping[cand] is not None:
            return mapping[cand]
        lc = cand.strip().lower()
        if lc in lower_lookup and lower_lookup[lc] is not None:
            return lower_lookup[lc]
        nc = _norm_token(cand)
        if nc in norm_lookup and norm_lookup[nc] is not None:
            return norm_lookup[nc]

    # Substring fallback on normalized keys
    for cand in candidates:
        nc = _norm_token(cand)
        if len(nc) < 4:
            continue
        for nk, val in norm_lookup.items():
            if nc in nk and val is not None:
                return val

    return default


def _pick_col(df: pd.DataFrame, candidates: list[str]) -> str | None:
    if df is None or df.empty:
        return None
    lower_cols = {str(c).strip().lower(): c for c in df.columns}
    norm_cols = {_norm_token(c): c for c in df.columns}

    for cand in candidates:
        if cand in df.columns:
            return cand
        lc = cand.strip().lower()
        if lc in lower_cols:
            return lower_cols[lc]
        nc = _norm_token(cand)
        if nc in norm_cols:
            return norm_cols[nc]

    for cand in candidates:
        nc = _norm_token(cand)
        if len(nc) < 3:
            continue
        for ncol, orig_col in norm_cols.items():
            if nc in ncol:
                return orig_col
    return None


def _all_dataframes(context: dict[str, Any]) -> list[tuple[str, pd.DataFrame]]:
    """Collect every non-empty DataFrame anywhere in `context` (excluding internal cached Excel objects)."""
    found: list[tuple[str, pd.DataFrame]] = []
    visited: set[int] = set()

    def _walk(obj: Any, path: str) -> None:
        obj_id = id(obj)
        if obj_id in visited:
            return
        visited.add(obj_id)

        if isinstance(obj, pd.DataFrame):
            if not obj.empty:
                found.append((path, obj))
        elif isinstance(obj, dict):
            for k, v in obj.items():
                if str(k) in {"xl_cached", "df_sim", "df_pre"}:
                    continue
                _walk(v, f"{path}.{k}" if path else str(k))
        elif isinstance(obj, (tuple, list)):
            for idx, v in enumerate(obj):
                _walk(v, f"{path}[{idx}]")

    _walk(context, "")
    return found


def _find_df_by_keys_or_cols(
    context: dict[str, Any],
    key_candidates: list[str],
    col_hints: list[str],
    exclude_paths: set[str] | None = None,
    min_score: int = 1,
) -> tuple[str, pd.DataFrame]:
    """Locate a DataFrame first by explicit key name, then by column/content signature."""
    exclude_paths = exclude_paths or set()

    direct = _pick_key(context, key_candidates)
    if isinstance(direct, pd.DataFrame) and not direct.empty:
        return f"direct:{key_candidates[0]}", direct

    all_dfs = _all_dataframes(context)
    for path, df in all_dfs:
        if path in exclude_paths:
            continue
        path_norm = _norm_token(path)
        if any(_norm_token(kc) in path_norm for kc in key_candidates):
            return path, df

    best_score = 0
    best_pair: tuple[str, pd.DataFrame] = ("", pd.DataFrame())
    for path, df in all_dfs:
        if path in exclude_paths:
            continue
        cols_norm = " ".join(_norm_token(c) for c in df.columns)
        score = sum(1 for hint in col_hints if _norm_token(hint) in cols_norm)
        if score > best_score:
            best_score = score
            best_pair = (path, df)

    return best_pair if best_score >= min_score else ("", pd.DataFrame())


def _detect_signed_columns(df: pd.DataFrame, exclude: set[str] | None = None) -> list[str]:
    """Identify return, P&L, alpha, spread, scenario, and difference columns for red/green/gray styling."""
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
        "var",
        "bear",
        "base",
        "bull",
    )
    signed = []
    for col in df.columns:
        if col in exclude:
            continue
        col_l = str(col).lower()
        if any(kw in col_l for kw in keywords):
            s_num = pd.to_numeric(df[col], errors="coerce")
            if s_num.notna().any():
                signed.append(col)
    return signed


def _infer_format_map(df: pd.DataFrame) -> dict[str, str]:
    fmt_map: dict[str, str] = {}
    for col in df.columns:
        s_num = pd.to_numeric(df[col], errors="coerce")
        if not s_num.notna().any():
            continue
        col_l = str(col).lower()
        if any(
            k in col_l
            for k in (
                "return",
                "weight",
                "alloc",
                "pct",
                "%",
                "alpha",
                "vol",
                "error",
                "rate",
                "drawdown",
                "var",
                "bear",
                "base",
                "bull",
            )
        ):
            is_signed = any(
                s in col_l for s in ("return", "alpha", "excess", "diff", "gain", "active", "outperform", "bear", "base", "bull")
            )
            fmt_map[col] = "{:+.2%}" if is_signed else "{:.2%}"
        elif any(k in col_l for k in ("ratio", "beta", "sharpe", "treynor", "information")):
            fmt_map[col] = "{:+.2f}" if "beta" not in col_l else "{:.2f}"
        elif any(k in col_l for k in ("pnl", "p&l", "profit", "loss", "gain", "diff")):
            fmt_map[col] = "{:+,.0f}"
        else:
            fmt_map[col] = "{:,.2f}"
    return fmt_map


# ==============================================================================
# 5. SECTION A – PORTFOLIO PERFORMANCE OVERVIEW
# ==============================================================================
def render_section_a_overview(context: dict[str, Any], df_weekly: pd.DataFrame) -> None:
    render_section_header(
        "A. Portfolio Performance Overview",
        "Monitoring Period: 26 Oct – 04 Dec 2026 | Data as of: 04 Dec 2026",
    )

    kpis = _pick_key(context, ["kpis", "summary_kpis", "portfolio_kpis", "overview", "summary"], {}) or {}
    if not isinstance(kpis, dict):
        kpis = {}

    merged_kpi_space: dict[str, Any] = {**context, **kpis}

    initial_val = _pick_key(
        merged_kpi_space,
        ["initial_value", "Initial Value", "starting_capital", "Cost Basis", "Initial Capital", "capital"],
    )
    current_val = _pick_key(
        merged_kpi_space,
        [
            "adjusted_value",
            "Adjusted Portfolio Value",
            "current_value",
            "Current Value",
            "ending_value",
            "Portfolio Value",
            "final_value",
        ],
    )
    total_pnl = _pick_key(
        merged_kpi_space,
        ["total_pnl", "Net P/L", "Portfolio Profit/Loss", "Profit/Loss", "PnL", "Net PnL", "Total P/L", "net_loss"],
    )
    cum_return = _pick_key(
        merged_kpi_space,
        ["total_return", "Total Return", "cumulative_return", "Portfolio Cumulative Return", "Cumulative Return", "port_return"],
    )
    bench_return = _pick_key(
        merged_kpi_space,
        ["benchmark_return", "Benchmark Return", "Benchmark Cumulative Return", "vnindex_return", "bench_return"],
    )
    rel_perf = _pick_key(
        merged_kpi_space,
        ["excess_return", "Relative Performance", "Active Return", "Outperformance", "Alpha vs Benchmark"],
    )

    # Derive missing headline KPIs strictly from existing df_weekly series
    if not df_weekly.empty:
        port_val_col = _pick_col(df_weekly, ["Adjusted Value", "Portfolio Value", "portfolio_value", "NAV", "Equity Value"])
        port_ret_col = _pick_col(
            df_weekly,
            ["Portfolio Cumulative Return", "Total Return", "Cumulative Return", "portfolio_cum_return", "Portfolio Return"],
        )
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
            fmt="{:,.0f}",
            subtitle=(
                f"Initial Capital: {_to_float(initial_val):,.0f}"
                if _to_float(initial_val) is not None
                else "Active portfolio valuation"
            ),
            conditional=False,
        )
    with c2:
        render_kpi_card(
            label="Portfolio Profit / Loss",
            value=total_pnl,
            fmt="{:+,.0f}",
            subtitle="Net gain / loss over monitoring period",
            conditional=True,
        )
    with c3:
        render_kpi_card(
            label="Portfolio Cumulative Return",
            value=cum_return,
            fmt="{:+.2%}",
            subtitle="Cumulative return (26 Oct – 04 Dec 2026)",
            conditional=True,
        )
    with c4:
        render_kpi_card(
            label="Relative Performance vs. Benchmark",
            value=rel_perf,
            fmt="{:+.2%}",
            subtitle=(
                f"Benchmark Return: {_to_float(bench_return):+.2%}"
                if _to_float(bench_return) is not None
                else "Active return vs. benchmark"
            ),
            conditional=True,
        )

    # Weekly Cumulative Return Trajectory Chart
    if not df_weekly.empty:
        date_col = _pick_col(df_weekly, ["Date", "Week", "date", "week", "Period"])
        p_col = _pick_col(
            df_weekly,
            ["Portfolio Cumulative Return", "Total Return", "Cumulative Return", "portfolio_cum_return", "Portfolio Return"],
        )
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
def render_section_b_holdings(context: dict[str, Any], used_paths: set[str]) -> None:
    path, df_holdings = _find_df_by_keys_or_cols(
        context,
        key_candidates=["df_holdings", "df_stocks", "stock_performance", "holdings", "df_positions", "stock_returns"],
        col_hints=["Ticker", "Stock", "Initial Value", "Ending Value", "Dividend", "Total Return", "Price Return"],
        exclude_paths=used_paths,
        min_score=1,
    )
    if df_holdings.empty:
        return
    if path:
        used_paths.add(path)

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
def render_section_c_benchmark(
    context: dict[str, Any], df_weekly: pd.DataFrame, used_paths: set[str]
) -> None:
    path, df_bench = _find_df_by_keys_or_cols(
        context,
        key_candidates=["df_benchmark", "benchmark_comparison", "df_bench", "relative_performance", "benchmark"],
        col_hints=["VNINDEX", "VN-Index", "Benchmark", "Excess Return", "Active Return", "Portfolio"],
        exclude_paths=used_paths,
        min_score=1,
    )
    if not df_bench.empty and path:
        used_paths.add(path)

    target_df = df_bench if not df_bench.empty else df_weekly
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


def _derive_status_from_existing_thresholds(
    row: pd.Series, curr_col: str, sl_col: str, warn_col: str | None
) -> str:
    """Fallback only if no Status column exists: uses the existing Stop-Loss Price & warning threshold."""
    curr = _to_float(row.get(curr_col))
    sl = _to_float(row.get(sl_col))
    if curr is None or sl is None:
        return "Safe"
    if curr <= sl:
        return "Triggered"
    if warn_col is not None:
        warn_val = _to_float(row.get(warn_col))
        if warn_val is not None and warn_val <= 0:
            return "Approaching Stop-Loss"
    return "Safe"


def _style_sl_status_badge(val: str) -> str:
    if val == "Triggered":
        return f"color: {COLOR_NEG}; background-color: {BG_NEG}; font-weight: 700;"
    if val == "Approaching Stop-Loss":
        return f"color: {COLOR_WARN}; background-color: {BG_WARN}; font-weight: 700;"
    return f"color: {COLOR_POS}; background-color: {BG_POS}; font-weight: 600;"


def render_section_d_stop_loss(context: dict[str, Any], used_paths: set[str]) -> None:
    path_sl, df_sl = _find_df_by_keys_or_cols(
        context,
        key_candidates=["df_stop_loss", "df_stoploss", "stop_loss", "df_sl", "df_risk_monitoring", "df_drift_sl"],
        col_hints=["Stop-Loss", "Stop Loss", "SL Price", "Entry Price", "Buffer"],
        exclude_paths=used_paths,
        min_score=1,
    )
    if path_sl:
        used_paths.add(path_sl)

    path_cal, df_sl_calib = _find_df_by_keys_or_cols(
        context,
        key_candidates=["df_sl_calibration", "df_volatility_calibration", "df_risk_budget", "sl_calibration", "calibration"],
        col_hints=["VaR", "10-Day", "Volatility", "Floor", "Risk Budget"],
        exclude_paths=used_paths,
        min_score=1,
    )
    if path_cal:
        used_paths.add(path_cal)

    if df_sl.empty:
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
    warn_col = _pick_col(df_sl, ["Warning Margin", "Distance to Warning", "Warning Buffer"])

    if all([stock_col, entry_col, curr_col, sl_col]):
        if status_col:
            status_series = df_sl[status_col].apply(_normalize_sl_status)
        else:
            status_series = df_sl.apply(
                lambda r: _derive_status_from_existing_thresholds(r, curr_col, sl_col, warn_col),
                axis=1,
            )

        main_sl_df = pd.DataFrame(
            {
                "Stock": df_sl[stock_col],
                "Entry Price (Purchase Price)": df_sl[entry_col],
                "Current Price": df_sl[curr_col],
                "Stop-Loss Price": df_sl[sl_col],
                "Status": status_series,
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
        st.dataframe(sanitize_dataframe_labels(df_sl), use_container_width=True, hide_index=True)

    # Retain technical stop-loss buffers, weight drift, and volatility calibration inside collapsed expander
    with st.expander("View Detailed Stop-Loss Calculation", expanded=False):
        st.caption("Technical stop-loss buffers, equity weight drift, and volatility calibration parameters.")
        tech_signed = _detect_signed_columns(df_sl)
        tech_fmt = _infer_format_map(df_sl)
        st.dataframe(
            style_financial_dataframe(df_sl, signed_cols=tech_signed, format_map=tech_fmt),
            use_container_width=True,
            hide_index=True,
        )
        if not df_sl_calib.empty:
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
def _friendly_period_name(raw_key: Any) -> str:
    """Translate internal period identifiers (`sim`, `pre`, `28d`, `5y`) into clear investor labels."""
    s = str(raw_key).strip().lower()
    if any(k in s for k in ("sim", "28", "short", "monitor", "daily", "actual")):
        return PERIOD_LABEL_SHORT
    if any(k in s for k in ("pre", "5y", "5-y", "5_y", "five", "hist", "benchmark_5y", "prior")):
        return PERIOD_LABEL_HIST
    return sanitize_ui_text(raw_key, PERIOD_LABEL_SHORT)


def _extract_period_metrics_map(context: dict[str, Any], used_paths: set[str]) -> dict[str, dict[str, Any]]:
    """
    Parse `load_44b_ratios_and_periods()` output cleanly without exposing internal keys
    like `df_sim`, `df_pre`, `metrics`, or `xl_cached`.
    """
    ratios_raw = context.get("_ratios_raw")
    metrics_obj = None

    if isinstance(ratios_raw, dict):
        metrics_obj = ratios_raw.get("metrics")
        if metrics_obj is None:
            # Check if period dicts live directly inside ratios_raw (excluding df_sim, df_pre, xl_cached)
            filtered = {
                k: v
                for k, v in ratios_raw.items()
                if k not in {"df_sim", "df_pre", "xl_cached"} and not str(k).startswith("_")
            }
            if filtered:
                metrics_obj = filtered
    elif isinstance(ratios_raw, pd.DataFrame):
        metrics_obj = ratios_raw

    if metrics_obj is None:
        metrics_obj = _pick_key(context, ["metrics", "risk_ratios", "df_risk_ratios", "ratios", "performance_ratios"])

    period_map: dict[str, dict[str, Any]] = {}

    # Case 1: `metrics_obj` is a dict
    if isinstance(metrics_obj, dict):
        # 1A: Nested dict keyed by period (e.g., {"sim": {...}, "pre": {...}} or {"28D": {...}, "5Y": {...}})
        nested_subdicts = {
            k: v
            for k, v in metrics_obj.items()
            if isinstance(v, (dict, pd.DataFrame)) and k not in {"xl_cached", "df_sim", "df_pre"}
        }
        if nested_subdicts:
            for raw_p, payload in nested_subdicts.items():
                label = _friendly_period_name(raw_p)
                if isinstance(payload, dict):
                    period_map[label] = payload
                elif isinstance(payload, pd.DataFrame) and not payload.empty:
                    period_map[label] = payload.iloc[0].to_dict()
            if period_map:
                return period_map

        # 1B: Flat dict containing period-suffixed or period-prefixed keys (e.g., `sharpe_sim` & `sharpe_pre`)
        sim_bucket: dict[str, Any] = {}
        pre_bucket: dict[str, Any] = {}
        shared_bucket: dict[str, Any] = {}

        for k, v in metrics_obj.items():
            kl = str(k).lower()
            if re.search(r"(?:^|_)(?:sim|28d|short|monitor)(?:$|_)", kl):
                base_k = re.sub(r"(?:^|_)(?:sim|28d|short|monitor)(?:$|_)", "_", kl).strip("_")
                sim_bucket[base_k] = v
                sim_bucket[k] = v
            elif re.search(r"(?:^|_)(?:pre|5y|hist|prior)(?:$|_)", kl):
                base_k = re.sub(r"(?:^|_)(?:pre|5y|hist|prior)(?:$|_)", "_", kl).strip("_")
                pre_bucket[base_k] = v
                pre_bucket[k] = v
            else:
                shared_bucket[k] = v

        if sim_bucket or pre_bucket:
            if sim_bucket:
                period_map[PERIOD_LABEL_SHORT] = {**shared_bucket, **sim_bucket}
            if pre_bucket:
                period_map[PERIOD_LABEL_HIST] = {**shared_bucket, **pre_bucket}
            return period_map

        # 1C: Single-period flat dict
        if metrics_obj:
            return {PERIOD_LABEL_SHORT: metrics_obj}

    # Case 2: `metrics_obj` is a DataFrame
    if isinstance(metrics_obj, pd.DataFrame) and not metrics_obj.empty:
        # 2A: Metric names in column 0, evaluation periods in columns 1..N
        first_col_text = " ".join(str(x).lower() for x in metrics_obj.iloc[:, 0].dropna().tolist())
        if "sharpe" in first_col_text and ("treynor" in first_col_text or "jensen" in first_col_text):
            metric_col = metrics_obj.columns[0]
            period_cols = [
                c
                for c in metrics_obj.columns[1:]
                if not any(skip in str(c).lower() for skip in ("formula", "note", "desc", "interpretation", "unit"))
            ]
            for p_col in period_cols:
                label = _friendly_period_name(p_col)
                m_dict: dict[str, Any] = {}
                for _, row in metrics_obj.iterrows():
                    m_name = str(row[metric_col]).strip()
                    if m_name and m_name.lower() != "nan":
                        m_dict[m_name] = row[p_col]
                if m_dict:
                    period_map[label] = m_dict
            if period_map:
                return period_map

        # 2B: Rows are evaluation periods, columns are metrics
        period_col = _pick_col(metrics_obj, ["Period", "Evaluation Period", "Window", "Horizon", "Timeframe"])
        if period_col:
            for _, row in metrics_obj.iterrows():
                raw_p = row[period_col]
                if pd.notna(raw_p):
                    period_map[_friendly_period_name(raw_p)] = row.to_dict()
            if period_map:
                return period_map

        return {PERIOD_LABEL_SHORT: metrics_obj.iloc[0].to_dict()}

    return {PERIOD_LABEL_SHORT: context}


def render_section_e_risk_ratios(context: dict[str, Any], used_paths: set[str]) -> None:
    render_section_header(
        "E. Risk-Adjusted Performance Ratios",
        "Evaluation Period: 28 Daily Return Observations | Data as of: 04 Dec 2026",
    )

    period_map = _extract_period_metrics_map(context, used_paths)
    period_options = list(period_map.keys())

    if len(period_options) > 1:
        selected_period = st.radio(
            "Select Evaluation Period",
            options=period_options,
            horizontal=True,
            key="s04_eval_period_selector_clean",
        )
    else:
        selected_period = period_options[0]

    active_metrics = period_map.get(selected_period, {})

    # Clear indicator identifying the active evaluation period (short-term simulation vs. 5-year historical)
    st.markdown(
        f'<div class="s04-period-badge">Active Evaluation Window: {html.escape(selected_period)}</div>',
        unsafe_allow_html=True,
    )

    ratio_configs = [
        ("Sharpe Ratio", ["Sharpe Ratio", "sharpe_ratio", "sharpe", "Sharpe"], "{:+.2f}"),
        ("Jensen's Alpha", ["Jensen's Alpha", "Jensens Alpha", "jensen_alpha", "alpha", "Alpha"], "{:+.2%}"),
        ("Information Ratio", ["Information Ratio", "information_ratio", "info_ratio", "ir", "IR"], "{:+.2f}"),
        ("Treynor Ratio", ["Treynor Ratio", "treynor_ratio", "treynor", "Treynor"], "{:+.2f}"),
    ]

    cols = st.columns(4, gap="medium")
    for col, (display_name, candidates, fmt) in zip(cols, ratio_configs):
        val = _pick_key(active_metrics, candidates)
        if val is None:
            val = _pick_key(context, candidates)
        with col:
            render_kpi_card(
                label=display_name,
                value=val,
                fmt=fmt,
                subtitle=RATIO_EXPLANATIONS[display_name],
                conditional=True,
            )

    # Compact secondary information row for supporting metrics
    beta_val = _to_float(_pick_key(active_metrics, ["Portfolio Beta", "Beta", "portfolio_beta", "beta"]))
    port_vol = _to_float(
        _pick_key(
            active_metrics,
            [
                "Annualized Portfolio Volatility",
                "Portfolio Volatility",
                "portfolio_volatility",
                "port_vol",
                "ann_port_vol",
                "sigma_p",
            ],
        )
    )
    bench_vol = _to_float(
        _pick_key(
            active_metrics,
            [
                "Benchmark Volatility",
                "Annualized Benchmark Volatility",
                "benchmark_volatility",
                "bench_vol",
                "ann_bench_vol",
                "sigma_b",
                "sigma_m",
            ],
        )
    )
    te_val = _to_float(
        _pick_key(
            active_metrics,
            ["Tracking Error", "Annualized Tracking Error", "tracking_error", "te", "ann_te"],
        )
    )
    rf_val = _to_float(_pick_key(active_metrics, ["Risk-Free Rate", "Rf", "risk_free_rate", "rf"]))
    obs_val = _to_float(
        _pick_key(
            active_metrics,
            ["Observation Count", "Observations", "N", "obs_count", "n_obs", "count", "days"],
        )
    )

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
# 10. SECTION F – FORWARD SCENARIO ANALYSIS (2026–2031)
# ==============================================================================
def render_section_f_scenarios(context: dict[str, Any], used_paths: set[str]) -> None:
    path_s, df_scen = _find_df_by_keys_or_cols(
        context,
        key_candidates=["df_scenarios", "scenario_analysis", "df_scenario", "scenarios", "projection_scenarios"],
        col_hints=["Bear Case", "Base Case", "Bull Case", "Scenario", "2031", "Projected"],
        exclude_paths=used_paths,
        min_score=1,
    )
    if df_scen.empty:
        return
    if path_s:
        used_paths.add(path_s)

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

    try:
        context = load_section04_context()
    except Exception as exc:
        st.error(f"Error loading Section 04 data: {exc}")
        st.exception(exc)
        st.stop()

    used_paths: set[str] = set()
    weekly_path, df_weekly = _find_df_by_keys_or_cols(
        context,
        key_candidates=["df_weekly", "weekly_df", "df_mon_weekly", "weekly_performance"],
        col_hints=["Date", "Week", "Portfolio", "Benchmark", "Cumulative"],
        min_score=1,
    )
    if weekly_path:
        used_paths.add(weekly_path)

    if not context or (df_weekly.empty and not _all_dataframes(context)):
        st.error(
            "No Section 04 datasets were returned by `data_loader.py`. "
            "Please verify the data source paths in `data_loader.py`."
        )
        st.stop()

    render_section_a_overview(context, df_weekly)
    render_section_b_holdings(context, used_paths)
    render_section_c_benchmark(context, df_weekly, used_paths)
    render_section_d_stop_loss(context, used_paths)
    render_section_e_risk_ratios(context, used_paths)
    render_section_f_scenarios(context, used_paths)


if __name__ == "__main__":
    render_page()
