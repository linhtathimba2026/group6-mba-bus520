"""Section 03 – Portfolio Optimization, Markowitz Efficient Frontier & Historical Comparison."""

from datetime import date
from typing import Dict, Tuple
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from data_loader import (
    APPROVED_WEIGHTS,
    HORIZON_YEARS,
    INITIAL_CAPITAL_VND,
    RISK_FREE_RATE_ANNUAL,
    TARGET_ANNUAL_RETURN,
    TICKERS,
    TRADING_DAYS_PER_YEAR,
    compute_portfolio_markowitz_pv,
    load_markowitz_frontier,
    load_markowitz_historical_prices,
)

ASSET_COLORS: Dict[str, str] = {
    "DHG": "#1B4F72",
    "BMP": "#E65100",
    "GMD": "#16A085",
    "Portfolio": "#7D3C98",
}


def _inject_section03_date_input_css() -> None:
    """Ensure st.date_input renders crisp dark text on white background with dark grey icon."""
    st.markdown(
        """
        <style>
        /* Scoped styling strictly for st.date_input in Section 03 */
        [data-testid="stMain"] [data-testid="stDateInput"] [data-testid="stWidgetLabel"],
        [data-testid="stMain"] [data-testid="stDateInput"] [data-testid="stWidgetLabel"] p,
        [data-testid="stMain"] [data-testid="stDateInput"] label,
        [data-testid="stMain"] [data-testid="stDateInput"] label p {
            color: #1E293B !important;
            font-weight: 600 !important;
        }

        [data-testid="stDateInput"] [data-baseweb="input"],
        [data-testid="stDateInput"] [data-baseweb="base-input"],
        [data-testid="stDateInput"] > div > div {
            background-color: #FFFFFF !important;
            border: 1px solid #D1D5DB !important;
            border-radius: 8px !important;
            box-shadow: none !important;
        }

        [data-testid="stDateInput"] [data-baseweb="input"]:hover,
        [data-testid="stDateInput"] [data-baseweb="base-input"]:hover {
            border-color: #9CA3AF !important;
        }

        [data-testid="stDateInput"] [data-baseweb="input"]:focus-within,
        [data-testid="stDateInput"] [data-baseweb="base-input"]:focus-within {
            border-color: #E65100 !important;
            box-shadow: 0 0 0 2px rgba(230, 81, 0, 0.16) !important;
        }

        [data-testid="stDateInput"] [data-baseweb="input"] input,
        [data-testid="stDateInput"] [data-baseweb="base-input"] input,
        [data-testid="stDateInput"] input {
            background-color: #FFFFFF !important;
            color: #252525 !important;
            -webkit-text-fill-color: #252525 !important;
            caret-color: #252525 !important;
            color-scheme: light !important;
            font-weight: 500 !important;
        }

        [data-testid="stDateInput"] input::placeholder,
        [data-testid="stDateInput"] input::-webkit-input-placeholder {
            color: #6B7280 !important;
            -webkit-text-fill-color: #6B7280 !important;
            opacity: 1 !important;
        }

        [data-testid="stDateInput"] [data-baseweb="input"] svg,
        [data-testid="stDateInput"] [data-baseweb="base-input"] svg,
        [data-testid="stDateInput"] svg,
        [data-testid="stDateInput"] svg path {
            color: #4B5563 !important;
            fill: #4B5563 !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _resolve_historical_window(
    df_prices: pd.DataFrame, period_choice: str
) -> Tuple[pd.Timestamp, pd.Timestamp]:
    """Resolve start and end dates for the Historical Stock Price Comparison tab only."""
    min_dt = pd.Timestamp(df_prices["Date"].min()).normalize()
    max_dt = pd.Timestamp(df_prices["Date"].max()).normalize()

    offset_map = {
        "5 Years": pd.DateOffset(years=5),
        "3 Years": pd.DateOffset(years=3),
        "1 Year": pd.DateOffset(years=1),
        "6 Months": pd.DateOffset(months=6),
        "1 Month": pd.DateOffset(months=1),
    }

    if period_choice in offset_map:
        start_dt = max(min_dt, max_dt - offset_map[period_choice])
        return start_dt, max_dt

    # Custom Date Range
    default_start = max(min_dt, max_dt - pd.DateOffset(years=1))
    picked = st.date_input(
        "Historical Date Range",
        value=(default_start.date(), max_dt.date()),
        min_value=min_dt.date(),
        max_value=max_dt.date(),
        key="sec03_custom_hist_date_range",
        help="Select start and end dates to inspect historical prices and realized period performance.",
    )

    if isinstance(picked, (tuple, list)):
        if len(picked) == 2:
            s_raw, e_raw = picked[0], picked[1]
        elif len(picked) == 1:
            s_raw = e_raw = picked[0]
        else:
            s_raw, e_raw = default_start.date(), max_dt.date()
    elif isinstance(picked, date):
        s_raw = e_raw = picked
    else:
        s_raw, e_raw = default_start.date(), max_dt.date()

    start_dt = max(min_dt, pd.Timestamp(s_raw).normalize())
    end_dt = min(max_dt, pd.Timestamp(e_raw).normalize())
    if start_dt > end_dt:
        start_dt, end_dt = end_dt, start_dt
    return start_dt, end_dt


def _compute_period_historical_stats(
    df_slice: pd.DataFrame, weights: Dict[str, float]
) -> pd.DataFrame:
    """Compute realized return and volatility metrics for the selected historical sub-period."""
    rows = []
    returns_df = pd.DataFrame(index=df_slice.index)
    for t in TICKERS:
        returns_df[t] = df_slice[t].pct_change()

    valid_rets = returns_df.dropna().copy()
    valid_rets["Portfolio"] = sum(weights[t] * valid_rets[t] for t in TICKERS)

    series_order = TICKERS + ["Portfolio"]
    for name in series_order:
        r_ser = valid_rets[name]
        n_obs = int(len(r_ser))
        if n_obs >= 1:
            cum_ret = float((1.0 + r_ser).prod() - 1.0)
            avg_daily = float(r_ser.mean())
            ann_ret = float((1.0 + avg_daily) ** TRADING_DAYS_PER_YEAR - 1.0)
            daily_vol = float(r_ser.std(ddof=1)) if n_obs > 1 else 0.0
            ann_vol = float(daily_vol * np.sqrt(TRADING_DAYS_PER_YEAR))
        else:
            cum_ret = ann_ret = daily_vol = ann_vol = np.nan

        if name in TICKERS:
            start_px = float(df_slice[name].iloc[0])
            end_px = float(df_slice[name].iloc[-1])
            weight_str = f"{weights[name] * 100.0:.1f}%"
            px_start_str = f"{start_px:,.0f}"
            px_end_str = f"{end_px:,.0f}"
        else:
            weight_str = "100.0%"
            px_start_str = "100.0 (Base)"
            px_end_str = f"{100.0 * (1.0 + cum_ret):.2f}" if pd.notna(cum_ret) else "N/A"

        rows.append(
            {
                "Asset / Portfolio": (
                    f"{name} (Approved Portfolio)" if name == "Portfolio" else name
                ),
                "Approved Weight": weight_str,
                "Start Price (VND)": px_start_str,
                "End Price (VND)": px_end_str,
                "Period Cumulative Return": (
                    f"{cum_ret:+.2%}" if pd.notna(cum_ret) else "N/A"
                ),
                "Annualized Return (Period)": (
                    f"{ann_ret:+.2%}" if pd.notna(ann_ret) else "N/A"
                ),
                "Annualized Volatility (Period)": (
                    f"{ann_vol:.2%}" if pd.notna(ann_vol) else "N/A"
                ),
                "Trading Days": n_obs,
            }
        )

    return pd.DataFrame(rows)


def _render_markowitz_frontier_tab(mk_bundle: dict) -> None:
    """Render invariant Original Markowitz Benchmark & Efficient Frontier optimization."""
    mu_vec: np.ndarray = mk_bundle["mu_vec"]
    cov_mat: np.ndarray = mk_bundle["cov_mat"]
    df_sim: pd.DataFrame = mk_bundle["df_sim"]
    df_ef: pd.DataFrame = mk_bundle["df_ef"]
    orig_weights: Dict[str, float] = mk_bundle["orig_weights"]
    init_cap_bn: float = mk_bundle["initial_capital_bn"]
    horizon_yrs: int = mk_bundle["horizon_years"]
    disc_rate: float = mk_bundle["discount_rate"]

    # Locked Original Markowitz Benchmark results (strictly independent of historical tab filters)
    bench = compute_portfolio_markowitz_pv(
        weights=orig_weights,
        mu_vec=mu_vec,
        cov_mat=cov_mat,
        initial_capital_bn=init_cap_bn,
        horizon_years=horizon_yrs,
        discount_rate=disc_rate,
    )
    bench_sharpe = (bench["Expected_Return"] - RISK_FREE_RATE_ANNUAL) / bench["Volatility"]

    st.subheader("Original Markowitz Benchmark Results (Locked Workbook Baseline)")
    st.caption(
        f"Source: `{mk_bundle['source_file']}` • Sheet `{mk_bundle['sheet_name']}` • "
        f"Approved Weights: DHG {orig_weights['DHG']*100:.1f}%, "
        f"BMP {orig_weights['BMP']*100:.1f}%, GMD {orig_weights['GMD']*100:.1f}% • "
        f"Capital: VND {init_cap_bn:,.2f} bn • Horizon: {horizon_yrs} Years • Discount Rate: {disc_rate:.1%}"
    )

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Expected Annual Return", f"{bench['Expected_Return']:.2%}")
    k2.metric("Annualized Volatility", f"{bench['Volatility']:.2%}")
    k3.metric("Sharpe Ratio (Rf=5.5%)", f"{bench_sharpe:.2f}")
    k4.metric(f"Projected Year-{horizon_yrs} Value", f"VND {bench['Projected_Value_Yr5_Bn']:,.2f} bn")
    k5.metric(f"Present Value @ {disc_rate:.0%}", f"VND {bench['Present_Value_Bn']:,.2f} bn")

    # Identify GMVP and Max-Sharpe points on the analytical Efficient Frontier
    gmvp_row = df_ef.loc[df_ef["Volatility"].idxmin()]
    ef_sharpes = (df_ef["Expected_Return"] - RISK_FREE_RATE_ANNUAL) / df_ef["Volatility"]
    max_sharpe_row = df_ef.loc[ef_sharpes.idxmax()]

    # Interactive What-If Allocation Simulator (compares against invariant Original Benchmark)
    with st.expander("Interactive Allocation What-If Explorer (Compare vs. Original Benchmark)", expanded=False):
        c1, c2, c3 = st.columns(3)
        w_dhg_raw = c1.slider(
            "DHG Weight (%)",
            min_value=0.0,
            max_value=100.0,
            value=round(orig_weights["DHG"] * 100.0, 1),
            step=0.5,
            key="sec03_sim_w_dhg",
        )
        w_bmp_raw = c2.slider(
            "BMP Weight (%)",
            min_value=0.0,
            max_value=100.0,
            value=round(orig_weights["BMP"] * 100.0, 1),
            step=0.5,
            key="sec03_sim_w_bmp",
        )
        w_gmd_raw = c3.slider(
            "GMD Weight (%)",
            min_value=0.0,
            max_value=100.0,
            value=round(orig_weights["GMD"] * 100.0, 1),
            step=0.5,
            key="sec03_sim_w_gmd",
        )
        total_raw = w_dhg_raw + w_bmp_raw + w_gmd_raw
        if total_raw <= 0:
            sim_weights = dict(orig_weights)
        else:
            sim_weights = {
                "DHG": w_dhg_raw / total_raw,
                "BMP": w_bmp_raw / total_raw,
                "GMD": w_gmd_raw / total_raw,
            }
        sim_res = compute_portfolio_markowitz_pv(
            weights=sim_weights,
            mu_vec=mu_vec,
            cov_mat=cov_mat,
            initial_capital_bn=init_cap_bn,
            horizon_years=horizon_yrs,
            discount_rate=disc_rate,
        )
        st.caption(
            f"Normalized What-If Weights: DHG {sim_weights['DHG']:.1%} | "
            f"BMP {sim_weights['BMP']:.1%} | GMD {sim_weights['GMD']:.1%}"
        )
        sc1, sc2, sc3, sc4 = st.columns(4)
        sc1.metric(
            "Simulated Return",
            f"{sim_res['Expected_Return']:.2%}",
            delta=f"{(sim_res['Expected_Return'] - bench['Expected_Return'])*100:+.2f} pp",
        )
        sc2.metric(
            "Simulated Volatility",
            f"{sim_res['Volatility']:.2%}",
            delta=f"{(sim_res['Volatility'] - bench['Volatility'])*100:+.2f} pp",
            delta_color="inverse",
        )
        sc3.metric(
            f"Simulated Year-{horizon_yrs} FV",
            f"VND {sim_res['Projected_Value_Yr5_Bn']:,.2f} bn",
            delta=f"{sim_res['Projected_Value_Yr5_Bn'] - bench['Projected_Value_Yr5_Bn']:+.2f} bn",
        )
        sc4.metric(
            f"Simulated PV @ {disc_rate:.0%}",
            f"VND {sim_res['Present_Value_Bn']:,.2f} bn",
            delta=f"{sim_res['Present_Value_Bn'] - bench['Present_Value_Bn']:+.2f} bn",
        )

    # Efficient Frontier Plotly Figure
    fig = go.Figure()

    if not df_sim.empty:
        fig.add_trace(
            go.Scatter(
                x=df_sim["Volatility"] * 100.0,
                y=df_sim["Expected_Return"] * 100.0,
                mode="markers",
                name="Monte Carlo Portfolios (Workbook)",
                marker=dict(
                    size=6,
                    color=df_sim["Present_Value_Bn"],
                    colorscale="YlOrRd",
                    showscale=True,
                    colorbar=dict(title="PV @ 11%<br>(VND bn)"),
                    opacity=0.68,
                ),
                customdata=np.stack(
                    [
                        df_sim["w_DHG"] * 100.0,
                        df_sim["w_BMP"] * 100.0,
                        df_sim["w_GMD"] * 100.0,
                        df_sim["Present_Value_Bn"],
                    ],
                    axis=-1,
                ),
                hovertemplate=(
                    "<b>Simulated Portfolio</b><br>"
                    "Volatility: %{x:.2f}%<br>"
                    "Expected Return: %{y:.2f}%<br>"
                    "Weights (DHG/BMP/GMD): %{customdata[0]:.1f}% / %{customdata[1]:.1f}% / %{customdata[2]:.1f}%<br>"
                    "PV @ 11%: VND %{customdata[3]:.2f} bn<extra></extra>"
                ),
            )
        )

    fig.add_trace(
        go.Scatter(
            x=df_ef["Volatility"] * 100.0,
            y=df_ef["Expected_Return"] * 100.0,
            mode="lines",
            name="Markowitz Efficient Frontier",
            line=dict(color="#1B4F72", width=3),
            customdata=np.stack(
                [
                    df_ef["w_DHG"] * 100.0,
                    df_ef["w_BMP"] * 100.0,
                    df_ef["w_GMD"] * 100.0,
                ],
                axis=-1,
            ),
            hovertemplate=(
                "<b>Efficient Frontier</b><br>"
                "Volatility: %{x:.2f}%<br>"
                "Expected Return: %{y:.2f}%<br>"
                "Weights (DHG/BMP/GMD): %{customdata[0]:.1f}% / %{customdata[1]:.1f}% / %{customdata[2]:.1f}%<extra></extra>"
            ),
        )
    )

    # Individual Assets
    for idx, t in enumerate(TICKERS):
        asset_ret = float(mu_vec[idx]) * 100.0
        asset_vol = float(np.sqrt(cov_mat[idx, idx])) * 100.0
        fig.add_trace(
            go.Scatter(
                x=[asset_vol],
                y=[asset_ret],
                mode="markers+text",
                name=f"{t} (100%)",
                text=[t],
                textposition="top center",
                marker=dict(size=12, color=ASSET_COLORS[t], symbol="diamond"),
                hovertemplate=(
                    f"<b>{t} (Single Asset)</b><br>"
                    f"Volatility: {asset_vol:.2f}%<br>"
                    f"Expected Return: {asset_ret:.2f}%<extra></extra>"
                ),
            )
        )

    # GMVP Marker
    fig.add_trace(
        go.Scatter(
            x=[float(gmvp_row["Volatility"]) * 100.0],
            y=[float(gmvp_row["Expected_Return"]) * 100.0],
            mode="markers",
            name="Global Minimum Variance (GMVP)",
            marker=dict(size=13, color="#117864", symbol="square", line=dict(width=1.5, color="#FFFFFF")),
            hovertemplate=(
                "<b>Global Minimum Variance Portfolio</b><br>"
                f"Volatility: {float(gmvp_row['Volatility'])*100:.2f}%<br>"
                f"Expected Return: {float(gmvp_row['Expected_Return'])*100:.2f}%<br>"
                f"Weights: DHG {float(gmvp_row['w_DHG'])*100:.1f}%, "
                f"BMP {float(gmvp_row['w_BMP'])*100:.1f}%, GMD {float(gmvp_row['w_GMD'])*100:.1f}%<extra></extra>"
            ),
        )
    )

    # Original Approved Benchmark Portfolio Marker
    fig.add_trace(
        go.Scatter(
            x=[bench["Volatility"] * 100.0],
            y=[bench["Expected_Return"] * 100.0],
            mode="markers+text",
            name="Approved Benchmark Portfolio",
            text=["Approved Portfolio"],
            textposition="bottom right",
            marker=dict(
                size=16,
                color="#E65100",
                symbol="star",
                line=dict(width=1.5, color="#FFFFFF"),
            ),
            hovertemplate=(
                "<b>Approved Benchmark Portfolio</b><br>"
                f"Volatility: {bench['Volatility']*100:.2f}%<br>"
                f"Expected Return: {bench['Expected_Return']*100:.2f}%<br>"
                f"PV @ {disc_rate:.0%}: VND {bench['Present_Value_Bn']:.2f} bn<extra></extra>"
            ),
        )
    )

    fig.update_layout(
        title="Markowitz Mean-Variance Efficient Frontier (DHG • BMP • GMD)",
        xaxis_title="Annualized Portfolio Volatility (%)",
        yaxis_title="Annualized Expected Return (%)",
        template="plotly_white",
        height=520,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0.0),
        margin=dict(l=40, r=40, t=80, b=40),
    )
    st.plotly_chart(fig, use_container_width=True)

    # Benchmark Comparison Summary Table
    gmvp_res = compute_portfolio_markowitz_pv(
        weights={
            "DHG": float(gmvp_row["w_DHG"]),
            "BMP": float(gmvp_row["w_BMP"]),
            "GMD": float(gmvp_row["w_GMD"]),
        },
        mu_vec=mu_vec,
        cov_mat=cov_mat,
        initial_capital_bn=init_cap_bn,
        horizon_years=horizon_yrs,
        discount_rate=disc_rate,
    )
    ms_res = compute_portfolio_markowitz_pv(
        weights={
            "DHG": float(max_sharpe_row["w_DHG"]),
            "BMP": float(max_sharpe_row["w_BMP"]),
            "GMD": float(max_sharpe_row["w_GMD"]),
        },
        mu_vec=mu_vec,
        cov_mat=cov_mat,
        initial_capital_bn=init_cap_bn,
        horizon_years=horizon_yrs,
        discount_rate=disc_rate,
    )

    summary_df = pd.DataFrame(
        [
            {
                "Portfolio Strategy": "Approved Benchmark Portfolio (Group 6)",
                "DHG": f"{orig_weights['DHG']*100:.1f}%",
                "BMP": f"{orig_weights['BMP']*100:.1f}%",
                "GMD": f"{orig_weights['GMD']*100:.1f}%",
                "Expected Return": f"{bench['Expected_Return']:.2%}",
                "Volatility": f"{bench['Volatility']:.2%}",
                "Sharpe Ratio": f"{bench_sharpe:.2f}",
                f"Year-{horizon_yrs} FV (VND bn)": f"{bench['Projected_Value_Yr5_Bn']:,.2f}",
                f"PV @ {disc_rate:.0%} (VND bn)": f"{bench['Present_Value_Bn']:,.2f}",
            },
            {
                "Portfolio Strategy": "Global Minimum Variance (GMVP)",
                "DHG": f"{float(gmvp_row['w_DHG'])*100:.1f}%",
                "BMP": f"{float(gmvp_row['w_BMP'])*100:.1f}%",
                "GMD": f"{float(gmvp_row['w_GMD'])*100:.1f}%",
                "Expected Return": f"{gmvp_res['Expected_Return']:.2%}",
                "Volatility": f"{gmvp_res['Volatility']:.2%}",
                "Sharpe Ratio": f"{(gmvp_res['Expected_Return'] - RISK_FREE_RATE_ANNUAL)/gmvp_res['Volatility']:.2f}",
                f"Year-{horizon_yrs} FV (VND bn)": f"{gmvp_res['Projected_Value_Yr5_Bn']:,.2f}",
                f"PV @ {disc_rate:.0%} (VND bn)": f"{gmvp_res['Present_Value_Bn']:,.2f}",
            },
            {
                "Portfolio Strategy": "Maximum Sharpe Frontier Portfolio",
                "DHG": f"{float(max_sharpe_row['w_DHG'])*100:.1f}%",
                "BMP": f"{float(max_sharpe_row['w_BMP'])*100:.1f}%",
                "GMD": f"{float(max_sharpe_row['w_GMD'])*100:.1f}%",
                "Expected Return": f"{ms_res['Expected_Return']:.2%}",
                "Volatility": f"{ms_res['Volatility']:.2%}",
                "Sharpe Ratio": f"{(ms_res['Expected_Return'] - RISK_FREE_RATE_ANNUAL)/ms_res['Volatility']:.2f}",
                f"Year-{horizon_yrs} FV (VND bn)": f"{ms_res['Projected_Value_Yr5_Bn']:,.2f}",
                f"PV @ {disc_rate:.0%} (VND bn)": f"{ms_res['Present_Value_Bn']:,.2f}",
            },
        ]
    )
    st.dataframe(summary_df, use_container_width=True, hide_index=True)


def _render_historical_price_comparison_tab(mk_bundle: dict) -> None:
    """Render Historical Stock Price Comparison with isolated period selector."""
    df_prices, price_meta = load_markowitz_historical_prices()
    if df_prices.empty:
        st.warning("Historical closing price series could not be loaded from the Markowitz workbook.")
        return

    st.subheader("Historical Stock Price Comparison")
    st.caption(
        f"Source: `{price_meta['source_file']}` • {price_meta['price_type']} • "
        "Period selection below updates only this historical comparison and does not alter "
        "the Original Markowitz Benchmark calculations."
    )

    period_options = [
        "5 Years",
        "3 Years",
        "1 Year",
        "6 Months",
        "1 Month",
        "Custom Date Range",
    ]
    selected_period = st.radio(
        "Historical Period",
        options=period_options,
        index=0,
        horizontal=True,
        key="sec03_hist_period_selector",
    )

    start_dt, end_dt = _resolve_historical_window(df_prices, selected_period)
    df_slice = df_prices[
        (df_prices["Date"] >= start_dt) & (df_prices["Date"] <= end_dt)
    ].copy()

    if len(df_slice) < 2:
        st.info("Please select a date range containing at least two trading days.")
        return

    df_slice = df_slice.reset_index(drop=True)
    orig_weights: Dict[str, float] = mk_bundle["orig_weights"]

    # Normalize prices to Base = 100 at start of selected historical period
    norm_df = pd.DataFrame({"Date": df_slice["Date"]})
    for t in TICKERS:
        base_px = float(df_slice[t].iloc[0])
        norm_df[t] = (df_slice[t] / base_px) * 100.0
    norm_df["Portfolio"] = sum(orig_weights[t] * norm_df[t] for t in TICKERS)

    st.caption(
        f"Displayed Window: **{df_slice['Date'].min().strftime('%Y-%m-%d')}** to "
        f"**{df_slice['Date'].max().strftime('%Y-%m-%d')}** ({len(df_slice):,} trading days)"
    )

    view_mode = st.radio(
        "Chart Scale",
        options=["Normalized Growth (Base = 100)", "Unadjusted Closing Price (VND/share)"],
        index=0,
        horizontal=True,
        key="sec03_hist_chart_scale",
    )

    fig_hist = go.Figure()
    if view_mode == "Normalized Growth (Base = 100)":
        for t in TICKERS:
            fig_hist.add_trace(
                go.Scatter(
                    x=norm_df["Date"],
                    y=norm_df[t],
                    mode="lines",
                    name=f"{t} (Base 100)",
                    line=dict(color=ASSET_COLORS[t], width=2.0),
                )
            )
        fig_hist.add_trace(
            go.Scatter(
                x=norm_df["Date"],
                y=norm_df["Portfolio"],
                mode="lines",
                name="Approved Portfolio (58.7% DHG / 23.2% BMP / 18.1% GMD)",
                line=dict(color=ASSET_COLORS["Portfolio"], width=3.0),
            )
        )
        fig_hist.update_yaxes(title_text="Indexed Value (Start = 100)")
        chart_title = f"Normalized Historical Performance ({selected_period})"
    else:
        for t in TICKERS:
            fig_hist.add_trace(
                go.Scatter(
                    x=df_slice["Date"],
                    y=df_slice[t],
                    mode="lines",
                    name=f"{t} (VND/share)",
                    line=dict(color=ASSET_COLORS[t], width=2.2),
                )
            )
        fig_hist.update_yaxes(title_text="Closing Price (VND/share)", tickformat=",.0f")
        chart_title = f"Historical Daily Closing Prices ({selected_period})"

    fig_hist.update_layout(
        title=chart_title,
        xaxis_title="Trading Date",
        template="plotly_white",
        hovermode="x unified",
        height=460,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0.0),
        margin=dict(l=40, r=40, t=75, b=40),
    )
    st.plotly_chart(fig_hist, use_container_width=True)

    st.markdown("#### Realized Historical Performance Summary (Selected Period)")
    perf_table = _compute_period_historical_stats(df_slice, orig_weights)
    st.dataframe(perf_table, use_container_width=True, hide_index=True)


def _render_workbook_parameters_tab(mk_bundle: dict) -> None:
    """Display locked workbook Expected Returns, Annualized Covariance Matrix, and Weights."""
    mu_vec: np.ndarray = mk_bundle["mu_vec"]
    cov_mat: np.ndarray = mk_bundle["cov_mat"]
    cov_daily: np.ndarray = mk_bundle["cov_daily"]
    orig_weights: Dict[str, float] = mk_bundle["orig_weights"]

    st.subheader("Original Markowitz Model Inputs (Invariant Workbook Parameters)")
    st.caption(
        f"Read directly from `{mk_bundle['source_file']}` (`{mk_bundle['sheet_name']}`) using "
        f"{TRADING_DAYS_PER_YEAR} trading days/year."
    )

    asset_rows = []
    for idx, t in enumerate(TICKERS):
        ann_ret = float(mu_vec[idx])
        ann_vol = float(np.sqrt(cov_mat[idx, idx]))
        daily_vol = float(np.sqrt(cov_daily[idx, idx]))
        asset_rows.append(
            {
                "Ticker": t,
                "Approved Weight": f"{orig_weights[t]*100:.1f}%",
                "Annual Expected Return": f"{ann_ret:.2%}",
                "Daily Volatility": f"{daily_vol:.2%}",
                "Annualized Volatility": f"{ann_vol:.2%}",
            }
        )
    st.dataframe(pd.DataFrame(asset_rows), use_container_width=True, hide_index=True)

    st.markdown("#### Annualized Covariance Matrix")
    cov_df = pd.DataFrame(
        [[f"{float(val):.6f}" for val in row] for row in cov_mat],
        index=[f"{t} (Annual)" for t in TICKERS],
        columns=TICKERS,
    )
    st.dataframe(cov_df, use_container_width=True)


def render_page() -> None:
    """Render Section 03 – Portfolio Optimization & Markowitz Efficient Frontier."""
    _inject_section03_date_input_css()

    st.title("03. Portfolio Optimization & Markowitz Efficient Frontier")
    st.markdown(
        "Mean-variance portfolio optimization across **DHG**, **BMP**, and **GMD** anchored to "
        "Group 6's approved **VND 5.00 billion** allocation and 5-year investment horizon."
    )

    mk_bundle = load_markowitz_frontier()

    tab_ef, tab_hist, tab_params = st.tabs(
        [
            "Markowitz Efficient Frontier & Benchmark",
            "Historical Stock Price Comparison",
            "Original Covariance & Model Inputs",
        ]
    )

    with tab_ef:
        _render_markowitz_frontier_tab(mk_bundle)

    with tab_hist:
        _render_historical_price_comparison_tab(mk_bundle)

    with tab_params:
        _render_workbook_parameters_tab(mk_bundle)


if __name__ == "__main__":
    render_page()
