
import sqlite3
import pandas as pd

from pathlib import Path


# ============================================================
# 1. CẤU HÌNH ĐƯỜNG DẪN
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent

DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "market_data.db"

INDEX_FILES = {
    "VNINDEX": DATA_DIR / "vnindex_history.csv",
    "HNXINDEX": DATA_DIR / "hnxindex_history.csv",
    "UPCOMINDEX": DATA_DIR / "upcomindex_history.csv",
}


# ============================================================
# 2. CẤU HÌNH BẢNG DỮ LIỆU CHỈ SỐ
# ============================================================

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

NUMERIC_COLUMNS = [
    col for col in DB_COLUMNS
    if col not in ["symbol", "trading_date"]
]


# Tên cột trả về từ SSI API và tên cột trong SQLite
INDEX_COLUMN_MAPPING = {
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


# ============================================================
# 3. KẾT NỐI SQLITE
# ============================================================

def get_connection():
    """Kết nối SQLite."""

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(DB_PATH)

    return conn


# ============================================================
# 4. TẠO BẢNG CHỈ SỐ
# ============================================================

def create_index_table(conn):
    """Tạo bảng lưu dữ liệu VNINDEX, HNXINDEX, UPCOMINDEX."""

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
        CREATE INDEX IF NOT EXISTS idx_index_date
        ON index_ohlcv(trading_date)
    """)

    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_index_symbol
        ON index_ohlcv(symbol)
    """)

    conn.commit()


# ============================================================
# 5. KHỞI TẠO CÁC BẢNG CƠ SỞ DỮ LIỆU
# ============================================================

def initialize_database():
    """Tạo các bảng dữ liệu nếu chưa tồn tại."""

    conn = get_connection()
    cursor = conn.cursor()

    # Bảng danh sách chứng khoán
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS securities (
            symbol TEXT PRIMARY KEY,
            symbol_name TEXT,
            board TEXT,
            icb_code TEXT,
            icb_name TEXT,
            stock_type TEXT,
            listed_share REAL,
            first_trading_date TEXT,
            last_trading_date TEXT
        )
    """)

    # Bảng dữ liệu giá cổ phiếu
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS historical_ohlcv (
            symbol TEXT NOT NULL,
            trading_date TEXT NOT NULL,
            open REAL,
            high REAL,
            low REAL,
            close REAL,
            volume INTEGER,
            value REAL,

            PRIMARY KEY (symbol, trading_date)
        )
    """)

    # Chỉ mục giúp truy vấn dữ liệu nhanh hơn
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_ohlcv_date
        ON historical_ohlcv(trading_date)
    """)

    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_ohlcv_symbol
        ON historical_ohlcv(symbol)
    """)

    # Tạo bảng dữ liệu chỉ số
    create_index_table(conn)

    conn.commit()
    conn.close()

    print("Đã khởi tạo cơ sở dữ liệu!")
    print("Đường dẫn:", DB_PATH)


# ============================================================
# 6. LƯU DANH SÁCH CHỨNG KHOÁN
# ============================================================

def save_securities():
    """Đọc danh sách chứng khoán từ CSV và lưu vào SQLite."""

    csv_path = DATA_DIR / "securities_list.csv"

    if not csv_path.exists():
        print("Không tìm thấy file securities_list.csv")
        return

    df = pd.read_csv(csv_path, dtype=str)

    df = df.rename(columns={
        "symbolNameVi": "symbol_name",
        "icbCode": "icb_code",
        "icbName": "icb_name",
        "stockType": "stock_type",
        "listedShare": "listed_share",
        "firstTradingDate": "first_trading_date",
        "lastTradingDate": "last_trading_date"
    })

    columns = [
        "symbol",
        "symbol_name",
        "board",
        "icb_code",
        "icb_name",
        "stock_type",
        "listed_share",
        "first_trading_date",
        "last_trading_date"
    ]

    df = df[columns]

    df = df.astype(object).where(pd.notna(df), None)

    conn = get_connection()
    cursor = conn.cursor()

    query = """
        INSERT OR REPLACE INTO securities (
            symbol,
            symbol_name,
            board,
            icb_code,
            icb_name,
            stock_type,
            listed_share,
            first_trading_date,
            last_trading_date
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """

    records = []

    for row in df.itertuples(index=False, name=None):

        row = list(row)

        if row[6] is not None:
            try:
                row[6] = float(row[6])
            except (ValueError, TypeError):
                row[6] = None

        records.append(tuple(row))

    cursor.executemany(query, records)

    conn.commit()

    cursor.execute("SELECT COUNT(*) FROM securities")
    total = cursor.fetchone()[0]

    conn.close()

    print("Đã lưu danh sách chứng khoán!")
    print("Số bản ghi trong file:", len(df))
    print("Số mã trong SQLite:", total)


# ============================================================
# 7. ĐỌC VÀ CHUẨN HÓA FILE CSV CHỈ SỐ
# ============================================================

def load_index_csv(file_path):
    """Đọc CSV chỉ số và chuẩn hóa tên cột."""

    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(
            f"Không tìm thấy file: {file_path}"
        )

    df = pd.read_csv(file_path)

    # Chuẩn hóa tên cột từ SSI
    df = df.rename(columns=INDEX_COLUMN_MAPPING)

    if "trading_date" not in df.columns:
        raise ValueError(
            f"File {file_path.name} không có cột tradingDate."
        )

    # Chuẩn hóa ngày giao dịch
    df["trading_date"] = pd.to_datetime(
        df["trading_date"],
        errors="coerce"
    ).dt.strftime("%Y-%m-%d")

    df = df.dropna(subset=["trading_date"])

    # Bổ sung các cột còn thiếu
    for col in DB_COLUMNS:
        if col not in df.columns:
            df[col] = None

    # Chuyển các cột số về dạng numeric
    for col in NUMERIC_COLUMNS:
        df[col] = pd.to_numeric(
            df[col],
            errors="coerce"
        )

    df = df[DB_COLUMNS]

    # Loại bỏ dòng trùng hoàn toàn
    df = df.drop_duplicates(
        subset=["symbol", "trading_date"],
        keep="last"
    )

    return df


# ============================================================
# 8. NHẬP DỮ LIỆU CHỈ SỐ VÀO SQLITE
# ============================================================

def import_index(conn, symbol, file_path):
    """Nhập dữ liệu CSV của một chỉ số vào bảng index_ohlcv."""

    df = load_index_csv(file_path)

    # Gán mã chỉ số theo tên file được truyền vào
    df["symbol"] = symbol

    # Chuyển NaN thành None để SQLite lưu được
    df = df.astype(object).where(pd.notna(df), None)

    placeholders = ", ".join(["?"] * len(DB_COLUMNS))
    column_names = ", ".join(DB_COLUMNS)

    query = f"""
        INSERT OR REPLACE INTO index_ohlcv (
            {column_names}
        )
        VALUES ({placeholders})
    """

    records = list(
        df[DB_COLUMNS].itertuples(index=False, name=None)
    )

    conn.executemany(query, records)
    conn.commit()

    print(
        f"{symbol}: đã nhập/cập nhật {len(records):,} dòng dữ liệu."
    )

    return len(records)


# ============================================================
# 9. CHẠY TRỰC TIẾP FILE
# ============================================================

if __name__ == "__main__":

    initialize_database()

    save_securities()

    conn = get_connection()

    try:
        for symbol, file_path in INDEX_FILES.items():

            if file_path.exists():
                import_index(conn, symbol, file_path)
            else:
                print(
                    f"Bỏ qua {symbol}: chưa có file {file_path.name}"
                )

    finally:
        conn.close()
