
import time
import pandas as pd

from src.ssi_client import SSIClient
from src.database import DB_PATH
import sqlite3


# Khoảng thời gian thu thập
FROM_DATE = "2021/10/01"
TO_DATE = "2026/11/20"

# Kiểm thử dữ liệu trên cả 3 sàn
TEST_SYMBOLS = {
    "HOSE": ["ACB", "FPT", "HPG", "SSI", "VNM"],
    "HNX": ["PVS", "SHS", "CEO"],
    "UPCOM": ["BSR", "QNS", "VGI"]
}


def save_ohlcv(df):
    """Lưu dữ liệu OHLC vào SQLite."""

    if df is None or df.empty:
        return 0

    df = df.copy()

    df["tradingDate"] = pd.to_datetime(
        df["tradingDate"]
    ).dt.strftime("%Y-%m-%d")

    numeric_columns = [
        "open", "high", "low", "close", "volume", "value"
    ]

    for col in numeric_columns:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.dropna(
        subset=["symbol", "tradingDate", "close"]
    )

    records = []

    for row in df.itertuples(index=False):
        records.append((
            row.symbol,
            row.tradingDate,
            row.open,
            row.high,
            row.low,
            row.close,
            row.volume,
            row.value
        ))

    if not records:
        return 0

    with sqlite3.connect(DB_PATH) as conn:
        conn.executemany("""
            INSERT OR REPLACE INTO historical_ohlcv (
                symbol, trading_date, open, high,
                low, close, volume, value
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, records)

    return len(records)


def main():

    client = SSIClient()

    print("Đang xác thực SSI V3...")

    if not client.get_access_token():
        print("Không thể xác thực SSI.")
        return

    print("\nXÁC NHẬN KẾT NỐI API SSI V3 THÀNH CÔNG")

    results = []

    for board, symbols in TEST_SYMBOLS.items():

        print("\n" + "=" * 50)
        print(f"KIỂM TRA SÀN: {board}")
        print("=" * 50)

        for symbol in symbols:

            print(f"\nĐang lấy dữ liệu: {symbol}")

            try:
                df = client.get_ohlc(
                    symbol=symbol,
                    from_date=FROM_DATE,
                    to_date=TO_DATE,
                    timeframe="1d",
                    page_size=100
                )

                if df is None or df.empty:
                    print(f"{symbol}: Không có dữ liệu.")

                    results.append({
                        "board": board,
                        "symbol": symbol,
                        "rows": 0,
                        "saved": 0,
                        "status": "Không có dữ liệu"
                    })

                    continue

                saved = save_ohlcv(df)

                print(f"Số phiên nhận được: {len(df)}")
                print(f"Số bản ghi đã lưu: {saved}")
                print(
                    "Ngày đầu:",
                    pd.to_datetime(df["tradingDate"]).min()
                )
                print(
                    "Ngày cuối:",
                    pd.to_datetime(df["tradingDate"]).max()
                )

                results.append({
                    "board": board,
                    "symbol": symbol,
                    "rows": len(df),
                    "saved": saved,
                    "status": "Thành công"
                })

            except Exception as e:
                print(f"Lỗi với {symbol}: {e}")

                results.append({
                    "board": board,
                    "symbol": symbol,
                    "rows": 0,
                    "saved": 0,
                    "status": f"Lỗi: {e}"
                })

            time.sleep(0.5)

    result_df = pd.DataFrame(results)

    print("\n" + "=" * 60)
    print("TỔNG KẾT KIỂM THỬ API SSI")
    print("=" * 60)

    print(result_df.to_string(index=False))

    result_df.to_csv(
        "data/test_ohlcv_by_board.csv",
        index=False,
        encoding="utf-8-sig"
    )

    print("\nĐã lưu kết quả vào data/test_ohlcv_by_board.csv")


if __name__ == "__main__":
    main()
