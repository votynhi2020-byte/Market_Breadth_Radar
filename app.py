
from pathlib import Path
import pandas as pd
import streamlit as st
import sqlite3
import plotly.express as px
import textwrap
import io
from contextlib import redirect_stdout
import plotly.graph_objects as go
from src.update_pipeline import run_update
# ============================================================
# 1. CẤU HÌNH
# ============================================================

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"

st.set_page_config(
    page_title="Market Breadth Radar VN",
    page_icon="📡",
    layout="wide"
)

# ============================================================
# CSS: CỐ ĐỊNH THANH ĐIỀU HƯỚNG KHI CUỘN TRANG
# ============================================================


st.markdown("""
<style>

/* Cố định phần tiêu đề hệ thống */
.st-key-mbr_header {
    position: sticky;
    top: 0;
    z-index: 1001;
    background: var(--background-color);
    padding-top: 8px;
    padding-bottom: 8px;
    border-bottom: 1px solid rgba(128,128,128,0.2);
}

/* Cố định thanh điều hướng ngay dưới phần tiêu đề */
div[data-testid="stTabs"] div[data-testid="stTabsHeader"] {
    position: sticky;
    top: 155px;
    z-index: 1000;
    background: var(--background-color);
    padding-top: 8px;
    padding-bottom: 8px;
    border-bottom: 1px solid rgba(128,128,128,0.25);
}

/* Thiết kế tab */
div[data-testid="stTabs"] div[data-testid="stTabsHeader"] [role="tab"] {
    padding: 10px 14px;
    font-size: 14px;
    font-weight: 500;
}

div[data-testid="stTabs"] div[data-testid="stTabsHeader"] [role="tab"]:hover {
    color: #DC2626;
}

div[data-testid="stTabs"] div[data-testid="stTabsHeader"] [aria-selected="true"] {
    font-weight: 700;
}

div[data-testid="stTabs"] div[data-testid="stTabContent"] {
    padding-top: 20px;
}

</style>
""", unsafe_allow_html=True)


# ============================================================
# 2. ĐỌC DỮ LIỆU TRỰC TIẾP TỪ SQLITE
# ============================================================

DB_PATH = DATA_DIR / "market_data.db"

TABLES = {
    "breadth": "market_breadth_daily",
    "sector": "sector_ranking_latest",
    "trend": "trend_ranking_latest",
    "trend_history": "trend_market_daily",
    "alerts": "divergence_alerts",
    "signals": "combined_market_signals",
    "summary": "combined_market_summary", 
        # Dữ liệu kiểm định lịch sử
    "validation_daily": "market_validation_daily",
    "validation_summary": "market_validation_summary",
    "validation_cases": "market_validation_cases"
}


@st.cache_data
def load_table(table_name):
    """Đọc dữ liệu từ một bảng SQLite."""

    if not DB_PATH.exists():
        return pd.DataFrame()

    allowed_tables = set(TABLES.values())

    if table_name not in allowed_tables:
        return pd.DataFrame()

    try:
        with sqlite3.connect(DB_PATH) as conn:

            table_exists = pd.read_sql_query(
                """
                SELECT name
                FROM sqlite_master
                WHERE type = 'table'
                  AND name = ?
                """,
                conn,
                params=[table_name]
            )

            if table_exists.empty:
                return pd.DataFrame()

            df = pd.read_sql_query(
                f'SELECT * FROM "{table_name}"',
                conn
            )

        if "trading_date" in df.columns:
            df["trading_date"] = pd.to_datetime(
                df["trading_date"],
                errors="coerce"
            )

        return df

    except Exception as error:
        st.warning(
            f"Không thể đọc bảng {table_name}: {error}"
        )
        return pd.DataFrame()


data = {
    key: load_table(table_name)
    for key, table_name in TABLES.items()
}

breadth = data["breadth"]
sector = data["sector"]
trend = data["trend"]
trend_history = data["trend_history"]
alerts = data["alerts"]
signals = data["signals"]
summary = data["summary"]

# ============================================================
# 3. HÀM HỖ TRỢ
# ============================================================

def number(value, default=0):

    result = pd.to_numeric(value, errors="coerce")

    if pd.isna(result):
        return default

    return float(result)


def latest_date(df):

    if df.empty or "trading_date" not in df.columns:
        return None

    return df["trading_date"].max()


def filter_latest(df, date):

    if df.empty or date is None:
        return pd.DataFrame()

    if "trading_date" not in df.columns:
        return df.copy()

    return df[df["trading_date"] == date].copy()


def format_number(value, digits=2):

    if pd.isna(value):
        return "—"

    return f"{value:,.{digits}f}"


# ============================================================
# 4. XÁC ĐỊNH NGÀY PHÂN TÍCH
# ============================================================

analysis_date = latest_date(summary)

if analysis_date is None:
    analysis_date = latest_date(breadth)

if analysis_date is None:
    st.error("Không tìm thấy dữ liệu thị trường.")
    st.stop()


breadth_today = filter_latest(breadth, analysis_date)
sector_today = filter_latest(sector, analysis_date)
trend_today = filter_latest(trend, analysis_date)
signals_today = filter_latest(signals, analysis_date)
summary_today = filter_latest(summary, analysis_date)

if summary_today.empty:
    st.error(
        "Không tìm thấy dữ liệu tổng hợp cho ngày phân tích. "
        "Hãy chạy lại market_confirmation.py."
    )
    st.stop()

summary_row = summary_today.iloc[0]
# ============================================================
# HEADER: THÔNG TIN HỆ THỐNG
# ============================================================

with st.container(key="mbr_header"):

    st.title("📡 MARKET BREADTH RADAR VIETNAM")

    st.markdown(
        "Hệ thống phân tích độ rộng, xu hướng và sức khỏe "
        "thị trường chứng khoán Việt Nam."
    )

    st.caption(
        f"Dữ liệu phân tích gần nhất: "
        f"{analysis_date.strftime('%d/%m/%Y')}"
    )

    market_state = str(summary_row["market_state"])

    if market_state == "RỦI RO CAO":
        st.error(f"TRẠNG THÁI THỊ TRƯỜNG: {market_state}")
    elif market_state == "THẬN TRỌNG":
        st.warning(f"TRẠNG THÁI THỊ TRƯỜNG: {market_state}")
    else:
        st.success(f"TRẠNG THÁI THỊ TRƯỜNG: {market_state}")
# ============================================================
# THANH ĐIỀU HƯỚNG
# ============================================================

tab1, tab2, tab3, tab4, tab5, tab6, tab7, tab8, tab9= st.tabs([
    "Tổng quan",
    "Độ rộng thị trường",
    "Xu hướng giá",
    "Sức khỏe ngành",
    "Tín hiệu cảnh báo",
    "Đánh giá thị trường",
    "Kiểm định lịch sử",
    "Dữ liệu",
    "📖 Hướng dẫn sử dụng"
])


# ============================================================
# 5. SIDEBAR
# ============================================================

st.sidebar.title("📡 MARKET BREADTH RADAR VN")

st.sidebar.caption(
    "Hệ thống giám sát thị trường chứng khoán Việt Nam"
)

st.sidebar.markdown("---")

st.sidebar.write(
    f"**Ngày dữ liệu:** {analysis_date.strftime('%d/%m/%Y')}"
)

st.sidebar.markdown("---")

st.sidebar.subheader("Tình trạng dữ liệu SQLite")

if DB_PATH.exists():

    for key, table_name in TABLES.items():

        df = data[key]

        exists = not df.empty

        st.sidebar.write(
            f"{'🟢' if exists else '🔴'} {table_name}"
        )

else:
    st.sidebar.error("Không tìm thấy market_data.db")

# ============================================================
# NÚT CẬP NHẬT DỮ LIỆU
# ============================================================

if st.sidebar.button(
    "🔄 Cập nhật dữ liệu",
    use_container_width=True
):
    log_stream = io.StringIO()

    try:
        with st.status(
            "Đang khởi động quy trình cập nhật...",
            expanded=True
        ) as status:

            def update_progress(message):
                status.update(
                    label=message,
                    state="running"
                )

            with redirect_stdout(log_stream):
                run_update(
                    progress_callback=update_progress
                )

            status.update(
                label="Cập nhật dữ liệu và phân tích hoàn tất!",
                state="complete"
            )

        st.success(
            "Đã cập nhật dữ liệu và chạy lại toàn bộ phân tích!"
        )

        st.code(
            log_stream.getvalue(),
            language="text"
        )

        st.cache_data.clear()
        st.rerun()

    except Exception as error:
        st.error(
            f"Quy trình cập nhật thất bại: {error}"
        )

        st.code(
            log_stream.getvalue(),
            language="text"
        )

# ============================================================
# TAB 1: TỔNG QUAN THỊ TRƯỜNG
# ============================================================

with tab1:

    import html

    st.markdown("""
    <style>
    .overview-title {
        font-size: 30px;
        font-weight: 700;
        color: var(--text-color);
        margin-bottom: 5px;
    }

    .overview-caption {
        color: #84909F;
        font-size: 14px;
        margin-bottom: 22px;
    }

    .overview-section {
        font-size: 19px;
        font-weight: 650;
        margin: 22px 0 12px 0;
        color: var(--text-color);
    }

    .overview-card {
        border: 1px solid rgba(128,128,128,0.22);
        border-radius: 12px;
        padding: 19px 20px;
        min-height: 125px;
        background: var(--secondary-background-color);
    }

    .overview-card-label {
        font-size: 14px;
        color: #84909F;
        margin-bottom: 12px;
    }

    .overview-card-value {
        font-size: 29px;
        font-weight: 700;
        line-height: 1.2;
        color: var(--text-color);
    }

    .overview-card-note {
        font-size: 13px;
        margin-top: 14px;
    }

    .overview-highlight {
        border-radius: 12px;
        padding: 17px 18px;
        margin-top: 12px;
        margin-bottom: 15px;
    }

    .overview-highlight-title {
        font-size: 17px;
        font-weight: 700;
        margin-bottom: 7px;
    }

    .overview-highlight-content {
        font-size: 15px;
        line-height: 1.7;
    }
    </style>
    """, unsafe_allow_html=True)

    # --------------------------------------------------------
    # 1. TIÊU ĐỀ
    # --------------------------------------------------------

    st.markdown(
        '<div class="overview-title">Tổng quan thị trường</div>',
        unsafe_allow_html=True
    )

    # --------------------------------------------------------
    # 2. ĐỌC DỮ LIỆU SSI TỪ SQLITE
    # --------------------------------------------------------

    DB_PATH = DATA_DIR / "market_data.db"

    if not DB_PATH.exists():

        st.warning("Không tìm thấy cơ sở dữ liệu market_data.db.")

    else:

        try:

            with sqlite3.connect(DB_PATH) as conn:

                ssi_data = pd.read_sql_query(
                    """
                    SELECT
                        trading_date,
                        index_value,
                        index_change,
                        index_change_percentage,
                        total_advance_stock,
                        total_decline_stock,
                        total_no_change_stock,
                        total_ceiling_stock,
                        total_floor_stock,
                        total_trade_value
                    FROM index_summary_history
                    WHERE board = 'HOSE'
                    ORDER BY trading_date DESC
                    LIMIT 1
                    """,
                    conn
                )

            if ssi_data.empty:

                st.warning("Chưa có dữ liệu thống kê HOSE từ SSI.")

            else:

                ssi = ssi_data.iloc[0]

                def num_value(value):
                    return pd.to_numeric(
                        pd.Series([value]),
                        errors="coerce"
                    ).iloc[0]

                def format_vn(value, decimals=2):

                    if pd.isna(value):
                        return "—"

                    return (
                        f"{value:,.{decimals}f}"
                        .replace(",", "X")
                        .replace(".", ",")
                        .replace("X", ".")
                    )

                trading_date = pd.to_datetime(
                    ssi["trading_date"],
                    errors="coerce"
                )

                date_text = (
                    trading_date.strftime("%d/%m/%Y")
                    if pd.notna(trading_date)
                    else "Chưa xác định"
                )

                index_value = num_value(ssi["index_value"])
                index_change = num_value(ssi["index_change"])
                index_change_pct = num_value(
                    ssi["index_change_percentage"]
                )

                advances = num_value(ssi["total_advance_stock"])
                declines = num_value(ssi["total_decline_stock"])
                unchanged = num_value(ssi["total_no_change_stock"])

                ceiling = num_value(ssi["total_ceiling_stock"])
                floor = num_value(ssi["total_floor_stock"])

                trade_value = num_value(ssi["total_trade_value"])

                # Quy đổi từ đồng sang tỷ đồng
                trade_value_billion = (
                    trade_value / 1_000_000_000
                    if pd.notna(trade_value)
                    else float("nan")
                )

                net_advances = (
                    advances - declines
                    if pd.notna(advances) and pd.notna(declines)
                    else float("nan")
                )

                # ------------------------------------------------
                # 3. XÁC ĐỊNH NHẬN ĐỊNH NHANH
                # ------------------------------------------------

                if (
                    pd.notna(index_change_pct)
                    and pd.notna(net_advances)
                    and index_change_pct > 0
                    and net_advances > 0
                ):

                    status = "Tích cực"
                    status_color = "#059669"
                    status_bg = "#E8F6EF"
                    status_title = "Thị trường tăng điểm"

                    status_content = (
                        f"VN-Index tăng {format_vn(index_change_pct)}%, "
                        f"số cổ phiếu tăng nhiều hơn số cổ phiếu giảm. "
                        "Diễn biến phiên giao dịch đang nghiêng về phía tích cực."
                    )

                elif (
                    pd.notna(index_change_pct)
                    and pd.notna(net_advances)
                    and index_change_pct < 0
                    and net_advances < 0
                ):

                    status = "Tiêu cực"
                    status_color = "#DC2626"
                    status_bg = "#FEF0F0"
                    status_title = "Thị trường giảm điểm"

                    status_content = (
                        f"VN-Index giảm {format_vn(abs(index_change_pct))}%, "
                        "số cổ phiếu giảm nhiều hơn số cổ phiếu tăng. "
                        "Áp lực giảm điểm đang lan tỏa trên thị trường."
                    )

                elif (
                    pd.notna(index_change_pct)
                    and pd.notna(net_advances)
                    and index_change_pct > 0
                    and net_advances < 0
                ):

                    status = "Phân hóa"
                    status_color = "#D97706"
                    status_bg = "#FFF7E6"
                    status_title = "Chỉ số tăng nhưng độ rộng suy yếu"

                    status_content = (
                        f"VN-Index tăng {format_vn(index_change_pct)}%, "
                        "nhưng số cổ phiếu giảm nhiều hơn số cổ phiếu tăng. "
                        "Đà tăng của chỉ số chưa có sự đồng thuận rộng rãi."
                    )

                elif (
                    pd.notna(index_change_pct)
                    and pd.notna(net_advances)
                    and index_change_pct < 0
                    and net_advances > 0
                ):

                    status = "Phân hóa"
                    status_color = "#D97706"
                    status_bg = "#FFF7E6"
                    status_title = "Chỉ số giảm nhưng độ rộng cải thiện"

                    status_content = (
                        f"VN-Index giảm {format_vn(abs(index_change_pct))}%, "
                        "nhưng số cổ phiếu tăng nhiều hơn số cổ phiếu giảm. "
                        "Diễn biến các cổ phiếu có sự phân hóa so với chỉ số."
                    )

                else:

                    status = "Trung tính"
                    status_color = "#64748B"
                    status_bg = "#F1F5F9"
                    status_title = "Thị trường chưa có xu hướng rõ ràng"

                    status_content = (
                        "Diễn biến chỉ số và độ rộng thị trường chưa cho thấy "
                        "một trạng thái đủ rõ ràng."
                    )

                # ------------------------------------------------
                # 4. THÔNG TIN PHIÊN GIAO DỊCH
                # ------------------------------------------------

                st.markdown(
                    f"""
                    <div class="overview-caption">
                        Thống kê phiên giao dịch HOSE: {date_text}
                        · Nguồn: SSI FastConnect API V3
                    </div>
                    """,
                    unsafe_allow_html=True
                )

                # ------------------------------------------------
                # 5. DIỄN BIẾN THỊ TRƯỜNG
                # ------------------------------------------------

                st.markdown(
                    '<div class="overview-section">Diễn biến thị trường</div>',
                    unsafe_allow_html=True
                )

                change_color = (
                    "#059669" if pd.notna(index_change) and index_change > 0
                    else "#DC2626" if pd.notna(index_change) and index_change < 0
                    else "#64748B"
                )

                change_text = (
                    f"{'+' if index_change > 0 else ''}"
                    f"{format_vn(index_change)} điểm "
                    f"({'+' if index_change_pct > 0 else ''}"
                    f"{format_vn(index_change_pct)}%)"
                    if pd.notna(index_change) and pd.notna(index_change_pct)
                    else "Chưa có dữ liệu biến động"
                )

                def card(label, value, note, note_color="#84909F"):

                    return f"""
                    <div class="overview-card">
                        <div class="overview-card-label">{label}</div>
                        <div class="overview-card-value">{value}</div>
                        <div class="overview-card-note"
                             style="color:{note_color}">
                            {note}
                        </div>
                    </div>
                    """

                c1, c2, c3 = st.columns(3)

                with c1:
                    st.markdown(
                        card(
                            "VN-INDEX",
                            format_vn(index_value),
                            change_text,
                            change_color
                        ),
                        unsafe_allow_html=True
                    )

                with c2:
                    st.markdown(
                        card(
                            "Giá trị giao dịch",
                            format_vn(trade_value_billion, 0),
                            "Tỷ đồng"
                        ),
                        unsafe_allow_html=True
                    )

                with c3:
                    st.markdown(
                        card(
                            "Net Advances",
                            format_vn(net_advances, 0),
                            "Số mã tăng trừ số mã giảm",
                            "#08916B" if pd.notna(net_advances)
                            and net_advances > 0 else "#DC2626"
                        ),
                        unsafe_allow_html=True
                    )

                # ------------------------------------------------
                # 6. ĐỘ PHÂN HÓA CỔ PHIẾU
                # ------------------------------------------------

                st.markdown(
                    '<div class="overview-section">Độ phân hóa cổ phiếu</div>',
                    unsafe_allow_html=True
                )

                c1, c2, c3 = st.columns(3)

                with c1:
                    st.markdown(
                        card(
                            "Mã tăng",
                            format_vn(advances, 0),
                            "Cổ phiếu tăng giá",
                            "#059669"
                        ),
                        unsafe_allow_html=True
                    )

                with c2:
                    st.markdown(
                        card(
                            "Mã giảm",
                            format_vn(declines, 0),
                            "Cổ phiếu giảm giá",
                            "#DC2626"
                        ),
                        unsafe_allow_html=True
                    )

                with c3:
                    st.markdown(
                        card(
                            "Đứng giá",
                            format_vn(unchanged, 0),
                            "Cổ phiếu không đổi giá",
                            "#64748B"
                        ),
                        unsafe_allow_html=True
                    )

                # ------------------------------------------------
                # 7. NHẬN ĐỊNH NHANH
                # ------------------------------------------------

                st.markdown("### Nhận định nhanh")

                if status == "Tích cực":
                    st.success(status_content)

                elif status == "Tiêu cực":
                    st.error(status_content)

                elif status == "Phân hóa":
                    st.warning(status_content)

                else:
                    st.info(status_content)

                # ------------------------------------------------
                # 8. THÔNG TIN BỔ SUNG
                # ------------------------------------------------

                st.caption(
                    f"Tăng trần: {format_vn(ceiling, 0)} mã"
                    f"  |  Giảm sàn: {format_vn(floor, 0)} mã"
                )

        except Exception as e:

            st.error(f"Không thể đọc dữ liệu thống kê HOSE: {e}")

# ============================================================
# TAB 2: ĐỘ RỘNG THỊ TRƯỜNG
# ============================================================

with tab2:

    st.subheader("Phân tích độ rộng thị trường")

    if breadth.empty:

        st.warning("Không có dữ liệu độ rộng.")

    else:

        # ----------------------------------------------------
        # 1. CHỌN PHẠM VI THỊ TRƯỜNG
        # ----------------------------------------------------

        scopes = sorted(
            breadth["market_scope"].dropna().unique()
        )

        selected_scopes = st.multiselect(
            "Chọn phạm vi thị trường",
            scopes,
            default=[
                x for x in [
                    "HOSE",
                    "EX_VINGROUP"
                ] if x in scopes
            ]
        )

        # ----------------------------------------------------
        # 2. CHỌN CHỈ TIÊU PHÂN TÍCH
        # ----------------------------------------------------

        metric = st.selectbox(
            "Chỉ tiêu phân tích",
            [
                "breadth_index",
                "net_breadth",
                "above_ma20_pct",
                "above_ma50_pct",
                "advance_ratio_pct"
            ],
            format_func=lambda x: {
                "breadth_index": "Breadth Index",
                "net_breadth": "Net Breadth",
                "above_ma20_pct": "Tỷ lệ trên MA20 (%)",
                "above_ma50_pct": "Tỷ lệ trên MA50 (%)",
                "advance_ratio_pct": "Tỷ lệ cổ phiếu tăng (%)"
            }[x]
        )

        # ----------------------------------------------------
        # 3. LỌC DỮ LIỆU
        # ----------------------------------------------------

        plot_data = breadth[
            breadth["market_scope"].isin(selected_scopes)
        ].copy()

        plot_data["trading_date"] = pd.to_datetime(
            plot_data["trading_date"],
            errors="coerce"
        )

        plot_data = plot_data.dropna(
            subset=["trading_date", metric]
        )

        plot_data = plot_data.sort_values(
            ["trading_date", "market_scope"]
        )

        if plot_data.empty:

            st.warning("Không có dữ liệu phù hợp với phạm vi đã chọn.")

        else:

            # ------------------------------------------------
            # 4. VẼ BIỂU ĐỒ
            # ------------------------------------------------

            fig = px.line(
                plot_data,
                x="trading_date",
                y=metric,
                color="market_scope",
                color_discrete_map={
                    "HOSE": "#1976D2",
                    "EX_VINGROUP": "#F28E2B"
                },
                labels={
                    "trading_date": "Ngày giao dịch",
                    "market_scope": "Phạm vi",
                    metric: metric
                }
            )

            # ------------------------------------------------
            # 5. ĐƯỜNG THAM CHIẾU
            # ------------------------------------------------

            if metric in [
                "above_ma20_pct",
                "above_ma50_pct",
                "advance_ratio_pct"
            ]:

                # Ngưỡng tham chiếu 50%
                fig.add_hline(
                    y=50,
                    line_dash="dash",
                    line_color="#E53935",
                    line_width=2
                )

                fig.add_trace(
                    go.Scatter(
                        x=[None],
                        y=[None],
                        mode="lines",
                        name="Ngưỡng tham chiếu 50%",
                        line=dict(
                            color="#E53935",
                            width=2,
                            dash="dash"
                        ),
                        showlegend=True
                    )
                )

                fig.update_yaxes(
                    range=[0, 100],
                    ticksuffix="%"
                )

            elif metric in [
                "breadth_index",
                "net_breadth"
            ]:

                # Đường cân bằng tại 0
                fig.add_hline(
                    y=0,
                    line_dash="dash",
                    line_color="gray",
                    line_width=1
                )

                fig.update_yaxes(
                    autorange=True
                )

            # ------------------------------------------------
            # 6. ĐỊNH DẠNG BIỂU ĐỒ
            # ------------------------------------------------

            fig.update_layout(
                height=450,
                hovermode="x unified",
                legend_title_text="Phạm vi",
                margin=dict(
                    l=20,
                    r=20,
                    t=30,
                    b=20
                )
            )

            st.plotly_chart(
                fig,
                use_container_width=True
            )

        # ----------------------------------------------------
        # 7. BẢNG ĐỘ RỘNG TRONG PHIÊN GẦN NHẤT
        # ----------------------------------------------------

        st.subheader("Độ rộng trong phiên gần nhất")

        if breadth_today.empty:

            st.warning("Không có dữ liệu độ rộng phiên gần nhất.")

        else:

            display_cols = [
                "market_scope",
                "eligible_stocks",
                "advances",
                "declines",
                "unchanged",
                "net_breadth",
                "breadth_index",
                "above_ma20_pct",
                "above_ma50_pct",
                "advance_ratio_pct"
            ]

            display_cols = [
                c for c in display_cols
                if c in breadth_today.columns
            ]

            latest_display = breadth_today[
                breadth_today["market_scope"].isin(selected_scopes)
            ]

            st.dataframe(
                latest_display[display_cols],
                use_container_width=True,
                hide_index=True
            )


# ============================================================
# TAB 3: XU HƯỚNG GIÁ
# ============================================================

with tab3:

    st.subheader("Phân tích xu hướng cổ phiếu")

    if trend.empty or trend_today.empty:

        st.warning("Không có dữ liệu xu hướng.")

    else:

        # ----------------------------------------------------
        # 2. NHẬN ĐỊNH XU HƯỚNG THỊ TRƯỜNG
        # ----------------------------------------------------

        st.markdown("#### Đánh giá xu hướng theo phạm vi thị trường")

        for _, row in trend_today.iterrows():

            scope = row.get("market_scope", "Không xác định")

            trend_strength = pd.to_numeric(
                pd.Series([row.get("trend_strength_pct")]),
                errors="coerce"
            ).iloc[0]

            up_pct = pd.to_numeric(
                pd.Series([row.get("XU HƯỚNG TĂNG_pct")]),
                errors="coerce"
            ).iloc[0]

            down_pct = pd.to_numeric(
                pd.Series([row.get("XU HƯỚNG GIẢM_pct")]),
                errors="coerce"
            ).iloc[0]

            up_count = row.get("XU HƯỚNG TĂNG", 0)
            down_count = row.get("XU HƯỚNG GIẢM", 0)

            if pd.isna(trend_strength):
                st.info(f"{scope}: Chưa đủ dữ liệu để đánh giá xu hướng.")
                continue

            if trend_strength >= 30:
                status_text = "Xu hướng tăng chiếm ưu thế"
                status_color = "success"

            elif trend_strength > 0:
                status_text = "Xu hướng tăng đang chiếm ưu thế nhẹ"
                status_color = "success"

            elif trend_strength <= -30:
                status_text = "Xu hướng giảm chiếm ưu thế"
                status_color = "error"

            else:
                status_text = "Xu hướng thị trường tương đối cân bằng"
                status_color = "warning"

            with st.container(border=True):

                st.markdown(f"**{scope}**")

                if status_color == "success":
                    st.success(status_text)
                elif status_color == "error":
                    st.error(status_text)
                else:
                    st.warning(status_text)

                col1, col2, col3 = st.columns(3)

                col1.metric(
                    "Sức mạnh xu hướng",
                    f"{trend_strength:.2f}%"
                )

                col2.metric(
                    "Tỷ lệ xu hướng tăng",
                    f"{up_pct:.2f}%" if pd.notna(up_pct) else "N/A"
                )

                col3.metric(
                    "Tỷ lệ xu hướng giảm",
                    f"{down_pct:.2f}%" if pd.notna(down_pct) else "N/A"
                )

                st.caption(
                    f"Số cổ phiếu xu hướng tăng: {up_count} | "
                    f"Số cổ phiếu xu hướng giảm: {down_count}"
                )

        # ----------------------------------------------------
        # 3. DIỄN BIẾN TREND STRENGTH
        # ----------------------------------------------------

        st.markdown("#### Diễn biến sức mạnh xu hướng")

        if trend_history.empty:

            st.warning("Chưa có dữ liệu lịch sử xu hướng.")

        else:

            scopes = sorted(
                trend_history["market_scope"].dropna().unique()
            )

            selected_scope = st.selectbox(
                "Chọn phạm vi thị trường",
                scopes,
                index=(
                    scopes.index("HOSE")
                    if "HOSE" in scopes else 0
                )
            )

            plot_data = trend_history[
                trend_history["market_scope"] == selected_scope
            ].copy()

            plot_data["trading_date"] = pd.to_datetime(
                plot_data["trading_date"],
                errors="coerce"
            )

            plot_data["trend_strength_pct"] = pd.to_numeric(
                plot_data["trend_strength_pct"],
                errors="coerce"
            )

            plot_data = (
                plot_data
                .dropna(
                    subset=[
                        "trading_date",
                        "trend_strength_pct"
                    ]
                )
                .sort_values("trading_date")
            )

            if plot_data.empty:

                st.warning("Không có dữ liệu phù hợp để vẽ biểu đồ.")

            else:

                fig = px.line(
                    plot_data,
                    x="trading_date",
                    y="trend_strength_pct",
                    color_discrete_sequence=["#1976D2"],
                    labels={
                        "trading_date": "Ngày giao dịch",
                        "trend_strength_pct": "Sức mạnh xu hướng (%)"
                    }
                )

                # Đường tham chiếu 0
                fig.add_hline(
                    y=0,
                    line_dash="dash",
                    line_color="#777777",
                    line_width=1.5
                )

                fig.update_layout(
                    title=f"Sức mạnh xu hướng - {selected_scope}",
                    height=450,
                    hovermode="x unified",
                    showlegend=False,
                    margin=dict(
                        l=20,
                        r=20,
                        t=55,
                        b=20
                    )
                )

                fig.update_yaxes(
                    title="Sức mạnh xu hướng (%)",
                    autorange=True,
                    zeroline=False
                )

                fig.update_xaxes(
                    title="Ngày giao dịch"
                )

                st.plotly_chart(
                    fig,
                    use_container_width=True
                )

                st.caption(
                    "Giá trị dương thể hiện xu hướng tăng chiếm ưu thế; "
                    "giá trị âm thể hiện xu hướng giảm chiếm ưu thế. "
                    "Đường 0 là mốc cân bằng giữa hai trạng thái."
                )

# ============================================================
# TAB 4: SỨC KHỎE NGÀNH
# ============================================================

with tab4:

    st.subheader("Bản đồ sức khỏe ngành")

    if sector_today.empty:

        st.warning("Không có dữ liệu sức khỏe ngành.")

    else:

        # ----------------------------------------------------
        # 1. LỌC DỮ LIỆU NGÀNH HOSE
        # ----------------------------------------------------

        sector_view = sector_today.copy()

        sector_view = sector_view[
            sector_view["board"].astype(str).str.upper() == "HOSE"
        ].copy()

        if "sector_status" in sector_view.columns:
            sector_view = sector_view[
                sector_view["sector_status"] != "CHƯA ĐỦ DỮ LIỆU"
            ].copy()

        if sector_view.empty:

            st.warning(
                "Không có nhóm ngành HOSE đủ dữ liệu để phân tích."
            )

        else:

            # ------------------------------------------------
            # 2. BẢN ĐỒ NHIỆT SỨC KHỎE NGÀNH
            # ------------------------------------------------

            st.markdown("#### Bản đồ nhiệt sức khỏe ngành")

            st.caption(
                "Diện tích mỗi ô thể hiện số cổ phiếu đủ điều kiện. "
                "Màu đỏ biểu thị độ rộng tiêu cực, màu nhạt biểu thị "
                "trung tính và màu xanh lá biểu thị độ rộng tích cực."
            )

            heatmap_data = sector_view.copy()

            for col in [
                "eligible_stocks",
                "breadth_index",
                "net_breadth",
                "above_ma20_pct",
                "above_ma50_pct"
            ]:
                if col in heatmap_data.columns:
                    heatmap_data[col] = pd.to_numeric(
                        heatmap_data[col],
                        errors="coerce"
                    )

            heatmap_data = heatmap_data.dropna(
                subset=["eligible_stocks", "breadth_index"]
            )

            heatmap_data = heatmap_data[
                heatmap_data["eligible_stocks"] > 0
            ].copy()

            if not heatmap_data.empty:

                heatmap_data["sector_label"] = (
                    heatmap_data["icb_name"].astype(str)
                )

                fig = px.treemap(
                    heatmap_data,
                    path=["sector_label"],
                    values="eligible_stocks",
                    color="breadth_index",
                    custom_data=[
                        "breadth_index",
                        "net_breadth",
                        "above_ma20_pct",
                        "above_ma50_pct",
                        "sector_status",
                        "eligible_stocks"
                    ],
                    color_continuous_scale=[
                        "#DC2626",
                        "#F3F4F6",
                        "#16A34A"
                    ],
                    color_continuous_midpoint=0,
                    range_color=[-100, 100]
                )

                fig.update_traces(
                    texttemplate=(
                        "<b>%{label}</b><br>"
                        "Breadth Index: %{customdata[0]:.2f}<br>"
                        "%{customdata[5]} cổ phiếu"
                    ),
                    hovertemplate=(
                        "<b>%{label}</b><br>"
                        "Breadth Index: %{customdata[0]:.2f}<br>"
                        "Net Breadth: %{customdata[1]}<br>"
                        "Trên MA20: %{customdata[2]:.2f}%<br>"
                        "Trên MA50: %{customdata[3]:.2f}%<br>"
                        "Trạng thái: %{customdata[4]}<br>"
                        "Số cổ phiếu: %{customdata[5]}"
                        "<extra></extra>"
                    ),
                    textfont_size=12,
                    marker=dict(
                        line=dict(
                            color="white",
                            width=2
                        )
                    )
                )

                fig.update_layout(
                    height=600,
                    margin=dict(
                        t=15,
                        l=5,
                        r=5,
                        b=5
                    ),
                    coloraxis_colorbar=dict(
                        title="Breadth Index"
                    )
                )

                st.plotly_chart(
                    fig,
                    use_container_width=True
                )

            else:

                st.info(
                    "Chưa đủ dữ liệu để xây dựng bản đồ nhiệt."
                )

            # ------------------------------------------------
            # 3. BẢNG XẾP HẠNG SỨC KHỎE NGÀNH
            # ------------------------------------------------

            st.markdown("#### Xếp hạng sức khỏe ngành")

            ranking_cols = [
                "icb_name",
                "eligible_stocks",
                "advances",
                "declines",
                "unchanged",
                "net_breadth",
                "breadth_index",
                "above_ma20_pct",
                "above_ma50_pct",
                "sector_status"
            ]

            ranking_cols = [
                col for col in ranking_cols
                if col in sector_view.columns
            ]

            ranking_data = sector_view[ranking_cols].copy()

            if "breadth_index" in ranking_data.columns:
                ranking_data = ranking_data.sort_values(
                    "breadth_index",
                    ascending=False
                )

            ranking_data = ranking_data.rename(
                columns={
                    "icb_name": "Ngành",
                    "eligible_stocks": "Số cổ phiếu",
                    "advances": "Số mã tăng",
                    "declines": "Số mã giảm",
                    "unchanged": "Số mã đi ngang",
                    "net_breadth": "Net Breadth",
                    "breadth_index": "Breadth Index",
                    "above_ma20_pct": "Trên MA20 (%)",
                    "above_ma50_pct": "Trên MA50 (%)",
                    "sector_status": "Trạng thái ngành"
                }
            )

            st.dataframe(
                ranking_data,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "Breadth Index": st.column_config.NumberColumn(
                        format="%.2f"
                    ),
                    "Trên MA20 (%)": st.column_config.NumberColumn(
                        format="%.2f%%"
                    ),
                    "Trên MA50 (%)": st.column_config.NumberColumn(
                        format="%.2f%%"
                    )
                }
            )

            # ------------------------------------------------
            # 4. CHỌN NGÀNH ĐỂ PHÂN TÍCH CỔ PHIẾU THÀNH PHẦN
            # ------------------------------------------------

            st.markdown("---")
            st.markdown("#### Phân tích cổ phiếu trong ngành")

            sector_view = sector_view.reset_index(drop=True)

            sector_view["sector_option"] = (
                sector_view["icb_name"].astype(str)
                + " | "
                + sector_view["eligible_stocks"].astype(str)
                + " cổ phiếu"
            )

            selected_option = st.selectbox(
                "Chọn nhóm ngành cần phân tích",
                sector_view["sector_option"].tolist(),
                key="selected_sector_detail"
            )

            selected_sector = sector_view[
                sector_view["sector_option"] == selected_option
            ].iloc[0]

            selected_board = "HOSE"
            selected_icb_code = str(selected_sector["icb_code"])
            selected_icb_name = str(selected_sector["icb_name"])

            st.caption(
                f"Ngành đang phân tích: **{selected_icb_name}** | "
                "Sàn giao dịch: **HOSE**"
            )

            # ------------------------------------------------
            # 5. NHẬN ĐỊNH SỨC KHỎE NGÀNH
            # ------------------------------------------------

            st.markdown("#### Nhận định sức khỏe ngành")

            sector_status = str(
                selected_sector.get(
                    "sector_status",
                    "CHƯA XÁC ĐỊNH"
                )
            ).strip()

            breadth_index = pd.to_numeric(
                pd.Series([
                    selected_sector.get("breadth_index")
                ]),
                errors="coerce"
            ).iloc[0]

            net_breadth = pd.to_numeric(
                pd.Series([
                    selected_sector.get("net_breadth")
                ]),
                errors="coerce"
            ).iloc[0]

            sector_ma20 = pd.to_numeric(
                pd.Series([
                    selected_sector.get("above_ma20_pct")
                ]),
                errors="coerce"
            ).iloc[0]

            sector_ma50 = pd.to_numeric(
                pd.Series([
                    selected_sector.get("above_ma50_pct")
                ]),
                errors="coerce"
            ).iloc[0]

            sector_eligible = pd.to_numeric(
                pd.Series([
                    selected_sector.get("eligible_stocks", 0)
                ]),
                errors="coerce"
            ).iloc[0]

            # ------------------------------------------------
            # 5.1. CÁC Ô CHỈ TIÊU TỔNG QUAN
            # ------------------------------------------------

            col1, col2, col3, col4, col5 = st.columns(5)

            metric_items = [
                (
                    col1,
                    "Số cổ phiếu",
                    f"{int(sector_eligible):,}"
                    if pd.notna(sector_eligible) else "—"
                ),
                (
                    col2,
                    "Breadth Index",
                    f"{breadth_index:.2f}"
                    if pd.notna(breadth_index) else "—"
                ),
                (
                    col3,
                    "Net Breadth",
                    f"{net_breadth:.0f}"
                    if pd.notna(net_breadth) else "—"
                ),
                (
                    col4,
                    "Trên MA20",
                    f"{sector_ma20:.2f}%"
                    if pd.notna(sector_ma20) else "—"
                ),
                (
                    col5,
                    "Trên MA50",
                    f"{sector_ma50:.2f}%"
                    if pd.notna(sector_ma50) else "—"
                )
            ]

            for col, label, value in metric_items:
                with col:
                    with st.container(border=True):
                        st.metric(label, value)

            # ------------------------------------------------
            # 5.2. NỘI DUNG DIỄN GIẢI THEO TRẠNG THÁI
            # ------------------------------------------------

            status_explanations = {
                "SỨC MẠNH TÍCH CỰC": (
                    "Ngành đang có sức mạnh tích cực. Độ rộng ngành "
                    "nghiêng về phía các cổ phiếu tăng, cho thấy diễn biến "
                    "tích cực có sự lan tỏa trong nhóm cổ phiếu."
                ),

                "SUY YẾU": (
                    "Ngành xuất hiện dấu hiệu suy yếu. Độ rộng và vị thế "
                    "giá của các cổ phiếu đang có dấu hiệu xấu đi."
                ),

                "TIẾP TỤC YẾU": (
                    "Ngành tiếp tục duy trì trạng thái yếu. Các cổ phiếu "
                    "giảm đang chiếm ưu thế, phản ánh áp lực điều chỉnh "
                    "vẫn hiện diện trong nhóm ngành."
                ),

                "CẢI THIỆN TỪ VÙNG YẾU": (
                    "Ngành có dấu hiệu cải thiện so với trạng thái yếu "
                    "trước đó. Tuy nhiên, cần theo dõi thêm để xác nhận "
                    "sự phục hồi có được duy trì và lan tỏa hay không."
                ),

                "TÍN HIỆU HỖN HỢP": (
                    "Các chỉ tiêu trong ngành chưa đồng thuận rõ ràng. "
                    "Diễn biến giữa các cổ phiếu còn phân hóa, chưa hình "
                    "thành xu hướng chung đủ rõ ràng."
                ),

                "TRUNG TÍNH": (
                    "Độ rộng ngành chưa cho thấy xu hướng đủ mạnh. "
                    "Một số chỉ tiêu có thể tích cực nhưng tỷ lệ cổ phiếu "
                    "nằm trên các đường trung bình vẫn còn hạn chế."
                ),

                "CHƯA ĐỦ DỮ LIỆU": (
                    "Dữ liệu hiện tại chưa đủ để đánh giá sức khỏe ngành."
                )
            }

            explanation = status_explanations.get(
                sector_status,
                "Chưa xác định được nội dung diễn giải cho trạng thái ngành."
            )

            # ------------------------------------------------
            # 5.3. HIỂN THỊ NHẬN ĐỊNH CHÍNH
            # ------------------------------------------------

            if sector_status == "SỨC MẠNH TÍCH CỰC":

                st.success(
                    f"**{sector_status}** — {explanation}"
                )

            elif sector_status in ["SUY YẾU", "TIẾP TỤC YẾU"]:

                st.error(
                    f"**{sector_status}** — {explanation}"
                )

            elif sector_status == "CẢI THIỆN TỪ VÙNG YẾU":

                st.info(
                    f"**{sector_status}** — {explanation}"
                )

            else:

                st.warning(
                    f"**{sector_status}** — {explanation}"
                )

            # ------------------------------------------------
            # 5.4. PHÂN TÍCH CÁC CHỈ TIÊU
            # ------------------------------------------------

            detail_notes = []

            if pd.notna(breadth_index):

                if breadth_index > 0:
                    detail_notes.append(
                        "Breadth Index dương, số cổ phiếu tăng đang "
                        "chiếm ưu thế so với số cổ phiếu giảm."
                    )

                elif breadth_index < 0:
                    detail_notes.append(
                        "Breadth Index âm, số cổ phiếu giảm đang "
                        "chiếm ưu thế so với số cổ phiếu tăng."
                    )

                else:
                    detail_notes.append(
                        "Breadth Index bằng 0, số cổ phiếu tăng và giảm "
                        "tương đối cân bằng."
                    )

            if pd.notna(net_breadth):

                if net_breadth > 0:
                    detail_notes.append(
                        f"Net Breadth đạt {net_breadth:.0f}, "
                        "số cổ phiếu tăng nhiều hơn số cổ phiếu giảm."
                    )

                elif net_breadth < 0:
                    detail_notes.append(
                        f"Net Breadth đạt {net_breadth:.0f}, "
                        "số cổ phiếu giảm nhiều hơn số cổ phiếu tăng."
                    )

                else:
                    detail_notes.append(
                        "Net Breadth bằng 0, số cổ phiếu tăng và giảm cân bằng."
                    )

            if pd.notna(sector_ma20):

                if sector_ma20 >= 50:
                    detail_notes.append(
                        f"{sector_ma20:.2f}% cổ phiếu nằm trên MA20, "
                        "cho thấy độ rộng xu hướng ngắn hạn tương đối tích cực."
                    )

                else:
                    detail_notes.append(
                        f"Chỉ {sector_ma20:.2f}% cổ phiếu nằm trên MA20, "
                        "cho thấy sức mạnh ngắn hạn còn hạn chế."
                    )

            if pd.notna(sector_ma50):

                if sector_ma50 >= 50:
                    detail_notes.append(
                        f"{sector_ma50:.2f}% cổ phiếu nằm trên MA50, "
                        "phản ánh độ rộng xu hướng trung hạn tương đối tích cực."
                    )

                else:
                    detail_notes.append(
                        f"Chỉ {sector_ma50:.2f}% cổ phiếu nằm trên MA50, "
                        "cho thấy xu hướng trung hạn chưa thực sự mạnh."
                    )

            if detail_notes:

                st.markdown("**Phân tích các chỉ tiêu:**")

                for note in detail_notes:
                    st.markdown(f"- {note}")

            # ------------------------------------------------
            # 6. LẤY LỊCH SỬ GIÁ CỔ PHIẾU TỪ SQLITE
            # ------------------------------------------------

            db_path = DATA_DIR / "market_data.db"

            if not db_path.exists():

                st.warning(
                    "Không tìm thấy market_data.db để lấy dữ liệu "
                    "cổ phiếu thành phần."
                )

            else:

                try:

                    with sqlite3.connect(db_path) as conn:

                        stock_history = pd.read_sql_query(
                            """
                            WITH ranked AS (
                                SELECT
                                    s.symbol,
                                    s.symbol_name,
                                    s.board,
                                    s.icb_code,
                                    s.icb_name,
                                    h.trading_date,
                                    h.close,
                                    h.volume,

                                    ROW_NUMBER() OVER (
                                        PARTITION BY h.symbol
                                        ORDER BY h.trading_date DESC
                                    ) AS rn

                                FROM securities s

                                INNER JOIN historical_ohlcv h
                                    ON s.symbol = h.symbol

                                WHERE s.board = ?
                                  AND CAST(s.icb_code AS TEXT) = ?
                            )

                            SELECT
                                symbol,
                                symbol_name,
                                board,
                                icb_code,
                                icb_name,
                                trading_date,
                                close,
                                volume

                            FROM ranked

                            WHERE rn <= 60

                            ORDER BY symbol, trading_date
                            """,
                            conn,
                            params=[
                                selected_board,
                                selected_icb_code
                            ]
                        )

                    if stock_history.empty:

                        st.warning(
                            "Không tìm thấy dữ liệu giá của các cổ phiếu "
                            "thuộc ngành này."
                        )

                    else:

                        # ------------------------------------------------
                        # 7. XỬ LÝ DỮ LIỆU VÀ TÍNH TOÁN
                        # ------------------------------------------------

                        stock_history["trading_date"] = pd.to_datetime(
                            stock_history["trading_date"],
                            errors="coerce"
                        )

                        stock_history["close"] = pd.to_numeric(
                            stock_history["close"],
                            errors="coerce"
                        )

                        stock_history["volume"] = pd.to_numeric(
                            stock_history["volume"],
                            errors="coerce"
                        )

                        stock_history = stock_history.dropna(
                            subset=[
                                "symbol",
                                "trading_date",
                                "close"
                            ]
                        )

                        stock_history = stock_history.sort_values(
                            ["symbol", "trading_date"]
                        )

                        # Tính biến động giá từng phiên
                        stock_history["daily_return_pct"] = (
                            stock_history.groupby("symbol")["close"]
                            .pct_change() * 100
                        )

                        # Tính MA20
                        stock_history["ma20"] = (
                            stock_history.groupby("symbol")["close"]
                            .transform(
                                lambda x: x.rolling(
                                    window=20,
                                    min_periods=20
                                ).mean()
                            )
                        )

                        # Tính MA50
                        stock_history["ma50"] = (
                            stock_history.groupby("symbol")["close"]
                            .transform(
                                lambda x: x.rolling(
                                    window=50,
                                    min_periods=50
                                ).mean()
                            )
                        )

                        # Lấy phiên gần nhất của từng cổ phiếu
                        latest_stocks = (
                            stock_history.groupby(
                                "symbol",
                                group_keys=False
                            )
                            .tail(1)
                            .copy()
                        )

                        # ------------------------------------------------
                        # 8. PHÂN LOẠI VỊ TRÍ GIÁ SO VỚI MA
                        # ------------------------------------------------

                        latest_stocks["xu_huong"] = (
                            "Chưa đủ dữ liệu MA"
                        )

                        valid_ma = (
                            latest_stocks["ma20"].notna()
                            & latest_stocks["ma50"].notna()
                        )

                        latest_stocks.loc[
                            valid_ma
                            & (latest_stocks["close"] > latest_stocks["ma20"])
                            & (latest_stocks["close"] > latest_stocks["ma50"]),
                            "xu_huong"
                        ] = "Trên cả MA20 và MA50"

                        latest_stocks.loc[
                            valid_ma
                            & (latest_stocks["close"] < latest_stocks["ma20"])
                            & (latest_stocks["close"] < latest_stocks["ma50"]),
                            "xu_huong"
                        ] = "Dưới cả MA20 và MA50"

                        latest_stocks.loc[
                            valid_ma
                            & (latest_stocks["close"] > latest_stocks["ma20"])
                            & (latest_stocks["close"] <= latest_stocks["ma50"]),
                            "xu_huong"
                        ] = "Trên MA20, dưới MA50"

                        latest_stocks.loc[
                            valid_ma
                            & (latest_stocks["close"] <= latest_stocks["ma20"])
                            & (latest_stocks["close"] > latest_stocks["ma50"]),
                            "xu_huong"
                        ] = "Dưới MA20, trên MA50"

                        # ------------------------------------------------
                        # 9. THỐNG KÊ BIẾN ĐỘNG GIÁ BÌNH QUÂN
                        # ------------------------------------------------

                        valid_return = latest_stocks[
                            latest_stocks["daily_return_pct"].notna()
                        ]

                        avg_return = (
                            valid_return["daily_return_pct"].mean()
                            if not valid_return.empty
                            else None
                        )

                        st.markdown("#### Biến động giá cổ phiếu trong ngành")

                        with st.container(border=True):

                            st.metric(
                                "Biến động giá bình quân phiên gần nhất",
                                (
                                    f"{avg_return:.2f}%"
                                    if avg_return is not None
                                    and pd.notna(avg_return)
                                    else "—"
                                )
                            )

                        # ------------------------------------------------
                        # 10. BẢNG CHI TIẾT CỔ PHIẾU THÀNH PHẦN
                        # ------------------------------------------------

                        st.markdown("#### Danh sách cổ phiếu thành phần")

                        display_stocks = latest_stocks[
                            [
                                "symbol",
                                "symbol_name",
                                "trading_date",
                                "close",
                                "daily_return_pct",
                                "ma20",
                                "ma50",
                                "xu_huong",
                                "volume"
                            ]
                        ].copy()

                        display_stocks["trading_date"] = (
                            display_stocks["trading_date"]
                            .dt.strftime("%d/%m/%Y")
                        )

                        display_stocks = display_stocks.rename(
                            columns={
                                "symbol": "Mã cổ phiếu",
                                "symbol_name": "Tên doanh nghiệp",
                                "trading_date": "Ngày dữ liệu",
                                "close": "Giá đóng cửa",
                                "daily_return_pct": "Biến động (%)",
                                "ma20": "MA20",
                                "ma50": "MA50",
                                "xu_huong": "Vị trí so với MA",
                                "volume": "Khối lượng"
                            }
                        )

                        display_stocks = display_stocks.sort_values(
                            "Biến động (%)",
                            ascending=False,
                            na_position="last"
                        )

                        st.dataframe(
                            display_stocks,
                            use_container_width=True,
                            hide_index=True,
                            column_config={
                                "Giá đóng cửa": st.column_config.NumberColumn(
                                    format="%.2f"
                                ),
                                "Biến động (%)": st.column_config.NumberColumn(
                                    format="%.2f%%"
                                ),
                                "MA20": st.column_config.NumberColumn(
                                    format="%.2f"
                                ),
                                "MA50": st.column_config.NumberColumn(
                                    format="%.2f"
                                ),
                                "Khối lượng": st.column_config.NumberColumn(
                                    format="%d"
                                )
                            }
                        )

                        st.caption(
                            "Biến động (%) là mức thay đổi giá đóng cửa so với "
                            "phiên giao dịch liền trước có dữ liệu của từng cổ phiếu. "
                            "MA20 và MA50 được tính từ 20 và 50 phiên quan sát "
                            "gần nhất. Tỷ lệ trên MA20 và MA50 ở phần nhận định "
                            "được lấy từ dữ liệu phân tích sức khỏe ngành."
                        )

                except Exception as e:

                    st.error(
                        f"Không thể tải dữ liệu cổ phiếu thành phần: {e}"
                    )



# ============================================================
# TAB 5: TÍN HIỆU CẢNH BÁO
# ============================================================

with tab5:

    st.subheader("Các tín hiệu thị trường")

    # --------------------------------------------------------
    # 1. THỐNG KÊ SỐ LƯỢNG TÍN HIỆU
    # --------------------------------------------------------

    if signals_today.empty:
        high_count = 0
        medium_count = 0
        low_count = 0

    else:

        signal_levels = (
            signals_today["signal_level"]
            .astype(str)
            .str.strip()
            .str.upper()
        )

        high_count = int((signal_levels == "CAO").sum())
        medium_count = int((signal_levels == "TRUNG BÌNH").sum())
        low_count = int((signal_levels == "THẤP").sum())

    # --------------------------------------------------------
    # 2. THIẾT KẾ 3 Ô THỐNG KÊ
    # --------------------------------------------------------

    st.markdown("""
    <style>

    .signal-card {
        border-radius: 12px;
        padding: 12px 14px;
        min-height: 90px;
        margin-bottom: 12px;
    }

    .signal-card-title {
        font-size: 14px;
        font-weight: 600;
        margin-bottom: 12px;
    }

    .signal-card-value {
        font-size: 29px;
        font-weight: 700;
        line-height: 1.1;
    }

    </style>
    """, unsafe_allow_html=True)

    col1, col2, col3 = st.columns(3)

    with col1:
        st.markdown(
            f"""
            <div class="signal-card"
                 style="background:#F9E6E6;">
                <div class="signal-card-title"
                     style="color:#DC2626;">
                    TÍN HIỆU CAO
                </div>
                <div class="signal-card-value"
                     style="color:#EF4444;">
                    {high_count}
                </div>
            </div>
            """,
            unsafe_allow_html=True
        )

    with col2:
        st.markdown(
            f"""
            <div class="signal-card"
                 style="background:#F7F0E1;">
                <div class="signal-card-title"
                     style="color:#B45309;">
                    TÍN HIỆU TRUNG BÌNH
                </div>
                <div class="signal-card-value"
                     style="color:#111827;">
                    {medium_count}
                </div>
            </div>
            """,
            unsafe_allow_html=True
        )

    with col3:
        st.markdown(
            f"""
            <div class="signal-card"
                 style="background:#E4F3E9;">
                <div class="signal-card-title"
                     style="color:#047857;">
                    TÍN HIỆU THẤP
                </div>
                <div class="signal-card-value"
                     style="color:#047857;">
                    {low_count}
                </div>
            </div>
            """,
            unsafe_allow_html=True
        )

    # --------------------------------------------------------
    # 3. DANH SÁCH TÍN HIỆU
    # --------------------------------------------------------

    st.markdown("#### Danh sách tín hiệu")

    if signals_today.empty:

        st.info("Không ghi nhận tín hiệu thị trường trong phiên này.")

    else:

        signal_view = signals_today.copy()

        signal_view = signal_view.rename(
            columns={
                "signal_category": "Nhóm tín hiệu",
                "signal_name": "Tên tín hiệu",
                "signal_level": "Mức độ",
                "signal_message": "Diễn giải"
            }
        )

        display_cols = [
            "Nhóm tín hiệu",
            "Tên tín hiệu",
            "Mức độ",
            "Diễn giải"
        ]

        display_cols = [
            col for col in display_cols
            if col in signal_view.columns
        ]

        st.dataframe(
            signal_view[display_cols],
            use_container_width=True,
            hide_index=True,
            column_config={
                "Nhóm tín hiệu": st.column_config.TextColumn(
                    "Nhóm tín hiệu",
                    width="medium"
                ),
                "Tên tín hiệu": st.column_config.TextColumn(
                    "Tên tín hiệu",
                    width="medium"
                ),
                "Mức độ": st.column_config.TextColumn(
                    "Mức độ",
                    width="small"
                ),
                "Diễn giải": st.column_config.TextColumn(
                    "Diễn giải",
                    width="large"
                )
            }
        )

    # --------------------------------------------------------
    # 4. LỊCH SỬ CẢNH BÁO PHÂN KỲ
    # --------------------------------------------------------

    st.markdown("---")

    st.subheader("Lịch sử cảnh báo phân kỳ")

    if not alerts.empty:

        alert_view = alerts.copy()

        alert_view["has_alert"] = (
            alert_view["has_alert"]
            .astype(str)
            .str.lower()
        )

        alert_view = alert_view[
            alert_view["has_alert"].isin(["true", "1", "yes"])
        ].copy()

        alert_view = alert_view.sort_values(
            "trading_date",
            ascending=False
        )

        # ----------------------------------------------------
        # PHÂN LOẠI LOẠI TÍN HIỆU
        # ----------------------------------------------------

        def classify_alert(row):

            divergence = str(
                row.get("negative_breadth_divergence", "")
            ).strip().lower() in ["true", "1", "yes"]

            weakening = str(
                row.get("ma20_weakening_signal", "")
            ).strip().lower() in ["true", "1", "yes"]

            if divergence and weakening:
                return "PHÂN KỲ + SUY YẾU"

            elif divergence:
                return "PHÂN KỲ TIÊU CỰC"

            elif weakening:
                return "ĐỘ RỘNG SUY YẾU"

            return "CẢNH BÁO KHÁC"

        alert_view["Loại tín hiệu"] = alert_view.apply(
            classify_alert,
            axis=1
        )

        # ----------------------------------------------------
        # VIỆT HÓA TÊN CỘT
        # ----------------------------------------------------

        alert_view = alert_view.rename(
            columns={
                "trading_date": "Ngày giao dịch",
                "index_symbol": "Chỉ số",
                "breadth_scope": "Phạm vi độ rộng",
                "index_return_pct": "Biến động chỉ số (%)",
                "net_breadth": "Net Breadth",
                "above_ma20_pct": "Cổ phiếu trên MA20 (%)",
                "negative_breadth_divergence": "Có phân kỳ tiêu cực",
                "ma20_weakening_signal": "Có suy yếu MA20",
                "alert_reason": "Giải thích cảnh báo"
            }
        )

        display_cols = [
            "Ngày giao dịch",
            "Chỉ số",
            "Phạm vi độ rộng",
            "Loại tín hiệu",
            "Biến động chỉ số (%)",
            "Net Breadth",
            "Cổ phiếu trên MA20 (%)",
            "Có phân kỳ tiêu cực",
            "Có suy yếu MA20",
            "Giải thích cảnh báo"
        ]

        display_cols = [
            col for col in display_cols
            if col in alert_view.columns
        ]

        st.dataframe(
            alert_view[display_cols].head(100),
            use_container_width=True,
            hide_index=True
        )

        st.caption(
            "Hiển thị tối đa 100 cảnh báo gần nhất. "
            "Loại tín hiệu được phân loại từ hai điều kiện "
            "phân kỳ tiêu cực và suy yếu MA20."
        )

    else:

        st.info("Chưa có dữ liệu cảnh báo.")


# ============================================================
# TAB 6: KẾT LUẬN TỔNG HỢP THỊ TRƯỜNG
# ============================================================

with tab6:

    st.subheader("📊 Kết luận tổng hợp thị trường")
    st.caption(
        "Tự động liên kết kết quả từ các tab Độ rộng, Xu hướng giá, "
        "Sức khỏe ngành và Tín hiệu cảnh báo. Phần này tập trung vào "
        "nhận định tổng hợp, không lặp lại các bảng số liệu chi tiết."
    )

    # --------------------------------------------------------
    # 1. HÀM ĐỌC DỮ LIỆU AN TOÀN
    # --------------------------------------------------------

    def _t8_num(value):
        value = pd.to_numeric(value, errors="coerce")
        return None if pd.isna(value) else float(value)

    def _t8_first(df, column):
        if df is None or df.empty or column not in df.columns:
            return None
        values = pd.to_numeric(df[column], errors="coerce").dropna()
        return None if values.empty else float(values.iloc[0])

    def _t8_status_label(status):
        return {
            "positive": "Tích cực",
            "negative": "Tiêu cực",
            "neutral": "Trung tính",
            "unknown": "Chưa đủ dữ liệu"
        }.get(status, "Chưa đủ dữ liệu")

    # --------------------------------------------------------
    # 2. LẤY KẾT QUẢ TỪ CÁC TAB PHÂN TÍCH TRƯỚC
    # --------------------------------------------------------

    breadth_all = (
        breadth_today[breadth_today["market_scope"] == "HOSE"].copy()
        if not breadth_today.empty and "market_scope" in breadth_today.columns
        else pd.DataFrame()
    )

    trend_all = (
        trend_today[trend_today["market_scope"] == "HOSE"].copy()
        if not trend_today.empty and "market_scope" in trend_today.columns
        else pd.DataFrame()
    )

    net = _t8_first(breadth_all, "net_breadth")
    breadth_index = _t8_first(breadth_all, "breadth_index")
    above_ma20 = _t8_first(breadth_all, "above_ma20_pct")
    above_ma50 = _t8_first(breadth_all, "above_ma50_pct")

    trend_up = _t8_first(trend_all, "XU HƯỚNG TĂNG_pct")
    trend_down = _t8_first(trend_all, "XU HƯỚNG GIẢM_pct")
    trend_strength = _t8_first(trend_all, "trend_strength_pct")

    # Phân loại sức khỏe ngành từ chính dữ liệu đang hiển thị ở tab 4
    sector_eligible = pd.DataFrame()

    if not sector_today.empty and "sector_status" in sector_today.columns:
        sector_eligible = sector_today[
            sector_today["sector_status"] != "CHƯA ĐỦ DỮ LIỆU"
        ].copy()

    weak_statuses = [
        "SUY YẾU",
        "TIẾP TỤC YẾU"
    ]

    positive_statuses = [
        "SỨC MẠNH TÍCH CỰC"
    ]

    sector_weak_count = (
        int(
            sector_eligible["sector_status"]
            .isin(weak_statuses)
            .sum()
        )
        if not sector_eligible.empty else None
    )

    sector_positive_count = (
        int(
            sector_eligible["sector_status"]
            .isin(positive_statuses)
            .sum()
        )
        if not sector_eligible.empty else None
    )

    sector_total = len(sector_eligible)

    sector_weak_pct = (
        sector_weak_count / sector_total * 100
        if sector_total and sector_weak_count is not None
        else None
    )

    # Lấy cảnh báo đúng ngày phân tích, không lấy nhầm cảnh báo cũ
    alerts_today = alerts.copy() if not alerts.empty else pd.DataFrame()
    if not alerts_today.empty and "trading_date" in alerts_today.columns:
        alerts_today["trading_date"] = pd.to_datetime(
            alerts_today["trading_date"], errors="coerce"
        )
        alerts_today = alerts_today[
            alerts_today["trading_date"] == analysis_date
        ].copy()

    if not alerts_today.empty and "has_alert" in alerts_today.columns:
        has_alert = (
            alerts_today["has_alert"].astype(str).str.strip().str.lower()
            .isin(["true", "1", "yes", "y"])
        )
        active_alerts = alerts_today[has_alert].copy()
    else:
        active_alerts = alerts_today.copy()

    divergence_count = len(active_alerts)

    # Đếm mức độ cảnh báo từ tab 5
    signal_levels = (
        signals_today["signal_level"].astype(str).str.upper().str.strip()
        if not signals_today.empty and "signal_level" in signals_today.columns
        else pd.Series(dtype=str)
    )
    high_signal_count = int(signal_levels.isin(
        ["CAO", "HIGH", "MỨC CAO", "RỦI RO CAO"]
    ).sum())
    medium_signal_count = int(signal_levels.isin(
        ["TRUNG BÌNH", "MEDIUM", "MỨC TRUNG BÌNH"]
    ).sum())

    # Dùng số tổng hợp nếu file tín hiệu chi tiết không có dữ liệu
    if signals_today.empty:
        high_signal_count = int(number(summary_row.get("high_signal_count", 0)))
        medium_signal_count = int(number(summary_row.get("medium_signal_count", 0)))

    # --------------------------------------------------------
    # 3. ĐÁNH GIÁ TỪNG MODULE - CHỈ DÙNG ĐỂ LIÊN KẾT
    # --------------------------------------------------------

    module_status = {}

    # Tab 2: Độ rộng và sức mạnh giá
    if net is None or breadth_index is None:
        module_status["breadth"] = "unknown"
    elif net > 0 and breadth_index > 0:
        module_status["breadth"] = "positive"
    elif net < 0 and breadth_index < 0:
        module_status["breadth"] = "negative"
    else:
        module_status["breadth"] = "neutral"

    # Tab 3: Xu hướng cổ phiếu
    if trend_up is None or trend_down is None:
        module_status["trend"] = "unknown"
    elif trend_up > trend_down:
        module_status["trend"] = "positive"
    elif trend_down > trend_up:
        module_status["trend"] = "negative"
    else:
        module_status["trend"] = "neutral"

    # Tab 4: Sức khỏe và độ lan tỏa ngành
    if sector_weak_pct is None:
        module_status["sector"] = "unknown"
    elif sector_weak_pct >= 60:
        module_status["sector"] = "negative"
    elif (
        sector_weak_pct < 30
        and sector_positive_count is not None
        and sector_positive_count > sector_weak_count
    ):
        module_status["sector"] = "positive"
    else:
        module_status["sector"] = "neutral"

    # Tab 5: Cảnh báo và phân kỳ
    if signals_today.empty and alerts_today.empty:
        module_status["alerts"] = (
            "unknown" if high_signal_count == 0 and medium_signal_count == 0
            else "negative"
        )
    elif high_signal_count > 0 or divergence_count > 0:
        module_status["alerts"] = "negative"
    elif medium_signal_count > 0:
        module_status["alerts"] = "neutral"
    else:
        # Không có cảnh báo không đồng nghĩa thị trường tích cực
        module_status["alerts"] = "neutral"

    available_modules = [
        value for value in module_status.values()
        if value != "unknown"
    ]
    positive_modules = sum(x == "positive" for x in available_modules)
    negative_modules = sum(x == "negative" for x in available_modules)
    neutral_modules = sum(x == "neutral" for x in available_modules)

    # --------------------------------------------------------
    # 4. PHÁT HIỆN SỰ ĐỒNG THUẬN VÀ TÍN HIỆU TRÁI CHIỀU
    # --------------------------------------------------------

    relationships = []

    if (
        module_status["breadth"] == "positive"
        and module_status["trend"] == "negative"
    ):
        relationships.append(
            "Độ rộng có dấu hiệu cải thiện nhưng xu hướng vận động cổ phiếu "
            "chưa xác nhận. Nhịp cải thiện hiện tại chưa đủ đồng thuận."
        )

    if (
        module_status["breadth"] == "negative"
        and module_status["trend"] == "positive"
    ):
        relationships.append(
            "Xu hướng tăng vẫn xuất hiện ở một bộ phận cổ phiếu, nhưng độ rộng "
            "chung suy yếu. Đà tăng có thể chưa lan tỏa trên diện rộng."
        )

    if (
        module_status["breadth"] == "positive"
        and module_status["sector"] == "negative"
    ):
        relationships.append(
            "Độ rộng chung tích cực nhưng sức khỏe ngành yếu. Cần kiểm tra "
            "mức độ tập trung của dòng tiền và khả năng duy trì đà tăng."
        )

    if (
        module_status["breadth"] == "negative"
        and module_status["sector"] == "negative"
    ):
        relationships.append(
            "Độ rộng và sức khỏe ngành cùng suy yếu, cho thấy áp lực không "
            "chỉ tập trung ở một vài cổ phiếu riêng lẻ."
        )

    if (
        module_status["trend"] == "negative"
        and module_status["sector"] == "negative"
    ):
        relationships.append(
            "Xu hướng cổ phiếu và sức khỏe ngành cùng tiêu cực, làm tăng "
            "rủi ro suy yếu có tính lan tỏa."
        )

    if (
        module_status["breadth"] == "positive"
        and module_status["trend"] == "positive"
        and module_status["sector"] == "positive"
    ):
        relationships.append(
            "Độ rộng, xu hướng cổ phiếu và sức khỏe ngành cùng tích cực. "
            "Đây là sự đồng thuận tốt hơn so với trường hợp chỉ số tăng đơn lẻ."
        )

    if module_status["alerts"] == "negative":
        relationships.append(
            "Tab cảnh báo vẫn ghi nhận yếu tố rủi ro. Vì vậy, các tín hiệu "
            "tích cực ở những nhóm phân tích khác cần được đánh giá thận trọng."
        )

    if not relationships:
        relationships.append(
            "Các nhóm phân tích chưa hình thành mối quan hệ đủ rõ để xác nhận "
            "một xu hướng chủ đạo."
        )

    # --------------------------------------------------------
    # 5. XÁC ĐỊNH KẾT LUẬN CUỐI CÙNG
    # --------------------------------------------------------

    source_market_state = str(
        summary_row.get("market_state", "")
    ).strip().upper()

    # Trạng thái từ module market_confirmation là một đầu vào,
    # nhưng được đối chiếu với các tab thành phần trước khi kết luận.
    if len(available_modules) < 3:
        final_state = "CHƯA ĐỦ DỮ LIỆU"
        final_title = "Chưa đủ cơ sở đánh giá"
        final_color = "warning"
        confidence = "Thấp"
    elif (
        (
            source_market_state == "RỦI RO CAO"
            and negative_modules >= 2
        )
        or (
            negative_modules >= 3
            and module_status["alerts"] == "negative"
        )
    ):
        final_state = "RỦI RO CAO"
        final_title = "Thị trường đang ở trạng thái rủi ro cao"
        final_color = "error"
        confidence = "Cao" if negative_modules >= 3 else "Trung bình"
    elif (
        negative_modules >= 2
        and negative_modules > positive_modules
    ):
        final_state = "THẬN TRỌNG"
        final_title = "Thị trường đang suy yếu"
        final_color = "warning"
        confidence = "Trung bình"
    elif (
        positive_modules >= 3
        and negative_modules == 0
        and module_status["alerts"] != "negative"
    ):
        final_state = "TÍCH CỰC"
        final_title = "Thị trường có sự đồng thuận tích cực"
        final_color = "success"
        confidence = "Cao"
    elif (
        positive_modules >= 2
        and positive_modules > negative_modules
    ):
        final_state = "CẢI THIỆN NHƯNG CHƯA ĐỒNG THUẬN"
        final_title = "Thị trường có dấu hiệu cải thiện"
        final_color = "success"
        confidence = "Trung bình"
    else:
        final_state = "PHÂN HÓA"
        final_title = "Thị trường đang phân hóa"
        final_color = "warning"
        confidence = "Trung bình"

    # --------------------------------------------------------
    # 6. VIẾT NHẬN ĐỊNH TỔNG HỢP - KHÔNG LẶP BẢNG SỐ LIỆU
    # --------------------------------------------------------

    if final_state == "RỦI RO CAO":
        overall_text = (
            "Các tín hiệu tiêu cực đang xuất hiện ở nhiều lớp phân tích và "
            "có sự liên kết với nhau. Điểm cần chú ý không chỉ là diễn biến "
            "của chỉ số, mà là mức độ suy yếu của cổ phiếu, sự lan tỏa giữa "
            "các ngành và những cảnh báo còn hiện hữu. Trạng thái này cho thấy "
            "rủi ro thị trường đang ở mức cao; cần chờ các nhóm tín hiệu cùng "
            "cải thiện trước khi xác nhận sự hồi phục."
        )
    elif final_state == "THẬN TRỌNG":
        overall_text = (
            "Các yếu tố bất lợi đang chiếm ưu thế, nhưng chưa đủ cơ sở để "
            "khẳng định toàn bộ thị trường đã chuyển sang trạng thái rủi ro "
            "cao. Cần theo dõi xem áp lực suy yếu có tiếp tục lan sang các "
            "nhóm ngành và cổ phiếu khác hay bắt đầu thu hẹp."
        )
    elif final_state == "TÍCH CỰC":
        overall_text = (
            "Các nhóm phân tích chính đang tương đối đồng thuận. Sự cải thiện "
            "không chỉ thể hiện ở độ rộng mà còn được hỗ trợ bởi xu hướng cổ "
            "phiếu và sức khỏe ngành. Đây là trạng thái tích cực có độ lan tỏa; "
            "điều cần theo dõi là khả năng duy trì sự đồng thuận này trong "
            "những phiên tiếp theo."
        )
    elif final_state == "CẢI THIỆN NHƯNG CHƯA ĐỒNG THUẬN":
        overall_text = (
            "Một số nhóm tín hiệu đang cải thiện và có phần chiếm ưu thế, "
            "nhưng vẫn còn yếu tố chưa xác nhận xu hướng chung. Vì vậy, "
            "chưa nên xem sự cải thiện hiện tại là một xu hướng tăng đã "
            "được xác nhận đầy đủ."
        )
    elif final_state == "CHƯA ĐỦ DỮ LIỆU":
        overall_text = (
            "Một số module chưa có dữ liệu hợp lệ tại ngày phân tích hoặc "
            "không đủ thông tin để đối chiếu. Hệ thống không suy diễn trạng "
            "thái thị trường từ những phần dữ liệu còn thiếu."
        )
    else:
        overall_text = (
            "Các nhóm phân tích đang đưa ra những tín hiệu chưa đồng nhất. "
            "Thị trường chưa thể hiện sự xác nhận rõ ràng giữa độ rộng, "
            "xu hướng cổ phiếu, sức khỏe ngành và cảnh báo. Đây là trạng thái "
            "phân hóa; cần ưu tiên quan sát sự hội tụ của các tín hiệu thay "
            "vì chỉ dựa vào một chỉ báo riêng lẻ."
        )

    # --------------------------------------------------------
    # 7. HÀM Ý THEO DÕI THEO ĐÚNG TRẠNG THÁI
    # --------------------------------------------------------

    if final_state == "RỦI RO CAO":
        follow_up = (
            "Ưu tiên quan sát độ rộng có thu hẹp đà suy yếu hay không, "
            "các cổ phiếu có lấy lại xu hướng hay không và cảnh báo có giảm "
            "đi hay không. Một vài phiên hồi phục riêng lẻ chưa đủ xác nhận "
            "rằng rủi ro đã kết thúc."
        )
    elif final_state == "THẬN TRỌNG":
        follow_up = (
            "Theo dõi liệu các yếu tố tiêu cực có tiếp tục lan rộng hay "
            "bắt đầu suy giảm. Cần có sự cải thiện đồng thời ở độ rộng, "
            "xu hướng cổ phiếu và sức khỏe ngành để nâng mức đánh giá."
        )
    elif final_state in ["TÍCH CỰC", "CẢI THIỆN NHƯNG CHƯA ĐỒNG THUẬN"]:
        follow_up = (
            "Theo dõi khả năng duy trì độ rộng, sự tham gia của nhiều nhóm "
            "ngành và việc các cảnh báo có xuất hiện trở lại hay không. "
            "Nếu một trong các yếu tố này đảo chiều, cần đánh giá lại mức "
            "độ bền của trạng thái tích cực."
        )
    elif final_state == "CHƯA ĐỦ DỮ LIỆU":
        follow_up = (
            "Kiểm tra dữ liệu đầu vào và ngày cập nhật của các file trước "
            "khi sử dụng kết luận."
        )
    else:
        follow_up = (
            "Theo dõi nhóm tín hiệu nào sẽ xác nhận trước: độ rộng, xu hướng "
            "cổ phiếu hay sức khỏe ngành. Khi các nhóm này cùng hướng, "
            "độ tin cậy của nhận định mới được cải thiện."
        )

    # --------------------------------------------------------
    # 8. HIỂN THỊ TAB 8 - TẬP TRUNG VÀO KẾT LUẬN
    # --------------------------------------------------------

    st.caption(
        f"Ngày phân tích: {analysis_date.strftime('%d/%m/%Y')} "
        f"| Mức độ tin cậy: {confidence}"
    )

    if final_color == "error":
        st.error(f"🔴 **{final_title.upper()}**")
    elif final_color == "warning":
        st.warning(f"🟠 **{final_title.upper()}**")
    else:
        st.success(f"🟢 **{final_title.upper()}**")

    st.markdown("### Nhận định tổng hợp")
    st.write(overall_text)

    st.markdown("### Mối liên hệ giữa các tab phân tích")
    for relationship in relationships:
        st.markdown(f"- {relationship}")

    st.markdown("### Hàm ý theo dõi")
    st.write(follow_up)

    # Thông tin nguồn gốc kết luận, không lặp lại số liệu chi tiết
    with st.expander("Xem trạng thái các module được hệ thống đối chiếu"):
        module_names = {
            "breadth": "Độ rộng và sức mạnh giá",
            "trend": "Xu hướng vận động cổ phiếu",
            "sector": "Sức khỏe và lan tỏa ngành",
            "alerts": "Tín hiệu cảnh báo"
        }

        for key, name in module_names.items():
            st.write(f"**{name}:** {_t8_status_label(module_status[key])}")

        st.caption(
            "Trạng thái từng module được dùng làm đầu vào để tổng hợp, "
            "không phải một kết luận độc lập. Các module thiếu dữ liệu "
            "được giữ ở trạng thái 'Chưa đủ dữ liệu'."
        )

        if active_alerts is not None and not active_alerts.empty:
            st.markdown("**Cảnh báo ghi nhận trong ngày phân tích:**")
            if "alert_reason" in active_alerts.columns:
                reasons = (
                    active_alerts["alert_reason"].dropna().astype(str)
                    .drop_duplicates().tolist()
                )
                for reason in reasons[:8]:
                    st.write(f"- {reason}")
            else:
                st.write(
                    f"Có {len(active_alerts)} bản ghi cảnh báo "
                    "trong ngày phân tích."
                )

        if not signals_today.empty and "signal_message" in signals_today.columns:
            st.markdown("**Tín hiệu từ hệ thống:**")
            messages = (
                signals_today["signal_message"].dropna().astype(str)
                .drop_duplicates().tolist()
            )
            for message in messages[:8]:
                st.write(f"- {message}")

    st.caption(
        "Kết luận được tạo từ dữ liệu hiện có của các module. "
        "Đây là công cụ hỗ trợ đánh giá trạng thái thị trường, "
        "không phải dự báo chắc chắn hoặc khuyến nghị mua bán."
    )



# ============================================================
# TAB 7: KIỂM ĐỊNH LỊCH SỬ
# ============================================================

with tab7:

    st.title("KIỂM ĐỊNH LỊCH SỬ")

    st.markdown("""
    Đánh giá dữ liệu và kết quả phân tích của Market Breadth Radar VN
    trên các phiên giao dịch trong quá khứ.

    Nội dung kiểm định tập trung vào tính nhất quán của dữ liệu,
    mức độ bao phủ của các chỉ tiêu và những trường hợp phân kỳ
    giữa VN-Index với độ rộng thị trường.
    """)

    validation_daily = data.get(
        "validation_daily",
        pd.DataFrame()
    ).copy()

    validation_summary = data.get(
        "validation_summary",
        pd.DataFrame()
    ).copy()

    validation_cases = data.get(
        "validation_cases",
        pd.DataFrame()
    ).copy()

    # --------------------------------------------------------
    # 1. KIỂM TRA DỮ LIỆU
    # --------------------------------------------------------

    if validation_daily.empty:

        st.warning(
            "Chưa có dữ liệu kiểm định lịch sử. "
            "Hãy chạy lệnh: python -m src.validation.backtest_engine"
        )

    else:

        validation_daily["trading_date"] = pd.to_datetime(
            validation_daily["trading_date"],
            errors="coerce"
        )

        validation_daily = validation_daily.dropna(
            subset=["trading_date"]
        ).sort_values("trading_date")

        if not validation_cases.empty:
            validation_cases["trading_date"] = pd.to_datetime(
                validation_cases["trading_date"],
                errors="coerce"
            )

        # ----------------------------------------------------
        # 2. HÀM HỖ TRỢ
        # ----------------------------------------------------

        def validation_bool(series):

            return (
                series.astype(str)
                .str.strip()
                .str.lower()
                .isin(["true", "1", "yes", "y"])
            )

        def validation_mean(column):

            if column not in validation_daily.columns:
                return None

            values = pd.to_numeric(
                validation_daily[column],
                errors="coerce"
            ).dropna()

            return None if values.empty else values.mean()

        def validation_count(column):

            if column not in validation_daily.columns:
                return 0

            return int(
                validation_bool(
                    validation_daily[column]
                ).sum()
            )

        def validation_pct(value, total):

            if total <= 0:
                return "—"

            return f"{value / total * 100:.2f}%"

        # ----------------------------------------------------
        # 3. TÍNH CÁC CHỈ TIÊU KIỂM ĐỊNH
        # ----------------------------------------------------

        total_sessions = len(validation_daily)

        valid_breadth_sessions = validation_count(
            "breadth_valid"
        )

        quality_pass_sessions = validation_count(
            "data_quality_pass"
        )

        quality_pass_pct = (
            quality_pass_sessions / valid_breadth_sessions * 100
            if valid_breadth_sessions > 0
            else None
        )

        negative_divergence = int(
            (
                validation_daily["market_confirmation"]
                == "PHÂN KỲ TIÊU CỰC"
            ).sum()
        ) if "market_confirmation" in validation_daily.columns else 0

        positive_divergence = int(
            (
                validation_daily["market_confirmation"]
                == "PHÂN KỲ TÍCH CỰC"
            ).sum()
        ) if "market_confirmation" in validation_daily.columns else 0

        concordant_up = int(
            (
                validation_daily["market_confirmation"]
                == "ĐỒNG THUẬN TĂNG"
            ).sum()
        ) if "market_confirmation" in validation_daily.columns else 0

        concordant_down = int(
            (
                validation_daily["market_confirmation"]
                == "ĐỒNG THUẬN GIẢM"
            ).sum()
        ) if "market_confirmation" in validation_daily.columns else 0

        trend_available = validation_count(
            "trend_data_available"
        )

        sector_available = validation_count(
            "sector_data_available"
        )

        ma20_available = validation_count(
            "ma20_data_available"
        )

        ma50_available = validation_count(
            "ma50_data_available"
        )

        avg_above_ma20 = validation_mean(
            "hose_above_ma20_pct"
        )

        avg_above_ma50 = validation_mean(
            "hose_above_ma50_pct"
        )

        avg_trend_strength = validation_mean(
            "market_trend_strength_pct"
        )

        avg_weak_sector_pct = validation_mean(
            "weak_sector_pct"
        )

        # ----------------------------------------------------
        # 4. THỜI GIAN VÀ PHẠM VI KIỂM ĐỊNH
        # ----------------------------------------------------

        first_date = validation_daily["trading_date"].min()
        last_date = validation_daily["trading_date"].max()

        st.caption(
            f"Khoảng thời gian kiểm định: "
            f"{first_date.strftime('%d/%m/%Y')} – "
            f"{last_date.strftime('%d/%m/%Y')} "
            f"| Tổng số phiên: {total_sessions:,}"
        )

        st.info(
            "Đây là kiểm định lịch sử mang tính mô tả và kiểm tra "
            "tính nhất quán dữ liệu. Hệ thống không dự báo diễn biến "
            "tương lai nên không sử dụng tỷ lệ dự báo đúng/sai."
        )

        st.markdown("---")

        # ----------------------------------------------------
        # 5. TỔNG QUAN KIỂM ĐỊNH
        # ----------------------------------------------------

        st.subheader("1. Tổng quan kiểm định")

        c1, c2, c3, c4 = st.columns(4)

        c1.metric(
            "Tổng số phiên",
            f"{total_sessions:,}"
        )

        c2.metric(
            "Phiên đủ dữ liệu độ rộng",
            f"{valid_breadth_sessions:,}",
            validation_pct(
                valid_breadth_sessions,
                total_sessions
            )
        )

        c3.metric(
            "Phiên đạt kiểm tra chất lượng",
            f"{quality_pass_sessions:,}"
        )

        c4.metric(
            "Tỷ lệ đạt kiểm tra",
            (
                f"{quality_pass_pct:.2f}%"
                if quality_pass_pct is not None
                else "—"
            )
        )

        st.caption(
            "Kiểm tra chất lượng gồm tính nhất quán giữa số lượng "
            "cổ phiếu, Net Breadth và Breadth Index trong dữ liệu "
            "độ rộng HOSE."
        )

        # ----------------------------------------------------
        # 6. MỨC ĐỘ BAO PHỦ DỮ LIỆU
        # ----------------------------------------------------

        st.markdown("---")
        st.subheader("2. Mức độ bao phủ dữ liệu phân tích")

        coverage = pd.DataFrame({
            "Chỉ tiêu": [
                "Độ rộng thị trường hợp lệ",
                "Dữ liệu xu hướng",
                "Dữ liệu sức khỏe ngành",
                "Dữ liệu MA20",
                "Dữ liệu MA50"
            ],
            "Số phiên có dữ liệu": [
                valid_breadth_sessions,
                trend_available,
                sector_available,
                ma20_available,
                ma50_available
            ]
        })

        coverage["Tỷ lệ bao phủ (%)"] = (
            coverage["Số phiên có dữ liệu"]
            / total_sessions * 100
            if total_sessions > 0
            else 0
        )

        col1, col2 = st.columns([1, 1.3])

        with col1:

            st.dataframe(
                coverage,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "Tỷ lệ bao phủ (%)": st.column_config.NumberColumn(
                        format="%.2f%%"
                    )
                }
            )

        with col2:

            fig_coverage = px.bar(
                coverage,
                x="Tỷ lệ bao phủ (%)",
                y="Chỉ tiêu",
                orientation="h",
                text="Tỷ lệ bao phủ (%)"
            )

            fig_coverage.update_layout(
                height=300,
                showlegend=False,
                xaxis_title="Tỷ lệ bao phủ (%)",
                yaxis_title="",
                margin=dict(l=10, r=20, t=20, b=20)
            )

            fig_coverage.update_traces(
                texttemplate="%{text:.1f}%",
                textposition="outside"
            )

            fig_coverage.update_xaxes(
                range=[0, 110]
            )

            st.plotly_chart(
                fig_coverage,
                use_container_width=True
            )

        # ----------------------------------------------------
        # 7. THỐNG KÊ CÁC TRẠNG THÁI THỊ TRƯỜNG
        # ----------------------------------------------------

        st.markdown("---")
        st.subheader("3. Các trạng thái thị trường trong lịch sử")

        confirmation_order = [
            "PHÂN KỲ TIÊU CỰC",
            "PHÂN KỲ TÍCH CỰC",
            "ĐỒNG THUẬN TĂNG",
            "ĐỒNG THUẬN GIẢM",
            "KHÔNG CÓ PHÂN KỲ RÕ RÀNG"
        ]

        if "market_confirmation" in validation_daily.columns:

            confirmation_counts = (
                validation_daily["market_confirmation"]
                .value_counts()
                .reindex(
                    confirmation_order,
                    fill_value=0
                )
                .rename_axis("Trạng thái")
                .reset_index(name="Số phiên")
            )

            c1, c2, c3, c4 = st.columns(4)

            c1.metric(
                "Phân kỳ tiêu cực",
                f"{negative_divergence:,}"
            )

            c2.metric(
                "Phân kỳ tích cực",
                f"{positive_divergence:,}"
            )

            c3.metric(
                "Đồng thuận tăng",
                f"{concordant_up:,}"
            )

            c4.metric(
                "Đồng thuận giảm",
                f"{concordant_down:,}"
            )

            fig_confirmation = px.bar(
                confirmation_counts,
                x="Trạng thái",
                y="Số phiên",
                text="Số phiên",
                color="Trạng thái"
            )

            fig_confirmation.update_layout(
                height=400,
                showlegend=False,
                xaxis_title="",
                yaxis_title="Số phiên",
                margin=dict(l=15, r=15, t=25, b=80)
            )

            fig_confirmation.update_traces(
                textposition="outside"
            )

            st.plotly_chart(
                fig_confirmation,
                use_container_width=True
            )

            st.dataframe(
                confirmation_counts,
                use_container_width=True,
                hide_index=True
            )

        # ----------------------------------------------------
        # 8. SO SÁNH HOSE VÀ NHÓM NGOÀI VIC, VHM, VRE
        # ----------------------------------------------------

        st.markdown("---")
        st.subheader(
            "4. Mức độ khác biệt giữa HOSE và nhóm ngoài VIC, VHM, VRE"
        )

        gap_breadth = validation_mean(
            "breadth_index_gap"
        )

        gap_net = validation_mean(
            "net_breadth_gap"
        )

        c1, c2 = st.columns(2)

        c1.metric(
            "Chênh lệch Breadth Index bình quân",
            (
                f"{gap_breadth:.4f}"
                if gap_breadth is not None
                else "—"
            )
        )

        c2.metric(
            "Chênh lệch Net Breadth bình quân",
            (
                f"{gap_net:.4f}"
                if gap_net is not None
                else "—"
            )
        )

        st.caption(
            "Chênh lệch được tính bằng HOSE trừ nhóm cổ phiếu "
            "loại trừ VIC, VHM và VRE. Đây là phạm vi so sánh "
            "phân tích, không phải một chỉ số chính thức."
        )

        # ----------------------------------------------------
        # 9. DIỄN BIẾN ĐỘ RỘNG LỊCH SỬ
        # ----------------------------------------------------

        st.markdown("---")
        st.subheader("5. Diễn biến độ rộng trong giai đoạn kiểm định")

        chart_columns = [
            "trading_date",
            "hose_breadth_index",
            "ex_breadth_index"
        ]

        if all(
            col in validation_daily.columns
            for col in chart_columns
        ):

            breadth_chart = validation_daily[
                chart_columns
            ].copy()

            breadth_chart = breadth_chart.melt(
                id_vars="trading_date",
                value_vars=[
                    "hose_breadth_index",
                    "ex_breadth_index"
                ],
                var_name="Phạm vi",
                value_name="Breadth Index"
            )

            breadth_chart["Phạm vi"] = (
                breadth_chart["Phạm vi"].replace({
                    "hose_breadth_index": "HOSE",
                    "ex_breadth_index": "Ngoài VIC, VHM, VRE"
                })
            )

            breadth_chart["Breadth Index"] = pd.to_numeric(
                breadth_chart["Breadth Index"],
                errors="coerce"
            )

            breadth_chart = breadth_chart.dropna(
                subset=["Breadth Index"]
            )

            fig_breadth = px.line(
                breadth_chart,
                x="trading_date",
                y="Breadth Index",
                color="Phạm vi",
                labels={
                    "trading_date": "Ngày giao dịch",
                    "Breadth Index": "Breadth Index"
                }
            )

            fig_breadth.add_hline(
                y=0,
                line_dash="dash",
                line_color="gray"
            )

            fig_breadth.update_layout(
                height=420,
                hovermode="x unified"
            )

            st.plotly_chart(
                fig_breadth,
                use_container_width=True
            )

        # ----------------------------------------------------
        # 10. ĐÁNH GIÁ XU HƯỚNG VÀ SỨC KHỎE NGÀNH
        # ----------------------------------------------------

        st.markdown("---")
        st.subheader("6. Tổng hợp xu hướng và sức khỏe ngành")

        c1, c2, c3, c4 = st.columns(4)

        c1.metric(
            "Tỷ lệ trên MA20 bình quân",
            (
                f"{avg_above_ma20:.2f}%"
                if avg_above_ma20 is not None
                else "—"
            )
        )

        c2.metric(
            "Tỷ lệ trên MA50 bình quân",
            (
                f"{avg_above_ma50:.2f}%"
                if avg_above_ma50 is not None
                else "—"
            )
        )

        c3.metric(
            "Trend Strength bình quân",
            (
                f"{avg_trend_strength:.2f}%"
                if avg_trend_strength is not None
                else "—"
            )
        )

        c4.metric(
            "Tỷ lệ ngành tiêu cực bình quân",
            (
                f"{avg_weak_sector_pct:.2f}%"
                if avg_weak_sector_pct is not None
                else "—"
            )
        )

        # ----------------------------------------------------
        # 11. CÁC PHIÊN PHÂN KỲ TIÊU BIỂU
        # ----------------------------------------------------

        st.markdown("---")
        st.subheader("7. Lịch sử các phiên phân kỳ")

        if validation_cases.empty:

            st.info(
                "Không có dữ liệu phiên phân kỳ trong bảng kiểm định."
            )

        else:

            case_view = validation_cases.copy()

            case_view = case_view.sort_values(
                "trading_date",
                ascending=False
            )

            case_view["trading_date"] = (
                case_view["trading_date"].dt.strftime("%d/%m/%Y")
            )

            case_columns = {
                "trading_date": "Ngày giao dịch",
                "vnindex_return_pct": "VN-Index biến động (%)",
                "hose_net_breadth": "Net Breadth HOSE",
                "hose_breadth_index": "Breadth Index HOSE",
                "hose_advance_ratio_pct": "Tỷ lệ mã tăng HOSE (%)",
                "hose_above_ma20_pct": "Trên MA20 HOSE (%)",
                "ex_net_breadth": "Net Breadth ngoài VIC, VHM, VRE",
                "ex_breadth_index": "Breadth Index ngoài VIC, VHM, VRE",
                "breadth_index_gap": "Chênh lệch Breadth Index",
                "market_confirmation": "Trạng thái",
                "case_description": "Diễn giải"
            }

            case_view = case_view.rename(
                columns=case_columns
            )

            display_case_columns = [
                col for col in case_columns.values()
                if col in case_view.columns
            ]

            st.dataframe(
                case_view[display_case_columns],
                use_container_width=True,
                hide_index=True
            )

            st.caption(
                f"Tổng số phiên phân kỳ được ghi nhận: "
                f"{len(validation_cases):,} phiên. "
                "Bảng được sắp xếp theo ngày mới nhất."
            )

        # ----------------------------------------------------
        # 12. BẢNG CHỈ TIÊU KIỂM ĐỊNH CHI TIẾT
        # ----------------------------------------------------

        st.markdown("---")
        st.subheader("8. Bảng tổng hợp chỉ tiêu kiểm định")

        if not validation_summary.empty:

            st.dataframe(
                validation_summary,
                use_container_width=True,
                hide_index=True
            )

        else:

            st.info(
                "Chưa có bảng tổng hợp chỉ tiêu kiểm định."
            )

        # ----------------------------------------------------
        # 13. KẾT LUẬN KIỂM ĐỊNH
        # ----------------------------------------------------

        st.markdown("---")
        st.subheader("9. Kết luận kiểm định")

        if (
            quality_pass_pct is not None
            and quality_pass_pct >= 99
        ):

            st.success(
                f"Các phép kiểm tra tính nhất quán dữ liệu đạt "
                f"{quality_pass_pct:.2f}% trên các phiên có dữ liệu "
                "độ rộng hợp lệ."
            )

        elif quality_pass_pct is not None:

            st.warning(
                f"Tỷ lệ phiên đạt kiểm tra chất lượng là "
                f"{quality_pass_pct:.2f}%. Cần rà soát các phiên "
                "không đạt trước khi sử dụng kết quả phân tích."
            )

        st.markdown(
            f"""
            - Hệ thống đã tổng hợp dữ liệu của **{total_sessions:,} phiên**.
            - Có **{negative_divergence:,} phiên phân kỳ tiêu cực**
              và **{positive_divergence:,} phiên phân kỳ tích cực**.
            - Dữ liệu xu hướng có mặt trong **{trend_available:,} phiên**.
            - Dữ liệu sức khỏe ngành có mặt trong **{sector_available:,} phiên**.
            """
        )

        st.info(
            "Kết quả kiểm định cho thấy mức độ nhất quán và khả năng "
            "bao phủ dữ liệu lịch sử của hệ thống. Các thống kê phân kỳ "
            "giúp mô tả những thời điểm VN-Index và độ rộng thị trường "
            "không đồng thuận. Kết quả này không chứng minh khả năng "
            "dự báo, không đo lường lợi nhuận đầu tư và không phải "
            "khuyến nghị mua hoặc bán."
        )

# ============================================================
# TAB 8: KIỂM TRA DỮ LIỆU
# ============================================================

with tab8:

    st.subheader("Tình trạng dữ liệu đầu vào")

    rows = []

    for key, table_name in TABLES.items():

        df = data[key]

        rows.append({
            "Tên bảng SQLite": table_name,
            "Trạng thái": "Có dữ liệu" if not df.empty else "Chưa có dữ liệu",
            "Số dòng": len(df),
            "Số cột": len(df.columns),
            "Ngày mới nhất": (
                df["trading_date"].max().strftime("%d/%m/%Y")
                if (
                    not df.empty
                    and "trading_date" in df.columns
                    and df["trading_date"].notna().any()
                )
                else "—"
            )
        })

    st.dataframe(
        pd.DataFrame(rows),
        use_container_width=True,
        hide_index=True
    )

    st.markdown("#### Giải thích các chỉ tiêu")

    st.markdown("""
    - **Net Breadth:** số cổ phiếu tăng trừ số cổ phiếu giảm.
    - **Breadth Index:** chỉ báo đo lường độ rộng thị trường.
    - **MA20/MA50:** tỷ lệ cổ phiếu có giá nằm trên đường trung bình 20/50 phiên.
    - **Trend Strength:** chỉ báo tổng hợp sức mạnh xu hướng tăng và giảm.
    - **Sức khỏe ngành:** phân loại trạng thái từng nhóm ngành trên từng sàn.
    - **Ex-Vingroup:** nhóm phân tích loại trừ VIC, VHM và VRE,
      không phải chỉ số chứng khoán chính thức.
    """)

# ============================================================
# TAB 9. HƯỚNG DẪN SỬ DỤNG
# ============================================================

with tab9:

    st.title("HƯỚNG DẪN SỬ DỤNG")
    st.markdown(
        """
        Chào mừng bạn đến với **Market Breadth Radar Vietnam**.

        Đây là công cụ hỗ trợ nhà đầu tư quan sát và đánh giá sức khỏe
        chung của thị trường chứng khoán Việt Nam thông qua độ rộng
        thị trường, xu hướng giá cổ phiếu, sức khỏe ngành và các tín hiệu
        phân kỳ.
        """
    )

    st.divider()

    # --------------------------------------------------------
    # 1. GIỚI THIỆU
    # --------------------------------------------------------

    st.header("1. Phần mềm này dùng để làm gì?")

    st.markdown(
        """
        Khi theo dõi thị trường chứng khoán, nhiều nhà đầu tư thường
        nhìn vào điểm số VN-Index để đánh giá thị trường đang tốt hay xấu.

        Tuy nhiên, điểm số VN-Index chưa phản ánh đầy đủ diễn biến của
        toàn bộ cổ phiếu trên thị trường.


        Phần mềm giúp người dùng trả lời các câu hỏi:

        1. Thị trường đang thực sự mạnh hay yếu?
        2. Đà tăng hoặc giảm của VN-Index có được nhiều cổ phiếu xác nhận không?
        3. Nhóm cổ phiếu ngoài VIC, VHM, VRE đang diễn biến như thế nào?
        4. Phần lớn cổ phiếu đang nằm trên hay dưới các đường trung bình giá?
        5. Những ngành nào đang suy yếu hoặc cải thiện?
        6. Có xuất hiện sự bất đồng giữa VN-Index và diễn biến chung của cổ phiếu không?
        """
    )

    st.divider()

    # --------------------------------------------------------
    # 2. BẮT ĐẦU SỬ DỤNG
    # --------------------------------------------------------

    st.header("2. Bắt đầu sử dụng phần mềm")

    st.markdown(
        """
    
        ### Bước 1. Kiểm tra ngày dữ liệu

        Trước khi phân tích, hãy kiểm tra ngày dữ liệu mới nhất được hiển thị
        trên Dashboard.

        Các chỉ tiêu và biểu đồ được xây dựng dựa trên dữ liệu lịch sử
        đã được cập nhật vào hệ thống.

        ### Bước 2. Cập nhật dữ liệu

        Nếu phần mềm có nút **Cập nhật dữ liệu** ở thanh bên:

        1. Nhấn nút cập nhật.
        2. Chờ hệ thống lấy dữ liệu từ SSI.
        3. Theo dõi tiến trình cập nhật trên màn hình.
        4. Chờ thông báo hoàn tất trước khi sử dụng các kết quả phân tích(khoảng 3-4 phút).

        Hệ thống sử dụng dữ liệu giao dịch theo phiên và bổ sung dữ liệu
        còn thiếu vào cơ sở dữ liệu.

        Việc cập nhật không đồng nghĩa với việc có dữ liệu của phiên
        giao dịch đang diễn ra. Nếu thị trường chưa kết thúc phiên hoặc
        SSI chưa cung cấp dữ liệu mới, ngày dữ liệu mới nhất có thể vẫn
        là phiên giao dịch trước đó.

        ### Bước 4. Bắt đầu đọc Dashboard

        Người mới sử dụng nên đọc theo thứ tự từ tab Tổng quan đến các tab
        phân tích chi tiết.
        """
    )

    st.warning(
        "Không nên đánh giá thị trường chỉ dựa trên một chỉ tiêu hoặc "
        "một biểu đồ riêng lẻ. Hãy kết hợp nhiều nhóm thông tin."
    )

    st.divider()

    # --------------------------------------------------------
    # 3. HƯỚNG DẪN TỪNG TAB
    # --------------------------------------------------------

    st.header("3. Hướng dẫn sử dụng từng chức năng")

    with st.expander("TAB 1 - TỔNG QUAN", expanded=True):

        st.markdown(
            """
            **Mục đích:** Cung cấp bức tranh tổng thể về thị trường trong
            phiên giao dịch gần nhất có dữ liệu.

            Đây là tab người dùng nên xem đầu tiên.

            **Các thông tin cần chú ý:**

            **1. VN-Index**

            VN-Index là chỉ số đại diện cho biến động giá của nhóm cổ phiếu
            trên sàn HOSE.

            - Giá trị chỉ số: mức điểm hiện tại của VN-Index.
            - Thay đổi điểm: số điểm tăng hoặc giảm so với phiên trước.
            - Phần trăm thay đổi: tỷ lệ tăng hoặc giảm của chỉ số.

            VN-Index tăng điểm cho thấy chỉ số tăng, nhưng chưa chắc phần lớn
            cổ phiếu trên thị trường đều tăng.

            **2. Số lượng cổ phiếu tăng, giảm và đứng giá**

            - Tăng giá: số cổ phiếu có giá đóng cửa cao hơn phiên trước.
            - Giảm giá: số cổ phiếu có giá đóng cửa thấp hơn phiên trước.
            - Đứng giá: số cổ phiếu không thay đổi giá đóng cửa.

            Nếu số cổ phiếu giảm nhiều hơn số cổ phiếu tăng, thị trường có
            thể đang có độ rộng tiêu cực.

            **3. Thanh khoản**

            Thanh khoản phản ánh giá trị giao dịch trên thị trường.

            Thanh khoản cao cho thấy giá trị giao dịch lớn, nhưng không
            mặc định đồng nghĩa với thị trường tích cực. Cần kết hợp với
            số lượng cổ phiếu tăng và giảm để đánh giá.

            **4. Độ rộng HOSE và nhóm ngoài VIC, VHM, VRE**

            Phần này giúp người dùng so sánh diễn biến của toàn bộ nhóm
            cổ phiếu HOSE với nhóm cổ phiếu sau khi loại VIC, VHM và VRE.

            Nếu HOSE có diễn biến tích cực hơn đáng kể so với nhóm ngoài
            VIC, VHM, VRE, người dùng nên chú ý khả năng một số cổ phiếu
            vốn hóa lớn đang ảnh hưởng mạnh đến bức tranh chung.
            """
        )

    with st.expander("TAB 2 - ĐỘ RỘNG THỊ TRƯỜNG"):

        st.markdown(
            """
            **Mục đích:** Đánh giá mức độ lan tỏa của đà tăng hoặc giảm
            trên thị trường.

            Đây là một trong những chức năng quan trọng nhất của phần mềm.

            **1. Net Breadth (Độ rộng ròng)**

            Công thức:

            Net Breadth = Số cổ phiếu tăng giá - Số cổ phiếu giảm giá

            Cách đọc:

            - Giá trị dương: số cổ phiếu tăng nhiều hơn số cổ phiếu giảm.
            - Giá trị âm: số cổ phiếu giảm nhiều hơn số cổ phiếu tăng.
            - Giá trị gần 0: số cổ phiếu tăng và giảm tương đối cân bằng.

            Ví dụ:

            Nếu có 200 cổ phiếu tăng và 300 cổ phiếu giảm:

            Net Breadth = 200 - 300 = -100.

            Điều này cho thấy số cổ phiếu giảm đang nhiều hơn số cổ phiếu tăng
            100 mã.

            **2. Advance Ratio (Tỷ lệ cổ phiếu tăng giá)**

            Chỉ tiêu thể hiện tỷ trọng cổ phiếu tăng giá trong tổng số cổ phiếu
            được đưa vào đánh giá.

            - Tỷ lệ cao: số lượng cổ phiếu tăng chiếm tỷ trọng lớn.
            - Tỷ lệ thấp: số lượng cổ phiếu tăng chiếm tỷ trọng nhỏ.

            **3. Breadth Index (Chỉ số độ rộng)**

            Đây là chỉ tiêu tổng hợp phản ánh tương quan giữa số cổ phiếu
            tăng và giảm.

            Cách đọc:

            - Giá trị dương: độ rộng nghiêng về phía tăng giá.
            - Giá trị âm: độ rộng nghiêng về phía giảm giá.
            - Giá trị gần 0: tương quan tăng - giảm tương đối cân bằng.

            Giá trị càng âm cho thấy áp lực giảm giá càng chiếm ưu thế.
            Giá trị càng dương cho thấy số cổ phiếu tăng giá chiếm ưu thế.

            **4. Tỷ lệ cổ phiếu nằm trên MA20 và MA50**

            MA là đường trung bình động của giá cổ phiếu.

            - MA20: giá trung bình của 20 phiên giao dịch gần nhất.
            - MA50: giá trung bình của 50 phiên giao dịch gần nhất.

            Tỷ lệ cổ phiếu trên MA20 cho biết có bao nhiêu phần trăm cổ phiếu
            đang có giá đóng cửa cao hơn đường trung bình 20 phiên.

            Tương tự, tỷ lệ trên MA50 cho biết tỷ trọng cổ phiếu có giá đóng
            cửa cao hơn đường trung bình 50 phiên.

            Cách đọc:

            - Tỷ lệ cao: nhiều cổ phiếu đang duy trì giá trên đường trung bình.
            - Tỷ lệ thấp: nhiều cổ phiếu đang nằm dưới đường trung bình.
            - Tỷ lệ tăng qua nhiều phiên: độ rộng xu hướng có dấu hiệu cải thiện.
            - Tỷ lệ giảm qua nhiều phiên: độ rộng xu hướng có dấu hiệu suy yếu.

            **5. Bộ lọc phạm vi thị trường**

            Người dùng có thể chọn phạm vi phân tích nếu giao diện cung cấp
            bộ lọc tương ứng:

            - HOSE: toàn bộ cổ phiếu thuộc phạm vi HOSE được hệ thống đưa vào
              tính toán.
            - EX_VINGROUP: nhóm cổ phiếu HOSE sau khi loại VIC, VHM và VRE.
            - ALL, HNX, UPCOM: các phạm vi dữ liệu tương ứng nếu được cung cấp
              trong bộ lọc.

            **Lưu ý:** EX_VINGROUP là cách gọi phạm vi phân tích riêng của
            phần mềm, không phải một chỉ số chính thức của thị trường.

            **Cách sử dụng:**

            Chọn HOSE và EX_VINGROUP để so sánh. Nếu cả hai cùng tích cực,
            diễn biến tăng có xu hướng lan tỏa rộng hơn. Nếu HOSE tích cực
            nhưng EX_VINGROUP yếu, cần thận trọng khi đánh giá sức mạnh
            chung của thị trường.
            """
        )

    with st.expander("TAB 3 - XU HƯỚNG GIÁ"):

        st.markdown(
            """
            **Mục đích:** Quan sát trạng thái xu hướng của các cổ phiếu
            dựa trên vị trí giá và các đường trung bình động.

            Hệ thống phân loại cổ phiếu thành các trạng thái:

            **1. XU HƯỚNG TĂNG**

            Giá cổ phiếu và các chỉ báo xu hướng đáp ứng điều kiện phân loại
            tăng của hệ thống.

            Đây là nhóm cổ phiếu có diễn biến xu hướng tích cực hơn.

            **2. XU HƯỚNG GIẢM**

            Giá cổ phiếu và các chỉ báo xu hướng đáp ứng điều kiện phân loại
            giảm của hệ thống.

            Đây là nhóm cổ phiếu đang có diễn biến suy yếu.

            **3. ĐI NGANG**

            Cổ phiếu chưa thể hiện xu hướng tăng hoặc giảm rõ ràng theo
            điều kiện phân loại của hệ thống.

            **4. CHUYỂN TIẾP**

            Cổ phiếu đang có dấu hiệu thay đổi trạng thái xu hướng, chưa
            được xếp rõ ràng vào nhóm tăng hoặc giảm.

            **5. CHƯA ĐỦ DỮ LIỆU**

            Cổ phiếu chưa có đủ dữ liệu để hệ thống đánh giá đáng tin cậy
            theo các điều kiện tính toán.

            **Các chỉ tiêu tổng hợp:**

            - Tỷ lệ xu hướng tăng: tỷ trọng cổ phiếu thuộc nhóm xu hướng tăng.
            - Tỷ lệ xu hướng giảm: tỷ trọng cổ phiếu thuộc nhóm xu hướng giảm.
            - Tỷ lệ đi ngang: tỷ trọng cổ phiếu thuộc nhóm đi ngang.
            - Tỷ lệ chuyển tiếp: tỷ trọng cổ phiếu thuộc nhóm chuyển tiếp.
            - Trend Strength: chỉ tiêu tổng hợp phản ánh tương quan giữa
              nhóm xu hướng tăng và giảm theo cách tính của hệ thống.

            Cách đọc:

            - Trend Strength dương: xu hướng tăng đang chiếm ưu thế.
            - Trend Strength âm: xu hướng giảm đang chiếm ưu thế.
            - Trend Strength gần 0: tương quan giữa hai nhóm tương đối cân bằng.

            **Cách sử dụng:**

            Không chỉ nhìn vào số lượng cổ phiếu tăng hoặc giảm trong một
            phiên. Hãy quan sát tỷ lệ các nhóm xu hướng qua nhiều phiên
            để nhận biết thị trường đang cải thiện hay suy yếu.
            """
        )

    with st.expander("TAB 4 - SỨC KHỎE NGÀNH"):

        st.markdown(
            """
            **Mục đích:** Xác định ngành nào đang có diễn biến tích cực,
            ngành nào đang suy yếu và ngành nào có dấu hiệu cải thiện.

            Hệ thống phân tích các cổ phiếu theo nhóm ngành.

            **Các trạng thái ngành:**

            - TÍCH CỰC: ngành có các chỉ tiêu độ rộng và xu hướng đáp ứng
              điều kiện tích cực của hệ thống.
            - TIÊU CỰC: ngành có các chỉ tiêu cho thấy trạng thái suy yếu.
            - TRUNG TÍNH: ngành chưa thể hiện trạng thái tích cực hoặc
              tiêu cực rõ ràng.
            - CHƯA ĐỦ DỮ LIỆU: chưa có đủ số liệu để phân loại.

            **Các chỉ tiêu nên quan sát:**

            - Số cổ phiếu tăng và giảm trong ngành.
            - Net Breadth của ngành.
            - Breadth Index của ngành.
            - Tỷ lệ cổ phiếu nằm trên MA20.
            - Tỷ lệ cổ phiếu nằm trên MA50.
            - Thanh khoản của ngành.
            - Thứ hạng của ngành theo các tiêu chí.

            **Bản đồ nhiệt ngành (Heatmap)**

            Màu sắc giúp người dùng nhận biết nhanh nhóm ngành đang mạnh
            hoặc yếu theo chỉ tiêu được lựa chọn trên biểu đồ.

            Màu sắc cần được đọc cùng tên chỉ tiêu và thang giá trị,
            không nên chỉ nhìn màu để đưa ra kết luận.

            **Danh sách cổ phiếu thành phần**

            Khi chọn một ngành trên giao diện, người dùng có thể xem
            danh sách cổ phiếu thuộc ngành đó nếu chức năng được hiển thị.

            **Cách sử dụng:**

            1. Quan sát tổng thể các ngành.
            2. Xác định ngành có trạng thái tích cực hoặc tiêu cực.
            3. Đối chiếu các chỉ tiêu độ rộng và MA20, MA50.
            4. Chọn ngành để xem các cổ phiếu thành phần.
            5. Không mặc định rằng mọi cổ phiếu trong một ngành đều có
               diễn biến giống nhau.
            """
        )

    with st.expander("TAB 5 - TÍN HIỆU CẢNH BÁO"):

        st.markdown(
            """
            **Mục đích:** Phát hiện những trường hợp diễn biến VN-Index
            không đồng thuận với độ rộng thị trường hoặc sức khỏe của
            nhóm cổ phiếu.

            **1. Phân kỳ tiêu cực**

            Xảy ra khi:

            - VN-Index tăng điểm.
            - Net Breadth HOSE âm.

            Điều này cho thấy chỉ số tăng nhưng số cổ phiếu giảm nhiều
            hơn số cổ phiếu tăng.

            Ví dụ:

            VN-Index tăng 0,5%, nhưng Net Breadth = -120.

            Có thể hiểu rằng đà tăng của chỉ số chưa được phần lớn cổ phiếu
            xác nhận.

            **2. Phân kỳ tích cực**

            Xảy ra khi:

            - VN-Index giảm điểm.
            - Net Breadth HOSE dương.

            Điều này cho thấy chỉ số giảm nhưng số cổ phiếu tăng vẫn nhiều
            hơn số cổ phiếu giảm.

            Đây là biểu hiện cho thấy diễn biến bên trong thị trường có
            thể tích cực hơn so với mức giảm của chỉ số.

            **3. Tín hiệu suy yếu MA20**

            Tín hiệu này phản ánh tình trạng tỷ lệ cổ phiếu nằm trên MA20
            suy giảm theo điều kiện cảnh báo của hệ thống.

            Khi tỷ lệ này giảm, có thể ngày càng nhiều cổ phiếu mất đi
            trạng thái giá nằm trên đường trung bình ngắn hạn.

            **4. Lý do cảnh báo**

            Mỗi cảnh báo cần được đọc cùng ngày xuất hiện và các chỉ tiêu
            liên quan như:

            - Mức thay đổi VN-Index.
            - Net Breadth.
            - Breadth Index.
            - Tỷ lệ cổ phiếu trên MA20.
            - Chênh lệch giữa chỉ số và độ rộng thị trường.

            **Cách sử dụng:**

            1. Xem loại cảnh báo.
            2. Kiểm tra ngày xuất hiện.
            3. Đọc lý do cảnh báo.
            4. Đối chiếu với các chỉ tiêu độ rộng và xu hướng trong cùng ngày.
            5. Quan sát các phiên tiếp theo để đánh giá trạng thái có kéo dài
               hay chỉ xuất hiện trong một phiên.

            Cảnh báo là dấu hiệu cần chú ý, không phải kết luận chắc chắn
            rằng thị trường sẽ tăng hoặc giảm trong tương lai.
            """
        )

    with st.expander("TAB 6 - DỮ LIỆU"):

        st.markdown(
            """
            **Mục đích:** Theo dõi tình trạng dữ liệu được lưu trữ trong
            cơ sở dữ liệu của phần mềm.

            Tab này dành cho người dùng muốn kiểm tra dữ liệu và người
            quản trị hệ thống.

            **Các nội dung cần quan sát:**

            - Tên bảng dữ liệu: cho biết hệ thống đang lưu trữ nhóm dữ liệu nào.
            - Số lượng bản ghi: số dòng dữ liệu hiện có trong bảng.
            - Ngày dữ liệu mới nhất: thời điểm gần nhất có dữ liệu được ghi nhận.
            - Trạng thái dữ liệu: giúp kiểm tra bảng dữ liệu có được cập nhật
              hay không.

            **Một số nhóm dữ liệu chính:**

            - Dữ liệu giá cổ phiếu: giá mở cửa, cao nhất, thấp nhất,
              đóng cửa và khối lượng giao dịch.
            - Dữ liệu chỉ số: thông tin lịch sử VN-Index và các chỉ số khác.
            - Dữ liệu độ rộng: số cổ phiếu tăng, giảm và các chỉ tiêu
              độ rộng thị trường.
            - Dữ liệu ngành: kết quả phân tích theo từng nhóm ngành.
            - Dữ liệu xu hướng: trạng thái xu hướng của từng cổ phiếu.
            - Dữ liệu tín hiệu: lịch sử các cảnh báo và tín hiệu tổng hợp.

            **Cách sử dụng:**

            Người dùng thông thường chỉ cần kiểm tra ngày dữ liệu mới nhất
            và trạng thái các bảng quan trọng.

            Nếu dữ liệu chưa được cập nhật, hãy thực hiện cập nhật dữ liệu
            trước khi sử dụng các kết quả phân tích.
            """
        )

    with st.expander("TAB 7 - HƯỚNG DẪN SỬ DỤNG"):

        st.markdown(
            """
            Đây là trang hướng dẫn cách sử dụng toàn bộ phần mềm.

            Người dùng mới nên đọc trang này trước khi bắt đầu phân tích.
            """
        )

    with st.expander("TAB 8 - ĐÁNH GIÁ THỊ TRƯỜNG"):

        st.markdown(
            """
            **Mục đích:** Tổng hợp nhiều nhóm chỉ tiêu để giúp người dùng
            có cái nhìn khái quát về trạng thái thị trường.

            Thay vì chỉ quan sát một chỉ tiêu riêng lẻ, tab này kết hợp
            các thông tin:

            - Độ rộng thị trường.
            - Xu hướng giá cổ phiếu.
            - Sức khỏe các ngành.
            - Tín hiệu cảnh báo.

            **Cách đọc kết quả:**

            Nếu nhiều nhóm chỉ tiêu cùng cho thấy trạng thái tiêu cực,
            thị trường có thể đang suy yếu trên diện rộng.

            Nếu VN-Index tăng, độ rộng tích cực, tỷ lệ cổ phiếu trên MA20
            cải thiện và nhiều ngành có trạng thái tốt, diễn biến tăng
            của thị trường có cơ sở lan tỏa rộng hơn.

            Nếu các nhóm chỉ tiêu đưa ra kết quả trái chiều, thị trường
            có thể đang ở trạng thái hỗn hợp. Người dùng nên xem xét
            từng chỉ tiêu thay vì chỉ dựa vào kết luận tổng hợp.

            **Lưu ý:**

            Đánh giá tổng hợp phản ánh dữ liệu và điều kiện phân loại
            tại thời điểm được phân tích. Đây không phải dự báo chắc chắn
            về diễn biến của các phiên tiếp theo.
            """
        )

    with st.expander("TAB 9 - KIỂM ĐỊNH LỊCH SỬ"):

        st.markdown(
            """
            **Mục đích:** Kiểm tra dữ liệu và quan sát kết quả phân tích
            của hệ thống trong các phiên giao dịch lịch sử.

            Tab này không phải công cụ kiểm định khả năng dự báo giá
            cổ phiếu. Phần mềm được xây dựng để phân tích trạng thái
            thị trường hiện tại, vì vậy nội dung kiểm định tập trung
            vào tính nhất quán và khả năng mô tả diễn biến lịch sử.

            **1. Tổng quan kiểm định**

            Cho biết số phiên dữ liệu được sử dụng, số phiên đủ điều kiện
            phân tích và mức độ bao phủ của các nhóm chỉ tiêu.

            **2. Kiểm tra chất lượng dữ liệu**

            Đánh giá tính nhất quán giữa số lượng cổ phiếu, số cổ phiếu
            tăng giảm và chỉ số độ rộng được tính toán.

            **3. Thống kê trạng thái thị trường**

            Cho biết trong lịch sử có bao nhiêu phiên xuất hiện phân kỳ
            tích cực, phân kỳ tiêu cực, đồng thuận tăng hoặc đồng thuận giảm.

            **4. So sánh HOSE và nhóm ngoài VIC, VHM, VRE**

            Giúp quan sát mức độ khác biệt giữa độ rộng toàn HOSE và
            nhóm cổ phiếu sau khi loại VIC, VHM, VRE.

            **5. Phân tích xu hướng và sức khỏe ngành**

            Cho biết dữ liệu xu hướng và dữ liệu ngành có mức độ bao phủ
            như thế nào trong giai đoạn phân tích.

            **6. Các phiên phân kỳ lịch sử**

            Đây là danh sách những phiên VN-Index và độ rộng thị trường
            diễn biến không đồng thuận.

            Người dùng có thể xem ngày xuất hiện, mức thay đổi VN-Index,
            Net Breadth và các chỉ tiêu liên quan để hiểu rõ hơn
            những tình huống thị trường trong quá khứ.

            **Ý nghĩa của kiểm định:**

            Kết quả giúp đánh giá hệ thống có tính nhất quán về mặt
            tính toán và có khả năng mô tả những trạng thái thị trường
            đã xuất hiện trong lịch sử hay không.

            Kết quả này không chứng minh hệ thống có thể dự báo chính xác
            giá cổ phiếu hoặc tạo ra lợi nhuận đầu tư.
            """
        )

    st.divider()

    
    # --------------------------------------------------------
    # 4. GIẢI THÍCH THUẬT NGỮ
    # --------------------------------------------------------

    st.header("4. Bảng thuật ngữ ")

    glossary = pd.DataFrame(
        [
            ["VN-Index", "Chỉ số phản ánh biến động giá của nhóm cổ phiếu trên HOSE."],
            ["HOSE", "Sở Giao dịch Chứng khoán TP. Hồ Chí Minh."],
            ["Độ rộng thị trường", "Mức độ phân bổ của số cổ phiếu tăng và giảm."],
            ["Net Breadth", "Số cổ phiếu tăng giá trừ số cổ phiếu giảm giá."],
            ["Advance Ratio", "Tỷ lệ cổ phiếu tăng giá trong tổng số cổ phiếu được đánh giá."],
            ["Breadth Index", "Chỉ tiêu phản ánh tương quan giữa cổ phiếu tăng và giảm."],
            ["MA20", "Giá trung bình của 20 phiên giao dịch gần nhất."],
            ["MA50", "Giá trung bình của 50 phiên giao dịch gần nhất."],
            ["Thanh khoản", "Giá trị giao dịch của cổ phiếu hoặc toàn thị trường."],
            ["Phân kỳ", "Tình trạng chỉ số và độ rộng thị trường diễn biến không đồng thuận."],
            ["Trend Strength", "Chỉ tiêu tổng hợp phản ánh tương quan giữa nhóm xu hướng tăng và giảm."],
            ["HOSE", "Phạm vi cổ phiếu thuộc sàn HOSE được đưa vào phân tích."],
            ["EX_VINGROUP", "Phạm vi HOSE sau khi loại VIC, VHM và VRE."],
            ["Heatmap", "Bản đồ nhiệt dùng màu sắc để thể hiện mức độ mạnh yếu của các ngành."],
            ["Kiểm định lịch sử", "Quá trình kiểm tra tính nhất quán và quan sát kết quả phân tích trong quá khứ."],
        ],
        columns=["Thuật ngữ", "Giải thích"],
    )

    st.dataframe(
        glossary,
        use_container_width=True,
        hide_index=True,
    )

    st.divider()


    st.caption(
        "MARKET BREADTH RADAR VIETNAM | "
        "Công cụ hỗ trợ quan sát và phân tích độ rộng thị trường."
    )
# ============================================================
# CHÂN TRANG
# ============================================================

st.markdown("---")

st.caption(
    "MARKET BREADTH RADAR VN | "
    "Công cụ hỗ trợ phân tích và quan sát thị trường, "
    "không phải khuyến nghị đầu tư."
)
