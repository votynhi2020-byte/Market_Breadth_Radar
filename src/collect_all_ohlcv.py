
import time
import sqlite3
import pandas as pd

from src.ssi_client import SSIClient
from src.database import DB_PATH


FROM_DATE = "2021/10/01"
TO_DATE = "2026/11/20"

INPUT_FILE = "data/stock_candidates.csv"
LOG_FILE = "data/collection_log.csv"


def save_ohlcv(df):
    if df is None or df.empty:
        return 0

    df = df.copy()

    df["tradingDate"] = pd.to_datetime(
        df["tradingDate"], errors="coerce"
    ).dt.strftime("%Y-%m-%d")

    numeric_columns = [
        "open", "high", "low", "close", "volume", "value"
    ]

    for col in numeric_columns:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.dropna(
        subset=["symbol", "tradingDate", "close"]
    )

    if df.empty:
        return 0

    records = list(df[[
        "symbol", "tradingDate", "open", "high",
        "low", "close", "volume", "value"
    ]].itertuples(index=False, name=None))

    with sqlite3.connect(DB_PATH) as conn:
        conn.executemany("""
            INSERT OR REPLACE INTO historical_ohlcv (
                symbol, trading_date, open, high,
                low, close, volume, value
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, records)

    return len(records)


def get_saved_count(symbol):
    with sqlite3.connect(DB_PATH) as conn:
        result = conn.execute("""
            SELECT COUNT(*)
            FROM historical_ohlcv
            WHERE symbol = ?
        """, (symbol,)).fetchone()

    return result[0]


def main():

    securities = pd.read_csv(
        INPUT_FILE,
        dtype={"symbol": str}
    )

    securities = securities.dropna(subset=["symbol"])
    securities["symbol"] = securities["symbol"].str.strip()

    # Chỉ lấy mỗi mã một lần
    securities = securities.drop_duplicates("symbol")

    client = SSIClient()

    print("Đang xác thực SSI V3...")

    if not client.get_access_token():
        print("Xác thực thất bại.")
        return

    total = len(securities)

    print(f"\nTỔNG SỐ MÃ CẦN XỬ LÝ: {total}")

    results = []

    for index, row in enumerate(
        securities.itertuples(index=False), start=1
    ):

        symbol = row.symbol
        board = row.board

        print(
            f"\n[{index}/{total}] "
            f"{board} - {symbol}"
        )

        # Nếu đã có dữ liệu thì không tải lại
        saved_before = get_saved_count(symbol)

        if saved_before > 0:
            print(
                f"Bỏ qua: đã có {saved_before} bản ghi trong SQLite."
            )

            results.append({
                "symbol": symbol,
                "board": board,
                "status": "Đã có dữ liệu",
                "rows": saved_before
            })

            continue

        try:
            df = client.get_ohlc(
                symbol=symbol,
                from_date=FROM_DATE,
                to_date=TO_DATE,
                timeframe="1d",
                page_size=100
            )

            if df is None or df.empty:
                status = "Không có dữ liệu hoặc lỗi API"
                saved = 0

            else:
                saved = save_ohlcv(df)
                status = "Thành công" if saved > 0 else "Dữ liệu không hợp lệ"

            print(f"Kết quả: {status} | {saved} bản ghi")

            results.append({
                "symbol": symbol,
                "board": board,
                "status": status,
                "rows": saved
            })

        except Exception as e:
            print(f"LỖI: {e}")

            results.append({
                "symbol": symbol,
                "board": board,
                "status": f"Lỗi: {str(e)[:200]}",
                "rows": 0
            })

        # Cập nhật nhật ký sau từng mã
        pd.DataFrame(results).to_csv(
            LOG_FILE,
            index=False,
            encoding="utf-8-sig"
        )

        time.sleep(0.5)

    print("\n" + "=" * 55)
    print("HOÀN TẤT ĐỢT THU THẬP")
    print("=" * 55)

    result_df = pd.DataFrame(results)

    if not result_df.empty:
        print(result_df["status"].value_counts())
        print("\nTổng bản ghi:", result_df["rows"].sum())

    print("\nNhật ký:", LOG_FILE)


if __name__ == "__main__":
    main()
