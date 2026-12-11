"""Read-only Excel ingestion and standardized portfolio metric engine.

All Excel source files are opened strictly read-only and cached via @st.cache_data.
Portfolio calculations enforce APPROVED_WEIGHTS (DHG 58.7%, BMP 23.2%, GMD 18.1%)
across every dashboard page without modifying any source workbook.
"""

from pathlib import Path
from typing import Any, Dict, List, Tuple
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

INDUSTRY_REPORTING_PERIODS: List[str] = [
    "2021",
    "2022",
    "2023",
    "2024",
    "2025",
    "9M/2026",
]

INDUSTRY_COMPANIES: Dict[str, Dict[str, Any]] = {
    "Healthcare & Pharmaceuticals": {
        "sheet": "DHG-TRA-IMP",
        "tickers": ["DHG", "TRA", "IMP"],
        "company_names": {
            "DHG": "DHG Pharmaceutical JSC",
            "TRA": "Traphaco JSC",
            "IMP": "Imexpharm Corp.",
        },
        "colors": {
            "DHG": "#1B4F72",
            "TRA": "#2E86C1",
            "IMP": "#16A085",
        },
        "portfolio_holding": "DHG",
    },
    "Construction Materials": {
        "sheet": "BMP-HT1-VGC",
        "tickers": ["BMP", "HT1", "VGC"],
        "company_names": {
            "BMP": "Binh Minh Plastics JSC",
            "HT1": "Vicem Ha Tien Cement JSC",
            "VGC": "Viglacera Corp. - JSC",
        },
        "colors": {
            "BMP": "#1B4F72",
            "HT1": "#D68910",
            "VGC": "#117864",
        },
        "portfolio_holding": "BMP",
    },
    "Logistics & Port Operations": {
        "sheet": "GMD-VSC-PDN",
        "tickers": ["GMD", "VSC", "PDN"],
        "company_names": {
            "GMD": "Gemadept Corp.",
            "VSC": "Vietnam Container Shipping JSC",
            "PDN": "Dong Nai Port JSC",
        },
        "colors": {
            "GMD": "#1B4F72",
            "VSC": "#8E44AD",
            "PDN": "#1E8449",
        },
        "portfolio_holding": "GMD",
    },
}

INDUSTRY_METRIC_CATALOG: List[Dict[str, str]] = [
    {
        "group": "A. Financial Figures (VND billion)",
        "excel_metric": "Net revenue",
        "label": "Net Revenue",
        "unit": "VND bn",
        "direction": "higher",
    },
    {
        "group": "A. Financial Figures (VND billion)",
        "excel_metric": "Gross profit",
        "label": "Gross Profit",
        "unit": "VND bn",
        "direction": "higher",
    },
    {
        "group": "A. Financial Figures (VND billion)",
        "excel_metric": "Net profit after tax",
        "label": "Net Profit After Tax",
        "unit": "VND bn",
        "direction": "higher",
    },
    {
        "group": "A. Financial Figures (VND billion)",
        "excel_metric": "Total assets",
        "label": "Total Assets",
        "unit": "VND bn",
        "direction": "neutral",
    },
    {
        "group": "A. Financial Figures (VND billion)",
        "excel_metric": "Total liabilities",
        "label": "Total Liabilities",
        "unit": "VND bn",
        "direction": "neutral",
    },
    {
        "group": "A. Financial Figures (VND billion)",
        "excel_metric": "Owners' equity",
        "label": "Owners' Equity",
        "unit": "VND bn",
        "direction": "neutral",
    },
    {
        "group": "B. Profitability Ratios",
        "excel_metric": "1. Gross Profit Margin (GPM, %)",
        "label": "Gross Profit Margin (GPM, %)",
        "unit": "%",
        "direction": "higher",
    },
    {
        "group": "B. Profitability Ratios",
        "excel_metric": "2. Net Profit Margin (NPM, %)",
        "label": "Net Profit Margin (NPM, %)",
        "unit": "%",
        "direction": "higher",
    },
    {
        "group": "B. Profitability Ratios",
        "excel_metric": "3. Return on Average Equity (ROAE, %)",
        "label": "Return on Average Equity (ROAE, %)",
        "unit": "%",
        "direction": "higher",
    },
    {
        "group": "B. Profitability Ratios",
        "excel_metric": "4. Return on Average Assets (ROAA, %)",
        "label": "Return on Average Assets (ROAA, %)",
        "unit": "%",
        "direction": "higher",
    },
    {
        "group": "C. Liquidity Ratios",
        "excel_metric": "5. Current Ratio (CR, x)",
        "label": "Current Ratio (CR, x)",
        "unit": "x",
        "direction": "higher",
    },
    {
        "group": "D. Solvency Ratios",
        "excel_metric": "6. Interest Coverage Ratio (ICR, x)",
        "label": "Interest Coverage Ratio (ICR, x)",
        "unit": "x",
        "direction": "higher",
    },
    {
        "group": "D. Solvency Ratios",
        "excel_metric": "7. Debt-to-Total Assets Ratio (D/A, %)",
        "label": "Debt-to-Total Assets Ratio (D/A, %)",
        "unit": "%",
        "direction": "lower",
    },
    {
        "group": "D. Solvency Ratios",
        "excel_metric": "8. Debt-to-Equity Ratio (D/E, %)",
        "label": "Debt-to-Equity Ratio (D/E, %)",
        "unit": "%",
        "direction": "lower",
    },
    {
        "group": "E. Market Valuation & Per-Share Indicators",
        "excel_metric": "9. Price-to-Earnings Ratio (P/E, x)",
        "label": "Price-to-Earnings Ratio (P/E, x)",
        "unit": "x",
        "direction": "neutral",
    },
    {
        "group": "E. Market Valuation & Per-Share Indicators",
        "excel_metric": "10. Price-to-Book Value Ratio (P/B, x)",
        "label": "Price-to-Book Value Ratio (P/B, x)",
        "unit": "x",
        "direction": "neutral",
    },
    {
        "group": "E. Market Valuation & Per-Share Indicators",
        "excel_metric": "11. Earnings per Share (EPS, VND, trailing 4 quarters)",
        "label": "Earnings per Share (EPS, VND)",
        "unit": "VND",
        "direction": "higher",
    },
    {
        "group": "E. Market Valuation & Per-Share Indicators",
        "excel_metric": "12. Book Value per Share (BVPS, VND)",
        "label": "Book Value per Share (BVPS, VND)",
        "unit": "VND",
        "direction": "higher",
    },
]


def format_industry_metric_value(val: Any, unit: str, pct_decimals: int = 1) -> str:
    """Format an Excel metric value cleanly according to its unit without altering raw data."""
    if val is None or pd.isna(val):
        return "N/A"
    num = float(val)
    if unit == "VND bn":
        return f"{num:,.0f}" if abs(num - round(num)) < 1e-6 else f"{num:,.1f}"
    if unit == "%":
        return f"{num:,.{pct_decimals}f}%"
    if unit == "x":
        return f"{num:,.2f}x"
    if unit == "VND":
        return f"{num:,.0f}" if abs(num - round(num)) < 1e-4 else f"{num:,.2f}"
    return f"{num:,.2f}"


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


def compute_portfolio_markowitz_pv(
    weights: Dict[str, float],
    mu_vec: np.ndarray,
    cov_mat_daily: np.ndarray,
    initial_capital_bn: float = 5.0,
    horizon_years: int = 5,
    discount_rate: float = 0.11,
    trading_days: int = 252,
) -> Dict[str, float]:
    """Calculate Markowitz return, variance, std dev, PV, and Year-5 FV from Excel formulas.

    Formulas match worksheet 'Efficient Frontier' exactly:
      - Expected Annualized Return: E(Rp) = sum(w_i * E(R_i))        [Col T]
      - Annualized Variance:        Var(Rp) = 252 * w^T * Cov_daily * w
      - Annualized Std. Deviation:  Std(Rp) = sqrt(Var(Rp))           [Col S]
      - Projected Portfolio Value:  FV_5 = C0 * (1 + E(Rp))^T
      - Present Value (at r=11%):   PV = C0 * ((1 + E(Rp)) / (1 + r))^T [Col U]
    """
    w = np.array([float(weights[t]) for t in TICKERS], dtype=float)
    exp_return = float(w @ mu_vec)
    port_variance = float((w @ cov_mat_daily @ w) * trading_days)
    port_std = float(np.sqrt(max(port_variance, 0.0)))
    projected_fv_bn = float(
        initial_capital_bn * ((1.0 + exp_return) ** horizon_years)
    )
    present_value_bn = float(
        initial_capital_bn
        * (((1.0 + exp_return) / (1.0 + discount_rate)) ** horizon_years)
    )
    return {
        "Expected_Return": exp_return,
        "Variance": port_variance,
        "Volatility": port_std,
        "Present_Value_Bn": present_value_bn,
        "Projected_Value_Yr5_Bn": projected_fv_bn,
    }


def compute_exact_efficient_frontier(
    mu_vec: np.ndarray,
    cov_mat_daily: np.ndarray,
    trading_days: int = 252,
    n_points: int = 120,
) -> pd.DataFrame:
    """Compute the analytical long-only (w_i >= 0, sum(w_i) = 1) Markowitz frontier."""
    cov_ann = cov_mat_daily * trading_days
    inv_cov = np.linalg.inv(cov_ann)
    ones = np.ones(len(mu_vec), dtype=float)

    a = float(ones @ inv_cov @ ones)
    b = float(ones @ inv_cov @ mu_vec)
    c = float(mu_vec @ inv_cov @ mu_vec)
    denom = a * c - b * b

    # Global minimum-variance portfolio (long-only check)
    w_gmv = (inv_cov @ ones) / a
    if np.all(w_gmv >= -1e-10):
        w_gmv = np.clip(w_gmv, 0.0, 1.0)
        w_gmv /= w_gmv.sum()
        min_ret = float(w_gmv @ mu_vec)
    else:
        min_ret = float(np.min(mu_vec))

    max_ret = float(np.max(mu_vec))
    target_returns = np.linspace(min_ret, max_ret, n_points)

    frontier_rows: List[Dict[str, float]] = []
    for target_r in target_returns:
        candidates: List[np.ndarray] = []

        # 1. Interior 3-asset analytical solution
        if abs(denom) > 1e-16:
            lam = (c - b * target_r) / denom
            gam = (a * target_r - b) / denom
            w_int = lam * (inv_cov @ ones) + gam * (inv_cov @ mu_vec)
            if np.all(w_int >= -1e-9) and abs(w_int.sum() - 1.0) < 1e-6:
                w_clean = np.clip(w_int, 0.0, 1.0)
                w_clean /= w_clean.sum()
                candidates.append(w_clean)

        # 2. Two-asset boundary edges (one weight = 0)
        for zero_idx in range(3):
            active = [idx for idx in range(3) if idx != zero_idx]
            i, j = active[0], active[1]
            diff = mu_vec[i] - mu_vec[j]
            if abs(diff) > 1e-14:
                wi = (target_r - mu_vec[j]) / diff
                wj = 1.0 - wi
                if -1e-9 <= wi <= 1.0 + 1e-9 and -1e-9 <= wj <= 1.0 + 1e-9:
                    w_edge = np.zeros(3, dtype=float)
                    w_edge[i] = np.clip(wi, 0.0, 1.0)
                    w_edge[j] = np.clip(wj, 0.0, 1.0)
                    if w_edge.sum() > 0:
                        w_edge /= w_edge.sum()
                        candidates.append(w_edge)

        # 3. Single-asset corners
        for k in range(3):
            if abs(mu_vec[k] - target_r) < 1e-6:
                w_corner = np.zeros(3, dtype=float)
                w_corner[k] = 1.0
                candidates.append(w_corner)

        if candidates:
            best_w = min(candidates, key=lambda w: float(w @ cov_ann @ w))
            best_vol = float(np.sqrt(max(float(best_w @ cov_ann @ best_w), 0.0)))
            best_ret = float(best_w @ mu_vec)
            frontier_rows.append(
                {
                    "Volatility": best_vol,
                    "Expected_Return": best_ret,
                    "Weight_DHG": float(best_w[0]),
                    "Weight_BMP": float(best_w[1]),
                    "Weight_GMD": float(best_w[2]),
                }
            )

    df_ef = pd.DataFrame(frontier_rows).sort_values("Expected_Return").reset_index(drop=True)
    # Keep strictly upper efficient frontier (above minimum-variance point)
    if not df_ef.empty:
        gmv_idx = int(df_ef["Volatility"].idxmin())
        df_ef = df_ef.iloc[gmv_idx:].reset_index(drop=True)
    return df_ef


@st.cache_data(show_spinner=False)
def load_markowitz_frontier() -> Dict[str, Any]:
    """Load historical prices, returns, covariance matrix, and frontier from Excel."""
    path = _resolve_workbook(
        ["DHG_BMP_GMD_Markowitz_PV (1).xlsx", "DHG_BMP_GMD_Markowitz_PV.xlsx"]
    )
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    ws = wb["Efficient Frontier"]

    # Read workbook scalar parameters (M1, W3:W5)
    trading_days = int(TRADING_DAYS_PER_YEAR)
    cap_val = ws["W3"].value
    hor_val = ws["W4"].value
    disc_val = ws["W5"].value
    initial_capital_bn = float(cap_val) if cap_val is not None else float(INITIAL_CAPITAL_VND / 1e9)
    horizon_years = int(hor_val) if hor_val is not None else int(HORIZON_YEARS)
    discount_rate = float(disc_val) if disc_val is not None else float(TARGET_ANNUAL_RETURN)

    # Read Excel pre-calculated annualized returns (M3:O3) & daily covariance (M7:O9)
    excel_mu_vec = np.array(
        [ws["M3"].value, ws["N3"].value, ws["O3"].value], dtype=float
    )
    excel_cov_mat = np.array(
        [
            [ws["M7"].value, ws["N7"].value, ws["O7"].value],
            [ws["M8"].value, ws["N8"].value, ws["O8"].value],
            [ws["M9"].value, ws["N9"].value, ws["O9"].value],
        ],
        dtype=float,
    )

    # Read historical price series (A3:D1244) and reproduce Excel return/covariance logic
    price_records: List[Dict[str, Any]] = []
    for row in ws.iter_rows(min_row=3, max_row=ws.max_row, min_col=1, max_col=4, values_only=True):
        ex_date, p_dhg, p_bmp, p_gmd = row
        if ex_date is not None and p_dhg is not None and p_bmp is not None and p_gmd is not None:
            price_records.append(
                {
                    "Raw_Date": ex_date,
                    "DHG": float(p_dhg),
                    "BMP": float(p_bmp),
                    "GMD": float(p_gmd),
                }
            )

    # Read Monte Carlo simulated portfolios (L15:U1244)
    sim_records: List[Dict[str, Any]] = []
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
                    "Projected_Value_Yr5_Bn": float(
                        initial_capital_bn * ((1.0 + float(port_er)) ** horizon_years)
                    ),
                }
            )
    wb.close()

    # Reproduce Excel daily simple returns (=B3/B4-1) from descending price rows
    df_prices = pd.DataFrame(price_records)
    ret_dhg = df_prices["DHG"].iloc[:-1].to_numpy() / df_prices["DHG"].iloc[1:].to_numpy() - 1.0
    ret_bmp = df_prices["BMP"].iloc[:-1].to_numpy() / df_prices["BMP"].iloc[1:].to_numpy() - 1.0
    ret_gmd = df_prices["GMD"].iloc[:-1].to_numpy() / df_prices["GMD"].iloc[1:].to_numpy() - 1.0
    ret_matrix = np.column_stack([ret_dhg, ret_bmp, ret_gmd])

    recomputed_mu_vec = (1.0 + np.mean(ret_matrix, axis=0)) ** trading_days - 1.0
    recomputed_cov_mat = np.cov(ret_matrix, rowvar=False, ddof=0)

    # Validate exact agreement with Excel cells M3:O3 and M7:O9
    mu_max_diff = float(np.max(np.abs(recomputed_mu_vec - excel_mu_vec)))
    cov_max_diff = float(np.max(np.abs(recomputed_cov_mat - excel_cov_mat)))

    df_sim = pd.DataFrame(sim_records)
    df_sim["Sharpe_Proxy"] = (
        df_sim["Expected_Return"] - RISK_FREE_RATE_ANNUAL
    ) / df_sim["Volatility"]

    min_var_row = df_sim.loc[df_sim["Volatility"].idxmin()].to_dict()
    max_sharpe_row = df_sim.loc[df_sim["Sharpe_Proxy"].idxmax()].to_dict()

    orig_metrics = compute_portfolio_markowitz_pv(
        weights=APPROVED_WEIGHTS,
        mu_vec=recomputed_mu_vec,
        cov_mat_daily=recomputed_cov_mat,
        initial_capital_bn=initial_capital_bn,
        horizon_years=horizon_years,
        discount_rate=discount_rate,
        trading_days=trading_days,
    )
    approved_sharpe = (
        (orig_metrics["Expected_Return"] - RISK_FREE_RATE_ANNUAL)
        / orig_metrics["Volatility"]
    )

    df_efficient_frontier = compute_exact_efficient_frontier(
        mu_vec=recomputed_mu_vec,
        cov_mat_daily=recomputed_cov_mat,
        trading_days=trading_days,
        n_points=120,
    )

    return {
        "source_file": path.name,
        "sheet_name": "Efficient Frontier",
        "price_obs_count": int(len(df_prices)),
        "return_obs_count": int(len(ret_matrix)),
        "trading_days": trading_days,
        "initial_capital_bn": initial_capital_bn,
        "horizon_years": horizon_years,
        "discount_rate": discount_rate,
        "mu_vec": recomputed_mu_vec,
        "cov_matrix_daily": recomputed_cov_mat,
        "excel_mu_vec": excel_mu_vec,
        "excel_cov_matrix_daily": excel_cov_mat,
        "validation": {
            "mu_max_abs_diff": mu_max_diff,
            "cov_max_abs_diff": cov_max_diff,
            "matches_excel": bool(mu_max_diff < 1e-12 and cov_max_diff < 1e-15),
        },
        "asset_expected_returns": dict(zip(TICKERS, recomputed_mu_vec.tolist())),
        "df_sim": df_sim,
        "df_efficient_frontier": df_efficient_frontier,
        "min_var_ref": min_var_row,
        "max_sharpe_ref": max_sharpe_row,
        "original_weights": dict(APPROVED_WEIGHTS),
        "original_metrics": orig_metrics,
        "approved_metrics": {
            "Expected_Return": orig_metrics["Expected_Return"],
            "Variance": orig_metrics["Variance"],
            "Volatility": orig_metrics["Volatility"],
            "PV_at_11pct_Bn": orig_metrics["Present_Value_Bn"],
            "Projected_Value_Yr5_Bn": orig_metrics["Projected_Value_Yr5_Bn"],
            "Sharpe_Proxy": approved_sharpe,
        },
    }


def _parse_industry_worksheet(
    ws: Any,
    industry_name: str,
    sheet_name: str,
    ordered_tickers: List[str],
) -> Tuple[pd.DataFrame, Dict[str, str]]:
    """Parse one industry comparison sheet dynamically without hardcoded row indices."""
    catalog_by_excel = {
        item["excel_metric"].strip().lower(): item
        for item in INDUSTRY_METRIC_CATALOG
    }
    tickers_set = set(ordered_tickers)
    title_text = ""
    note_text = ""
    period_cols = list(INDUSTRY_REPORTING_PERIODS)
    current_excel_group = ""
    current_metric_raw = ""
    raw_records: List[Dict[str, Any]] = []

    for r_idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
        c0 = str(row[0]).strip() if row[0] is not None else ""
        if not c0:
            continue

        if r_idx == 1:
            title_text = c0
            continue
        if r_idx == 2:
            note_text = c0
            continue

        if len(row) > 1 and str(row[1]).strip() == "2021":
            current_excel_group = c0
            period_cols = [
                str(cell).strip()
                for cell in row[1 : 1 + len(INDUSTRY_REPORTING_PERIODS)]
                if cell is not None
            ]
            continue

        if c0 not in tickers_set and all(
            cell is None for cell in row[1 : 1 + len(period_cols)]
        ):
            current_metric_raw = c0
            continue

        if c0 in tickers_set and current_metric_raw:
            meta = catalog_by_excel.get(current_metric_raw.lower())
            if meta is None:
                continue
            rec: Dict[str, Any] = {
                "Industry": industry_name,
                "Sheet": sheet_name,
                "Group": meta["group"],
                "Excel_Group": current_excel_group,
                "Excel_Metric": meta["excel_metric"],
                "Metric": meta["label"],
                "Unit": meta["unit"],
                "Direction": meta["direction"],
                "Ticker": c0,
            }
            for idx, period in enumerate(period_cols):
                raw_val = row[idx + 1] if (idx + 1) < len(row) else None
                try:
                    rec[period] = float(raw_val) if raw_val is not None else np.nan
                except (TypeError, ValueError):
                    rec[period] = np.nan
            raw_records.append(rec)

    df_sheet = pd.DataFrame(raw_records)
    if df_sheet.empty:
        raise ValueError(
            f"No financial records parsed from worksheet '{sheet_name}'."
        )

    metric_order = [item["label"] for item in INDUSTRY_METRIC_CATALOG]
    df_sheet["Metric"] = pd.Categorical(
        df_sheet["Metric"], categories=metric_order, ordered=True
    )
    df_sheet["Ticker"] = pd.Categorical(
        df_sheet["Ticker"], categories=ordered_tickers, ordered=True
    )
    df_sheet = df_sheet.sort_values(["Metric", "Ticker"]).reset_index(drop=True)
    df_sheet["Metric"] = df_sheet["Metric"].astype(str)
    df_sheet["Ticker"] = df_sheet["Ticker"].astype(str)

    meta_info = {
        "title": title_text,
        "note": note_text,
        "sheet": sheet_name,
    }
    return df_sheet, meta_info


@st.cache_data(show_spinner=False)
def load_industry_comparison() -> Dict[str, Any]:
    """Load all 3 industry comparison sheets from Step 3.1 Main comparison.xlsx."""
    path = _resolve_workbook(["Step 3.1 Main comparison.xlsx"])
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)

    by_industry: Dict[str, pd.DataFrame] = {}
    sheet_meta: Dict[str, Dict[str, str]] = {}
    all_frames: List[pd.DataFrame] = []

    for industry_name, cfg in INDUSTRY_COMPANIES.items():
        sheet_name = cfg["sheet"]
        if sheet_name not in wb.sheetnames:
            wb.close()
            raise KeyError(
                f"Expected worksheet '{sheet_name}' not found in '{path.name}'. "
                f"Available sheets: {wb.sheetnames}"
            )
        df_ind, meta = _parse_industry_worksheet(
            ws=wb[sheet_name],
            industry_name=industry_name,
            sheet_name=sheet_name,
            ordered_tickers=cfg["tickers"],
        )
        by_industry[industry_name] = df_ind
        sheet_meta[industry_name] = meta
        all_frames.append(df_ind)

    wb.close()
    df_all = pd.concat(all_frames, ignore_index=True)

    return {
        "source_file": path.name,
        "periods": list(INDUSTRY_REPORTING_PERIODS),
        "industries": list(INDUSTRY_COMPANIES.keys()),
        "by_industry": by_industry,
        "sheet_meta": sheet_meta,
        "df_all": df_all,
    }


@st.cache_data(show_spinner=False)
def load_fundamental_comparison() -> Dict[str, Any]:
    """Backward-compatible alias returning the Step 3.1 industry comparison dataset."""
    return load_industry_comparison()
