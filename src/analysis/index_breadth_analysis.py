
from pathlib import Path
import sqlite3

import pandas as pd


# ============================================================
# 1. CẤU HÌNH
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = BASE_DIR / "data"

DB_PATH = DATA_DIR / "market_data.db"

ANALYSIS_TABLE = "index_breadth_analysis"
ALERT_TABLE = "divergence_alerts"


# ============================================================
# 2. HÀM TÌM TÊN CỘT
# ============================================================

def find_column(df, candidates, description):

    for column in candidates:
        if column in df.columns:
            return column

    raise ValueError(
        f"Không tìm thấy cột {description}.\n"
        f"Các cột hiện có: {list(df.columns)}"
    )


# ============================================================
# 3. ĐỌC DỮ LIỆU VNINDEX TỪ SQLITE
# ============================================================

def load_index_data():

    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"Không tìm thấy database: {DB_PATH}"
        )

    with sqlite3.connect(DB_PATH) as conn:

        df = pd.read_sql_query(
            """
            SELECT *
            FROM index_ohlcv
            WHERE UPPER(TRIM(symbol)) IN ('VNINDEX', 'VN-INDEX')
            """,
            conn
        )

    if df.empty:
        raise ValueError(
            "Bảng index_ohlcv không có dữ liệu VNINDEX."
        )

    symbol_col = find_column(
        df,
        ["symbol", "index", "index_symbol"],
        "mã chỉ số"
    )

    date_col = find_column(
        df,
        ["trading_date", "tradingDate", "date"],
        "ngày giao dịch"
    )

    close_col = find_column(
        df,
        [
            "close",
            "closePrice",
            "close_price",
            "indexValue",
            "index_value"
        ],
        "giá đóng cửa"
    )

    df = df.rename(
        columns={
            symbol_col: "index_symbol",
            date_col: "trading_date",
            close_col: "index_close"
        }
    )

    df["index_symbol"] = (
        df["index_symbol"]
        .astype(str)
        .str.upper()
        .str.strip()
    )

    df["index_symbol"] = df["index_symbol"].replace({
        "VN-INDEX": "VNINDEX"
    })

    df["trading_date"] = pd.to_datetime(
        df["trading_date"],
        errors="coerce"
    ).dt.normalize()

    df["index_close"] = pd.to_numeric(
        df["index_close"],
        errors="coerce"
    )

    df = df.dropna(
        subset=[
            "index_symbol",
            "trading_date",
            "index_close"
        ]
    )

    df = df[
        (df["index_symbol"] == "VNINDEX")
        & (df["index_close"] > 0)
    ].copy()

    df = df.sort_values("trading_date")

    df = df.drop_duplicates(
        subset=["index_symbol", "trading_date"],
        keep="last"
    )

    # Lợi suất VNINDEX theo %
    df["index_return_pct"] = (
        df["index_close"].pct_change() * 100
    )

    print("\n========== DỮ LIỆU VNINDEX ==========")
    print("Chỉ số sử dụng: VNINDEX")
    print("Số dòng:", len(df))

    if not df.empty:
        print(
            "Ngày đầu:",
            df["trading_date"].min().strftime("%d/%m/%Y")
        )

        print(
            "Ngày cuối:",
            df["trading_date"].max().strftime("%d/%m/%Y")
        )

    return df


# ============================================================
# 4. ĐỌC ĐỘ RỘNG THỊ TRƯỜNG TỪ SQLITE
# ============================================================

def load_breadth_data():

    with sqlite3.connect(DB_PATH) as conn:

        df = pd.read_sql_query(
            """
            SELECT
                trading_date,
                market_scope AS scope,
                net_breadth,
                above_ma20_pct,
                breadth_index,
                eligible_stocks
            FROM market_breadth_daily
            WHERE market_scope IN ('HOSE', 'EX_VINGROUP')
            """,
            conn
        )

    if df.empty:
        raise ValueError(
            "Bảng market_breadth_daily không có dữ liệu."
        )

    df["trading_date"] = pd.to_datetime(
        df["trading_date"],
        errors="coerce"
    ).dt.normalize()

    df["scope"] = (
        df["scope"]
        .astype(str)
        .str.upper()
        .str.strip()
    )

    numeric_columns = [
        "net_breadth",
        "above_ma20_pct",
        "breadth_index",
        "eligible_stocks"
    ]

    for column in numeric_columns:
        df[column] = pd.to_numeric(
            df[column],
            errors="coerce"
        )

    df = df.dropna(
        subset=["trading_date", "scope"]
    )

    df = df[
        df["scope"].isin(["HOSE", "EX_VINGROUP"])
    ].copy()

    df = df.drop_duplicates(
        subset=["trading_date", "scope"],
        keep="last"
    )

    print("\n========== ĐỘ RỘNG THỊ TRƯỜNG HOSE ==========")
    print("Phạm vi sử dụng: HOSE, EX_VINGROUP")
    print("Số dòng:", len(df))

    print(
        "Các phạm vi:",
        sorted(df["scope"].unique())
    )

    return df


# ============================================================
# 5. GHÉP VNINDEX VỚI ĐỘ RỘNG HOSE
# ============================================================

def merge_index_breadth(index_df, breadth_df):

    scopes = ["HOSE", "EX_VINGROUP"]

    results = []

    for scope in scopes:

        breadth_part = breadth_df[
            breadth_df["scope"] == scope
        ].copy()

        if breadth_part.empty:
            print(
                f"CẢNH BÁO: Không có dữ liệu scope {scope}"
            )
            continue

        merged = pd.merge(
            index_df,
            breadth_part,
            on="trading_date",
            how="inner"
        )

        if merged.empty:
            print(
                f"CẢNH BÁO: Không ghép được VNINDEX với {scope}"
            )
            continue

        merged["breadth_scope"] = scope

        results.append(merged)

    if not results:
        raise ValueError(
            "Không ghép được VNINDEX với dữ liệu độ rộng HOSE."
        )

    result = pd.concat(
        results,
        ignore_index=True
    )

    result = result.sort_values(
        ["breadth_scope", "trading_date"]
    ).reset_index(drop=True)

    print("\n========== KẾT QUẢ GHÉP ==========")
    print("Tổng số dòng:", len(result))
    print(
        result.groupby("breadth_scope").size()
    )

    return result


# ============================================================
# 6. PHÁT HIỆN PHÂN KỲ VÀ TÍN HIỆU SUY YẾU
# ============================================================

def detect_divergence(df):

    df = df.copy()

    df = df.sort_values(
        ["index_symbol", "breadth_scope", "trading_date"]
    ).reset_index(drop=True)

    # Chênh lệch lợi suất VNINDEX và Breadth Index
    df["index_breadth_gap"] = (
        df["index_return_pct"] - df["breadth_index"]
    )

    # Thay đổi tỷ lệ cổ phiếu trên MA20 so với phiên trước
    df["above_ma20_change"] = (
        df.groupby(
            ["index_symbol", "breadth_scope"]
        )["above_ma20_pct"]
        .diff()
    )

    # Tín hiệu 1: VNINDEX tăng nhưng Net Breadth âm
    df["negative_breadth_divergence"] = (
        (df["index_return_pct"] > 0)
        & (df["net_breadth"] < 0)
    )

    # Tín hiệu 2: VNINDEX tăng nhưng tỷ lệ trên MA20 giảm
    df["ma20_weakening_signal"] = (
        (df["index_return_pct"] > 0)
        & (df["above_ma20_change"] < 0)
    )

    # Nội dung cảnh báo
    df["alert_reason"] = ""

    df.loc[
        df["negative_breadth_divergence"],
        "alert_reason"
    ] += "VNINDEX tăng nhưng Net Breadth âm; "

    df.loc[
        df["ma20_weakening_signal"],
        "alert_reason"
    ] += "VNINDEX tăng nhưng tỷ lệ cổ phiếu trên MA20 giảm; "

    # Loại cảnh báo
    df["alert_type"] = ""

    df.loc[
        df["negative_breadth_divergence"],
        "alert_type"
    ] += "Phân kỳ độ rộng; "

    df.loc[
        df["ma20_weakening_signal"],
        "alert_type"
    ] += "Suy yếu MA20; "

    df["has_alert"] = (
        df["negative_breadth_divergence"]
        | df["ma20_weakening_signal"]
    )

    return df


# ============================================================
# 7. LƯU KẾT QUẢ VÀO SQLITE
# ============================================================

def save_results(df):

    if df.empty:
        raise ValueError(
            "Không có dữ liệu phân tích để lưu."
        )

    alerts = df[
        df["has_alert"]
    ].copy()

    with sqlite3.connect(DB_PATH) as conn:

        try:
            conn.execute("BEGIN IMMEDIATE")

            # Ghi lại toàn bộ lịch sử phân tích
            df.to_sql(
                ANALYSIS_TABLE,
                conn,
                if_exists="replace",
                index=False
            )

            # Ghi lại toàn bộ lịch sử cảnh báo
            alerts.to_sql(
                ALERT_TABLE,
                conn,
                if_exists="replace",
                index=False
            )

            # Tạo chỉ mục để truy vấn nhanh
            conn.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_index_breadth_date
                ON index_breadth_analysis(trading_date)
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_index_breadth_scope
                ON index_breadth_analysis(breadth_scope)
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_divergence_alert_date
                ON divergence_alerts(trading_date)
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_divergence_alert_scope
                ON divergence_alerts(breadth_scope)
            """)

            conn.commit()

        except Exception:
            conn.rollback()
            raise

    print("\n========== KẾT QUẢ LƯU SQLITE ==========")
    print(
        f"Đã lưu {len(df)} dòng vào bảng {ANALYSIS_TABLE}"
    )
    print(
        f"Đã lưu {len(alerts)} dòng vào bảng {ALERT_TABLE}"
    )


# ============================================================
# 8. THỐNG KÊ KẾT QUẢ
# ============================================================

def show_summary(df):

    alerts = df[
        df["has_alert"]
    ].copy()

    print("\n========== KẾT QUẢ CẢNH BÁO HOSE ==========")

    print(
        "Tổng số phiên phân tích:",
        len(df)
    )

    print(
        "Số phiên có cảnh báo:",
        len(alerts)
    )

    print(
        "Phân kỳ Net Breadth âm:",
        int(df["negative_breadth_divergence"].sum())
    )

    print(
        "Tín hiệu MA20 suy yếu:",
        int(df["ma20_weakening_signal"].sum())
    )

    print("\nSố cảnh báo theo phạm vi:")

    if not alerts.empty:
        print(
            alerts.groupby("breadth_scope").size()
        )

        print("\n5 cảnh báo gần nhất:")

        print(
            alerts[
                [
                    "trading_date",
                    "breadth_scope",
                    "index_return_pct",
                    "net_breadth",
                    "above_ma20_pct",
                    "alert_type",
                    "alert_reason"
                ]
            ]
            .sort_values("trading_date")
            .tail(5)
            .to_string(index=False)
        )


# ============================================================
# 9. CHẠY CHƯƠNG TRÌNH
# ============================================================

def main():

    print("=" * 60)
    print("HOSE INDEX - BREADTH ANALYSIS")
    print("=" * 60)

    # Đọc dữ liệu VNINDEX
    index_df = load_index_data()

    # Đọc độ rộng trực tiếp từ SQLite
    breadth_df = load_breadth_data()

    # Ghép hai nguồn dữ liệu
    merged_df = merge_index_breadth(
        index_df,
        breadth_df
    )

    # Phát hiện cảnh báo
    analysis_df = detect_divergence(
        merged_df
    )

    # Lưu vào SQLite
    save_results(analysis_df)

    # Thống kê
    show_summary(analysis_df)

    print("\nHOÀN TẤT PHÂN TÍCH VNINDEX VÀ ĐỘ RỘNG HOSE.")


if __name__ == "__main__":
    main()
