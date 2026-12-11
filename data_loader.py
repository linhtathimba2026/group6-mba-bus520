"""Read-only Excel ingestion and standardized portfolio metric engine.

All Excel source files are opened strictly read-only and cached via @st.cache_data.
Portfolio calculations enforce the workbook's approved allocation
(DHG 58.7%, BMP 23.2%, GMD 18.1%) without modifying any source workbook.
"""

from pathlib import Path
from typing import Any, Dict, List, Tuple
import unicodedata
import numpy as np
import openpyxl
import pandas as pd
import streamlit as st

try:
    import portfolio_config as _pc
except ImportError:
    _pc = None  # type: ignore[assignment]

TICKERS = getattr(_pc, "TICKERS", ["DHG", "BMP", "GMD"])
APPROVED_WEIGHTS = getattr(
    _pc, "APPROVED_WEIGHTS", {"DHG": 0.587, "BMP": 0.232, "GMD": 0.181}
)
INITIAL_CAPITAL_VND = getattr(_pc, "INITIAL_CAPITAL_VND", 5_000_000_000)
HORIZON_YEARS = getattr(_pc, "HORIZON_YEARS", 5)
TARGET_ANNUAL_RETURN = getattr(_pc, "TARGET_ANNUAL_RETURN", 0.11)
RISK_FREE_RATE_ANNUAL = getattr(_pc, "RISK_FREE_RATE_ANNUAL", 0.055)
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

WORKBOOK_44B_CANDIDATES: List[str] = [
    "4.4B CHÂU ĐÃ LÀM LẠI.xlsx",
    "4.4B CHÂU GỘP SHEET.xlsx",
    "4.4B - 4 RATIOS (CHÂU).xlsx",
]

WORKBOOK_LINH_CANDIDATES: List[str] = [
    "LINH - STEP 4 UPDATE (2).xlsx",
    "LINH - STEP 4 UPDATE .xlsx",
    "LINH - STEP 4 UPDATE.xlsx",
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


def _resolve_workbook(candidates: List[str]) -> Path:
    """Locate an existing workbook matching NFC/NFD Unicode filenames across OS platforms."""
    normalized_candidates = [
        unicodedata.normalize("NFC", name).strip() for name in candidates
    ]
    search_dirs = [Path("."), Path(__file__).resolve().parent, Path("/mnt/data")]
    for cand in normalized_candidates:
        for directory in search_dirs:
            if not directory.exists():
                continue
            for entry in directory.iterdir():
                if entry.is_file():
                    norm_name = unicodedata.normalize("NFC", entry.name).strip()
                    if norm_name == cand:
                        return entry
    raise FileNotFoundError(
        f"Could not find any of {candidates} in project directory."
    )


def _find_row_containing(ws: Any, target_text: str, col_idx: int = 1, max_scan: int = 100) -> int:
    """Dynamically locate the 1-based row index containing target_text in col_idx."""
    target_low = target_text.strip().lower()
    for r in range(1, min(ws.max_row, max_scan) + 1):
        val = ws.cell(r, col_idx).value
        if val is not None and target_low in str(val).strip().lower():
            return r
    raise ValueError(f"Could not locate '{target_text}' in column {col_idx} of '{ws.title}'.")


@st.cache_data(show_spinner=False)
def load_44b_ratios_and_periods() -> Dict[str, Any]:
    """Load 4.4B CHÂU ĐÃ LÀM LẠI.xlsx (sheet '4.4B') and compute exact workbook ratios.

    Separates:
      - Simulation period (29 price dates -> 28 daily return observations)
      - Pre-investment period (1,241 price dates -> 1,240 daily return observations)
    Reads weights, risk-free rate (5.5%), and trading days/year (252) directly from cells.
    """
    path = _resolve_workbook(WORKBOOK_44B_CANDIDATES)
    wb = openpyxl.load_workbook(path, data_only=True, read_only=False)
    sheet_name = "4.4B" if "4.4B" in wb.sheetnames else wb.sheetnames[0]
    ws = wb[sheet_name]

    # Read INPUT block (rows 16-22 in 4.4B) dynamically by label
    input_map: Dict[str, float] = {}
    for r in range(15, 25):
        lbl = ws.cell(r, 1).value
        val = ws.cell(r, 2).value
        if lbl is not None and isinstance(val, (int, float)):
            input_map[str(lbl).strip().lower()] = float(val)

    weights = {
        "DHG": input_map.get("weight – dhg", input_map.get("weight - dhg", APPROVED_WEIGHTS["DHG"])),
        "BMP": input_map.get("weight – bmp", input_map.get("weight - bmp", APPROVED_WEIGHTS["BMP"])),
        "GMD": input_map.get("weight – gmd", input_map.get("weight - gmd", APPROVED_WEIGHTS["GMD"])),
    }
    rf_annual = input_map.get("risk-free rate rf (annual)", 0.055)
    trading_days = int(round(input_map.get("trading days per year (n)", 252)))

    # Locate SIMULATION PERIOD and PRE-INVESTMENT PERIOD header rows dynamically
    sim_banner_row = _find_row_containing(ws, "SIMULATION PERIOD", col_idx=1, max_scan=40)
    sim_header_row = sim_banner_row + 1
    pre_banner_row = _find_row_containing(ws, "PRE-INVESTMENT PERIOD", col_idx=1, max_scan=90)
    pre_header_row = pre_banner_row + 1

    def _extract_block(start_row: int, end_row: int) -> pd.DataFrame:
        records: List[Dict[str, Any]] = []
        for r in range(start_row, end_row + 1):
            dt_val = pd.to_datetime(ws.cell(r, 1).value, errors="coerce")
            vn_val = ws.cell(r, 2).value
            dhg_val = ws.cell(r, 3).value
            bmp_val = ws.cell(r, 4).value
            gmd_val = ws.cell(r, 5).value
            if pd.isna(dt_val) or vn_val is None or dhg_val is None:
                continue
            records.append(
                {
                    "Date": dt_val,
                    "VN-Index": float(vn_val),
                    "DHG": float(dhg_val),
                    "BMP": float(bmp_val),
                    "GMD": float(gmd_val),
                    "r_VNIndex_xl": pd.to_numeric(ws.cell(r, 6).value, errors="coerce"),
                    "r_DHG_xl": pd.to_numeric(ws.cell(r, 7).value, errors="coerce"),
                    "r_BMP_xl": pd.to_numeric(ws.cell(r, 8).value, errors="coerce"),
                    "r_GMD_xl": pd.to_numeric(ws.cell(r, 9).value, errors="coerce"),
                    "r_Portfolio_xl": pd.to_numeric(ws.cell(r, 10).value, errors="coerce"),
                    "Active_Return_xl": pd.to_numeric(ws.cell(r, 11).value, errors="coerce"),
                }
            )
        df_blk = pd.DataFrame(records).sort_values("Date").reset_index(drop=True)
        # Recompute returns using exact Excel formulas: Bt/Bt-1 - 1 and weighted sum
        df_blk["r_VNIndex"] = df_blk["VN-Index"].pct_change()
        for t in TICKERS:
            df_blk[f"r_{t}"] = df_blk[t].pct_change()
        df_blk["r_Portfolio"] = sum(weights[t] * df_blk[f"r_{t}"] for t in TICKERS)
        df_blk["Active_Return"] = df_blk["r_Portfolio"] - df_blk["r_VNIndex"]
        df_blk["Portfolio_100"] = 100.0 * (1.0 + df_blk["r_Portfolio"].fillna(0.0)).cumprod()
        df_blk["VNIndex_100"] = 100.0 * (1.0 + df_blk["r_VNIndex"].fillna(0.0)).cumprod()
        return df_blk

    df_sim = _extract_block(sim_header_row + 1, pre_banner_row - 1)
    df_pre = _extract_block(pre_header_row + 1, ws.max_row)

    # Read cached workbook summary cells (H5:I21) for validation cross-check
    xl_cached = {
        "sim_obs": ws["H5"].value,
        "pre_obs": ws["H6"].value,
        "avg_daily_rp": ws["H8"].value,
        "avg_daily_rm": ws["I8"].value,
        "ann_rp": ws["H9"].value,
        "ann_rm": ws["I9"].value,
        "daily_vol_p": ws["H11"].value,
        "daily_vol_m": ws["I11"].value,
        "ann_vol_p": ws["H12"].value,
        "ann_vol_m": ws["I12"].value,
        "beta_p": ws["H13"].value,
        "beta_p_pre": ws["H14"].value,
        "daily_te": ws["H15"].value,
        "ann_te": ws["H16"].value,
        "sharpe_p": ws["H18"].value,
        "sharpe_m": ws["I18"].value,
        "treynor_p": ws["H19"].value,
        "treynor_m": ws["I19"].value,
        "jensens_alpha": ws["H20"].value,
        "info_ratio": ws["H21"].value,
    }
    wb.close()

    # Recompute all ratios from scratch using the exact workbook formulas
    sim_valid = df_sim.dropna(subset=["r_Portfolio", "r_VNIndex"]).copy()
    pre_valid = df_pre.dropna(subset=["r_Portfolio", "r_VNIndex"]).copy()

    sim_obs = int(len(sim_valid))
    pre_obs = int(len(pre_valid))

    rp_sim = sim_valid["r_Portfolio"].to_numpy(dtype=float)
    rm_sim = sim_valid["r_VNIndex"].to_numpy(dtype=float)
    active_sim = rp_sim - rm_sim

    avg_daily_rp = float(np.mean(rp_sim))
    avg_daily_rm = float(np.mean(rm_sim))

    ann_rp = (1.0 + avg_daily_rp) ** trading_days - 1.0
    ann_rm = (1.0 + avg_daily_rm) ** trading_days - 1.0

    daily_vol_p = float(np.std(rp_sim, ddof=1))
    daily_vol_m = float(np.std(rm_sim, ddof=1))
    ann_vol_p = daily_vol_p * np.sqrt(trading_days)
    ann_vol_m = daily_vol_m * np.sqrt(trading_days)

    # Simulation portfolio beta: SLOPE(daily Rp, daily Rm)
    cov_sim = float(np.cov(rp_sim, rm_sim, ddof=1)[0, 1])
    var_m_sim = float(np.var(rm_sim, ddof=1))
    beta_p = cov_sim / var_m_sim if var_m_sim > 0 else np.nan

    # Pre-investment portfolio beta: SUM(wi * SLOPE(Ri,pre, Rm,pre))
    rm_pre = pre_valid["r_VNIndex"].to_numpy(dtype=float)
    var_m_pre = float(np.var(rm_pre, ddof=1))
    asset_betas_pre: Dict[str, float] = {}
    for t in TICKERS:
        ri_pre = pre_valid[f"r_{t}"].to_numpy(dtype=float)
        cov_i = float(np.cov(ri_pre, rm_pre, ddof=1)[0, 1])
        asset_betas_pre[t] = cov_i / var_m_pre if var_m_pre > 0 else np.nan
    beta_p_pre = float(sum(weights[t] * asset_betas_pre[t] for t in TICKERS))

    # Tracking error: STDEV.S(daily Rp - daily Rm) * SQRT(n)
    daily_te = float(np.std(active_sim, ddof=1))
    ann_te = daily_te * np.sqrt(trading_days)

    # Four Ratios (exact workbook formulas)
    sharpe_p = (ann_rp - rf_annual) / ann_vol_p if ann_vol_p > 0 else np.nan
    sharpe_m = (ann_rm - rf_annual) / ann_vol_m if ann_vol_m > 0 else np.nan

    treynor_p = (ann_rp - rf_annual) / beta_p if beta_p != 0 else np.nan
    treynor_m = (ann_rm - rf_annual) / 1.0

    jensens_alpha = ann_rp - (rf_annual + beta_p_pre * (ann_rm - rf_annual))
    info_ratio = (ann_rp - ann_rm) / ann_te if ann_te > 0 else np.nan

    metrics = {
        "weights": weights,
        "rf_annual": rf_annual,
        "rf_daily": (1.0 + rf_annual) ** (1.0 / trading_days) - 1.0,
        "trading_days": trading_days,
        "sim_obs": sim_obs,
        "pre_obs": pre_obs,
        "sim_start_date": df_sim["Date"].min(),
        "sim_end_date": df_sim["Date"].max(),
        "pre_start_date": df_pre["Date"].min(),
        "pre_end_date": df_pre["Date"].max(),
        "avg_daily_rp": avg_daily_rp,
        "avg_daily_rm": avg_daily_rm,
        "ann_rp": ann_rp,
        "ann_rm": ann_rm,
        "daily_vol_p": daily_vol_p,
        "daily_vol_m": daily_vol_m,
        "ann_vol_p": ann_vol_p,
        "ann_vol_m": ann_vol_m,
        "beta_p": beta_p,
        "beta_p_pre": beta_p_pre,
        "asset_betas_pre": asset_betas_pre,
        "daily_te": daily_te,
        "ann_te": ann_te,
        "sharpe_p": sharpe_p,
        "sharpe_m": sharpe_m,
        "treynor_p": treynor_p,
        "treynor_m": treynor_m,
        "jensens_alpha": jensens_alpha,
        "info_ratio": info_ratio,
    }

    return {
        "source_file": path.name,
        "sheet_name": sheet_name,
        "df_sim": df_sim,
        "df_pre": df_pre,
        "metrics": metrics,
        "xl_cached": xl_cached,
    }


@st.cache_data(show_spinner=False)
def load_five_year_history() -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Load 5-year pre-investment daily prices & returns for Sections 01 & 03."""
    bundle = load_44b_ratios_and_periods()
    df_pre = bundle["df_pre"].copy()
    for t in TICKERS:
        df_pre[f"{t}_100"] = 100.0 * (1.0 + df_pre[f"r_{t}"].fillna(0.0)).cumprod()
    meta = {
        "source_file": bundle["source_file"],
        "sheet_name": bundle["sheet_name"],
        "start_date": df_pre["Date"].min(),
        "end_date": df_pre["Date"].max(),
        "obs_count": int(df_pre["r_Portfolio"].dropna().shape[0]),
    }
    return df_pre, meta


def compute_performance_ratios(df_slice: pd.DataFrame) -> Dict[str, float]:
    """Compute standardized annualized return, risk, and 4 performance ratios on any slice."""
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
    """Load live portfolio monitoring, stop-loss calibration, benchmark, and scenario sheets."""
    path = _resolve_workbook(WORKBOOK_LINH_CANDIDATES)
    wb = openpyxl.load_workbook(path, data_only=True, read_only=False)

    # 1. Sheet '4.2-4.3': Daily prices, returns, stop-loss status (Cols A:M)
    ws_42 = wb["4.2-4.3"]
    daily_records: List[Dict[str, Any]] = []
    for r in range(2, ws_42.max_row + 1):
        dt_val = pd.to_datetime(ws_42.cell(r, 1).value, errors="coerce")
        dhg_px = ws_42.cell(r, 2).value
        bmp_px = ws_42.cell(r, 3).value
        gmd_px = ws_42.cell(r, 4).value
        if pd.isna(dt_val) or not isinstance(dhg_px, (int, float)):
            break
        daily_records.append(
            {
                "DATE": dt_val,
                "DHG": float(dhg_px),
                "BMP": float(bmp_px),
                "GMD": float(gmd_px),
                "daily return DHG": pd.to_numeric(ws_42.cell(r, 5).value, errors="coerce"),
                "daily return BMP": pd.to_numeric(ws_42.cell(r, 6).value, errors="coerce"),
                "daily return GMD": pd.to_numeric(ws_42.cell(r, 7).value, errors="coerce"),
                "DHG % Change": pd.to_numeric(ws_42.cell(r, 8).value, errors="coerce"),
                "DHG Stop-Loss (>10%)": ws_42.cell(r, 9).value,
                "BMP % Change": pd.to_numeric(ws_42.cell(r, 10).value, errors="coerce"),
                "BMP Stop-Loss (>10%)": ws_42.cell(r, 11).value,
                "GMD % Change": pd.to_numeric(ws_42.cell(r, 12).value, errors="coerce"),
                "GMD Stop-Loss (>15%)": ws_42.cell(r, 13).value,
            }
        )
    df_stop = pd.DataFrame(daily_records).sort_values("DATE").reset_index(drop=True)

    # Read approved weights from rows 33-35 (A35:C35)
    weights = {
        "DHG": float(ws_42["A35"].value or APPROVED_WEIGHTS["DHG"]),
        "BMP": float(ws_42["B35"].value or APPROVED_WEIGHTS["BMP"]),
        "GMD": float(ws_42["C35"].value or APPROVED_WEIGHTS["GMD"]),
    }

    # Read lot execution table (O1:U6)
    exec_records: List[Dict[str, Any]] = []
    for r in range(2, 7):
        stk = ws_42.cell(r, 15).value
        if stk is None:
            continue
        exec_records.append(
            {
                "Stock": str(stk).strip(),
                "Weight": pd.to_numeric(ws_42.cell(r, 16).value, errors="coerce"),
                "Capital": pd.to_numeric(ws_42.cell(r, 17).value, errors="coerce"),
                "Price on 26/10": pd.to_numeric(ws_42.cell(r, 18).value, errors="coerce"),
                "Quantity": pd.to_numeric(ws_42.cell(r, 19).value, errors="coerce"),
                "Value": pd.to_numeric(ws_42.cell(r, 20).value, errors="coerce"),
                "Actual Weight": pd.to_numeric(ws_42.cell(r, 21).value, errors="coerce"),
            }
        )
    df_exec = pd.DataFrame(exec_records)

    lot_rows = df_exec[df_exec["Stock"].isin(TICKERS)].set_index("Stock")
    shares = {t: float(lot_rows.loc[t, "Quantity"]) for t in TICKERS}
    init_capital = float(
        df_exec.loc[df_exec["Stock"] == "TOTAL", "Capital"].iloc[0]
        if "TOTAL" in df_exec["Stock"].values
        else INITIAL_CAPITAL_VND
    )
    invested_init = sum(
        float(lot_rows.loc[t, "Price on 26/10"]) * shares[t] for t in TICKERS
    )
    residual_cash = float(
        df_exec.loc[df_exec["Stock"] == "Cash remain", "Value"].iloc[0]
        if "Cash remain" in df_exec["Stock"].values
        else (init_capital - invested_init)
    )

    # Read Stop-Loss Calibration & Risk Budgeting table (dynamically located around row 47-51)
    calib_title_row = _find_row_containing(ws_42, "STOP-LOSS CALIBRATION", col_idx=1, max_scan=60)
    calib_header_row = calib_title_row + 1
    calib_records: List[Dict[str, Any]] = []
    for r in range(calib_header_row + 1, calib_header_row + 4):
        stk = str(ws_42.cell(r, 1).value).strip()
        calib_records.append(
            {
                "Stock": stk,
                "1Y Daily Stdev": float(ws_42.cell(r, 2).value),
                "10D Vol (1σ)": float(ws_42.cell(r, 3).value),
                "1.5σ": float(ws_42.cell(r, 4).value),
                "2σ": float(ws_42.cell(r, 5).value),
                "2.5σ": float(ws_42.cell(r, 6).value),
                "Final Stop-Loss": float(ws_42.cell(r, 7).value),
                "Entry Price": float(ws_42.cell(r, 8).value),
                "Stop-Loss Price": float(ws_42.cell(r, 9).value),
                "Actual Weight": float(ws_42.cell(r, 10).value),
                "Max Loss (VND)": float(ws_42.cell(r, 11).value),
                "Portfolio DD Contrib.": float(ws_42.cell(r, 12).value),
            }
        )
    df_calib = pd.DataFrame(calib_records)
    calib_by_ticker = df_calib.set_index("Stock").to_dict(orient="index")

    # Apply workbook stop-loss thresholds and compute daily portfolio values & drift
    for t in TICKERS:
        entry_px = float(df_stop.loc[0, t])
        sl_mag = float(calib_by_ticker[t]["Final Stop-Loss"])  # e.g., 0.10 or 0.15
        thresh = -abs(sl_mag)
        df_stop[f"{t}_daily_ret"] = df_stop[t].pct_change()
        df_stop[f"{t}_cum_chg"] = (df_stop[t] - entry_px) / entry_px
        df_stop[f"{t}_sl_thresh"] = thresh
        df_stop[f"{t}_sl_price"] = entry_px * (1.0 + thresh)
        df_stop[f"{t}_xl_status"] = np.where(
            df_stop[f"{t}_cum_chg"] <= thresh,
            "TRIGGER STOP-LOSS (Sell)",
            "Safe - Hold",
        )
        # 3-tier monitoring status: Triggered (<= thresh), Warning (within 3% buffer), Safe - Hold
        df_stop[f"{t}_status"] = np.select(
            [
                df_stop[f"{t}_cum_chg"] <= thresh,
                df_stop[f"{t}_cum_chg"] <= (thresh + 0.03),
            ],
            [
                "Stop-Loss Triggered",
                "Warning",
            ],
            default="Safe – Hold",
        )
        df_stop[f"{t}_val_VND"] = df_stop[t] * 1000.0 * shares[t]
        df_stop[f"{t}_pnl_VND"] = df_stop[f"{t}_val_VND"] - float(lot_rows.loc[t, "Value"])

    df_stop["Equity_Value_VND"] = sum(df_stop[f"{t}_val_VND"] for t in TICKERS)
    df_stop["Portfolio_Value_VND"] = df_stop["Equity_Value_VND"] + residual_cash
    df_stop["Portfolio_PnL_VND"] = df_stop["Portfolio_Value_VND"] - init_capital
    df_stop["Portfolio_Cum_Return"] = df_stop["Portfolio_PnL_VND"] / init_capital
    df_stop["Portfolio_Daily_Return"] = df_stop["Portfolio_Value_VND"].pct_change()

    for t in TICKERS:
        df_stop[f"{t}_actual_weight"] = df_stop[f"{t}_val_VND"] / df_stop["Equity_Value_VND"]

    # 2. Sheet '4.4 Benchmark': Portfolio vs VN-Index performance
    ws_bm = wb["4.4 Benchmark"]
    bm_records: List[Dict[str, Any]] = []
    for r in range(2, ws_bm.max_row + 1):
        dt_val = pd.to_datetime(ws_bm.cell(r, 1).value, errors="coerce")
        vn_val = ws_bm.cell(r, 2).value
        if pd.isna(dt_val) or not isinstance(vn_val, (int, float)):
            break
        bm_records.append(
            {
                "Date": dt_val,
                "VN-INDEX": float(vn_val),
                "DHG": float(ws_bm.cell(r, 3).value),
                "BMP": float(ws_bm.cell(r, 4).value),
                "GMD": float(ws_bm.cell(r, 5).value),
                "Index_100_xl": pd.to_numeric(ws_bm.cell(r, 11).value, errors="coerce"),
                "Portfolio_100_xl": pd.to_numeric(ws_bm.cell(r, 12).value, errors="coerce"),
            }
        )
    df_bench = pd.DataFrame(bm_records).sort_values("Date").reset_index(drop=True)
    df_bench["r_VNIndex"] = df_bench["VN-INDEX"].pct_change()
    for t in TICKERS:
        df_bench[f"r_{t}"] = df_bench[t].pct_change()
    df_bench["r_Portfolio"] = sum(weights[t] * df_bench[f"r_{t}"] for t in TICKERS)
    df_bench["VNIndex_100"] = 100.0 * (1.0 + df_bench["r_VNIndex"].fillna(0.0)).cumprod()
    df_bench["Portfolio_100"] = 100.0 * (1.0 + df_bench["r_Portfolio"].fillna(0.0)).cumprod()
    df_bench["VNIndex_Cum_Return"] = (df_bench["VNIndex_100"] - 100.0) / 100.0
    df_bench["Portfolio_Cum_Return"] = (df_bench["Portfolio_100"] - 100.0) / 100.0

    # 3. Sheet 'Sheet1': 1-Year Pre-Investment Calibration Data (N = 246 return obs)
    ws_s1 = wb["Sheet1"]
    s1_records: List[Dict[str, Any]] = []
    for r in range(2, ws_s1.max_row + 1):
        dt_val = pd.to_datetime(ws_s1.cell(r, 1).value, errors="coerce")
        vn_val = ws_s1.cell(r, 2).value
        if pd.isna(dt_val) or not isinstance(vn_val, (int, float)):
            break
        s1_records.append(
            {
                "Date": dt_val,
                "VN-INDEX": float(vn_val),
                "DHG": float(ws_s1.cell(r, 3).value),
                "BMP": float(ws_s1.cell(r, 4).value),
                "GMD": float(ws_s1.cell(r, 5).value),
            }
        )
    df_sheet1 = pd.DataFrame(s1_records).sort_values("Date").reset_index(drop=True)

    # 4. Sheet 'Scenerio Analysis': Bear, Base, and Bull 5-year projections (2026-2031)
    ws_sc = wb["Scenerio Analysis"]
    scen_rows: List[Dict[str, Any]] = []
    for r in range(2, 7):
        lbl = ws_sc.cell(r, 1).value
        if lbl is None:
            continue
        scen_rows.append(
            {
                "Stock / Benchmark": str(lbl).strip(),
                "Weight": pd.to_numeric(ws_sc.cell(r, 2).value, errors="coerce"),
                "Initial Capital (VND)": float(ws_sc.cell(r, 3).value),
                "Bear Case": float(ws_sc.cell(r, 4).value),
                "Base Case": float(ws_sc.cell(r, 5).value),
                "Bull Case": float(ws_sc.cell(r, 6).value),
            }
        )
    df_scen = pd.DataFrame(scen_rows)
    wb.close()

    cagr_map: Dict[str, Dict[str, float]] = {}
    init_cap_map: Dict[str, float] = {}
    for _, row in df_scen.iterrows():
        name = str(row["Stock / Benchmark"]).strip()
        init_cap_map[name] = float(row["Initial Capital (VND)"])
        cagr_map[name] = {
            "Bear Case": float(row["Bear Case"]),
            "Base Case": float(row["Base Case"]),
            "Bull Case": float(row["Bull Case"]),
        }

    # Exact Excel formula: SUMPRODUCT($B$2:$B$4, CAGR_scenario)
    portfolio_cagrs = {
        scen: float(sum(weights[t] * cagr_map[t][scen] for t in TICKERS))
        for scen in ["Bear Case", "Base Case", "Bull Case"]
    }

    return {
        "source_file": path.name,
        "weights": weights,
        "initial_capital_vnd": init_capital,
        "df_stop": df_stop,
        "df_exec": df_exec,
        "df_calib": df_calib,
        "calib_by_ticker": calib_by_ticker,
        "shares": shares,
        "residual_cash": residual_cash,
        "df_bench": df_bench,
        "df_sheet1": df_sheet1,
        "df_scen": df_scen,
        "cagr_map": cagr_map,
        "init_cap_map": init_cap_map,
        "portfolio_cagrs": portfolio_cagrs,
    }


@st.cache_data(show_spinner=False)
def load_section04_data() -> Dict[str, Any]:
    """Unified Section 04 data bundle combining 4.4B ratios and LINH monitoring/scenarios."""
    ratios_bundle = load_44b_ratios_and_periods()
    mon_bundle = load_monitoring_and_scenarios()
    return {
        "ratios": ratios_bundle,
        "monitoring": mon_bundle,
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
