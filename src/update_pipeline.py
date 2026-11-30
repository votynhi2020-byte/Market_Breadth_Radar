
from pathlib import Path
from datetime import datetime, timedelta
import sqlite3
import sys
import time
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import local
import os

import pandas as pd

from src.ssi_client import SSIClient
from src.database import (
    DB_PATH,
    DB_COLUMNS,
    NUMERIC_COLUMNS,
    INDEX_COLUMN_MAPPING,
    create_index_table,
)


# ============================================================
# 1. CẤU HÌNH
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"

COLLECTION_LOG_FILE = DATA_DIR / "collection_log.csv"

INITIAL_DATE = "2021/10/01"

INDEXES = [
    "VNINDEX"
]

ANALYSIS_MODULES = [
    "src.analysis.market_breadth",
    "src.analysis.index_breadth_analysis",
    "src.analysis.sector_analysis",
    "src.analysis.signal_engine",
    "src.analysis.trend_analysis",
    "src.analysis.market_confirmation",
]


# ============================================================
# 2. LẤY NGÀY CUỐI CÙNG ĐÃ LƯU
# ============================================================

def get_latest_date(table, symbol):
    """
    Lấy ngày giao dịch mới nhất của một mã trong SQLite.
    """

    allowed_tables = {
        "historical_ohlcv",
        "index_ohlcv",
    }

    if table not in allowed_tables:
        raise ValueError("Tên bảng không hợp lệ.")

    with sqlite3.connect(DB_PATH) as conn:
        result = conn.execute(
            f"""
            SELECT MAX(trading_date)
            FROM {table}
            WHERE symbol = ?
            """,
            (symbol,)
        ).fetchone()

    return result[0]


def get_download_start_date(table, symbol):
    """
    Xác định ngày bắt đầu tải dữ liệu còn thiếu.
    """

    latest_date = get_latest_date(table, symbol)

    if latest_date is None:
        return datetime.strptime(
            INITIAL_DATE,
            "%Y/%m/%d"
        ).date()

    latest_date = datetime.strptime(
        latest_date[:10],
        "%Y-%m-%d"
    ).date()

    return latest_date + timedelta(days=1)


def get_latest_dates(table):
    """
    Lấy ngày giao dịch cuối cùng của tất cả mã
    chỉ bằng một lần truy vấn SQLite.
    """

    allowed_tables = {
        "historical_ohlcv",
        "index_ohlcv",
    }

    if table not in allowed_tables:
        raise ValueError("Tên bảng không hợp lệ.")

    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute(
            f"""
            SELECT symbol, MAX(trading_date)
            FROM {table}
            GROUP BY symbol
            """
        ).fetchall()

    return {
        symbol: latest_date
        for symbol, latest_date in rows
    }


def format_api_date(date_value):
    return date_value.strftime("%Y/%m/%d")


# ============================================================
# 3. LƯU DỮ LIỆU CỔ PHIẾU VÀO SQLITE
# ============================================================

def save_stock_ohlcv(conn, df):
    """
    Chuẩn hóa và ghi dữ liệu OHLCV bằng kết nối SQLite có sẵn.
    Không mở kết nối mới cho từng mã cổ phiếu.
    """

    if df is None or df.empty:
        return 0

    df = df.copy()

    required_columns = [
        "symbol",
        "tradingDate",
        "open",
        "high",
        "low",
        "close",
        "volume",
        "value",
    ]

    missing = [
        col for col in required_columns
        if col not in df.columns
    ]

    if missing:
        raise ValueError(
            f"Dữ liệu OHLCV thiếu cột: {missing}"
        )

    df["tradingDate"] = pd.to_datetime(
        df["tradingDate"],
        errors="coerce"
    ).dt.strftime("%Y-%m-%d")

    numeric_columns = [
        "open",
        "high",
        "low",
        "close",
        "volume",
        "value",
    ]

    for col in numeric_columns:
        df[col] = pd.to_numeric(
            df[col],
            errors="coerce"
        )

    df = df.dropna(
        subset=["symbol", "tradingDate", "close"]
    )

    df = df.drop_duplicates(
        subset=["symbol", "tradingDate"],
        keep="last"
    )

    if df.empty:
        return 0

    records = list(
        df[required_columns].itertuples(
            index=False,
            name=None
        )
    )

    conn.executemany(
        """
        INSERT OR REPLACE INTO historical_ohlcv (
            symbol,
            trading_date,
            open,
            high,
            low,
            close,
            volume,
            value
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        records
    )

    return len(records)


# ============================================================
# 4. CẬP NHẬT DỮ LIỆU CỔ PHIẾU
# ============================================================

def update_stock_data(client, end_date, progress_callback=None):

    print("\n" + "=" * 65)
    print("BƯỚC 1: CẬP NHẬT DỮ LIỆU CỔ PHIẾU")
    print("=" * 65)

    # --------------------------------------------------------
    # 1. LẤY DANH SÁCH CỔ PHIẾU HOSE TỪ SQLITE
    # --------------------------------------------------------

    with sqlite3.connect(DB_PATH) as conn:
        securities = pd.read_sql_query(
            """
            SELECT symbol, board
            FROM securities
            WHERE UPPER(TRIM(board)) = 'HOSE'
            ORDER BY symbol
            """,
            conn
        )

    if securities.empty:
        raise ValueError(
            "Không tìm thấy cổ phiếu HOSE trong bảng securities."
        )

    securities["symbol"] = (
        securities["symbol"].astype(str).str.strip()
    )

    securities["board"] = (
        securities["board"].astype(str).str.strip().str.upper()
    )

    securities = securities[
        securities["symbol"] != ""
    ]

    securities = securities.drop_duplicates(
        subset=["symbol"]
    ).reset_index(drop=True)

    total = len(securities)

    print("TỔNG SỐ MÃ ĐƯỢC ĐƯA VÀO CẬP NHẬT:", total)

    # Lấy ngày mới nhất của toàn bộ mã bằng một truy vấn
    latest_dates = get_latest_dates("historical_ohlcv")

    print(f"Tổng số mã cần kiểm tra: {total:,}")

    results = []
    total_rows = 0
    updated_symbols = 0
    skipped_symbols = 0
    error_symbols = 0
    completed = 0

    # --------------------------------------------------------
    # 2. PHÂN LOẠI MÃ CẦN CẬP NHẬT
    # --------------------------------------------------------

    tasks = []

    for row in securities.itertuples(index=False):

        symbol = row.symbol
        board = row.board

        latest_date = latest_dates.get(symbol)

        if latest_date is None:

            start_date = datetime.strptime(
                INITIAL_DATE,
                "%Y/%m/%d"
            ).date()

        else:

            start_date = (
                datetime.strptime(
                    str(latest_date)[:10],
                    "%Y-%m-%d"
                ).date()
                + timedelta(days=1)
            )

        if start_date > end_date:

            skipped_symbols += 1

            results.append({
                "symbol": symbol,
                "board": board,
                "status": "Đã cập nhật mới nhất",
                "rows": 0
            })

            completed += 1
            continue

        tasks.append({
            "symbol": symbol,
            "board": board,
            "start_date": start_date
        })

    print(f"Số mã cần tải dữ liệu: {len(tasks):,}")
    print(f"Số mã đã mới nhất: {skipped_symbols:,}")

    if progress_callback:
        progress_callback(
            f"Đã kiểm tra danh sách: "
            f"{skipped_symbols:,}/{total:,} mã mới nhất"
        )

    # --------------------------------------------------------
    # 3. TẠO CLIENT RIÊNG CHO TỪNG LUỒNG
    # --------------------------------------------------------

    thread_local = local()

    def fetch_stock(task):

        if not hasattr(thread_local, "client"):

            worker_client = SSIClient()

            worker_client.access_token = client.access_token
            worker_client.refresh_token = client.refresh_token

            thread_local.client = worker_client

        worker_client = thread_local.client

        symbol = task["symbol"]

        try:

            df = worker_client.get_ohlc(
                symbol=symbol,
                from_date=format_api_date(task["start_date"]),
                to_date=format_api_date(end_date),
                timeframe="1d",
                page_size=100
            )

            return {
                "symbol": symbol,
                "board": task["board"],
                "data": df,
                "error": None
            }

        except Exception as error:

            return {
                "symbol": symbol,
                "board": task["board"],
                "data": None,
                "error": str(error)
            }

    # --------------------------------------------------------
    # 4. TẢI SONG SONG VÀ GHI SQLITE
    # --------------------------------------------------------

    MAX_WORKERS = 6

    print(f"Số luồng tải đồng thời: {MAX_WORKERS}")

    # Chỉ một kết nối SQLite, chỉ luồng chính sử dụng để ghi
    with sqlite3.connect(DB_PATH, timeout=60) as conn:

        conn.execute("PRAGMA busy_timeout = 60000")

        with ThreadPoolExecutor(
            max_workers=MAX_WORKERS
        ) as executor:

            future_tasks = {
                executor.submit(fetch_stock, task): task
                for task in tasks
            }

            for future in as_completed(future_tasks):

                task = future_tasks[future]

                symbol = task["symbol"]
                board = task["board"]

                saved = 0

                try:

                    result = future.result()

                    df = result["data"]
                    error = result["error"]

                    if error:

                        error_symbols += 1
                        status = f"Lỗi: {error[:200]}"

                        print(f"\nLỖI {symbol}: {error}")

                    elif df is None or df.empty:

                        status = "Không có dữ liệu mới"

                    else:

                        saved = save_stock_ohlcv(conn, df)

                        if saved > 0:

                            status = "Cập nhật thành công"
                            updated_symbols += 1
                            total_rows += saved

                        else:

                            status = "Không có bản ghi hợp lệ"

                except Exception as error:

                    error_symbols += 1
                    status = f"Lỗi: {str(error)[:200]}"

                    print(f"\nLỖI {symbol}: {error}")

                results.append({
                    "symbol": symbol,
                    "board": board,
                    "status": status,
                    "rows": saved
                })

                completed += 1

                if completed % 25 == 0 or completed == total:

                    print(
                        f"Tiến độ: {completed:,}/{total:,} "
                        f"| Đã cập nhật: {updated_symbols:,} "
                        f"| Lỗi: {error_symbols:,}"
                    )

                if progress_callback:

                    progress_callback(
                        f"Đang cập nhật dữ liệu cổ phiếu... "
                        f"{completed:,} / {total:,}"
                    )

    # --------------------------------------------------------
    # 5. GHI NHẬT KÝ CỤC BỘ
    # --------------------------------------------------------

    if results:

        pd.DataFrame(results).to_csv(
            COLLECTION_LOG_FILE,
            index=False,
            encoding="utf-8-sig"
        )

    # --------------------------------------------------------
    # 6. TỔNG KẾT
    # --------------------------------------------------------

    if progress_callback:

        progress_callback(
            f"Đã kiểm tra xong {total:,} / {total:,} mã cổ phiếu"
        )

    print("\n" + "=" * 65)
    print("KẾT QUẢ CẬP NHẬT CỔ PHIẾU")
    print("=" * 65)

    print("Tổng số mã:", total)
    print("Số mã có dữ liệu mới:", updated_symbols)
    print("Số mã đã mới nhất:", skipped_symbols)
    print("Số mã gặp lỗi:", error_symbols)
    print("Tổng bản ghi mới:", total_rows)

    if results:

        result_df = pd.DataFrame(results)

        print("\nThống kê:")
        print(result_df["status"].value_counts())


# ============================================================
# 5. LƯU DỮ LIỆU CHỈ SỐ TRỰC TIẾP VÀO SQLITE
# ============================================================

def save_index_to_database(conn, symbol, new_df):
    """
    Chuẩn hóa dữ liệu chỉ số từ SSI API
    và ghi trực tiếp vào SQLite.
    """

    if new_df is None or new_df.empty:
        return 0

    df = new_df.copy()

    # Chuẩn hóa tên cột SSI sang tên cột SQLite
    df = df.rename(columns=INDEX_COLUMN_MAPPING)

    if "trading_date" not in df.columns:
        raise ValueError(
            f"{symbol}: Không tìm thấy cột tradingDate."
        )

    # Chuẩn hóa ngày giao dịch
    df["trading_date"] = (
        pd.to_datetime(
            df["trading_date"],
            errors="coerce"
        )
        .dt.strftime("%Y-%m-%d")
    )

    df = df.dropna(
        subset=["trading_date"]
    )

    # Gán mã chỉ số
    df["symbol"] = symbol

    # Bổ sung các cột còn thiếu
    for col in DB_COLUMNS:
        if col not in df.columns:
            df[col] = None

    # Chuyển các cột số
    for col in NUMERIC_COLUMNS:
        df[col] = pd.to_numeric(
            df[col],
            errors="coerce"
        )

    # Giữ đúng thứ tự cột SQLite
    df = df[DB_COLUMNS]

    # Loại bỏ bản ghi trùng trong dữ liệu tải về
    df = df.drop_duplicates(
        subset=["symbol", "trading_date"],
        keep="last"
    )

    if df.empty:
        return 0

    # Chuyển NaN thành None
    df = df.astype(object).where(
        pd.notna(df),
        None
    )

    placeholders = ", ".join(
        ["?"] * len(DB_COLUMNS)
    )

    columns = ", ".join(DB_COLUMNS)

    query = f"""
        INSERT OR REPLACE INTO index_ohlcv (
            {columns}
        )
        VALUES ({placeholders})
    """

    records = list(
        df.itertuples(index=False, name=None)
    )

    conn.executemany(query, records)
    conn.commit()

    return len(records)


# ============================================================
# 6. CẬP NHẬT VNINDEX
# ============================================================

def update_index_data(client, end_date):

    print("\n" + "=" * 65)
    print("BƯỚC 2: CẬP NHẬT VNINDEX")
    print("=" * 65)

    with sqlite3.connect(DB_PATH) as conn:

        create_index_table(conn)

        for symbol in INDEXES:

            print(f"\nĐANG CẬP NHẬT {symbol}")

            start_date = get_download_start_date(
                "index_ohlcv",
                symbol
            )

            if start_date > end_date:

                print("Không có khoảng thời gian cần cập nhật.")
                continue

            print(
                "Khoảng thời gian:",
                format_api_date(start_date),
                "đến",
                format_api_date(end_date)
            )

            df = client.get_index_history(
                index=symbol,
                from_date=format_api_date(start_date),
                to_date=format_api_date(end_date),
                page_size=100
            )

            if df is None or df.empty:

                print(
                    f"{symbol}: Không có dữ liệu mới."
                )
                continue

            saved_rows = save_index_to_database(
                conn,
                symbol,
                df
            )

            print(
                f"{symbol}: Đã cập nhật "
                f"{saved_rows} dòng trực tiếp vào SQLite."
            )

            time.sleep(1)


# ============================================================
# 7. CHẠY LẠI TOÀN BỘ MODULE PHÂN TÍCH
# ============================================================

def run_analysis_modules():

    print("\n" + "=" * 65)
    print("BƯỚC 3: CHẠY LẠI CÁC MODULE PHÂN TÍCH")
    print("=" * 65)

    for module in ANALYSIS_MODULES:

        print(f"\nĐANG CHẠY: {module}")

        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"

        result = subprocess.run(
            [sys.executable, "-m", module],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env
        )

        if result.stdout:
            print(result.stdout)

        if result.stderr:
            print(result.stderr)

        if result.returncode != 0:

            raise RuntimeError(
                f"Module {module} chạy thất bại. "
                "Kiểm tra log phía trên."
            )

        print(f"HOÀN TẤT: {module}")


# ============================================================
# 8. CẬP NHẬT THỐNG KÊ ĐỘ RỘNG HOSE TỪ SSI
# ============================================================

def update_index_summary_data(client, progress_callback=None):
    """
    Lấy thống kê độ rộng HOSE mới nhất từ SSI API
    và lưu vào bảng index_summary_history.
    """

    def report(message):

        print(message)

        if progress_callback:
            progress_callback(message)

    report("Đang lấy thống kê độ rộng HOSE từ SSI...")

    df = client.get_index_summary(board="HOSE")

    if df is None or df.empty:

        report("SSI không trả về dữ liệu thống kê HOSE.")
        return 0

    column_mapping = {
        "totalTrade": "total_trade",
        "totalTradeValue": "total_trade_value",
        "totalMatch": "total_match",
        "totalMatchValue": "total_match_value",
        "totalDeal": "total_deal",
        "totalDealValue": "total_deal_value",
        "indexChange": "index_change",
        "indexChangePercentage": "index_change_percentage",
        "indexValue": "index_value",
        "totalAdvanceStock": "total_advance_stock",
        "totalCeilingStock": "total_ceiling_stock",
        "totalDeclineStock": "total_decline_stock",
        "totalFloorStock": "total_floor_stock",
        "totalNoChangeStock": "total_no_change_stock",
        "totalPropBuy": "total_prop_buy",
        "totalPropBuyValue": "total_prop_buy_value",
        "totalPropSell": "total_prop_sell",
        "totalPropSellValue": "total_prop_sell_value",
        "totalBuyForeign": "total_buy_foreign",
        "totalBuyForeignValue": "total_buy_foreign_value",
        "totalSellForeign": "total_sell_foreign",
        "totalSellForeignValue": "total_sell_foreign_value",
        "netPurchasesForeignVolume": "net_purchases_foreign_volume",
        "netPurchasesForeignValue": "net_purchases_foreign_value",
    }

    required_columns = [
        "tradingDate",
        *column_mapping.keys()
    ]

    missing = [
        col for col in required_columns
        if col not in df.columns
    ]

    if missing:

        raise ValueError(
            f"SSI thiếu các cột thống kê: {missing}"
        )

    columns_sql = ", ".join(
        f"{column} REAL"
        for column in column_mapping.values()
    )

    create_sql = f"""
        CREATE TABLE IF NOT EXISTS index_summary_history (
            board TEXT NOT NULL,
            trading_date TEXT NOT NULL,
            {columns_sql},
            PRIMARY KEY (board, trading_date)
        );
    """

    saved_count = 0

    with sqlite3.connect(DB_PATH) as conn:

        conn.execute(create_sql)

        for _, row in df.iterrows():

            trading_date = pd.to_datetime(
                row["tradingDate"],
                errors="coerce"
            )

            if pd.isna(trading_date):
                continue

            values = {
                "board": "HOSE",
                "trading_date": trading_date.strftime("%Y-%m-%d")
            }

            for api_col, db_col in column_mapping.items():

                value = row[api_col]

                values[db_col] = (
                    None if pd.isna(value)
                    else float(value)
                )

            columns = list(values.keys())

            placeholders = ", ".join(
                ["?"] * len(columns)
            )

            column_names = ", ".join(columns)

            update_clause = ", ".join(
                f"{col}=excluded.{col}"
                for col in columns
                if col not in ("board", "trading_date")
            )

            sql = f"""
                INSERT INTO index_summary_history
                ({column_names})
                VALUES ({placeholders})
                ON CONFLICT(board, trading_date)
                DO UPDATE SET {update_clause};
            """

            conn.execute(
                sql,
                [values[col] for col in columns]
            )

            saved_count += 1

    report(
        f"Đã lưu/cập nhật {saved_count} "
        f"bản ghi thống kê SSI HOSE."
    )

    return saved_count


# ============================================================
# 9. ĐIỀU PHỐI TOÀN BỘ QUY TRÌNH CẬP NHẬT
# ============================================================

def run_update(progress_callback=None):
    """
    Kiểm tra phiên giao dịch mới nhất từ SSI,
    cập nhật dữ liệu còn thiếu và chạy lại các mô-đun phân tích.
    """

    def report(message):

        print("\n" + message)

        if progress_callback:
            progress_callback(message)

    # --------------------------------------------------------
    # 1. XÁC THỰC SSI API V3
    # --------------------------------------------------------

    report("Đang xác thực SSI API V3...")

    client = SSIClient()

    if not client.get_access_token():

        raise RuntimeError(
            "Không thể xác thực SSI API V3."
        )

    # --------------------------------------------------------
    # 2. XÁC ĐỊNH PHIÊN GIAO DỊCH MỚI NHẤT TỪ SSI
    # --------------------------------------------------------

    today = datetime.now().date()
    recent_start = today - timedelta(days=14)

    report(
        "Đang kiểm tra phiên giao dịch mới nhất từ SSI..."
    )

    recent_index = client.get_index_history(
        index="VNINDEX",
        from_date=format_api_date(recent_start),
        to_date=format_api_date(today),
        page_size=100
    )

    if recent_index is None or recent_index.empty:

        raise RuntimeError(
            "Không lấy được lịch sử VNINDEX gần nhất từ SSI. "
            "Không thể xác định phiên giao dịch mới."
        )

    recent_index["tradingDate"] = pd.to_datetime(
        recent_index["tradingDate"],
        errors="coerce"
    )

    latest_api_date = recent_index["tradingDate"].max()

    if pd.isna(latest_api_date):

        raise RuntimeError(
            "SSI không trả về ngày giao dịch hợp lệ."
        )

    end_date = latest_api_date.date()

    report(
        f"Phiên giao dịch mới nhất từ SSI: "
        f"{end_date.strftime('%d/%m/%Y')}"
    )

    # --------------------------------------------------------
    # 3. CẬP NHẬT DỮ LIỆU CỔ PHIẾU CÒN THIẾU
    # --------------------------------------------------------

    report(
        "Đang kiểm tra và cập nhật dữ liệu cổ phiếu..."
    )

    update_stock_data(
        client,
        end_date,
        progress_callback=progress_callback
    )

    # --------------------------------------------------------
    # 4. CẬP NHẬT DỮ LIỆU VNINDEX
    # --------------------------------------------------------

    report("Đang cập nhật VNINDEX...")

    update_index_data(
        client,
        end_date
    )

    # --------------------------------------------------------
    # 5. CẬP NHẬT THỐNG KÊ THỊ TRƯỜNG HOSE
    # --------------------------------------------------------

    report("Đang cập nhật thống kê HOSE...")

    update_index_summary_data(
        client,
        progress_callback=progress_callback
    )

    # --------------------------------------------------------
    # 6. CHẠY LẠI CÁC MÔ-ĐUN PHÂN TÍCH
    # --------------------------------------------------------

    report(
        "Đang chạy các mô-đun phân tích..."
    )

    run_analysis_modules()

    report(
        "ĐÃ CẬP NHẬT VÀ PHÂN TÍCH HOÀN TẤT!"
    )

    return True
