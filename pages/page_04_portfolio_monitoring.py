import re
import html
import numpy as np
import pandas as pd
import streamlit as st

# Brand & Semantic Palette (Navy, Brand Orange, Neutrals + Conditional Colors)
BRAND_NAVY = "#0F2537"
BRAND_NAVY_LIGHT = "#1E3A5F"
BRAND_ORANGE = "#E86C1F"
NEUTRAL_BG = "#F8FAFC"
NEUTRAL_BORDER = "#E2E8F0"
TEXT_MUTED = "#64748B"

COLOR_POS = "#15803D"      # Green (> 0)
BG_POS = "#F0FDF4"
COLOR_NEG = "#DC2626"      # Red (< 0)
BG_NEG = "#FEF2F2"
COLOR_ZERO = "#64748B"     # Neutral Gray (= 0)
BG_ZERO = "#F1F5F9"
COLOR_WARN = "#D97706"     # Orange/Amber (Approaching Stop-Loss)
BG_WARN = "#FFFBEB"


def inject_section04_styles() -> None:
    st.markdown(
        f"""
        <style>
        .s04-header-bar {{
            border-left: 4px solid {BRAND_ORANGE};
            padding-left: 14px;
            margin: 1.25rem 0 0.75rem 0;
        }}
        .s04-header-bar h3 {{
            color: {BRAND_NAVY};
            margin: 0;
            font-weight: 700;
            font-size: 1.15rem;
        }}
        .s04-caption {{
            color: {TEXT_MUTED};
            font-size: 0.84rem;
            margin-top: 2px;
        }}
        .s04-card {{
            background: #FFFFFF;
            border: 1px solid {NEUTRAL_BORDER};
            border-top: 3px solid {BRAND_NAVY};
            border-radius: 10px;
            padding: 14px 16px;
            height: 100%;
            box-shadow: 0 1px 2px rgba(15, 37, 55, 0.04);
        }}
        .s04-card-label {{
            color: #334155;
            font-size: 0.85rem;
            font-weight: 600;
            margin-bottom: 6px;
        }}
        .s04-card-value {{
            font-size: 1.55rem;
            font-weight: 700;
            line-height: 1.2;
            margin-bottom: 8px;
        }}
        .s04-card-desc {{
            color: #475569;
            font-size: 0.82rem;
            line-height: 1.4;
        }}
        .s04-info-strip {{
            background: {NEUTRAL_BG};
            border: 1px solid {NEUTRAL_BORDER};
            border-radius: 8px;
            padding: 10px 14px;
            margin-top: 10px;
            display: flex;
            flex-wrap: wrap;
            gap: 18px;
            justify-content: space-between;
        }}
        .s04-info-item {{
            font-size: 0.83rem;
            color: #334155;
        }}
        .s04-info-item span {{
            color: {TEXT_MUTED};
            font-weight: 500;
        }}
        .s04-period-pill {{
            display: inline-block;
            background: #FFF7ED;
            color: {BRAND_ORANGE};
            border: 1px solid #FDBA74;
            border-radius: 999px;
            padding: 3px 12px;
            font-size: 0.8rem;
            font-weight: 600;
            margin-bottom: 10px;
        }}
        .s04-explainer {{
            background: {NEUTRAL_BG};
            border-left: 3px solid {BRAND_NAVY_LIGHT};
            padding: 10px 14px;
            border-radius: 0 8px 8px 0;
            color: #334155;
            font-size: 0.88rem;
            margin-bottom: 12px;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def get_sign_color(val: float | int | None, tol: float = 1e-12) -> str:
    """Return red for < 0, green for > 0, neutral gray for == 0 or NaN."""
    if val is None or pd.isna(val) or abs(float(val)) <= tol:
        return COLOR_ZERO
    return COLOR_POS if float(val) > 0 else COLOR_NEG


def style_signed_cells(val: float | int | None) -> str:
    """Pandas Styler cell formatter for all signed returns, P&L, alpha, and scenario diffs."""
    color = get_sign_color(val)
    weight = "600" if color != COLOR_ZERO else "400"
    return f"color: {color}; font-weight: {weight};"


def style_financial_table(
    df: pd.DataFrame,
    signed_cols: list[str],
    format_map: dict[str, str] | None = None,
):
    """Apply consistent conditional formatting across KPI tables, stock returns, benchmarks, and scenarios."""
    valid_signed = [c for c in signed_cols if c in df.columns]
    styler = df.style
    if valid_signed:
        styler = styler.map(style_signed_cells, subset=valid_signed)
    if format_map:
        valid_fmt = {k: v for k, v in format_map.items() if k in df.columns}
        styler = styler.format(valid_fmt, na_rep="—")
    return styler


def render_signed_kpi_card(
    label: str,
    value: float | None,
    fmt: str = "{:+.2%}",
    subtitle: str = "",
) -> None:
    """Render a brand-aligned KPI card with strict red/green/neutral-gray value coloring."""
    is_zero = value is None or pd.isna(value) or abs(float(value)) <= 1e-12
    clean_val = 0.0 if is_zero else float(value)
    color = get_sign_color(clean_val)
    display_str = "—" if (value is None or pd.isna(value)) else fmt.format(clean_val)
    sub_html = f'<div class="s04-card-desc">{html.escape(subtitle)}</div>' if subtitle else ""

    st.markdown(
        f"""
        <div class="s04-card">
            <div class="s04-card-label">{html.escape(label)}</div>
            <div class="s04-card-value" style="color: {color};">{html.escape(display_str)}</div>
            {sub_html}
        </div>
        """,
        unsafe_allow_html=True,
    )
