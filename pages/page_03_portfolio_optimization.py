"""Page 03 – PORTFOLIO OPTIMIZATION: Markowitz efficient frontier & approved portfolio positioning."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from data_loader import load_markowitz_frontier
from portfolio_config import (
    APPROVED_ALLOCATION_VND,
    APPROVED_WEIGHTS,
    ASSET_COLORS,
    COLORS,
    HORIZON_YEARS,
    INITIAL_CAPITAL_VND,
    TARGET_ANNUAL_RETURN,
    TICKERS,
    format_pct,
    format_vnd,
    format_vnd_bn,
)
from ui_components import (
    apply_plotly_theme,
    render_approved_allocation_strip,
    render_kpi_card,
    render_section_header,
)


def render() -> None:
    """Render Page 03 – PORTFOLIO OPTIMIZATION."""
    render_section_header("03 – Markowitz Portfolio Optimization & Present Value Analysis")
    render_approved_allocation_strip()

    mk_data = load_markowitz_frontier()
    df_sim = mk_data["df_sim"]
    app_m = mk_data["approved_metrics"]
    min_var = mk_data["min_var_ref"]
    max_sharpe = mk_data["max_sharpe_ref"]

    # Top KPI cards highlighting Approved Portfolio metrics on the Markowitz Frontier
    c1, c2, c3, c4 = st.columns(4, gap="medium")
    with c1:
        render_kpi_card(
            "Approved Portfolio E(R)",
            format_pct(app_m["Expected_Return"]),
            f"Exceeds {format_pct(TARGET_ANNUAL_RETURN)} Target Hurdle",
            "sage",
        )
    with c2:
        render_kpi_card(
            "Approved Portfolio Volatility",
            format_pct(app_m["Volatility"]),
            "Annualized Std. Dev. (252d)",
            "navy",
        )
    with c3:
        render_kpi_card(
            "5-Year Present Value @ 11%",
            f"VND {app_m['PV_at_11pct_Bn']:.3f}B",
            f"On VND {INITIAL_CAPITAL_VND / 1e9:.1f}B Initial Capital",
            "",
        )
    with c4:
        render_kpi_card(
            "Frontier Sharpe Proxy",
            f"{app_m['Sharpe_Proxy']:.3f}",
            f"Frontier Sample: {len(df_sim):,} Portfolios",
            "sage",
        )

    # Efficient Frontier Scatter Plot: Approved Portfolio clearly highlighted vs. simulated cloud
    render_section_header("Mean-Variance Efficient Frontier (1,430 Simulated Portfolios vs. Approved Mandate)")

    fig_ef = go.Figure()

    # Simulated portfolio cloud colored by PV at 11%
    fig_ef.add_trace(
        go.Scatter(
            x=df_sim["Volatility"] * 100.0,
            y=df_sim["Expected_Return"] * 100.0,
            mode="markers",
            name="Simulated Frontier Cloud",
            marker=dict(
                size=6,
                color=df_sim["PV_at_11pct_Bn"],
                colorscale=[[0.0, COLORS["soft_peach"]], [0.5, COLORS["sage_green"]], [1.0, COLORS["navy_blue"]]],
                colorbar=dict(title="PV @ 11%<br>(VND Bn)"),
                opacity=0.68,
            ),
            customdata=df_sim[["Weight_DHG", "Weight_BMP", "Weight_GMD", "PV_at_11pct_Bn"]].to_numpy(),
            hovertemplate=(
                "<b>Simulated Portfolio</b><br>"
                "Volatility: %{x:.1f}%<br>"
                "Expected Return: %{y:.1f}%<br>"
                "DHG: %{customdata[0]:.1%} | BMP: %{customdata[1]:.1%} | GMD: %{customdata[2]:.1%}<br>"
                "5Y PV @ 11%: VND %{customdata[3]:.3f}B<extra></extra>"
            ),
        )
    )

    # Reference Minimum Variance Portfolio (displayed separately, never replacing Approved Weights)
    fig_ef.add_trace(
        go.Scatter(
            x=[min_var["Volatility"] * 100.0],
            y=[min_var["Expected_Return"] * 100.0],
            mode="markers+text",
            name="Min-Variance Reference",
            text=["Min-Var Ref"],
            textposition="bottom center",
            marker=dict(size=13, color=COLORS["sage_green"], symbol="diamond", line=dict(width=1.5, color=COLORS["navy_blue"])),
            hovertemplate=(
                "<b>Min-Variance Reference (Unconstrained)</b><br>"
                "Volatility: %{x:.1f}% | E(R): %{y:.1f}%<br>"
                f"DHG: {format_pct(min_var['Weight_DHG'])} | "
                f"BMP: {format_pct(min_var['Weight_BMP'])} | "
                f"GMD: {format_pct(min_var['Weight_GMD'])}<extra></extra>"
            ),
        )
    )

    # Reference Max Sharpe Portfolio (displayed separately)
    fig_ef.add_trace(
        go.Scatter(
            x=[max_sharpe["Volatility"] * 100.0],
            y=[max_sharpe["Expected_Return"] * 100.0],
            mode="markers+text",
            name="Max-Sharpe Reference",
            text=["Max-Sharpe Ref"],
            textposition="top center",
            marker=dict(size=13, color=COLORS["navy_blue"], symbol="triangle-up", line=dict(width=1.5, color=COLORS["white"])),
            hovertemplate=(
                "<b>Max-Sharpe Reference (Unconstrained)</b><br>"
                "Volatility: %{x:.1f}% | E(R): %{y:.1f}%<br>"
                f"DHG: {format_pct(max_sharpe['Weight_DHG'])} | "
                f"BMP: {format_pct(max_sharpe['Weight_BMP'])} | "
                f"GMD: {format_pct(max_sharpe['Weight_GMD'])}<extra></extra>"
            ),
        )
    )

    # Approved Mandate Portfolio (58.7% DHG / 23.2% BMP / 18.1% GMD)
    fig_ef.add_trace(
        go.Scatter(
            x=[app_m["Volatility"] * 100.0],
            y=[app_m["Expected_Return"] * 100.0],
            mode="markers+text",
            name="Approved Mandate (58.7% / 23.2% / 18.1%)",
            text=["Approved Portfolio"],
            textposition="top left",
            marker=dict(
                size=16,
                color=COLORS["terracotta"],
                symbol="star",
                line=dict(width=1.8, color=COLORS["navy_blue"]),
            ),
            hovertemplate=(
                "<b>Approved Mandate Portfolio</b><br>"
                "Volatility: %{x:.1f}% | E(R): %{y:.1f}%<br>"
                "DHG: 58.7% | BMP: 23.2% | GMD: 18.1%<br>"
                f"5Y PV @ 11%: VND {app_m['PV_at_11pct_Bn']:.3f}B<extra></extra>"
            ),
        )
    )

    apply_plotly_theme(
        fig_ef,
        title="Risk-Return Trade-Off: Approved Portfolio vs. Unconstrained Frontier Candidates",
        height=440,
    )
    fig_ef.update_layout(hovermode="closest")
    fig_ef.update_xaxes(title_text="Annualized Portfolio Volatility (%)")
    fig_ef.update_yaxes(title_text="Expected Annualized Return (%)")
    st.plotly_chart(fig_ef, use_container_width=True)

    # Side-by-Side Governance Comparison Table (Approved Default vs. Frontier Reference Points)
    render_section_header("Portfolio Weights Comparison: Approved Default vs. Frontier Reference Points")
    st.caption(
        "Governance Rule: Approved portfolio weights (58.7% / 23.2% / 18.1%) remain locked as the "
        "default mandate across all performance and risk pages. Unconstrained frontier extremes are shown "
        "strictly for analytical benchmarking."
    )

    comp_df = pd.DataFrame(
        [
            {
                "Portfolio Strategy": "Approved Mandate Portfolio (Default)",
                "DHG Weight": format_pct(APPROVED_WEIGHTS["DHG"]),
                "BMP Weight": format_pct(APPROVED_WEIGHTS["BMP"]),
                "GMD Weight": format_pct(APPROVED_WEIGHTS["GMD"]),
                "Total": "100.0%",
                "Expected Return": format_pct(app_m["Expected_Return"]),
                "Annualized Volatility": format_pct(app_m["Volatility"]),
                "Sharpe Proxy": f"{app_m['Sharpe_Proxy']:.3f}",
                f"{HORIZON_YEARS}Y PV @ 11%": f"VND {app_m['PV_at_11pct_Bn']:.3f}B",
            },
            {
                "Portfolio Strategy": "Frontier Minimum-Variance Reference",
                "DHG Weight": format_pct(min_var["Weight_DHG"]),
                "BMP Weight": format_pct(min_var["Weight_BMP"]),
                "GMD Weight": format_pct(min_var["Weight_GMD"]),
                "Total": "100.0%",
                "Expected Return": format_pct(min_var["Expected_Return"]),
                "Annualized Volatility": format_pct(min_var["Volatility"]),
                "Sharpe Proxy": f"{min_var['Sharpe_Proxy']:.3f}",
                f"{HORIZON_YEARS}Y PV @ 11%": f"VND {min_var['PV_at_11pct_Bn']:.3f}B",
            },
            {
                "Portfolio Strategy": "Frontier Maximum-Sharpe Reference",
                "DHG Weight": format_pct(max_sharpe["Weight_DHG"]),
                "BMP Weight": format_pct(max_sharpe["Weight_BMP"]),
                "GMD Weight": format_pct(max_sharpe["Weight_GMD"]),
                "Total": "100.0%",
                "Expected Return": format_pct(max_sharpe["Expected_Return"]),
                "Annualized Volatility": format_pct(max_sharpe["Volatility"]),
                "Sharpe Proxy": f"{max_sharpe['Sharpe_Proxy']:.3f}",
                f"{HORIZON_YEARS}Y PV @ 11%": f"VND {max_sharpe['PV_at_11pct_Bn']:.3f}B",
            },
        ]
    )
    st.dataframe(comp_df, use_container_width=True, hide_index=True)

    # Individual Asset Inputs Used in Markowitz Optimization
    render_section_header("Individual Asset Return & Approved Capital Inputs")
    asset_inputs = pd.DataFrame(
        [
            {
                "Ticker": t,
                "Approved Weight": format_pct(APPROVED_WEIGHTS[t]),
                "Approved Capital": format_vnd(APPROVED_ALLOCATION_VND[t]),
                "Approved Capital (Bn)": format_vnd_bn(APPROVED_ALLOCATION_VND[t]),
                "Historical Annualized E(R)": format_pct(mk_data["asset_expected_returns"][t]),
            }
            for t in TICKERS
        ]
    )
    st.dataframe(asset_inputs, use_container_width=True, hide_index=True)
