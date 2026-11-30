
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd


# ============================================================
# 1. CẤU HÌNH
# ============================================================

BASE_DIR = Path(__file__).resolve().parents[2]
DB_PATH = BASE_DIR / "data" / "market_data.db"

MAIN_SCOPE = "HOSE"
COMPARE_SCOPE = "EX_VINGROUP"

# Ngưỡng cảnh báo
BREADTH_WEAK_THRESHOLD = 0
MA20_WEAK_THRESHOLD = 30
TREND_WEAK_THRESHOLD = -20
SECTOR_WEAK_THRESHOLD = 50


# ============================================================
# 2. HÀM HỖ TRỢ
# ============================================================

def get_connection():
    return sqlite3.connect(DB_PATH)


def to_bool(series):
    return (
        series.astype(str)
        .str.strip()
        .str.lower()
        .isin(["true", "1", "yes", "y"])
    )


def safe_float(value, default=0):
    try:
        value = float(value)
        return value if np.isfinite(value) else default
    except (TypeError, ValueError):
        return default


def get_latest_date(conn):
    cursor = conn.cursor()

    cursor.execute("""
        SELECT MAX(trading_date)
        FROM market_breadth_daily
        WHERE market_scope = ?
    """, (MAIN_SCOPE,))

    result = cursor.fetchone()[0]

    if not result:
        raise ValueError("Không có dữ liệu độ rộng thị trường HOSE.")

    return pd.to_datetime(result)


def load_table(conn, table):
    return pd.read_sql_query(
        f"SELECT * FROM {table}",
        conn
    )


# ============================================================
# 3. ĐỌC DỮ LIỆU SQLITE
# ============================================================

def load_all_data(conn):

    print("1. Đọc dữ liệu độ rộng thị trường...")
    breadth = load_table(conn, "market_breadth_daily")

    print("2. Đọc dữ liệu xu hướng cổ phiếu...")
    trend = load_table(conn, "trend_ranking_latest")

    print("3. Đọc dữ liệu sức khỏe ngành...")
    sector = load_table(conn, "sector_ranking_latest")

    print("4. Đọc dữ liệu phân kỳ chỉ số...")
    index = load_table(conn, "index_breadth_analysis")

    alerts = load_table(conn, "divergence_alerts")

    return breadth, trend, sector, index, alerts


# ============================================================
# 4. LẤY ĐỘ RỘNG THỊ TRƯỜNG MỚI NHẤT
# ============================================================

def get_latest_breadth(breadth, latest_date):

    breadth = breadth.copy()

    breadth["trading_date"] = pd.to_datetime(
        breadth["trading_date"],
        errors="coerce"
    )

    latest = breadth[
        (breadth["trading_date"] == latest_date)
        & (breadth["market_scope"].isin([
            MAIN_SCOPE,
            COMPARE_SCOPE
        ]))
    ].copy()

    if latest.empty:
        raise ValueError("Không tìm thấy dữ liệu breadth mới nhất.")

    return latest


# ============================================================
# 5. LẤY XU HƯỚNG GIÁ MỚI NHẤT
# ============================================================

def get_latest_trend(trend, latest_date):

    trend = trend.copy()

    trend["trading_date"] = pd.to_datetime(
        trend["trading_date"],
        errors="coerce"
    )

    latest = trend[
        (trend["trading_date"] == latest_date)
        & (trend["market_scope"].isin([
            MAIN_SCOPE,
            COMPARE_SCOPE
        ]))
    ].copy()

    if latest.empty:
        raise ValueError("Không tìm thấy dữ liệu trend mới nhất.")

    return latest


# ============================================================
# 6. PHÂN TÍCH SỨC KHỎE NGÀNH
# ============================================================

def analyze_sector(sector, latest_date):

    result = {
        "sector_total": 0,
        "sector_eligible": 0,
        "sector_weak": 0,
        "sector_weak_pct": np.nan,
        "sector_positive": 0,
        "sector_positive_pct": np.nan
    }

    if sector.empty:
        return result

    sector = sector.copy()

    sector["trading_date"] = pd.to_datetime(
        sector["trading_date"],
        errors="coerce"
    )

    sector = sector[
        (sector["trading_date"] == latest_date)
        & (sector["board"].astype(str).str.upper() == "HOSE")
    ].copy()

    if sector.empty:
        print("[CẢNH BÁO] Không có dữ liệu ngành HOSE.")
        return result

    status = (
        sector["sector_status"]
        .fillna("")
        .astype(str)
        .str.strip()
        .str.upper()
    )

    weak_mask = status.isin([
        "NEGATIVE",
        "WEAK",
        "TIÊU CỰC",
        "SUY YẾU",
        "TIẾP TỤC YẾU"
    ])

    positive_mask = status.isin([
        "POSITIVE",
        "STRONG",
        "TÍCH CỰC",
        "SỨC MẠNH TÍCH CỰC"
    ])

    insufficient_mask = status.isin([
        "INSUFFICIENT",
        "CHƯA RÕ XU HƯỚNG",
        "CHƯA ĐỦ DỮ LIỆU"
    ])

    eligible_mask = ~insufficient_mask

    total = len(sector)
    eligible = int(eligible_mask.sum())
    weak = int((weak_mask & eligible_mask).sum())
    positive = int((positive_mask & eligible_mask).sum())

    result.update({
        "sector_total": total,
        "sector_eligible": eligible,
        "sector_weak": weak,
        "sector_weak_pct": (
            weak / eligible * 100 if eligible else np.nan
        ),
        "sector_positive": positive,
        "sector_positive_pct": (
            positive / eligible * 100 if eligible else np.nan
        )
    })

    return result


# ============================================================
# 7. PHÂN TÍCH CẢNH BÁO PHÂN KỲ
# ============================================================

def analyze_divergence(index, alerts, latest_date):

    result = {
        "divergence_count": 0,
        "ma20_weakening_count": 0,
        "negative_divergence_count": 0,
        "last_alert_date": None
    }

    # Dùng bảng divergence_alerts để xác định ngày cảnh báo gần nhất
    if not alerts.empty:

        alerts = alerts.copy()

        alerts["trading_date"] = pd.to_datetime(
            alerts["trading_date"],
            errors="coerce"
        )

        alerts = alerts[
            alerts["scope"].astype(str).str.upper() == MAIN_SCOPE
        ].copy()

        if "has_alert" in alerts.columns:
            alerts = alerts[to_bool(alerts["has_alert"])].copy()

        if not alerts.empty:

            last_date = alerts["trading_date"].max()

            if pd.notna(last_date):
                result["last_alert_date"] = last_date.strftime("%Y-%m-%d")

            latest_alerts = alerts[
                alerts["trading_date"] == latest_date
            ].copy()

            result["divergence_count"] = len(latest_alerts)

            if "ma20_weakening_signal" in latest_alerts.columns:
                result["ma20_weakening_count"] = int(
                    to_bool(
                        latest_alerts["ma20_weakening_signal"]
                    ).sum()
                )

            if "negative_breadth_divergence" in latest_alerts.columns:
                result["negative_divergence_count"] = int(
                    to_bool(
                        latest_alerts["negative_breadth_divergence"]
                    ).sum()
                )

    return result


# ============================================================
# 8. TẠO TÍN HIỆU TỔNG HỢP
# ============================================================

def build_signals(
    breadth,
    trend,
    sector_info,
    divergence_info,
    latest_date
):

    signals = []

    def add_signal(category, name, level, message, value=None):

        signals.append({
            "trading_date": latest_date.strftime("%Y-%m-%d"),
            "signal_category": category,
            "signal_name": name,
            "signal_level": level,
            "signal_message": message,
            "signal_value": value
        })

    # --------------------------------------------------------
    # 8.1. ĐỘ RỘNG THỊ TRƯỜNG HOSE
    # --------------------------------------------------------

    row_data = breadth[
        breadth["market_scope"] == MAIN_SCOPE
    ]

    if not row_data.empty:

        row = row_data.iloc[0]

        net = safe_float(row.get("net_breadth"))
        breadth_index = safe_float(row.get("breadth_index"))
        above_ma20 = safe_float(row.get("above_ma20_pct"))

        if net < 0 and breadth_index < 0:

            add_signal(
                "ĐỘ RỘNG THỊ TRƯỜNG",
                "Độ rộng thị trường tiêu cực",
                "CAO",
                f"Net Breadth = {net:.0f}; "
                f"Breadth Index = {breadth_index:.2f}. "
                "Số cổ phiếu giảm đang chiếm ưu thế.",
                net
            )

        elif net > 0 and breadth_index > 0:

            add_signal(
                "ĐỘ RỘNG THỊ TRƯỜNG",
                "Độ rộng thị trường tích cực",
                "THẤP",
                f"Net Breadth = {net:.0f}; "
                f"Breadth Index = {breadth_index:.2f}. "
                "Số cổ phiếu tăng đang chiếm ưu thế.",
                net
            )

        else:

            add_signal(
                "ĐỘ RỘNG THỊ TRƯỜNG",
                "Độ rộng thị trường chưa rõ",
                "TRUNG BÌNH",
                "Độ rộng thị trường chưa thể hiện ưu thế rõ ràng.",
                net
            )

        if above_ma20 < MA20_WEAK_THRESHOLD:

            add_signal(
                "SỨC MẠNH GIÁ",
                "Tỷ lệ cổ phiếu trên MA20 thấp",
                "CAO",
                f"Chỉ {above_ma20:.2f}% cổ phiếu nằm trên MA20.",
                above_ma20
            )

    # --------------------------------------------------------
    # 8.2. XU HƯỚNG GIÁ HOSE
    # --------------------------------------------------------

    row_data = trend[
        trend["market_scope"] == MAIN_SCOPE
    ]

    if not row_data.empty:

        row = row_data.iloc[0]

        trend_strength = safe_float(
            row.get("trend_strength_pct")
        )

        down_pct = safe_float(
            row.get("XU HƯỚNG GIẢM_pct")
        )

        up_pct = safe_float(
            row.get("XU HƯỚNG TĂNG_pct")
        )

        if (
            trend_strength <= TREND_WEAK_THRESHOLD
            and down_pct > up_pct
        ):

            add_signal(
                "XU HƯỚNG GIÁ",
                "Xu hướng giảm chiếm ưu thế",
                "CAO",
                f"{down_pct:.2f}% cổ phiếu có xu hướng giảm, "
                f"trong khi chỉ {up_pct:.2f}% có xu hướng tăng. "
                f"Trend Strength = {trend_strength:.2f}%.",
                trend_strength
            )

        elif trend_strength > 0:

            add_signal(
                "XU HƯỚNG GIÁ",
                "Xu hướng tăng chiếm ưu thế",
                "THẤP",
                f"Trend Strength đạt {trend_strength:.2f}%.",
                trend_strength
            )

        else:

            add_signal(
                "XU HƯỚNG GIÁ",
                "Xu hướng giá nghiêng về tiêu cực",
                "TRUNG BÌNH",
                f"Trend Strength = {trend_strength:.2f}%.",
                trend_strength
            )

    # --------------------------------------------------------
    # 8.3. SỨC KHỎE NGÀNH
    # --------------------------------------------------------

    weak_sector_pct = sector_info["sector_weak_pct"]

    if pd.notna(weak_sector_pct):

        if weak_sector_pct >= SECTOR_WEAK_THRESHOLD:

            add_signal(
                "SỨC KHỎE NGÀNH",
                "Tỷ lệ ngành yếu ở mức đáng chú ý",
                "CAO",
                f"{weak_sector_pct:.2f}% ngành đủ điều kiện "
                "đang được phân loại yếu.",
                weak_sector_pct
            )

        elif weak_sector_pct >= 30:

            add_signal(
                "SỨC KHỎE NGÀNH",
                "Một bộ phận ngành đang suy yếu",
                "TRUNG BÌNH",
                f"{weak_sector_pct:.2f}% ngành đủ điều kiện "
                "đang được phân loại yếu.",
                weak_sector_pct
            )

        else:

            add_signal(
                "SỨC KHỎE NGÀNH",
                "Tỷ lệ ngành yếu ở mức thấp",
                "THẤP",
                f"{weak_sector_pct:.2f}% ngành đủ điều kiện "
                "đang được phân loại yếu.",
                weak_sector_pct
            )

    # --------------------------------------------------------
    # 8.4. PHÂN KỲ CHỈ SỐ
    # --------------------------------------------------------

    divergence_count = divergence_info["divergence_count"]
    ma20_count = divergence_info["ma20_weakening_count"]
    negative_count = divergence_info["negative_divergence_count"]
    last_alert_date = divergence_info["last_alert_date"]

    if divergence_count > 0:

        add_signal(
            "PHÂN KỲ CHỈ SỐ",
            "Xuất hiện cảnh báo phân kỳ",
            "CAO",
            f"Có {divergence_count} bản ghi cảnh báo trong phiên; "
            f"trong đó {negative_count} cảnh báo độ rộng tiêu cực "
            f"và {ma20_count} cảnh báo suy yếu MA20.",
            divergence_count
        )

    else:

        last_alert_text = (
            f"Cảnh báo gần nhất xuất hiện ngày {last_alert_date}."
            if last_alert_date
            else "Chưa có cảnh báo trong dữ liệu."
        )

        add_signal(
            "PHÂN KỲ CHỈ SỐ",
            "Không có cảnh báo mới trong phiên",
            "THẤP",
            f"Không ghi nhận cảnh báo phân kỳ hoặc suy yếu "
            f"trong ngày {latest_date.strftime('%Y-%m-%d')}. "
            f"{last_alert_text}",
            0
        )

    # --------------------------------------------------------
    # 8.5. TRẠNG THÁI THỊ TRƯỜNG
    # --------------------------------------------------------

    high_count = sum(
        s["signal_level"] == "CAO" for s in signals
    )

    medium_count = sum(
        s["signal_level"] == "TRUNG BÌNH" for s in signals
    )

    if high_count >= 3:
        market_state = "RỦI RO CAO"

    elif high_count >= 1 or medium_count >= 2:
        market_state = "THẬN TRỌNG"

    else:
        market_state = "TÍN HIỆU TÍCH CỰC / ỔN ĐỊNH"

    summary_info = {
        "market_state": market_state,
        "high_signal_count": high_count,
        "medium_signal_count": medium_count,
        "low_signal_count": len(signals) - high_count - medium_count
    }

    return pd.DataFrame(signals), summary_info


# ============================================================
# 9. LƯU KẾT QUẢ VÀO SQLITE
# ============================================================


def save_to_database(signals, summary):

    conn = get_connection()

    try:
        with conn:

            # Tạo bảng nếu chưa tồn tại
            conn.execute("""
                CREATE TABLE IF NOT EXISTS combined_market_signals (
                    trading_date TEXT,
                    signal_category TEXT,
                    signal_name TEXT,
                    signal_level TEXT,
                    signal_message TEXT,
                    signal_value REAL
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS combined_market_summary (
                    trading_date TEXT PRIMARY KEY,
                    market_state TEXT,
                    high_signal_count INTEGER,
                    medium_signal_count INTEGER,
                    low_signal_count INTEGER,
                    sector_total INTEGER,
                    sector_eligible INTEGER,
                    sector_weak INTEGER,
                    sector_weak_pct REAL,
                    sector_positive INTEGER,
                    sector_positive_pct REAL,
                    divergence_count INTEGER,
                    ma20_weakening_count INTEGER,
                    negative_divergence_count INTEGER,
                    last_alert_date TEXT,
                    ex_vingroup_net_breadth REAL,
                    ex_vingroup_breadth_index REAL,
                    ex_vingroup_above_ma20_pct REAL
                )
            """)

            # Xóa kết quả cũ của phiên đang tính
            conn.execute("""
                DELETE FROM combined_market_signals
                WHERE trading_date = ?
            """, (summary.iloc[0]["trading_date"],))

            conn.execute("""
                DELETE FROM combined_market_summary
                WHERE trading_date = ?
            """, (summary.iloc[0]["trading_date"],))

            # Lưu kết quả mới
            signals.to_sql(
                "combined_market_signals",
                conn,
                if_exists="append",
                index=False
            )

            summary.to_sql(
                "combined_market_summary",
                conn,
                if_exists="append",
                index=False
            )

        print("\nĐã lưu kết quả vào SQLite.")

    finally:
        conn.close()


# ============================================================
# 10. CHẠY TOÀN BỘ QUY TRÌNH
# ============================================================

def main():

    print("=" * 65)
    print("MARKET BREADTH RADAR VN")
    print("KẾT HỢP TÍN HIỆU THỊ TRƯỜNG")
    print("=" * 65)

    conn = get_connection()

    try:
        breadth, trend, sector, index, alerts = load_all_data(conn)

        latest_date = get_latest_date(conn)

    finally:
        conn.close()

    print(f"\nNgày phân tích: {latest_date.date()}")

    latest_breadth = get_latest_breadth(
        breadth, latest_date
    )

    latest_trend = get_latest_trend(
        trend, latest_date
    )

    # Kiểm tra ngày dữ liệu
    trend_date = latest_trend["trading_date"].max()

    if trend_date != latest_date:
        raise ValueError(
            f"Ngày dữ liệu không đồng nhất: "
            f"Breadth={latest_date}, Trend={trend_date}"
        )

    # Kiểm tra đủ hai phạm vi
    for scope in [MAIN_SCOPE, COMPARE_SCOPE]:

        if scope not in latest_breadth["market_scope"].values:
            raise ValueError(f"Thiếu dữ liệu breadth: {scope}")

        if scope not in latest_trend["market_scope"].values:
            raise ValueError(f"Thiếu dữ liệu trend: {scope}")

    sector_info = analyze_sector(
        sector, latest_date
    )

    divergence_info = analyze_divergence(
        index, alerts, latest_date
    )

    signals, summary_info = build_signals(
        latest_breadth,
        latest_trend,
        sector_info,
        divergence_info,
        latest_date
    )

    # Bổ sung số liệu đối chiếu EX_VINGROUP vào summary
    comparison = latest_breadth[
        latest_breadth["market_scope"] == COMPARE_SCOPE
    ].iloc[0]

    summary = pd.DataFrame([{
        "trading_date": latest_date.strftime("%Y-%m-%d"),
        **summary_info,
        **sector_info,
        **divergence_info,
        "ex_vingroup_net_breadth": safe_float(
            comparison.get("net_breadth")
        ),
        "ex_vingroup_breadth_index": safe_float(
            comparison.get("breadth_index")
        ),
        "ex_vingroup_above_ma20_pct": safe_float(
            comparison.get("above_ma20_pct")
        )
    }])

    save_to_database(signals, summary)

    # --------------------------------------------------------
    # IN KẾT QUẢ
    # --------------------------------------------------------

    print("\n" + "=" * 65)
    print("KẾT QUẢ TÍN HIỆU TỔNG HỢP")
    print("=" * 65)

    print(f"Ngày: {latest_date.date()}")
    print(f"Trạng thái thị trường: {summary_info['market_state']}")

    print(f"Số tín hiệu cao: {summary_info['high_signal_count']}")
    print(f"Số tín hiệu trung bình: {summary_info['medium_signal_count']}")
    print(f"Số tín hiệu thấp: {summary_info['low_signal_count']}")

    print("\nCHI TIẾT TÍN HIỆU:")

    print(
        signals[
            [
                "signal_category",
                "signal_name",
                "signal_level",
                "signal_message"
            ]
        ].to_string(index=False)
    )

    print("\nĐỐI CHIẾU EX_VINGROUP:")
    print(
        f"Net Breadth: {summary.iloc[0]['ex_vingroup_net_breadth']:.0f}"
    )
    print(
        f"Breadth Index: {summary.iloc[0]['ex_vingroup_breadth_index']:.2f}"
    )
    print(
        f"Trên MA20: {summary.iloc[0]['ex_vingroup_above_ma20_pct']:.2f}%"
    )

    print("\nHOÀN THÀNH KẾT HỢP TÍN HIỆU!")


if __name__ == "__main__":
    main()
