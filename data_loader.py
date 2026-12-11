
"""
Read-only Excel ingestion and standardized portfolio metric engine.

- Reads Excel files without modifying source workbooks.
- Resolves workbook paths relative to the project directory.
- Uses centralized approved portfolio weights.
- Recomputes daily returns from previous trading-day prices.
- Supports portfolio monitoring, stop-loss, benchmark and Markowitz analysis.
"""

from pathlib import Path
from typing import Any, Dict, Tuple
import unicodedata
import re

import numpy as np
import openpyxl
import pandas as pd
import streamlit as st

from portfolio_config import (
    APPROVED_ALLOCATION_VND,
    APPROVED_WEIGHTS,
    HORIZON_YEARS,
    INITIAL_CAPITAL_VND,
    RISK_FREE_RATE_ANNUAL,
    STOP_LOSS_THRESHOLDS,
    TARGET_ANNUAL_RETURN,
    TICKERS,
    TRADING_DAYS_PER_YEAR,
)


# ============================================================
# 1. PROJECT PATH CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent


def _normalize_filename(name: str) -> str:
    """Normalize filenames for case- and whitespace-insensitive matching."""

    name = unicodedata.normalize("NFC", str(name))
    name = name.strip()
    name = re.sub(r"\s+", " ", name)
    name = re.sub(r"\s+\.xlsx$", ".xlsx", name, flags=re.IGNORECASE)

    return name.casefold()


def _resolve_workbook(candidates: list[str]) -> Path:
    """
    Find an Excel workbook inside the project directory.

    Search locations:
    1. Project root
    2. Project/data
    3. Other project subfolders

    Matching ignores capitalization and redundant whitespace.
    """

    search_roots = [
        BASE_DIR,
        BASE_DIR / "data",
    ]

    available_files = {}

    for root in search_roots:
        if not root.exists():
            continue

        for path in root.rglob("*"):
            # Skip unnecessary directories
            if any(
                part in {".git", ".venv", "__pycache__"}
                for part in path.parts
            ):
                continue

            if path.is_file() and path.suffix.lower() == ".xlsx":
                key = _normalize_filename(path.name)
                available_files[key] = path

    for filename in candidates:
        key = _normalize_filename(filename)

        if key in available_files:
            return available_files[key]

    found_files = [
        str(path.relative_to(BASE_DIR))
        for path in available_files.values()
    ]

    raise FileNotFoundError(
        "\nExcel workbook not found.\n"
        f"Expected one of: {candidates}\n"
        f"Project directory: {BASE_DIR}\n"
        f"Available Excel files: {found_files}"
    )


def _validate_sheet(path: Path, sheet_name: str) -> None:
    """Check whether a required worksheet exists."""

    workbook = openpyxl.load_workbook(
        path,
        read_only=True,
        data_only=True
    )

    try:
        available_sheets = workbook.sheetnames

        if sheet_name not in available_sheets:
            raise ValueError(
                f"Worksheet '{sheet_name}' not found in {path.name}. "
                f"Available worksheets: {available_sheets}"
            )
    finally:
        workbook.close()


def _safe_read_excel(path: Path, **kwargs) -> pd.DataFrame:
    """Read Excel data with a clear error message."""

    sheet_name = kwargs.get("sheet_name")

    if sheet_name is not None:
        _validate_sheet(path, sheet_name)

    try:
        return pd.read_excel(path, **kwargs)

    except Exception as exc:
        raise RuntimeError(
            f"Failed to read workbook '{path.name}'. "
            f"Sheet: {sheet_name}. Error: {exc}"
        ) from exc


# ============================================================
# 2. FIVE-YEAR HISTORICAL DATA
# ============================================================

@st.cache_data(show_spinner=False)
def load_five_year_history() -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """
    Load five-year daily prices and returns.

    Recomputes daily returns using previous trading-day prices.
    Applies APPROVED_WEIGHTS consistently.
    """

    path = _resolve_workbook([
        "4.4B CHÂU GỘP SHEET.xlsx",
        "4.4B - 4 RATIOS (CHÂU).xlsx",
    ])

    workbook = openpyxl.load_workbook(
        path,
        data_only=True,
        read_only=True
    )

    try:
        if "4.4B" in workbook.sheetnames:
            sheet_name = "4.4B"
            header_row = 24

        elif "Data" in workbook.sheetnames:
            sheet_name = "Data"
            header_row = 0

        else:
            raise ValueError(
                f"Neither '4.4B' nor 'Data' sheet exists "
                f"in {path.name}. Available sheets: {workbook.sheetnames}"
            )
    finally:
        workbook.close()

    df = _safe_read_excel(
        path,
        sheet_name=sheet_name,
        header=header_row
    )

    if df.shape[1] < 11:
        raise ValueError(
            f"{path.name}: Expected at least 11 columns, "
            f"but found {df.shape[1]}."
        )

    df = df.iloc[:, :11].copy()

    df.columns = [
        "Date",
        "VN-Index",
        "DHG",
        "BMP",
        "GMD",
        "r_VNIndex",
        "r_DHG",
        "r_BMP",
        "r_GMD",
        "r_Portfolio_Sheet",
        "Active_Return_Sheet",
    ]

    df["Date"] = pd.to_datetime(
        df["Date"],
        errors="coerce"
    )

    numeric_columns = [
        "VN-Index",
        "DHG",
        "BMP",
        "GMD",
    ]

    for col in numeric_columns:
        df[col] = pd.to_numeric(
            df[col],
            errors="coerce"
        )

    df = df.dropna(
        subset=["Date"] + numeric_columns
    )

    df = df.sort_values("Date").reset_index(drop=True)

    # Daily returns: (Pt - Pt-1) / Pt-1
    df["r_VNIndex"] = df["VN-Index"].pct_change()

    for ticker in TICKERS:
        df[f"r_{ticker}"] = df[ticker].pct_change()

    # Approved portfolio return
    df["r_Portfolio"] = sum(
        APPROVED_WEIGHTS[ticker] * df[f"r_{ticker}"]
        for ticker in TICKERS
    )

    df["Active_Return"] = (
        df["r_Portfolio"] - df["r_VNIndex"]
    )

    # Base-100 cumulative performance
    df["Portfolio_100"] = (
        100.0
        * (1.0 + df["r_Portfolio"].fillna(0.0)).cumprod()
    )

    df["VNIndex_100"] = (
        100.0
        * (1.0 + df["r_VNIndex"].fillna(0.0)).cumprod()
    )

    for ticker in TICKERS:
        df[f"{ticker}_100"] = (
            100.0
            * (1.0 + df[f"r_{ticker}"].fillna(0.0)).cumprod()
        )

    meta = {
        "source_file": path.name,
        "sheet_name": sheet_name,
        "start_date": df["Date"].min(),
        "end_date": df["Date"].max(),
        "obs_count": int(
            df["r_Portfolio"].dropna().shape[0]
        ),
    }

    return df, meta


# ============================================================
# 3. PERFORMANCE RATIOS
# ============================================================

def compute_performance_ratios(
    df_slice: pd.DataFrame
) -> Dict[str, float]:
    """
    Calculate annualized performance and four portfolio ratios.

    Ratios:
    - Sharpe Ratio
    - Treynor Ratio
    - Jensen's Alpha
    - Information Ratio
    """

    valid = df_slice.dropna(
        subset=["r_Portfolio", "r_VNIndex"]
    ).copy()

    n_obs = len(valid)

    if n_obs < 2:
        return {}

    rp = valid["r_Portfolio"].to_numpy(dtype=float)
    rm = valid["r_VNIndex"].to_numpy(dtype=float)

    active = rp - rm

    avg_rp = float(np.mean(rp))
    avg_rm = float(np.mean(rm))

    # Annualized returns
    ann_rp = (
        (1.0 + avg_rp) ** TRADING_DAYS_PER_YEAR - 1.0
    )

    ann_rm = (
        (1.0 + avg_rm) ** TRADING_DAYS_PER_YEAR - 1.0
    )

    # Annualized volatility
    daily_vol_p = float(np.std(rp, ddof=1))
    daily_vol_m = float(np.std(rm, ddof=1))

    ann_vol_p = (
        daily_vol_p * np.sqrt(TRADING_DAYS_PER_YEAR)
    )

    ann_vol_m = (
        daily_vol_m * np.sqrt(TRADING_DAYS_PER_YEAR)
    )

    # Beta
    cov_pm = float(np.cov(rp, rm, ddof=1)[0, 1])
    var_m = float(np.var(rm, ddof=1))

    beta_p = (
        cov_pm / var_m if var_m > 0 else np.nan
    )

    # Tracking error
    daily_te = float(np.std(active, ddof=1))

    ann_te = (
        daily_te * np.sqrt(TRADING_DAYS_PER_YEAR)
    )

    # Sharpe Ratio
    sharpe_p = (
        (ann_rp - RISK_FREE_RATE_ANNUAL) / ann_vol_p
        if ann_vol_p > 0 else np.nan
    )

    sharpe_m = (
        (ann_rm - RISK_FREE_RATE_ANNUAL) / ann_vol_m
        if ann_vol_m > 0 else np.nan
    )

    # Treynor Ratio
    treynor_p = (
        (ann_rp - RISK_FREE_RATE_ANNUAL) / beta_p
        if np.isfinite(beta_p) and beta_p != 0
        else np.nan
    )

    treynor_m = ann_rm - RISK_FREE_RATE_ANNUAL

    # Jensen's Alpha
    jensens_alpha = (
        ann_rp
        - (
            RISK_FREE_RATE_ANNUAL
            + beta_p * (ann_rm - RISK_FREE_RATE_ANNUAL)
        )
        if np.isfinite(beta_p)
        else np.nan
    )

    # Information Ratio
    info_ratio = (
        (ann_rp - ann_rm) / ann_te
        if ann_te > 0 else np.nan
    )

    return {
        "obs_count": n_obs,
        "avg_daily_rp": avg_rp,
        "avg_daily_rm": avg_rm,
        "ann_rp": ann_rp,
        "ann_rm": ann_rm,
        "ann_vol_p": ann_vol_p,
        "ann_vol_m": ann_vol_m,
        "beta_p": beta_p,
        "ann_te": ann_te,
        "sharpe_p": sharpe_p,
        "sharpe_m": sharpe_m,
        "treynor_p": treynor_p,
        "treynor_m": treynor_m,
        "jensens_alpha": jensens_alpha,
        "info_ratio": info_ratio,
    }


# ============================================================
# 4. PORTFOLIO MONITORING AND SCENARIO ANALYSIS
# ============================================================

@st.cache_data(show_spinner=False)
def load_monitoring_and_scenarios() -> Dict[str, Any]:
    """
    Load stop-loss, execution, benchmark and scenario data.
    """

    path = _resolve_workbook([
        "LINH - STEP 4 UPDATE .xlsx",
        "LINH - STEP 4 UPDATE.xlsx",
    ])

    # --------------------------------------------------------
    # 4.1 Stop-loss and daily monitoring
    # --------------------------------------------------------

    df_stop_raw = _safe_read_excel(
        path,
        sheet_name="4.2-4.3",
        usecols="A:M",
        nrows=30
    )

    df_stop_raw["DATE"] = pd.to_datetime(
        df_stop_raw["DATE"],
        errors="coerce"
    )

    for ticker in TICKERS:
        df_stop_raw[ticker] = pd.to_numeric(
            df_stop_raw[ticker],
            errors="coerce"
        )

    df_stop = df_stop_raw.dropna(
        subset=["DATE"] + list(TICKERS)
    ).copy()

    df_stop = (
        df_stop.sort_values("DATE")
        .reset_index(drop=True)
    )

    if df_stop.empty:
        raise ValueError(
            "No valid monitoring data found in worksheet 4.2-4.3."
        )

    # Entry date is the first valid observation (26/10/2026)
    for ticker in TICKERS:

        entry_px = float(df_stop.loc[0, ticker])

        if entry_px <= 0:
            raise ValueError(
                f"Invalid entry price for {ticker}: {entry_px}"
            )

        threshold = STOP_LOSS_THRESHOLDS[ticker]

        # Cumulative return from purchase price
        df_stop[f"{ticker}_cum_chg"] = (
            df_stop[ticker] - entry_px
        ) / entry_px

        df_stop[f"{ticker}_status"] = np.where(
            df_stop[f"{ticker}_cum_chg"] <= threshold,
            "TRIGGER STOP-LOSS (Sell)",
            "Safe - Hold"
        )

    # Daily returns using previous trading-day prices
    for ticker in TICKERS:
        df_stop[f"{ticker}_daily_return"] = (
            df_stop[ticker].pct_change()
        )

    # --------------------------------------------------------
    # 4.2 Execution lot table
    # --------------------------------------------------------

    df_exec = _safe_read_excel(
        path,
        sheet_name="4.2-4.3",
        usecols="O:U",
        nrows=5
    )

    if "Stock" not in df_exec.columns:
        raise ValueError(
            "Column 'Stock' not found in execution table O:U."
        )

    df_exec = df_exec.dropna(
        subset=["Stock"]
    ).copy()

    df_exec["Stock"] = (
        df_exec["Stock"].astype(str).str.strip()
    )

    lot_rows = (
        df_exec[df_exec["Stock"].isin(TICKERS)]
        .set_index("Stock")
    )

    missing_tickers = [
        ticker for ticker in TICKERS
        if ticker not in lot_rows.index
    ]

    if missing_tickers:
        raise ValueError(
            f"Missing execution records for: {missing_tickers}"
        )

    # --------------------------------------------------------
    # 4.3 Benchmark comparison
    # --------------------------------------------------------

    df_bench_raw = _safe_read_excel(
        path,
        sheet_name="4.4 Benchmark",
        usecols="A:E",
        nrows=31
    )

    df_bench_raw["Ngày"] = pd.to_datetime(
        df_bench_raw["Ngày"],
        errors="coerce"
    )

    df_bench_raw = df_bench_raw.rename(
        columns={"Ngày": "Date"}
    )

    required_benchmark_columns = [
        "Date",
        "VN-INDEX",
    ] + list(TICKERS)

    missing_columns = [
        col for col in required_benchmark_columns
        if col not in df_bench_raw.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Missing benchmark columns: {missing_columns}"
        )

    df_bench = df_bench_raw.dropna(
        subset=required_benchmark_columns
    ).copy()

    df_bench = (
        df_bench.sort_values("Date")
        .reset_index(drop=True)
    )

    # Recompute daily returns
    df_bench["r_VNIndex"] = (
        df_bench["VN-INDEX"].pct_change()
    )

    for ticker in TICKERS:
        df_bench[f"r_{ticker}"] = (
            df_bench[ticker].pct_change()
        )

    # Approved portfolio weights
    df_bench["r_Portfolio"] = sum(
        APPROVED_WEIGHTS[ticker]
        * df_bench[f"r_{ticker}"]
        for ticker in TICKERS
    )

    df_bench["VNIndex_100"] = (
        100.0
        * (1.0 + df_bench["r_VNIndex"].fillna(0.0)).cumprod()
    )

    df_bench["Portfolio_100"] = (
        100.0
        * (1.0 + df_bench["r_Portfolio"].fillna(0.0)).cumprod()
    )

    # --------------------------------------------------------
    # 4.4 Portfolio market value and P&L
    # --------------------------------------------------------

    shares = {
        ticker: float(lot_rows.loc[ticker, "Quantity"])
        for ticker in TICKERS
    }

    invested_init = sum(
        float(lot_rows.loc[ticker, "Price on 26/10"])
        * shares[ticker]
        for ticker in TICKERS
    )

    residual_cash = (
        float(INITIAL_CAPITAL_VND) - invested_init
    )

    if residual_cash < 0:
        raise ValueError(
            "Initial investment exceeds available capital. "
            f"Invested: {invested_init:,.0f}; "
            f"Capital: {INITIAL_CAPITAL_VND:,.0f}"
        )

    # Prices are VND per share.
    # Quantities are expressed in 1,000-share trading lots.
    df_stop["Portfolio_Value_VND"] = (
        sum(
            df_stop[ticker] * 1000.0 * shares[ticker]
            for ticker in TICKERS
        )
        + residual_cash
    )

    df_stop["Portfolio_PnL_VND"] = (
        df_stop["Portfolio_Value_VND"]
        - float(INITIAL_CAPITAL_VND)
    )

    df_stop["Portfolio_Cum_Return"] = (
        df_stop["Portfolio_PnL_VND"]
        / float(INITIAL_CAPITAL_VND)
    )

    # --------------------------------------------------------
    # 4.5 Scenario analysis
    # --------------------------------------------------------

    df_scen = _safe_read_excel(
        path,
        sheet_name="Scenerio Analysis",
        usecols="A:F",
        nrows=5
    )

    df_scen = df_scen.dropna(
        subset=["Stock / Benchmark"]
    ).copy()

    cagr_map = {}

    for _, row in df_scen.iterrows():

        name = str(row["Stock / Benchmark"]).strip()

        if name in TICKERS or name == "VN-INDEX":

            cagr_map[name] = {
                "Bear Case": float(row["Bear Case"]),
                "Base Case": float(row["Base Case"]),
                "Bull Case": float(row["Bull Case"]),
            }

    missing_scenario_tickers = [
        ticker for ticker in TICKERS
        if ticker not in cagr_map
    ]

    if missing_scenario_tickers:
        raise ValueError(
            "Missing scenario data for: "
            f"{missing_scenario_tickers}"
        )

    portfolio_cagrs = {
        scenario: sum(
            APPROVED_WEIGHTS[ticker]
            * cagr_map[ticker][scenario]
            for ticker in TICKERS
        )
        for scenario in [
            "Bear Case",
            "Base Case",
            "Bull Case",
        ]
    }

    return {
        "source_file": path.name,
        "df_stop": df_stop,
        "df_exec": df_exec,
        "shares": shares,
        "residual_cash": residual_cash,
        "df_bench": df_bench,
        "df_scen": df_scen,
        "cagr_map": cagr_map,
        "portfolio_cagrs": portfolio_cagrs,
    }


# ============================================================
# 5. MARKOWITZ EFFICIENT FRONTIER
# ============================================================

@st.cache_data(show_spinner=False)
def load_markowitz_frontier() -> Dict[str, Any]:
    """
    Load Monte Carlo efficient frontier and covariance inputs.

    Approved portfolio is evaluated separately from simulated portfolios.
    """

    path = _resolve_workbook([
        "DHG_BMP_GMD_Markowitz_PV (1).xlsx",
        "DHG_BMP_GMD_Markowitz_PV.xlsx",
    ])

    workbook = openpyxl.load_workbook(
        path,
        data_only=True,
        read_only=True
    )

    try:
        if "Efficient Frontier" not in workbook.sheetnames:
            raise ValueError(
                f"Worksheet 'Efficient Frontier' not found "
                f"in {path.name}. "
                f"Available sheets: {workbook.sheetnames}"
            )

        ws = workbook["Efficient Frontier"]

        # Annualized expected returns
        mu_values = [
            ws["M3"].value,
            ws["N3"].value,
            ws["O3"].value,
        ]

        # Daily covariance matrix
        cov_values = [
            [ws["M7"].value, ws["N7"].value, ws["O7"].value],
            [ws["M8"].value, ws["N8"].value, ws["O8"].value],
            [ws["M9"].value, ws["N9"].value, ws["O9"].value],
        ]

        if any(value is None for value in mu_values):
            raise ValueError(
                "Missing annualized expected return values "
                "in cells M3:O3."
            )

        if any(
            value is None
            for row in cov_values
            for value in row
        ):
            raise ValueError(
                "Missing covariance matrix values in M7:O9."
            )

        mu_vec = np.array(
            mu_values,
            dtype=float
        )

        cov_mat = np.array(
            cov_values,
            dtype=float
        )

        # Monte Carlo simulated portfolios
        sim_records = []

        for row in ws.iter_rows(
            min_row=15,
            max_row=ws.max_row,
            min_col=12,
            max_col=21,
            values_only=True
        ):

            (
                port_id,
                _,
                _,
                _,
                w_dhg,
                w_bmp,
                w_gmd,
                port_std,
                port_er,
                pv_11,
            ) = row

            if (
                port_id is not None
                and w_dhg is not None
                and port_std is not None
                and port_er is not None
            ):

                sim_records.append({
                    "Portfolio_ID": int(port_id),
                    "Weight_DHG": float(w_dhg),
                    "Weight_BMP": float(w_bmp),
                    "Weight_GMD": float(w_gmd),
                    "Volatility": float(port_std),
                    "Expected_Return": float(port_er),
                    "PV_at_11pct_Bn": (
                        float(pv_11)
                        if pv_11 is not None
                        else np.nan
                    ),
                })

    finally:
        workbook.close()

    df_sim = pd.DataFrame(sim_records)

    if df_sim.empty:
        raise ValueError(
            f"No valid Monte Carlo portfolios found in {path.name}."
        )

    # Sharpe proxy
    df_sim["Sharpe_Proxy"] = np.where(
        df_sim["Volatility"] > 0,
        (
            df_sim["Expected_Return"]
            - RISK_FREE_RATE_ANNUAL
        ) / df_sim["Volatility"],
        np.nan,
    )

    valid_sharpe = df_sim.dropna(
        subset=["Sharpe_Proxy"]
    )

    if valid_sharpe.empty:
        raise ValueError(
            "Cannot calculate Sharpe Proxy for simulated portfolios."
        )

    # Reference portfolios
    min_var_row = (
        df_sim.loc[df_sim["Volatility"].idxmin()]
        .to_dict()
    )

    max_sharpe_row = (
        valid_sharpe.loc[
            valid_sharpe["Sharpe_Proxy"].idxmax()
        ].to_dict()
    )

    # --------------------------------------------------------
    # Approved Portfolio: 58.7% / 23.2% / 18.1%
    # --------------------------------------------------------

    w_approved = np.array(
        [
            APPROVED_WEIGHTS[ticker]
            for ticker in TICKERS
        ],
        dtype=float
    )

    approved_er = float(
        w_approved @ mu_vec
    )

    approved_vol = float(
        np.sqrt(
            w_approved
            @ cov_mat
            @ w_approved
            * TRADING_DAYS_PER_YEAR
        )
    )

    approved_pv_bn = (
        (INITIAL_CAPITAL_VND / 1e9)
        * (
            (1.0 + approved_er)
            / (1.0 + TARGET_ANNUAL_RETURN)
        ) ** HORIZON_YEARS
    )

    approved_sharpe = (
        (approved_er - RISK_FREE_RATE_ANNUAL)
        / approved_vol
        if approved_vol > 0
        else np.nan
    )

    return {
        "source_file": path.name,
        "asset_expected_returns": dict(
            zip(TICKERS, mu_vec.tolist())
        ),
        "cov_matrix_daily": cov_mat,
        "df_sim": df_sim,
        "min_var_ref": min_var_row,
        "max_sharpe_ref": max_sharpe_row,
        "approved_metrics": {
            "Expected_Return": approved_er,
            "Volatility": approved_vol,
            "PV_at_11pct_Bn": approved_pv_bn,
            "Sharpe_Proxy": approved_sharpe,
        },
    }


# ============================================================
# 6. FUNDAMENTAL COMPANY COMPARISON
# ============================================================

@st.cache_data(show_spinner=False)
def load_fundamental_comparison() -> Dict[str, Any]:
    """
    Load fundamental comparison data for BMP, DNP and TDH.
    """

    path = _resolve_workbook([
        "BMP_DNP_TDH_Comparison.xlsx",
    ])

    # Main comparison
    df_main = _safe_read_excel(
        path,
        sheet_name="Main Comparison",
        header=4
    )

    df_main = df_main.dropna(
        subset=["Metric"]
    ).copy()

    expected_main_columns = [
        "Group",
        "Metric",
        "Formula",
        "Better_When",
        "BMP_FY2025",
        "DNP_FY2025",
        "TDH_FY2025",
        "BMP_9M2026_Ann",
        "DNP_9M2026_Ann",
        "TDH_9M2026_Ann",
        "FY2025_Leader",
        "9M2026_Leader",
    ]

    if len(df_main.columns) < len(expected_main_columns):
        raise ValueError(
            f"{path.name}: Main Comparison contains "
            f"{len(df_main.columns)} columns; "
            f"expected at least {len(expected_main_columns)}."
        )

    df_main = df_main.iloc[
        :, :len(expected_main_columns)
    ].copy()

    df_main.columns = expected_main_columns

    # Historical trends
    df_trends = _safe_read_excel(
        path,
        sheet_name="Trends 2021-9M2026",
        header=3
    )

    required_trend_columns = ["Metric", "Ticker"]

    for col in required_trend_columns:
        if col not in df_trends.columns:
            raise ValueError(
                f"Missing '{col}' in Trends 2021-9M2026 worksheet."
            )

    df_trends = df_trends.dropna(
        subset=["Metric", "Ticker"]
    ).copy()

    # Notes and caveats
    df_notes = _safe_read_excel(
        path,
        sheet_name="Notes & Caveats",
        header=None
    )

    notes_list = [
        str(value)
        for value in df_notes[0].dropna().tolist()
    ]

    return {
        "source_file": path.name,
        "df_main": df_main,
        "df_trends": df_trends,
        "notes": notes_list,
    }


# ============================================================
# 7. SOURCE FILE DIAGNOSTICS
# ============================================================

def get_source_file_diagnostics() -> Dict[str, Any]:
    """
    Return workbook availability for troubleshooting.
    Does not modify any source files.
    """

    required_workbooks = {
        "Five-Year History": [
            "4.4B CHÂU GỘP SHEET.xlsx",
            "4.4B - 4 RATIOS (CHÂU).xlsx",
        ],
        "Portfolio Monitoring": [
            "LINH - STEP 4 UPDATE .xlsx",
            "LINH - STEP 4 UPDATE.xlsx",
        ],
        "Markowitz": [
            "DHG_BMP_GMD_Markowitz_PV (1).xlsx",
            "DHG_BMP_GMD_Markowitz_PV.xlsx",
        ],
        "Company Comparison": [
            "BMP_DNP_TDH_Comparison.xlsx",
        ],
    }

    diagnostics = {}

    for category, candidates in required_workbooks.items():

        try:
            path = _resolve_workbook(candidates)

            diagnostics[category] = {
                "status": "FOUND",
                "filename": path.name,
                "path": str(path.relative_to(BASE_DIR)),
            }

        except FileNotFoundError as exc:

            diagnostics[category] = {
                "status": "MISSING",
                "expected": candidates,
                "error": str(exc),
            }

    return {
        "project_directory": str(BASE_DIR),
        "workbooks": diagnostics,
    }
