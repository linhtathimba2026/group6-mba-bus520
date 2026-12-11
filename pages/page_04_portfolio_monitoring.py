"""
Section 04 – Portfolio Monitoring, Risk Ratios & Scenario Analysis
Group 6 Portfolio Advisory Dashboard | MBA BUS520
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

# Ensure repository root is on sys.path so existing modules resolve cleanly
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import data_loader  # noqa: E402

try:
    import portfolio_config  # noqa: E402
except ImportError:
    portfolio_config = None  # type: ignore[assignment]


# ==============================================================================
# 1. BRAND PALETTE & SEMANTIC CONDITIONAL COLORS
# ==============================================================================
COLOR_TERRACOTTA = "#E17B5E"
COLOR_NAVY = "#3C415B"
COLOR_NAVY_DARK = "#2B2F44"
COLOR_LIGHT_PINK = "#F4D9CD"
COLOR_LIGHT_PINK_SOFT = "#FBF3EF"
COLOR_SAGE = "#81AFA0"
COLOR_SAGE_SOFT = "#EEF6F3"
COLOR_WHITE = "#FFFFFF"

BG_PAGE_SUBTLE = "#F8F9FB"
BORDER_SUBTLE = "#E2E6EE"
TEXT_DARK = "#1E2233"
TEXT_MUTED = "#64748B"

# Semantic Financial Performance Colors (< 0 Red, > 0 Green, = 0 Neutral Gray)
COLOR_POS = "#1B7A56"
BG_POS = "#ECF7F2"
COLOR_NEG = "#C93B3B"
BG_NEG = "#FDF2F2"
COLOR_WARN = "#D97706"
BG_WARN = "#FFF7ED"
COLOR_ZERO = "#64748B"
BG_ZERO = "#F1F5F9"

ZERO_TOL = 1e-12

# Approved Investment Parameters (read-only reference constants matching project mandate)
APPROVED_WEIGHTS: dict[str, float] = {"DHG": 0.587, "BMP": 0.232, "GMD": 0.181}
INITIAL_CAPITAL_VND: float = 5_000_000_000.0

PERIOD_LABEL_LIVE = "Live Simulation Period (26 Oct – 04 Dec 2026)"
PERIOD_LABEL_HIST = "5-Year Historical Reference (2021–2026)"

SCENARIO_ORDER = ["Worst Case", "Base Case", "Best Case"]
SCENARIO_INTERNAL_ALIASES: dict[str, list[str]] = {
    "Worst Case": ["Bear Case", "Bear", "Worst Case", "Worst", "Downside"],
    "Base Case": ["Base Case", "Base", "Expected", "Central"],
    "Best Case": ["Bull Case", "Bull", "Best Case", "Best", "Upside"],
}
SCENARIO_THEME: dict[str, dict[str, str]] = {
    "Worst Case": {
        "color": COLOR_NEG,
        "bg": BG_NEG,
        "border": "#F5C2C2",
        "tag": "Downside Stress Assumption",
    },
    "Base Case": {
        "color": COLOR_TERRACOTTA,
        "bg": COLOR_LIGHT_PINK_SOFT,
        "border": COLOR_LIGHT_PINK,
        "tag": "Central Expected Trajectory",
    },
    "Best Case": {
        "color": COLOR_POS,
        "bg": BG_POS,
        "border": "#BCE3D2",
        "tag": "Upside Expansion Assumption",
    },
}

RATIO_METADATA: dict[str, dict[str, str]] = {
    "Sharpe Ratio": {
        "short": "Measures the return earned relative to the portfolio's total risk.",
        "tooltip": (
            "Sharpe Ratio = (Portfolio Return − Risk-Free Rate) / Portfolio Volatility. "
            "Quantifies excess return per unit of total volatility. Higher values indicate "
            "better risk-adjusted compensation; negative values indicate returns trailed the risk-free rate over the window."
        ),
    },
    "Jensen's Alpha": {
        "short": "Shows whether the portfolio outperformed or underperformed the return expected under CAPM.",
        "tooltip": (
            "Jensen's Alpha = Rp − [Rf + Beta × (Rm − Rf)]. "
            "Positive alpha indicates outperformance above CAPM market-risk expectations; "
            "negative alpha indicates underperformance relative to benchmark beta."
        ),
    },
    "Information Ratio": {
        "short": "Measures how consistently the portfolio outperforms its benchmark relative to tracking error.",
        "tooltip": (
            "Information Ratio = (Portfolio Return − Benchmark Return) / Tracking Error. "
            "Evaluates active return consistency relative to benchmark divergence."
        ),
    },
    "Treynor Ratio": {
        "short": "Measures excess return relative to market risk.",
        "tooltip": (
            "Treynor Ratio = (Portfolio Return − Risk-Free Rate) / Portfolio Beta. "
            "Assesses excess return generated per unit of systematic (market) beta risk."
        ),
    },
}


# ==============================================================================
# 2. DATA_LOADER BRIDGE (PRESERVES ORIGINAL WORKING FUNCTIONS & DATA FLOW)
# ==============================================================================
def _invoke_loader_fn(fn: Any, available_args: dict[str, Any]) -> Any:
    """Invoke an existing `data_loader` function matching its exact parameter signature."""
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
    """Safely unpack dicts, tuples, lists, or DataFrames returned by `data_loader`."""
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
    Load all Section 04 datasets from `data_loader.py` using the existing functions:
      - load_monitoring_and_scenarios()
      - load_44b_ratios_and_periods()
      - load_five_year_history()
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

    # Load 5-year historical dataset if not already populated in `df_pre`
    if (
        not isinstance(context.get("df_pre"), pd.DataFrame) or context["df_pre"].empty
    ) and hasattr(data_loader, "load_five_year_history"):
        hist_raw = _invoke_loader_fn(
            data_loader.load_five_year_history,
            {"mon_bundle": mon_raw, "ratios_bundle": ratios_raw},
        )
        context["_hist_raw"] = hist_raw
        if isinstance(hist_raw, pd.DataFrame) and not hist_raw.empty:
            context["df_pre"] = hist_raw
        elif isinstance(hist_raw, dict):
            _absorb_payload(hist_raw, context, prefix="hist")
            for cand_k in ("df_pre", "df_5y", "history_df", "five_year_df", "returns_df"):
                if isinstance(hist_raw.get(cand_k), pd.DataFrame) and not hist_raw[cand_k].empty:
                    context["df_pre"] = hist_raw[cand_k]
                    break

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
# 3. GLOBAL STYLES, TOOLTIPS & FILENAME SANITIZATION
# ==============================================================================
def inject_section04_styles() -> None:
    st.markdown(
        f"""
        <style>
        /* Hero Header */
        .s04-hero {{
            background: {COLOR_NAVY};
            border-bottom: 4px solid {COLOR_TERRACOTTA};
            border-radius: 12px;
            padding: 20px 26px;
            margin-bottom: 1.25rem;
            color: {COLOR_WHITE};
            box-shadow: 0 2px 8px rgba(60, 65, 91, 0.12);
        }}
        .s04-hero-badge {{
            display: inline-block;
            background: rgba(225, 123, 94, 0.22);
            border: 1px solid {COLOR_TERRACOTTA};
            color: {COLOR_LIGHT_PINK};
            font-size: 0.74rem;
            font-weight: 700;
            letter-spacing: 0.06em;
            text-transform: uppercase;
            padding: 3px 11px;
            border-radius: 999px;
            margin-bottom: 8px;
        }}
        .s04-hero h1 {{
            color: {COLOR_WHITE};
            font-size: 1.55rem;
            font-weight: 700;
            margin: 0 0 6px 0;
            line-height: 1.25;
        }}
        .s04-hero-meta {{
            color: #D8DCE8;
            font-size: 0.84rem;
            margin: 0;
        }}
        .s04-alloc-pill-row {{
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
            margin-top: 12px;
        }}
        .s04-alloc-pill {{
            background: rgba(255, 255, 255, 0.10);
            border: 1px solid rgba(244, 217, 205, 0.35);
            color: {COLOR_WHITE};
            border-radius: 6px;
            padding: 3px 10px;
            font-size: 0.78rem;
            font-weight: 500;
        }}

        /* Section Headers */
        .s04-sec-hdr {{
            border-left: 4px solid {COLOR_TERRACOTTA};
            padding: 2px 0 2px 14px;
            margin: 1.65rem 0 0.9rem 0;
        }}
        .s04-sec-hdr h3 {{
            color: {COLOR_NAVY};
            font-size: 1.15rem;
            font-weight: 700;
            margin: 0;
        }}
        .s04-sec-cap {{
            color: {TEXT_MUTED};
            font-size: 0.82rem;
            margin-top: 3px;
        }}

        /* Interactive KPI Cards with Hover Tooltip */
        .s04-kpi-card {{
            position: relative;
            background: {COLOR_WHITE};
            border: 1px solid {BORDER_SUBTLE};
            border-top: 3px solid {COLOR_NAVY};
            border-radius: 10px;
            padding: 15px 16px;
            height: 100%;
            box-shadow: 0 1px 4px rgba(60, 65, 91, 0.06);
            transition: transform 0.16s ease, box-shadow 0.16s ease, border-color 0.16s ease;
            cursor: default;
        }}
        .s04-kpi-card:hover {{
            transform: translateY(-2px);
            box-shadow: 0 6px 16px rgba(60, 65, 91, 0.11);
            border-color: {COLOR_TERRACOTTA};
        }}
        .s04-kpi-top {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 6px;
            margin-bottom: 6px;
        }}
        .s04-kpi-label {{
            color: {COLOR_NAVY};
            font-size: 0.83rem;
            font-weight: 600;
        }}
        .s04-info-dot {{
            display: inline-flex;
            align-items: center;
            justify-content: center;
            width: 17px;
            height: 17px;
            border-radius: 50%;
            background: {COLOR_LIGHT_PINK_SOFT};
            border: 1px solid {COLOR_LIGHT_PINK};
            color: {COLOR_TERRACOTTA};
            font-size: 0.70rem;
            font-weight: 700;
            flex-shrink: 0;
        }}
        .s04-kpi-val {{
            font-size: 1.52rem;
            font-weight: 700;
            line-height: 1.2;
            margin-bottom: 6px;
        }}
        .s04-kpi-date {{
            display: inline-block;
            font-size: 0.73rem;
            font-weight: 600;
            color: {COLOR_NAVY};
            background: {BG_PAGE_SUBTLE};
            border: 1px solid {BORDER_SUBTLE};
            border-radius: 4px;
            padding: 1px 7px;
            margin-bottom: 5px;
        }}
        .s04-kpi-sub {{
            color: {TEXT_MUTED};
            font-size: 0.80rem;
            line-height: 1.38;
        }}
        .s04-kpi-tooltip {{
            visibility: hidden;
            opacity: 0;
            position: absolute;
            left: 10px;
            right: 10px;
            bottom: calc(100% + 8px);
            background: {COLOR_NAVY_DARK};
            color: {COLOR_WHITE};
            font-size: 0.77rem;
            line-height: 1.42;
            padding: 9px 11px;
            border-radius: 8px;
            border-left: 3px solid {COLOR_TERRACOTTA};
            box-shadow: 0 8px 20px rgba(30, 34, 51, 0.24);
            z-index: 999;
            pointer-events: none;
            transition: opacity 0.16s ease;
        }}
        .s04-kpi-card:hover .s04-kpi-tooltip {{
            visibility: visible;
            opacity: 1;
        }}

        /* Callouts, Badges & Supporting Strip */
        .s04-callout {{
            background: {BG_PAGE_SUBTLE};
            border: 1px solid {BORDER_SUBTLE};
            border-left: 4px solid {COLOR_NAVY};
            border-radius: 8px;
            padding: 11px 15px;
            color: {TEXT_DARK};
            font-size: 0.87rem;
            line-height: 1.45;
            margin: 10px 0 12px 0;
        }}
        .s04-notice-hypo {{
            background: {COLOR_LIGHT_PINK_SOFT};
            border: 1px solid {COLOR_LIGHT_PINK};
            border-left: 4px solid {COLOR_TERRACOTTA};
            border-radius: 8px;
            padding: 10px 14px;
            color: {COLOR_NAVY_DARK};
            font-size: 0.84rem;
            font-weight: 500;
            margin: 8px 0 14px 0;
        }}
        .s04-active-pill {{
            display: inline-flex;
            align-items: center;
            gap: 6px;
            background: {COLOR_LIGHT_PINK_SOFT};
            color: {COLOR_NAVY_DARK};
            border: 1px solid {COLOR_TERRACOTTA};
            border-radius: 999px;
            padding: 4px 14px;
            font-size: 0.81rem;
            font-weight: 600;
            margin: 4px 0 12px 0;
        }}
        .s04-support-strip {{
            background: {BG_PAGE_SUBTLE};
            border: 1px solid {BORDER_SUBTLE};
            border-radius: 10px;
            padding: 12px 16px;
            margin-top: 12px;
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
            gap: 10px 16px;
        }}
        .s04-support-item {{
            font-size: 0.84rem;
            color: {TEXT_DARK};
        }}
        .s04-support-item span {{
            display: block;
            color: {TEXT_MUTED};
            font-size: 0.75rem;
            font-weight: 500;
            margin-bottom: 2px;
        }}

        /* Visual Stop-Loss Cards */
        .s04-sl-card {{
            background: {COLOR_WHITE};
            border: 1px solid {BORDER_SUBTLE};
            border-radius: 10px;
            padding: 13px 15px;
            margin-bottom: 10px;
            transition: border-color 0.16s ease, box-shadow 0.16s ease;
        }}
        .s04-sl-card:hover {{
            border-color: {COLOR_TERRACOTTA};
            box-shadow: 0 4px 12px rgba(60, 65, 91, 0.08);
        }}
        .s04-sl-card-highlight {{
            border: 2px solid {COLOR_TERRACOTTA};
            background: {COLOR_LIGHT_PINK_SOFT};
        }}
        .s04-sl-hdr {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 8px;
        }}
        .s04-sl-ticker {{
            font-size: 0.98rem;
            font-weight: 700;
            color: {COLOR_NAVY};
        }}
        .s04-sl-badge {{
            font-size: 0.76rem;
            font-weight: 700;
            padding: 2px 10px;
            border-radius: 999px;
        }}
        .s04-sl-track {{
            position: relative;
            height: 10px;
            background: #E5E9F0;
            border-radius: 999px;
            overflow: hidden;
            margin: 6px 0 8px 0;
        }}
        .s04-sl-fill {{
            height: 100%;
            border-radius: 999px;
        }}
        .s04-sl-meta {{
            display: flex;
            justify-content: space-between;
            flex-wrap: wrap;
            gap: 6px;
            font-size: 0.79rem;
            color: {TEXT_DARK};
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def sanitize_ui_text(text: Any, fallback: str = "") -> str:
    """
    Hide Excel workbook filenames (.xlsx/.xls/.csv), internal worksheet names,
    and internal variable names from user-facing dashboard captions and headers.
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
    out = df.copy()
    out.columns = [sanitize_ui_text(c, str(c)) for c in out.columns]
    return out


def render_section_header(title: str, caption: str) -> None:
    safe_title = html.escape(sanitize_ui_text(title, title))
    safe_caption = html.escape(sanitize_ui_text(caption, caption))
    st.markdown(
        f"""
        <div class="s04-sec-hdr">
            <h3>{safe_title}</h3>
            <div class="s04-sec-cap">{safe_caption}</div>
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
    """Strict sign convention: < 0 Red, > 0 Green, == 0 or missing Neutral Gray."""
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
    highlight_col: str | None = None,
    highlight_value: str | None = None,
):
    """Apply consistent conditional formatting and optional row highlighting to tables."""
    clean_df = sanitize_dataframe_labels(df)
    clean_df = clean_df.replace({None: np.nan, "None": np.nan, "nan": np.nan})
    styler = clean_df.style

    if (
        highlight_col
        and highlight_value
        and highlight_value != "All"
        and highlight_col in clean_df.columns
    ):
        target_upper = str(highlight_value).strip().upper()

        def _row_hl(row: pd.Series) -> list[str]:
            cell_str = str(row[highlight_col]).strip().upper()
            if target_upper in cell_str:
                return [f"background-color: {COLOR_LIGHT_PINK_SOFT}; font-weight: 700;"] * len(row)
            return [""] * len(row)

        styler = styler.apply(_row_hl, axis=1)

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
    date_tag: str = "",
    subtitle: str = "",
    tooltip: str = "",
    conditional: bool = True,
    accent_color: str | None = None,
) -> None:
    """Render an interactive KPI card with conditional coloring, date tag, and hover tooltip."""
    num = _to_float(value)
    if num is None:
        display_val = "—"
        val_color = COLOR_ZERO
    else:
        clean_num = 0.0 if abs(num) <= ZERO_TOL else num
        display_val = fmt.format(clean_num)
        val_color = get_sign_color(clean_num) if conditional else (accent_color or COLOR_NAVY)

    border_top_color = accent_color or (val_color if conditional and num is not None and abs(num) > ZERO_TOL else COLOR_NAVY)
    tip_text = tooltip or subtitle or label
    date_html = f'<div class="s04-kpi-date">{html.escape(date_tag)}</div>' if date_tag else ""
    sub_html = (
        f'<div class="s04-kpi-sub">{html.escape(sanitize_ui_text(subtitle, subtitle))}</div>'
        if subtitle
        else ""
    )

    st.markdown(
        f"""
        <div class="s04-kpi-card" style="border-top-color: {border_top_color};" title="{html.escape(tip_text)}">
            <div class="s04-kpi-tooltip">{html.escape(tip_text)}</div>
            <div class="s04-kpi-top">
                <div class="s04-kpi-label">{html.escape(label)}</div>
                <span class="s04-info-dot">i</span>
            </div>
            <div class="s04-kpi-val" style="color: {val_color};">{html.escape(display_val)}</div>
            {date_html}
            {sub_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def _norm_token(s: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def _pick_key(mapping: dict[str, Any], candidates: list[str], default: Any = None) -> Any:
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
        "cagr",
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
            for k in ("return", "weight", "alloc", "pct", "%", "alpha", "vol", "error", "rate", "drawdown", "var", "cagr")
        ):
            is_signed = any(
                s in col_l for s in ("return", "alpha", "excess", "diff", "gain", "active", "outperform", "cagr")
            )
            fmt_map[col] = "{:+.2%}" if is_signed else "{:.2%}"
        elif any(k in col_l for k in ("ratio", "beta", "sharpe", "treynor", "information")):
            fmt_map[col] = "{:+.2f}" if "beta" not in col_l else "{:.2f}"
        elif any(k in col_l for k in ("pnl", "p&l", "profit", "loss", "gain", "diff", "value", "capital", "price")):
            is_signed = any(s in col_l for s in ("pnl", "p&l", "profit", "loss", "gain", "diff"))
            fmt_map[col] = "{:+,.0f}" if is_signed else "{:,.2f}"
        else:
            fmt_map[col] = "{:,.2f}"
    return fmt_map


# ==============================================================================
# 5. SECTION 1 – PORTFOLIO OVERVIEW (4 INTERACTIVE KPI CARDS)
# ==============================================================================
def render_section_overview(context: dict[str, Any], df_weekly: pd.DataFrame) -> None:
    render_section_header(
        "1. Portfolio Overview",
        "Monitoring Period: 26 Oct – 04 Dec 2026 | Data as of: 04 Dec 2026",
    )

    kpis = _pick_key(context, ["kpis", "summary_kpis", "portfolio_kpis", "overview", "summary"], {}) or {}
    if not isinstance(kpis, dict):
        kpis = {}
    kpi_space: dict[str, Any] = {**context, **kpis}

    initial_val = _pick_key(
        kpi_space,
        ["initial_value", "Initial Value", "starting_capital", "Cost Basis", "Initial Capital", "capital"],
    )
    if _to_float(initial_val) is None:
        initial_val = INITIAL_CAPITAL_VND

    latest_val = _pick_key(
        kpi_space,
        [
            "adjusted_value",
            "Adjusted Portfolio Value",
            "latest_value",
            "current_value",
            "Current Value",
            "ending_value",
            "Portfolio Value",
            "final_value",
        ],
    )
    total_pnl = _pick_key(
        kpi_space,
        ["total_pnl", "Net P/L", "Portfolio Profit/Loss", "Profit/Loss", "PnL", "Net PnL", "Total P/L", "net_loss"],
    )
    cum_return = _pick_key(
        kpi_space,
        ["total_return", "Total Return", "cumulative_return", "Portfolio Cumulative Return", "Cumulative Return", "port_return"],
    )
    bench_return = _pick_key(
        kpi_space,
        ["benchmark_return", "Benchmark Return", "Benchmark Cumulative Return", "vnindex_return", "bench_return"],
    )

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
                if latest_val is None:
                    latest_val = float(s_val.iloc[-1])
                if total_pnl is None:
                    base_cap = float(s_val.iloc[0]) if len(s_val) >= 2 else float(_to_float(initial_val) or INITIAL_CAPITAL_VND)
                    total_pnl = float(s_val.iloc[-1] - base_cap)
        if cum_return is None and port_ret_col:
            s_ret = pd.to_numeric(df_weekly[port_ret_col], errors="coerce").dropna()
            if len(s_ret) >= 1:
                cum_return = float(s_ret.iloc[-1])
        if bench_return is None and bench_ret_col:
            s_b = pd.to_numeric(df_weekly[bench_ret_col], errors="coerce").dropna()
            if len(s_b) >= 1:
                bench_return = float(s_b.iloc[-1])

    c1, c2, c3, c4 = st.columns(4, gap="medium")
    with c1:
        render_kpi_card(
            label="Latest Portfolio Value",
            value=latest_val,
            fmt="VND {:,.0f}",
            date_tag="As of 04 Dec 2026",
            subtitle=f"Initial Capital: VND {_to_float(initial_val):,.0f}",
            tooltip=(
                "Latest Portfolio Value reflects the portfolio's valuation at the end of the "
                "actual monitoring window (04 Dec 2026), including remaining cash and accrued dividends."
            ),
            conditional=False,
            accent_color=COLOR_NAVY,
        )
    with c2:
        render_kpi_card(
            label="Total Profit / Loss (VND)",
            value=total_pnl,
            fmt="VND {:+,.0f}",
            date_tag="26 Oct – 04 Dec 2026",
            subtitle="Net monetary gain / loss vs. initial capital",
            tooltip=(
                "Total Profit / Loss (VND) = Latest Portfolio Value − Initial Investment Capital (VND 5.00B). "
                "Green indicates net profit; red indicates net drawdown."
            ),
            conditional=True,
        )
    with c3:
        render_kpi_card(
            label="Portfolio Cumulative Return (%)",
            value=cum_return,
            fmt="{:+.2%}",
            date_tag="26 Oct – 04 Dec 2026",
            subtitle="Total percentage return over monitoring window",
            tooltip=(
                "Portfolio Cumulative Return (%) measures total percentage performance of the approved "
                "DHG/BMP/GMD portfolio from 26 Oct 2026 through 04 Dec 2026."
            ),
            conditional=True,
        )
    with c4:
        render_kpi_card(
            label="VN-Index Benchmark Return (%)",
            value=bench_return,
            fmt="{:+.2%}",
            date_tag="26 Oct – 04 Dec 2026",
            subtitle="Broad Vietnam equity market benchmark",
            tooltip=(
                "VN-Index Benchmark Return (%) represents the cumulative return of the VN-Index "
                "over the exact same monitoring window (26 Oct – 04 Dec 2026)."
            ),
            conditional=True,
        )


# ==============================================================================
# 6. SECTION 2 – PORTFOLIO PERFORMANCE & BENCHMARK COMPARISON (BASE = 100)
# ==============================================================================
def _prepare_base100_series(df_weekly: pd.DataFrame) -> pd.DataFrame:
    """
    Build a normalized Base = 100 comparison DataFrame using ONLY actual recorded observations.
    Never interpolates or invents dates.
    """
    if df_weekly is None or df_weekly.empty:
        return pd.DataFrame()

    date_col = _pick_col(df_weekly, ["Date", "date", "Week", "week", "Period", "Trading Date"])
    if date_col is None:
        return pd.DataFrame()

    work = df_weekly.copy()
    work["_date_label"] = work[date_col].astype(str).str.strip()

    # Check if Base = 100 columns already exist in workbook output
    p_b100_col = _pick_col(
        work,
        ["Portfolio Base 100", "Portfolio Normalized", "portfolio_base100", "Portfolio_100", "Port_Norm"],
    )
    b_b100_col = _pick_col(
        work,
        ["VN-Index Base 100", "Benchmark Base 100", "VNINDEX Base 100", "benchmark_base100", "Bench_Norm"],
    )

    if p_b100_col and b_b100_col:
        work["Portfolio (Base = 100)"] = pd.to_numeric(work[p_b100_col], errors="coerce")
        work["VN-Index (Base = 100)"] = pd.to_numeric(work[b_b100_col], errors="coerce")
    else:
        # Derive Base = 100 directly from actual cumulative return or actual value series
        p_ret_col = _pick_col(
            work,
            ["Portfolio Cumulative Return", "Total Return", "Cumulative Return", "portfolio_cum_return", "Portfolio Return"],
        )
        b_ret_col = _pick_col(
            work,
            ["Benchmark Cumulative Return", "Benchmark Return", "VN-Index Cumulative Return", "benchmark_cum_return"],
        )
        p_val_col = _pick_col(work, ["Adjusted Value", "Portfolio Value", "portfolio_value", "NAV"])
        b_val_col = _pick_col(work, ["VNINDEX", "VN-Index", "Benchmark Value", "Benchmark Level", "vnindex_close"])

        if p_ret_col:
            s_pr = pd.to_numeric(work[p_ret_col], errors="coerce")
            first_pr = s_pr.dropna().iloc[0] if not s_pr.dropna().empty else 0.0
            work["Portfolio (Base = 100)"] = 100.0 * (1.0 + s_pr) / (1.0 + first_pr)
        elif p_val_col:
            s_pv = pd.to_numeric(work[p_val_col], errors="coerce")
            first_pv = s_pv.dropna().iloc[0] if not s_pv.dropna().empty else np.nan
            work["Portfolio (Base = 100)"] = 100.0 * (s_pv / first_pv)
        else:
            return pd.DataFrame()

        if b_ret_col:
            s_br = pd.to_numeric(work[b_ret_col], errors="coerce")
            first_br = s_br.dropna().iloc[0] if not s_br.dropna().empty else 0.0
            work["VN-Index (Base = 100)"] = 100.0 * (1.0 + s_br) / (1.0 + first_br)
        elif b_val_col:
            s_bv = pd.to_numeric(work[b_val_col], errors="coerce")
            first_bv = s_bv.dropna().iloc[0] if not s_bv.dropna().empty else np.nan
            work["VN-Index (Base = 100)"] = 100.0 * (s_bv / first_bv)
        else:
            return pd.DataFrame()

    valid = work.dropna(subset=["Portfolio (Base = 100)", "VN-Index (Base = 100)"]).copy()
    valid["Spread (Pts)"] = valid["Portfolio (Base = 100)"] - valid["VN-Index (Base = 100)"]
    return valid


def render_section_benchmark_comparison(
    context: dict[str, Any], df_weekly: pd.DataFrame, used_paths: set[str]
) -> None:
    render_section_header(
        "2. Portfolio Performance & Benchmark Comparison",
        "Normalized Base = 100 Trajectory | Monitoring Period: 26 Oct – 04 Dec 2026 | Data as of: 04 Dec 2026",
    )

    df_norm = _prepare_base100_series(df_weekly)
    if not df_norm.empty:
        obs_dates = df_norm["_date_label"].tolist()

        # Interactive date-range selector built strictly from actual available observations
        if len(obs_dates) >= 2:
            start_obs, end_obs = st.select_slider(
                "Filter Observation Window (Actual Recorded Dates)",
                options=obs_dates,
                value=(obs_dates[0], obs_dates[-1]),
                key="s04_perf_date_range_slider",
            )
            i_start = obs_dates.index(start_obs)
            i_end = obs_dates.index(end_obs)
            if i_start > i_end:
                i_start, i_end = i_end, i_start
            df_plot = df_norm.iloc[i_start : i_end + 1].copy()
        else:
            df_plot = df_norm.copy()

        # Re-anchor visual Base = 100 to the start of the selected observation window
        p0 = float(df_plot["Portfolio (Base = 100)"].iloc[0])
        b0 = float(df_plot["VN-Index (Base = 100)"].iloc[0])
        df_plot["Port_Display"] = 100.0 * (df_plot["Portfolio (Base = 100)"] / p0)
        df_plot["Bench_Display"] = 100.0 * (df_plot["VN-Index (Base = 100)"] / b0)
        df_plot["Diff_Display"] = df_plot["Port_Display"] - df_plot["Bench_Display"]

        latest_spread = float(df_plot["Diff_Display"].iloc[-1])
        period_port_ret = (float(df_plot["Port_Display"].iloc[-1]) / 100.0) - 1.0
        period_bench_ret = (float(df_plot["Bench_Display"].iloc[-1]) / 100.0) - 1.0
        status_word = "Outperformed VN-Index" if latest_spread > ZERO_TOL else (
            "Underperformed VN-Index" if latest_spread < -ZERO_TOL else "Matched VN-Index"
        )
        badge_color = get_sign_color(latest_spread)

        st.markdown(
            f"""
            <div class="s04-callout" style="border-left-color: {badge_color};">
                <strong>Relative Benchmark Standing ({html.escape(df_plot['_date_label'].iloc[0])} → {html.escape(df_plot['_date_label'].iloc[-1])}):</strong>
                Approved Portfolio <strong style="color: {badge_color};">{status_word} by {latest_spread:+.2f} index pts ({(period_port_ret - period_bench_ret):+.2%})</strong>
                &nbsp;|&nbsp; Portfolio: <strong style="color: {get_sign_color(period_port_ret)};">{period_port_ret:+.2%}</strong>
                &nbsp;vs.&nbsp; VN-Index: <strong style="color: {get_sign_color(period_bench_ret)};">{period_bench_ret:+.2%}</strong>
            </div>
            """,
            unsafe_allow_html=True,
        )

        focus_series = st.radio(
            "Highlight performance series",
            options=["Both", "Portfolio", "VN-Index"],
            horizontal=True,
            key="s04_benchmark_focus",
        )

        if HAS_PLOTLY:
            fig = go.Figure()
            fig.add_trace(
                go.Scatter(
                    x=df_plot["_date_label"],
                    y=df_plot["Port_Display"],
                    mode="lines+markers",
                    name="Approved Portfolio (Base = 100)",
                    line=dict(color=COLOR_TERRACOTTA, width=4.0 if focus_series == "Portfolio" else 3.2, dash="solid"),
                    marker=dict(size=7, color=COLOR_TERRACOTTA, line=dict(width=1.5, color=COLOR_WHITE)),
                    customdata=np.stack([df_plot["Bench_Display"], df_plot["Diff_Display"]], axis=-1),
                    hovertemplate=(
                        "<b>Date:</b> %{x}<br>"
                        "<b>Approved Portfolio:</b> %{y:.2f}<br>"
                        "<b>VN-Index Benchmark:</b> %{customdata[0]:.2f}<br>"
                        "<b>Performance Difference:</b> %{customdata[1]:+.2f} pts"
                        "<extra></extra>"
                    ),
                )
            )
            fig.add_trace(
                go.Scatter(
                    x=df_plot["_date_label"],
                    y=df_plot["Bench_Display"],
                    mode="lines+markers",
                    name="VN-Index Benchmark (Base = 100)",
                    line=dict(color=COLOR_NAVY, width=4.0 if focus_series == "VN-Index" else 2.6, dash="dash"),
                    marker=dict(size=6, color=COLOR_NAVY),
                    hovertemplate="<b>VN-Index Benchmark:</b> %{y:.2f}<extra></extra>",
                )
            )
            fig.add_hline(y=100.0, line_width=1, line_dash="dot", line_color=TEXT_MUTED, opacity=0.75)
            fig.update_layout(
                title=dict(
                    text="Normalized Performance Comparison: Approved Portfolio vs. VN-Index (Base = 100)",
                    font=dict(size=14, color=COLOR_NAVY),
                    x=0.0,
                ),
                height=360,
                margin=dict(l=16, r=16, t=44, b=18),
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor=COLOR_WHITE,
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                yaxis=dict(
                    title="Normalized Index Level (Base = 100)",
                    gridcolor=BORDER_SUBTLE,
                    zeroline=False,
                ),
                xaxis=dict(
                    title="Monitoring Date (Actual Observations)",
                    gridcolor=BORDER_SUBTLE,
                    showspikes=True,
                    spikemode="across",
                    spikesnap="cursor",
                    spikecolor=COLOR_TERRACOTTA,
                    spikethickness=1,
                ),
                hovermode="x unified",
            )
            st.plotly_chart(fig, use_container_width=True)

    # Benchmark Comparison Summary Table
    path_b, df_bench = _find_df_by_keys_or_cols(
        context,
        key_candidates=["df_benchmark", "benchmark_comparison", "df_bench", "relative_performance", "benchmark"],
        col_hints=["VNINDEX", "VN-Index", "Benchmark", "Excess Return", "Active Return", "Portfolio"],
        exclude_paths=used_paths,
        min_score=1,
    )
    if not df_bench.empty:
        if path_b:
            used_paths.add(path_b)
        # Present a short investor-friendly table first; retain raw technical fields separately.
        with st.expander("View Detailed Performance Data", expanded=False):
            date_c = _pick_col(df_bench, ["Date", "Trading Date", "Monitoring Date"])
            port_c = _pick_col(df_bench, ["Portfolio_100", "Portfolio Base 100", "Portfolio (Base = 100)", "Portfolio Index"])
            bench_c = _pick_col(df_bench, ["VNIndex_100", "VNIndex 100", "VN-Index Base 100", "VN-Index (Base = 100)", "Index_100"])
            diff_c = _pick_col(df_bench, ["Performance Difference", "Spread", "Excess Return", "Active Return"])
            simple_cols = [c for c in [date_c, port_c, bench_c, diff_c] if c and c in df_bench.columns]
            if simple_cols:
                simple_df = df_bench[simple_cols].copy()
                simple_df.columns = ["Date" if c == date_c else "Portfolio Index" if c == port_c else "VN-Index" if c == bench_c else "Performance Difference" for c in simple_cols]
                st.dataframe(
                    style_financial_dataframe(simple_df, signed_cols=["Performance Difference"], format_map=_infer_format_map(simple_df)),
                    use_container_width=True,
                    hide_index=True,
                )
            else:
                st.info("A simplified view could not be mapped from the available columns. The technical table remains available below.")
            with st.expander("View technical calculation data", expanded=False):
                st.dataframe(
                    style_financial_dataframe(df_bench, signed_cols=_detect_signed_columns(df_bench), format_map=_infer_format_map(df_bench)),
                    use_container_width=True,
                    hide_index=True,
                )


# ==============================================================================
# 7. SECTION 3 – APPROVED PORTFOLIO HOLDINGS & STOP-LOSS MONITORING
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
    return f"color: {COLOR_POS}; background-color: {BG_POS}; font-weight: 700;"


def render_section_holdings_and_stoploss(context: dict[str, Any], used_paths: set[str]) -> None:
    render_section_header(
        "3. Portfolio Holdings & Stop-Loss Monitor",
        "Latest position status as of 04 Dec 2026 | Actual monitoring: 26 Oct – 04 Dec 2026",
    )

    path_h, df_holdings = _find_df_by_keys_or_cols(
        context,
        key_candidates=["df_holdings", "df_stocks", "stock_performance", "holdings", "df_positions", "stock_returns"],
        col_hints=["Ticker", "Stock", "Initial Value", "Ending Value", "Dividend", "Total Return", "Price Return"],
        exclude_paths=used_paths,
        min_score=1,
    )
    if path_h:
        used_paths.add(path_h)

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

    # Position attribution is available on demand; keep the landing view concise.
    if not df_holdings.empty:
        with st.expander("View Portfolio Allocation & Position Details", expanded=False):
            h_stock_col = _pick_col(df_holdings, ["Stock", "Ticker", "Component", "Symbol", "Asset"])
            st.dataframe(
                style_financial_dataframe(
                    df_holdings,
                    signed_cols=_detect_signed_columns(df_holdings),
                    format_map=_infer_format_map(df_holdings),
                    highlight_col=h_stock_col,
                    highlight_value=st.session_state.get("s04_stock_detail_selector", "DHG"),
                ),
                use_container_width=True,
                hide_index=True,
            )

    if df_sl.empty:
        st.info("Stop-loss monitoring details are not available in the loaded dataset.")
        return

    stock_col = _pick_col(df_sl, ["Stock", "Ticker", "Symbol", "Asset", "stock", "ticker"])
    entry_col = _pick_col(df_sl, ["Entry Price (Purchase Price)", "Entry Price", "Purchase Price", "Buy Price", "Cost Price", "entry_price"])
    curr_col = _pick_col(df_sl, ["Current Price", "Market Price", "Last Price", "Price", "current_price"])
    sl_col = _pick_col(df_sl, ["Stop-Loss Price", "Stop Loss Price", "SL Price", "Stop-Loss", "stop_loss_price"])
    ret_col = _pick_col(df_sl, ["Current Return", "Price Return", "Return", "Unrealized Return", "current_return"])
    status_col = _pick_col(df_sl, ["Status", "SL Status", "Alert Status", "Signal", "status"])
    warn_col = _pick_col(df_sl, ["Warning Margin", "Distance to Warning", "Warning Buffer"])

    if not all([stock_col, entry_col, curr_col, sl_col]):
        st.warning("The loaded stop-loss data is missing one or more required fields.")
        with st.expander("View available monitoring data"):
            st.dataframe(sanitize_dataframe_labels(df_sl), use_container_width=True, hide_index=True)
        return

    work = df_sl.copy()
    work["_stock_key"] = work[stock_col].astype(str).str.strip().str.upper()
    work = work[work["_stock_key"].isin(["DHG", "BMP", "GMD"])].copy()
    if work.empty:
        st.warning("No DHG, BMP or GMD rows were found in the stop-loss dataset.")
        return

    # Keep the latest available row for each stock; do not aggregate daily observations.
    date_col = _pick_col(work, ["Date", "Monitoring Date", "Trading Date"])
    if date_col:
        parsed_dates = pd.to_datetime(work[date_col], errors="coerce", dayfirst=True)
        work["_parsed_date"] = parsed_dates
        work = work.sort_values("_parsed_date")
    latest = work.groupby("_stock_key", as_index=False).tail(1).copy()

    if status_col:
        latest["_status"] = latest[status_col].apply(_normalize_sl_status)
    else:
        latest["_status"] = latest.apply(
            lambda r: _derive_status_from_existing_thresholds(r, curr_col, sl_col, warn_col), axis=1
        )
    latest["_entry"] = pd.to_numeric(latest[entry_col], errors="coerce")
    latest["_current"] = pd.to_numeric(latest[curr_col], errors="coerce")
    latest["_stop"] = pd.to_numeric(latest[sl_col], errors="coerce")
    if ret_col:
        latest["_return"] = pd.to_numeric(latest[ret_col], errors="coerce")
    else:
        latest["_return"] = (latest["_current"] - latest["_entry"]) / latest["_entry"]
    latest["_buffer"] = (latest["_current"] - latest["_stop"]) / latest["_current"]

    stock_order = ["DHG", "BMP", "GMD"]
    available = [x for x in stock_order if x in latest["_stock_key"].tolist()]
    selected_stock = st.radio(
        "Select a holding",
        options=available,
        horizontal=True,
        key="s04_stock_detail_selector",
    )
    row = latest.loc[latest["_stock_key"] == selected_stock].iloc[-1]

    status = str(row["_status"])
    status_color = COLOR_NEG if status == "Triggered" else COLOR_WARN if status == "Approaching Stop-Loss" else COLOR_POS
    status_bg = BG_NEG if status == "Triggered" else BG_WARN if status == "Approaching Stop-Loss" else BG_POS

    st.markdown(
        f"""
        <div class="s04-sl-card s04-sl-card-highlight">
          <div class="s04-sl-hdr">
            <span class="s04-sl-ticker">{html.escape(selected_stock)} — Latest Position</span>
            <span class="s04-sl-badge" style="color:{status_color};background:{status_bg};">{html.escape(status)}</span>
          </div>
          <div class="s04-sl-meta">
            <span>Entry Price<br><strong>{row["_entry"]:,.2f}</strong></span>
            <span>Latest Price<br><strong>{row["_current"]:,.2f}</strong></span>
            <span>Stop-Loss Price<br><strong>{row["_stop"]:,.2f}</strong></span>
            <span>Return<br><strong style="color:{get_sign_color(row["_return"])};">{row["_return"]:+.2%}</strong></span>
            <span>Buffer to Stop-Loss<br><strong style="color:{get_sign_color(row["_buffer"])};">{row["_buffer"]:+.2%}</strong></span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Compact all-holdings status overview; technical daily rows remain hidden by default.
    overview = latest[["_stock_key", "_entry", "_current", "_stop", "_return", "_buffer", "_status"]].copy()
    overview.columns = ["Stock", "Entry Price", "Latest Price", "Stop-Loss Price", "Return", "Buffer to Stop-Loss", "Status"]
    with st.expander("View all holdings at a glance", expanded=True):
        st.dataframe(
            style_financial_dataframe(
                overview,
                signed_cols=["Return", "Buffer to Stop-Loss"],
                format_map={
                    "Entry Price": "{:,.2f}",
                    "Latest Price": "{:,.2f}",
                    "Stop-Loss Price": "{:,.2f}",
                    "Return": "{:+.2%}",
                    "Buffer to Stop-Loss": "{:+.2%}",
                },
                extra_col_stylers={"Status": _style_sl_status_badge},
                highlight_col="Stock",
                highlight_value=selected_stock,
            ),
            use_container_width=True,
            hide_index=True,
        )

    st.caption("Safe = current price remains above the stop-loss level. Approaching = close to the threshold. Triggered = current price has reached or fallen below the threshold.")

    with st.expander("View daily Stop-Loss history & technical calculations", expanded=False):
        st.caption("Detailed daily observations and calibration inputs are retained here for review; they are not required for the main monitoring view.")
        detail = df_sl.copy()
        if stock_col:
            detail = detail[detail[stock_col].astype(str).str.strip().str.upper() == selected_stock]
        st.dataframe(
            style_financial_dataframe(
                detail,
                signed_cols=_detect_signed_columns(detail),
                format_map=_infer_format_map(detail),
            ),
            use_container_width=True,
            hide_index=True,
        )
        if not df_sl_calib.empty:
            st.markdown("**Stop-Loss Calibration Details**")
            calib = df_sl_calib.copy()
            calib_stock = _pick_col(calib, ["Stock", "Ticker", "Symbol"])
            if calib_stock:
                calib = calib[calib[calib_stock].astype(str).str.strip().str.upper() == selected_stock]
            st.dataframe(
                style_financial_dataframe(calib, signed_cols=_detect_signed_columns(calib), format_map=_infer_format_map(calib)),
                use_container_width=True,
                hide_index=True,
            )


# ==============================================================================
# 8. SECTION 4 – RISK-ADJUSTED PERFORMANCE RATIOS
# ==============================================================================
def _build_period_datasets(context: dict[str, Any]) -> tuple[dict[str, pd.DataFrame], dict[str, Any]]:
    """
    Bind the two clean evaluation period labels directly to `df_sim` (28-day live simulation)
    and `df_pre` (5-year historical reference) plus workbook `metrics` metadata.
    """
    ratios_raw = context.get("_ratios_raw")
    df_sim: pd.DataFrame | None = None
    df_pre: pd.DataFrame | None = None
    metrics_meta: dict[str, Any] = {}

    if isinstance(ratios_raw, dict):
        if isinstance(ratios_raw.get("df_sim"), pd.DataFrame):
            df_sim = ratios_raw["df_sim"]
        if isinstance(ratios_raw.get("df_pre"), pd.DataFrame):
            df_pre = ratios_raw["df_pre"]
        if isinstance(ratios_raw.get("metrics"), dict):
            metrics_meta = dict(ratios_raw["metrics"])

    if df_sim is None and isinstance(context.get("df_sim"), pd.DataFrame):
        df_sim = context["df_sim"]
    if df_pre is None and isinstance(context.get("df_pre"), pd.DataFrame):
        df_pre = context["df_pre"]
    if not metrics_meta and isinstance(context.get("metrics"), dict):
        metrics_meta = dict(context["metrics"])

    period_dfs: dict[str, pd.DataFrame] = {}
    if isinstance(df_sim, pd.DataFrame) and not df_sim.empty:
        period_dfs[PERIOD_LABEL_LIVE] = df_sim
    if isinstance(df_pre, pd.DataFrame) and not df_pre.empty:
        period_dfs[PERIOD_LABEL_HIST] = df_pre

    return period_dfs, metrics_meta


def _normalize_ratio_output(raw_res: Any) -> dict[str, Any]:
    if raw_res is None:
        return {}
    if isinstance(raw_res, dict):
        out: dict[str, Any] = {}
        for k, v in raw_res.items():
            if isinstance(v, dict):
                out.update(v)
            else:
                out[k] = v
        return out
    if isinstance(raw_res, (tuple, list)):
        merged: dict[str, Any] = {}
        for item in raw_res:
            merged.update(_normalize_ratio_output(item))
        return merged
    if isinstance(raw_res, pd.DataFrame) and not raw_res.empty:
        if raw_res.shape[1] >= 2 and raw_res.iloc[:, 0].dtype == object:
            return {
                str(r[raw_res.columns[0]]).strip(): r[raw_res.columns[1]]
                for _, r in raw_res.iterrows()
                if pd.notna(r[raw_res.columns[0]])
            }
        return raw_res.iloc[0].to_dict()
    return {}


def _fallback_compute_performance_ratios(
    df: pd.DataFrame,
    metrics_meta: dict[str, Any],
) -> tuple[dict[str, Any], list[str]]:
    """
    Compute risk-adjusted ratios directly from `df_sim` or `df_pre` using the exact
    workbook weights, risk-free rate, and 252-day annualization convention if needed.
    Also reports any genuinely missing inputs without inventing numbers.
    """
    missing_inputs: list[str] = []
    if df is None or df.empty:
        return {}, ["Return series DataFrame is empty for the selected evaluation period."]

    weights = metrics_meta.get("weights") if isinstance(metrics_meta.get("weights"), dict) else APPROVED_WEIGHTS
    rf_raw = _pick_key(metrics_meta, ["rf", "risk_free_rate", "Rf", "RF", "annual_rf"])
    rf = _to_float(rf_raw)
    if rf is None:
        missing_inputs.append("Risk-Free Rate (rf)")
        rf = 0.0

    ann_factor = _to_float(_pick_key(metrics_meta, ["periods_per_year", "trading_days", "ann_factor"])) or 252.0

    port_col = _pick_col(df, ["Portfolio", "Portfolio Return", "port_ret", "rp", "Return_P", "Portfolio_Return"])
    if port_col is not None:
        rp = pd.to_numeric(df[port_col], errors="coerce")
    else:
        rp = pd.Series(0.0, index=df.index, dtype=float)
        matched_tickers = 0
        for ticker, w in weights.items():
            w_val = _to_float(w)
            t_col = _pick_col(df, [str(ticker), f"{ticker}_ret", f"{ticker} Return", f"r_{ticker}"])
            if w_val is not None and t_col is not None:
                rp = rp + w_val * pd.to_numeric(df[t_col], errors="coerce")
                matched_tickers += 1
        if matched_tickers == 0:
            missing_inputs.append("Portfolio or constituent stock return columns (DHG, BMP, GMD)")
            return {"Risk-Free Rate": rf}, missing_inputs

    bench_col = _pick_col(
        df,
        ["VNINDEX", "VN-Index", "Benchmark", "Benchmark Return", "bench_ret", "rm", "rb", "VNINDEX Return"],
    )
    if bench_col is None:
        missing_inputs.append("VN-Index benchmark return column")
        return {"Risk-Free Rate": rf}, missing_inputs
    rb = pd.to_numeric(df[bench_col], errors="coerce")

    valid = pd.DataFrame({"rp": rp, "rb": rb}).dropna()
    n_obs = int(len(valid))
    if n_obs < 2:
        missing_inputs.append(f"At least 2 paired return observations (found {n_obs})")
        return {"Observation Count": n_obs, "Risk-Free Rate": rf}, missing_inputs

    rp_s = valid["rp"]
    rb_s = valid["rb"]
    active_s = rp_s - rb_s

    mean_p_ann = float(rp_s.mean() * ann_factor)
    mean_b_ann = float(rb_s.mean() * ann_factor)
    vol_p = float(rp_s.std(ddof=1) * np.sqrt(ann_factor))
    vol_b = float(rb_s.std(ddof=1) * np.sqrt(ann_factor))
    te = float(active_s.std(ddof=1) * np.sqrt(ann_factor))

    var_b = float(rb_s.var(ddof=1))
    cov_pb = float(rp_s.cov(rb_s))
    beta = (cov_pb / var_b) if var_b > ZERO_TOL else np.nan

    sharpe = ((mean_p_ann - rf) / vol_p) if vol_p > ZERO_TOL else np.nan
    treynor = ((mean_p_ann - rf) / beta) if (not np.isnan(beta) and abs(beta) > ZERO_TOL) else np.nan
    jensen_alpha = (mean_p_ann - (rf + beta * (mean_b_ann - rf))) if not np.isnan(beta) else np.nan
    info_ratio = ((mean_p_ann - mean_b_ann) / te) if te > ZERO_TOL else np.nan

    return (
        {
            "Sharpe Ratio": sharpe,
            "Jensen's Alpha": jensen_alpha,
            "Information Ratio": info_ratio,
            "Treynor Ratio": treynor,
            "Portfolio Beta": beta,
            "Annualized Portfolio Volatility": vol_p,
            "Benchmark Volatility": vol_b,
            "Tracking Error": te,
            "Risk-Free Rate": rf,
            "Observation Count": n_obs,
        },
        missing_inputs,
    )


def _compute_ratios_for_period(
    selected_label: str,
    selected_df: pd.DataFrame | None,
    metrics_meta: dict[str, Any],
    context: dict[str, Any],
) -> tuple[dict[str, Any], list[str]]:
    """
    Pass the selected evaluation period's DataFrame (`df_sim` or `df_pre`) and workbook
    `metrics` parameters into `data_loader.compute_performance_ratios()`.
    """
    result: dict[str, Any] = {}
    missing_notes: list[str] = []

    period_tag = "sim" if selected_label == PERIOD_LABEL_LIVE else "pre"
    for candidate_key in (
        f"ratios_{period_tag}",
        f"{period_tag}_ratios",
        f"metrics_{period_tag}",
        f"{period_tag}_metrics",
    ):
        sub = context.get(candidate_key) or metrics_meta.get(candidate_key)
        if isinstance(sub, dict):
            result.update(sub)

    if selected_df is not None and not selected_df.empty:
        weights = metrics_meta.get("weights") or APPROVED_WEIGHTS
        rf = _to_float(_pick_key(metrics_meta, ["rf", "risk_free_rate", "Rf", "RF", "annual_rf"]))
        ann_factor = _to_float(_pick_key(metrics_meta, ["periods_per_year", "trading_days", "ann_factor"]))

        if hasattr(data_loader, "compute_performance_ratios") and callable(data_loader.compute_performance_ratios):
            fn = data_loader.compute_performance_ratios
            sig = inspect.signature(fn)
            pos_args: list[Any] = []
            kwargs: dict[str, Any] = {}

            df_assigned = False
            for idx, (param_name, param) in enumerate(sig.parameters.items()):
                if param.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
                    continue

                p_low = param_name.lower()
                val_to_pass: Any = inspect.Parameter.empty

                if not df_assigned and (
                    idx == 0 or any(tok in p_low for tok in ("df", "data", "return", "series", "period"))
                ):
                    val_to_pass = selected_df
                    df_assigned = True
                elif "metric" in p_low or "meta" in p_low or "param" in p_low or "config" in p_low:
                    val_to_pass = metrics_meta
                elif "weight" in p_low or p_low == "w":
                    val_to_pass = weights
                elif p_low in {"rf", "r_f", "risk_free_rate", "risk_free", "annual_rf"}:
                    if rf is not None:
                        val_to_pass = rf
                elif any(tok in p_low for tok in ("trading", "period_per", "periods_per", "ann", "freq")):
                    if ann_factor is not None:
                        val_to_pass = ann_factor
                elif param_name in metrics_meta and metrics_meta[param_name] is not None:
                    val_to_pass = metrics_meta[param_name]

                if val_to_pass is not inspect.Parameter.empty:
                    if param.kind == inspect.Parameter.POSITIONAL_ONLY:
                        pos_args.append(val_to_pass)
                    else:
                        kwargs[param_name] = val_to_pass

            try:
                raw_computed = fn(*pos_args, **kwargs)
                result.update(_normalize_ratio_output(raw_computed))
            except Exception as exc:
                missing_notes.append(f"Ratio helper fallback triggered ({exc})")

        # Populate any uncomputed ratios from the actual DataFrame series
        if _pick_key(result, ["Sharpe Ratio", "sharpe_ratio", "sharpe"]) is None:
            fb_res, fb_missing = _fallback_compute_performance_ratios(selected_df, metrics_meta)
            for k, v in fb_res.items():
                if k not in result or result[k] is None:
                    result[k] = v
            missing_notes.extend(fb_missing)

        if _pick_key(result, ["Observation Count", "observation_count", "n_obs", "obs_count", "count", "N"]) is None:
            result["Observation Count"] = int(len(selected_df.dropna(how="all")))
    else:
        missing_notes.append(f"Dataset for '{selected_label}' was not returned by the data loader.")

    for k, v in metrics_meta.items():
        if not isinstance(v, (dict, pd.DataFrame)) and k not in result:
            result[k] = v

    return result, missing_notes


def render_section_risk_ratios(context: dict[str, Any]) -> None:
    render_section_header(
        "4. Risk-Adjusted Performance Ratios",
        "Evaluation Period: 26 Oct – 04 Dec 2026 | Daily return observations available in this window",
    )

    period_dfs, metrics_meta = _build_period_datasets(context)
    # Step 4 evaluates only the actual monitoring window; historical reference is not offered here.
    selected_period = PERIOD_LABEL_LIVE
    selected_df = period_dfs.get(PERIOD_LABEL_LIVE)
    active_metrics, missing_notes = _compute_ratios_for_period(selected_period, selected_df, metrics_meta, context)

    st.markdown(
        '<div class="s04-active-pill">Evaluation Window: 26 Oct – 04 Dec 2026</div>',
        unsafe_allow_html=True,
    )

    if missing_notes and _pick_key(active_metrics, ["Sharpe Ratio", "sharpe_ratio", "sharpe"]) is None:
        st.warning(
            "Unable to compute one or more ratios for this period due to missing workbook inputs: "
            + "; ".join(dict.fromkeys(missing_notes))
        )

    ratio_configs = [
        ("Sharpe Ratio", ["Sharpe Ratio", "sharpe_ratio", "sharpe", "Sharpe"], "{:+.2f}"),
        ("Jensen's Alpha", ["Jensen's Alpha", "Jensens Alpha", "jensen_alpha", "jensens_alpha", "alpha", "Alpha"], "{:+.2%}"),
        ("Information Ratio", ["Information Ratio", "information_ratio", "info_ratio", "ir", "IR"], "{:+.2f}"),
        ("Treynor Ratio", ["Treynor Ratio", "treynor_ratio", "treynor", "Treynor"], "{:+.2f}"),
    ]

    cols = st.columns(4, gap="medium")
    for col, (display_name, candidates, fmt) in zip(cols, ratio_configs):
        val = _pick_key(active_metrics, candidates)
        meta = RATIO_METADATA[display_name]
        with col:
            render_kpi_card(
                label=display_name,
                value=val,
                fmt=fmt,
                date_tag="26 Oct – 04 Dec 2026",
                subtitle=meta["short"],
                tooltip=meta["tooltip"],
                conditional=True,
            )

    # Compact secondary supporting metrics row
    beta_val = _to_float(_pick_key(active_metrics, ["Portfolio Beta", "portfolio_beta", "beta", "Beta", "beta_p"]))
    port_vol = _to_float(
        _pick_key(
            active_metrics,
            [
                "Annualized Portfolio Volatility",
                "Portfolio Volatility",
                "annualized_portfolio_volatility",
                "portfolio_volatility",
                "port_vol",
                "ann_port_vol",
                "vol_p",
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
                "annualized_benchmark_volatility",
                "bench_vol",
                "ann_bench_vol",
                "vol_b",
                "vol_m",
                "sigma_b",
                "sigma_m",
            ],
        )
    )
    te_val = _to_float(
        _pick_key(
            active_metrics,
            [
                "Tracking Error",
                "Annualized Tracking Error",
                "tracking_error",
                "annualized_tracking_error",
                "te",
                "TE",
                "ann_te",
            ],
        )
    )
    rf_val = _to_float(_pick_key(active_metrics, ["Risk-Free Rate", "risk_free_rate", "rf", "Rf", "RF", "annual_rf"]))
    obs_val = _to_float(
        _pick_key(
            active_metrics,
            ["Observation Count", "observation_count", "observations", "Observations", "n_obs", "obs_count", "count", "N"],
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
# 9. SECTION 5 – FORWARD SCENARIO ANALYSIS (WORST / BASE / BEST CASE)
# ==============================================================================
def _build_scenario_records(context: dict[str, Any], used_paths: set[str]) -> list[dict[str, Any]]:
    """
    Extract scenario CAGR assumptions from `df_scenarios` and map internal workbook labels
    (`Bear Case`, `Base Case`, `Bull Case`) to user-facing labels (`Worst Case`, `Base Case`, `Best Case`)
    without changing any underlying CAGR assumptions or calculations.
    """
    path_s, df_scen = _find_df_by_keys_or_cols(
        context,
        key_candidates=["df_scenarios", "scenario_analysis", "df_scenario", "scenarios", "projection_scenarios"],
        col_hints=["Bear Case", "Base Case", "Bull Case", "Worst Case", "Best Case", "DHG", "VN-INDEX"],
        exclude_paths=used_paths,
        min_score=1,
    )
    if df_scen.empty:
        return []
    if path_s:
        used_paths.add(path_s)

    entity_col = _pick_col(df_scen, ["Stock / Benchmark", "Stock", "Asset", "Component", "Ticker"]) or df_scen.columns[0]
    cap_col = _pick_col(df_scen, ["Initial Capital (VND)", "Initial Capital", "Capital"])

    # Determine initial capital from workbook row if available
    init_cap = INITIAL_CAPITAL_VND
    if cap_col:
        for _, r in df_scen.iterrows():
            ent = str(r[entity_col]).strip().upper()
            if "TOTAL" in ent or "PORTFOLIO" in ent:
                v = _to_float(r[cap_col])
                if v and v > 0:
                    init_cap = v
                    break

    def _get_entity_cagr(entity_tokens: list[str], scenario_aliases: list[str]) -> float | None:
        scen_col = _pick_col(df_scen, scenario_aliases)
        if scen_col is None:
            return None
        for _, r in df_scen.iterrows():
            ent_u = str(r[entity_col]).strip().upper()
            if any(tok in ent_u for tok in entity_tokens):
                return _to_float(r[scen_col])
        return None

    records: list[dict[str, Any]] = []
    for clean_scen in SCENARIO_ORDER:
        aliases = SCENARIO_INTERNAL_ALIASES[clean_scen]
        dhg_cagr = _get_entity_cagr(["DHG"], aliases)
        bmp_cagr = _get_entity_cagr(["BMP"], aliases)
        gmd_cagr = _get_entity_cagr(["GMD"], aliases)
        port_cagr = _get_entity_cagr(["TOTAL", "PORTFOLIO"], aliases)
        bench_cagr = _get_entity_cagr(["VN-INDEX", "VNINDEX", "BENCHMARK"], aliases)

        if port_cagr is None and all(v is not None for v in (dhg_cagr, bmp_cagr, gmd_cagr)):
            port_cagr = (
                APPROVED_WEIGHTS["DHG"] * float(dhg_cagr)
                + APPROVED_WEIGHTS["BMP"] * float(bmp_cagr)
                + APPROVED_WEIGHTS["GMD"] * float(gmd_cagr)
            )

        # Compounded projections from workbook Initial Capital & CAGR
        proj_2030_val = init_cap * ((1.0 + port_cagr) ** 4) if port_cagr is not None else None
        proj_2031_val = init_cap * ((1.0 + port_cagr) ** 5) if port_cagr is not None else None
        proj_5y_gain = (proj_2031_val - init_cap) if proj_2031_val is not None else None

        records.append(
            {
                "Scenario": clean_scen,
                "DHG CAGR": dhg_cagr,
                "BMP CAGR": bmp_cagr,
                "GMD CAGR": gmd_cagr,
                "Portfolio CAGR": port_cagr,
                "Projected 2030 Value": proj_2030_val,
                "Projected 2031 Value": proj_2031_val,
                "Projected Gain": proj_5y_gain,
                "VN-Index CAGR": bench_cagr,
                "Initial Capital": init_cap,
            }
        )

    return records


def render_section_scenarios(context: dict[str, Any], used_paths: set[str]) -> None:
    records = _build_scenario_records(context, used_paths)
    if not records:
        return

    render_section_header(
        "5. Forward Scenario Analysis (Hypothetical Projections)",
        "Projection Period: 2026–2030 | Data as of: 04 Dec 2026",
    )

    # Interactive 3-Scenario Selector (Worst Case / Base Case / Best Case)
    selected_scenario = st.radio(
        "Select Hypothetical Projection Scenario",
        options=SCENARIO_ORDER,
        index=1,  # Default to Base Case
        horizontal=True,
        key="s04_scenario_selector_final",
    )

    rec_map = {r["Scenario"]: r for r in records}
    active = rec_map[selected_scenario]
    theme = SCENARIO_THEME[selected_scenario]

    st.markdown(
        f"""
        <div class="s04-active-pill" style="border-color: {theme['color']}; background: {theme['bg']};">
            Selected Scenario: <strong style="color: {theme['color']};">{html.escape(selected_scenario)}</strong>
            &nbsp;—&nbsp; {html.escape(theme['tag'])}
        </div>
        """,
        unsafe_allow_html=True,
    )

    # 4 Synchronized Scenario KPI Cards
    port_cagr = _to_float(active.get("Portfolio CAGR"))
    bench_cagr = _to_float(active.get("VN-Index CAGR"))
    val_2030 = _to_float(active.get("Projected 2030 Value"))
    gain_5y = _to_float(active.get("Projected Gain"))
    init_cap = _to_float(active.get("Initial Capital")) or INITIAL_CAPITAL_VND
    cagr_spread = (port_cagr - bench_cagr) if (port_cagr is not None and bench_cagr is not None) else None

    k1, k2, k3, k4 = st.columns(4, gap="medium")
    with k1:
        render_kpi_card(
            label="Portfolio CAGR",
            value=port_cagr,
            fmt="{:+.2%}",
            date_tag=selected_scenario,
            subtitle="Expected compound annual growth rate",
            tooltip=f"Hypothetical annual compound growth rate of the approved portfolio under {selected_scenario}.",
            conditional=True,
        )
    with k2:
        render_kpi_card(
            label="Projected Portfolio Value (2030)",
            value=(val_2030 / 1e9) if val_2030 is not None else None,
            fmt="VND {:.2f}B",
            date_tag="Horizon: 2026–2030",
            subtitle=f"VND {val_2030:,.0f}" if val_2030 is not None else "Projected 2030 value",
            tooltip=f"Hypothetical portfolio wealth in 2030 starting from VND {init_cap / 1e9:.2f}B under {selected_scenario}.",
            conditional=False,
            accent_color=theme["color"],
        )
    with k3:
        render_kpi_card(
            label="Projected Gain",
            value=(gain_5y / 1e9) if gain_5y is not None else None,
            fmt="VND {:+.2f}B",
            date_tag="Projection Horizon",
            subtitle=f"VND {gain_5y:+,.0f}" if gain_5y is not None else "Cumulative hypothetical gain",
            tooltip=f"Hypothetical cumulative capital appreciation above initial VND {init_cap / 1e9:.2f}B.",
            conditional=True,
        )
    with k4:
        render_kpi_card(
            label="VN-Index Comparison",
            value=cagr_spread,
            fmt="{:+.2%} vs. VN-Index",
            date_tag=f"VN-Index CAGR: {bench_cagr:+.2%}" if bench_cagr is not None else "Benchmark CAGR",
            subtitle="Annualized excess growth over VN-Index",
            tooltip="Difference between projected Portfolio CAGR and projected VN-Index CAGR in the selected scenario.",
            conditional=True,
        )

    # Interactive Hypothetical 5-Year Projected Wealth Trajectory Chart (2026–2030) in VND Billion
    years = [2026, 2027, 2028, 2029, 2030]
    t_steps = np.arange(len(years), dtype=float)

    if HAS_PLOTLY and port_cagr is not None:
        fig_s = go.Figure()

        # Subtle background trajectories for non-selected scenarios for visual context
        for other_scen in SCENARIO_ORDER:
            if other_scen == selected_scenario:
                continue
            other_cagr = _to_float(rec_map[other_scen].get("Portfolio CAGR"))
            if other_cagr is not None:
                other_vals_b = (init_cap * ((1.0 + other_cagr) ** t_steps)) / 1e9
                fig_s.add_trace(
                    go.Scatter(
                        x=years,
                        y=other_vals_b,
                        mode="lines",
                        name=f"Portfolio ({other_scen})",
                        line=dict(color=SCENARIO_THEME[other_scen]["color"], width=1.4, dash="dot"),
                        opacity=0.35,
                        hovertemplate=f"<b>{other_scen} Portfolio:</b> VND %{{y:.2f}}B<extra></extra>",
                    )
                )

        # Highlighted Selected Scenario Portfolio Trajectory
        port_vals_b = (init_cap * ((1.0 + port_cagr) ** t_steps)) / 1e9
        fig_s.add_trace(
            go.Scatter(
                x=years,
                y=port_vals_b,
                mode="lines+markers",
                name=f"Approved Portfolio ({selected_scenario})",
                line=dict(color=theme["color"], width=3.5),
                marker=dict(size=8, color=theme["color"], line=dict(width=1.5, color=COLOR_WHITE)),
                hovertemplate=(
                    f"<b>Year:</b> %{{x}}<br>"
                    f"<b>Approved Portfolio ({selected_scenario}):</b> VND %{{y:.2f}}B"
                    "<extra></extra>"
                ),
            )
        )

        # VN-Index Benchmark Trajectory under Selected Scenario
        if bench_cagr is not None:
            bench_vals_b = (init_cap * ((1.0 + bench_cagr) ** t_steps)) / 1e9
            fig_s.add_trace(
                go.Scatter(
                    x=years,
                    y=bench_vals_b,
                    mode="lines+markers",
                    name=f"VN-Index Benchmark ({selected_scenario})",
                    line=dict(color=COLOR_NAVY, width=2.6, dash="dash"),
                    marker=dict(size=7, color=COLOR_NAVY),
                    hovertemplate=(
                        f"<b>VN-Index ({selected_scenario}):</b> VND %{{y:.2f}}B"
                        "<extra></extra>"
                    ),
                )
            )

        fig_s.update_layout(
            title=dict(
                text=f"Hypothetical Projected Wealth Trajectory (2026–2030) — {selected_scenario}",
                font=dict(size=14, color=COLOR_NAVY),
                x=0.0,
            ),
            height=360,
            margin=dict(l=16, r=16, t=44, b=18),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor=COLOR_WHITE,
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            yaxis=dict(
                title="Projected Portfolio Value (VND Billion)",
                tickprefix="VND ",
                ticksuffix="B",
                gridcolor=BORDER_SUBTLE,
            ),
            xaxis=dict(
                title="Projection Year",
                tickmode="array",
                tickvals=years,
                gridcolor=BORDER_SUBTLE,
            ),
            hovermode="x unified",
        )
        st.plotly_chart(fig_s, use_container_width=True)

    st.markdown(
        """
        <div class="s04-notice-hypo">
            All projections are hypothetical estimates based on the selected scenario assumptions and are not guaranteed returns.
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Scenario Comparison Table with exact required columns & selected-row highlighting
    table_df = pd.DataFrame(records)[
        [
            "Scenario",
            "DHG CAGR",
            "BMP CAGR",
            "GMD CAGR",
            "Portfolio CAGR",
            "Projected 2031 Value",
            "Projected Gain",
            "VN-Index CAGR",
        ]
    ]

    styled_scen = style_financial_dataframe(
        table_df,
        signed_cols=[
            "DHG CAGR",
            "BMP CAGR",
            "GMD CAGR",
            "Portfolio CAGR",
            "Projected Gain",
            "VN-Index CAGR",
        ],
        format_map={
            "DHG CAGR": "{:+.2%}",
            "BMP CAGR": "{:+.2%}",
            "GMD CAGR": "{:+.2%}",
            "Portfolio CAGR": "{:+.2%}",
            "Projected 2031 Value": "VND {:,.0f}",
            "Projected Gain": "VND {:+,.0f}",
            "VN-Index CAGR": "{:+.2%}",
        },
        highlight_col="Scenario",
        highlight_value=selected_scenario,
    )
    st.dataframe(styled_scen, use_container_width=True, hide_index=True)


# ==============================================================================
# 10. MAIN ENTRY POINT CALLED BY app.py
# ==============================================================================
def render_page() -> None:
    inject_section04_styles()

    st.markdown(
        """
        <div class="s04-hero">
            <div class="s04-hero-badge">Group 6 Portfolio Advisory &bull; Section 04</div>
            <h1>Portfolio Monitoring, Risk Ratios &amp; Scenario Analysis</h1>
            <p class="s04-hero-meta">
                Monitoring Period: 26 Oct – 04 Dec 2026 &nbsp;|&nbsp;
                Evaluation Period: 26 Oct – 04 Dec 2026 &nbsp;|&nbsp;
                Data as of: 04 Dec 2026
            </p>
            <div class="s04-alloc-pill-row">
                <span class="s04-alloc-pill">Initial Capital: VND 5.00 Billion</span>
                <span class="s04-alloc-pill">DHG: 58.7%</span>
                <span class="s04-alloc-pill">BMP: 23.2%</span>
                <span class="s04-alloc-pill">GMD: 18.1%</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    try:
        context = load_section04_context()
    except Exception as exc:
        st.error(f"Unable to load Section 04 portfolio datasets: {exc}")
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
            "Portfolio monitoring datasets were not returned by the data loader. "
            "Please verify the session dataset initialization."
        )
        st.stop()

    # Clear, investor-friendly reading flow
    render_section_overview(context, df_weekly)
    render_section_benchmark_comparison(context, df_weekly, used_paths)
    render_section_holdings_and_stoploss(context, used_paths)
    render_section_risk_ratios(context)
    render_section_scenarios(context, used_paths)


if __name__ == "__main__":
    render_page()
