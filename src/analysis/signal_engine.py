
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

MARKET_TABLE = "market_breadth_daily"
INDEX_TABLE = "index_breadth_analysis"
SECTOR_TABLE = "sector_analysis_history"

SIGNAL_HISTORY_TABLE = "market_signals_history"
LATEST_SIGNAL_TABLE = "market_signals_latest"
SECTOR_SIGNAL_TABLE = "sector_signals_latest"
SECTOR_HISTORY_SIGNAL_TABLE = "sector_signals_history"

MIN_STOCKS = 5
LOOKBACK = 5

# ============================================================
# NGƯỠNG THỬ NGHIỆM BAN ĐẦU
# Các ngưỡng này chưa được kiểm định khả năng dự báo.
# Không diễn giải mức cảnh báo là xác suất thị trường giảm.
# ============================================================

MA20_DROP_THRESHOLD = -10.0
NEGATIVE_SECTOR_THRESHOLD = 60.0
SECTOR_IMPROVEMENT_THRESHOLD = 5.0

STRONG_BREADTH_MIN = 0.0
STRONG_MA20_MIN = 50.0
WEAK_MA20_MAX = 50.0


# ============================================================
# 2. HÀM HỖ TRỢ SQLITE VÀ CHUẨN HÓA
# ============================================================

def read_table(table_name):
    """Đọc toàn bộ dữ liệu từ một bảng SQLite."""

    with sqlite3.connect(DB_PATH) as conn:

        tables = pd.read_sql_query(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
            """,
            conn
        )["name"].tolist()

        if table_name not in tables:
            raise ValueError(
                f"Không tìm thấy bảng {table_name} trong SQLite."
            )

        df = pd.read_sql_query(
            f'SELECT * FROM "{table_name}"',
            conn
        )

    if df.empty:
        raise ValueError(
            f"Bảng {table_name} không có dữ liệu."
        )

    return df


def find_column(df, candidates, required=True):

    lookup = {
        str(col).strip().lower(): col
        for col in df.columns
    }

    for name in candidates:
        key = name.strip().lower()

        if key in lookup:
            return lookup[key]

    if required:
        raise ValueError(
            f"Không tìm thấy cột phù hợp trong {candidates}.\n"
            f"Các cột hiện có: {list(df.columns)}"
        )

    return None


def standardize_date(df):

    df = df.copy()

    date_col = find_column(
        df,
        ["trading_date", "date", "tradingDate"]
    )

    df["trading_date"] = pd.to_datetime(
        df[date_col],
        errors="coerce"
    ).dt.normalize()

    df = df.dropna(
        subset=["trading_date"]
    )

    return df


def add_signal(
    rows,
    date,
    category,
    name,
    level,
    message,
    value=None
):

    rows.append({
        "trading_date": date,
        "signal_category": category,
        "signal_name": name,
        "signal_level": level,
        "signal_message": message,
        "signal_value": value
    })


def normalize_scope(value):

    value = str(value).strip().upper()

    aliases = {
        "EX-VINGROUP": "EX_VINGROUP",
        "EX VINGROUP": "EX_VINGROUP",
        "EXVINGROUP": "EX_VINGROUP",
        "VN-INDEX": "VNINDEX",
        "HNX-INDEX": "HNXINDEX",
        "UPCOM-INDEX": "UPCOMINDEX"
    }

    return aliases.get(value, value)


def normalize_numeric_columns(df, columns):

    df = df.copy()

    for col in columns:
        if col in df.columns:
            df[col] = pd.to_numeric(
                df[col],
                errors="coerce"
            )

    return df


# ============================================================
# 3. ĐỌC VÀ CHUẨN HÓA ĐỘ RỘNG THỊ TRƯỜNG
# ============================================================

def load_market_data():

    df = standardize_date(
        read_table(MARKET_TABLE)
    )

    scope_col = find_column(
        df,
        ["market_scope", "scope", "board", "group"]
    )

    df["scope"] = (
        df[scope_col]
        .apply(normalize_scope)
    )

    numeric_columns = [
        "net_breadth",
        "breadth_index",
        "above_ma20_pct",
        "above_ma50_pct",
        "eligible_stocks",
        "advances",
        "declines"
    ]

    df = normalize_numeric_columns(
        df,
        numeric_columns
    )

    required_numeric = [
        "net_breadth",
        "above_ma20_pct"
    ]

    missing = [
        col for col in required_numeric
        if col not in df.columns
    ]

    if missing:
        raise ValueError(
            f"Thiếu cột trong {MARKET_TABLE}: {missing}"
        )

    # Chỉ giữ HOSE và nhóm ngoài VIC, VHM, VRE.
    df = df[
        df["scope"].isin(["HOSE", "EX_VINGROUP"])
    ].copy()

    if df.empty:
        raise ValueError(
            "Không có dữ liệu độ rộng HOSE để tạo tín hiệu."
        )

    if df.duplicated(
        subset=["trading_date", "scope"]
    ).any():
        raise ValueError(
            "Dữ liệu độ rộng bị trùng ngày và phạm vi."
        )

    df = df.sort_values(
        ["scope", "trading_date"]
    ).reset_index(drop=True)

    # So sánh với cùng nhóm ở 5 phiên trước.
    df["above_ma20_change_5d"] = (
        df.groupby("scope")["above_ma20_pct"].diff(LOOKBACK)
    )

    print("\n========== ĐỘ RỘNG THỊ TRƯỜNG HOSE ==========")
    print("Số dòng:", len(df))
    print("Các phạm vi:", sorted(df["scope"].unique()))

    return df


# ============================================================
# 4. ĐỌC DỮ LIỆU PHÂN TÍCH CHỈ SỐ
# ============================================================

def load_index_data():

    df = standardize_date(
        read_table(INDEX_TABLE)
    )

    symbol_col = find_column(
        df,
        ["index_symbol", "symbol", "index", "index_name"],
        required=False
    )

    scope_col = find_column(
        df,
        ["scope", "market_scope", "breadth_scope"],
        required=False
    )

    return_col = find_column(
        df,
        [
            "index_return_pct",
            "daily_return_pct",
            "return_pct",
            "index_change_pct"
        ],
        required=True
    )

    net_col = find_column(
        df,
        ["net_breadth"],
        required=True
    )

    df["index_return_pct"] = pd.to_numeric(
        df[return_col],
        errors="coerce"
    )

    df["net_breadth"] = pd.to_numeric(
        df[net_col],
        errors="coerce"
    )

    if symbol_col is not None:

        df["index_symbol"] = (
            df[symbol_col]
            .astype(str)
            .str.strip()
            .str.upper()
        )

    else:
        df["index_symbol"] = ""

    if scope_col is not None:

        df["scope"] = (
            df[scope_col]
            .astype(str)
            .str.strip()
            .str.upper()
        )

        df["scope"] = df["scope"].replace({
            "": np.nan,
            "NAN": np.nan,
            "NONE": np.nan
        })

    else:
        df["scope"] = np.nan

    # Chỉ suy ra HOSE khi scope chưa có và chỉ số là VNINDEX.
    # Không tự tạo phạm vi EX_VINGROUP.
    missing_scope = df["scope"].isna()

    vnindex_rows = df["index_symbol"].isin(
        ["VNINDEX", "VN-INDEX"]
    )

    df.loc[
        missing_scope & vnindex_rows,
        "scope"
    ] = "HOSE"

    df["scope"] = df["scope"].apply(
        lambda x: normalize_scope(x)
        if pd.notna(x) else np.nan
    )

    # Chỉ giữ VNINDEX và hai phạm vi độ rộng HOSE.
    df = df[
        df["index_symbol"].isin(["VNINDEX", "VN-INDEX"])
        & df["scope"].isin(["HOSE", "EX_VINGROUP"])
    ].copy()

    if df.empty:
        raise ValueError(
            "Không có dữ liệu VNINDEX ghép với độ rộng HOSE."
        )

    df = df.dropna(
        subset=["index_return_pct", "net_breadth"]
    )

    print("\n========== DỮ LIỆU VNINDEX VÀ ĐỘ RỘNG HOSE ==========")
    print("Số dòng:", len(df))
    print("Các phạm vi:", sorted(df["scope"].unique()))
    print("Các chỉ số:", sorted(df["index_symbol"].unique()))

    return df


# ============================================================
# 5. ĐỌC VÀ TÍNH BIẾN ĐỘNG ĐỘ RỘNG NGÀNH
# ============================================================

def load_sector_data():

    df = standardize_date(
        read_table(SECTOR_TABLE)
    )

    required_columns = [
        "board",
        "icb_code",
        "icb_name",
        "eligible_stocks",
        "net_breadth",
        "breadth_index",
        "above_ma20_pct"
    ]

    missing = [
        col for col in required_columns
        if col not in df.columns
    ]

    if missing:
        raise ValueError(
            f"Thiếu cột trong {SECTOR_TABLE}: {missing}"
        )

    numeric_columns = [
        "eligible_stocks",
        "net_breadth",
        "breadth_index",
        "above_ma20_pct"
    ]

    df = normalize_numeric_columns(
        df,
        numeric_columns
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
        .astype(str)
        .str.strip()
    )

    # Chỉ giữ ngành HOSE.
    df = df[
        df["board"] == "HOSE"
    ].copy()

    if df.empty:
        raise ValueError(
            "Không có dữ liệu phân tích ngành HOSE."
        )

    if df.duplicated(
        subset=["trading_date", "board", "icb_code"]
    ).any():
        raise ValueError(
            "Dữ liệu ngành bị trùng ngày - sàn - mã ngành."
        )

    df = df.sort_values(
        ["board", "icb_code", "trading_date"]
    ).reset_index(drop=True)

    group_keys = ["board", "icb_code"]

    df["breadth_change_5d"] = (
        df.groupby(group_keys)["breadth_index"].diff(LOOKBACK)
    )

    df["ma20_change_5d"] = (
        df.groupby(group_keys)["above_ma20_pct"].diff(LOOKBACK)
    )

    print("\n========== DỮ LIỆU PHÂN TÍCH NGÀNH HOSE ==========")
    print("Số dòng:", len(df))
    print("Số ngành:", df["icb_code"].nunique())
    print("Các sàn:", sorted(df["board"].unique()))

    return df


# ============================================================
# 6. PHÂN LOẠI TRẠNG THÁI NGÀNH TRÊN TOÀN BỘ LỊCH SỬ
# ============================================================

def classify_sector_history(sector_df):

    df = sector_df.copy()

    df["sector_signal"] = "CHƯA RÕ XU HƯỚNG"

    df["sector_signal_message"] = (
        "Chưa đủ dữ liệu hoặc chưa có sự đồng thuận rõ "
        "giữa các chỉ báo độ rộng và xu hướng giá."
    )

    eligible = (
        (df["eligible_stocks"] >= MIN_STOCKS)
        & df["above_ma20_pct"].notna()
        & df["breadth_index"].notna()
        & df["net_breadth"].notna()
        & df["breadth_change_5d"].notna()
        & df["ma20_change_5d"].notna()
    )

    breadth = df["breadth_index"]
    net = df["net_breadth"]
    ma20 = df["above_ma20_pct"]
    breadth_change = df["breadth_change_5d"]
    ma20_change = df["ma20_change_5d"]

    weak_zone = (
        (breadth <= STRONG_BREADTH_MIN)
        | (net <= 0)
        | (ma20 < STRONG_MA20_MIN)
    )

    breadth_improving = (
        breadth_change >= SECTOR_IMPROVEMENT_THRESHOLD
    )

    breadth_weakening = (
        breadth_change <= -SECTOR_IMPROVEMENT_THRESHOLD
    )

    ma20_improving = ma20_change > 0
    ma20_weakening = ma20_change < 0

    weakening = (
        eligible
        & weak_zone
        & breadth_weakening
        & ma20_weakening
    )

    improving_from_weak = (
        eligible
        & weak_zone
        & breadth_improving
        & ma20_improving
    )

    mixed_signal = (
        eligible
        & weak_zone
        & (
            (breadth_improving & ma20_weakening)
            | (breadth_weakening & ma20_improving)
        )
    )

    positive_strength = (
        eligible
        & (breadth > STRONG_BREADTH_MIN)
        & (net > 0)
        & (ma20 >= STRONG_MA20_MIN)
    )

    continued_weak = (
        eligible
        & weak_zone
        & (~improving_from_weak)
        & (~weakening)
        & (~mixed_signal)
    )

    df.loc[
        weakening,
        "sector_signal"
    ] = "SUY YẾU"

    df.loc[
        weakening,
        "sector_signal_message"
    ] = (
        "Breadth Index giảm ít nhất "
        f"{SECTOR_IMPROVEMENT_THRESHOLD:.0f} điểm phần trăm "
        "và tỷ lệ cổ phiếu trên MA20 cũng giảm trong 5 phiên."
    )

    df.loc[
        improving_from_weak,
        "sector_signal"
    ] = "CẢI THIỆN TỪ VÙNG YẾU"

    df.loc[
        improving_from_weak,
        "sector_signal_message"
    ] = (
        "Ngành vẫn ở vùng yếu nhưng Breadth Index và tỷ lệ "
        "cổ phiếu trên MA20 cùng cải thiện trong 5 phiên."
    )

    df.loc[
        mixed_signal,
        "sector_signal"
    ] = "TÍN HIỆU HỖN HỢP"

    df.loc[
        mixed_signal,
        "sector_signal_message"
    ] = (
        "Breadth Index và tỷ lệ cổ phiếu trên MA20 biến động trái chiều "
        "trong 5 phiên; cần theo dõi thêm trước khi kết luận xu hướng ngành."
    )

    df.loc[
        positive_strength,
        "sector_signal"
    ] = "SỨC MẠNH TÍCH CỰC"

    df.loc[
        positive_strength,
        "sector_signal_message"
    ] = (
        "Breadth Index và Net Breadth dương, đồng thời "
        "ít nhất 50% cổ phiếu nằm trên MA20."
    )

    df.loc[
        continued_weak,
        "sector_signal"
    ] = "TIẾP TỤC YẾU"

    df.loc[
        continued_weak,
        "sector_signal_message"
    ] = (
        "Ngành vẫn ở vùng yếu; các chỉ báo chưa cho thấy "
        "sự cải thiện hoặc suy giảm đồng thuận đủ rõ trong 5 phiên."
    )

    return df


def generate_sector_signals(sector_history):

    latest_date = sector_history["trading_date"].max()

    latest = sector_history[
        sector_history["trading_date"] == latest_date
    ].copy()

    latest = latest[
        latest["eligible_stocks"] >= MIN_STOCKS
    ].copy()

    return latest.sort_values(
        ["sector_signal", "board", "icb_name"]
    ).reset_index(drop=True)


# ============================================================
# 7. TÍN HIỆU PHÂN KỲ CHỈ SỐ VÀ ĐỘ RỘNG
# ============================================================

def generate_divergence_signals(index_df):

    signals = []

    for _, row in index_df.iterrows():

        date = row["trading_date"]
        symbol = row["index_symbol"]
        scope = row["scope"]

        index_return = row["index_return_pct"]
        net_breadth = row["net_breadth"]

        if pd.isna(index_return) or pd.isna(net_breadth):
            continue

        # VNINDEX + EX_VINGROUP là phép so sánh VNINDEX
        # với độ rộng nhóm ngoài VIC, VHM, VRE.
        if (
            symbol in ["VNINDEX", "VN-INDEX"]
            and scope == "EX_VINGROUP"
        ):

            category = "ĐỘ RỘNG NGOÀI VINGROUP"
            group_name = "nhóm cổ phiếu ngoài VIC, VHM, VRE"

            if index_return > 0 and net_breadth < 0:

                add_signal(
                    signals,
                    date,
                    category,
                    "VN-Index tăng nhưng độ rộng nhóm ngoài Vingroup âm",
                    "CAO" if net_breadth <= -50 else "TRUNG BÌNH",
                    (
                        f"VN-Index tăng {index_return:.2f}% trong khi "
                        f"Net Breadth của {group_name} là {net_breadth:.0f}. "
                        "Đà tăng của chỉ số chưa được nhóm cổ phiếu "
                        "ngoài VIC, VHM, VRE xác nhận rộng rãi. "
                        "Đây là tín hiệu độ rộng nhóm cổ phiếu, "
                        "không phải lợi suất của một chỉ số Ex-Vingroup."
                    ),
                    net_breadth
                )

            elif index_return < 0 and net_breadth > 0:

                add_signal(
                    signals,
                    date,
                    category,
                    "VN-Index giảm nhưng độ rộng nhóm ngoài Vingroup dương",
                    "TÍCH CỰC",
                    (
                        f"VN-Index giảm {index_return:.2f}% nhưng "
                        f"Net Breadth của {group_name} là {net_breadth:.0f}. "
                        "Độ rộng nhóm cổ phiếu này tích cực hơn diễn biến "
                        "của VN-Index."
                    ),
                    net_breadth
                )

            continue

        # Phân kỳ thông thường giữa chỉ số và độ rộng tương ứng.
        if index_return > 0 and net_breadth < 0:

            add_signal(
                signals,
                date,
                "PHÂN KỲ CHỈ SỐ - ĐỘ RỘNG",
                f"{symbol} tăng nhưng độ rộng {scope} âm",
                "CAO" if net_breadth <= -50 else "TRUNG BÌNH",
                (
                    f"{symbol} tăng {index_return:.2f}% nhưng "
                    f"Net Breadth {scope} là {net_breadth:.0f}. "
                    "Đà tăng chưa có sự đồng thuận rộng rãi "
                    "từ các cổ phiếu trong nhóm."
                ),
                net_breadth
            )

        elif index_return < 0 and net_breadth > 0:

            add_signal(
                signals,
                date,
                "PHÂN KỲ CHỈ SỐ - ĐỘ RỘNG",
                f"{symbol} giảm nhưng độ rộng {scope} dương",
                "TÍCH CỰC",
                (
                    f"{symbol} giảm {index_return:.2f}% nhưng "
                    f"Net Breadth {scope} là {net_breadth:.0f}. "
                    "Độ rộng đang tích cực hơn diễn biến chỉ số."
                ),
                net_breadth
            )

    return signals


# ============================================================
# 8. TÍN HIỆU SỨC KHỎE THỊ TRƯỜNG
# ============================================================

def generate_market_signals(market_at_date, sector_at_date):

    signals = []

    if market_at_date.empty:
        return signals

    latest_date = market_at_date["trading_date"].max()

    # 8.1. Độ rộng và xu hướng MA20 của các nhóm chính.
    for scope in ["HOSE", "EX_VINGROUP"]:

        current = market_at_date[
            market_at_date["scope"] == scope
        ]

        if current.empty:
            continue

        row = current.iloc[-1]

        net = row.get("net_breadth", np.nan)
        ma20 = row.get("above_ma20_pct", np.nan)
        ma20_change = row.get("above_ma20_change_5d", np.nan)

        if pd.notna(net) and net < 0:

            if scope == "EX_VINGROUP":

                name = (
                    "Độ rộng nhóm ngoài VIC, VHM, VRE tiêu cực"
                )

                message = (
                    f"Net Breadth của nhóm cổ phiếu ngoài VIC, VHM, VRE "
                    f"âm {net:.0f}; số cổ phiếu giảm nhiều hơn số cổ phiếu tăng."
                )

                category = "ĐỘ RỘNG NGOÀI VINGROUP"

            else:

                name = f"Độ rộng {scope} tiêu cực"

                message = (
                    f"Net Breadth {scope} âm {net:.0f}; "
                    "số cổ phiếu giảm nhiều hơn số cổ phiếu tăng."
                )

                category = "ĐỘ RỘNG"

            add_signal(
                signals,
                latest_date,
                category,
                name,
                "CAO" if net <= -100 else "TRUNG BÌNH",
                message,
                net
            )

        if pd.notna(ma20) and pd.notna(ma20_change):

            if ma20_change <= MA20_DROP_THRESHOLD:

                group_label = (
                    "nhóm ngoài VIC, VHM, VRE"
                    if scope == "EX_VINGROUP"
                    else scope
                )

                add_signal(
                    signals,
                    latest_date,
                    "XU HƯỚNG",
                    f"Tỷ lệ cổ phiếu {group_label} trên MA20 suy yếu",
                    "CAO" if ma20_change <= -15 else "TRUNG BÌNH",
                    (
                        f"Tỷ lệ cổ phiếu {group_label} trên MA20 hiện là "
                        f"{ma20:.2f}%, giảm {abs(ma20_change):.2f} "
                        "điểm phần trăm trong 5 phiên."
                    ),
                    ma20_change
                )

    # 8.2. Tỷ lệ ngành đang yếu theo hệ thống phân loại.
    if not sector_at_date.empty:

        eligible = sector_at_date[
            (sector_at_date["eligible_stocks"] >= MIN_STOCKS)
            & sector_at_date["sector_signal"].isin([
                "SUY YẾU",
                "TIẾP TỤC YẾU",
                "CẢI THIỆN TỪ VÙNG YẾU",
                "SỨC MẠNH TÍCH CỰC",
                "TÍN HIỆU HỖN HỢP"
            ])
        ].copy()

        if not eligible.empty:

            negative_count = eligible["sector_signal"].isin([
                "SUY YẾU",
                "TIẾP TỤC YẾU"
            ]).sum()

            total_count = len(eligible)

            negative_pct = (
                negative_count / total_count * 100
            )

            if negative_pct >= NEGATIVE_SECTOR_THRESHOLD:

                add_signal(
                    signals,
                    latest_date,
                    "SỨC KHỎE NGÀNH",
                    "Tỷ lệ ngành yếu ở mức cao",
                    "CAO" if negative_pct >= 75 else "TRUNG BÌNH",
                    (
                        f"{negative_count}/{total_count} ngành đủ điều kiện "
                        f"đang thuộc nhóm Suy yếu hoặc Tiếp tục yếu, "
                        f"chiếm {negative_pct:.2f}%. "
                        "Đây là cảnh báo về độ rộng sức khỏe ngành."
                    ),
                    negative_pct
                )

            elif negative_pct >= 40:

                add_signal(
                    signals,
                    latest_date,
                    "SỨC KHỎE NGÀNH",
                    "Tỷ lệ ngành yếu ở mức đáng chú ý",
                    "TRUNG BÌNH",
                    (
                        f"{negative_pct:.2f}% ngành đủ điều kiện "
                        "đang thuộc nhóm Suy yếu hoặc Tiếp tục yếu."
                    ),
                    negative_pct
                )

    return signals


# ============================================================
# 9. TẠO LỊCH SỬ TÍN HIỆU
# ============================================================

def generate_signal_history(
    index_df,
    market_df,
    sector_history
):

    signals = []

    # Tín hiệu phân kỳ.
    signals.extend(
        generate_divergence_signals(index_df)
    )

    # Tín hiệu thị trường theo từng ngày.
    market_dates = sorted(
        market_df["trading_date"].dropna().unique()
    )

    for date in market_dates:

        market_at_date = market_df[
            market_df["trading_date"] == date
        ]

        sector_at_date = sector_history[
            sector_history["trading_date"] == date
        ]

        signals.extend(
            generate_market_signals(
                market_at_date,
                sector_at_date
            )
        )

    columns = [
        "trading_date",
        "signal_category",
        "signal_name",
        "signal_level",
        "signal_message",
        "signal_value"
    ]

    result = pd.DataFrame(
        signals,
        columns=columns
    )

    if result.empty:
        return result

    result["trading_date"] = pd.to_datetime(
        result["trading_date"]
    ).dt.normalize()

    result = result.sort_values(
        [
            "trading_date",
            "signal_category",
            "signal_name"
        ]
    ).reset_index(drop=True)

    return result


# ============================================================
# 10. LƯU KẾT QUẢ VÀO SQLITE
# ============================================================

def save_outputs(
    history,
    sector_signals,
    sector_history,
    latest_market_date
):

    # Dùng ngày dữ liệu thị trường mới nhất.
    # Không lấy ngày xuất hiện tín hiệu gần nhất.
    latest = history[
        history["trading_date"] == latest_market_date
    ].copy()

    with sqlite3.connect(DB_PATH) as conn:

        try:
            conn.execute("BEGIN IMMEDIATE")

            history.to_sql(
                SIGNAL_HISTORY_TABLE,
                conn,
                if_exists="replace",
                index=False
            )

            latest.to_sql(
                LATEST_SIGNAL_TABLE,
                conn,
                if_exists="replace",
                index=False
            )

            sector_signals.to_sql(
                SECTOR_SIGNAL_TABLE,
                conn,
                if_exists="replace",
                index=False
            )

            sector_history.to_sql(
                SECTOR_HISTORY_SIGNAL_TABLE,
                conn,
                if_exists="replace",
                index=False
            )

            # Tạo lại các chỉ mục sau khi ghi bảng.
            conn.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_market_signals_history_date
                ON market_signals_history(trading_date)
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_market_signals_latest_date
                ON market_signals_latest(trading_date)
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_sector_signals_latest_date
                ON sector_signals_latest(trading_date)
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_sector_signals_history_date
                ON sector_signals_history(trading_date)
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_sector_signals_history_code
                ON sector_signals_history(icb_code)
            """)

            conn.commit()

        except Exception:
            conn.rollback()
            raise

    print("\n========== ĐÃ LƯU KẾT QUẢ SQLITE ==========")
    print(
        f"Lịch sử tín hiệu thị trường: "
        f"{SIGNAL_HISTORY_TABLE} ({len(history)} dòng)"
    )
    print(
        f"Tín hiệu thị trường mới nhất: "
        f"{LATEST_SIGNAL_TABLE} ({len(latest)} dòng)"
    )
    print(
        f"Tín hiệu ngành mới nhất: "
        f"{SECTOR_SIGNAL_TABLE} ({len(sector_signals)} dòng)"
    )
    print(
        f"Lịch sử trạng thái ngành: "
        f"{SECTOR_HISTORY_SIGNAL_TABLE} ({len(sector_history)} dòng)"
    )


# ============================================================
# 11. HIỂN THỊ TỔNG QUAN
# ============================================================

def show_summary(
    history,
    sector_signals,
    latest_market_date
):

    latest = history[
        history["trading_date"] == latest_market_date
    ].copy()

    print("\n========== TÍN HIỆU THỊ TRƯỜNG ==========")
    print("Ngày dữ liệu mới nhất:", latest_market_date.date())
    print("Số tín hiệu:", len(latest))

    if latest.empty:

        print(
            "Không phát hiện tín hiệu thị trường trong ngày này."
        )

    else:

        print("\nPhân loại theo mức độ:")

        print(
            latest["signal_level"]
            .value_counts(dropna=False)
            .to_string()
        )

        print("\nCHI TIẾT TÍN HIỆU:")

        print(
            latest[
                [
                    "signal_category",
                    "signal_name",
                    "signal_level",
                    "signal_message"
                ]
            ].to_string(index=False)
        )

    print("\n========== TRẠNG THÁI NGÀNH ==========")

    if sector_signals.empty:

        print("Không có ngành đủ điều kiện phân loại.")
        return

    print(
        sector_signals["sector_signal"]
        .value_counts(dropna=False)
        .to_string()
    )

    print("\nCHI TIẾT NGÀNH:")

    columns = [
        "board",
        "icb_name",
        "eligible_stocks",
        "net_breadth",
        "breadth_index",
        "above_ma20_pct",
        "breadth_change_5d",
        "ma20_change_5d",
        "sector_signal",
        "sector_signal_message"
    ]

    print(
        sector_signals[columns].to_string(index=False)
    )


# ============================================================
# 12. MAIN
# ============================================================

def main():

    print("=" * 70)
    print("MARKET BREADTH RADAR VN - SIGNAL ENGINE")
    print("=" * 70)

    print("\n[1/5] Đọc dữ liệu độ rộng thị trường...")

    market = load_market_data()

    print("Số dòng:", len(market))
    print(
        "Các nhóm:",
        sorted(market["scope"].dropna().unique())
    )

    print("\n[2/5] Đọc dữ liệu phân tích chỉ số...")

    index = load_index_data()

    print("Số dòng:", len(index))
    print(
        "Các chỉ số:",
        sorted(index["index_symbol"].dropna().unique())
    )
    print(
        "Các nhóm độ rộng:",
        sorted(index["scope"].dropna().unique())
    )

    print("\n[3/5] Đọc dữ liệu phân tích ngành...")

    sector = load_sector_data()

    print("Số dòng:", len(sector))
    print("Số mã ICB:", sector["icb_code"].nunique())

    print("\n[4/5] Phân loại trạng thái ngành theo lịch sử...")

    sector_history = classify_sector_history(sector)

    latest_market_date = market["trading_date"].max()

    sector_signals = generate_sector_signals(
        sector_history
    )

    print(
        "Ngày dữ liệu mới nhất:",
        latest_market_date.date()
    )

    print("\n[5/5] Tạo và lưu tín hiệu...")

    history = generate_signal_history(
        index,
        market,
        sector_history
    )

    save_outputs(
        history,
        sector_signals,
        sector_history,
        latest_market_date
    )

    show_summary(
        history,
        sector_signals,
        latest_market_date
    )

    print("\nHOÀN TẤT SIGNAL ENGINE.")


if __name__ == "__main__":
    main()
