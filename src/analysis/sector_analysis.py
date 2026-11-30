
from pathlib import Path
import sqlite3

import pandas as pd
import numpy as np


# ============================================================
# 1. CẤU HÌNH
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = BASE_DIR / "data"

DB_PATH = DATA_DIR / "market_data.db"

HISTORY_TABLE = "sector_analysis_history"
LATEST_TABLE = "sector_ranking_latest"

MIN_STOCKS_FOR_RANKING = 5


# ============================================================
# 2. ĐỌC DỮ LIỆU ĐỘ RỘNG NGÀNH TỪ SQLITE
# ============================================================

def load_breadth_data():

    with sqlite3.connect(DB_PATH) as conn:

        df = pd.read_sql_query(
            """
            SELECT
                trading_date,
                board,
                icb_code,
                icb_name,
                eligible_stocks,
                advances,
                declines,
                unchanged,
                net_breadth,
                advance_ratio_pct,
                breadth_index
            FROM sector_breadth_daily
            WHERE UPPER(TRIM(board)) = 'HOSE'
            """,
            conn
        )

    if df.empty:
        raise ValueError(
            "Không có dữ liệu độ rộng ngành HOSE trong SQLite. "
            "Hãy chạy market_breadth.py trước."
        )

    required_columns = [
        "trading_date",
        "board",
        "icb_code",
        "icb_name",
        "eligible_stocks",
        "advances",
        "declines",
        "unchanged",
        "net_breadth",
        "advance_ratio_pct",
        "breadth_index"
    ]

    missing = [
        col for col in required_columns
        if col not in df.columns
    ]

    if missing:
        raise ValueError(
            f"Thiếu cột trong sector_breadth_daily: {missing}"
        )

    df["trading_date"] = pd.to_datetime(
        df["trading_date"],
        errors="coerce"
    ).dt.normalize()

    df["board"] = (
        df["board"]
        .astype(str)
        .str.upper()
        .str.strip()
    )

    df["icb_code"] = (
        df["icb_code"]
        .astype(str)
        .str.strip()
        .str.replace(r"\.0$", "", regex=True)
    )

    df["icb_name"] = (
        df["icb_name"]
        .astype(str)
        .str.strip()
    )

    numeric_columns = [
        "eligible_stocks",
        "advances",
        "declines",
        "unchanged",
        "net_breadth",
        "advance_ratio_pct",
        "breadth_index"
    ]

    for col in numeric_columns:
        df[col] = pd.to_numeric(
            df[col],
            errors="coerce"
        )

    df = df.dropna(
        subset=["trading_date", "board", "icb_code"]
    )

    df = df[
        df["board"] == "HOSE"
    ].copy()

    if df.empty:
        raise ValueError(
            "Không có dữ liệu độ rộng ngành HOSE."
        )

    if df.duplicated(
        subset=["trading_date", "board", "icb_code"]
    ).any():
        raise ValueError(
            "Dữ liệu độ rộng có khóa ngày - sàn - ngành bị trùng."
        )

    print("\n========== DỮ LIỆU ĐỘ RỘNG NGÀNH HOSE ==========")
    print("Số dòng:", len(df))
    print("Số ngành:", df["icb_code"].nunique())
    print("Số sàn:", df["board"].nunique())

    return df


# ============================================================
# 3. ĐỌC GIÁ CỔ PHIẾU VÀ THÔNG TIN NGÀNH TỪ SQLITE
# ============================================================


def load_stock_data():

    with sqlite3.connect(DB_PATH) as conn:

        query = """
            SELECT
                h.symbol,
                h.trading_date,
                h.close,
                h.value,
                s.board,
                s.icb_code,
                s.icb_name
            FROM historical_ohlcv h
            INNER JOIN securities s
                ON h.symbol = s.symbol
            WHERE
                h.close IS NOT NULL
                AND h.close > 0
                AND s.icb_code IS NOT NULL
                AND s.board = 'HOSE'
        """

        df = pd.read_sql_query(query, conn)

    if df.empty:
        raise ValueError(
            "Không tìm thấy dữ liệu giá cổ phiếu HOSE có ngành ICB."
        )

    df["symbol"] = (
        df["symbol"]
        .astype(str)
        .str.strip()
        .str.upper()
    )

    df["trading_date"] = pd.to_datetime(
        df["trading_date"],
        errors="coerce"
    ).dt.normalize()

    df["close"] = pd.to_numeric(
        df["close"],
        errors="coerce"
    )

    df["value"] = pd.to_numeric(
        df["value"],
        errors="coerce"
    )

    df["board"] = (
        df["board"]
        .astype(str)
        .str.upper()
        .str.strip()
    )

    df["icb_code"] = (
        df["icb_code"]
        .astype(str)
        .str.strip()
        .str.replace(r"\.0$", "", regex=True)
    )

    df["icb_name"] = (
        df["icb_name"]
        .fillna("Chưa phân ngành")
        .astype(str)
        .str.strip()
    )

    df = df.dropna(
        subset=[
            "symbol",
            "trading_date",
            "close",
            "board",
            "icb_code"
        ]
    )

    df = df[
        (df["board"] == "HOSE")
        & (df["close"] > 0)
    ].copy()

    df = df.sort_values(
        ["symbol", "trading_date"]
    )

    df = df.drop_duplicates(
        subset=["symbol", "trading_date"],
        keep="last"
    )

    if df.empty:
        raise ValueError(
            "Không có dữ liệu giá hợp lệ của cổ phiếu HOSE."
        )

    print("\n========== DỮ LIỆU GIÁ CỔ PHIẾU HOSE ==========")
    print("Số dòng:", len(df))
    print("Số mã:", df["symbol"].nunique())
    print("Số sàn:", df["board"].nunique())

    return df


# ============================================================
# 4. TÍNH MA20 VÀ MA50 CHO TỪNG CỔ PHIẾU
# ============================================================

def calculate_stock_ma(df):

    df = df.copy()

    grouped = df.groupby("symbol", sort=False)["close"]

    df["ma20"] = grouped.transform(
        lambda x: x.rolling(
            window=20,
            min_periods=20
        ).mean()
    )

    df["ma50"] = grouped.transform(
        lambda x: x.rolling(
            window=50,
            min_periods=50
        ).mean()
    )

    df["above_ma20"] = (
        (df["close"] > df["ma20"])
        .where(df["ma20"].notna())
    )

    df["above_ma50"] = (
        (df["close"] > df["ma50"])
        .where(df["ma50"].notna())
    )

    print("\n========== TÍNH ĐƯỜNG TRUNG BÌNH ==========")
    print("Số dòng có MA20:", df["ma20"].notna().sum())
    print("Số dòng có MA50:", df["ma50"].notna().sum())

    return df


# ============================================================
# 5. TỔNG HỢP MA VÀ THANH KHOẢN THEO NGÀNH
# ============================================================

def aggregate_sector_indicators(df):

    keys = [
        "trading_date",
        "board",
        "icb_code"
    ]

    result = (
        df.groupby(keys, dropna=False)
        .agg(
            stocks_with_price=("symbol", "nunique"),

            ma20_eligible_stocks=("ma20", "count"),
            above_ma20_stocks=("above_ma20", "sum"),

            ma50_eligible_stocks=("ma50", "count"),
            above_ma50_stocks=("above_ma50", "sum"),

            turnover=("value", lambda x: x.sum(min_count=1))
        )
        .reset_index()
    )

    numeric_columns = [
        "ma20_eligible_stocks",
        "above_ma20_stocks",
        "ma50_eligible_stocks",
        "above_ma50_stocks",
        "stocks_with_price",
        "turnover"
    ]

    for col in numeric_columns:
        result[col] = pd.to_numeric(
            result[col],
            errors="coerce"
        )

    # Tỷ lệ cổ phiếu trên MA20
    ma20_denominator = (
        result["ma20_eligible_stocks"].replace(0, np.nan)
    )

    result["above_ma20_pct"] = (
        result["above_ma20_stocks"]
        .div(ma20_denominator)
        .mul(100)
    )

    # Tỷ lệ cổ phiếu trên MA50
    ma50_denominator = (
        result["ma50_eligible_stocks"].replace(0, np.nan)
    )

    result["above_ma50_pct"] = (
        result["above_ma50_stocks"]
        .div(ma50_denominator)
        .mul(100)
    )

    # Giá trị giao dịch bình quân trên mỗi mã
    stock_denominator = (
        result["stocks_with_price"].replace(0, np.nan)
    )

    result["turnover_per_stock"] = (
        result["turnover"]
        .div(stock_denominator)
    )

    print("\n========== TỔNG HỢP THEO NGÀNH ==========")
    print("Số dòng tổng hợp:", len(result))

    print(
        "Số dòng có MA20:",
        result["above_ma20_pct"].notna().sum()
    )

    print(
        "Số dòng có MA50:",
        result["above_ma50_pct"].notna().sum()
    )

    print(
        "Số dòng có thanh khoản:",
        result["turnover"].notna().sum()
    )

    return result


# ============================================================
# 6. KẾT HỢP ĐỘ RỘNG VỚI MA VÀ THANH KHOẢN
# ============================================================

def merge_sector_data(breadth, indicators):

    df = pd.merge(
        breadth,
        indicators,
        on=[
            "trading_date",
            "board",
            "icb_code"
        ],
        how="left",
        validate="one_to_one"
    )

    df = df.sort_values(
        ["board", "icb_code", "trading_date"]
    ).reset_index(drop=True)

    group_keys = ["board", "icb_code"]

    df["breadth_index_change"] = (
        df.groupby(group_keys)["breadth_index"].diff()
    )

    df["above_ma20_change"] = (
        df.groupby(group_keys)["above_ma20_pct"].diff()
    )

    df["above_ma50_change"] = (
        df.groupby(group_keys)["above_ma50_pct"].diff()
    )

    return df


# ============================================================
# 7. PHÂN LOẠI TRẠNG THÁI NGÀNH
# ============================================================

def classify_sector(df):

    df = df.copy()

    insufficient = (
        (df["eligible_stocks"].fillna(0) < MIN_STOCKS_FOR_RANKING)
        | (df["above_ma20_pct"].isna())
    )

    positive = (
        (df["net_breadth"] > 0)
        & (df["breadth_index"] > 0)
        & (df["above_ma20_pct"] >= 50)
    )

    negative = (
        (df["net_breadth"] < 0)
        & (df["breadth_index"] < 0)
        & (df["above_ma20_pct"] < 50)
    )

    df["sector_status"] = "TRUNG TÍNH"

    df.loc[
        positive,
        "sector_status"
    ] = "TÍCH CỰC"

    df.loc[
        negative,
        "sector_status"
    ] = "TIÊU CỰC"

    df.loc[
        insufficient,
        "sector_status"
    ] = "CHƯA ĐỦ DỮ LIỆU"

    return df


# ============================================================
# 8. XẾP HẠNG NGÀNH
# ============================================================

def rank_sectors(df):

    df = df.copy()

    valid = df[
        df["eligible_stocks"] >= MIN_STOCKS_FOR_RANKING
    ].copy()

    valid["breadth_rank"] = (
        valid.groupby("trading_date")["breadth_index"]
        .rank(method="min", ascending=False)
    )

    valid["ma20_rank"] = (
        valid.groupby("trading_date")["above_ma20_pct"]
        .rank(method="min", ascending=False)
    )

    valid["ma50_rank"] = (
        valid.groupby("trading_date")["above_ma50_pct"]
        .rank(method="min", ascending=False)
    )

    valid["turnover_rank"] = (
        valid.groupby("trading_date")["turnover"]
        .rank(method="min", ascending=False)
    )

    rank_columns = [
        "breadth_rank",
        "ma20_rank",
        "ma50_rank",
        "turnover_rank"
    ]

    df = df.merge(
        valid[
            [
                "trading_date",
                "board",
                "icb_code"
            ] + rank_columns
        ],
        on=[
            "trading_date",
            "board",
            "icb_code"
        ],
        how="left",
        validate="one_to_one"
    )

    return df


# ============================================================
# 9. TẠO BẢNG XẾP HẠNG PHIÊN MỚI NHẤT
# ============================================================

def create_latest_ranking(df):

    latest_date = df["trading_date"].max()

    latest = df[
        df["trading_date"] == latest_date
    ].copy()

    latest = latest.sort_values(
        ["breadth_rank", "ma20_rank"],
        na_position="last"
    )

    columns = [
        "trading_date",
        "board",
        "icb_code",
        "icb_name",
        "eligible_stocks",
        "advances",
        "declines",
        "unchanged",
        "net_breadth",
        "advance_ratio_pct",
        "breadth_index",
        "stocks_with_price",
        "ma20_eligible_stocks",
        "above_ma20_stocks",
        "above_ma20_pct",
        "ma50_eligible_stocks",
        "above_ma50_stocks",
        "above_ma50_pct",
        "turnover",
        "turnover_per_stock",
        "sector_status",
        "breadth_rank",
        "ma20_rank",
        "ma50_rank",
        "turnover_rank"
    ]

    return latest[columns]


# ============================================================
# 10. LƯU KẾT QUẢ VÀO SQLITE
# ============================================================

def save_results(history, latest):

    if history.empty:
        raise ValueError(
            "Không có dữ liệu lịch sử ngành để lưu."
        )

    if latest.empty:
        raise ValueError(
            "Không có dữ liệu xếp hạng ngành mới nhất."
        )

    with sqlite3.connect(DB_PATH) as conn:

        try:
            conn.execute("BEGIN IMMEDIATE")

            history.to_sql(
                HISTORY_TABLE,
                conn,
                if_exists="replace",
                index=False
            )

            latest.to_sql(
                LATEST_TABLE,
                conn,
                if_exists="replace",
                index=False
            )

            conn.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_sector_history_date
                ON sector_analysis_history(trading_date)
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_sector_history_code
                ON sector_analysis_history(icb_code)
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_sector_latest_rank
                ON sector_ranking_latest(breadth_rank)
            """)

            conn.commit()

        except Exception:
            conn.rollback()
            raise

    print("\n========== LƯU KẾT QUẢ SQLITE ==========")
    print(
        f"Đã lưu {len(history)} dòng vào bảng {HISTORY_TABLE}"
    )
    print(
        f"Đã lưu {len(latest)} dòng vào bảng {LATEST_TABLE}"
    )


# ============================================================
# 11. HIỂN THỊ TỔNG QUAN
# ============================================================

def show_summary(latest):

    latest_date = latest["trading_date"].max()

    print("\n========== TỔNG QUAN SỨC MẠNH NGÀNH ==========")
    print("Ngày phân tích:", latest_date.date())

    print(
        "Số ngành tích cực:",
        (latest["sector_status"] == "TÍCH CỰC").sum()
    )

    print(
        "Số ngành tiêu cực:",
        (latest["sector_status"] == "TIÊU CỰC").sum()
    )

    print(
        "Số ngành trung tính:",
        (latest["sector_status"] == "TRUNG TÍNH").sum()
    )

    print(
        "Số ngành chưa đủ dữ liệu:",
        (latest["sector_status"] == "CHƯA ĐỦ DỮ LIỆU").sum()
    )

    ranked = latest[
        latest["breadth_rank"].notna()
    ]

    print("\nTOP 10 NGÀNH CÓ ĐỘ RỘNG TỐT NHẤT:")

    print(
        ranked.sort_values("breadth_rank")[
            [
                "board",
                "icb_name",
                "eligible_stocks",
                "net_breadth",
                "breadth_index",
                "above_ma20_pct",
                "above_ma50_pct",
                "turnover",
                "sector_status"
            ]
        ].head(10).to_string(index=False)
    )

    print("\nTOP 10 NGÀNH CÓ ĐỘ RỘNG YẾU NHẤT:")

    print(
        ranked.sort_values(
            "breadth_index",
            ascending=True
        )[
            [
                "board",
                "icb_name",
                "eligible_stocks",
                "net_breadth",
                "breadth_index",
                "above_ma20_pct",
                "above_ma50_pct",
                "turnover",
                "sector_status"
            ]
        ].head(10).to_string(index=False)
    )


# ============================================================
# 12. CHƯƠNG TRÌNH CHÍNH
# ============================================================

def main():

    print("=" * 60)
    print("SECTOR ANALYSIS - PHÂN TÍCH SỨC MẠNH NGÀNH HOSE")
    print("=" * 60)

    # Đọc độ rộng ngành từ SQLite
    breadth = load_breadth_data()

    # Đọc giá cổ phiếu HOSE từ SQLite
    stocks = load_stock_data()

    # Tính MA20 và MA50
    stocks = calculate_stock_ma(stocks)

    # Tổng hợp chỉ báo theo ngành
    indicators = aggregate_sector_indicators(stocks)

    # Kết hợp độ rộng, MA và thanh khoản
    df = merge_sector_data(
        breadth,
        indicators
    )

    # Phân loại trạng thái ngành
    df = classify_sector(df)

    # Xếp hạng ngành
    df = rank_sectors(df)

    # Tạo bảng phiên mới nhất
    latest = create_latest_ranking(df)

    # Lưu kết quả vào SQLite
    save_results(
        df,
        latest
    )

    # Hiển thị tổng quan
    show_summary(latest)

    print("\nHOÀN TẤT PHÂN TÍCH NGÀNH HOSE.")


if __name__ == "__main__":
    main()
