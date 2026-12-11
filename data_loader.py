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


@st.cache_data(show_spinner=False)
def load_markowitz_frontier() -> Dict[str, Any]:
    """Load Monte Carlo efficient frontier portfolios, covariance, and valuation inputs."""
    path = _resolve_workbook(
        ["DHG_BMP_GMD_Markowitz_PV.xlsx", "DHG_BMP_GMD_Markowitz_PV (1).xlsx"]
    )
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    ws = wb["Efficient Frontier"]

    mu_vec = np.array(
        [ws["M3"].value, ws["N3"].value, ws["O3"].value], dtype=float
    )
    daily_std_vec = np.array(
        [ws["M4"].value, ws["N4"].value, ws["O4"].value], dtype=float
    )
    cov_mat = np.array(
        [
            [ws["M7"].value, ws["N7"].value, ws["O7"].value],
            [ws["M8"].value, ws["N8"].value, ws["O8"].value],
            [ws["M9"].value, ws["N9"].value, ws["O9"].value],
        ],
        dtype=float,
    )

    init_cap_bn = float(ws["W3"].value) if ws["W3"].value is not None else 5.0
    horizon_yrs = int(ws["W4"].value) if ws["W4"].value is not None else 5
    req_return = float(ws["W5"].value) if ws["W5"].value is not None else 0.11
    trading_days = 252

    sim_records = []
    for row in ws.iter_rows(
        min_row=15, max_row=ws.max_row, min_col=12, max_col=21, values_only=True
    ):
        port_id, _, _, _, w_dhg, w_bmp, w_gmd, port_std, port_er, pv_11 = row
        if port_id is not None and w_dhg is not None and port_std is not None:
            sim_records.append(
                {
                    "Portfolio_ID": int(port_id),
                    "Weight_DHG": float(w_dhg),
                    "Weight_BMP": float(w_bmp),
                    "Weight_GMD": float(w_gmd),
                    "Volatility": float(port_std),
                    "Variance": float(port_std) ** 2,
                    "Expected_Return": float(port_er),
                    "PV_at_11pct_Bn": float(pv_11),
                }
            )
    wb.close()

    df_sim = pd.DataFrame(sim_records)
    min_var_row = df_sim.loc[df_sim["Volatility"].idxmin()].to_dict()

    w_approved = np.array([APPROVED_WEIGHTS[t] for t in TICKERS], dtype=float)
    approved_er = float(w_approved @ mu_vec)
    approved_daily_var = float(w_approved @ cov_mat @ w_approved)
    approved_ann_var = approved_daily_var * trading_days
    approved_vol = float(np.sqrt(approved_ann_var))
    approved_pv_bn = init_cap_bn * ((1.0 + approved_er) / (1.0 + req_return)) ** horizon_yrs
    approved_fv_bn = init_cap_bn * ((1.0 + approved_er) ** horizon_yrs)

    return {
        "source_file": path.name,
        "sheet_name": "Efficient Frontier",
        "trading_days": trading_days,
        "initial_capital_bn": init_cap_bn,
        "horizon_years": horizon_yrs,
        "required_return": req_return,
        "asset_expected_returns": dict(zip(TICKERS, mu_vec.tolist())),
        "asset_daily_std": dict(zip(TICKERS, daily_std_vec.tolist())),
        "asset_annual_std": dict(
            zip(TICKERS, (daily_std_vec * np.sqrt(trading_days)).tolist())
        ),
        "cov_matrix_daily": cov_mat,
        "df_sim": df_sim,
        "min_var_ref": min_var_row,
        "approved_weights": dict(APPROVED_WEIGHTS),
        "approved_metrics": {
            "Expected_Return": approved_er,
            "Daily_Variance": approved_daily_var,
            "Annual_Variance": approved_ann_var,
            "Volatility": approved_vol,
            "PV_at_11pct_Bn": approved_pv_bn,
            "FV_at_Horizon_Bn": approved_fv_bn,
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
