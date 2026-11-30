
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd


# ==================================================
# 1. ĐƯỜNG DẪN VÀ CẤU HÌNH
# ==================================================

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = BASE_DIR / "data"

DB_PATH = DATA_DIR / "market_data.db"

EXCLUDE_SYMBOLS = ["VIC", "VHM", "VRE"]


# ==================================================
# 2. ĐỌC DỮ LIỆU TỪ SQLITE
# ==================================================

def load_data():

    with sqlite3.connect(DB_PATH) as conn:

        prices = pd.read_sql_query(
            """
            SELECT
                symbol,
                trading_date,
                close,
                volume,
                value
            FROM historical_ohlcv
            """,
            conn
        )

        securities = pd.read_sql_query(
            """
            SELECT
                symbol,
                board,
                icb_code,
                icb_name
            FROM securities
            """,
            conn
        )

    print("Tổng số dòng giá trong SQLite:", len(prices))
    print("Tổng số mã trong danh mục:", securities["symbol"].nunique())

    return prices, securities


# ==================================================
# 3. LÀM SẠCH VÀ CHỈ GIỮ CỔ PHIẾU HOSE
# ==================================================

def prepare_data(prices, securities):

    prices["symbol"] = (
        prices["symbol"]
        .astype(str)
        .str.strip()
        .str.upper()
    )

    securities["symbol"] = (
        securities["symbol"]
        .astype(str)
        .str.strip()
        .str.upper()
    )

    securities["board"] = (
        securities["board"]
        .astype(str)
        .str.strip()
        .str.upper()
    )

    # Chỉ giữ danh mục HOSE
    securities = securities[
        securities["board"] == "HOSE"
    ].copy()

    securities = securities.drop_duplicates(
        subset=["symbol"],
        keep="last"
    )

    print("\nSố mã HOSE trong danh mục:", securities["symbol"].nunique())

    # Làm sạch dữ liệu giá
    prices["trading_date"] = pd.to_datetime(
        prices["trading_date"],
        errors="coerce"
    )

    for col in ["close", "volume", "value"]:
        prices[col] = pd.to_numeric(
            prices[col],
            errors="coerce"
        )

    prices = prices.dropna(
        subset=["symbol", "trading_date", "close"]
    )

    prices = prices[prices["close"] > 0]

    prices = prices.drop_duplicates(
        subset=["symbol", "trading_date"],
        keep="last"
    )

    # Kết hợp dữ liệu giá với danh mục HOSE
    df = prices.merge(
        securities,
        on="symbol",
        how="inner"
    )

    df["icb_code"] = df["icb_code"].fillna("UNKNOWN")
    df["icb_name"] = df["icb_name"].fillna("Chưa phân ngành")

    df = df[
        df["board"] == "HOSE"
    ].copy()

    df = df.sort_values(
        ["symbol", "trading_date"]
    ).reset_index(drop=True)

    print("Số mã HOSE có dữ liệu giá:", df["symbol"].nunique())
    print("Số dòng giá HOSE sau khi kết hợp:", len(df))

    return df


# ==================================================
# 4. TÍNH LỢI SUẤT VÀ ĐƯỜNG TRUNG BÌNH
# ==================================================

def calculate_stock_indicators(df):

    df = df.copy()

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

    df["daily_return"] = np.where(
        valid_previous,
        df["close"] / df["previous_close"] - 1,
        np.nan
    )

    # MA20
    df["ma20"] = grouped["close"].transform(
        lambda x: x.rolling(
            window=20,
            min_periods=20
        ).mean()
    )

    # MA50
    df["ma50"] = grouped["close"].transform(
        lambda x: x.rolling(
            window=50,
            min_periods=50
        ).mean()
    )

    df["above_ma20"] = np.where(
        df["ma20"].notna(),
        (df["close"] > df["ma20"]).astype(float),
        np.nan
    )

    df["above_ma50"] = np.where(
        df["ma50"].notna(),
        (df["close"] > df["ma50"]).astype(float),
        np.nan
    )

    return df


# ==================================================
# 5. HÀM TÍNH CÁC CHỈ TIÊU ĐỘ RỘNG
# ==================================================

def summarize_breadth(group, trading_date, scope):

    valid = group.dropna(
        subset=["daily_return"]
    )

    advances = int(
        (valid["daily_return"] > 0).sum()
    )

    declines = int(
        (valid["daily_return"] < 0).sum()
    )

    unchanged = int(
        np.isclose(
            valid["daily_return"],
            0,
            atol=1e-10
        ).sum()
    )

    eligible = len(valid)

    net_breadth = advances - declines

    advancing_declining = advances + declines

    advance_ratio = (
        advances / advancing_declining * 100
        if advancing_declining > 0
        else np.nan
    )

    breadth_index = (
        net_breadth / eligible * 100
        if eligible > 0
        else np.nan
    )

    # MA20
    ma20_data = group.dropna(
        subset=["ma20"]
    )

    above_ma20 = int(
        (ma20_data["close"] > ma20_data["ma20"]).sum()
    )

    ma20_eligible = len(ma20_data)

    above_ma20_pct = (
        above_ma20 / ma20_eligible * 100
        if ma20_eligible > 0
        else np.nan
    )

    # MA50
    ma50_data = group.dropna(
        subset=["ma50"]
    )

    above_ma50 = int(
        (ma50_data["close"] > ma50_data["ma50"]).sum()
    )

    ma50_eligible = len(ma50_data)

    above_ma50_pct = (
        above_ma50 / ma50_eligible * 100
        if ma50_eligible > 0
        else np.nan
    )

    turnover = group["value"].sum(
        min_count=1
    )

    return {
        "trading_date": trading_date,
        "market_scope": scope,

        "observed_stocks": len(group),
        "eligible_stocks": eligible,

        "advances": advances,
        "declines": declines,
        "unchanged": unchanged,

        "net_breadth": net_breadth,
        "advance_ratio_pct": advance_ratio,
        "breadth_index": breadth_index,

        "above_ma20": above_ma20,
        "ma20_eligible": ma20_eligible,
        "above_ma20_pct": above_ma20_pct,

        "above_ma50": above_ma50,
        "ma50_eligible": ma50_eligible,
        "above_ma50_pct": above_ma50_pct,

        "turnover": turnover
    }


# ==================================================
# 6. TÍNH ĐỘ RỘNG HOSE
# ==================================================

def calculate_market_breadth(df):

    results = []

    for trading_date, daily in df.groupby("trading_date"):

        # Toàn bộ cổ phiếu HOSE
        results.append(
            summarize_breadth(
                daily,
                trading_date,
                "HOSE"
            )
        )

        # HOSE ngoài VIC, VHM, VRE
        ex_vingroup = daily[
            ~daily["symbol"].isin(EXCLUDE_SYMBOLS)
        ]

        results.append(
            summarize_breadth(
                ex_vingroup,
                trading_date,
                "EX_VINGROUP"
            )
        )

    result_df = pd.DataFrame(results)

    return result_df.sort_values(
        ["trading_date", "market_scope"]
    ).reset_index(drop=True)


# ==================================================
# 7. TÍNH ĐỘ RỘNG THEO NGÀNH HOSE
# ==================================================

def calculate_sector_breadth(df):

    hose_data = df[
        df["board"] == "HOSE"
    ].copy()

    results = []

    grouping = hose_data.groupby(
        [
            "trading_date",
            "icb_code",
            "icb_name"
        ],
        dropna=False
    )

    for (
        trading_date,
        icb_code,
        icb_name
    ), group in grouping:

        valid = group.dropna(
            subset=["daily_return"]
        )

        advances = int(
            (valid["daily_return"] > 0).sum()
        )

        declines = int(
            (valid["daily_return"] < 0).sum()
        )

        unchanged = int(
            np.isclose(
                valid["daily_return"],
                0,
                atol=1e-10
            ).sum()
        )

        eligible = len(valid)

        net_breadth = advances - declines

        advance_ratio = (
            advances / (advances + declines) * 100
            if advances + declines > 0
            else np.nan
        )

        breadth_index = (
            net_breadth / eligible * 100
            if eligible > 0
            else np.nan
        )

        results.append({
            "trading_date": trading_date,
            "board": "HOSE",
            "icb_code": icb_code,
            "icb_name": icb_name,

            "eligible_stocks": eligible,
            "advances": advances,
            "declines": declines,
            "unchanged": unchanged,

            "net_breadth": net_breadth,
            "advance_ratio_pct": advance_ratio,
            "breadth_index": breadth_index
        })

    return pd.DataFrame(results)


# ==================================================
# 8. TẠO BẢNG KẾT QUẢ TRONG SQLITE
# ==================================================

def create_result_tables(conn):

    conn.execute("""
        CREATE TABLE IF NOT EXISTS market_breadth_daily (
            trading_date TEXT NOT NULL,
            market_scope TEXT NOT NULL,

            observed_stocks INTEGER,
            eligible_stocks INTEGER,

            advances INTEGER,
            declines INTEGER,
            unchanged INTEGER,

            net_breadth INTEGER,
            advance_ratio_pct REAL,
            breadth_index REAL,

            above_ma20 INTEGER,
            ma20_eligible INTEGER,
            above_ma20_pct REAL,

            above_ma50 INTEGER,
            ma50_eligible INTEGER,
            above_ma50_pct REAL,

            turnover REAL,

            PRIMARY KEY (trading_date, market_scope)
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS sector_breadth_daily (
            trading_date TEXT NOT NULL,
            board TEXT NOT NULL,
            icb_code TEXT NOT NULL,
            icb_name TEXT NOT NULL,

            eligible_stocks INTEGER,
            advances INTEGER,
            declines INTEGER,
            unchanged INTEGER,

            net_breadth INTEGER,
            advance_ratio_pct REAL,
            breadth_index REAL,

            PRIMARY KEY (
                trading_date,
                board,
                icb_code,
                icb_name
            )
        )
    """)

    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_market_breadth_date
        ON market_breadth_daily(trading_date)
    """)

    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_sector_breadth_date
        ON sector_breadth_daily(trading_date)
    """)


# ==================================================
# 9. LƯU KẾT QUẢ VÀO SQLITE
# ==================================================

def dataframe_to_records(df):

    records = []

    for row in df.itertuples(index=False, name=None):

        converted = []

        for value in row:

            if pd.isna(value):
                converted.append(None)

            elif isinstance(value, pd.Timestamp):
                converted.append(value.strftime("%Y-%m-%d"))

            elif isinstance(value, np.generic):
                converted.append(value.item())

            else:
                converted.append(value)

        records.append(tuple(converted))

    return records


def save_results(market_breadth, sector_breadth):

    market_columns = list(market_breadth.columns)
    sector_columns = list(sector_breadth.columns)

    market_placeholders = ", ".join(
        ["?"] * len(market_columns)
    )

    sector_placeholders = ", ".join(
        ["?"] * len(sector_columns)
    )

    market_sql = f"""
        INSERT INTO market_breadth_daily (
            {", ".join(market_columns)}
        )
        VALUES ({market_placeholders})
    """

    sector_sql = f"""
        INSERT INTO sector_breadth_daily (
            {", ".join(sector_columns)}
        )
        VALUES ({sector_placeholders})
    """

    market_records = dataframe_to_records(market_breadth)
    sector_records = dataframe_to_records(sector_breadth)

    with sqlite3.connect(DB_PATH) as conn:

        create_result_tables(conn)

        try:
            conn.execute("BEGIN IMMEDIATE")

            # Thay thế kết quả phân tích cũ
            conn.execute("DELETE FROM market_breadth_daily")
            conn.execute("DELETE FROM sector_breadth_daily")

            conn.executemany(
                market_sql,
                market_records
            )

            conn.executemany(
                sector_sql,
                sector_records
            )

            conn.commit()

        except Exception:
            conn.rollback()
            raise

    print("\nĐã lưu kết quả vào SQLite:")
    print(" - market_breadth_daily:", len(market_records), "dòng")
    print(" - sector_breadth_daily:", len(sector_records), "dòng")


# ==================================================
# 10. CHẠY TOÀN BỘ QUY TRÌNH
# ==================================================

def main():

    print("=" * 55)
    print("MARKET BREADTH RADAR VN")
    print("PHÂN TÍCH ĐỘ RỘNG THỊ TRƯỜNG HOSE")
    print("=" * 55)

    # Đọc dữ liệu gốc
    prices, securities = load_data()

    # Làm sạch và lọc HOSE
    df = prepare_data(
        prices,
        securities
    )

    if df.empty:
        raise ValueError(
            "Không có dữ liệu giá HOSE để phân tích."
        )

    # Tính chỉ báo từng mã
    print("\nĐang tính lợi suất, MA20 và MA50...")

    df = calculate_stock_indicators(df)

    # Tính độ rộng thị trường
    print("Đang tính độ rộng HOSE và nhóm ngoài VIC, VHM, VRE...")

    market_breadth = calculate_market_breadth(df)

    # Tính độ rộng ngành
    print("Đang tính độ rộng các ngành HOSE...")

    sector_breadth = calculate_sector_breadth(df)

    # Lưu vào SQLite
    print("Đang lưu kết quả vào SQLite...")

    save_results(
        market_breadth,
        sector_breadth
    )

    print("\n" + "=" * 55)
    print("HOÀN TẤT TÍNH TOÁN")
    print("=" * 55)

    print("\nSố dòng độ rộng thị trường:", len(market_breadth))
    print("Số dòng độ rộng ngành:", len(sector_breadth))

    print("\nPhạm vi độ rộng thị trường:")
    print(
        market_breadth["market_scope"]
        .value_counts()
        .to_string()
    )

    print("\nCác sàn trong dữ liệu ngành:")
    print(
        sector_breadth["board"]
        .value_counts()
        .to_string()
    )

    print("\n5 dòng đầu tiên của độ rộng thị trường:")
    print(
        market_breadth.head().to_string(index=False)
    )

    print("\n5 dòng đầu tiên của độ rộng ngành:")
    print(
        sector_breadth.head().to_string(index=False)
    )

    print("\nKết quả đã được lưu trực tiếp trong market_data.db.")


if __name__ == "__main__":
    main()
