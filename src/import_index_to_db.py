from pathlib import Path
import sqlite3

import pandas as pd


# ==========================================
# 1. KHAI BÁO ĐƯỜNG DẪN
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"

DB_PATH = DATA_DIR / "market_data.db"

INDEX_FILES = {
    "VNINDEX": DATA_DIR / "vnindex_history.csv",
    "HNXINDEX": DATA_DIR / "hnxindex_history.csv",
    "UPCOMINDEX": DATA_DIR / "upcomindex_history.csv",
}


# ==========================================
# 2. CÁC CỘT DỮ LIỆU
# ==========================================

NUMERIC_COLUMNS = [
    "priceChange",
    "priceChangePercentage",
    "open",
    "high",
    "low",
    "close",
    "average",
    "totalMatch",
    "totalMatchValue",
    "totalBuy",
    "totalTradeBuy",
    "totalSell",
    "totalTradeSell",
    "totalForeignBuy",
    "totalForeignBuyValue",
    "totalForeignSell",
    "totalForeignSellValue",
    "remainForeignRoom",
    "totalForeignRoom",
    "totalDeal",
    "totalDealValue",
    "openInterest",
    "settlementPrice",
]

DB_COLUMNS = [
    "symbol",
    "trading_date",
    "price_change",
    "price_change_percentage",
    "open",
    "high",
    "low",
    "close",
    "average",
    "total_match",
    "total_match_value",
    "total_buy",
    "total_trade_buy",
    "total_sell",
    "total_trade_sell",
    "total_foreign_buy",
    "total_foreign_buy_value",
    "total_foreign_sell",
    "total_foreign_sell_value",
    "remain_foreign_room",
    "total_foreign_room",
    "total_deal",
    "total_deal_value",
    "open_interest",
    "settlement_price",
]


# ==========================================
# 3. TẠO BẢNG INDEX_OHLCV
# ==========================================

def create_index_table(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS index_ohlcv (
            symbol TEXT NOT NULL,
            trading_date TEXT NOT NULL,

            price_change REAL,
            price_change_percentage REAL,

            open REAL,
            high REAL,
            low REAL,
            close REAL,
            average REAL,

            total_match REAL,
            total_match_value REAL,
            total_buy REAL,
            total_trade_buy REAL,
            total_sell REAL,
            total_trade_sell REAL,

            total_foreign_buy REAL,
            total_foreign_buy_value REAL,
            total_foreign_sell REAL,
            total_foreign_sell_value REAL,

            remain_foreign_room REAL,
            total_foreign_room REAL,

            total_deal REAL,
            total_deal_value REAL,

            open_interest REAL,
            settlement_price REAL,

            PRIMARY KEY (symbol, trading_date)
        )
    """)

    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_index_trading_date
        ON index_ohlcv(trading_date)
    """)

    conn.commit()


# ==========================================
# 4. ĐỌC VÀ KIỂM TRA FILE CSV
# ==========================================

def load_index_csv(symbol, file_path):
    if not file_path.exists():
        raise FileNotFoundError(
            f"Không tìm thấy file: {file_path}"
        )

    df = pd.read_csv(file_path)

    required_columns = [
        "tradingDate",
        "open",
        "high",
        "low",
        "close",
    ]

    missing_columns = [
        col for col in required_columns
        if col not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            f"{symbol} thiếu các cột bắt buộc: {missing_columns}"
        )

    # Gán mã chỉ số theo tên file
    df["symbol"] = symbol

    # Chuẩn hóa ngày
    df["tradingDate"] = pd.to_datetime(
        df["tradingDate"],
        errors="coerce"
    ).dt.strftime("%Y-%m-%d")

    if df["tradingDate"].isna().any():
        raise ValueError(
            f"{symbol} có ngày giao dịch không hợp lệ."
        )

    # Chuyển các cột số về dạng số
    for col in NUMERIC_COLUMNS:
        if col not in df.columns:
            df[col] = None
        else:
            df[col] = pd.to_numeric(
                df[col],
                errors="coerce"
            )

    # Kiểm tra dữ liệu trùng theo mã và ngày
    duplicated = df[
        df.duplicated(
            subset=["symbol", "tradingDate"],
            keep=False
        )
    ]

    if not duplicated.empty:
        value_columns = [
            col for col in df.columns
            if col not in ["symbol", "tradingDate"]
        ]

        for _, group in duplicated.groupby(
            ["symbol", "tradingDate"]
        ):
            if group[value_columns].nunique(
                dropna=False
            ).gt(1).any():
                raise ValueError(
                    f"{symbol} có ngày trùng nhưng dữ liệu khác nhau. "
                    "Cần kiểm tra trước khi nhập."
                )

        print(
            f"{symbol}: phát hiện {len(duplicated)} dòng trùng "
            "giống nhau, sẽ giữ lại một dòng."
        )

        df = df.drop_duplicates(
            subset=["symbol", "tradingDate"],
            keep="first"
        )

    # Sắp xếp theo ngày
    df = df.sort_values("tradingDate")

    return df


# ==========================================
# 5. NHẬP DỮ LIỆU VÀO SQLITE
# ==========================================

def import_index(conn, symbol, file_path):
    print("\n" + "=" * 50)
    print(f"ĐANG NHẬP {symbol}")
    print("=" * 50)

    df = load_index_csv(symbol, file_path)

    # Đổi tên cột theo cấu trúc SQLite
    rename_columns = {
        "tradingDate": "trading_date",
        "priceChange": "price_change",
        "priceChangePercentage": "price_change_percentage",
        "totalMatch": "total_match",
        "totalMatchValue": "total_match_value",
        "totalBuy": "total_buy",
        "totalTradeBuy": "total_trade_buy",
        "totalSell": "total_sell",
        "totalTradeSell": "total_trade_sell",
        "totalForeignBuy": "total_foreign_buy",
        "totalForeignBuyValue": "total_foreign_buy_value",
        "totalForeignSell": "total_foreign_sell",
        "totalForeignSellValue": "total_foreign_sell_value",
        "remainForeignRoom": "remain_foreign_room",
        "totalForeignRoom": "total_foreign_room",
        "totalDeal": "total_deal",
        "totalDealValue": "total_deal_value",
        "openInterest": "open_interest",
        "settlementPrice": "settlement_price",
    }

    df = df.rename(columns=rename_columns)

    # Bảo đảm đầy đủ các cột trong bảng
    for col in DB_COLUMNS:
        if col not in df.columns:
            df[col] = None

    df = df[DB_COLUMNS]

    # Chuyển dữ liệu sang dạng SQLite có thể nhận
    records = []

    for row in df.itertuples(index=False, name=None):
        clean_row = []

        for value in row:
            if pd.isna(value):
                clean_row.append(None)
            elif hasattr(value, "item"):
                clean_row.append(value.item())
            else:
                clean_row.append(value)

        records.append(tuple(clean_row))

    placeholders = ", ".join(["?"] * len(DB_COLUMNS))
    columns_sql = ", ".join(DB_COLUMNS)

    sql = f"""
        INSERT OR REPLACE INTO index_ohlcv
        ({columns_sql})
        VALUES ({placeholders})
    """

    conn.executemany(sql, records)
    conn.commit()

    print(f"Số phiên trong file: {len(df):,}")
    print(f"Số dòng đã nhập: {len(records):,}")
    print(f"Ngày đầu: {df['trading_date'].min()}")
    print(f"Ngày cuối: {df['trading_date'].max()}")


# ==========================================
# 6. CHẠY CHƯƠNG TRÌNH
# ==========================================

def main():
    print("BẮT ĐẦU NHẬP DỮ LIỆU CHỈ SỐ VÀO SQLITE")

    with sqlite3.connect(DB_PATH) as conn:
        create_index_table(conn)

        for symbol, file_path in INDEX_FILES.items():
            import_index(
                conn,
                symbol,
                file_path
            )

    print("\nĐÃ NHẬP XONG CẢ 3 CHỈ SỐ!")


if __name__ == "__main__":
    main()