"""
Section 04 – Portfolio Monitoring & Risk-Adjusted Performance
Group 6 Portfolio Advisory Dashboard | MBA BUS520
Approach: Summary First – Interactive Details (Monitoring Period: 26/10/2026 – 04/12/2026)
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

# Ensure repository root is on sys.path so `data_loader.py` resolves cleanly
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import data_loader  # noqa: E402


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

BG_SUBTLE = "#F8F9FB"
BORDER_SUBTLE = "#E2E6EE"
TEXT_DARK = "#1E2233"
TEXT_MUTED = "#64748B"

# Semantic Performance Colors (< 0 Red, > 0 Green, = 0 Neutral Gray)
COLOR_POS = "#1B7A56"
BG_POS = "#ECF7F2"
COLOR_NEG = "#C93B3B"
BG_NEG = "#FDF2F2"
COLOR_WARN = "#D97706"
BG_WARN = "#FFF7ED"
COLOR_ZERO = "#64748B"
BG_ZERO = "#F1F5F9"

ZERO_TOL = 1e-12

# Approved Portfolio Mandate (Read-Only Reference Constants)
APPROVED_STOCKS: list[str] = ["DHG", "BMP", "GMD"]
APPROVED_WEIGHTS: dict[str, float] = {"DHG": 0.587, "BMP": 0.232, "GMD": 0.181}
INITIAL_CAPITAL_VND: float = 5_000_000_000.0

RATIO_METADATA: dict[str, dict[str, str]] = {
    "Sharpe Ratio": {
        "short": "Return earned per unit of total portfolio volatility.",
        "tooltip": (
            "Sharpe Ratio = (Annualized Portfolio Return − Risk-Free Rate) / Annualized Portfolio Volatility. "
            "Positive values indicate excess return above the risk-free rate; negative values reflect drawdown over the window."
        ),
    },
    "Jensen's Alpha": {
        "short": "Excess return relative to CAPM market-risk expectation.",
        "tooltip": (
            "Jensen's Alpha = Rp − [Rf + Beta × (Rm − Rf)]. "
            "Measures active outperformance (green) or underperformance (red) after adjusting for market beta."
        ),
    },
    "Information Ratio": {
        "short": "Consistency of active return vs. VN-Index tracking error.",
        "tooltip": (
            "Information Ratio = (Portfolio Return − VN-Index Return) / Tracking Error. "
            "Quantifies benchmark-relative return consistency per unit of active risk."
        ),
    },
    "Treynor Ratio": {
        "short": "Excess return earned per unit of systematic market beta.",
        "tooltip": (
            "Treynor Ratio = (Annualized Portfolio Return − Risk-Free Rate) / Portfolio Beta. "
            "Evaluates return compensation relative to systematic market exposure."
        ),
    },
}


# ==============================================================================
# 2. DATA_LOADER BRIDGE (PRESERVES ORIGINAL DATA FLOW & CALCULATIONS)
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
# 3. GLOBAL STYLES, SANITIZATION & UI HELPERS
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
            padding: 20px 24px;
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
            font-size: 1.52rem;
            font-weight: 700;
            margin: 0 0 6px 0;
            line-height: 1.25;
        }}
        .s04-hero-meta {{
            color: #D8DCE8;
            font-size: 0.84rem;
            margin: 0;
        }}
        .s04-pill-row {{
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
            margin-top: 12px;
        }}
        .s04-pill {{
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
            margin: 1.65rem 0 0.85rem 0;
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

        /* Interactive KPI Cards */
        .s04-kpi-card {{
            position: relative;
            background: {COLOR_WHITE};
            border: 1px solid {BORDER_SUBTLE};
            border-top: 3px solid {COLOR_NAVY};
            border-radius: 10px;
            padding: 14px 16px;
            height: 100%;
            box-shadow: 0 1px 4px rgba(60, 65, 91, 0.06);
            transition: transform 0.15s ease, box-shadow 0.15s ease, border-color 0.15s ease;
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
            margin-bottom: 5px;
        }}
        .s04-kpi-label {{
            color: {COLOR_NAVY};
            font-size: 0.82rem;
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
            font-size: 0.69rem;
            font-weight: 700;
            flex-shrink: 0;
        }}
        .s04-kpi-val {{
            font-size: 1.48rem;
            font-weight: 700;
            line-height: 1.2;
            margin-bottom: 5px;
        }}
        .s04-kpi-date {{
            display: inline-block;
            font-size: 0.72rem;
            font-weight: 600;
            color: {COLOR_NAVY};
            background: {BG_SUBTLE};
            border: 1px solid {BORDER_SUBTLE};
            border-radius: 4px;
            padding: 1px 7px;
            margin-bottom: 5px;
        }}
        .s04-kpi-sub {{
            color: {TEXT_MUTED};
            font-size: 0.79rem;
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
            font-size: 0.76rem;
            line-height: 1.4;
            padding: 9px 11px;
            border-radius: 8px;
            border-left: 3px solid {COLOR_TERRACOTTA};
            box-shadow: 0 8px 20px rgba(30, 34, 51, 0.24);
            z-index: 999;
            pointer-events: none;
            transition: opacity 0.15s ease;
        }}
        .s04-kpi-card:hover .s04-kpi-tooltip {{
            visibility: visible;
            opacity: 1;
        }}

        /* Callout Banner */
        .s04-callout {{
            background: {BG_SUBTLE};
            border: 1px solid {BORDER_SUBTLE};
            border-left: 4px solid {COLOR_NAVY};
            border-radius: 8px;
            padding: 10px 15px;
            color: {TEXT_DARK};
            font-size: 0.86rem;
            line-height: 1.45;
            margin: 8px 0 12px 0;
        }}

        /* Interactive Stock Monitoring Cards & Visual Price Gauge */
        .s04-stock-panel {{
            background: {COLOR_WHITE};
            border: 1px solid {BORDER_SUBTLE};
            border-radius: 12px;
            padding: 16px 18px;
            margin: 8px 0 12px 0;
            box-shadow: 0 2px 6px rgba(60, 65, 91, 0.05);
            transition: border-color 0.15s ease, box-shadow 0.15s ease;
        }}
        .s04-stock-panel:hover {{
            border-color: {COLOR_TERRACOTTA};
            box-shadow: 0 5px 14px rgba(60, 65, 91, 0.09);
        }}
        .s04-stock-panel-active {{
            border: 2px solid {COLOR_TERRACOTTA};
            background: linear-gradient(180deg, {COLOR_LIGHT_PINK_SOFT} 0%, {COLOR_WHITE} 28%);
        }}
        .s04-stock-hdr {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 8px;
            margin-bottom: 12px;
            padding-bottom: 8px;
            border-bottom: 1px solid {BORDER_SUBTLE};
        }}
        .s04-stock-title {{
            font-size: 1.05rem;
            font-weight: 700;
            color: {COLOR_NAVY};
        }}
        .s04-stock-weight-pill {{
            font-size: 0.78rem;
            font-weight: 600;
            color: {COLOR_NAVY};
            background: {BG_SUBTLE};
            border: 1px solid {BORDER_SUBTLE};
            border-radius: 999px;
            padding: 2px 10px;
            margin-left: 8px;
        }}
        .s04-status-badge {{
            font-size: 0.78rem;
            font-weight: 700;
            padding: 3px 11px;
            border-radius: 999px;
        }}
        .s04-metric-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(135px, 1fr));
            gap: 10px 14px;
            margin-bottom: 14px;
        }}
        .s04-metric-box {{
            background: {BG_SUBTLE};
            border: 1px solid {BORDER_SUBTLE};
            border-radius: 8px;
            padding: 8px 11px;
        }}
        .s04-metric-lbl {{
            color: {TEXT_MUTED};
            font-size: 0.74rem;
            font-weight: 600;
            margin-bottom: 2px;
        }}
        .s04-metric-val {{
            color: {TEXT_DARK};
            font-size: 0.96rem;
            font-weight: 700;
        }}

        /* Visual Stop-Loss Price Scale */
        .s04-gauge-wrap {{
            background: {BG_SUBTLE};
            border: 1px solid {BORDER_SUBTLE};
            border-radius: 9px;
            padding: 10px 14px;
        }}
        .s04-gauge-labels {{
            display: flex;
            justify-content: space-between;
            font-size: 0.77rem;
            color: {TEXT_DARK};
            margin-bottom: 6px;
        }}
        .s04-gauge-track {{
            position: relative;
            height: 12px;
            background: #E2E8F0;
            border-radius: 999px;
            overflow: visible;
            margin: 6px 0;
        }}
        .s04-gauge-fill {{
            height: 100%;
            border-radius: 999px;
        }}
        .s04-gauge-marker {{
            position: absolute;
            top: -4px;
            width: 4px;
            height: 20px;
            background: {COLOR_NAVY_DARK};
            border-radius: 2px;
            transform: translateX(-50%);
        }}
        .s04-gauge-foot {{
            display: flex;
            justify-content: space-between;
            font-size: 0.73rem;
            color: {TEXT_MUTED};
            margin-top: 4px;
        }}

        /* Supporting Metrics Strip */
        .s04-support-strip {{
            background: {BG_SUBTLE};
            border: 1px solid {BORDER_SUBTLE};
            border-radius: 10px;
            padding: 11px 15px;
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(165px, 1fr));
            gap: 10px 16px;
        }}
        .s04-support-item {{
            font-size: 0.83rem;
            color: {TEXT_DARK};
        }}
        .s04-support-item span {{
            display: block;
            color: {TEXT_MUTED};
            font-size: 0.74rem;
            font-weight: 500;
            margin-bottom: 2px;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def sanitize_ui_text(text: Any, fallback: str = "") -> str:
    """
    Strip Excel workbook filenames (.xlsx/.xls/.csv) and internal worksheet labels
    from any text displayed in the user-facing dashboard.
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


def _nested_toggle(label: str, key: str) -> bool:
    """Provide a collapsible nested section inside a Streamlit expander without nesting `st.expander`."""
    if hasattr(st, "toggle"):
        return st.toggle(label, value=False, key=key)
    return st.checkbox(label, value=False, key=key)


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
    """Strict conditional formatting: < 0 Red, > 0 Green, == 0 or missing Neutral Gray."""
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
    """Apply consistent conditional formatting and optional stock row highlighting."""
    clean_df = sanitize_dataframe_labels(df)
    clean_df = clean_df.replace({None: np.nan, "None": np.nan, "nan": np.nan})
    styler = clean_df.style

    if (
        highlight_col
        and highlight_value
        and highlight_value not in {"All", "All Holdings"}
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
    """Render an interactive KPI card with conditional color, date tag, and hover tooltip."""
    num = _to_float(value)
    if num is None:
        display_val = "—"
        val_color = COLOR_ZERO
    else:
        clean_num = 0.0 if abs(num) <= ZERO_TOL else num
        display_val = fmt.format(clean_num)
        val_color = get_sign_color(clean_num) if conditional else (accent_color or COLOR_NAVY)

    border_top = accent_color or (
        val_color if conditional and num is not None and abs(num) > ZERO_TOL else COLOR_NAVY
    )
    tip_text = tooltip or subtitle or label
    date_html = f'<div class="s04-kpi-date">{html.escape(date_tag)}</div>' if date_tag else ""
    sub_html = (
        f'<div class="s04-kpi-sub">{html.escape(sanitize_ui_text(subtitle, subtitle))}</div>'
        if subtitle
        else ""
    )

    st.markdown(
        f"""
        <div class="s04-kpi-card" style="border-top-color: {border_top};" title="{html.escape(tip_text)}">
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


def _all_dataframes(context: dict[str, Any], include_sim: bool = False) -> list[tuple[str, pd.DataFrame]]:
    found: list[tuple[str, pd.DataFrame]] = []
    visited: set[int] = set()
    skip_keys = {"xl_cached", "df_pre"} if include_sim else {"xl_cached", "df_pre", "df_sim"}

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
                if str(k) in skip_keys:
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
    include_sim: bool = False,
) -> tuple[str, pd.DataFrame]:
    exclude_paths = exclude_paths or set()

    direct = _pick_key(context, key_candidates)
    if isinstance(direct, pd.DataFrame) and not direct.empty:
        return f"direct:{key_candidates[0]}", direct

    all_dfs = _all_dataframes(context, include_sim=include_sim)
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
        "spread",
        "r_",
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
        if any(k in col_l for k in ("return", "weight", "alloc", "pct", "%", "alpha", "vol", "error", "rate", "r_")):
            is_signed = any(s in col_l for s in ("return", "alpha", "excess", "diff", "gain", "active", "outperform", "r_"))
            fmt_map[col] = "{:+.2%}" if is_signed else "{:.2%}"
        elif any(k in col_l for k in ("pnl", "p&l", "profit", "loss", "gain", "value", "capital", "price", "cash", "dividend")):
            is_signed = any(s in col_l for s in ("pnl", "p&l", "profit", "loss", "gain"))
            fmt_map[col] = "{:+,.0f}" if is_signed else "{:,.2f}"
        elif any(k in col_l for k in ("qty", "quantity", "shares", "units")):
            fmt_map[col] = "{:,.0f}"
        else:
            fmt_map[col] = "{:,.2f}"
    return fmt_map


def _format_date_display(series: pd.Series) -> pd.Series:
    """Format timestamps cleanly as YYYY-MM-DD or preserve existing string dates without 00:00:00 clutter."""
    if pd.api.types.is_datetime64_any_dtype(series):
        return series.dt.strftime("%d/%m/%Y")
    parsed = pd.to_datetime(series, errors="coerce", dayfirst=True)
    if parsed.notna().sum() >= max(1, int(len(series) * 0.7)):
        return parsed.dt.strftime("%d/%m/%Y").fillna(series.astype(str))
    return series.astype(str).str.replace(" 00:00:00", "", regex=False).str.strip()


# ==============================================================================
# 5. SECTION 1 & 2 – PORTFOLIO OVERVIEW & BENCHMARK COMPARISON (BASE = 100)
# ==============================================================================
def _locate_performance_df(context: dict[str, Any], used_paths: set[str]) -> pd.DataFrame:
    """
    Locate the primary portfolio vs. VN-Index time series DataFrame (checking `df_benchmark`,
    `df_sim`, and `df_weekly`) without deleting any underlying columns.
    """
    # Prefer the table containing `Portfolio_100_xl` / `Index_100_xl` or full monitoring series
    candidates: list[tuple[int, str, pd.DataFrame]] = []
    for path, df in _all_dataframes(context, include_sim=True):
        if path in used_paths or df.empty:
            continue
        cols_l = " ".join(str(c).lower() for c in df.columns)
        score = 0
        if "portfolio_100" in cols_l or "index_100" in cols_l:
            score += 5
        if "vnindex" in cols_l or "vn-index" in cols_l or "benchmark" in cols_l:
            score += 3
        if "portfolio" in cols_l:
            score += 2
        if "date" in cols_l or "week" in cols_l:
            score += 2
        if score >= 4:
            candidates.append((score, path, df))

    if candidates:
        candidates.sort(key=lambda item: (item[0], len(item[2])), reverse=True)
        _, best_path, best_df = candidates[0]
        used_paths.add(best_path)
        return best_df

    path_w, df_w = _find_df_by_keys_or_cols(
        context,
        key_candidates=["df_benchmark", "df_weekly", "weekly_df", "df_mon_weekly"],
        col_hints=["Date", "Portfolio", "VNINDEX", "Benchmark"],
        exclude_paths=used_paths,
        min_score=1,
        include_sim=True,
    )
    if not df_w.empty and path_w:
        used_paths.add(path_w)
    return df_w


def _build_clean_performance_series(raw_df: pd.DataFrame) -> pd.DataFrame:
    """
    Construct the clean 4-column performance comparison series:
      - Date
      - Portfolio Index (Base = 100)
      - VN-Index Index (Base = 100)
      - Performance Difference
    Uses exact workbook `Portfolio_100_xl` and `Index_100_xl` columns when available.
    """
    if raw_df is None or raw_df.empty:
        return pd.DataFrame()

    date_col = _pick_col(raw_df, ["Date", "date", "Trading Date", "Week", "Period"])
    if date_col is None:
        return pd.DataFrame()

    work = raw_df.copy()
    work["Date"] = _format_date_display(work[date_col])

    p_100_col = _pick_col(
        work,
        ["Portfolio_100_xl", "Portfolio Base 100", "Portfolio Index", "Portfolio_100", "portfolio_base100"],
    )
    b_100_col = _pick_col(
        work,
        ["Index_100_xl", "VN-Index Base 100", "VN-Index Index", "Benchmark Base 100", "VNINDEX_100", "benchmark_base100"],
    )

    if p_100_col and b_100_col:
        work["Portfolio Index"] = pd.to_numeric(work[p_100_col], errors="coerce")
        work["VN-Index Index"] = pd.to_numeric(work[b_100_col], errors="coerce")
    else:
        p_ret_col = _pick_col(
            work,
            ["Portfolio Cumulative Return", "Total Return", "Cumulative Return", "Portfolio Return"],
        )
        b_ret_col = _pick_col(
            work,
            ["Benchmark Cumulative Return", "VN-Index Cumulative Return", "Benchmark Return"],
        )
        p_daily_col = _pick_col(work, ["r_Portfolio", "port_ret", "Daily Portfolio Return"])
        b_daily_col = _pick_col(work, ["r_VNIndex", "bench_ret", "Daily Benchmark Return"])
        p_val_col = _pick_col(work, ["Adjusted Value", "Portfolio Value", "portfolio_value", "NAV"])
        b_val_col = _pick_col(work, ["VNINDEX", "VN-Index", "Benchmark Value", "vnindex_close"])

        if p_ret_col:
            s_pr = pd.to_numeric(work[p_ret_col], errors="coerce")
            base_pr = s_pr.dropna().iloc[0] if not s_pr.dropna().empty else 0.0
            work["Portfolio Index"] = 100.0 * (1.0 + s_pr) / (1.0 + base_pr)
        elif p_daily_col:
            s_pd = pd.to_numeric(work[p_daily_col], errors="coerce").fillna(0.0)
            work["Portfolio Index"] = 100.0 * (1.0 + s_pd).cumprod()
        elif p_val_col:
            s_pv = pd.to_numeric(work[p_val_col], errors="coerce")
            base_pv = s_pv.dropna().iloc[0] if not s_pv.dropna().empty else np.nan
            work["Portfolio Index"] = 100.0 * (s_pv / base_pv)
        else:
            return pd.DataFrame()

        if b_ret_col:
            s_br = pd.to_numeric(work[b_ret_col], errors="coerce")
            base_br = s_br.dropna().iloc[0] if not s_br.dropna().empty else 0.0
            work["VN-Index Index"] = 100.0 * (1.0 + s_br) / (1.0 + base_br)
        elif b_daily_col:
            s_bd = pd.to_numeric(work[b_daily_col], errors="coerce").fillna(0.0)
            work["VN-Index Index"] = 100.0 * (1.0 + s_bd).cumprod()
        elif b_val_col:
            s_bv = pd.to_numeric(work[b_val_col], errors="coerce")
            base_bv = s_bv.dropna().iloc[0] if not s_bv.dropna().empty else np.nan
            work["VN-Index Index"] = 100.0 * (s_bv / base_bv)
        else:
            return pd.DataFrame()

    clean_series = work.dropna(subset=["Portfolio Index", "VN-Index Index"]).copy()
    clean_series["Performance Difference"] = clean_series["Portfolio Index"] - clean_series["VN-Index Index"]
    return clean_series


def render_overview_and_benchmark(context: dict[str, Any], raw_perf_df: pd.DataFrame) -> None:
    """
    Render:
      1. Portfolio Overview (4 compact KPI cards with conditional colors & tooltips)
      2. Portfolio Performance & Benchmark Comparison (Interactive Base = 100 chart + collapsed detail expanders)
    """
    render_section_header(
        "1. Portfolio Overview",
        "Actual Monitoring Period: 26/10/2026 – 04/12/2026 | Data as of: 04/12/2026",
    )

    kpis = _pick_key(context, ["kpis", "summary_kpis", "portfolio_kpis", "overview", "summary"], {}) or {}
    if not isinstance(kpis, dict):
        kpis = {}
    kpi_space: dict[str, Any] = {**context, **kpis}

    initial_val = _to_float(
        _pick_key(kpi_space, ["initial_value", "Initial Value", "starting_capital", "Initial Capital"])
    ) or INITIAL_CAPITAL_VND

    latest_val = _to_float(
        _pick_key(
            kpi_space,
            ["adjusted_value", "Adjusted Portfolio Value", "latest_value", "current_value", "ending_value", "Portfolio Value"],
        )
    )
    total_pnl = _to_float(
        _pick_key(kpi_space, ["total_pnl", "Net P/L", "Portfolio Profit/Loss", "Profit/Loss", "Total P/L", "net_loss"])
    )
    cum_return = _to_float(
        _pick_key(
            kpi_space,
            ["total_return", "Total Return", "cumulative_return", "Portfolio Cumulative Return", "Cumulative Return"],
        )
    )
    bench_return = _to_float(
        _pick_key(
            kpi_space,
            ["benchmark_return", "Benchmark Return", "Benchmark Cumulative Return", "vnindex_return"],
        )
    )

    clean_perf = _build_clean_performance_series(raw_perf_df)

    # Derive headline returns from clean_perf if not explicitly present in KPI dict
    if not clean_perf.empty:
        if cum_return is None:
            cum_return = (float(clean_perf["Portfolio Index"].iloc[-1]) / float(clean_perf["Portfolio Index"].iloc[0])) - 1.0
        if bench_return is None:
            bench_return = (float(clean_perf["VN-Index Index"].iloc[-1]) / float(clean_perf["VN-Index Index"].iloc[0])) - 1.0
        if latest_val is None and cum_return is not None:
            latest_val = initial_val * (1.0 + cum_return)
        if total_pnl is None and latest_val is not None:
            total_pnl = latest_val - initial_val

    c1, c2, c3, c4 = st.columns(4, gap="medium")
    with c1:
        render_kpi_card(
            label="Latest Portfolio Value",
            value=latest_val,
            fmt="VND {:,.0f}",
            date_tag="As of 04/12/2026",
            subtitle=f"Initial Capital: VND {initial_val:,.0f}",
            tooltip=(
                "Latest Portfolio Value as of 04/12/2026, reflecting market value of DHG, BMP, and GMD "
                "positions plus remaining cash and eligible cash dividends."
            ),
            conditional=False,
            accent_color=COLOR_NAVY,
        )
    with c2:
        render_kpi_card(
            label="Total Profit / Loss (VND)",
            value=total_pnl,
            fmt="VND {:+,.0f}",
            date_tag="26/10/2026 – 04/12/2026",
            subtitle="Net monetary gain / loss vs. initial capital",
            tooltip="Total Profit / Loss (VND) = Latest Portfolio Value − Initial Investment Capital (VND 5.00B).",
            conditional=True,
        )
    with c3:
        render_kpi_card(
            label="Portfolio Cumulative Return (%)",
            value=cum_return,
            fmt="{:+.2%}",
            date_tag="26/10/2026 – 04/12/2026",
            subtitle="Approved portfolio total cumulative return",
            tooltip="Cumulative percentage return of the approved DHG/BMP/GMD portfolio across 26/10/2026 – 04/12/2026.",
            conditional=True,
        )
    with c4:
        render_kpi_card(
            label="VN-Index Benchmark Return (%)",
            value=bench_return,
            fmt="{:+.2%}",
            date_tag="26/10/2026 – 04/12/2026",
            subtitle="Market benchmark return over same period",
            tooltip="Cumulative percentage return of the VN-Index benchmark across 26/10/2026 – 04/12/2026.",
            conditional=True,
        )

    # --------------------------------------------------------------------------
    # Section 2: Portfolio Performance & Benchmark Comparison
    # --------------------------------------------------------------------------
    render_section_header(
        "2. Portfolio Performance & Benchmark Comparison",
        "Normalized Base = 100 Trajectory | Monitoring Period: 26/10/2026 – 04/12/2026",
    )

    if not clean_perf.empty:
        ctrl_col1, ctrl_col2 = st.columns([1.15, 1.35], gap="large")
        with ctrl_col1:
            series_focus = st.radio(
                "Highlight Series",
                options=["Compare Both Series", "Approved Portfolio", "VN-Index Benchmark"],
                index=0,
                horizontal=True,
                key="s04_series_focus_selector",
            )
        with ctrl_col2:
            obs_dates = clean_perf["Date"].tolist()
            if len(obs_dates) >= 2:
                d_start, d_end = st.select_slider(
                    "Observation Date Window (26/10/2026 – 04/12/2026)",
                    options=obs_dates,
                    value=(obs_dates[0], obs_dates[-1]),
                    key="s04_chart_obs_window",
                )
                i0, i1 = obs_dates.index(d_start), obs_dates.index(d_end)
                if i0 > i1:
                    i0, i1 = i1, i0
                df_chart = clean_perf.iloc[i0 : i1 + 1].copy()
            else:
                df_chart = clean_perf.copy()

        # Re-anchor visual Base = 100 to the selected window start while keeping exact underlying ratio
        p_base = float(df_chart["Portfolio Index"].iloc[0])
        b_base = float(df_chart["VN-Index Index"].iloc[0])
        df_chart["Chart_Port"] = 100.0 * (df_chart["Portfolio Index"] / p_base)
        df_chart["Chart_Bench"] = 100.0 * (df_chart["VN-Index Index"] / b_base)
        df_chart["Chart_Diff"] = df_chart["Chart_Port"] - df_chart["Chart_Bench"]

        end_diff = float(df_chart["Chart_Diff"].iloc[-1])
        win_port_ret = (float(df_chart["Chart_Port"].iloc[-1]) / 100.0) - 1.0
        win_bench_ret = (float(df_chart["Chart_Bench"].iloc[-1]) / 100.0) - 1.0
        rel_word = (
            "Outperformed VN-Index"
            if end_diff > ZERO_TOL
            else ("Underperformed VN-Index" if end_diff < -ZERO_TOL else "Matched VN-Index")
        )
        diff_color = get_sign_color(end_diff)

        st.markdown(
            f"""
            <div class="s04-callout" style="border-left-color: {diff_color};">
                <strong>Relative Benchmark Performance ({html.escape(df_chart['Date'].iloc[0])} → {html.escape(df_chart['Date'].iloc[-1])}):</strong>
                Approved Portfolio <strong style="color: {diff_color};">{rel_word} by {end_diff:+.2f} pts ({(win_port_ret - win_bench_ret):+.2%})</strong>
                &nbsp;|&nbsp; Portfolio: <strong style="color: {get_sign_color(win_port_ret)};">{win_port_ret:+.2%}</strong>
                &nbsp;vs.&nbsp; VN-Index: <strong style="color: {get_sign_color(win_bench_ret)};">{win_bench_ret:+.2%}</strong>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if HAS_PLOTLY:
            port_opacity = 0.28 if series_focus == "VN-Index Benchmark" else 1.0
            bench_opacity = 0.28 if series_focus == "Approved Portfolio" else 1.0
            port_width = 4.0 if series_focus == "Approved Portfolio" else 3.0
            bench_width = 4.0 if series_focus == "VN-Index Benchmark" else 2.5

            fig = go.Figure()
            fig.add_trace(
                go.Scatter(
                    x=df_chart["Date"],
                    y=df_chart["Chart_Port"],
                    mode="lines+markers",
                    name="Approved Portfolio (Base = 100)",
                    opacity=port_opacity,
                    line=dict(color=COLOR_TERRACOTTA, width=port_width),
                    marker=dict(size=7, color=COLOR_TERRACOTTA, line=dict(width=1.4, color=COLOR_WHITE)),
                    customdata=np.stack([df_chart["Chart_Bench"], df_chart["Chart_Diff"]], axis=-1),
                    hovertemplate=(
                        "<b>Date:</b> %{x}<br>"
                        "<b>Approved Portfolio (Base = 100):</b> %{y:.2f}<br>"
                        "<b>VN-Index Benchmark (Base = 100):</b> %{customdata[0]:.2f}<br>"
                        "<b>Performance Difference:</b> %{customdata[1]:+.2f} pts"
                        "<extra></extra>"
                    ),
                )
            )
            fig.add_trace(
                go.Scatter(
                    x=df_chart["Date"],
                    y=df_chart["Chart_Bench"],
                    mode="lines+markers",
                    name="VN-Index Benchmark (Base = 100)",
                    opacity=bench_opacity,
                    line=dict(color=COLOR_NAVY, width=bench_width, dash="dash"),
                    marker=dict(size=6, color=COLOR_NAVY),
                    hovertemplate="<b>VN-Index Benchmark (Base = 100):</b> %{y:.2f}<extra></extra>",
                )
            )
            fig.add_hline(y=100.0, line_width=1, line_dash="dot", line_color=TEXT_MUTED, opacity=0.7)
            fig.update_layout(
                title=dict(
                    text="Approved Portfolio vs. VN-Index Benchmark (Normalized Base = 100 | 26/10/2026 – 04/12/2026)",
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
                    title="Monitoring Date",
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

        # Collapsed Expander: "View Detailed Performance Data"
        with st.expander("View Detailed Performance Data", expanded=False):
            st.caption("Simplified Normalized Performance Comparison (Monitoring Period: 26/10/2026 – 04/12/2026)")
            summary_perf_df = clean_perf[
                ["Date", "Portfolio Index", "VN-Index Index", "Performance Difference"]
            ].copy()
            st.dataframe(
                style_financial_dataframe(
                    summary_perf_df,
                    signed_cols=["Performance Difference"],
                    format_map={
                        "Portfolio Index": "{:,.2f}",
                        "VN-Index Index": "{:,.2f}",
                        "Performance Difference": "{:+,.2f}",
                    },
                ),
                use_container_width=True,
                hide_index=True,
            )

            # Nested expandable control for raw academic verification columns (Index_100_xl, r_VNIndex, r_DHG, etc.)
            if not raw_perf_df.empty and _nested_toggle(
                "View Technical Calculation Data", key="s04_toggle_tech_perf_data"
            ):
                st.caption(
                    "Full daily return and normalized index series for academic verification (26/10/2026 – 04/12/2026)."
                )
                tech_signed = _detect_signed_columns(raw_perf_df)
                tech_fmt = _infer_format_map(raw_perf_df)
                st.dataframe(
                    style_financial_dataframe(raw_perf_df, signed_cols=tech_signed, format_map=tech_fmt),
                    use_container_width=True,
                    hide_index=True,
                )


# ==============================================================================
# 6. SECTION 3 – INTERACTIVE HOLDINGS & STOP-LOSS MONITORING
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


def _status_colors(status_label: str) -> tuple[str, str]:
    if status_label == "Triggered":
        return COLOR_NEG, BG_NEG
    if status_label == "Approaching Stop-Loss":
        return COLOR_WARN, BG_WARN
    return COLOR_POS, BG_POS


def _style_sl_status_cell(val: str) -> str:
    fg, bg = _status_colors(str(val))
    return f"color: {fg}; background-color: {bg}; font-weight: 700;"


def _build_stock_snapshots(
    df_sl: pd.DataFrame,
    df_holdings: pd.DataFrame,
) -> tuple[dict[str, dict[str, Any]], pd.DataFrame]:
    """
    Build:
      1. Latest snapshot per stock (`DHG`, `BMP`, `GMD` as of 04/12/2026)
      2. Clean daily stop-loss history DataFrame across `26/10/2026 – 04/12/2026`
    """
    snapshots: dict[str, dict[str, Any]] = {}
    daily_clean_rows: list[dict[str, Any]] = []

    if df_sl is not None and not df_sl.empty:
        date_col = _pick_col(df_sl, ["Date", "date", "Trading Date", "Week", "Period"])
        stock_col = _pick_col(df_sl, ["Stock", "Ticker", "Symbol", "Asset", "stock", "ticker"])
        entry_col = _pick_col(
            df_sl,
            ["Entry Price (Purchase Price)", "Entry Price", "Purchase Price", "Buy Price", "Cost Price", "entry_price"],
        )
        curr_col = _pick_col(df_sl, ["Current Price", "Market Price", "Close Price", "Last Price", "Price", "current_price"])
        sl_col = _pick_col(df_sl, ["Stop-Loss Price", "Stop Loss Price", "SL Price", "Stop-Loss", "stop_loss_price"])
        ret_col = _pick_col(df_sl, ["Current Return", "Cumulative Return", "Price Return", "Return", "current_return"])
        dret_col = _pick_col(df_sl, ["Daily Return", "Day Return", "daily_return", "r_stock"])
        buf_pct_col = _pick_col(df_sl, ["Buffer to SL", "Buffer (%)", "Stop-Loss Buffer", "Buffer", "buffer_pct"])
        buf_vnd_col = _pick_col(df_sl, ["Buffer (VND)", "Price Buffer", "Distance to SL"])
        status_col = _pick_col(df_sl, ["Status", "SL Status", "Alert Status", "Signal", "status"])
        warn_col = _pick_col(df_sl, ["Warning Margin", "Distance to Warning", "Warning Buffer"])

        if stock_col:
            work = df_sl.copy()
            if date_col:
                work["_clean_date"] = _format_date_display(work[date_col])
            else:
                work["_clean_date"] = "04/12/2026"

            for _, r in work.iterrows():
                raw_tkr = str(r.get(stock_col, "")).strip().upper()
                matched_tkr = next((t for t in APPROVED_STOCKS if t in raw_tkr), None)
                if matched_tkr is None:
                    continue

                e_p = _to_float(r.get(entry_col)) if entry_col else None
                c_p = _to_float(r.get(curr_col)) if curr_col else None
                s_p = _to_float(r.get(sl_col)) if sl_col else None
                ret_v = _to_float(r.get(ret_col)) if ret_col else None
                if ret_v is None and e_p and c_p and e_p > ZERO_TOL:
                    ret_v = (c_p - e_p) / e_p

                d_ret = _to_float(r.get(dret_col)) if dret_col else None
                buf_vnd = _to_float(r.get(buf_vnd_col)) if buf_vnd_col else (
                    (c_p - s_p) if (c_p is not None and s_p is not None) else None
                )
                buf_pct = _to_float(r.get(buf_pct_col)) if buf_pct_col else (
                    ((c_p - s_p) / c_p) if (c_p is not None and s_p is not None and c_p > ZERO_TOL) else None
                )

                if status_col and pd.notna(r.get(status_col)):
                    st_lbl = _normalize_sl_status(r.get(status_col))
                elif curr_col and sl_col:
                    st_lbl = _derive_status_from_existing_thresholds(r, curr_col, sl_col, warn_col)
                else:
                    st_lbl = "Safe"

                daily_clean_rows.append(
                    {
                        "Date": r["_clean_date"],
                        "Stock": matched_tkr,
                        "Entry Price": e_p,
                        "Current Price": c_p,
                        "Daily Return": d_ret,
                        "Current Return": ret_v,
                        "Stop-Loss Price": s_p,
                        "Remaining Buffer (%)": buf_pct,
                        "Status": st_lbl,
                    }
                )

                # Overwrite sequentially so `snapshots[matched_tkr]` holds the latest observation (04/12/2026)
                snapshots[matched_tkr] = {
                    "Stock": matched_tkr,
                    "Portfolio Weight": APPROVED_WEIGHTS[matched_tkr],
                    "Entry Price": e_p,
                    "Latest Price": c_p,
                    "Current Return": ret_v,
                    "Stop-Loss Price": s_p,
                    "Remaining Buffer (VND)": buf_vnd,
                    "Remaining Buffer (%)": buf_pct,
                    "Status": st_lbl,
                    "As of Date": r["_clean_date"],
                }

    # Supplement any missing price/return fields from `df_holdings` if available
    if df_holdings is not None and not df_holdings.empty:
        h_stock = _pick_col(df_holdings, ["Stock", "Ticker", "Component", "Symbol"])
        h_init = _pick_col(df_holdings, ["Initial Value", "Invested Capital", "Cost Basis"])
        h_end = _pick_col(df_holdings, ["Ending Value", "Current Value", "Market Value", "Position Value"])
        h_ret = _pick_col(df_holdings, ["Price Return", "Total Return", "Return"])
        h_qty = _pick_col(df_holdings, ["Quantity", "Shares", "Units", "Volume"])

        if h_stock:
            for _, r in df_holdings.iterrows():
                raw_t = str(r.get(h_stock, "")).strip().upper()
                tkr = next((t for t in APPROVED_STOCKS if t in raw_t), None)
                if tkr is None:
                    continue
                snap = snapshots.setdefault(
                    tkr,
                    {
                        "Stock": tkr,
                        "Portfolio Weight": APPROVED_WEIGHTS[tkr],
                        "Entry Price": None,
                        "Latest Price": None,
                        "Current Return": None,
                        "Stop-Loss Price": None,
                        "Remaining Buffer (VND)": None,
                        "Remaining Buffer (%)": None,
                        "Status": "Safe",
                        "As of Date": "04/12/2026",
                    },
                )
                init_v = _to_float(r.get(h_init)) if h_init else None
                end_v = _to_float(r.get(h_end)) if h_end else None
                qty_v = _to_float(r.get(h_qty)) if h_qty else None
                if snap["Entry Price"] is None and init_v and qty_v and qty_v > 0:
                    snap["Entry Price"] = init_v / qty_v
                if snap["Latest Price"] is None and end_v and qty_v and qty_v > 0:
                    snap["Latest Price"] = end_v / qty_v
                if snap["Current Return"] is None and h_ret:
                    snap["Current Return"] = _to_float(r.get(h_ret))

    daily_history_df = pd.DataFrame(daily_clean_rows)
    if not daily_history_df.empty and daily_history_df["Daily Return"].isna().all():
        daily_history_df = daily_history_df.drop(columns=["Daily Return"])

    return snapshots, daily_history_df


def _render_stock_monitor_card(snap: dict[str, Any], highlighted: bool = False) -> None:
    """Render an interactive stock position & visual stop-loss gauge card with the 7 core metrics."""
    tkr = snap["Stock"]
    w_pct = _to_float(snap.get("Portfolio Weight")) or APPROVED_WEIGHTS.get(tkr, 0.0)
    e_p = _to_float(snap.get("Entry Price"))
    c_p = _to_float(snap.get("Latest Price"))
    ret_v = _to_float(snap.get("Current Return"))
    s_p = _to_float(snap.get("Stop-Loss Price"))
    buf_vnd = _to_float(snap.get("Remaining Buffer (VND)"))
    buf_pct = _to_float(snap.get("Remaining Buffer (%)"))
    status_lbl = str(snap.get("Status") or "Safe")

    st_fg, st_bg = _status_colors(status_lbl)
    ret_color = get_sign_color(ret_v)
    buf_color = get_sign_color(buf_pct if buf_pct is not None else buf_vnd)

    entry_str = f"{e_p:,.2f}" if e_p is not None else "—"
    curr_str = f"{c_p:,.2f}" if c_p is not None else "—"
    sl_str = f"{s_p:,.2f}" if s_p is not None else "—"
    ret_str = f"{ret_v:+.2%}" if ret_v is not None else "—"

    if buf_pct is not None and buf_vnd is not None:
        buf_str = f"{buf_pct:+.2%} ({buf_vnd:+,.2f})"
    elif buf_pct is not None:
        buf_str = f"{buf_pct:+.2%}"
    elif buf_vnd is not None:
        buf_str = f"{buf_vnd:+,.2f}"
    else:
        buf_str = "—"

    # Compute visual horizontal scale positions between Stop-Loss Price (0%) and upper bound
    if e_p is not None and c_p is not None and s_p is not None and e_p > s_p:
        upper_bound = max(e_p * 1.03, c_p * 1.02)
        span = max(upper_bound - s_p, 1.0)
        fill_pct = float(np.clip(((c_p - s_p) / span) * 100.0, 4.0, 100.0))
        entry_marker_pct = float(np.clip(((e_p - s_p) / span) * 100.0, 6.0, 96.0))
    else:
        fill_pct = 65.0 if status_lbl == "Safe" else (25.0 if status_lbl == "Approaching Stop-Loss" else 4.0)
        entry_marker_pct = 75.0

    panel_cls = "s04-stock-panel s04-stock-panel-active" if highlighted else "s04-stock-panel"
    gauge_tip = (
        f"{tkr} Stop-Loss Scale | Stop-Loss: {sl_str} | Current: {curr_str} | "
        f"Entry: {entry_str} | Buffer: {buf_str}"
    )

    st.markdown(
        f"""
        <div class="{panel_cls}">
            <div class="s04-stock-hdr">
                <div>
                    <span class="s04-stock-title">{html.escape(tkr)}</span>
                    <span class="s04-stock-weight-pill">Approved Weight: {w_pct:.1%}</span>
                </div>
                <span class="s04-status-badge" style="color: {st_fg}; background: {st_bg};">{html.escape(status_lbl)}</span>
            </div>
            <div class="s04-metric-grid">
                <div class="s04-metric-box">
                    <div class="s04-metric-lbl">Portfolio Weight</div>
                    <div class="s04-metric-val">{w_pct:.1%}</div>
                </div>
                <div class="s04-metric-box">
                    <div class="s04-metric-lbl">Entry Price</div>
                    <div class="s04-metric-val">{entry_str}</div>
                </div>
                <div class="s04-metric-box">
                    <div class="s04-metric-lbl">Latest Price (04/12/2026)</div>
                    <div class="s04-metric-val">{curr_str}</div>
                </div>
                <div class="s04-metric-box">
                    <div class="s04-metric-lbl">Current Return (%)</div>
                    <div class="s04-metric-val" style="color: {ret_color};">{ret_str}</div>
                </div>
                <div class="s04-metric-box">
                    <div class="s04-metric-lbl">Stop-Loss Price</div>
                    <div class="s04-metric-val">{sl_str}</div>
                </div>
                <div class="s04-metric-box">
                    <div class="s04-metric-lbl">Remaining Buffer to SL</div>
                    <div class="s04-metric-val" style="color: {buf_color};">{buf_str}</div>
                </div>
            </div>
            <div class="s04-gauge-wrap" title="{html.escape(gauge_tip)}">
                <div class="s04-gauge-labels">
                    <span>Stop-Loss: <strong>{sl_str}</strong></span>
                    <span>Current Price: <strong style="color: {st_fg};">{curr_str}</strong></span>
                    <span>Entry Price: <strong>{entry_str}</strong></span>
                </div>
                <div class="s04-gauge-track">
                    <div class="s04-gauge-fill" style="width: {fill_pct:.1f}%; background: {st_fg};"></div>
                    <div class="s04-gauge-marker" style="left: {entry_marker_pct:.1f}%;" title="Entry Price: {entry_str}"></div>
                </div>
                <div class="s04-gauge-foot">
                    <span>Stop-Loss Threshold</span>
                    <span>Vertical bar marks Entry Price</span>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _build_concise_attribution_df(
    df_holdings: pd.DataFrame, snapshots: dict[str, dict[str, Any]]
) -> pd.DataFrame:
    """
    Build the concise 6-column Portfolio Attribution Summary Table:
      Stock | Approved Weight | Invested Capital | Latest Price | Current Position Value | Actual Weight
    Uses actual existing values from `df_holdings` and `snapshots`.
    """
    rows: list[dict[str, Any]] = []
    if df_holdings is not None and not df_holdings.empty:
        s_col = _pick_col(df_holdings, ["Stock", "Ticker", "Component", "Symbol"])
        w_col = _pick_col(df_holdings, ["Approved Weight", "Target Weight", "Weight"])
        inv_col = _pick_col(df_holdings, ["Initial Value", "Invested Capital", "Cost Basis", "Purchase Value"])
        cur_val_col = _pick_col(df_holdings, ["Ending Value", "Current Value", "Market Value", "Position Value"])
        act_w_col = _pick_col(df_holdings, ["Actual Weight", "Current Weight", "Ending Weight"])
        px_col = _pick_col(df_holdings, ["Latest Price", "Current Price", "Ending Price", "Close Price"])

        if s_col:
            for _, r in df_holdings.iterrows():
                raw_t = str(r.get(s_col, "")).strip().upper()
                tkr = next((t for t in APPROVED_STOCKS if t in raw_t), None)
                if tkr is None:
                    continue

                snap = snapshots.get(tkr, {})
                app_w = _to_float(r.get(w_col)) if w_col else APPROVED_WEIGHTS[tkr]
                if app_w is None:
                    app_w = APPROVED_WEIGHTS[tkr]

                inv_cap = _to_float(r.get(inv_col)) if inv_col else None
                cur_val = _to_float(r.get(cur_val_col)) if cur_val_col else None
                latest_px = _to_float(r.get(px_col)) if px_col else _to_float(snap.get("Latest Price"))
                act_w = _to_float(r.get(act_w_col)) if act_w_col else None

                rows.append(
                    {
                        "Stock": tkr,
                        "Approved Weight": app_w,
                        "Invested Capital": inv_cap,
                        "Latest Price": latest_px,
                        "Current Position Value": cur_val,
                        "Actual Weight": act_w,
                    }
                )

    # Fallback assembly from snapshots if `df_holdings` did not expose stock rows
    if not rows and snapshots:
        for tkr in APPROVED_STOCKS:
            if tkr not in snapshots:
                continue
            snap = snapshots[tkr]
            app_w = APPROVED_WEIGHTS[tkr]
            inv_cap = INITIAL_CAPITAL_VND * app_w
            ret_v = _to_float(snap.get("Current Return"))
            cur_val = inv_cap * (1.0 + ret_v) if ret_v is not None else None
            rows.append(
                {
                    "Stock": tkr,
                    "Approved Weight": app_w,
                    "Invested Capital": inv_cap,
                    "Latest Price": _to_float(snap.get("Latest Price")),
                    "Current Position Value": cur_val,
                    "Actual Weight": None,
                }
            )

    summary_df = pd.DataFrame(rows)
    if not summary_df.empty and summary_df["Actual Weight"].isna().all():
        tot_cur = pd.to_numeric(summary_df["Current Position Value"], errors="coerce").sum()
        if tot_cur and tot_cur > ZERO_TOL:
            summary_df["Actual Weight"] = (
                pd.to_numeric(summary_df["Current Position Value"], errors="coerce") / tot_cur
            )

    return summary_df


def render_section_holdings_and_stoploss(context: dict[str, Any], used_paths: set[str]) -> None:
    render_section_header(
        "3. Approved Portfolio Holdings & Stop-Loss Monitoring",
        "Approved Allocation: DHG 58.7% | BMP 23.2% | GMD 18.1% | Latest Status as of: 04/12/2026",
    )

    path_h, df_holdings = _find_df_by_keys_or_cols(
        context,
        key_candidates=["df_holdings", "df_stocks", "stock_performance", "holdings", "df_positions", "stock_returns"],
        col_hints=["Ticker", "Stock", "Initial Value", "Ending Value", "Dividend", "Total Return"],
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

    snapshots, daily_history_df = _build_stock_snapshots(df_sl, df_holdings)

    # --------------------------------------------------------------------------
    # A & B. Interactive Stock Selection Cards & Visual Stop-Loss Gauge
    # --------------------------------------------------------------------------
    if "s04_active_stock" not in st.session_state:
        st.session_state["s04_active_stock"] = "All Holdings"

    sel_options = ["All Holdings", "DHG", "BMP", "GMD"]
    btn_cols = st.columns(4, gap="small")
    for idx, opt in enumerate(sel_options):
        is_active = st.session_state["s04_active_stock"] == opt
        btn_label = (
            "All Holdings (Overview)"
            if opt == "All Holdings"
            else f"{opt}  •  {APPROVED_WEIGHTS[opt]:.1%}"
        )
        with btn_cols[idx]:
            if st.button(
                btn_label,
                key=f"s04_stock_btn_{opt}",
                use_container_width=True,
                type="primary" if is_active else "secondary",
            ):
                st.session_state["s04_active_stock"] = opt
                st.rerun()

    active_stock = st.session_state["s04_active_stock"]

    if snapshots:
        if active_stock == "All Holdings":
            card_cols = st.columns(len(APPROVED_STOCKS), gap="medium")
            for c_col, tkr in zip(card_cols, APPROVED_STOCKS):
                if tkr in snapshots:
                    with c_col:
                        _render_stock_monitor_card(snapshots[tkr], highlighted=False)
        else:
            if active_stock in snapshots:
                _render_stock_monitor_card(snapshots[active_stock], highlighted=True)

    # Investor-friendly explanation below main Stop-Loss indicator
    st.markdown(
        """
        <div class="s04-callout">
            Stop-loss is a predefined price level used to limit potential investment losses.
            If a stock reaches or falls below this level, the investor should review the position
            and consider the appropriate action.
        </div>
        """,
        unsafe_allow_html=True,
    )

    # --------------------------------------------------------------------------
    # C. Daily Stop-Loss History (Collapsed by Default)
    # --------------------------------------------------------------------------
    with st.expander("View Daily Stop-Loss Monitoring History", expanded=False):
        st.caption("Daily Stop-Loss Monitoring Log (Actual Monitoring Period: 26/10/2026 – 04/12/2026)")
        default_hist_idx = (
            APPROVED_STOCKS.index(active_stock) if active_stock in APPROVED_STOCKS else 0
        )
        hist_stock = st.radio(
            "Select Stock for Daily Stop-Loss History",
            options=APPROVED_STOCKS,
            index=default_hist_idx,
            horizontal=True,
            key="s04_daily_sl_stock_filter",
        )

        if not daily_history_df.empty:
            stock_hist_df = daily_history_df[daily_history_df["Stock"] == hist_stock].copy()
            signed_hist = [
                c for c in ("Daily Return", "Current Return", "Remaining Buffer (%)") if c in stock_hist_df.columns
            ]
            st.dataframe(
                style_financial_dataframe(
                    stock_hist_df,
                    signed_cols=signed_hist,
                    format_map={
                        "Entry Price": "{:,.2f}",
                        "Current Price": "{:,.2f}",
                        "Daily Return": "{:+.2%}",
                        "Current Return": "{:+.2%}",
                        "Stop-Loss Price": "{:,.2f}",
                        "Remaining Buffer (%)": "{:+.2%}",
                    },
                    extra_col_stylers={"Status": _style_sl_status_cell},
                ),
                use_container_width=True,
                hide_index=True,
            )

        if not df_sl.empty and _nested_toggle(
            "View Raw Daily Stop-Loss & Calibration Fields", key="s04_toggle_raw_sl_fields"
        ):
            st.caption("Complete daily monitoring records and volatility calibration parameters for academic verification.")
            st.dataframe(
                style_financial_dataframe(
                    df_sl,
                    signed_cols=_detect_signed_columns(df_sl),
                    format_map=_infer_format_map(df_sl),
                ),
                use_container_width=True,
                hide_index=True,
            )
            if not df_sl_calib.empty:
                st.markdown("**Stop-Loss Volatility & Risk Budget Calibration**")
                st.dataframe(
                    style_financial_dataframe(
                        df_sl_calib,
                        signed_cols=_detect_signed_columns(df_sl_calib),
                        format_map=_infer_format_map(df_sl_calib),
                    ),
                    use_container_width=True,
                    hide_index=True,
                )

    # --------------------------------------------------------------------------
    # D. Concise Portfolio Attribution Table + Collapsed Execution Details
    # --------------------------------------------------------------------------
    summary_attr_df = _build_concise_attribution_df(df_holdings, snapshots)
    if not summary_attr_df.empty:
        st.markdown("**Portfolio Position Attribution Summary**")
        st.dataframe(
            style_financial_dataframe(
                summary_attr_df,
                signed_cols=[],
                format_map={
                    "Approved Weight": "{:.1%}",
                    "Invested Capital": "VND {:,.0f}",
                    "Latest Price": "{:,.2f}",
                    "Current Position Value": "VND {:,.0f}",
                    "Actual Weight": "{:.2%}",
                },
                highlight_col="Stock",
                highlight_value=active_stock,
            ),
            use_container_width=True,
            hide_index=True,
        )

    with st.expander("View Portfolio Execution Details", expanded=False):
        st.caption(
            "Detailed share quantities, initial purchase prices, dividends receivable, and remaining cash balance."
        )
        kpis = _pick_key(context, ["kpis", "summary_kpis", "portfolio_kpis", "overview", "summary"], {}) or {}
        rem_cash = _to_float(
            _pick_key({**context, **(kpis if isinstance(kpis, dict) else {})}, ["remaining_cash", "Remaining Cash", "cash", "Cash"])
        )
        if rem_cash is not None:
            st.markdown(
                f"""
                <div class="s04-callout" style="border-left-color: {COLOR_SAGE};">
                    <strong>Uninvested / Remaining Cash Balance:</strong> VND {rem_cash:,.0f}
                </div>
                """,
                unsafe_allow_html=True,
            )

        if not df_holdings.empty:
            h_stock_col = _pick_col(df_holdings, ["Stock", "Ticker", "Component", "Symbol"])
            st.dataframe(
                style_financial_dataframe(
                    df_holdings,
                    signed_cols=_detect_signed_columns(df_holdings),
                    format_map=_infer_format_map(df_holdings),
                    highlight_col=h_stock_col,
                    highlight_value=active_stock,
                ),
                use_container_width=True,
                hide_index=True,
            )


# ==============================================================================
# 7. SECTION 4 – RISK-ADJUSTED PERFORMANCE (MONITORING PERIOD: 26/10–04/12/2026)
# ==============================================================================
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


def _compute_monitoring_risk_ratios(context: dict[str, Any]) -> dict[str, Any]:
    """
    Compute the four risk-adjusted ratios strictly for the actual monitoring period
    (26/10/2026 – 04/12/2026, 28 daily observations) using `df_sim` and `compute_performance_ratios()`.
    """
    ratios_raw = context.get("_ratios_raw")
    df_sim: pd.DataFrame | None = None
    metrics_meta: dict[str, Any] = {}

    if isinstance(ratios_raw, dict):
        if isinstance(ratios_raw.get("df_sim"), pd.DataFrame):
            df_sim = ratios_raw["df_sim"]
        if isinstance(ratios_raw.get("metrics"), dict):
            metrics_meta = dict(ratios_raw["metrics"])

    if df_sim is None and isinstance(context.get("df_sim"), pd.DataFrame):
        df_sim = context["df_sim"]
    if not metrics_meta and isinstance(context.get("metrics"), dict):
        metrics_meta = dict(context["metrics"])

    result: dict[str, Any] = {}
    for cand_k in ("ratios_sim", "sim_ratios", "metrics_sim", "sim_metrics"):
        sub = context.get(cand_k) or metrics_meta.get(cand_k)
        if isinstance(sub, dict):
            result.update(sub)

    if df_sim is not None and not df_sim.empty:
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
                    val_to_pass = df_sim
                    df_assigned = True
                elif "metric" in p_low or "meta" in p_low or "param" in p_low or "config" in p_low:
                    val_to_pass = metrics_meta
                elif "weight" in p_low or p_low == "w":
                    val_to_pass = weights
                elif p_low in {"rf", "r_f", "risk_free_rate", "risk_free", "annual_rf"} and rf is not None:
                    val_to_pass = rf
                elif any(tok in p_low for tok in ("trading", "period_per", "periods_per", "ann", "freq")) and ann_factor is not None:
                    val_to_pass = ann_factor
                elif param_name in metrics_meta and metrics_meta[param_name] is not None:
                    val_to_pass = metrics_meta[param_name]

                if val_to_pass is not inspect.Parameter.empty:
                    if param.kind == inspect.Parameter.POSITIONAL_ONLY:
                        pos_args.append(val_to_pass)
                    else:
                        kwargs[param_name] = val_to_pass

            try:
                raw_comp = fn(*pos_args, **kwargs)
                result.update(_normalize_ratio_output(raw_comp))
            except Exception:
                pass

        # Fallback calculation strictly from `df_sim` series if needed
        if _pick_key(result, ["Sharpe Ratio", "sharpe_ratio", "sharpe"]) is None:
            rf_val = rf if rf is not None else 0.0
            ann = ann_factor or 252.0
            p_col = _pick_col(df_sim, ["r_Portfolio", "Portfolio", "Portfolio Return", "port_ret", "rp"])
            b_col = _pick_col(df_sim, ["r_VNIndex", "VNINDEX", "VN-Index", "Benchmark", "bench_ret", "rm"])
            if p_col and b_col:
                valid = pd.DataFrame(
                    {
                        "rp": pd.to_numeric(df_sim[p_col], errors="coerce"),
                        "rb": pd.to_numeric(df_sim[b_col], errors="coerce"),
                    }
                ).dropna()
                if len(valid) >= 2:
                    rp_s, rb_s = valid["rp"], valid["rb"]
                    act_s = rp_s - rb_s
                    mean_p = float(rp_s.mean() * ann)
                    mean_b = float(rb_s.mean() * ann)
                    vol_p = float(rp_s.std(ddof=1) * np.sqrt(ann))
                    vol_b = float(rb_s.std(ddof=1) * np.sqrt(ann))
                    te = float(act_s.std(ddof=1) * np.sqrt(ann))
                    var_b = float(rb_s.var(ddof=1))
                    beta = float(rp_s.cov(rb_s) / var_b) if var_b > ZERO_TOL else np.nan
                    result.update(
                        {
                            "Sharpe Ratio": ((mean_p - rf_val) / vol_p) if vol_p > ZERO_TOL else np.nan,
                            "Jensen's Alpha": (mean_p - (rf_val + beta * (mean_b - rf_val))) if not np.isnan(beta) else np.nan,
                            "Information Ratio": ((mean_p - mean_b) / te) if te > ZERO_TOL else np.nan,
                            "Treynor Ratio": ((mean_p - rf_val) / beta) if (not np.isnan(beta) and abs(beta) > ZERO_TOL) else np.nan,
                            "Portfolio Beta": beta,
                            "Annualized Portfolio Volatility": vol_p,
                            "Benchmark Volatility": vol_b,
                            "Tracking Error": te,
                            "Risk-Free Rate": rf_val,
                            "Observation Count": int(len(valid)),
                        }
                    )

        if _pick_key(result, ["Observation Count", "observation_count", "n_obs", "obs_count"]) is None:
            result["Observation Count"] = int(len(df_sim.dropna(how="all")))

    for k, v in metrics_meta.items():
        if not isinstance(v, (dict, pd.DataFrame)) and k not in result:
            result[k] = v

    return result


def render_section_risk_ratios(context: dict[str, Any]) -> None:
    render_section_header(
        "4. Risk-Adjusted Performance Ratios",
        "Monitoring Period: 26/10/2026 – 04/12/2026 (28 Daily Return Observations) | Data as of: 04/12/2026",
    )

    metrics = _compute_monitoring_risk_ratios(context)

    ratio_configs = [
        ("Sharpe Ratio", ["Sharpe Ratio", "sharpe_ratio", "sharpe"], "{:+.2f}"),
        ("Jensen's Alpha", ["Jensen's Alpha", "Jensens Alpha", "jensen_alpha", "alpha"], "{:+.2%}"),
        ("Information Ratio", ["Information Ratio", "information_ratio", "info_ratio", "ir"], "{:+.2f}"),
        ("Treynor Ratio", ["Treynor Ratio", "treynor_ratio", "treynor"], "{:+.2f}"),
    ]

    cols = st.columns(4, gap="medium")
    for col, (display_name, candidates, fmt) in zip(cols, ratio_configs):
        val = _pick_key(metrics, candidates)
        meta = RATIO_METADATA[display_name]
        with col:
            render_kpi_card(
                label=display_name,
                value=val,
                fmt=fmt,
                date_tag="26/10 – 04/12/2026",
                subtitle=meta["short"],
                tooltip=meta["tooltip"],
                conditional=True,
            )

    # Place technical volatility & beta inputs inside a collapsed expander
    with st.expander("View Risk & Volatility Parameters", expanded=False):
        st.caption("Underlying risk inputs for the 26/10/2026 – 04/12/2026 monitoring window.")
        beta_v = _to_float(_pick_key(metrics, ["Portfolio Beta", "portfolio_beta", "beta"]))
        p_vol = _to_float(_pick_key(metrics, ["Annualized Portfolio Volatility", "Portfolio Volatility", "portfolio_volatility", "vol_p"]))
        b_vol = _to_float(_pick_key(metrics, ["Benchmark Volatility", "Annualized Benchmark Volatility", "benchmark_volatility", "vol_b"]))
        te_v = _to_float(_pick_key(metrics, ["Tracking Error", "Annualized Tracking Error", "tracking_error", "te"]))
        rf_v = _to_float(_pick_key(metrics, ["Risk-Free Rate", "risk_free_rate", "rf"]))
        obs_v = _to_float(_pick_key(metrics, ["Observation Count", "observation_count", "n_obs", "obs_count"]))

        def _f(v: float | None, fmt_s: str) -> str:
            return "—" if v is None else fmt_s.format(v)

        st.markdown(
            f"""
            <div class="s04-support-strip">
                <div class="s04-support-item"><span>Portfolio Beta</span><strong>{_f(beta_v, "{:.2f}")}</strong></div>
                <div class="s04-support-item"><span>Annualized Portfolio Volatility</span><strong>{_f(p_vol, "{:.2%}")}</strong></div>
                <div class="s04-support-item"><span>Benchmark Volatility</span><strong>{_f(b_vol, "{:.2%}")}</strong></div>
                <div class="s04-support-item"><span>Tracking Error</span><strong>{_f(te_v, "{:.2%}")}</strong></div>
                <div class="s04-support-item"><span>Risk-Free Rate</span><strong>{_f(rf_v, "{:.2%}")}</strong></div>
                <div class="s04-support-item"><span>Observation Count</span><strong>{_f(obs_v, "{:.0f}")}</strong></div>
            </div>
            """,
            unsafe_allow_html=True,
        )


# ==============================================================================
# 8. MAIN ENTRY POINT CALLED BY app.py
# ==============================================================================
def render_page() -> None:
    inject_section04_styles()

    st.markdown(
        """
        <div class="s04-hero">
            <div class="s04-hero-badge">Group 6 Portfolio Advisory &bull; Section 04</div>
            <h1>Portfolio Monitoring &amp; Risk-Adjusted Performance</h1>
            <p class="s04-hero-meta">
                Actual Monitoring Period: 26/10/2026 – 04/12/2026 &nbsp;|&nbsp;
                Data as of: 04/12/2026
            </p>
            <div class="s04-pill-row">
                <span class="s04-pill">Initial Capital: VND 5.00 Billion</span>
                <span class="s04-pill">DHG: 58.7%</span>
                <span class="s04-pill">BMP: 23.2%</span>
                <span class="s04-pill">GMD: 18.1%</span>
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
    raw_perf_df = _locate_performance_df(context, used_paths)

    if not context or (raw_perf_df.empty and not _all_dataframes(context, include_sim=True)):
        st.error(
            "Portfolio monitoring datasets were not returned by the data loader. "
            "Please verify that the session dataset has been loaded."
        )
        st.stop()

    render_overview_and_benchmark(context, raw_perf_df)
    render_section_holdings_and_stoploss(context, used_paths)
    render_section_risk_ratios(context)


if __name__ == "__main__":
    render_page()
