"""Main Streamlit entrypoint for Group 6 – MBA BUS520 Portfolio Dashboard."""

import importlib
import streamlit as st

try:
    import portfolio_config as _pc
except ImportError:
    _pc = None  # type: ignore[assignment]

APPROVED_WEIGHTS = getattr(
    _pc, "APPROVED_WEIGHTS", {"DHG": 0.587, "BMP": 0.232, "GMD": 0.181}
)
INITIAL_CAPITAL_VND = getattr(_pc, "INITIAL_CAPITAL_VND", 5_000_000_000)


def inject_global_styles() -> None:
    """Apply dashboard styling with preserved orange sidebar and scoped date-input CSS."""
    st.markdown(
        """
        <style>
        /* Orange Left Sidebar Theme */
        [data-testid="stSidebar"] {
            background: linear-gradient(180deg, #E65100 0%, #D84315 100%) !important;
        }
        [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
        [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] span,
        [data-testid="stSidebar"] [data-testid="stWidgetLabel"] p,
        [data-testid="stSidebar"] [data-testid="stRadio"] label p {
            color: #FFFFFF !important;
        }

        /* Approved Investment Capital Card in Sidebar */
        .sidebar-capital-card {
            background: rgba(255, 255, 255, 0.14);
            border: 1px solid rgba(255, 255, 255, 0.28);
            border-radius: 10px;
            padding: 14px 16px;
            margin-top: 12px;
            margin-bottom: 12px;
            color: #FFFFFF;
        }
        .sidebar-capital-title {
            font-size: 0.78rem;
            font-weight: 700;
            letter-spacing: 0.05em;
            text-transform: uppercase;
            color: rgba(255, 255, 255, 0.90);
            margin-bottom: 4px;
        }
        .sidebar-capital-amount {
            font-size: 1.32rem;
            font-weight: 800;
            color: #FFFFFF;
            margin-bottom: 6px;
        }
        .sidebar-capital-weights {
            font-size: 0.80rem;
            color: rgba(255, 255, 255, 0.95);
            line-height: 1.45;
        }

        /* Scoped st.date_input DOM Fix (Sidebar & Main Content) */
        [data-testid="stSidebar"] [data-testid="stDateInput"] [data-testid="stWidgetLabel"],
        [data-testid="stSidebar"] [data-testid="stDateInput"] [data-testid="stWidgetLabel"] p,
        [data-testid="stSidebar"] [data-testid="stDateInput"] label,
        [data-testid="stSidebar"] [data-testid="stDateInput"] label p {
            color: #FFFFFF !important;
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


def _render_section_module(candidate_modules: list[str]) -> None:
    """Import and execute the requested section module without altering other sections."""
    last_err: Exception | None = None
    for mod_name in candidate_modules:
        try:
            mod = importlib.import_module(mod_name)
            for fn_name in ("render_page", "render", "main", "show"):
                fn = getattr(mod, fn_name, None)
                if callable(fn):
                    fn()
                    return
        except ModuleNotFoundError as exc:
            last_err = exc
            continue
    if last_err is not None:
        raise last_err


def main() -> None:
    st.set_page_config(
        page_title="MBA BUS520 | Group 6 Portfolio Dashboard",
        page_icon="📊",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    inject_global_styles()

    sections = {
        "01. Executive Summary": [
            "pages.page_01_executive_summary",
            "pages.section_01",
            "page_01_executive_summary",
        ],
        "02. Industry & Peer Analysis": [
            "pages.page_02_industry_analysis",
            "pages.page_02_peer_comparison",
            "pages.section_02",
        ],
        "03. Portfolio Optimization": [
            "pages.page_03_portfolio_optimization",
            "pages.section_03",
            "page_03_portfolio_optimization",
        ],
        "04. Performance & Risk Monitoring": [
            "pages.page_04_performance_monitoring",
            "pages.page_04_risk_monitoring",
            "pages.section_04",
        ],
    }

    with st.sidebar:
        st.markdown("## MBA BUS520 • Group 6")
        st.caption("Vietnam Equity Portfolio Management Dashboard")
        st.markdown("---")

        selected_section = st.radio(
            "Dashboard Navigation",
            options=list(sections.keys()),
            index=2,
            key="main_nav_section",
        )

        st.markdown("---")
        cap_bn = INITIAL_CAPITAL_VND / 1e9
        w_dhg = APPROVED_WEIGHTS["DHG"] * 100.0
        w_bmp = APPROVED_WEIGHTS["BMP"] * 100.0
        w_gmd = APPROVED_WEIGHTS["GMD"] * 100.0
        st.markdown(
            f"""
            <div class="sidebar-capital-card">
                <div class="sidebar-capital-title">Approved Investment Capital</div>
                <div class="sidebar-capital-amount">VND {cap_bn:,.2f} Billion</div>
                <div class="sidebar-capital-weights">
                    <strong>Approved Benchmark Weights:</strong><br/>
                    DHG {w_dhg:.1f}% &bull; BMP {w_bmp:.1f}% &bull; GMD {w_gmd:.1f}%<br/>
                    Horizon: 5 Years &bull; Hurdle: 11.0%
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    _render_section_module(sections[selected_section])


if __name__ == "__main__":
    main()
