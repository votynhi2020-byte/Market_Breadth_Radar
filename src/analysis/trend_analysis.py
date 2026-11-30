
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd


# ============================================================
# 1. CẤU HÌNH
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DB_PATH = PROJECT_ROOT / "data" / "market_data.db"

VINGROUP_SYMBOLS = ["VIC", "VHM", "VRE"]

MA_SHORT = 20
MA_LONG = 50
SLOPE_PERIOD = 5

SIDEWAYS_THRESHOLD = 0.02

OUTPUT_STOCK_TABLE = "trend_analysis_daily"
OUTPUT_MARKET_TABLE = "trend_market_daily"
OUTPUT_LATEST_TABLE = "trend_ranking_latest"


# ============================================================
# 2. ĐỌC DỮ LIỆU
# ============================================================

def load_data():

    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"Không tìm thấy database: {DB_PATH}"
        )

    conn = sqlite3.connect(DB_PATH)

    try:
        print("Đang truy vấn dữ liệu HOSE...", flush=True)

        query = """
            SELECT
                h.symbol,
                h.trading_date,
                h.close,
                h.volume,
                h.value,
                s.board,
                s.icb_code,
                s.icb_name
            FROM historical_ohlcv h
            INNER JOIN securities s
                ON h.symbol = s.symbol
            WHERE s.board = 'HOSE'
        """

        df = pd.read_sql_query(query, conn)

    finally:
        conn.close()

    print(
        f"Đã đọc xong {len(df):,} dòng dữ liệu.",
        flush=True
    )

    if df.empty:
        raise ValueError(
            "Không có dữ liệu OHLCV của cổ phiếu HOSE."
        )

    df["symbol"] = (
        df["symbol"].astype(str).str.strip().str.upper()
    )

    df["board"] = (
        df["board"].astype(str).str.strip().str.upper()
    )

    df["trading_date"] = pd.to_datetime(
        df["trading_date"],
        errors="coerce"
    )

    df["close"] = pd.to_numeric(
        df["close"],
        errors="coerce"
    )

    df = df.dropna(
        subset=["symbol", "trading_date", "close"]
    )

    df = df[df["close"] > 0].copy()
    df = df[df["board"] == "HOSE"].copy()

    df = df.sort_values(
        ["symbol", "trading_date"]
    )

    df = df.drop_duplicates(
        subset=["symbol", "trading_date"],
        keep="last"
    )

    if df.empty:
        raise ValueError(
            "Không còn dữ liệu cổ phiếu HOSE hợp lệ."
        )

    print("\n========== KIỂM TRA DỮ LIỆU HOSE ==========")
    print("Số dòng OHLCV:", f"{len(df):,}")
    print("Số mã cổ phiếu:", df["symbol"].nunique())
    print("Các sàn:", sorted(df["board"].unique()))

    return df



# ============================================================
# 3. TÍNH CÁC CHỈ BÁO XU HƯỚNG
# ============================================================

def calculate_indicators(df):

    grouped = df.groupby("symbol", sort=False)

    df["ma20"] = grouped["close"].transform(
        lambda x: x.rolling(
            window=MA_SHORT,
            min_periods=MA_SHORT
        ).mean()
    )

    df["ma50"] = grouped["close"].transform(
        lambda x: x.rolling(
            window=MA_LONG,
            min_periods=MA_LONG
        ).mean()
    )

    df["ma20_previous_5"] = grouped["ma20"].shift(
        SLOPE_PERIOD
    )

    df["ma20_slope_5d_pct"] = (
        (df["ma20"] / df["ma20_previous_5"]) - 1
    ) * 100

    df["close_vs_ma20_pct"] = (
        (df["close"] / df["ma20"]) - 1
    ) * 100

    df["close_vs_ma50_pct"] = (
        (df["close"] / df["ma50"]) - 1
    ) * 100

    df["ma20_vs_ma50_pct"] = (
        (df["ma20"] / df["ma50"]) - 1
    ) * 100

    return df


# ============================================================
# 4. PHÂN LOẠI XU HƯỚNG
# ============================================================

def classify_trend(df):

    valid = (
        df["ma20"].notna()
        & df["ma50"].notna()
        & df["ma20_slope_5d_pct"].notna()
    )

    uptrend = (
        valid
        & (df["close"] > df["ma20"])
        & (df["ma20"] > df["ma50"])
        & (df["ma20_slope_5d_pct"] > 0)
    )

    downtrend = (
        valid
        & (df["close"] < df["ma20"])
        & (df["ma20"] < df["ma50"])
        & (df["ma20_slope_5d_pct"] < 0)
    )

    sideways = (
        valid
        & (
            df["close_vs_ma50_pct"].abs()
            <= SIDEWAYS_THRESHOLD * 100
        )
        & (
            df["ma20_vs_ma50_pct"].abs()
            <= SIDEWAYS_THRESHOLD * 100
        )
    )

    df["trend_status"] = "CHƯA ĐỦ DỮ LIỆU"

    df.loc[valid, "trend_status"] = "CHUYỂN TIẾP"
    df.loc[sideways, "trend_status"] = "ĐI NGANG"
    df.loc[downtrend, "trend_status"] = "XU HƯỚNG GIẢM"
    df.loc[uptrend, "trend_status"] = "XU HƯỚNG TĂNG"

    grouped = df.groupby("symbol", sort=False)

    df["previous_close"] = grouped["close"].shift(1)
    df["previous_date"] = grouped["trading_date"].shift(1)

    df["days_since_previous"] = (
        df["trading_date"] - df["previous_date"]
    ).dt.days

    valid_previous = (
        df["previous_close"].notna()
        & (df["previous_close"] > 0)
        & (df["days_since_previous"] <= 7)
    )

    df["daily_return_pct"] = np.where(
        valid_previous,
        (df["close"] / df["previous_close"] - 1) * 100,
        np.nan
    )

    return df


# ============================================================
# 5. TẠO CÁC NHÓM THỊ TRƯỜNG
# ============================================================

def create_market_scopes(df):

    hose_df = df[
        df["board"].astype(str).str.upper().str.strip() == "HOSE"
    ].copy()

    if hose_df.empty:
        raise ValueError(
            "Không có dữ liệu HOSE để tổng hợp xu hướng."
        )

    frames = []

    hose_scope = hose_df.copy()
    hose_scope["market_scope"] = "HOSE"
    frames.append(hose_scope)

    ex_df = hose_df[
        ~hose_df["symbol"].isin(VINGROUP_SYMBOLS)
    ].copy()

    ex_df["market_scope"] = "EX_VINGROUP"
    frames.append(ex_df)

    result = pd.concat(
        frames,
        ignore_index=True
    )

    print("\n========== PHẠM VI TỔNG HỢP ==========")
    print(
        result.groupby("market_scope")["symbol"]
        .nunique()
        .to_string()
    )

    return result


# ============================================================
# 6. TỔNG HỢP XU HƯỚNG THỊ TRƯỜNG
# ============================================================

def summarize_trend(df):

    summary = (
        df.groupby(
            ["trading_date", "market_scope", "trend_status"],
            dropna=False
        )
        .size()
        .unstack(fill_value=0)
        .reset_index()
    )

    status_columns = [
        "XU HƯỚNG TĂNG",
        "XU HƯỚNG GIẢM",
        "ĐI NGANG",
        "CHUYỂN TIẾP",
        "CHƯA ĐỦ DỮ LIỆU"
    ]

    for col in status_columns:
        if col not in summary.columns:
            summary[col] = 0

    summary["eligible_stocks"] = (
        summary["XU HƯỚNG TĂNG"]
        + summary["XU HƯỚNG GIẢM"]
        + summary["ĐI NGANG"]
        + summary["CHUYỂN TIẾP"]
    )

    summary["total_stocks"] = (
        summary["eligible_stocks"]
        + summary["CHƯA ĐỦ DỮ LIỆU"]
    )

    for col in status_columns[:4]:

        summary[col + "_pct"] = np.where(
            summary["eligible_stocks"] > 0,
            summary[col] / summary["eligible_stocks"] * 100,
            np.nan
        )

    summary["net_trend"] = (
        summary["XU HƯỚNG TĂNG"]
        - summary["XU HƯỚNG GIẢM"]
    )

    summary["trend_strength_pct"] = (
        summary["XU HƯỚNG TĂNG_pct"]
        - summary["XU HƯỚNG GIẢM_pct"]
    )

    return summary


# ============================================================
# 7. LƯU KẾT QUẢ VÀO SQLITE
# ============================================================

def save_to_database(stock_df, market_summary, latest):

    conn = sqlite3.connect(DB_PATH)

    try:
        with conn:

            stock_df.to_sql(
                OUTPUT_STOCK_TABLE,
                conn,
                if_exists="replace",
                index=False
            )

            market_summary.to_sql(
                OUTPUT_MARKET_TABLE,
                conn,
                if_exists="replace",
                index=False
            )

            latest.to_sql(
                OUTPUT_LATEST_TABLE,
                conn,
                if_exists="replace",
                index=False
            )

            conn.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_trend_stock_date
                ON trend_analysis_daily(trading_date)
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_trend_stock_symbol_date
                ON trend_analysis_daily(symbol, trading_date)
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_trend_market_date
                ON trend_market_daily(trading_date)
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_trend_market_scope_date
                ON trend_market_daily(market_scope, trading_date)
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_trend_latest_scope
                ON trend_ranking_latest(market_scope)
            """)

        print("\n========== LƯU SQLITE ==========")
        print(
            f"{OUTPUT_STOCK_TABLE}: {len(stock_df):,} dòng"
        )
        print(
            f"{OUTPUT_MARKET_TABLE}: {len(market_summary):,} dòng"
        )
        print(
            f"{OUTPUT_LATEST_TABLE}: {len(latest):,} dòng"
        )

    finally:
        conn.close()


# ============================================================
# 8. CHẠY CHƯƠNG TRÌNH
# ============================================================

def main():

    print("=" * 60)
    print("MARKET BREADTH RADAR VN - TREND ANALYSIS")
    print("=" * 60)

    print("\n1. Đang đọc dữ liệu...")

    df = load_data()

    print(f"Số dòng OHLCV: {len(df):,}")
    print(f"Số mã cổ phiếu: {df['symbol'].nunique():,}")

    print("\n2. Đang tính MA20, MA50 và độ dốc MA20...")

    df = calculate_indicators(df)

    print("\n3. Đang phân loại xu hướng...")

    df = classify_trend(df)

    print("\n4. Đang tổng hợp theo nhóm thị trường...")

    scope_df = create_market_scopes(df)

    market_summary = summarize_trend(scope_df)

    print("\n5. Đang tạo bảng xu hướng mới nhất...")

    latest_date = market_summary["trading_date"].max()

    latest = market_summary[
        market_summary["trading_date"] == latest_date
    ].copy()

    print("\n6. Đang lưu kết quả vào SQLite...")

    save_to_database(
        stock_df=df,
        market_summary=market_summary,
        latest=latest
    )

    print("\n" + "=" * 60)
    print("KẾT QUẢ XU HƯỚNG MỚI NHẤT")
    print("=" * 60)

    print(f"Ngày dữ liệu: {latest_date}")

    display_columns = [
        "market_scope",
        "eligible_stocks",
        "XU HƯỚNG TĂNG",
        "XU HƯỚNG GIẢM",
        "ĐI NGANG",
        "CHUYỂN TIẾP",
        "trend_strength_pct"
    ]

    print(
        latest[display_columns].to_string(index=False)
    )

    print("\nPhân loại xu hướng cổ phiếu HOSE:")

    latest_stocks = df[
        df["trading_date"] == latest_date
    ].copy()

    print(
        latest_stocks["trend_status"]
        .value_counts()
        .to_string()
    )

    print("\nHOÀN THÀNH TREND ANALYSIS!")


if __name__ == "__main__":
    main()
