"""Main Streamlit application entry point for Group 6 - Investment Portfolio Dashboard."""

import streamlit as st

from data_loader import load_five_year_history
from pages import (
    page_01_client_profile,
    page_02_market_company,
    page_03_portfolio_optimization,
    page_04_portfolio_monitoring,
)
from portfolio_config import (
    APPROVED_ALLOCATION_VND,
    APPROVED_WEIGHTS,
    INITIAL_CAPITAL_VND,
    NAV_ITEMS,
    PROJECT_NAME,
    TICKERS,
    format_pct,
    format_vnd,
    format_vnd_bn,
)
from ui_components import inject_custom_css, render_top_header_and_kpis


def init_session_state(min_date, max_date) -> None:
    """Initialize session state keys for navigation and date filtering."""
    if "active_nav" not in st.session_state:
        st.session_state["active_nav"] = NAV_ITEMS[0]
    if "selected_date_range" not in st.session_state:
        st.session_state["selected_date_range"] = (min_date, max_date)


def render_sidebar(min_date, max_date) -> str:
    """Render the Terracotta sidebar with conditional portfolio panels."""
    with st.sidebar:
        st.markdown(f"## {PROJECT_NAME}")
        st.caption("Moderate-Risk Vietnam Equity Strategy")
        st.markdown("---")

        st.markdown("**NAVIGATION**")
        selected_nav = st.radio(
            label="Navigation Menu",
            options=NAV_ITEMS,
            key="active_nav",
            label_visibility="collapsed",
        )

        # Show APPROVED INVESTMENT CAPITAL & stock breakdown only on Sections 02, 03, and 04
        if selected_nav != NAV_ITEMS[0]:
            st.markdown("---")
            st.markdown("**APPROVED INVESTMENT CAPITAL**")
            alloc_lines = "<br>".join(
                [
                    f"• <b>{t}</b>: {format_pct(APPROVED_WEIGHTS[t])} ({format_vnd_bn(APPROVED_ALLOCATION_VND[t])})"
                    for t in TICKERS
                ]
            )
            st.markdown(
                f"""
                <div class="sidebar-cap-box">
                    <div style="font-size:0.76rem; opacity:0.88; text-transform:uppercase; letter-spacing:0.04em;">
                        Total Mandate Capital
                    </div>
                    <div style="font-size:1.12rem; font-weight:700; margin:0.15rem 0 0.45rem 0;">
                        {format_vnd(INITIAL_CAPITAL_VND)}
                    </div>
                    <div style="line-height:1.55;">
                        {alloc_lines}
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            st.markdown("---")
            st.markdown("**HISTORICAL DATE RANGE**")
            picked_dates = st.date_input(
                label="Filter Historical Sample",
                value=st.session_state["selected_date_range"],
                min_value=min_date,
                max_value=max_date,
                label_visibility="collapsed",
            )
            if isinstance(picked_dates, tuple) and len(picked_dates) == 2:
                st.session_state["selected_date_range"] = picked_dates

        st.markdown("---")
        st.caption("Data Sources: Read-only Excel workbooks (unmodified).")

    return selected_nav


def main() -> None:
    """Configure page settings, load cached metadata, and route active view."""
    st.set_page_config(
        page_title=PROJECT_NAME,
        page_icon="📊",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    inject_custom_css()

    # Load 5-year date bounds for sidebar date filter initialization
    _, meta_5y = load_five_year_history()
    min_date = meta_5y["start_date"].date()
    max_date = meta_5y["end_date"].date()

    init_session_state(min_date, max_date)
    active_page = render_sidebar(min_date, max_date)

    # Render top header & KPI row:
    # - Section 01 (Client Profile): 4 balanced mandate KPI cards (no Investment Universe)
    # - Sections 02, 03, 04: 5 KPI cards including Investment Universe (DHG, BMP, GMD)
    is_client_profile = active_page == NAV_ITEMS[0]
    render_top_header_and_kpis(include_universe=not is_client_profile)

    # Route to modular page view
    if active_page == NAV_ITEMS[0]:
        page_01_client_profile.render()
    elif active_page == NAV_ITEMS[1]:
        page_02_market_company.render()
    elif active_page == NAV_ITEMS[2]:
        page_03_portfolio_optimization.render()
    elif active_page == NAV_ITEMS[3]:
        page_04_portfolio_monitoring.render()


if __name__ == "__main__":
    main()
