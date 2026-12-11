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

    df_scen = pd.read_excel(path, sheet_name="Scenerio Analysis", usecols="A:F", nrows=5)
    df_scen = df_scen.dropna(subset=["Stock / Benchmark"]).copy()

    cagr_map = {}
    for _, row in df_scen.iterrows():
        name = str(row["Stock / Benchmark"]).strip()
        if name in TICKERS or name == "VN-INDEX":
            cagr_map[name] = {
                "Bear Case": float(row["Bear Case"]),
                "Base Case": float(row["Base Case"]),
                "Bull Case": float(row["Bull Case"]),
            }

    portfolio_cagrs = {
        scen: sum(APPROVED_WEIGHTS[t] * cagr_map[t][scen] for t in TICKERS)
        for scen in ["Bear Case", "Base Case", "Bull Case"]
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


@st.cache_data(show_spinner=False)
def load_markowitz_frontier() -> Dict[str, Any]:
    """Load Monte Carlo efficient frontier portfolios and covariance inputs."""
    path = _resolve_workbook(["DHG_BMP_GMD_Markowitz_PV (1).xlsx"])
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    ws = wb["Efficient Frontier"]

    mu_vec = np.array(
        [ws["M3"].value, ws["N3"].value, ws["O3"].value], dtype=float
    )
    cov_mat = np.array(
        [
            [ws["M7"].value, ws["N7"].value, ws["O7"].value],
            [ws["M8"].value, ws["N8"].value, ws["O8"].value],
            [ws["M9"].value, ws["N9"].value, ws["O9"].value],
        ],
        dtype=float,
    )

    sim_records = []
    for row in ws.iter_rows(min_row=15, max_row=ws.max_row, min_col=12, max_col=21, values_only=True):
        port_id, _, _, _, w_dhg, w_bmp, w_gmd, port_std, port_er, pv_11 = row
        if port_id is not None and w_dhg is not None and port_std is not None:
            sim_records.append(
                {
                    "Portfolio_ID": int(port_id),
                    "Weight_DHG": float(w_dhg),
                    "Weight_BMP": float(w_bmp),
                    "Weight_GMD": float(w_gmd),
                    "Volatility": float(port_std),
                    "Expected_Return": float(port_er),
                    "PV_at_11pct_Bn": float(pv_11),
                }
            )
    wb.close()

    df_sim = pd.DataFrame(sim_records)
    df_sim["Sharpe_Proxy"] = (
        df_sim["Expected_Return"] - RISK_FREE_RATE_ANNUAL
    ) / df_sim["Volatility"]

    min_var_row = df_sim.loc[df_sim["Volatility"].idxmin()].to_dict()
    max_sharpe_row = df_sim.loc[df_sim["Sharpe_Proxy"].idxmax()].to_dict()

    w_approved = np.array([APPROVED_WEIGHTS[t] for t in TICKERS], dtype=float)
    approved_er = float(w_approved @ mu_vec)
    approved_vol = float(np.sqrt(w_approved @ cov_mat @ w_approved * TRADING_DAYS_PER_YEAR))
    approved_pv_bn = (
        (INITIAL_CAPITAL_VND / 1e9)
        * ((1.0 + approved_er) / (1.0 + TARGET_ANNUAL_RETURN)) ** HORIZON_YEARS
    )
    approved_sharpe = (approved_er - RISK_FREE_RATE_ANNUAL) / approved_vol

    return {
        "source_file": path.name,
        "asset_expected_returns": dict(zip(TICKERS, mu_vec.tolist())),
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


def _to_numeric_or_nan(val: Any) -> float:
    """Convert raw Excel cell to float or np.nan without estimating missing data."""
    if pd.isna(val) or str(val).strip() in {"", "–", "-", "n/a", "N/A", "Missing data"}:
        return np.nan
    try:
        return float(val)
    except (ValueError, TypeError):
        return np.nan


def _format_fundamental_cell(num_val: float, metric_name: str) -> str:
    """Format numeric metric values cleanly; missing values always render as N/A."""
    if pd.isna(num_val):
        return "N/A"
    pct_metrics = {
        "Gross margin",
        "Net margin",
        "ROE",
        "ROA",
        "Revenue CAGR 2021–2025",
        "Net income CAGR 2021–2025",
    }
    if metric_name in pct_metrics:
        return f"{num_val * 100:.1f}%"
    if metric_name == "Free cash flow (FCF), VND bn":
        return f"{num_val:,.2f}"
    return f"{num_val:,.2f}x"


@st.cache_data(show_spinner=False)
def load_fundamental_comparison() -> Dict[str, Any]:
    """Load all four worksheets from BMP_DNP_TDH_Comparison.xlsx strictly read-only."""
    path = _resolve_workbook(["BMP_DNP_TDH_Comparison.xlsx"])

    df_raw = pd.read_excel(path, sheet_name="Main Comparison", header=None)
    df_main = df_raw.iloc[5:17, :12].copy()
    df_main.columns = [
        "Group",
        "Metric",
        "Formula",
        "Better_When",
        "BMP_FY2025_raw",
        "DNP_FY2025_raw",
        "TDH_FY2025_raw",
        "BMP_9M2026_raw",
        "DNP_9M2026_raw",
        "TDH_9M2026_raw",
        "FY2025_Leader_raw",
        "9M2026_Leader_raw",
    ]
    df_main = df_main.dropna(subset=["Metric"]).reset_index(drop=True)

    raw_cols = [
        "BMP_FY2025_raw",
        "DNP_FY2025_raw",
        "TDH_FY2025_raw",
        "BMP_9M2026_raw",
        "DNP_9M2026_raw",
        "TDH_9M2026_raw",
    ]
    for col in raw_cols:
        num_col = col.replace("_raw", "_num")
        disp_col = col.replace("_raw", "")
        df_main[num_col] = df_main[col].map(_to_numeric_or_nan)
        df_main[disp_col] = [
            _format_fundamental_cell(v, m)
            for v, m in zip(df_main[num_col], df_main["Metric"])
        ]

    def _fmt_leader(val: Any) -> str:
        if pd.isna(val) or str(val).strip() in {"", "–", "-", "Missing data", "n/a", "N/A"}:
            return "N/A"
        return str(val).strip()

    df_main["FY2025_Leader"] = df_main["FY2025_Leader_raw"].map(_fmt_leader)
    df_main["9M2026_Leader"] = df_main["9M2026_Leader_raw"].map(_fmt_leader)

    df_inp_raw = pd.read_excel(path, sheet_name="Inputs", header=None)

    def _parse_company_inputs(start_row: int, ticker: str) -> pd.DataFrame:
        blk = df_inp_raw.iloc[start_row : start_row + 17, :7].copy()
        blk.columns = ["Item", "2021", "2022", "2023", "2024", "2025", "9M 2026"]
        blk = blk.dropna(subset=["Item"]).reset_index(drop=True)
        blk["Ticker"] = ticker
        for yr in ["2021", "2022", "2023", "2024", "2025", "9M 2026"]:
            blk[yr] = pd.to_numeric(blk[yr], errors="coerce")
        return blk

    df_inputs = pd.concat(
        [
            _parse_company_inputs(5, "BMP"),
            _parse_company_inputs(26, "DNP"),
            _parse_company_inputs(47, "TDH"),
        ],
        ignore_index=True,
    )

    df_trends = pd.read_excel(path, sheet_name="Trends 2021-9M2026", header=3)
    df_trends = df_trends.dropna(subset=["Metric", "Ticker"]).reset_index(drop=True)

    df_notes = pd.read_excel(path, sheet_name="Notes & Caveats", header=None)
    notes_list = [str(x).strip() for x in df_notes[0].dropna().tolist()]

    return {
        "source_file": path.name,
        "df_main": df_main,
        "df_inputs": df_inputs,
        "df_trends": df_trends,
        "notes": notes_list,
    }
