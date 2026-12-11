"""Page 02 – MARKET & COMPANY ANALYSIS.

Implements:
- Section A: Qualitative, text-based Sector Analysis across Healthcare & Pharmaceuticals,
  Construction Materials, and Logistics (no numerical rankings or fabricated sector stats).
- Section B: Company Financial Comparison for BMP, DNP, and TDH sourced strictly from
  BMP_DNP_TDH_Comparison.xlsx (Main Comparison, Inputs, Trends 2021-9M2026, Notes & Caveats).
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from data_loader import load_fundamental_comparison
from portfolio_config import COLORS
from ui_components import apply_plotly_theme, render_section_header

COMPANY_COLORS = {
    "BMP": COLORS["sage_green"],   # #81AFA0
    "DNP": COLORS["terracotta"],   # #E17B5E
    "TDH": COLORS["navy_blue"],    # #3C415B
}


def _render_sector_card(
    title: str,
    subtitle: str,
    accent_color: str,
    overview: str,
    drivers: str,
    opportunities: str,
    risks: str,
    outlook: str,
) -> None:
    """Render a structured qualitative sector analysis card (text-based only)."""
    st.markdown(
        f"""
        <div style="
            background-color: {COLORS['white']};
            border: 1px solid {COLORS['border_subtle']};
            border-top: 4px solid {accent_color};
            border-radius: 14px;
            padding: 1.15rem 1.25rem;
            box-shadow: 0 4px 14px rgba(60, 65, 91, 0.06);
            height: 100%;
            font-size: 0.88rem;
            line-height: 1.58;
            color: {COLORS['navy_blue']};
        ">
            <div style="font-size: 1.04rem; font-weight: 700; color: {COLORS['navy_blue']}; margin-bottom: 0.15rem;">
                {title}
            </div>
            <div style="font-size: 0.78rem; font-weight: 600; color: {accent_color}; margin-bottom: 0.75rem;">
                {subtitle}
            </div>
            <p style="margin-bottom: 0.55rem;"><strong>Industry Overview:</strong> {overview}</p>
            <p style="margin-bottom: 0.55rem;"><strong>Key Growth Drivers:</strong> {drivers}</p>
            <p style="margin-bottom: 0.55rem;"><strong>Investment Opportunities:</strong> {opportunities}</p>
            <p style="margin-bottom: 0.55rem;"><strong>Industry Risks:</strong> {risks}</p>
            <p style="margin-bottom: 0;"><strong>Investment Outlook:</strong> {outlook}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _build_trend_figure(
    df_series: pd.DataFrame,
    title: str,
    y_title: str,
) -> go.Figure:
    """Build a 2021–2025 multi-year Plotly line chart for BMP, DNP, and TDH."""
    years = ["2021", "2022", "2023", "2024", "2025"]
    fig = go.Figure()

    for ticker in ["BMP", "DNP", "TDH"]:
        row = df_series[df_series["Ticker"] == ticker]
        if row.empty:
            continue
        y_vals = [
            float(row[yr].iloc[0]) if pd.notna(row[yr].iloc[0]) else None
            for yr in years
        ]
        fig.add_trace(
            go.Scatter(
                x=years,
                y=y_vals,
                mode="lines+markers+text",
                name=ticker,
                text=[f"{v:,.1f}" if v is not None else "" for v in y_vals],
                textposition="top center",
                textfont=dict(size=10, color=COMPANY_COLORS[ticker]),
                line=dict(color=COMPANY_COLORS[ticker], width=2.8),
                marker=dict(size=8, color=COMPANY_COLORS[ticker]),
                hovertemplate=f"<b>{ticker}</b> (%{{x}}): %{{y:,.2f}} VND bn<extra></extra>",
            )
        )

    apply_plotly_theme(fig, title=title, height=370)
    fig.update_yaxes(title_text=y_title)
    fig.update_xaxes(title_text="Fiscal Year", type="category")
    return fig


def _build_grouped_metric_figure(
    df_main: pd.DataFrame,
    metrics: list[str],
    period_key: str,
    title: str,
    y_title: str,
    is_pct: bool = True,
) -> go.Figure:
    """Build a grouped bar chart for BMP, DNP, and TDH for FY2025 or 9M 2026."""
    suffix = "FY2025_num" if period_key == "FY2025" else "9M2026_num"
    sub = df_main[df_main["Metric"].isin(metrics)].set_index("Metric").reindex(metrics)

    fig = go.Figure()
    for ticker in ["BMP", "DNP", "TDH"]:
        col_name = f"{ticker}_{suffix}"
        raw_vals = [sub.loc[m, col_name] for m in metrics]
        y_vals = [
            (float(v) * 100.0 if is_pct else float(v)) if pd.notna(v) else None
            for v in raw_vals
        ]
        labels = [
            (f"{v:.1f}%" if is_pct else f"{v:.2f}x") if v is not None else "N/A"
            for v in y_vals
        ]
        fig.add_trace(
            go.Bar(
                x=metrics,
                y=y_vals,
                name=ticker,
                marker_color=COMPANY_COLORS[ticker],
                text=labels,
                textposition="outside",
                textfont=dict(size=11, color=COLORS["navy_blue"]),
                hovertemplate=(
                    f"<b>{ticker}</b> — %{{x}}: %{{y:.2f}}{'%' if is_pct else 'x'}<extra></extra>"
                ),
            )
        )

    apply_plotly_theme(fig, title=title, height=370)
    fig.update_layout(barmode="group")
    fig.update_yaxes(title_text=y_title)
    return fig


def render() -> None:
    """Render Section 02 – MARKET & COMPANY ANALYSIS."""
    fund_data = load_fundamental_comparison()
    df_main = fund_data["df_main"]
    df_inputs = fund_data["df_inputs"]
    df_trends = fund_data["df_trends"]
    notes_list = fund_data["notes"]

    # ==========================================================================
    # SECTION A – SECTOR ANALYSIS (QUALITATIVE / TEXT-BASED ONLY)
    # ==========================================================================
    render_section_header("Section A – Qualitative Sector Analysis (Vietnamese Equity Market)")

    st.markdown(
        f"""
        <div class="peach-callout">
            <strong>Qualitative Sector Framework:</strong> Aligned with the client's moderate-risk,
            five-year retirement mandate on the Vietnamese Stock Market, the three target sectors
            are evaluated qualitatively across industry structure, growth drivers, opportunities,
            risks, and outlook.
        </div>
        """,
        unsafe_allow_html=True,
    )

    s1, s2, s3 = st.columns(3, gap="medium")

    with s1:
        _render_sector_card(
            title="1. Healthcare & Pharmaceuticals",
            subtitle="Defensive Essential Consumption Sector",
            accent_color=COLORS["navy_blue"],
            overview=(
                "Vietnam's healthcare and pharmaceutical sector encompasses domestic drug "
                "manufacturing, hospital distribution (ETC), and retail pharmacy channels (OTC), "
                "serving essential medical demand with low sensitivity to macroeconomic cycles."
            ),
            drivers=(
                "Demographic aging, rising household disposable income, expanding national "
                "health insurance coverage, and growing demand for preventive care and chronic "
                "disease treatment."
            ),
            opportunities=(
                "Upgrading manufacturing facilities to international quality standards (such as "
                "EU-GMP) enables domestic producers to compete in higher-tier hospital tender "
                "groups and gradually substitute imported specialty medicines."
            ),
            risks=(
                "Reliance on imported active pharmaceutical ingredients (APIs), exchange-rate "
                "fluctuations affecting input costs, regulated drug-pricing caps in hospital "
                "tenders, and competition from foreign-invested pharmaceutical peers."
            ),
            outlook=(
                "Constructive and defensive over a medium-to-long-term horizon, offering "
                "resilient cash flows and earnings stability suitable for capital preservation."
            ),
        )

    with s2:
        _render_sector_card(
            title="2. Construction Materials",
            subtitle="Infrastructure & Urbanization Value Chain",
            accent_color=COLORS["sage_green"],
            overview=(
                "The construction materials industry supplies core inputs—including plastic pipes, "
                "steel, cement, glass, and finishing materials—to residential housing, industrial "
                "parks, and public infrastructure projects across Vietnam."
            ),
            drivers=(
                "Ongoing urbanization, public infrastructure disbursement, industrial park "
                "development supported by manufacturing inflows, and gradual recovery in "
                "civil construction activity."
            ),
            opportunities=(
                "Established market leaders with strong brand equity, broad dealer networks, "
                "and disciplined working-capital management can consolidate market share and "
                "defend margins when raw material costs normalize."
            ),
            risks=(
                "Cyclicality linked to real estate construction demand, volatility in petrochemical "
                "resin and commodity input prices, excess capacity in fragmented sub-segments, "
                "and regional price competition."
            ),
            outlook=(
                "Selective and quality-driven; financially conservative producers with low "
                "leverage and strong pricing power are best positioned to compound earnings."
            ),
        )

    with s3:
        _render_sector_card(
            title="3. Logistics",
            subtitle="Trade, Port Operations & Supply Chain Infrastructure",
            accent_color=COLORS["terracotta"],
            overview=(
                "Vietnam's logistics sector integrates seaport terminals, maritime shipping, "
                "bonded warehousing, cold-chain facilities, and inland freight forwarding connecting "
                "domestic industrial hubs with international trade routes."
            ),
            drivers=(
                "Export-oriented manufacturing expansion, foreign direct investment (FDI) inflows, "
                "regional free trade agreements, and continued modernization of deep-water port "
                "and highway infrastructure."
            ),
            opportunities=(
                "Deep-water port capacity expansion, integrated end-to-end supply chain services, "
                "and digitalized customs and warehouse operations create operating leverage for "
                "established port and logistics operators."
            ),
            risks=(
                "Sensitivity to global trade slowdowns and maritime shipping disruptions, port "
                "tariff competition, substantial capital expenditure requirements, and fuel or "
                "energy cost fluctuations."
            ),
            outlook=(
                "Structurally supported over the medium term by Vietnam's integration into global "
                "supply chains, though exposed to periodic external trade cyclicality."
            ),
        )

    # ==========================================================================
    # SECTION B – COMPANY FINANCIAL COMPARISON (BMP vs. DNP vs. TDH)
    # ==========================================================================
    render_section_header("Section B – Company Financial Comparison (BMP vs. DNP vs. TDH)")

    ctrl_left, ctrl_right = st.columns([1.1, 2.2], gap="large")
    with ctrl_left:
        selected_period = st.selectbox(
            label="Select Reporting Period (Table & Snapshot Charts)",
            options=["FY2025", "9M 2026 (Annualized)"],
            index=0,
            help=(
                "Only BMP has 9M 2026 data in BMP_DNP_TDH_Comparison.xlsx. "
                "DNP and TDH end at FY2025 and display N/A for 9M 2026."
            ),
        )
    with ctrl_right:
        st.info(
            "**Source Data Rule (`BMP_DNP_TDH_Comparison.xlsx`):** Only **BMP** has **9M 2026** "
            "data (annualized ×12/9 for ROE/ROA). **DNP** and **TDH** files end at **FY2025**; "
            "all missing figures are strictly displayed as **N/A** and never estimated."
        )

    period_key = "FY2025" if selected_period == "FY2025" else "9M2026"

    # --------------------------------------------------------------------------
    # 1. Financial Comparison Table (5 Analysis Groups)
    # --------------------------------------------------------------------------
    st.markdown("#### 1. Multi-Dimensional Financial Comparison Table")

    leader_col = "FY2025_Leader" if period_key == "FY2025" else "9M2026_Leader"
    table_df = pd.DataFrame(
        {
            "Analysis Group": df_main["Group"],
            "Metric": df_main["Metric"],
            "Workbook Formula": df_main["Formula"],
            "Better When": df_main["Better_When"],
            f"BMP ({selected_period})": df_main[f"BMP_{period_key}"],
            f"DNP ({selected_period})": df_main[f"DNP_{period_key}"],
            f"TDH ({selected_period})": df_main[f"TDH_{period_key}"],
            "Period Leader (All 3 Available)": df_main[leader_col],
        }
    )
    st.dataframe(table_df, use_container_width=True, hide_index=True)

    # --------------------------------------------------------------------------
    # 2. Multi-Year Revenue & Net Income Trends (2021 – 2025)
    # --------------------------------------------------------------------------
    st.markdown("#### 2. Multi-Year Revenue & Net Income Trends (2021 – 2025)")

    rev_df = df_inputs[df_inputs["Item"] == "Net Revenue"].copy()
    ni_df = df_inputs[df_inputs["Item"] == "Net Income"].copy()
    for yr in ["2021", "2022", "2023", "2024", "2025", "9M 2026"]:
        rev_df[yr] = rev_df[yr] / 1e9
        ni_df[yr] = ni_df[yr] / 1e9

    tr1, tr2 = st.columns(2, gap="medium")
    with tr1:
        fig_rev = _build_trend_figure(
            df_series=rev_df,
            title="Net Revenue Trend (2021 – 2025, VND Billion)",
            y_title="Net Revenue (VND Billion)",
        )
        st.plotly_chart(fig_rev, use_container_width=True)
    with tr2:
        fig_ni = _build_trend_figure(
            df_series=ni_df,
            title="Net Income Trend (2021 – 2025, VND Billion)",
            y_title="Net Income (VND Billion)",
        )
        st.plotly_chart(fig_ni, use_container_width=True)

    st.caption(
        "Note: 2021–2025 full-year figures are plotted for apples-to-apples comparability across "
        "BMP, DNP, and TDH. In 9M 2026 (unannualized), BMP reported Net Revenue of VND 4,310.89 bn "
        "and Net Income of VND 990.48 bn; DNP and TDH have no 9M 2026 data (N/A)."
    )

    # --------------------------------------------------------------------------
    # 3. Profitability, ROE/ROA & Financial Safety Charts (Dropdown-Controlled)
    # --------------------------------------------------------------------------
    st.markdown(f"#### 3. Profitability, Return on Capital & Financial Safety ({selected_period})")

    ch1, ch2 = st.columns(2, gap="medium")
    with ch1:
        fig_prof = _build_grouped_metric_figure(
            df_main=df_main,
            metrics=["Gross margin", "Net margin"],
            period_key=period_key,
            title=f"Profitability Comparison: Margins ({selected_period})",
            y_title="Margin (%)",
            is_pct=True,
        )
        st.plotly_chart(fig_prof, use_container_width=True)

    with ch2:
        fig_roe_roa = _build_grouped_metric_figure(
            df_main=df_main,
            metrics=["ROE", "ROA"],
            period_key=period_key,
            title=f"ROE & ROA Comparison ({selected_period})",
            y_title="Return (%)",
            is_pct=True,
        )
        st.plotly_chart(fig_roe_roa, use_container_width=True)

    ch3, ch4 = st.columns([1.35, 1.0], gap="medium")
    with ch3:
        fig_safety = _build_grouped_metric_figure(
            df_main=df_main,
            metrics=["Total liabilities / Equity", "Current ratio"],
            period_key=period_key,
            title=f"Financial Safety: Leverage & Liquidity ({selected_period})",
            y_title="Ratio (x)",
            is_pct=False,
        )
        st.plotly_chart(fig_safety, use_container_width=True)

    with ch4:
        bmp_ic = df_main.loc[df_main["Metric"] == "Interest coverage", f"BMP_{period_key}"].iloc[0]
        dnp_ic = df_main.loc[df_main["Metric"] == "Interest coverage", f"DNP_{period_key}"].iloc[0]
        tdh_ic = df_main.loc[df_main["Metric"] == "Interest coverage", f"TDH_{period_key}"].iloc[0]

        bmp_cfo = df_main.loc[df_main["Metric"] == "CFO / Net income", f"BMP_{period_key}"].iloc[0]
        dnp_cfo = df_main.loc[df_main["Metric"] == "CFO / Net income", f"DNP_{period_key}"].iloc[0]
        tdh_cfo = df_main.loc[df_main["Metric"] == "CFO / Net income", f"TDH_{period_key}"].iloc[0]

        bmp_fcf = df_main.loc[df_main["Metric"] == "Free cash flow (FCF), VND bn", f"BMP_{period_key}"].iloc[0]
        dnp_fcf = df_main.loc[df_main["Metric"] == "Free cash flow (FCF), VND bn", f"DNP_{period_key}"].iloc[0]
        tdh_fcf = df_main.loc[df_main["Metric"] == "Free cash flow (FCF), VND bn", f"TDH_{period_key}"].iloc[0]

        st.markdown(
            f"""
            <div style="
                background-color: {COLORS['white']};
                border: 1px solid {COLORS['border_subtle']};
                border-top: 4px solid {COLORS['navy_blue']};
                border-radius: 14px;
                padding: 1.05rem 1.15rem;
                box-shadow: 0 4px 14px rgba(60, 65, 91, 0.06);
                font-size: 0.86rem;
                line-height: 1.55;
                color: {COLORS['navy_blue']};
                height: 100%;
            ">
                <div style="font-size: 0.98rem; font-weight: 700; margin-bottom: 0.55rem;">
                    Interest Coverage, Cash Flow &amp; Valuation ({selected_period})
                </div>
                <p style="margin-bottom: 0.5rem;">
                    <strong>Interest Coverage (EBIT / Interest):</strong><br>
                    &bull; <b>BMP:</b> {bmp_ic} <i>(unreliable — driven by minimal VND 13.86M FY2025 / VND 3.74M 9M 2026 interest expense)</i><br>
                    &bull; <b>DNP:</b> {dnp_ic} &nbsp;|&nbsp; <b>TDH:</b> {tdh_ic}
                </p>
                <p style="margin-bottom: 0.5rem;">
                    <strong>Cash Flow Quality (CFO / Net Income &amp; FCF):</strong><br>
                    &bull; <b>BMP:</b> CFO/NI = {bmp_cfo} | FCF = {bmp_fcf} <i>(no 2025/2026 CAPEX in source)</i><br>
                    &bull; <b>DNP:</b> CFO/NI = {dnp_cfo} | FCF = {dnp_fcf} VND bn<br>
                    &bull; <b>TDH:</b> CFO/NI = {tdh_cfo} | FCF = {tdh_fcf} VND bn
                </p>
                <p style="margin-bottom: 0;">
                    <strong>Valuation (P/E):</strong> <b>N/A</b> for BMP, DNP, and TDH — no reference share
                    price or reliable share count is available in the source workbook.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # --------------------------------------------------------------------------
    # 4. Objective Financial Interpretation (Strengths & Weaknesses)
    # --------------------------------------------------------------------------
    st.markdown("#### 4. Objective Financial Interpretation — Strengths & Weaknesses")

    i1, i2, i3 = st.columns(3, gap="medium")
    with i1:
        st.markdown(
            f"""
            <div style="
                background-color: {COLORS['white']};
                border: 1px solid {COLORS['border_subtle']};
                border-top: 4px solid {COMPANY_COLORS['BMP']};
                border-radius: 14px;
                padding: 1.05rem 1.15rem;
                box-shadow: 0 4px 14px rgba(60, 65, 91, 0.06);
                font-size: 0.87rem;
                line-height: 1.58;
                height: 100%;
            ">
                <div style="font-size: 1.0rem; font-weight: 700; color: {COLORS['navy_blue']}; margin-bottom: 0.45rem;">
                    BMP — Profitability &amp; Balance-Sheet Quality Leader
                </div>
                <p style="margin-bottom: 0.5rem;">
                    <strong>Strengths:</strong> Leads 7 of 10 complete FY2025 metrics, delivering
                    superior Gross Margin (46.1%), Net Margin (22.3%), ROE (44.0%), and ROA (37.4%).
                    Maintains minimal debt (0.17x Liabilities/Equity) and strong liquidity (5.70x
                    Current Ratio), sustained into 9M 2026 (43.9% gross margin, 43.7% annualized ROE).
                </p>
                <p style="margin-bottom: 0;">
                    <strong>Weaknesses &amp; Caveats:</strong> Revenue CAGR (2021–2025) is modest at
                    4.9% (54.7% Net Income CAGR reflects recovery from a compressed 2021 profit base).
                    FCF is N/A after 2023 due to missing CAPEX inputs, and 9M 2026 OCF requires source
                    verification.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with i2:
        st.markdown(
            f"""
            <div style="
                background-color: {COLORS['white']};
                border: 1px solid {COLORS['border_subtle']};
                border-top: 4px solid {COMPANY_COLORS['DNP']};
                border-radius: 14px;
                padding: 1.05rem 1.15rem;
                box-shadow: 0 4px 14px rgba(60, 65, 91, 0.06);
                font-size: 0.87rem;
                line-height: 1.58;
                height: 100%;
            ">
                <div style="font-size: 1.0rem; font-weight: 700; color: {COLORS['navy_blue']}; margin-bottom: 0.45rem;">
                    DNP — Top-Line Scale &amp; Growth, High Leverage Risk
                </div>
                <p style="margin-bottom: 0.5rem;">
                    <strong>Strengths:</strong> Largest revenue scale (VND 9,504.30 bn in FY2025) and
                    highest 2021–2025 growth rates (11.1% Revenue CAGR; 82.0% Net Income CAGR from a
                    small VND 22.75 bn 2021 earnings base), with positive FY2025 operating cash flow
                    conversion (2.23x CFO/Net Income).
                </p>
                <p style="margin-bottom: 0;">
                    <strong>Weaknesses &amp; Risks:</strong> Highest headline growth does <i>not</i>
                    make DNP the best moderate-risk investment: net margin is thin (2.6%), ROE is
                    low (4.0%), leverage is elevated (2.00x Liabilities/Equity), FY2025 EBIT covers
                    only 0.54x of interest expense, and heavy CAPEX pushed FCF to –VND 842.04 bn.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with i3:
        st.markdown(
            f"""
            <div style="
                background-color: {COLORS['white']};
                border: 1px solid {COLORS['border_subtle']};
                border-top: 4px solid {COMPANY_COLORS['TDH']};
                border-radius: 14px;
                padding: 1.05rem 1.15rem;
                box-shadow: 0 4px 14px rgba(60, 65, 91, 0.06);
                font-size: 0.87rem;
                line-height: 1.58;
                height: 100%;
            ">
                <div style="font-size: 1.0rem; font-weight: 700; color: {COLORS['navy_blue']}; margin-bottom: 0.45rem;">
                    TDH — Contracting Revenue &amp; Thin Profitability
                </div>
                <p style="margin-bottom: 0.5rem;">
                    <strong>Strengths:</strong> Moderate balance-sheet leverage (0.76x Liabilities/Equity),
                    adequate current liquidity (2.08x Current Ratio), and positive FY2025 CFO/Net
                    Income (3.53x) alongside positive FCF (VND 24.73 bn).
                </p>
                <p style="margin-bottom: 0;">
                    <strong>Weaknesses &amp; Caveats:</strong> Smallest revenue base (VND 476.31 bn
                    in FY2025) with multi-year contraction (–14.6% Revenue CAGR and –15.3% Net Income
                    CAGR from 2021 to 2025, including a 2023 net loss), thin FY2025 margins (1.6% net
                    margin, 2.8% ROE), and unaudited/OCR-flagged source lines.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # --------------------------------------------------------------------------
    # 5. Workbook Caveats & Source Data Explorers (Notes & Caveats + Inputs)
    # --------------------------------------------------------------------------
    st.markdown("#### 5. Data Limitations & Methodology Caveats (`Notes & Caveats` Sheet)")

    limitations_lines = [
        line for line in notes_list if line.startswith("•") or line[:2] in {"1.", "2.", "3."}
    ]
    formatted_notes = "<br>".join(
        [
            f"<strong>{line}</strong>" if line[:2] in {"1.", "2.", "3."} else f"&nbsp;&nbsp;{line}"
            for line in limitations_lines
        ]
    )
    st.markdown(
        f"""
        <div style="
            background-color: {COLORS['bg_tint']};
            border: 1px solid {COLORS['border_subtle']};
            border-left: 5px solid {COLORS['terracotta']};
            border-radius: 12px;
            padding: 1.0rem 1.2rem;
            font-size: 0.85rem;
            line-height: 1.62;
            color: {COLORS['navy_blue']};
            margin-bottom: 0.85rem;
        ">
            {formatted_notes}
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.expander("Inspect Underlying Workbook Worksheets (`Inputs` & `Trends 2021-9M2026`)"):
        st.markdown("**Sheet: `Trends 2021-9M2026` (Standardized Multi-Year Ratios)**")
        trends_display = df_trends.copy()
        for col in ["2021", "2022", "2023", "2024", "2025", "9M 2026"]:
            trends_display[col] = trends_display[col].map(
                lambda x: "N/A" if pd.isna(x) else f"{float(x):,.4f}"
            )
        st.dataframe(trends_display, use_container_width=True, hide_index=True)

        st.markdown("**Sheet: `Inputs` (Raw Financial Statement Line Items in Full VND)**")
        inputs_display = df_inputs[["Ticker", "Item", "2021", "2022", "2023", "2024", "2025", "9M 2026"]].copy()
        for col in ["2021", "2022", "2023", "2024", "2025", "9M 2026"]:
            inputs_display[col] = inputs_display[col].map(
                lambda x: "N/A" if pd.isna(x) else f"{float(x):,.0f}"
            )
        st.dataframe(inputs_display, use_container_width=True, hide_index=True)
