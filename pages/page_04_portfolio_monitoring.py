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

# Approved Portfolio Mandate & Monitoring Window Constants
APPROVED_STOCKS: list[str] = ["DHG", "BMP", "GMD"]
APPROVED_WEIGHTS: dict[str, float] = {"DHG": 0.587, "BMP": 0.232, "GMD": 0.181}
INITIAL_CAPITAL_VND: float = 5_000_000_000.0
MONITOR_START_TS = pd.Timestamp("2026-10-26")
MONITOR_END_TS = pd.Timestamp("2026-12-04")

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
def _invoke_loader_fn(fn: Any, named_args: dict[str, Any], ordered_fallbacks: list[Any] | None = None) -> Any:
    """Invoke an existing `data_loader` function matching its exact parameter signature."""
    sig = inspect.signature(fn)
    kwargs: dict[str, Any] = {}
    pos_args: list[Any] = []
    used_fallback_ids: set[int] = set()
    fallbacks = [v for v in (ordered_fallbacks or []) if v is not None]

    for param_name, param in sig.parameters.items():
        if param.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
            continue

        matched_val = inspect.Parameter.empty
        if param_name in named_args and named_args[param_name] is not None:
            matched_val = named_args[param_name]
        else:
            p_low = param_name.lower()
            for k, v in named_args.items():
                if v is not None and (k.lower() in p_low or p_low in k.lower()):
                    matched_val = v
                    break

        if matched_val is inspect.Parameter.empty and param.default is inspect.Parameter.empty:
            for fb in fallbacks:
                if id(fb) not in used_fallback_ids:
                    matched_val = fb
                    used_fallback_ids.add(id(fb))
                    break

        if matched_val is not inspect.Parameter.empty:
            if param.kind == inspect.Parameter.POSITIONAL_ONLY:
                pos_args.append(matched_val)
            else:
                kwargs[param_name] = matched_val

    return fn(*pos_args, **kwargs)


def _absorb_payload(payload: Any, target: dict[str, Any], prefix: str = "item", depth: int = 0) -> None:
    """Safely unpack dicts, tuples, lists, or DataFrames returned by `data_loader` without dropping richer data."""
    if payload is None or depth > 4:
        return
    if isinstance(payload, dict):
        for k, v in payload.items():
            if k in {"xl_cached"} or v is None:
                continue
            if isinstance(v, dict):
                if k not in target or not isinstance(target[k], dict):
                    target[k] = dict(v)
                else:
                    for sub_k, sub_v in v.items():
                        if sub_v is not None and (
                            sub_k not in target[k]
                            or target[k][sub_k] is None
                            or (isinstance(target[k][sub_k], pd.DataFrame) and target[k][sub_k].empty)
                        ):
                            target[k][sub_k] = sub_v
                _absorb_payload(v, target, prefix=str(k), depth=depth + 1)
            elif k not in target or target[k] is None:
                target[k] = v
            elif isinstance(target[k], pd.DataFrame) and target[k].empty and isinstance(v, pd.DataFrame) and not v.empty:
                target[k] = v
    elif isinstance(payload, (tuple, list)):
        for idx, item in enumerate(payload):
            _absorb_payload(item, target, prefix=f"{prefix}_{idx}", depth=depth + 1)
    elif isinstance(payload, pd.DataFrame):
        if not payload.empty:
            target[f"{prefix}_df"] = payload


def load_section04_context() -> dict[str, Any]:
    """
    Load all Section 04 datasets from `data_loader.py` using the existing functions:
      - load_monitoring_and_scenarios()
      - load_44b_ratios_and_periods()
      - load_section04_data()
    """
    context: dict[str, Any] = {}

    for ss_key in ("sec04_data", "section04_data", "mon_bundle", "ratios_bundle"):
        ss_val = st.session_state.get(ss_key)
        if isinstance(ss_val, dict):
            _absorb_payload(ss_val, context, prefix=ss_key)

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
            ordered_fallbacks=[mon_raw],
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
            ordered_fallbacks=[mon_raw, ratios_raw],
        )
        context["_sec04_raw"] = sec04_raw
        _absorb_payload(sec04_raw, context, prefix="sec04")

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
# 4. CONDITIONAL FORMATTING, DATE PARSING & DATA EXTRACTION HELPERS
# ==============================================================================
def _to_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float, np.number)):
        f = float(val)
        return None if (np.isnan(f) or np.isinf(f)) else f
    try:
        s = str(val).strip().replace(",", "").replace("$", "").replace("VND", "").strip()
        is_pct = s.endswith("%")
        s = s.rstrip("%").strip()
        if not s or s.lower() in {"-", "—", "n/a", "nan", "none", "null"}:
            return None
        num = float(s)
        if np.isnan(num) or np.isinf(num):
            return None
        return num / 100.0 if is_pct else num
    except ValueError:
        return None


def _to_pct_decimal(val: Any, pct_point_threshold: float = 1.5) -> float | None:
    """
    Convert a percentage-like value into decimal form (e.g., 58.7% -> 0.587).
    If a numeric value exceeds `pct_point_threshold` in magnitude (e.g. 58.7 instead of 0.587),
    normalize by dividing by 100.
    """
    num = _to_float(val)
    if num is None:
        return None
    if abs(num) > pct_point_threshold:
        return num / 100.0
    return num


def _parse_dates_chronological(series: pd.Series) -> pd.Series:
    """Reliably parse ISO (YYYY-MM-DD), DD/MM/YYYY, and datetime64 series into pd.Timestamp."""
    if pd.api.types.is_datetime64_any_dtype(series):
        return pd.to_datetime(series, errors="coerce")

    s_str = series.astype(str).str.strip().str.replace(" 00:00:00", "", regex=False)
    iso_mask = s_str.str.match(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}$")
    out = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")

    if iso_mask.any():
        out.loc[iso_mask] = pd.to_datetime(s_str.loc[iso_mask], errors="coerce", format="mixed")
    if (~iso_mask).any():
        try:
            out.loc[~iso_mask] = pd.to_datetime(s_str.loc[~iso_mask], errors="coerce", dayfirst=True, format="mixed")
        except TypeError:
            out.loc[~iso_mask] = pd.to_datetime(s_str.loc[~iso_mask], errors="coerce", dayfirst=True)
    return out


def _format_date_display(series: pd.Series) -> pd.Series:
    """Format timestamps cleanly as DD/MM/YYYY without 00:00:00 clutter."""
    parsed = _parse_dates_chronological(series)
    if parsed.notna().sum() >= max(1, int(len(series) * 0.5)):
        return parsed.dt.strftime("%d/%m/%Y").fillna(series.astype(str))
    return series.astype(str).str.replace(" 00:00:00", "", regex=False).str.strip()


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


def _all_dataframes(context: dict[str, Any], include_sim: bool = True) -> list[tuple[str, pd.DataFrame]]:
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


def _find_best_dataframe(
    context: dict[str, Any],
    key_candidates: list[str],
    col_hints: list[str],
    min_col_score: int = 1,
    include_sim: bool = True,
) -> tuple[str, pd.DataFrame]:
    """
    Find the best matching DataFrame by key name or column hints without locking out
    shared DataFrames that serve multiple tables.
    """
    direct = _pick_key(context, key_candidates)
    if isinstance(direct, pd.DataFrame) and not direct.empty:
        return f"direct:{key_candidates[0]}", direct

    all_dfs = _all_dataframes(context, include_sim=include_sim)
    best_score = -1
    best_pair: tuple[str, pd.DataFrame] = ("", pd.DataFrame())

    for path, df in all_dfs:
        path_norm = _norm_token(path)
        cols_norm = " ".join(_norm_token(c) for c in df.columns)
        key_bonus = 4 if any(_norm_token(kc) in path_norm for kc in key_candidates) else 0
        col_score = sum(1 for hint in col_hints if _norm_token(hint) in cols_norm)
        total_score = key_bonus + col_score
        if (key_bonus > 0 or col_score >= min_col_score) and total_score > best_score:
            best_score = total_score
            best_pair = (path, df)

    return best_pair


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
        "buffer",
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
        s_num = pd.to_numeric(df[col], errors="coerce").dropna()
        if s_num.empty:
            continue
        col_l = str(col).lower()
        if any(k in col_l for k in ("return", "weight", "alloc", "pct", "%", "alpha", "vol", "error", "rate", "r_", "buffer")):
            is_signed = any(s in col_l for s in ("return", "alpha", "excess", "diff", "gain", "active", "outperform", "r_", "buffer"))
            if s_num.abs().max() > 1.5:
                fmt_map[col] = "{:+.2f}%" if is_signed else "{:.2f}%"
            else:
                fmt_map[col] = "{:+.2%}" if is_signed else "{:.2%}"
        elif any(k in col_l for k in ("pnl", "p&l", "profit", "loss", "gain", "value", "capital", "price", "cash", "dividend")):
            is_signed = any(s in col_l for s in ("pnl", "p&l", "profit", "loss", "gain"))
            fmt_map[col] = "{:+,.0f}" if is_signed else "{:,.2f}"
        elif any(k in col_l for k in ("qty", "quantity", "shares", "units")):
            fmt_map[col] = "{:,.0f}"
        else:
            fmt_map[col] = "{:,.2f}"
    return fmt_map


# ==============================================================================
# 5. SECTION 1 & 2 – PORTFOLIO OVERVIEW & BENCHMARK COMPARISON (BASE = 100)
# ==============================================================================
def _filter_to_monitoring_window(df: pd.DataFrame, date_col: str) -> pd.DataFrame:
    """
    Slice `df` to the monitoring window (26/10/2026 – 04/12/2026) and sort chronologically ascending,
    preserving any explicit initial/start baseline row.
    """
    work = df.copy()
    raw_str = work[date_col].astype(str).str.strip()
    is_init_label = raw_str.str.lower().str.contains(r"\b(?:init|initial|start|base|week\s*0)\b", regex=True, na=False)

    work["_ts"] = _parse_dates_chronological(work[date_col])
    if is_init_label.any():
        work.loc[is_init_label & work["_ts"].isna(), "_ts"] = MONITOR_START_TS

    valid_ts = work["_ts"].notna()
    if valid_ts.any():
        work = work.loc[valid_ts].sort_values("_ts", ascending=True).reset_index(drop=True)
        in_window = work[(work["_ts"] >= MONITOR_START_TS) & (work["_ts"] <= MONITOR_END_TS)]
        if len(in_window) >= 2:
            work = in_window.reset_index(drop=True)
    return work


def _locate_performance_df(context: dict[str, Any]) -> pd.DataFrame:
    """
    Locate the primary portfolio vs. VN-Index time series DataFrame from the Excel
    monitoring/benchmark sheet (`mon_raw` / `sec04_raw`) first, falling back to `df_sim`
    only if no dedicated monitoring benchmark series exists.
    """
    # Priority 1: Explicit benchmark / weekly monitoring DataFrame from `load_monitoring_and_scenarios()`
    for src in (context.get("_mon_raw"), context.get("_sec04_raw"), context):
        if isinstance(src, dict):
            df_direct = _pick_key(
                src,
                ["df_benchmark", "benchmark_df", "df_weekly", "weekly_df", "df_mon_weekly", "df_monitoring"],
            )
            if isinstance(df_direct, pd.DataFrame) and not df_direct.empty:
                return df_direct

    candidates: list[tuple[int, int, pd.DataFrame]] = []
    for path, df in _all_dataframes(context, include_sim=True):
        if df.empty:
            continue
        cols_l = " ".join(str(c).lower() for c in df.columns)
        path_l = path.lower()
        score = 0

        # Strongly prefer actual monitoring/benchmark tables over theoretical `df_sim`
        if any(k in path_l for k in ("benchmark", "weekly", "mon_raw", "monitoring")):
            score += 8
        if "df_sim" in path_l or "_ratios_raw" in path_l:
            score -= 3

        if any(k in cols_l for k in ("adjusted value", "portfolio value", "portfolio cumulative return")):
            score += 6
        if "portfolio_100" in cols_l or "index_100" in cols_l:
            score += 4
        if "vnindex" in cols_l or "vn-index" in cols_l or "benchmark" in cols_l:
            score += 3
        if "portfolio" in cols_l:
            score += 2
        if "date" in cols_l or "week" in cols_l:
            score += 2

        in_mon_window = 0
        date_c = _pick_col(df, ["Date", "date", "Trading Date", "Week", "Period"])
        if date_c:
            ts = _parse_dates_chronological(df[date_c]).dropna()
            if not ts.empty:
                win_count = int(((ts >= MONITOR_START_TS) & (ts <= MONITOR_END_TS)).sum())
                if win_count >= 2:
                    score += 4
                    in_mon_window = win_count

        if score >= 4:
            candidates.append((score, in_mon_window or len(df), df))

    if candidates:
        candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return candidates[0][2]

    _, df_w = _find_best_dataframe(
        context,
        key_candidates=["df_benchmark", "df_weekly", "weekly_df", "df_mon_weekly", "df_sim"],
        col_hints=["Date", "Portfolio", "VNINDEX", "Benchmark"],
        min_col_score=2,
        include_sim=True,
    )
    return df_w


def _build_clean_performance_series(
    raw_df: pd.DataFrame, initial_capital: float = INITIAL_CAPITAL_VND
) -> pd.DataFrame:
    """
    Construct the clean, chronologically sorted 4-column performance comparison series:
      - Date
      - Portfolio Index (Base = 100)
      - VN-Index Index (Base = 100)
      - Performance Difference
    Preserves true cumulative returns from 26/10/2026 without erasing Week 1 / Day 1 moves.
    """
    if raw_df is None or raw_df.empty:
        return pd.DataFrame()

    date_col = _pick_col(raw_df, ["Date", "date", "Trading Date", "Week", "Period"])
    if date_col is None:
        return pd.DataFrame()

    work = _filter_to_monitoring_window(raw_df, date_col)
    work["Date"] = _format_date_display(work[date_col])

    p_100_col = _pick_col(
        work,
        ["Portfolio Base 100", "Portfolio Index", "Portfolio_100", "Portfolio_100_xl", "portfolio_base100"],
    )
    b_100_col = _pick_col(
        work,
        ["VN-Index Base 100", "VN-Index Index", "Benchmark Base 100", "VNINDEX_100", "Index_100_xl", "benchmark_base100"],
    )
    p_ret_col = _pick_col(
        work,
        ["Portfolio Cumulative Return", "Total Return", "Cumulative Return", "Portfolio Return"],
    )
    b_ret_col = _pick_col(
        work,
        ["Benchmark Cumulative Return", "VN-Index Cumulative Return", "Benchmark Return"],
    )
    p_val_col = _pick_col(work, ["Adjusted Value", "Portfolio Value", "portfolio_value", "NAV"])
    b_val_col = _pick_col(work, ["VNINDEX", "VN-Index", "Benchmark Value", "vnindex_close"])

    has_initial_anchor = True

    if p_100_col and b_100_col:
        work["Portfolio Index"] = pd.to_numeric(work[p_100_col], errors="coerce")
        work["VN-Index Index"] = pd.to_numeric(work[b_100_col], errors="coerce")
    else:
        # Portfolio Index (Base = 100 from 26/10/2026 initial capital)
        if p_val_col and initial_capital > ZERO_TOL:
            s_pv = pd.to_numeric(work[p_val_col], errors="coerce")
            first_pv = s_pv.dropna().iloc[0] if not s_pv.dropna().empty else initial_capital
            # If first row is already ~5B, normalize to first_pv; otherwise anchor to initial_capital (5B)
            anchor_pv = first_pv if abs(first_pv - initial_capital) <= 1.0 else initial_capital
            work["Portfolio Index"] = 100.0 * (s_pv / anchor_pv)
            if abs(first_pv - initial_capital) > 1.0:
                has_initial_anchor = False
        elif p_ret_col:
            s_pr = pd.to_numeric(work[p_ret_col], errors="coerce")
            if s_pr.dropna().abs().max() > 1.5:
                s_pr = s_pr / 100.0
            # `s_pr` is already cumulative return from 26/10/2026: do NOT divide by (1 + base_pr)
            work["Portfolio Index"] = 100.0 * (1.0 + s_pr)
            if not s_pr.dropna().empty and abs(float(s_pr.dropna().iloc[0])) > 1e-6:
                has_initial_anchor = False
        else:
            p_daily_col = _pick_col(work, ["r_Portfolio", "port_ret", "Daily Portfolio Return"])
            if p_daily_col:
                s_pd = pd.to_numeric(work[p_daily_col], errors="coerce").fillna(0.0)
                if s_pd.abs().max() > 0.5:
                    s_pd = s_pd / 100.0
                work["Portfolio Index"] = 100.0 * (1.0 + s_pd).cumprod()
            elif all(_pick_col(work, [f"r_{t}"]) is not None for t in APPROVED_STOCKS):
                rp_weighted = sum(
                    APPROVED_WEIGHTS[t] * pd.to_numeric(work[_pick_col(work, [f"r_{t}"])], errors="coerce").fillna(0.0)
                    for t in APPROVED_STOCKS
                )
                work["Portfolio Index"] = 100.0 * (1.0 + rp_weighted).cumprod()
            else:
                return pd.DataFrame()

        # VN-Index Benchmark Index (Base = 100 from 26/10/2026)
        if b_ret_col:
            s_br = pd.to_numeric(work[b_ret_col], errors="coerce")
            if s_br.dropna().abs().max() > 1.5:
                s_br = s_br / 100.0
            # `s_br` is already cumulative benchmark return from 26/10/2026
            work["VN-Index Index"] = 100.0 * (1.0 + s_br)
        elif b_val_col:
            s_bv = pd.to_numeric(work[b_val_col], errors="coerce")
            base_bv = s_bv.dropna().iloc[0] if not s_bv.dropna().empty else np.nan
            work["VN-Index Index"] = 100.0 * (s_bv / base_bv)
        else:
            b_daily_col = _pick_col(work, ["r_VNIndex", "bench_ret", "Daily Benchmark Return"])
            if b_daily_col:
                s_bd = pd.to_numeric(work[b_daily_col], errors="coerce").fillna(0.0)
                if s_bd.abs().max() > 0.5:
                    s_bd = s_bd / 100.0
                work["VN-Index Index"] = 100.0 * (1.0 + s_bd).cumprod()
            else:
                return pd.DataFrame()

    clean_series = (
        work.dropna(subset=["Portfolio Index", "VN-Index Index"])
        .drop_duplicates(subset=["Date"], keep="last")
        .reset_index(drop=True)
    )

    # Prepend 26/10/2026 Base = 100.00 start point if the table began on Week 1 close
    if not clean_series.empty and not has_initial_anchor and clean_series["Date"].iloc[0] != "26/10/2026":
        start_row = pd.DataFrame(
            [
                {
                    "Date": "26/10/2026",
                    "Portfolio Index": 100.0,
                    "VN-Index Index": 100.0,
                }
            ]
        )
        clean_series = pd.concat([start_row, clean_series], ignore_index=True)

    clean_series["Performance Difference"] = clean_series["Portfolio Index"] - clean_series["VN-Index Index"]
    return clean_series


def _extract_holdings_totals(context: dict[str, Any]) -> dict[str, float | None]:
    """
    Extract exact Portfolio Total, Cash, and Dividends from `df_holdings` so Section 1 KPIs
    match the Excel workbook's holdings/valuation table down to the VND.
    """
    out: dict[str, float | None] = {
        "initial_val": None,
        "latest_val": None,
        "total_pnl": None,
        "cum_return": None,
        "remaining_cash": None,
    }
    _, df_h = _find_best_dataframe(
        context,
        key_candidates=["df_holdings", "df_stocks", "stock_performance", "holdings", "df_positions", "stock_returns"],
        col_hints=["Ticker", "Stock", "Initial Value", "Ending Value", "Dividend", "Total Return"],
        min_col_score=1,
    )
    if df_h is None or df_h.empty:
        return out

    s_col = _pick_col(df_h, ["Stock", "Ticker", "Component", "Symbol", "Asset"])
    init_col = _pick_col(df_h, ["Initial Value", "Invested Capital", "Cost Basis", "Purchase Value"])
    adj_col = _pick_col(df_h, ["Adjusted Value", "Total Value", "Ending Value (incl. Div)", "Adjusted Ending Value"])
    end_col = _pick_col(df_h, ["Ending Value", "Current Value", "Market Value", "Position Value"])
    pnl_col = _pick_col(df_h, ["Net P/L", "Profit/Loss", "Total P/L", "PnL", "Gain/Loss"])
    ret_col = _pick_col(df_h, ["Total Return", "Cumulative Return", "Return"])
    div_col = _pick_col(df_h, ["Dividend", "Cash Dividend", "Dividends"])

    if not s_col:
        return out

    stock_vals = df_h[s_col].astype(str).str.strip().str.upper()

    # 1. Extract remaining cash if explicitly listed
    cash_rows = df_h[stock_vals.str.contains(r"\bCASH\b", regex=True, na=False)]
    if not cash_rows.empty:
        c_col = adj_col or end_col or init_col
        if c_col:
            out["remaining_cash"] = _to_float(cash_rows[c_col].iloc[-1])

    # 2. Check explicit Total / Portfolio summary row
    tot_rows = df_h[stock_vals.str.contains(r"\b(?:TOTAL|PORTFOLIO)\b", regex=True, na=False)]
    if not tot_rows.empty:
        tr = tot_rows.iloc[-1]
        tot_init = _to_float(tr.get(init_col)) if init_col else None
        tot_adj = _to_float(tr.get(adj_col)) if adj_col else None
        tot_end = _to_float(tr.get(end_col)) if end_col else None
        tot_div = (_to_float(tr.get(div_col)) or 0.0) if div_col else 0.0
        tot_pnl = _to_float(tr.get(pnl_col)) if pnl_col else None
        tot_ret = _to_pct_decimal(tr.get(ret_col), pct_point_threshold=1.5) if ret_col else None

        # Choose Adjusted Value if present; otherwise Ending Value + Dividend
        latest_from_tot = tot_adj if tot_adj is not None else (
            (tot_end + tot_div) if tot_end is not None else None
        )

        # If the total row summed only the 3 stocks (omitting uninvested cash), add remaining cash
        if tot_init is not None and 0 < tot_init < INITIAL_CAPITAL_VND - 1.0:
            cash_v = out["remaining_cash"] if out["remaining_cash"] is not None else (INITIAL_CAPITAL_VND - tot_init)
            out["remaining_cash"] = cash_v
            tot_init = tot_init + cash_v
            if latest_from_tot is not None:
                latest_from_tot = latest_from_tot + cash_v

        out["initial_val"] = tot_init
        out["latest_val"] = latest_from_tot
        out["total_pnl"] = tot_pnl
        out["cum_return"] = tot_ret

    # 3. Fallback: aggregate directly across DHG, BMP, GMD + Dividends + Cash
    if out["latest_val"] is None:
        eq_rows = df_h[stock_vals.apply(lambda s: any(t in s for t in APPROVED_STOCKS))]
        if not eq_rows.empty:
            eq_init = pd.to_numeric(eq_rows[init_col], errors="coerce").sum() if init_col else np.nan
            if adj_col:
                eq_end = pd.to_numeric(eq_rows[adj_col], errors="coerce").sum()
                divs = 0.0
            elif end_col:
                eq_end = pd.to_numeric(eq_rows[end_col], errors="coerce").sum()
                divs = pd.to_numeric(eq_rows[div_col], errors="coerce").sum() if div_col else 0.0
            else:
                eq_end = np.nan
                divs = 0.0

            cash_v = out["remaining_cash"]
            if cash_v is None and pd.notna(eq_init) and 0 < eq_init <= INITIAL_CAPITAL_VND:
                cash_v = INITIAL_CAPITAL_VND - float(eq_init)
                out["remaining_cash"] = cash_v
            cash_v = cash_v or 0.0

            if pd.notna(eq_end) and eq_end > 0:
                out["initial_val"] = (float(eq_init) + float(cash_v)) if pd.notna(eq_init) else INITIAL_CAPITAL_VND
                out["latest_val"] = float(eq_end) + float(divs if pd.notna(divs) else 0.0) + float(cash_v)

    return out


def render_overview_and_benchmark(context: dict[str, Any], raw_perf_df: pd.DataFrame) -> None:
    """
    Render:
      1. Portfolio Overview (4 compact KPI cards reconciled directly to the Excel workbook)
      2. Portfolio Performance & Benchmark Comparison (Interactive Base = 100 chart + collapsed detail expanders)
    """
    render_section_header(
        "1. Portfolio Overview",
        "Actual Monitoring Period: 26/10/2026 – 04/12/2026 | Data as of: 04/12/2026",
    )

    # Prioritize `load_monitoring_and_scenarios()` (`_mon_raw`) & `_sec04_raw` so Excel monitoring values come first
    kpi_space: dict[str, Any] = {}
    for src in (context.get("_mon_raw"), context.get("_sec04_raw"), context):
        if isinstance(src, dict):
            for k, v in src.items():
                if not str(k).startswith("_") and not isinstance(v, (pd.DataFrame, list, tuple, dict)):
                    if k not in kpi_space or kpi_space[k] is None:
                        kpi_space[k] = v
            sub_kpi = _pick_key(src, ["kpis", "summary_kpis", "portfolio_kpis", "overview", "summary"])
            if isinstance(sub_kpi, dict):
                for k, v in sub_kpi.items():
                    if v is not None and (k not in kpi_space or kpi_space[k] is None):
                        kpi_space[k] = v

    holdings_totals = _extract_holdings_totals(context)
    _exclude_non_cum = ("ann", "annual", "daily", "pre", "hist", "dhg", "bmp", "gmd", "target", "expected")

    initial_val = (
        _to_float(
            _pick_key(
                kpi_space,
                ["initial_value", "Initial Value", "starting_capital", "Initial Capital", "initial_capital"],
                exclude_tokens=_exclude_non_cum,
            )
        )
        or holdings_totals["initial_val"]
        or INITIAL_CAPITAL_VND
    )

    latest_val = (
        _to_float(
            _pick_key(
                kpi_space,
                [
                    "adjusted_portfolio_value",
                    "adjusted_value",
                    "Adjusted Portfolio Value",
                    "Adjusted Value",
                    "latest_portfolio_value",
                    "latest_value",
                    "current_value",
                    "ending_value",
                    "Portfolio Value",
                ],
                exclude_tokens=_exclude_non_cum,
            )
        )
        or holdings_totals["latest_val"]
    )

    total_pnl = (
        _to_float(
            _pick_key(
                kpi_space,
                [
                    "total_pnl",
                    "portfolio_pnl",
                    "Net P/L",
                    "Portfolio Profit/Loss",
                    "Profit/Loss",
                    "Total P/L",
                    "net_profit_loss",
                    "net_loss",
                ],
                exclude_tokens=_exclude_non_cum,
            )
        )
        or holdings_totals["total_pnl"]
    )

    cum_return = _to_pct_decimal(
        _pick_key(
            kpi_space,
            [
                "portfolio_cumulative_return",
                "Portfolio Cumulative Return",
                "cumulative_return",
                "Cumulative Return",
                "total_return",
                "Total Return",
                "portfolio_return",
            ],
            exclude_tokens=_exclude_non_cum,
        ),
        pct_point_threshold=1.5,
    )
    if cum_return is None:
        cum_return = holdings_totals["cum_return"]

    bench_return = _to_pct_decimal(
        _pick_key(
            kpi_space,
            [
                "benchmark_cumulative_return",
                "Benchmark Cumulative Return",
                "vnindex_cumulative_return",
                "VN-Index Cumulative Return",
                "benchmark_return",
                "Benchmark Return",
                "vnindex_return",
                "VN-Index Return",
            ],
            exclude_tokens=_exclude_non_cum,
        ),
        pct_point_threshold=1.5,
    )

    clean_perf = _build_clean_performance_series(raw_perf_df, initial_capital=initial_val)

    # Reconcile any missing headline metrics from `clean_perf` (actual benchmark table) & `initial_val`
    if not clean_perf.empty:
        if latest_val is None and cum_return is None:
            cum_return = (float(clean_perf["Portfolio Index"].iloc[-1]) / float(clean_perf["Portfolio Index"].iloc[0])) - 1.0
        if bench_return is None:
            bench_return = (float(clean_perf["VN-Index Index"].iloc[-1]) / float(clean_perf["VN-Index Index"].iloc[0])) - 1.0

    if latest_val is None and total_pnl is not None:
        latest_val = initial_val + total_pnl
    if latest_val is None and cum_return is not None:
        latest_val = initial_val * (1.0 + cum_return)
    if total_pnl is None and latest_val is not None:
        total_pnl = latest_val - initial_val
    if cum_return is None and total_pnl is not None and initial_val > ZERO_TOL:
        cum_return = total_pnl / initial_val
    if cum_return is None and latest_val is not None and initial_val > ZERO_TOL:
        cum_return = (latest_val / initial_val) - 1.0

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

            # Nested expandable control for raw academic verification columns
            if not raw_perf_df.empty and _nested_toggle(
                "View Technical Calculation Data", key="s04_toggle_tech_perf_data"
            ):
                st.caption(
                    "Full daily/weekly return and normalized index series for academic verification (26/10/2026 – 04/12/2026)."
                )
                date_c = _pick_col(raw_perf_df, ["Date", "date", "Trading Date", "Week", "Period"])
                tech_df = _filter_to_monitoring_window(raw_perf_df, date_c) if date_c else raw_perf_df.copy()
                if date_c:
                    tech_df[date_c] = _format_date_display(tech_df[date_c])
                tech_df = tech_df.drop(columns=["_ts"], errors="ignore")
                tech_signed = _detect_signed_columns(tech_df)
                tech_fmt = _infer_format_map(tech_df)
                st.dataframe(
                    style_financial_dataframe(tech_df, signed_cols=tech_signed, format_map=tech_fmt),
                    use_container_width=True,
                    hide_index=True,
                )
    else:
        st.warning("Normalized benchmark comparison series was not available in the loaded dataset.")    # --------------------------------------------------------------------------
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
                date_c = _pick_col(raw_perf_df, ["Date", "date", "Trading Date", "Week", "Period"])
                tech_df = _filter_to_monitoring_window(raw_perf_df, date_c) if date_c else raw_perf_df.copy()
                if date_c:
                    tech_df[date_c] = _format_date_display(tech_df[date_c])
                tech_df = tech_df.drop(columns=["_ts"], errors="ignore")
                tech_signed = _detect_signed_columns(tech_df)
                tech_fmt = _infer_format_map(tech_df)
                st.dataframe(
                    style_financial_dataframe(tech_df, signed_cols=tech_signed, format_map=tech_fmt),
                    use_container_width=True,
                    hide_index=True,
                )
    else:
        st.warning("Normalized benchmark comparison series was not available in the loaded dataset.")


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
    curr: float | None, sl: float | None, warn_val: float | None = None
) -> str:
    if curr is None or sl is None:
        return "Safe"
    if curr <= sl + ZERO_TOL:
        return "Triggered"
    if warn_val is not None and warn_val <= 0:
        return "Approaching Stop-Loss"
    if curr > ZERO_TOL and ((curr - sl) / curr) <= 0.03:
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


def _extract_calibration_levels(df_sl_calib: pd.DataFrame) -> dict[str, dict[str, float | None]]:
    """Extract Entry Price and Stop-Loss Price per ticker from calibration table if available."""
    calib_map: dict[str, dict[str, float | None]] = {}
    if df_sl_calib is None or df_sl_calib.empty:
        return calib_map

    s_col = _pick_col(df_sl_calib, ["Stock", "Ticker", "Symbol", "Asset"])
    e_col = _pick_col(df_sl_calib, ["Entry Price", "Purchase Price", "Buy Price", "Cost Price", "Initial Price"])
    sl_col = _pick_col(df_sl_calib, ["Stop-Loss Price", "Stop Loss Price", "SL Price", "Floor Price", "Stop-Loss"])
    sl_pct_col = _pick_col(df_sl_calib, ["Stop-Loss %", "SL %", "Max Drawdown", "Risk Budget", "Loss Limit"])

    if not s_col:
        return calib_map

    for _, r in df_sl_calib.iterrows():
        raw_t = str(r.get(s_col, "")).strip().upper()
        tkr = next((t for t in APPROVED_STOCKS if t in raw_t), None)
        if tkr is None:
            continue
        e_p = _to_float(r.get(e_col)) if e_col else None
        s_p = _to_float(r.get(sl_col)) if sl_col else None
        if s_p is None and e_p is not None and sl_pct_col:
            sl_pct = _to_pct_decimal(r.get(sl_pct_col), pct_point_threshold=1.5)
            if sl_pct is not None:
                s_p = e_p * (1.0 - abs(sl_pct))
        calib_map[tkr] = {"Entry Price": e_p, "Stop-Loss Price": s_p}
    return calib_map


def _build_stock_snapshots(
    df_sl: pd.DataFrame,
    df_holdings: pd.DataFrame,
    df_sl_calib: pd.DataFrame,
) -> tuple[dict[str, dict[str, Any]], pd.DataFrame]:
    """
    Build:
      1. Latest snapshot per stock (`DHG`, `BMP`, `GMD` as of 04/12/2026)
      2. Chronologically sorted daily stop-loss history DataFrame across `26/10/2026 – 04/12/2026`
    Supports both long-format (`Date`, `Stock`, ...) and wide-format (`DHG_Close`, `DHG_SL`, ...) tables.
    """
    snapshots: dict[str, dict[str, Any]] = {}
    daily_clean_rows: list[dict[str, Any]] = []
    calib_levels = _extract_calibration_levels(df_sl_calib)

    if df_sl is not None and not df_sl.empty:
        date_col = _pick_col(df_sl, ["Date", "date", "Trading Date", "Week", "Period"])
        stock_col = _pick_col(df_sl, ["Stock", "Ticker", "Symbol", "Asset", "stock", "ticker"])

        work = _filter_to_monitoring_window(df_sl, date_col) if date_col else df_sl.copy()
        if "_ts" not in work.columns:
            work["_ts"] = MONITOR_END_TS
        work["_clean_date"] = _format_date_display(work[date_col]) if date_col else "04/12/2026"

        if stock_col:
            # Long format: one row per (Date, Stock)
            entry_col = _pick_col(
                work,
                ["Entry Price (Purchase Price)", "Entry Price", "Purchase Price", "Buy Price", "Cost Price", "entry_price"],
            )
            curr_col = _pick_col(
                work,
                ["Current Price", "Market Price", "Close Price", "Last Price", "Price", "current_price"],
            )
            sl_col = _pick_col(
                work,
                ["Stop-Loss Price", "Stop Loss Price", "SL Price", "Stop-Loss", "stop_loss_price"],
            )
            ret_col = _pick_col(
                work,
                ["Current Return", "Cumulative Return", "Price Return", "Return", "current_return"],
            )
            dret_col = _pick_col(work, ["Daily Return", "Day Return", "daily_return", "r_stock"])
            buf_pct_col = _pick_col(
                work,
                ["Remaining Buffer (%)", "Buffer to SL", "Buffer (%)", "Stop-Loss Buffer", "Buffer", "buffer_pct", "SL Buffer"],
            )
            buf_vnd_col = _pick_col(work, ["Buffer (VND)", "Price Buffer", "Distance to SL"])
            status_col = _pick_col(work, ["Status", "SL Status", "Alert Status", "Signal", "status"])
            warn_col = _pick_col(work, ["Warning Margin", "Distance to Warning", "Warning Buffer"])

            for _, r in work.iterrows():
                raw_tkr = str(r.get(stock_col, "")).strip().upper()
                matched_tkr = next((t for t in APPROVED_STOCKS if t in raw_tkr), None)
                if matched_tkr is None:
                    continue

                cal = calib_levels.get(matched_tkr, {})
                e_p = (_to_float(r.get(entry_col)) if entry_col else None) or cal.get("Entry Price")
                c_p = _to_float(r.get(curr_col)) if curr_col else None
                s_p = (_to_float(r.get(sl_col)) if sl_col else None) or cal.get("Stop-Loss Price")
                ret_v = _to_pct_decimal(r.get(ret_col), pct_point_threshold=1.5) if ret_col else None
                if ret_v is None and e_p and c_p and e_p > ZERO_TOL:
                    ret_v = (c_p - e_p) / e_p

                d_ret = _to_pct_decimal(r.get(dret_col), pct_point_threshold=0.5) if dret_col else None
                buf_vnd = _to_float(r.get(buf_vnd_col)) if buf_vnd_col else (
                    (c_p - s_p) if (c_p is not None and s_p is not None) else None
                )
                buf_pct = _to_pct_decimal(r.get(buf_pct_col), pct_point_threshold=1.5) if buf_pct_col else (
                    ((c_p - s_p) / c_p) if (c_p is not None and s_p is not None and c_p > ZERO_TOL) else None
                )
                warn_v = _to_float(r.get(warn_col)) if warn_col else None

                if status_col and pd.notna(r.get(status_col)) and str(r.get(status_col)).strip():
                    st_lbl = _normalize_sl_status(r.get(status_col))
                else:
                    st_lbl = _derive_status_from_existing_thresholds(c_p, s_p, warn_v)

                daily_clean_rows.append(
                    {
                        "_ts": r["_ts"],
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
        else:
            # Wide format fallback: columns prefixed/suffixed by DHG, BMP, GMD
            for tkr in APPROVED_STOCKS:
                cal = calib_levels.get(tkr, {})
                c_col = _pick_col(work, [f"{tkr}_Close", f"{tkr}_Price", f"{tkr}_Current", tkr])
                e_col = _pick_col(work, [f"{tkr}_Entry", f"{tkr}_Buy", f"{tkr}_Purchase"])
                sl_col = _pick_col(work, [f"{tkr}_SL", f"{tkr}_StopLoss", f"{tkr}_Stop_Loss"])
                r_col = _pick_col(work, [f"r_{tkr}", f"{tkr}_Return"])
                if not any([c_col, sl_col, r_col]):
                    continue

                for _, r in work.iterrows():
                    e_p = (_to_float(r.get(e_col)) if e_col else None) or cal.get("Entry Price")
                    c_p = _to_float(r.get(c_col)) if c_col else None
                    s_p = (_to_float(r.get(sl_col)) if sl_col else None) or cal.get("Stop-Loss Price")
                    d_ret = _to_pct_decimal(r.get(r_col), pct_point_threshold=0.5) if r_col else None
                    ret_v = ((c_p - e_p) / e_p) if (e_p and c_p and e_p > ZERO_TOL) else None
                    buf_vnd = (c_p - s_p) if (c_p is not None and s_p is not None) else None
                    buf_pct = ((c_p - s_p) / c_p) if (c_p is not None and s_p is not None and c_p > ZERO_TOL) else None
                    st_lbl = _derive_status_from_existing_thresholds(c_p, s_p)

                    daily_clean_rows.append(
                        {
                            "_ts": r["_ts"],
                            "Date": r["_clean_date"],
                            "Stock": tkr,
                            "Entry Price": e_p,
                            "Current Price": c_p,
                            "Daily Return": d_ret,
                            "Current Return": ret_v,
                            "Stop-Loss Price": s_p,
                            "Remaining Buffer (%)": buf_pct,
                            "Status": st_lbl,
                        }
                    )
                    snapshots[tkr] = {
                        "Stock": tkr,
                        "Portfolio Weight": APPROVED_WEIGHTS[tkr],
                        "Entry Price": e_p,
                        "Latest Price": c_p,
                        "Current Return": ret_v,
                        "Stop-Loss Price": s_p,
                        "Remaining Buffer (VND)": buf_vnd,
                        "Remaining Buffer (%)": buf_pct,
                        "Status": st_lbl,
                        "As of Date": r["_clean_date"],
                    }

    # Supplement any missing price/return/stop-loss fields from `df_holdings` and `calib_levels`
    if df_holdings is not None and not df_holdings.empty:
        h_stock = _pick_col(df_holdings, ["Stock", "Ticker", "Component", "Symbol"])
        h_init = _pick_col(df_holdings, ["Initial Value", "Invested Capital", "Cost Basis", "Purchase Value"])
        h_end = _pick_col(df_holdings, ["Ending Value", "Current Value", "Market Value", "Position Value"])
        h_ret = _pick_col(df_holdings, ["Price Return", "Total Return", "Return"])
        h_qty = _pick_col(df_holdings, ["Quantity", "Shares", "Units", "Volume"])
        h_entry = _pick_col(df_holdings, ["Entry Price", "Purchase Price", "Buy Price", "Cost Price"])
        h_curr = _pick_col(df_holdings, ["Latest Price", "Current Price", "Ending Price", "Close Price"])
        h_sl = _pick_col(df_holdings, ["Stop-Loss Price", "Stop Loss Price", "SL Price", "Stop-Loss"])

        if h_stock:
            for _, r in df_holdings.iterrows():
                raw_t = str(r.get(h_stock, "")).strip().upper()
                tkr = next((t for t in APPROVED_STOCKS if t in raw_t), None)
                if tkr is None:
                    continue
                cal = calib_levels.get(tkr, {})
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

                if snap["Entry Price"] is None:
                    snap["Entry Price"] = (
                        (_to_float(r.get(h_entry)) if h_entry else None)
                        or ((init_v / qty_v) if (init_v and qty_v and qty_v > 0) else None)
                        or cal.get("Entry Price")
                    )
                if snap["Latest Price"] is None:
                    snap["Latest Price"] = (
                        (_to_float(r.get(h_curr)) if h_curr else None)
                        or ((end_v / qty_v) if (end_v and qty_v and qty_v > 0) else None)
                    )
                if snap["Stop-Loss Price"] is None:
                    snap["Stop-Loss Price"] = (
                        (_to_float(r.get(h_sl)) if h_sl else None)
                        or cal.get("Stop-Loss Price")
                    )
                if snap["Current Return"] is None:
                    snap["Current Return"] = (
                        (_to_pct_decimal(r.get(h_ret), pct_point_threshold=1.5) if h_ret else None)
                        or (((end_v - init_v) / init_v) if (init_v and end_v and init_v > ZERO_TOL) else None)
                        or (
                            ((snap["Latest Price"] - snap["Entry Price"]) / snap["Entry Price"])
                            if (snap["Entry Price"] and snap["Latest Price"] and snap["Entry Price"] > ZERO_TOL)
                            else None
                        )
                    )
                if snap["Remaining Buffer (VND)"] is None and snap["Latest Price"] is not None and snap["Stop-Loss Price"] is not None:
                    snap["Remaining Buffer (VND)"] = snap["Latest Price"] - snap["Stop-Loss Price"]
                if snap["Remaining Buffer (%)"] is None and snap["Latest Price"] and snap["Stop-Loss Price"] is not None and snap["Latest Price"] > ZERO_TOL:
                    snap["Remaining Buffer (%)"] = (snap["Latest Price"] - snap["Stop-Loss Price"]) / snap["Latest Price"]
                if snap["Latest Price"] is not None and snap["Stop-Loss Price"] is not None:
                    snap["Status"] = _derive_status_from_existing_thresholds(snap["Latest Price"], snap["Stop-Loss Price"])

    # Ensure all 3 approved stocks have a snapshot entry
    for tkr in APPROVED_STOCKS:
        cal = calib_levels.get(tkr, {})
        snap = snapshots.setdefault(
            tkr,
            {
                "Stock": tkr,
                "Portfolio Weight": APPROVED_WEIGHTS[tkr],
                "Entry Price": cal.get("Entry Price"),
                "Latest Price": None,
                "Current Return": None,
                "Stop-Loss Price": cal.get("Stop-Loss Price"),
                "Remaining Buffer (VND)": None,
                "Remaining Buffer (%)": None,
                "Status": "Safe",
                "As of Date": "04/12/2026",
            },
        )
        if snap["Entry Price"] is None and cal.get("Entry Price") is not None:
            snap["Entry Price"] = cal["Entry Price"]
        if snap["Stop-Loss Price"] is None and cal.get("Stop-Loss Price") is not None:
            snap["Stop-Loss Price"] = cal["Stop-Loss Price"]

    daily_history_df = pd.DataFrame(daily_clean_rows)
    if not daily_history_df.empty:
        daily_history_df = (
            daily_history_df.sort_values(["Stock", "_ts"], ascending=[True, True])
            .drop_duplicates(subset=["Date", "Stock"], keep="last")
            .drop(columns=["_ts"], errors="ignore")
            .reset_index(drop=True)
        )
        if "Daily Return" in daily_history_df.columns and daily_history_df["Daily Return"].isna().all():
            daily_history_df = daily_history_df.drop(columns=["Daily Return"])

    return snapshots, daily_history_df


def _render_stock_monitor_card(snap: dict[str, Any], highlighted: bool = False) -> None:
    """Render an interactive stock position & visual stop-loss gauge card with the 7 core metrics."""
    tkr = snap["Stock"]
    w_pct = _to_pct_decimal(snap.get("Portfolio Weight"), pct_point_threshold=1.5) or APPROVED_WEIGHTS.get(tkr, 0.0)
    e_p = _to_float(snap.get("Entry Price"))
    c_p = _to_float(snap.get("Latest Price"))
    ret_v = _to_pct_decimal(snap.get("Current Return"), pct_point_threshold=1.5)
    s_p = _to_float(snap.get("Stop-Loss Price"))
    buf_vnd = _to_float(snap.get("Remaining Buffer (VND)"))
    buf_pct = _to_pct_decimal(snap.get("Remaining Buffer (%)"), pct_point_threshold=1.5)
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
    df_holdings: pd.DataFrame,
    snapshots: dict[str, dict[str, Any]],
    holdings_totals: dict[str, float | None],
) -> pd.DataFrame:
    """
    Build the concise 6-column Portfolio Attribution Summary Table:
      Stock | Approved Weight | Invested Capital | Latest Price | Current Position Value | Actual Weight
    Derives missing capital/value figures from Quantity & Price and reconciles Cash & Portfolio Total.
    """
    rows: list[dict[str, Any]] = []
    if df_holdings is not None and not df_holdings.empty:
        s_col = _pick_col(df_holdings, ["Stock", "Ticker", "Component", "Symbol"])
        w_col = _pick_col(df_holdings, ["Approved Weight", "Target Weight", "Weight"])
        inv_col = _pick_col(df_holdings, ["Initial Value", "Invested Capital", "Cost Basis", "Purchase Value"])
        cur_val_col = _pick_col(df_holdings, ["Ending Value", "Current Value", "Market Value", "Position Value"])
        act_w_col = _pick_col(df_holdings, ["Actual Weight", "Current Weight", "Ending Weight"])
        px_col = _pick_col(df_holdings, ["Latest Price", "Current Price", "Ending Price", "Close Price"])
        epx_col = _pick_col(df_holdings, ["Entry Price", "Purchase Price", "Buy Price", "Cost Price"])
        qty_col = _pick_col(df_holdings, ["Quantity", "Shares", "Units", "Volume"])

        if s_col:
            for _, r in df_holdings.iterrows():
                raw_t = str(r.get(s_col, "")).strip().upper()
                tkr = next((t for t in APPROVED_STOCKS if t in raw_t), None)
                if tkr is None:
                    continue

                snap = snapshots.get(tkr, {})
                app_w = _to_pct_decimal(r.get(w_col), pct_point_threshold=1.5) if w_col else None
                if app_w is None:
                    app_w = APPROVED_WEIGHTS[tkr]

                qty_v = _to_float(r.get(qty_col)) if qty_col else None
                entry_px = (_to_float(r.get(epx_col)) if epx_col else None) or _to_float(snap.get("Entry Price"))
                latest_px = (_to_float(r.get(px_col)) if px_col else None) or _to_float(snap.get("Latest Price"))

                inv_cap = _to_float(r.get(inv_col)) if inv_col else None
                if inv_cap is None and qty_v and entry_px:
                    inv_cap = qty_v * entry_px

                cur_val = _to_float(r.get(cur_val_col)) if cur_val_col else None
                if cur_val is None and qty_v and latest_px:
                    cur_val = qty_v * latest_px
                elif cur_val is None and inv_cap is not None and snap.get("Current Return") is not None:
                    cur_val = inv_cap * (1.0 + float(snap["Current Return"]))

                act_w = _to_pct_decimal(r.get(act_w_col), pct_point_threshold=1.5) if act_w_col else None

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

    if not rows and snapshots:
        for tkr in APPROVED_STOCKS:
            snap = snapshots.get(tkr, {})
            app_w = APPROVED_WEIGHTS[tkr]
            inv_cap = INITIAL_CAPITAL_VND * app_w
            ret_v = _to_pct_decimal(snap.get("Current Return"), pct_point_threshold=1.5)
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
    if summary_df.empty:
        return summary_df

    tot_cur_stocks = pd.to_numeric(summary_df["Current Position Value"], errors="coerce").sum()
    rem_cash = holdings_totals.get("remaining_cash")
    tot_portfolio_val = (tot_cur_stocks + (rem_cash or 0.0)) if pd.notna(tot_cur_stocks) else np.nan

    if summary_df["Actual Weight"].isna().all() and pd.notna(tot_portfolio_val) and tot_portfolio_val > ZERO_TOL:
        summary_df["Actual Weight"] = (
            pd.to_numeric(summary_df["Current Position Value"], errors="coerce") / tot_portfolio_val
        )

    if rem_cash is not None and rem_cash > 0 and pd.notna(tot_portfolio_val) and tot_portfolio_val > ZERO_TOL:
        cash_row = pd.DataFrame(
            [
                {
                    "Stock": "Uninvested Cash",
                    "Approved Weight": 0.0,
                    "Invested Capital": rem_cash,
                    "Latest Price": np.nan,
                    "Current Position Value": rem_cash,
                    "Actual Weight": rem_cash / tot_portfolio_val,
                }
            ]
        )
        summary_df = pd.concat([summary_df, cash_row], ignore_index=True)

    return summary_df


def render_section_holdings_and_stoploss(context: dict[str, Any]) -> None:
    render_section_header(
        "3. Approved Portfolio Holdings & Stop-Loss Monitoring",
        "Approved Allocation: DHG 58.7% | BMP 23.2% | GMD 18.1% | Latest Status as of: 04/12/2026",
    )

    _, df_holdings = _find_best_dataframe(
        context,
        key_candidates=["df_holdings", "df_stocks", "stock_performance", "holdings", "df_positions", "stock_returns"],
        col_hints=["Ticker", "Stock", "Initial Value", "Ending Value", "Dividend", "Total Return"],
        min_col_score=1,
    )

    _, df_sl = _find_best_dataframe(
        context,
        key_candidates=["df_stop_loss", "df_stoploss", "stop_loss", "df_sl", "df_risk_monitoring", "df_drift_sl"],
        col_hints=["Stop-Loss", "Stop Loss", "SL Price", "Entry Price", "Buffer"],
        min_col_score=1,
    )

    _, df_sl_calib = _find_best_dataframe(
        context,
        key_candidates=["df_sl_calibration", "df_volatility_calibration", "df_risk_budget", "sl_calibration", "calibration"],
        col_hints=["VaR", "10-Day", "Volatility", "Floor", "Risk Budget"],
        min_col_score=1,
    )

    holdings_totals = _extract_holdings_totals(context)
    snapshots, daily_history_df = _build_stock_snapshots(df_sl, df_holdings, df_sl_calib)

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
                with c_col:
                    _render_stock_monitor_card(snapshots[tkr], highlighted=False)
        else:
            if active_stock in snapshots:
                _render_stock_monitor_card(snapshots[active_stock], highlighted=True)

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
        else:
            st.info("Daily stop-loss log rows were not found in the active dataset.")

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
    summary_attr_df = _build_concise_attribution_df(df_holdings, snapshots, holdings_totals)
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
        rem_cash = (
            _to_float(
                _pick_key(
                    {**context, **(kpis if isinstance(kpis, dict) else {})},
                    ["remaining_cash", "Remaining Cash", "cash", "Cash", "uninvested_cash"],
                )
            )
            or holdings_totals.get("remaining_cash")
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
        first_col_str = raw_res.iloc[:, 0].astype(str).str.lower()
        if first_col_str.str.contains("sharpe|alpha|treynor|information").any():
            val_col = _pick_col(
                raw_res,
                ["Monitoring", "26/10", "Actual", "Simulation", "Sim", "Portfolio", "Value"],
            ) or (raw_res.columns[1] if raw_res.shape[1] >= 2 else None)
            if val_col:
                return {
                    str(r[raw_res.columns[0]]).strip(): r[val_col]
                    for _, r in raw_res.iterrows()
                    if pd.notna(r[raw_res.columns[0]])
                }
        period_col = _pick_col(raw_res, ["Period", "Window", "Dataset", "Phase"])
        if period_col:
            mon_rows = raw_res[
                raw_res[period_col].astype(str).str.lower().str.contains("monitor|26/10|actual|sim|current", na=False)
            ]
            target_row = mon_rows.iloc[0] if not mon_rows.empty else raw_res.iloc[0]
            return target_row.to_dict()
        return raw_res.iloc[0].to_dict()
    return {}


def _locate_sim_returns_df(context: dict[str, Any]) -> pd.DataFrame | None:
    """Locate `df_sim` (daily returns over 26/10/2026 – 04/12/2026) across dicts, tuples, or context."""
    for src in (context.get("_ratios_raw"), context.get("_sec04_raw"), context):
        if isinstance(src, dict) and isinstance(src.get("df_sim"), pd.DataFrame) and not src["df_sim"].empty:
            return src["df_sim"]

    best_df: pd.DataFrame | None = None
    best_score = 0
    for path, df in _all_dataframes(context, include_sim=True):
        if df.empty:
            continue
        path_l = path.lower()
        cols_l = " ".join(str(c).lower() for c in df.columns)
        score = 0
        if "df_sim" in path_l or "sim" in path_l:
            score += 5
        if "r_portfolio" in cols_l or "r_vnindex" in cols_l or "r_dhg" in cols_l:
            score += 4
        if "portfolio_100" in cols_l or "vnindex" in cols_l:
            score += 2
        date_c = _pick_col(df, ["Date", "date", "Trading Date", "Week", "Period"])
        if date_c:
            ts = _parse_dates_chronological(df[date_c]).dropna()
            win_n = int(((ts >= MONITOR_START_TS) & (ts <= MONITOR_END_TS)).sum())
            if 10 <= win_n <= 45:
                score += 4
        if score > best_score:
            best_score = score
            best_df = df

    return best_df if best_score >= 4 else None


def __monitoring_risk_ratios(context: dict[str, Any]) -> dict[str, Any]:
    """
     or extract the four risk-adjusted ratios strictly for the actual monitoring period
    (26/10/2026 – 04/12/2026, 28 daily observations) using `df_sim` and `_performance_ratios()`.
    """
    ratios_raw = context.get("_ratios_raw")
    sec04_raw = context.get("_sec04_raw")
    df_sim = _locate_sim_returns_df(context)
    metrics_meta: dict[str, Any] = {}

    for k, v in context.items():
        if not k.startswith("_") and not isinstance(v, (pd.DataFrame, list, tuple, dict)):
            metrics_meta[k] = v
        elif k == "weights" and isinstance(v, dict):
            metrics_meta[k] = v

    for src in (ratios_raw, sec04_raw, context):
        if isinstance(src, dict) and isinstance(src.get("metrics"), dict):
            metrics_meta.update(src["metrics"])

    result: dict[str, Any] = {}
    for cand_k in ("ratios_sim", "sim_ratios", "metrics_sim", "sim_metrics", "monitoring_ratios", "section04_ratios"):
        result: dict[str, Any] = {}
    for cand_k in ("ratios_sim", "sim_ratios", "metrics_sim", "sim_metrics", "monitoring_ratios", "section04_ratios"):
        for src in (ratios_raw, sec04_raw, context):
            if isinstance(src, dict):
                sub = _pick_key(src, [cand_k])
                if sub is not None:
                    result.update(_normalize_ratio_output(sub))

    # Merge any top-level scalar ratio entries already present in metrics_meta
    for k, v in metrics_meta.items():
        if k not in result and v is not None:
            result[k] = v

    # Invoke `data_loader._performance_ratios` on the monitoring slice if available
    if hasattr(data_loader, "_performance_ratios") and df_sim is not None and not df_sim.empty:
        date_c = _pick_col(df_sim, ["Date", "date", "Trading Date", "Week", "Period"])
        df_sim_win = _filter_to_monitoring_window(df_sim, date_c) if date_c else df_sim.copy()
        try:
            d = _invoke_loader_fn(
                data_loader.compute_performance_ratios,
                {
                    "df_sim": df_sim_win,
                    "df": df_sim_win,
                    "returns_df": df_sim_win,
                    "data": df_sim_win,
                    "metrics": metrics_meta,
                    "weights": APPROVED_WEIGHTS,
                    "rf": _pick_key(metrics_meta, ["rf", "risk_free_rate", "Rf", "r_f"]),
                    "risk_free_rate": _pick_key(metrics_meta, ["risk_free_rate", "rf", "Rf", "r_f"]),
                },
                ordered_fallbacks=[df_sim_win],
            )
            for k, v in _normalize_ratio_output(computed).items():
                if v is not None and (k not in result or result[k] is None):
                    result[k] = v
        except Exception:
            pass

    sharpe = _to_float(
        _pick_key(result, ["Sharpe Ratio", "sharpe_sim", "sharpe_ratio", "Sharpe", "sharpe"])
    )
    alpha = _to_pct_decimal(
        _pick_key(result, ["Jensen's Alpha", "Jensen Alpha", "alpha_sim", "jensen_alpha", "Alpha", "alpha"]),
        pct_point_threshold=1.5,
    )
    info_ratio = _to_float(
        _pick_key(result, ["Information Ratio", "ir_sim", "information_ratio", "IR", "info_ratio"])
    )
    treynor = _to_float(
        _pick_key(result, ["Treynor Ratio", "treynor_sim", "treynor_ratio", "Treynor", "treynor"])
    )

    ann_ret = _to_pct_decimal(
        _pick_key(
            result,
            ["Annualized Return", "Portfolio Annualized Return", "ann_return_sim", "rp_ann", "ann_ret", "Rp"],
        ),
        pct_point_threshold=1.5,
    )
    bench_ann_ret = _to_pct_decimal(
        _pick_key(
            result,
            ["Benchmark Annualized Return", "VN-Index Annualized Return", "rm_ann", "bench_ann_ret", "Rm"],
        ),
        pct_point_threshold=1.5,
    )
    ann_vol = _to_pct_decimal(
        _pick_key(
            result,
            ["Annualized Volatility", "Portfolio Volatility", "volatility_sim", "vol_ann", "ann_vol", "Volatility"],
        ),
        pct_point_threshold=1.5,
    )
    beta = _to_float(
        _pick_key(result, ["Portfolio Beta", "Beta", "beta_sim", "beta", "CAPM Beta"])
    )
    tracking_err = _to_pct_decimal(
        _pick_key(
            result,
            ["Tracking Error", "Annualized Tracking Error", "te_sim", "tracking_error", "TE"],
        ),
        pct_point_threshold=1.5,
    )
    rf_ann = _to_pct_decimal(
        _pick_key(result, ["Risk-Free Rate", "risk_free_rate", "rf_ann", "rf", "Rf", "r_f"]),
        pct_point_threshold=1.5,
    )
    obs_count = _to_float(
        _pick_key(result, ["obs_count", "n_obs", "observations", "trading_days", "days"])
    )

    # Fallback direct computation strictly over 26/10/2026 – 04/12/2026 if any metric is missing
    if df_sim is not None and not df_sim.empty:
        date_c = _pick_col(df_sim, ["Date", "date", "Trading Date", "Week", "Period"])
        sim_win = _filter_to_monitoring_window(df_sim, date_c) if date_c else df_sim.copy()

        rp_col = _pick_col(sim_win, ["r_Portfolio", "port_ret", "Daily Portfolio Return", "Portfolio Return"])
        rm_col = _pick_col(sim_win, ["r_VNIndex", "bench_ret", "Daily Benchmark Return", "VN-Index Return"])

        rp_series = pd.Series(dtype=float)
        rm_series = pd.Series(dtype=float)

        if rp_col:
            rp_series = pd.to_numeric(sim_win[rp_col], errors="coerce")
        elif all(_pick_col(sim_win, [f"r_{t}"]) is not None for t in APPROVED_STOCKS):
            rp_series = sum(
                APPROVED_WEIGHTS[t] * pd.to_numeric(sim_win[_pick_col(sim_win, [f"r_{t}"])], errors="coerce")
                for t in APPROVED_STOCKS
            )
        else:
            p100_col = _pick_col(sim_win, ["Portfolio_100_xl", "Portfolio Base 100", "Portfolio Index", "Adjusted Value"])
            if p100_col:
                rp_series = pd.to_numeric(sim_win[p100_col], errors="coerce").pct_change()

        if rm_col:
            rm_series = pd.to_numeric(sim_win[rm_col], errors="coerce")
        else:
            b100_col = _pick_col(sim_win, ["Index_100_xl", "VN-Index Base 100", "VN-Index Index", "VNINDEX"])
            if b100_col:
                rm_series = pd.to_numeric(sim_win[b100_col], errors="coerce").pct_change()

        valid_pairs = pd.DataFrame({"rp": rp_series, "rm": rm_series}).dropna()
        if not valid_pairs.empty:
            if valid_pairs["rp"].abs().max() > 0.5:
                valid_pairs["rp"] = valid_pairs["rp"] / 100.0
            if valid_pairs["rm"].abs().max() > 0.5:
                valid_pairs["rm"] = valid_pairs["rm"] / 100.0

            n_obs = len(valid_pairs)
            if obs_count is None:
                obs_count = float(n_obs)

            trading_days = 252.0
            rf_used = rf_ann if rf_ann is not None else 0.035
            if rf_ann is None:
                rf_ann = rf_used

            rp = valid_pairs["rp"].to_numpy(dtype=float)
            rm = valid_pairs["rm"].to_numpy(dtype=float)

            if ann_ret is None:
                ann_ret = float(np.mean(rp) * trading_days)
            if bench_ann_ret is None:
                bench_ann_ret = float(np.mean(rm) * trading_days)
            if ann_vol is None and n_obs >= 2:
                ann_vol = float(np.std(rp, ddof=1) * np.sqrt(trading_days))
            if beta is None and n_obs >= 2:
                var_m = float(np.var(rm, ddof=1))
                if var_m > ZERO_TOL:
                    cov_pm = float(np.cov(rp, rm, ddof=1)[0, 1])
                    beta = cov_pm / var_m
            if tracking_err is None and n_obs >= 2:
                active_d = rp - rm
                tracking_err = float(np.std(active_d, ddof=1) * np.sqrt(trading_days))

            if sharpe is None and ann_ret is not None and ann_vol is not None and ann_vol > ZERO_TOL:
                sharpe = (ann_ret - rf_used) / ann_vol
            if alpha is None and ann_ret is not None and bench_ann_ret is not None and beta is not None:
                alpha = ann_ret - (rf_used + beta * (bench_ann_ret - rf_used))
            if info_ratio is None and ann_ret is not None and bench_ann_ret is not None and tracking_err is not None and tracking_err > ZERO_TOL:
                info_ratio = (ann_ret - bench_ann_ret) / tracking_err
            if treynor is None and ann_ret is not None and beta is not None and abs(beta) > ZERO_TOL:
                treynor = (ann_ret - rf_used) / beta

    return {
        "Sharpe Ratio": sharpe,
        "Jensen's Alpha": alpha,
        "Information Ratio": info_ratio,
        "Treynor Ratio": treynor,
        "Annualized Return": ann_ret,
        "Benchmark Annualized Return": bench_ann_ret,
        "Annualized Volatility": ann_vol,
        "Portfolio Beta": beta,
        "Tracking Error": tracking_err,
        "Risk-Free Rate": rf_ann,
        "Observations": int(obs_count) if obs_count is not None else None,
        "df_sim": df_sim,
    }


def _extract_multi_period_ratios_table(
    context: dict[str, Any], mon_ratios: dict[str, Any]
) -> pd.DataFrame:
    """
    Build a clean multi-period comparison table (Historical / Optimization vs. Actual Monitoring Period)
    if historical ratios exist in `context`, otherwise build a clean summary table of the 4 ratios.
    """
    _, df_comp = _find_best_dataframe(
        context,
        key_candidates=["df_ratios", "ratios_df", "comparison_df", "ratios_comparison", "df_period_ratios"],
        col_hints=["Sharpe", "Treynor", "Alpha", "Information"],
        min_col_score=2,
        include_sim=True,
    )
    if df_comp is not None and not df_comp.empty:
        return sanitize_dataframe_labels(df_comp)

    pre_dict: dict[str, Any] = {}
    for src in (context.get("_ratios_raw"), context.get("_sec04_raw"), context):
        if isinstance(src, dict):
            for cand in ("ratios_pre", "pre_ratios", "metrics_pre", "historical_ratios", "opt_ratios"):
                sub = _pick_key(src, [cand])
                if sub is not None:
                    pre_dict.update(_normalize_ratio_output(sub))

    pre_sharpe = _to_float(_pick_key(pre_dict, ["Sharpe Ratio", "sharpe_pre", "Sharpe", "sharpe"]))
    pre_alpha = _to_pct_decimal(
        _pick_key(pre_dict, ["Jensen's Alpha", "Jensen Alpha", "alpha_pre", "Alpha", "alpha"]),
        pct_point_threshold=1.5,
    )
    pre_ir = _to_float(_pick_key(pre_dict, ["Information Ratio", "ir_pre", "IR", "info_ratio"]))
    pre_treynor = _to_float(_pick_key(pre_dict, ["Treynor Ratio", "treynor_pre", "Treynor", "treynor"]))

    has_pre = any(v is not None for v in (pre_sharpe, pre_alpha, pre_ir, pre_treynor))
    rows = [
        {
            "Metric": "Sharpe Ratio",
            "Pre-Monitoring Window": pre_sharpe,
            "Monitoring Period (26/10–04/12/2026)": mon_ratios.get("Sharpe Ratio"),
            "Formula / Definition": RATIO_METADATA["Sharpe Ratio"]["short"],
        },
        {
            "Metric": "Jensen's Alpha",
            "Pre-Monitoring Window": pre_alpha,
            "Monitoring Period (26/10–04/12/2026)": mon_ratios.get("Jensen's Alpha"),
            "Formula / Definition": RATIO_METADATA["Jensen's Alpha"]["short"],
        },
        {
            "Metric": "Information Ratio",
            "Pre-Monitoring Window": pre_ir,
            "Monitoring Period (26/10–04/12/2026)": mon_ratios.get("Information Ratio"),
            "Formula / Definition": RATIO_METADATA["Information Ratio"]["short"],
        },
        {
            "Metric": "Treynor Ratio",
            "Pre-Monitoring Window": pre_treynor,
            "Monitoring Period (26/10–04/12/2026)": mon_ratios.get("Treynor Ratio"),
            "Formula / Definition": RATIO_METADATA["Treynor Ratio"]["short"],
        },
    ]
    out_df = pd.DataFrame(rows)
    if not has_pre:
        out_df = out_df.drop(columns=["Pre-Monitoring Window"])
    return out_df


def render_section_risk_adjusted_performance(context: dict[str, Any]) -> None:
    render_section_header(
        "4. Risk-Adjusted Performance & Historical Context",
        "Actual Monitoring Period: 26/10/2026 – 04/12/2026 | Benchmark: VN-Index",
    )

    mon_ratios = __monitoring_risk_ratios(context)

    # 4 Interactive Ratio Cards with Hover Tooltips & Conditional Colors
    r1, r2, r3, r4 = st.columns(4, gap="medium")
    ratio_specs = [
        (r1, "Sharpe Ratio", "{:+.2f}"),
        (r2, "Jensen's Alpha", "{:+.2%}"),
        (r3, "Information Ratio", "{:+.2f}"),
        (r4, "Treynor Ratio", "{:+.2f}"),
    ]
    for col_obj, metric_name, fmt_str in ratio_specs:
        meta = RATIO_METADATA[metric_name]
        with col_obj:
            render_kpi_card(
                label=metric_name,
                value=mon_ratios.get(metric_name),
                fmt=fmt_str,
                date_tag="26/10/2026 – 04/12/2026",
                subtitle=meta["short"],
                tooltip=meta["tooltip"],
                conditional=True,
            )

    # Supporting Risk & Return Inputs Strip
    ann_ret = mon_ratios.get("Annualized Return")
    bench_ret = mon_ratios.get("Benchmark Annualized Return")
    ann_vol = mon_ratios.get("Annualized Volatility")
    beta = mon_ratios.get("Portfolio Beta")
    te = mon_ratios.get("Tracking Error")
    rf = mon_ratios.get("Risk-Free Rate")
    obs_n = mon_ratios.get("Observations")

    ann_ret_str = f"{ann_ret:+.2%}" if ann_ret is not None else "—"
    bench_ret_str = f"{bench_ret:+.2%}" if bench_ret is not None else "—"
    ann_vol_str = f"{ann_vol:.2%}" if ann_vol is not None else "—"
    beta_str = f"{beta:.2f}" if beta is not None else "—"
    te_str = f"{te:.2%}" if te is not None else "—"
    rf_str = f"{rf:.2%}" if rf is not None else "—"
    obs_str = f"{obs_n} trading days" if obs_n is not None else "26/10 – 04/12/2026"

    st.markdown(
        f"""
        <div style="margin-top: 12px;" class="s04-support-strip">
            <div class="s04-support-item">
                <span>Annualized Portfolio Return</span>
                <strong style="color: {get_sign_color(ann_ret)};">{ann_ret_str}</strong>
            </div>
            <div class="s04-support-item">
                <span>VN-Index Annualized Return</span>
                <strong style="color: {get_sign_color(bench_ret)};">{bench_ret_str}</strong>
            </div>
            <div class="s04-support-item">
                <span>Annualized Volatility</span>
                <strong>{ann_vol_str}</strong>
            </div>
            <div class="s04-support-item">
                <span>Portfolio Beta (vs. VN-Index)</span>
                <strong>{beta_str}</strong>
            </div>
            <div class="s04-support-item">
                <span>Annualized Tracking Error</span>
                <strong>{te_str}</strong>
            </div>
            <div class="s04-support-item">
                <span>Risk-Free Rate (Annualized)</span>
                <strong>{rf_str}</strong>
            </div>
            <div class="s04-support-item">
                <span>Monitoring Sample Window</span>
                <strong>{html.escape(obs_str)}</strong>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Interactive Visual Bar Chart of Monitoring Risk-Adjusted Ratios
    ratio_names = ["Sharpe Ratio", "Jensen's Alpha (%)", "Information Ratio", "Treynor Ratio"]
    raw_vals = [
        mon_ratios.get("Sharpe Ratio"),
        (mon_ratios.get("Jensen's Alpha") * 100.0) if mon_ratios.get("Jensen's Alpha") is not None else None,
        mon_ratios.get("Information Ratio"),
        mon_ratios.get("Treynor Ratio"),
    ]
    if HAS_PLOTLY and any(v is not None for v in raw_vals):
        plot_names = [n for n, v in zip(ratio_names, raw_vals) if v is not None]
        plot_vals = [float(v) for v in raw_vals if v is not None]
        bar_colors = [get_sign_color(v) for v in plot_vals]
        text_labels = [
            f"{v:+.2f}%" if "Alpha" in n else f"{v:+.2f}"
            for n, v in zip(plot_names, plot_vals)
        ]

        fig_ratios = go.Figure(
            data=[
                go.Bar(
                    x=plot_names,
                    y=plot_vals,
                    marker_color=bar_colors,
                    text=text_labels,
                    textposition="outside",
                    cliponaxis=False,
                    hovertemplate="<b>%{x}</b><br>Value: %{text}<extra></extra>",
                )
            ]
        )
        fig_ratios.add_hline(y=0.0, line_width=1.2, line_color=COLOR_NAVY)
        fig_ratios.update_layout(
            title=dict(
                text="Risk-Adjusted Performance Summary (26/10/2026 – 04/12/2026)",
                font=dict(size=14, color=COLOR_NAVY),
                x=0.0,
            ),
            height=290,
            margin=dict(l=16, r=16, t=42, b=16),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor=COLOR_WHITE,
            yaxis=dict(title="Ratio / Percentage Points", gridcolor=BORDER_SUBTLE, zeroline=False),
            xaxis=dict(title="", gridcolor=BORDER_SUBTLE),
            showlegend=False,
        )
        st.plotly_chart(fig_ratios, use_container_width=True)

    # Collapsed Expander: Multi-Period Comparison & Underlying Daily Return Inputs
    with st.expander("View Multi-Period Ratio Comparison & Underlying Inputs", expanded=False):
        st.caption(
            "Risk-adjusted performance metrics evaluated across the actual monitoring period (26/10/2026 – 04/12/2026) "
            "and historical reference window."
        )
        comp_df = _extract_multi_period_ratios_table(context, mon_ratios)
        if not comp_df.empty:
            signed_comp = _detect_signed_columns(comp_df)
            for col in comp_df.columns:
                if any(k in col.lower() for k in ("monitoring", "pre-monitoring", "difference", "26/10")):
                    if col not in signed_comp:
                        signed_comp.append(col)
            st.dataframe(
                style_financial_dataframe(
                    comp_df,
                    signed_cols=signed_comp,
                    format_map=_infer_format_map(comp_df),
                ),
                use_container_width=True,
                hide_index=True,
            )

        df_sim = mon_ratios.get("df_sim")
        if isinstance(df_sim, pd.DataFrame) and not df_sim.empty and _nested_toggle(
            "View Daily Return Series Used for Ratios (26/10/2026 – 04/12/2026)",
            key="s04_toggle_ratio_daily_returns",
        ):
            date_c = _pick_col(df_sim, ["Date", "date", "Trading Date", "Week", "Period"])
            sim_disp = _filter_to_monitoring_window(df_sim, date_c) if date_c else df_sim.copy()
            if date_c:
                sim_disp[date_c] = _format_date_display(sim_disp[date_c])
            sim_disp = sim_disp.drop(columns=["_ts"], errors="ignore")
            st.dataframe(
                style_financial_dataframe(
                    sim_disp,
                    signed_cols=_detect_signed_columns(sim_disp),
                    format_map=_infer_format_map(sim_disp),
                ),
                use_container_width=True,
                hide_index=True,
            )


# ==============================================================================
# 8. HERO BANNER & PAGE ENTRY POINT
# ==============================================================================
def render_hero_banner() -> None:
    st.markdown(
        """
        <div class="s04-hero">
            <div class="s04-hero-badge">Section 04 &bull; Portfolio Monitoring &amp; Risk-Adjusted Performance</div>
            <h1>Group 6 Portfolio Advisory Dashboard</h1>
            <p class="s04-hero-meta">
                MBA BUS520 &nbsp;|&nbsp; Actual Monitoring Period: 26/10/2026 – 04/12/2026 &nbsp;|&nbsp; Data as of: 04/12/2026
            </p>
            <div class="s04-pill-row">
                <span class="s04-pill">Initial Capital: VND 5,000,000,000</span>
                <span class="s04-pill">Approved Mandate: DHG 58.7% &bull; BMP 23.2% &bull; GMD 18.1%</span>
                <span class="s04-pill">Benchmark: VN-Index</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_section04_page() -> None:
    """Main entry point for Section 04 – Portfolio Monitoring & Risk-Adjusted Performance."""
    inject_section04_styles()
    render_hero_banner()

    context = load_section04_context()
    raw_perf_df = _locate_performance_df(context)

    render_overview_and_benchmark(context, raw_perf_df)
    render_section_holdings_and_stoploss(context)
    render_section_risk_adjusted_performance(context)


main = render_section04_page
render = render_section04_page


if __name__ == "__main__":
    render_section04_page()
def _compute_monitoring_risk_ratios(context: dict[str, Any]) -> dict[str, Any]:
    """
    Compute or extract the four risk-adjusted ratios strictly for the actual monitoring period
    (26/10/2026 – 04/12/2026, 28 daily observations) using `df_sim` and `compute_performance_ratios()`.
    """
    ratios_raw = context.get("_ratios_raw")
    sec04_raw = context.get("_sec04_raw")
    df_sim = _locate_sim_returns_df(context)
    metrics_meta: dict[str, Any] = {}

    for k, v in context.items():
        if not k.startswith("_") and not isinstance(v, (pd.DataFrame, list, tuple, dict)):
            metrics_meta[k] = v
        elif k == "weights" and isinstance(v, dict):
            metrics_meta[k] = v

    for src in (ratios_raw, sec04_raw, context):
        if isinstance(src, dict) and isinstance(src.get("metrics"), dict):
            metrics_meta.update(src["metrics"])

    result: dict[str, Any] = {}
    for cand_k in ("ratios_sim", "sim_ratios", "metrics_sim", "sim_metrics", "monitoring_ratios", "section04_ratios"):
        for src in (ratios_raw, sec04_raw, context):
            if isinstance(src, dict):
                sub = _pick_key(src, [cand_k])
                if sub is not None:
                    result.update(_normalize_ratio_output(sub))

    # Merge any top-level scalar ratio entries already present in metrics_meta
    for k, v in metrics_meta.items():
        if k not in result and v is not None:
            result[k] = v

    # Invoke `data_loader.compute_performance_ratios` on the monitoring slice if available
    if hasattr(data_loader, "compute_performance_ratios") and df_sim is not None and not df_sim.empty:
        date_c = _pick_col(df_sim, ["Date", "date", "Trading Date", "Week", "Period"])
        df_sim_win = _filter_to_monitoring_window(df_sim, date_c) if date_c else df_sim.copy()
        try:
            computed = _invoke_loader_fn(
                data_loader.compute_performance_ratios,
                {
                    "df_sim": df_sim_win,
                    "df": df_sim_win,
                    "returns_df": df_sim_win,
                    "data": df_sim_win,
                    "metrics": metrics_meta,
                    "weights": APPROVED_WEIGHTS,
                    "rf": _pick_key(metrics_meta, ["rf", "risk_free_rate", "Rf", "r_f"]),
                    "risk_free_rate": _pick_key(metrics_meta, ["risk_free_rate", "rf", "Rf", "r_f"]),
                },
                ordered_fallbacks=[df_sim_win],
            )
            for k, v in _normalize_ratio_output(computed).items():
                if v is not None and (k not in result or result[k] is None):
                    result[k] = v
        except Exception:
            pass

    sharpe = _to_float(
        _pick_key(result, ["Sharpe Ratio", "sharpe_sim", "sharpe_ratio", "Sharpe", "sharpe"])
    )
    alpha = _to_pct_decimal(
        _pick_key(result, ["Jensen's Alpha", "Jensen Alpha", "alpha_sim", "jensen_alpha", "Alpha", "alpha"]),
        pct_point_threshold=1.5,
    )
    info_ratio = _to_float(
        _pick_key(result, ["Information Ratio", "ir_sim", "information_ratio", "IR", "info_ratio"])
    )
    treynor = _to_float(
        _pick_key(result, ["Treynor Ratio", "treynor_sim", "treynor_ratio", "Treynor", "treynor"])
    )

    ann_ret = _to_pct_decimal(
        _pick_key(
            result,
            ["Annualized Return", "Portfolio Annualized Return", "ann_return_sim", "rp_ann", "ann_ret", "Rp"],
        ),
        pct_point_threshold=1.5,
    )
    bench_ann_ret = _to_pct_decimal(
        _pick_key(
            result,
            ["Benchmark Annualized Return", "VN-Index Annualized Return", "rm_ann", "bench_ann_ret", "Rm"],
        ),
        pct_point_threshold=1.5,
    )
    ann_vol = _to_pct_decimal(
        _pick_key(
            result,
            ["Annualized Volatility", "Portfolio Volatility", "volatility_sim", "vol_ann", "ann_vol", "Volatility"],
        ),
        pct_point_threshold=1.5,
    )
    beta = _to_float(
        _pick_key(result, ["Portfolio Beta", "Beta", "beta_sim", "beta", "CAPM Beta"])
    )
    tracking_err = _to_pct_decimal(
        _pick_key(
            result,
            ["Tracking Error", "Annualized Tracking Error", "te_sim", "tracking_error", "TE"],
        ),
        pct_point_threshold=1.5,
    )
    rf_ann = _to_pct_decimal(
        _pick_key(result, ["Risk-Free Rate", "risk_free_rate", "rf_ann", "rf", "Rf", "r_f"]),
        pct_point_threshold=1.5,
    )
    obs_count = _to_float(
        _pick_key(result, ["obs_count", "n_obs", "observations", "trading_days", "days"])
    )

    # Fallback direct computation strictly over 26/10/2026 – 04/12/2026 if any metric is missing
    if df_sim is not None and not df_sim.empty:
        date_c = _pick_col(df_sim, ["Date", "date", "Trading Date", "Week", "Period"])
        sim_win = _filter_to_monitoring_window(df_sim, date_c) if date_c else df_sim.copy()

        rp_col = _pick_col(sim_win, ["r_Portfolio", "port_ret", "Daily Portfolio Return", "Portfolio Return"])
        rm_col = _pick_col(sim_win, ["r_VNIndex", "bench_ret", "Daily Benchmark Return", "VN-Index Return"])

        rp_series = pd.Series(dtype=float)
        rm_series = pd.Series(dtype=float)

        if rp_col:
            rp_series = pd.to_numeric(sim_win[rp_col], errors="coerce")
        elif all(_pick_col(sim_win, [f"r_{t}"]) is not None for t in APPROVED_STOCKS):
            rp_series = sum(
                APPROVED_WEIGHTS[t] * pd.to_numeric(sim_win[_pick_col(sim_win, [f"r_{t}"])], errors="coerce")
                for t in APPROVED_STOCKS
            )
        else:
            p100_col = _pick_col(sim_win, ["Portfolio_100_xl", "Portfolio Base 100", "Portfolio Index", "Adjusted Value"])
            if p100_col:
                rp_series = pd.to_numeric(sim_win[p100_col], errors="coerce").pct_change()

        if rm_col:
            rm_series = pd.to_numeric(sim_win[rm_col], errors="coerce")
        else:
            b100_col = _pick_col(sim_win, ["Index_100_xl", "VN-Index Base 100", "VN-Index Index", "VNINDEX"])
            if b100_col:
                rm_series = pd.to_numeric(sim_win[b100_col], errors="coerce").pct_change()

        valid_pairs = pd.DataFrame({"rp": rp_series, "rm": rm_series}).dropna()
        if not valid_pairs.empty:
            if valid_pairs["rp"].abs().max() > 0.5:
                valid_pairs["rp"] = valid_pairs["rp"] / 100.0
            if valid_pairs["rm"].abs().max() > 0.5:
                valid_pairs["rm"] = valid_pairs["rm"] / 100.0

            n_obs = len(valid_pairs)
            if obs_count is None:
                obs_count = float(n_obs)

            trading_days = 252.0
            rf_used = rf_ann if rf_ann is not None else 0.035
            if rf_ann is None:
                rf_ann = rf_used

            rp = valid_pairs["rp"].to_numpy(dtype=float)
            rm = valid_pairs["rm"].to_numpy(dtype=float)

            if ann_ret is None:
                ann_ret = float(np.mean(rp) * trading_days)
            if bench_ann_ret is None:
                bench_ann_ret = float(np.mean(rm) * trading_days)
            if ann_vol is None and n_obs >= 2:
                ann_vol = float(np.std(rp, ddof=1) * np.sqrt(trading_days))
            if beta is None and n_obs >= 2:
                var_m = float(np.var(rm, ddof=1))
                if var_m > ZERO_TOL:
                    cov_pm = float(np.cov(rp, rm, ddof=1)[0, 1])
                    beta = cov_pm / var_m
            if tracking_err is None and n_obs >= 2:
                active_d = rp - rm
                tracking_err = float(np.std(active_d, ddof=1) * np.sqrt(trading_days))

            if sharpe is None and ann_ret is not None and ann_vol is not None and ann_vol > ZERO_TOL:
                sharpe = (ann_ret - rf_used) / ann_vol
            if alpha is None and ann_ret is not None and bench_ann_ret is not None and beta is not None:
                alpha = ann_ret - (rf_used + beta * (bench_ann_ret - rf_used))
            if info_ratio is None and ann_ret is not None and bench_ann_ret is not None and tracking_err is not None and tracking_err > ZERO_TOL:
                info_ratio = (ann_ret - bench_ann_ret) / tracking_err
            if treynor is None and ann_ret is not None and beta is not None and abs(beta) > ZERO_TOL:
                treynor = (ann_ret - rf_used) / beta

    return {
        "Sharpe Ratio": sharpe,
        "Jensen's Alpha": alpha,
        "Information Ratio": info_ratio,
        "Treynor Ratio": treynor,
        "Annualized Return": ann_ret,
        "Benchmark Annualized Return": bench_ann_ret,
        "Annualized Volatility": ann_vol,
        "Portfolio Beta": beta,
        "Tracking Error": tracking_err,
        "Risk-Free Rate": rf_ann,
        "Observations": int(obs_count) if obs_count is not None else None,
        "df_sim": df_sim,
    }


def _extract_multi_period_ratios_table(
    context: dict[str, Any], mon_ratios: dict[str, Any]
) -> pd.DataFrame:
    """
    Build a clean multi-period comparison table (Historical / Optimization vs. Actual Monitoring Period)
    if historical ratios exist in `context`, otherwise build a clean summary table of the 4 ratios.
    """
    _, df_comp = _find_best_dataframe(
        context,
        key_candidates=["df_ratios", "ratios_df", "comparison_df", "ratios_comparison", "df_period_ratios"],
        col_hints=["Sharpe", "Treynor", "Alpha", "Information"],
        min_col_score=2,
        include_sim=True,
    )
    if df_comp is not None and not df_comp.empty:
        return sanitize_dataframe_labels(df_comp)

    pre_dict: dict[str, Any] = {}
    for src in (context.get("_ratios_raw"), context.get("_sec04_raw"), context):
        if isinstance(src, dict):
            for cand in ("ratios_pre", "pre_ratios", "metrics_pre", "historical_ratios", "opt_ratios"):
                sub = _pick_key(src, [cand])
                if sub is not None:
                    pre_dict.update(_normalize_ratio_output(sub))

    pre_sharpe = _to_float(_pick_key(pre_dict, ["Sharpe Ratio", "sharpe_pre", "Sharpe", "sharpe"]))
    pre_alpha = _to_pct_decimal(
        _pick_key(pre_dict, ["Jensen's Alpha", "Jensen Alpha", "alpha_pre", "Alpha", "alpha"]),
        pct_point_threshold=1.5,
    )
    pre_ir = _to_float(_pick_key(pre_dict, ["Information Ratio", "ir_pre", "IR", "info_ratio"]))
    pre_treynor = _to_float(_pick_key(pre_dict, ["Treynor Ratio", "treynor_pre", "Treynor", "treynor"]))

    has_pre = any(v is not None for v in (pre_sharpe, pre_alpha, pre_ir, pre_treynor))
    rows = [
        {
            "Metric": "Sharpe Ratio",
            "Pre-Monitoring Window": pre_sharpe,
            "Monitoring Period (26/10–04/12/2026)": mon_ratios.get("Sharpe Ratio"),
            "Formula / Definition": RATIO_METADATA["Sharpe Ratio"]["short"],
        },
        {
            "Metric": "Jensen's Alpha",
            "Pre-Monitoring Window": pre_alpha,
            "Monitoring Period (26/10–04/12/2026)": mon_ratios.get("Jensen's Alpha"),
            "Formula / Definition": RATIO_METADATA["Jensen's Alpha"]["short"],
        },
        {
            "Metric": "Information Ratio",
            "Pre-Monitoring Window": pre_ir,
            "Monitoring Period (26/10–04/12/2026)": mon_ratios.get("Information Ratio"),
            "Formula / Definition": RATIO_METADATA["Information Ratio"]["short"],
        },
        {
            "Metric": "Treynor Ratio",
            "Pre-Monitoring Window": pre_treynor,
            "Monitoring Period (26/10–04/12/2026)": mon_ratios.get("Treynor Ratio"),
            "Formula / Definition": RATIO_METADATA["Treynor Ratio"]["short"],
        },
    ]
    out_df = pd.DataFrame(rows)
    if not has_pre:
        out_df = out_df.drop(columns=["Pre-Monitoring Window"])
    return out_df


def render_section_risk_adjusted_performance(context: dict[str, Any]) -> None:
    render_section_header(
        "4. Risk-Adjusted Performance & Historical Context",
        "Actual Monitoring Period: 26/10/2026 – 04/12/2026 | Benchmark: VN-Index",
    )

    mon_ratios = _compute_monitoring_risk_ratios(context)

    # 4 Interactive Ratio Cards with Hover Tooltips & Conditional Colors
    r1, r2, r3, r4 = st.columns(4, gap="medium")
    ratio_specs = [
        (r1, "Sharpe Ratio", "{:+.2f}"),
        (r2, "Jensen's Alpha", "{:+.2%}"),
        (r3, "Information Ratio", "{:+.2f}"),
        (r4, "Treynor Ratio", "{:+.2f}"),
    ]
    for col_obj, metric_name, fmt_str in ratio_specs:
        meta = RATIO_METADATA[metric_name]
        with col_obj:
            render_kpi_card(
                label=metric_name,
                value=mon_ratios.get(metric_name),
                fmt=fmt_str,
                date_tag="26/10/2026 – 04/12/2026",
                subtitle=meta["short"],
                tooltip=meta["tooltip"],
                conditional=True,
            )

    # Supporting Risk & Return Inputs Strip
    ann_ret = mon_ratios.get("Annualized Return")
    bench_ret = mon_ratios.get("Benchmark Annualized Return")
    ann_vol = mon_ratios.get("Annualized Volatility")
    beta = mon_ratios.get("Portfolio Beta")
    te = mon_ratios.get("Tracking Error")
    rf = mon_ratios.get("Risk-Free Rate")
    obs_n = mon_ratios.get("Observations")

    ann_ret_str = f"{ann_ret:+.2%}" if ann_ret is not None else "—"
    bench_ret_str = f"{bench_ret:+.2%}" if bench_ret is not None else "—"
    ann_vol_str = f"{ann_vol:.2%}" if ann_vol is not None else "—"
    beta_str = f"{beta:.2f}" if beta is not None else "—"
    te_str = f"{te:.2%}" if te is not None else "—"
    rf_str = f"{rf:.2%}" if rf is not None else "—"
    obs_str = f"{obs_n} trading days" if obs_n is not None else "26/10 – 04/12/2026"

    st.markdown(
        f"""
        <div style="margin-top: 12px;" class="s04-support-strip">
            <div class="s04-support-item">
                <span>Annualized Portfolio Return</span>
                <strong style="color: {get_sign_color(ann_ret)};">{ann_ret_str}</strong>
            </div>
            <div class="s04-support-item">
                <span>VN-Index Annualized Return</span>
                <strong style="color: {get_sign_color(bench_ret)};">{bench_ret_str}</strong>
            </div>
            <div class="s04-support-item">
                <span>Annualized Volatility</span>
                <strong>{ann_vol_str}</strong>
            </div>
            <div class="s04-support-item">
                <span>Portfolio Beta (vs. VN-Index)</span>
                <strong>{beta_str}</strong>
            </div>
            <div class="s04-support-item">
                <span>Annualized Tracking Error</span>
                <strong>{te_str}</strong>
            </div>
            <div class="s04-support-item">
                <span>Risk-Free Rate (Annualized)</span>
                <strong>{rf_str}</strong>
            </div>
            <div class="s04-support-item">
                <span>Monitoring Sample Window</span>
                <strong>{html.escape(obs_str)}</strong>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Interactive Visual Bar Chart of Monitoring Risk-Adjusted Ratios
    ratio_names = ["Sharpe Ratio", "Jensen's Alpha (%)", "Information Ratio", "Treynor Ratio"]
    raw_vals = [
        mon_ratios.get("Sharpe Ratio"),
        (mon_ratios.get("Jensen's Alpha") * 100.0) if mon_ratios.get("Jensen's Alpha") is not None else None,
        mon_ratios.get("Information Ratio"),
        mon_ratios.get("Treynor Ratio"),
    ]
    if HAS_PLOTLY and any(v is not None for v in raw_vals):
        plot_names = [n for n, v in zip(ratio_names, raw_vals) if v is not None]
        plot_vals = [float(v) for v in raw_vals if v is not None]
        bar_colors = [get_sign_color(v) for v in plot_vals]
        text_labels = [
            f"{v:+.2f}%" if "Alpha" in n else f"{v:+.2f}"
            for n, v in zip(plot_names, plot_vals)
        ]

        fig_ratios = go.Figure(
            data=[
                go.Bar(
                    x=plot_names,
                    y=plot_vals,
                    marker_color=bar_colors,
                    text=text_labels,
                    textposition="outside",
                    cliponaxis=False,
                    hovertemplate="<b>%{x}</b><br>Value: %{text}<extra></extra>",
                )
            ]
        )
        fig_ratios.add_hline(y=0.0, line_width=1.2, line_color=COLOR_NAVY)
        fig_ratios.update_layout(
            title=dict(
                text="Risk-Adjusted Performance Summary (26/10/2026 – 04/12/2026)",
                font=dict(size=14, color=COLOR_NAVY),
                x=0.0,
            ),
            height=290,
            margin=dict(l=16, r=16, t=42, b=16),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor=COLOR_WHITE,
            yaxis=dict(title="Ratio / Percentage Points", gridcolor=BORDER_SUBTLE, zeroline=False),
            xaxis=dict(title="", gridcolor=BORDER_SUBTLE),
            showlegend=False,
        )
        st.plotly_chart(fig_ratios, use_container_width=True)

    # Collapsed Expander: Multi-Period Comparison & Underlying Daily Return Inputs
    with st.expander("View Multi-Period Ratio Comparison & Underlying Inputs", expanded=False):
        st.caption(
            "Risk-adjusted performance metrics evaluated across the actual monitoring period (26/10/2026 – 04/12/2026) "
            "and historical reference window."
        )
        comp_df = _extract_multi_period_ratios_table(context, mon_ratios)
        if not comp_df.empty:
            signed_comp = _detect_signed_columns(comp_df)
            for col in comp_df.columns:
                if any(k in col.lower() for k in ("monitoring", "pre-monitoring", "difference", "26/10")):
                    if col not in signed_comp:
                        signed_comp.append(col)
            st.dataframe(
                style_financial_dataframe(
                    comp_df,
                    signed_cols=signed_comp,
                    format_map=_infer_format_map(comp_df),
                ),
                use_container_width=True,
                hide_index=True,
            )

        df_sim = mon_ratios.get("df_sim")
        if isinstance(df_sim, pd.DataFrame) and not df_sim.empty and _nested_toggle(
            "View Daily Return Series Used for Ratios (26/10/2026 – 04/12/2026)",
            key="s04_toggle_ratio_daily_returns",
        ):
            date_c = _pick_col(df_sim, ["Date", "date", "Trading Date", "Week", "Period"])
            sim_disp = _filter_to_monitoring_window(df_sim, date_c) if date_c else df_sim.copy()
            if date_c:
                sim_disp[date_c] = _format_date_display(sim_disp[date_c])
            sim_disp = sim_disp.drop(columns=["_ts"], errors="ignore")
            st.dataframe(
                style_financial_dataframe(
                    sim_disp,
                    signed_cols=_detect_signed_columns(sim_disp),
                    format_map=_infer_format_map(sim_disp),
                ),
                use_container_width=True,
                hide_index=True,
            )


# ==============================================================================
# 8. HERO BANNER & PAGE ENTRY POINT
# ==============================================================================
def render_hero_banner() -> None:
    st.markdown(
        """
        <div class="s04-hero">
            <div class="s04-hero-badge">Section 04 &bull; Portfolio Monitoring &amp; Risk-Adjusted Performance</div>
            <h1>Group 6 Portfolio Advisory Dashboard</h1>
            <p class="s04-hero-meta">
                MBA BUS520 &nbsp;|&nbsp; Actual Monitoring Period: 26/10/2026 – 04/12/2026 &nbsp;|&nbsp; Data as of: 04/12/2026
            </p>
            <div class="s04-pill-row">
                <span class="s04-pill">Initial Capital: VND 5,000,000,000</span>
                <span class="s04-pill">Approved Mandate: DHG 58.7% &bull; BMP 23.2% &bull; GMD 18.1%</span>
                <span class="s04-pill">Benchmark: VN-Index</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_section04_page() -> None:
    """Main entry point for Section 04 – Portfolio Monitoring & Risk-Adjusted Performance."""
    inject_section04_styles()
    render_hero_banner()

    context = load_section04_context()
    raw_perf_df = _locate_performance_df(context)

    render_overview_and_benchmark(context, raw_perf_df)
    render_section_holdings_and_stoploss(context)
    render_section_risk_adjusted_performance(context)


main = render_section04_page
render = render_section04_page
render_page = render_section04_page
render_section = render_section04_page
show = render_section04_page


if __name__ == "__main__":
    render_section04_page()
