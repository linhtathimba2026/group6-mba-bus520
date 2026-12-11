"""Page 01 – CLIENT PROFILE: Investor introduction and mandate overview.

Serves exclusively as an introduction to the investor, their objectives,
mandate criteria, and investment philosophy without stock tickers, sector
allocations, optimization outputs, or performance metrics.
"""

import pandas as pd
import streamlit as st

from portfolio_config import COLORS
from ui_components import render_kpi_card, render_section_header


def _render_objective_card(
    step_label: str,
    title: str,
    description: str,
    accent_color: str,
) -> None:
    """Render an elegant, rounded objective card using the dashboard palette."""
    st.markdown(
        f"""
        <div style="
            background-color: {COLORS['white']};
            border: 1px solid {COLORS['border_subtle']};
            border-top: 4px solid {accent_color};
            border-radius: 14px;
            padding: 1.2rem 1.25rem;
            box-shadow: 0 4px 14px rgba(60, 65, 91, 0.06);
            height: 100%;
        ">
            <div style="
                font-size: 0.72rem;
                font-weight: 700;
                text-transform: uppercase;
                letter-spacing: 0.06em;
                color: {accent_color};
                margin-bottom: 0.35rem;
            ">{step_label}</div>
            <div style="
                font-size: 1.05rem;
                font-weight: 700;
                color: {COLORS['navy_blue']};
                margin-bottom: 0.5rem;
                line-height: 1.3;
            ">{title}</div>
            <div style="
                font-size: 0.90rem;
                color: {COLORS['text_muted']};
                line-height: 1.55;
            ">{description}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render() -> None:
    """Render Section 01 – CLIENT PROFILE."""
    # ==========================================================================
    # 1. CLIENT PROFILE OVERVIEW
    # ==========================================================================
    render_section_header("1. Client Profile Overview")

    k1, k2, k3, k4 = st.columns(4, gap="medium")
    with k1:
        render_kpi_card(
            label="Investor Age",
            value="55 years",
            subtext="Pre-Retirement Investor Profile",
            variant="navy",
        )
    with k2:
        render_kpi_card(
            label="Risk Tolerance",
            value="Moderate",
            subtext="Balanced Return & Risk Posture",
            variant="sage",
        )
    with k3:
        render_kpi_card(
            label="Investment Horizon",
            value="5 years",
            subtext="Medium-Term Investment Horizon",
            variant="navy",
        )
    with k4:
        render_kpi_card(
            label="Initial Investment Capital",
            value="VND 5 billion",
            subtext="Committed Discretionary Capital",
            variant="",
        )

    # ==========================================================================
    # 2. INVESTMENT OBJECTIVES
    # ==========================================================================
    render_section_header("2. Investment Objectives")

    obj1, obj2, obj3 = st.columns(3, gap="medium")
    with obj1:
        _render_objective_card(
            step_label="Objective 01",
            title="Retirement Preparation",
            description="Building a dedicated investment portfolio to support future retirement needs.",
            accent_color=COLORS["navy_blue"],
        )
    with obj2:
        _render_objective_card(
            step_label="Objective 02",
            title="Long-term Capital Appreciation",
            description="Growing investment capital over a medium-term investment horizon.",
            accent_color=COLORS["terracotta"],
        )
    with obj3:
        _render_objective_card(
            step_label="Objective 03",
            title="Moderate Risk Management",
            description="Maintaining a balanced approach between potential returns and investment risk.",
            accent_color=COLORS["sage_green"],
        )

    # ==========================================================================
    # 3. INVESTMENT MANDATE
    # ==========================================================================
    render_section_header("3. Investment Mandate")

    mandate_df = pd.DataFrame(
        [
            ("Investor Age", "55 years"),
            ("Investment Objective", "Retirement Preparation and Capital Appreciation"),
            ("Risk Tolerance", "Moderate"),
            ("Investment Horizon", "5 years"),
            ("Initial Investment Capital", "VND 5 billion"),
            ("Target Annualized Return", "11% (Provisional)"),
            ("Liquidity Requirements", "Low short-term liquidity requirements"),
            ("Investment Market", "Vietnamese Stock Market"),
        ],
        columns=["Investment Criteria", "Client Requirements"],
    )

    st.dataframe(
        mandate_df,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Investment Criteria": st.column_config.TextColumn(
                "Investment Criteria",
                width="medium",
            ),
            "Client Requirements": st.column_config.TextColumn(
                "Client Requirements",
                width="large",
            ),
        },
    )

    # ==========================================================================
    # 4. INVESTMENT PHILOSOPHY
    # ==========================================================================
    render_section_header("4. Investment Philosophy")

    st.markdown(
        f"""
        <div style="
            background: linear-gradient(135deg, {COLORS['white']} 0%, {COLORS['soft_peach']}42 100%);
            border: 1px solid {COLORS['soft_peach']};
            border-left: 5px solid {COLORS['terracotta']};
            border-radius: 14px;
            padding: 1.3rem 1.5rem;
            box-shadow: 0 4px 14px rgba(60, 65, 91, 0.05);
            color: {COLORS['navy_blue']};
            font-size: 0.98rem;
            line-height: 1.7;
        ">
            The investment strategy aims to achieve long-term capital appreciation while
            maintaining a moderate level of investment risk. With a five-year investment
            horizon and limited short-term liquidity requirements, the investor seeks a
            balanced investment approach to support retirement preparation and capital
            preservation.
        </div>
        """,
        unsafe_allow_html=True,
    )
