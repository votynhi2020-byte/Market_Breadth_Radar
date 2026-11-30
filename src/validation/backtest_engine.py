import sqlite3
from pathlib import Path

import pandas as pd

from src.validation.backtest_metrics import (
    build_daily_validation,
    build_summary,
    build_cases
)


# ============================================================
# 1. CẤU HÌNH
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DB_PATH = PROJECT_ROOT / "data" / "market_data.db"


# ============================================================
# 2. ĐỌC DỮ LIỆU SQLITE
# ============================================================

def load_breadth(conn):
    print("[1/4] Đọc dữ liệu độ rộng thị trường...")

    query = """
        SELECT *
        FROM market_breadth_daily
        WHERE market_scope IN ('HOSE', 'EX_VINGROUP')
        ORDER BY trading_date
    """

    df = pd.read_sql_query(query, conn)

    print(f"      Số dòng: {len(df):,}")

    return df


def load_index(conn):
    print("[2/4] Đọc dữ liệu VN-Index...")

    query = """
        SELECT
            symbol,
            trading_date,
            close,
            price_change_percentage
        FROM index_ohlcv
        WHERE symbol = 'VNINDEX'
        ORDER BY trading_date
    """

    df = pd.read_sql_query(query, conn)

    print(f"      Số dòng: {len(df):,}")

    return df


def load_trend(conn):
    print("[3/4] Đọc dữ liệu xu hướng thị trường...")

    query = """
        SELECT *
        FROM trend_market_daily
        WHERE market_scope = 'HOSE'
        ORDER BY trading_date
    """

    df = pd.read_sql_query(query, conn)

    print(f"      Số dòng: {len(df):,}")

    return df


def load_sector(conn):
    print("[4/4] Đọc dữ liệu sức khỏe ngành...")

    query = """
        SELECT
            trading_date,
            board,
            icb_code,
            icb_name,
            sector_status
        FROM sector_analysis_history
        WHERE board = 'HOSE'
        ORDER BY trading_date
    """

    df = pd.read_sql_query(query, conn)

    print(f"      Số dòng: {len(df):,}")

    return df


# ============================================================
# 3. LƯU KẾT QUẢ KIỂM ĐỊNH
# ============================================================

def save_results(
    conn,
    daily: pd.DataFrame,
    summary: pd.DataFrame,
    cases: pd.DataFrame
):

    print("\nĐang lưu kết quả vào SQLite...")

    daily.to_sql(
        "market_validation_daily",
        conn,
        if_exists="replace",
        index=False
    )

    summary.to_sql(
        "market_validation_summary",
        conn,
        if_exists="replace",
        index=False
    )

    cases.to_sql(
        "market_validation_cases",
        conn,
        if_exists="replace",
        index=False
    )

    # Tạo chỉ mục để truy vấn nhanh hơn
    conn.execute("""
        CREATE INDEX IF NOT EXISTS
        idx_validation_daily_date
        ON market_validation_daily(trading_date)
    """)

    conn.execute("""
        CREATE INDEX IF NOT EXISTS
        idx_validation_cases_date
        ON market_validation_cases(trading_date)
    """)

    conn.execute("""
        CREATE INDEX IF NOT EXISTS
        idx_validation_cases_type
        ON market_validation_cases(market_confirmation)
    """)

    conn.commit()

    print("Đã lưu thành công 3 bảng kiểm định.")


# ============================================================
# 4. IN KẾT QUẢ
# ============================================================

def print_results(daily, summary, cases):

    print("\n" + "=" * 75)
    print("KẾT QUẢ KIỂM ĐỊNH SỨC KHỎE THỊ TRƯỜNG")
    print("=" * 75)

    print(f"Số phiên kiểm định: {len(daily):,}")

    print(
        "Khoảng thời gian:",
        daily["trading_date"].min(),
        "đến",
        daily["trading_date"].max()
    )

    print("\nPHÂN LOẠI TRẠNG THÁI THỊ TRƯỜNG")

    print(
        daily["market_confirmation"]
        .value_counts(dropna=False)
        .to_string()
    )

    print("\nSỐ PHIÊN PHÂN KỲ:", len(cases))

    print("\nTỔNG HỢP CÁC CHỈ TIÊU")

    print(
        summary[
            [
                "metric_group",
                "metric_name",
                "metric_value",
                "unit"
            ]
        ].to_string(index=False)
    )

    print("\nCHẤT LƯỢNG DỮ LIỆU")

    print(
        "Số phiên đạt kiểm tra:",
        int(daily["data_quality_pass"].sum())
    )

    print(
        "Số phiên chưa đạt kiểm tra:",
        int((~daily["data_quality_pass"]).sum())
    )

    print("\n" + "=" * 75)


# ============================================================
# 5. CHƯƠNG TRÌNH CHÍNH
# ============================================================

def main():

    print("=" * 75)
    print("MARKET BREADTH RADAR VN - BACKTEST")
    print("KIỂM ĐỊNH KHẢ NĂNG PHẢN ÁNH SỨC KHỎE THỊ TRƯỜNG")
    print("=" * 75)

    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"Không tìm thấy cơ sở dữ liệu: {DB_PATH}"
        )

    conn = sqlite3.connect(DB_PATH)

    try:

        # Đọc dữ liệu
        breadth = load_breadth(conn)
        index_data = load_index(conn)
        trend = load_trend(conn)
        sector = load_sector(conn)

        # Tính toán kiểm định
        print("\nĐang xây dựng bảng kiểm định...")

        daily = build_daily_validation(
            breadth=breadth,
            index_data=index_data,
            trend=trend,
            sector=sector
        )

        # Tổng hợp kết quả
        print("Đang tổng hợp các chỉ tiêu...")

        summary = build_summary(daily)
        cases = build_cases(daily)

        # Lưu kết quả
        save_results(
            conn=conn,
            daily=daily,
            summary=summary,
            cases=cases
        )

        # Hiển thị kết quả
        print_results(
            daily=daily,
            summary=summary,
            cases=cases
        )

        print("\nBACKTEST HOÀN TẤT!")

    finally:
        conn.close()


if __name__ == "__main__":
    main()