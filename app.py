"""Main Streamlit entry point for the Group 6 MBA BUS520 Investment Portfolio Dashboard.

Provides clean sidebar navigation across all four dashboard sections:
- 01 – Client Profile
- 02 – Market & Company Analysis
- 03 – Portfolio Optimization
- 04 – Portfolio Monitoring
"""

import importlib
import importlib.util
from pathlib import Path
import sys
from typing import Dict, List
import streamlit as st

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from data_loader import (  # noqa: E402
    APPROVED_WEIGHTS,
    INITIAL_CAPITAL_VND,
    TICKERS,
)

st.set_page_config(
    page_title="Group 6 Investment Portfolio Dashboard",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)


def _inject_global_app_styles() -> None:
    """Configure sidebar and main layout styling."""
    st.markdown(
        """
        <style>
        [data-testid="stSidebarNav"] {
            display: none;
        }
        .block-container {
            padding-top: 1.2rem;
            padding-bottom: 2rem;
            max-width: 1380px;
        }
        .sidebar-brand {
            background: linear-gradient(135deg, #0F2942 0%, #1B4F72 100%);
            color: #FFFFFF;
            padding: 14px 16px;
            border-radius: 10px;
            margin-bottom: 14px;
        }
        .sidebar-brand-title {
            font-size: 15px;
            font-weight: 800;
            letter-spacing: 0.3px;
            margin: 0;
            color: #FFFFFF;
        }
        .sidebar-brand-sub {
            font-size: 11.5px;
            color: #CBD5E1;
            margin-top: 3px;
        }
        .sidebar-mandate-card {
            background: #F8FAFC;
            border: 1px solid #E2E8F0;
            border-radius: 10px;
            padding: 12px 14px;
            margin-top: 14px;
            font-size: 12.5px;
            color: #1E293B;
        }
        .sidebar-mandate-title {
            font-size: 11px;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.4px;
            color: #64748B;
            margin-bottom: 6px;
        }
        .sidebar-mandate-total {
            font-size: 15px;
            font-weight: 800;
            color: #0F172A;
            margin-bottom: 8px;
        }
        .sidebar-alloc-row {
            display: flex;
            justify-content: space-between;
            padding: 4px 0;
            border-top: 1px solid #E2E8F0;
            font-size: 12px;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _render_section_module(candidate_modules: List[str]) -> None:
    """Import and render the target section module without masking real import errors."""
    existing_modules: List[str] = []
    for mod_name in candidate_modules:
        try:
            spec = importlib.util.find_spec(mod_name)
        except ModuleNotFoundError:
            spec = None
        if spec is not None:
            existing_modules.append(mod_name)

    if not existing_modules:
        st.error(
            f"Section module file not found. Expected one of: {', '.join(candidate_modules)}."
        )
        return

    target_mod_name = existing_modules[0]
    try:
        mod = importlib.import_module(target_mod_name)
    except Exception as exc:
        st.error(
            f"Error while importing `{target_mod_name}`: {type(exc).__name__}: {exc}"
        )
        st.exception(exc)
        return

    if hasattr(mod, "render_page") and callable(mod.render_page):
        mod.render_page()
    elif hasattr(mod, "main") and callable(mod.main):
        mod.main()
    else:
        importlib.reload(mod)


def main() -> None:
    """Render sidebar navigation and active dashboard section."""
    _inject_global_app_styles()

    sections: Dict[str, List[str]] = {
        "01 – Client Profile": [
            "pages.page_01_client_profile",
            "pages.page_01_executive_summary",
        ],
        "02 – Market & Company Analysis": [
            "pages.page_02_market_company",
            "pages.page_02_industry_comparison",
        ],
        "03 – Portfolio Optimization": [
            "pages.page_03_portfolio_optimization",
        ],
        "04 – Portfolio Monitoring": [
            "pages.page_04_portfolio_monitoring",
            "pages.page_04_risk_monitoring",
        ],
    }

    with st.sidebar:
        st.markdown(
            '<div class="sidebar-brand">'
            '<div class="sidebar-brand-title">Group 6 Portfolio Advisory</div>'
            '<div class="sidebar-brand-sub">MBA BUS520 &bull; Vietnam Equity Mandate</div>'
            '</div>',
            unsafe_allow_html=True,
        )

        selected_section = st.radio(
            "Dashboard Navigation",
            options=list(sections.keys()),
            index=0,
            key="main_dashboard_navigation",
        )

        cap_bn = float(INITIAL_CAPITAL_VND) / 1e9
        alloc_rows_html = []
        for t in TICKERS:
            w = float(APPROVED_WEIGHTS[t])
            alloc_rows_html.append(
                '<div class="sidebar-alloc-row">'
                f'<span><strong>{t}</strong> ({w * 100.0:.1f}%)</span>'
                f'<span>VND {w * cap_bn:,.3f} bn</span>'
                '</div>'
            )

        st.markdown(
            '<div class="sidebar-mandate-card">'
            '<div class="sidebar-mandate-title">Approved Investment Capital</div>'
            f'<div class="sidebar-mandate-total">VND {cap_bn:,.3f} Billion</div>'
            f'{"".join(alloc_rows_html)}'
            '</div>',
            unsafe_allow_html=True,
        )

    _render_section_module(sections[selected_section])


if __name__ == "__main__":
    main()
