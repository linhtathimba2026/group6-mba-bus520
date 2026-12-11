"""Section 01 – Client Profile & Approved Investment Mandate.

Introduces the investor profile, key investment objectives, portfolio constraints,
and the standardized approved investment mandate (VND 5.000 billion across DHG, BMP, GMD).
"""

import html
from typing import Dict, List
import streamlit as st

try:
    import portfolio_config as _pc
except ImportError:
    _pc = None  # type: ignore[assignment]

from data_loader import (
    APPROVED_WEIGHTS,
    HORIZON_YEARS,
    INITIAL_CAPITAL_VND,
    TARGET_ANNUAL_RETURN,
    TICKERS,
)

STOCK_DETAILS: Dict[str, Dict[str, str]] = {
    "DHG": {
        "company": "DHG Pharmaceutical",
        "industry": "Healthcare & Pharmaceuticals",
        "color": "#1B4F72",
    },
    "BMP": {
        "company": "Binh Minh Plastics",
        "industry": "Construction Materials",
        "color": "#0D9488",
    },
    "GMD": {
        "company": "Gemadept Corp.",
        "industry": "Logistics",
        "color": "#D97706",
    },
}


def _inject_client_profile_styles() -> None:
    """Apply clean institutional styling consistent across the dashboard."""
    st.markdown(
        """
        <style>
        .sec01-header {
            background: linear-gradient(90deg, #0F2942 0%, #1B4F72 100%);
            color: #FFFFFF;
            padding: 18px 22px;
            border-radius: 10px;
            margin-bottom: 16px;
            display: flex;
            flex-wrap: wrap;
            justify-content: space-between;
            align-items: center;
            gap: 10px;
            box-shadow: 0 2px 6px rgba(15, 41, 66, 0.14);
        }
        .sec01-title {
            font-size: 20px;
            font-weight: 800;
            letter-spacing: 0.35px;
            margin: 0;
            color: #FFFFFF;
        }
        .sec01-sub {
            font-size: 13px;
            color: #DBEAFE;
            margin: 4px 0 0 0;
        }
        .sec01-pills {
            display: flex;
            flex-wrap: wrap;
            gap: 7px;
        }
        .sec01-pill {
            background: rgba(255, 255, 255, 0.14);
            border: 1px solid rgba(255, 255, 255, 0.28);
            color: #F8FAFC;
            padding: 4px 11px;
            border-radius: 999px;
            font-size: 11.5px;
            font-weight: 600;
            white-space: nowrap;
        }
        .sec01-section-label {
            font-size: 13px;
            font-weight: 700;
            color: #1E293B;
            text-transform: uppercase;
            letter-spacing: 0.45px;
            margin: 8px 0 10px 0;
        }
        .profile-card {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 10px;
            padding: 13px 15px;
            height: 100%;
            box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
        }
        .profile-card-label {
            font-size: 11px;
            font-weight: 700;
            color: #64748B;
            text-transform: uppercase;
            letter-spacing: 0.4px;
            margin-bottom: 5px;
        }
        .profile-card-value {
            font-size: 16.5px;
            font-weight: 800;
            color: #0F172A;
            line-height: 1.25;
        }
        .profile-card-note {
            font-size: 12px;
            color: #475569;
            margin-top: 4px;
        }
        .mandate-box {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 10px;
            padding: 15px 18px;
            height: 100%;
            box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
        }
        .obj-item {
            display: flex;
            align-items: flex-start;
            gap: 10px;
            padding: 8px 0;
            border-bottom: 1px solid #F1F5F9;
            font-size: 13.5px;
            color: #1E293B;
        }
        .obj-item:last-child {
            border-bottom: none;
            padding-bottom: 0;
        }
        .obj-num {
            background: #1B4F72;
            color: #FFFFFF;
            font-size: 11.5px;
            font-weight: 700;
            min-width: 22px;
            height: 22px;
            border-radius: 50%;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            margin-top: 1px;
        }
        .constraint-row {
            display: flex;
            justify-content: space-between;
            align-items: center;
            padding: 8px 0;
            border-bottom: 1px solid #F1F5F9;
            font-size: 13.5px;
            gap: 12px;
        }
        .constraint-row:last-child {
            border-bottom: none;
            padding-bottom: 0;
        }
        .sec01-table {
            width: 100%;
            border-collapse: collapse;
            font-size: 13.5px;
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 8px;
            overflow: hidden;
        }
        .sec01-table th {
            background: #F8FAFC;
            color: #1E293B;
            font-weight: 700;
            text-align: left;
            padding: 10px 14px;
            border-bottom: 1px solid #CBD5E1;
        }
        .sec01-table td {
            padding: 10px 14px;
            border-bottom: 1px solid #F1F5F9;
            color: #0F172A;
        }
        .sec01-table tr:last-child td {
            border-bottom: none;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_page() -> None:
    """Render Section 01 – Client Profile."""
    _inject_client_profile_styles()

    cap_vnd = float(INITIAL_CAPITAL_VND)
    cap_bn = cap_vnd / 1e9
    horizon_yrs = int(HORIZON_YEARS)
    target_ret_pct = float(TARGET_ANNUAL_RETURN) * 100.0

    risk_tolerance = str(getattr(_pc, "RISK_TOLERANCE", "Moderate Risk"))
    inv_objective = str(
        getattr(
            _pc,
            "INVESTMENT_OBJECTIVE",
            "Retirement Preparation & Capital Appreciation",
        )
    )
    inv_market = str(getattr(_pc, "INVESTMENT_MARKET", "Vietnam Equity Market"))

    banner_html = (
        '<div class="sec01-header">'
        '<div>'
        '<div class="sec01-title">SECTION 01 – CLIENT PROFILE</div>'
        '<div class="sec01-sub">Investor Mandate, Strategic Objectives, Portfolio Constraints &amp; Approved Capital Allocation</div>'
        '</div>'
        '<div class="sec01-pills">'
        f'<span class="sec01-pill">Profile: {html.escape(risk_tolerance)}</span>'
        f'<span class="sec01-pill">Capital: VND {cap_bn:,.0f} Billion</span>'
        f'<span class="sec01-pill">Horizon: {horizon_yrs} Years</span>'
        f'<span class="sec01-pill">Target Return: {target_ret_pct:.0f}% (Provisional)</span>'
        '</div>'
        '</div>'
    )
    st.markdown(banner_html, unsafe_allow_html=True)

    # A. Investor Profile
    st.markdown(
        '<div class="sec01-section-label">A. Investor Profile</div>',
        unsafe_allow_html=True,
    )

    profile_items: List[Dict[str, str]] = [
        {
            "label": "Investor Profile",
            "value": risk_tolerance,
            "note": "Balanced growth with controlled downside exposure",
            "accent": "#1B4F72",
        },
        {
            "label": "Initial Investment Capital",
            "value": f"VND {cap_vnd:,.0f}",
            "note": f"Equivalent to VND {cap_bn:,.3f} billion lump-sum mandate",
            "accent": "#0D9488",
        },
        {
            "label": "Investment Horizon",
            "value": f"{horizon_yrs} Years",
            "note": "Medium-to-long-term wealth accumulation window",
            "accent": "#D97706",
        },
        {
            "label": "Target Annualized Return",
            "value": f"{target_ret_pct:.0f}% (Provisional)",
            "note": "Reference benchmark & present-value discount hurdle",
            "accent": "#0F766E",
        },
        {
            "label": "Investment Objective",
            "value": inv_objective,
            "note": "Real purchasing-power growth toward retirement",
            "accent": "#1B4F72",
        },
        {
            "label": "Investment Market",
            "value": inv_market,
            "note": "HOSE-listed large- and mid-cap industry leaders",
            "accent": "#0D9488",
        },
    ]

    row1_cols = st.columns(3, gap="medium")
    for col, item in zip(row1_cols, profile_items[:3]):
        with col:
            st.markdown(
                f'<div class="profile-card" style="border-top:3px solid {item["accent"]};">'
                f'<div class="profile-card-label">{html.escape(item["label"])}</div>'
                f'<div class="profile-card-value">{html.escape(item["value"])}</div>'
                f'<div class="profile-card-note">{html.escape(item["note"])}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

    st.markdown("<div style='height: 10px;'></div>", unsafe_allow_html=True)

    row2_cols = st.columns(3, gap="medium")
    for col, item in zip(row2_cols, profile_items[3:]):
        with col:
            st.markdown(
                f'<div class="profile-card" style="border-top:3px solid {item["accent"]};">'
                f'<div class="profile-card-label">{html.escape(item["label"])}</div>'
                f'<div class="profile-card-value">{html.escape(item["value"])}</div>'
                f'<div class="profile-card-note">{html.escape(item["note"])}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

    st.markdown("<div style='height: 14px;'></div>", unsafe_allow_html=True)

    # B. Investment Objectives & C. Investment Constraints
    col_obj, col_con = st.columns(2, gap="medium")

    with col_obj:
        st.markdown(
            '<div class="sec01-section-label">B. Investment Objectives</div>',
            unsafe_allow_html=True,
        )
        objectives = [
            (
                "1",
                "Long-term capital appreciation",
                "Compound equity wealth across a multi-year holding period.",
            ),
            (
                "2",
                "Retirement preparation",
                "Build a dedicated capital reserve for post-retirement financial security.",
            ),
            (
                "3",
                "Balanced risk and return",
                "Align portfolio volatility with a moderate risk tolerance.",
            ),
            (
                "4",
                "Portfolio diversification across three industries",
                "Reduce single-sector concentration across healthcare, construction materials, and logistics.",
            ),
        ]
        obj_html_parts = ['<div class="mandate-box">']
        for num, title, desc in objectives:
            obj_html_parts.append(
                '<div class="obj-item">'
                f'<span class="obj-num">{html.escape(num)}</span>'
                '<div>'
                f'<div style="font-weight:700;color:#0F172A;">{html.escape(title)}</div>'
                f'<div style="font-size:12.5px;color:#475569;margin-top:2px;">{html.escape(desc)}</div>'
                '</div>'
                '</div>'
            )
        obj_html_parts.append("</div>")
        st.markdown("".join(obj_html_parts), unsafe_allow_html=True)

    with col_con:
        st.markdown(
            '<div class="sec01-section-label">C. Investment Constraints</div>',
            unsafe_allow_html=True,
        )
        universe_str = ", ".join(TICKERS)
        constraints = [
            ("Investment Horizon", f"{horizon_yrs} years"),
            ("Risk Tolerance", "Moderate"),
            ("Initial Capital", f"VND {cap_bn:,.0f} billion (VND {cap_vnd:,.0f})"),
            ("Target Return", f"{target_ret_pct:.0f}% provisional reference"),
            ("Investment Universe", universe_str),
        ]
        con_html_parts = ['<div class="mandate-box">']
        for k_label, v_val in constraints:
            con_html_parts.append(
                '<div class="constraint-row">'
                f'<span style="font-weight:600;color:#475569;">{html.escape(k_label)}</span>'
                f'<span style="font-weight:700;color:#0F172A;text-align:right;">{html.escape(v_val)}</span>'
                '</div>'
            )
        con_html_parts.append("</div>")
        st.markdown("".join(con_html_parts), unsafe_allow_html=True)

    st.markdown("<div style='height: 14px;'></div>", unsafe_allow_html=True)

    # D. Approved Investment Mandate
    st.markdown(
        '<div class="sec01-section-label">D. Approved Investment Mandate</div>',
        unsafe_allow_html=True,
    )

    table_rows_html: List[str] = []
    bar_segments_html: List[str] = []
    legend_parts_html: List[str] = []

    total_weight = 0.0
    total_cap_bn = 0.0

    for t in TICKERS:
        w = float(APPROVED_WEIGHTS[t])
        alloc_bn = w * cap_bn
        alloc_vnd = w * cap_vnd
        total_weight += w
        total_cap_bn += alloc_bn

        meta = STOCK_DETAILS.get(
            t, {"company": t, "industry": "Equity", "color": "#1B4F72"}
        )
        col = meta["color"]

        table_rows_html.append(
            "<tr>"
            f"<td style='font-weight:800;color:{col};'>{html.escape(t)} ({html.escape(meta['company'])})</td>"
            f"<td style='color:#334155;'>{html.escape(meta['industry'])}</td>"
            f"<td style='text-align:right;font-weight:700;'>{w * 100.0:.1f}%</td>"
            f"<td style='text-align:right;font-weight:700;'>VND {alloc_bn:,.3f} bn</td>"
            f"<td style='text-align:right;font-family:monospace;color:#334155;'>VND {alloc_vnd:,.0f}</td>"
            "</tr>"
        )

        bar_segments_html.append(
            f'<div style="width:{w * 100.0:.4f}%;background:{col};" '
            f'title="{html.escape(t)}: {w * 100.0:.1f}% (VND {alloc_bn:,.3f} bn)"></div>'
        )
        legend_parts_html.append(
            f'<span style="color:{col};font-weight:700;">{html.escape(t)}: {w * 100.0:.1f}% (VND {alloc_bn:,.3f} bn)</span>'
        )

    table_rows_html.append(
        "<tr style='background:#F8FAFC;border-top:2px solid #CBD5E1;'>"
        "<td style='font-weight:800;color:#0F172A;'>Total</td>"
        "<td style='font-weight:600;color:#475569;'>3 Diversified Sectors</td>"
        f"<td style='text-align:right;font-weight:800;color:#15803D;'>{total_weight * 100.0:.0f}%</td>"
        f"<td style='text-align:right;font-weight:800;color:#0F172A;'>VND {total_cap_bn:,.3f} bn</td>"
        f"<td style='text-align:right;font-weight:800;font-family:monospace;color:#0F172A;'>VND {cap_vnd:,.0f}</td>"
        "</tr>"
    )

    mandate_table_html = (
        '<table class="sec01-table">'
        "<thead><tr>"
        "<th>Stock</th>"
        "<th>Industry</th>"
        "<th style='text-align:right;'>Approved Weight</th>"
        "<th style='text-align:right;'>Capital Allocation</th>"
        "<th style='text-align:right;'>Exact Amount (VND)</th>"
        "</tr></thead>"
        f"<tbody>{''.join(table_rows_html)}</tbody>"
        "</table>"
    )
    st.markdown(mandate_table_html, unsafe_allow_html=True)

    alloc_bar_html = (
        '<div style="margin-top:10px;background:#FFFFFF;border:1px solid #E2E8F0;border-radius:8px;padding:10px 14px;">'
        '<div style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:8px;font-size:12px;margin-bottom:6px;">'
        f'<span>{" &nbsp;|&nbsp; ".join(legend_parts_html)}</span>'
        f'<span style="font-weight:800;color:#15803D;">Total Approved Mandate: {total_weight * 100.0:.0f}% (VND {cap_bn:,.3f} bn)</span>'
        '</div>'
        '<div style="width:100%;height:14px;border-radius:7px;overflow:hidden;display:flex;background:#E2E8F0;">'
        f'{"".join(bar_segments_html)}'
        '</div>'
        '</div>'
    )
    st.markdown(alloc_bar_html, unsafe_allow_html=True)


if __name__ == "__main__":
    render_page()
