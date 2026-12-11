"""Page 02 – MARKET & COMPANY ANALYSIS: 5Y market trends & fundamental screening."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from data_loader import load_five_year_history, load_fundamental_comparison
from portfolio_config import (
    APPROVED_WEIGHTS,
    ASSET_COLORS,
    ASSET_METADATA,
    COLORS,
    TICKERS,
    TRADING_DAYS_PER_YEAR,
    format_pct,
)
from ui_components import (
    apply_plotly_theme,
    render_kpi_card,
    render_section_header,
)


def render() -> None:
    """Render Page 02 – MARKET & COMPANY ANALYSIS."""
    render_section_header("02 – Market & Company Analysis")

    df_5y, meta_5y = load_five_year_history()
    fund_data = load_fundamental_comparison()

    # Apply sidebar date range filter stored in st.session_state
    date_range = st.session_state.get(
        "selected_date_range",
        (meta_5y["start_date"].date(), meta_5y["end_date"].date()),
    )
    start_dt = pd.to_datetime(date_range[0])
    end_dt = pd.to_datetime(date_range[1])

    df_filtered = df_5y[(df_5y["Date"] >= start_dt) & (df_5y["Date"] <= end_dt)].copy()
    if len(df_filtered) < 2:
        st.warning("Selected date range has fewer than 2 trading days. Showing full 5-year sample.")
        df_filtered = df_5y.copy()

    # Rebase selected window to 100 at window start for clean relative comparison
    for col_price, col_idx in [
        ("VN-Index", "VNIndex_100"),
        ("DHG", "DHG_100"),
        ("BMP", "BMP_100"),
        ("GMD", "GMD_100"),
    ]:
        base_val = float(df_filtered[col_price].iloc[0])
        df_filtered[col_idx] = (df_filtered[col_price] / base_val) * 100.0

    # Summary KPI cards for the 3 portfolio equities and VN-Index over the selected window
    kpi_cols = st.columns(4, gap="medium")
    for idx, symbol in enumerate(["DHG", "BMP", "GMD", "VN-Index"]):
        ret_col = "r_VNIndex" if symbol == "VN-Index" else f"r_{symbol}"
        idx_col = "VNIndex_100" if symbol == "VN-Index" else f"{symbol}_100"
        cum_ret = (float(df_filtered[idx_col].iloc[-1]) / 100.0) - 1.0
        ann_vol = float(df_filtered[ret_col].dropna().std(ddof=1)) * (TRADING_DAYS_PER_YEAR ** 0.5)
        subtitle = (
            f"Approved Weight: {format_pct(APPROVED_WEIGHTS[symbol])} | Ann. Vol: {format_pct(ann_vol)}"
            if symbol in APPROVED_WEIGHTS
            else f"Benchmark Index | Ann. Vol: {format_pct(ann_vol)}"
        )
        variant = "sage" if cum_ret >= 0 else ""
        with kpi_cols[idx]:
            render_kpi_card(
                label=f"{symbol} Cumulative Return",
                value=f"{cum_ret * 100:+.1f}%",
                subtext=subtitle,
                variant=variant,
            )

    # Normalized Price Performance Chart (Base 100)
    render_section_header(
        f"Normalized Price Performance (Base 100: {df_filtered['Date'].min().strftime('%d/%m/%Y')} – "
        f"{df_filtered['Date'].max().strftime('%d/%m/%Y')})"
    )

    fig_norm = go.Figure()
    for series_name, col_name, dash_style, width in [
        ("DHG (58.7%)", "DHG_100", "solid", 2.4),
        ("BMP (23.2%)", "BMP_100", "solid", 2.4),
        ("GMD (18.1%)", "GMD_100", "solid", 2.4),
        ("VN-Index (Benchmark)", "VNIndex_100", "dot", 2.0),
    ]:
        ticker_key = series_name.split(" ")[0]
        fig_norm.add_trace(
            go.Scatter(
                x=df_filtered["Date"],
                y=df_filtered[col_name],
                mode="lines",
                name=series_name,
                line=dict(
                    color=ASSET_COLORS.get(ticker_key, COLORS["navy_blue"]),
                    width=width,
                    dash=dash_style,
                ),
            )
        )
    apply_plotly_theme(fig_norm, title="Rebased Cumulative Price Trajectory (Base = 100)", height=400)
    fig_norm.update_yaxes(title_text="Index Level (Base 100)")
    st.plotly_chart(fig_norm, use_container_width=True)

    # Individual Stock Risk-Return Summary Table over Selected Window
    render_section_header("Selected Period Asset Return & Volatility Summary")
    asset_rows = []
    for t in TICKERS:
        r_series = df_filtered[f"r_{t}"].dropna()
        ann_ret = (1.0 + float(r_series.mean())) ** TRADING_DAYS_PER_YEAR - 1.0
        ann_vol = float(r_series.std(ddof=1)) * (TRADING_DAYS_PER_YEAR ** 0.5)
        cum_ret = (float(df_filtered[f"{t}_100"].iloc[-1]) / 100.0) - 1.0
        asset_rows.append(
            {
                "Ticker": t,
                "Company": ASSET_METADATA[t]["name"],
                "Sector": ASSET_METADATA[t]["sector"],
                "Approved Weight": format_pct(APPROVED_WEIGHTS[t]),
                "Start Price (kVND)": f"{df_filtered[t].iloc[0]:,.2f}",
                "End Price (kVND)": f"{df_filtered[t].iloc[-1]:,.2f}",
                "Window Cumulative Return": f"{cum_ret * 100:+.1f}%",
                "Annualized Return": format_pct(ann_ret),
                "Annualized Volatility": format_pct(ann_vol),
            }
        )
    st.dataframe(pd.DataFrame(asset_rows), use_container_width=True, hide_index=True)

    # Fundamental Peer Screening Context (BMP vs. DNP & TDH from BMP_DNP_TDH_Comparison.xlsx)
    render_section_header("Fundamental Sector Screening: BMP vs. Plastics & Construction Peers (DNP, TDH)")
    st.caption(
        f"Source: {fund_data['source_file']} — Multi-year fundamental comparison used during "
        "company selection to validate Binh Minh Plastics (BMP) over sector peers DNP and TDH."
    )

    df_main = fund_data["df_main"]
    display_cols = [
        "Group",
        "Metric",
        "Better_When",
        "BMP_FY2025",
        "DNP_FY2025",
        "TDH_FY2025",
        "FY2025_Leader",
    ]
    st.dataframe(df_main[display_cols], use_container_width=True, hide_index=True)

    with st.expander("View Multi-Year Trend Data (2021 – 9M 2026) & Audit Caveats"):
        st.dataframe(fund_data["df_trends"], use_container_width=True, hide_index=True)
        for note in fund_data["notes"]:
            if note.startswith("•"):
                st.markdown(note)
