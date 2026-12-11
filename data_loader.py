"""Read-only Excel ingestion and standardized portfolio metric engine.

All Excel source files are opened strictly read-only and cached via @st.cache_data.
Portfolio calculations enforce APPROVED_WEIGHTS (DHG 58.7%, BMP 23.2%, GMD 18.1%)
across every dashboard page without modifying any source workbook.
"""

from pathlib import Path
from typing import Any, Dict, Tuple
import unicodedata
import numpy as np
import openpyxl
import pandas as pd
import streamlit as st

import portfolio_config as _pc

TICKERS = getattr(_pc, "TICKERS", ["DHG", "BMP", "GMD"])
APPROVED_WEIGHTS = getattr(
    _pc, "APPROVED_WEIGHTS", {"DHG": 0.587, "BMP": 0.232, "GMD": 0.181}
)
INITIAL_CAPITAL_VND = getattr(_pc, "INITIAL_CAPITAL_VND", 5_000_000_000)
HORIZON_YEARS = getattr(_pc, "HORIZON_YEARS", 5)
TARGET_ANNUAL_RETURN = getattr(_pc, "TARGET_ANNUAL_RETURN", 0.11)
RISK_FREE_RATE_ANNUAL = getattr(_pc, "RISK_FREE_RATE_ANNUAL", 0.045)
TRADING_DAYS_PER_YEAR = getattr(_pc, "TRADING_DAYS_PER_YEAR", 252)
STOP_LOSS_THRESHOLDS = getattr(
    _pc, "STOP_LOSS_THRESHOLDS", {"DHG": -0.10, "BMP": -0.10, "GMD": -0.15}
)


def _resolve_workbook(candidates: list[str]) -> Path:
    """Locate an existing workbook matching NFC/NFD Unicode filenames on Linux & macOS."""
    normalized_candidates = {
        unicodedata.normalize("NFC", name).strip(): name for name in candidates
    }
    search_dirs = [Path("."), Path(__file__).resolve().parent, Path("/mnt/data")]
    for directory in search_dirs:
        if not directory.exists():
            continue
        for entry in directory.iterdir():
            if entry.is_file():
                norm_name = unicodedata.normalize("NFC", entry.name).strip()
                if norm_name in normalized_candidates:
                    return entry
    raise FileNotFoundError(
        f"Could not find any of {candidates} in project directory."
    )


@st.cache_data(show_spinner=False)
def load_five_year_history() -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Load 5-year daily prices & returns (Oct 2021 - Oct 2026) from 4.4B workbook."""
    path = _resolve_workbook(
        ["4.4B CHÂU GỘP SHEET.xlsx", "4.4B - 4 RATIOS (CHÂU).xlsx"]
    )
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    sheet_name = "4.4B" if "4.4B" in wb.sheetnames else "Data"
    wb.close()

    header_row = 24 if sheet_name == "4.4B" else 0
    df = pd.read_excel(path, sheet_name=sheet_name, header=header_row)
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
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    df = df.dropna(subset=["Date", "VN-Index", "DHG", "BMP", "GMD"]).sort_values("Date")
    df = df.reset_index(drop=True)

    df["r_VNIndex"] = df["VN-Index"].pct_change()
    for t in TICKERS:
        df[f"r_{t}"] = df[t].pct_change()

    df["r_Portfolio"] = sum(
        APPROVED_WEIGHTS[t] * df[f"r_{t}"] for t in TICKERS
    )
    df["Active_Return"] = df["r_Portfolio"] - df["r_VNIndex"]

    df["Portfolio_100"] = 100.0 * (1.0 + df["r_Portfolio"].fillna(0.0)).cumprod()
    df["VNIndex_100"] = 100.0 * (1.0 + df["r_VNIndex"].fillna(0.0)).cumprod()
    for t in TICKERS:
        df[f"{t}_100"] = 100.0 * (1.0 + df[f"r_{t}"].fillna(0.0)).cumprod()

    meta = {
        "source_file": path.name,
        "sheet_name": sheet_name,
        "start_date": df["Date"].min(),
        "end_date": df["Date"].max(),
        "obs_count": int(df["r_Portfolio"].dropna().shape[0]),
    }
    return df, meta


def compute_performance_ratios(df_slice: pd.DataFrame) -> Dict[str, float]:
    """Compute standardized annualized return, risk, and 4 performance ratios."""
    valid = df_slice.dropna(subset=["r_Portfolio", "r_VNIndex"]).copy()
    n_obs = len(valid)
    if n_obs < 2:
        return {}

    rp = valid["r_Portfolio"].to_numpy(dtype=float)
    rm = valid["r_VNIndex"].to_numpy(dtype=float)
    active = rp - rm

    avg_rp = float(np.mean(rp))
    avg_rm = float(np.mean(rm))

    ann_rp = (1.0 + avg_rp) ** TRADING_DAYS_PER_YEAR - 1.0
    ann_rm = (1.0 + avg_rm) ** TRADING_DAYS_PER_YEAR - 1.0

    daily_vol_p = float(np.std(rp, ddof=1))
    daily_vol_m = float(np.std(rm, ddof=1))
    ann_vol_p = daily_vol_p * np.sqrt(TRADING_DAYS_PER_YEAR)
    ann_vol_m = daily_vol_m * np.sqrt(TRADING_DAYS_PER_YEAR)

    cov_pm = float(np.cov(rp, rm, ddof=1)[0, 1])
    var_m = float(np.var(rm, ddof=1))
    beta_p = cov_pm / var_m if var_m > 0 else np.nan

    daily_te = float(np.std(active, ddof=1))
    ann_te = daily_te * np.sqrt(TRADING_DAYS_PER_YEAR)

    sharpe_p = (ann_rp - RISK_FREE_RATE_ANNUAL) / ann_vol_p if ann_vol_p > 0 else np.nan
    sharpe_m = (ann_rm - RISK_FREE_RATE_ANNUAL) / ann_vol_m if ann_vol_m > 0 else np.nan
    treynor_p = (ann_rp - RISK_FREE_RATE_ANNUAL) / beta_p if beta_p != 0 else np.nan
    treynor_m = ann_rm - RISK_FREE_RATE_ANNUAL
    jensens_alpha = ann_rp - (
        RISK_FREE_RATE_ANNUAL + beta_p * (ann_rm - RISK_FREE_RATE_ANNUAL)
    )
    info_ratio = (ann_rp - ann_rm) / ann_te if ann_te > 0 else np.nan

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


@st.cache_data(show_spinner=False)
def load_monitoring_and_scenarios() -> Dict[str, Any]:
    """Load live portfolio monitoring, stop-loss, benchmark, and scenario sheets."""
    path = _resolve_workbook(["LINH - STEP 4 UPDATE .xlsx"])

    df_stop_raw = pd.read_excel(path, sheet_name="4.2-4.3", usecols="A:M", nrows=30)
    df_stop_raw["DATE"] = pd.to_datetime(df_stop_raw["DATE"], errors="coerce")
    df_stop = df_stop_raw.dropna(subset=["DATE", "DHG", "BMP", "GMD"]).copy()
    df_stop = df_stop.sort_values("DATE").reset_index(drop=True)

    for t in TICKERS:
        entry_px = float(df_stop.loc[0, t])
        thresh = STOP_LOSS_THRESHOLDS[t]
        df_stop[f"{t}_cum_chg"] = (df_stop[t] - entry_px) / entry_px
        df_stop[f"{t}_status"] = np.where(
            df_stop[f"{t}_cum_chg"] <= thresh,
            "TRIGGER STOP-LOSS (Sell)",
            "Safe - Hold",
        )

    df_exec = pd.read_excel(path, sheet_name="4.2-4.3", usecols="O:U", nrows=5)
    df_exec = df_exec.dropna(subset=["Stock"]).copy()

    df_bench_raw = pd.read_excel(path, sheet_name="4.4 Benchmark", usecols="A:E", nrows=31)
    df_bench_raw["Ngày"] = pd.to_datetime(df_bench_raw["Ngày"], errors="coerce")
    df_bench = df_bench_raw.dropna(subset=["Ngày", "VN-INDEX"]).sort_values("Ngày").reset_index(drop=True)
    df_bench = df_bench.rename(columns={"Ngày": "Date"})

    df_bench["r_VNIndex"] = df_bench["VN-INDEX"].pct_change()
    for t in TICKERS:
        df_bench[f"r_{t}"] = df_bench[t].pct_change()

    df_bench["r_Portfolio"] = sum(
        APPROVED_WEIGHTS[t] * df_bench[f"r_{t}"] for t in TICKERS
    )
    df_bench["VNIndex_100"] = 100.0 * (1.0 + df_bench["r_VNIndex"].fillna(0.0)).cumprod()
    df_bench["Portfolio_100"] = 100.0 * (1.0 + df_bench["r_Portfolio"].fillna(0.0)).cumprod()

    lot_rows = df_exec[df_exec["Stock"].isin(TICKERS)].set_index("Stock")
    shares = {t: float(lot_rows.loc[t, "Quantity"]) for t in TICKERS}
    invested_init = sum(
        float(lot_rows.loc[t, "Price on 26/10"]) * shares[t] for t in TICKERS
    )
    residual_cash = float(INITIAL_CAPITAL_VND) - invested_init

    df_stop["Portfolio_Value_VND"] = (
        sum(df_stop[t] * 1000.0 * shares[t] for t in TICKERS) + residual_cash
    )
    df_stop["Portfolio_PnL_VND"] = df_stop["Portfolio_Value_VND"] - float(INITIAL_CAPITAL_VND)
    df_stop["Portfolio_Cum_Return"] = df_stop["Portfolio_PnL_VND"] / float(INITIAL_CAPITAL_VND)

    df_scen = pd
