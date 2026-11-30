
from __future__ import annotations

import numpy as np
import pandas as pd


# ============================================================
# 1. HÀM HỖ TRỢ
# ============================================================

def safe_divide(numerator, denominator):
    """Chia an toàn, hỗ trợ cả Series và giá trị đơn."""

    if isinstance(denominator, pd.Series):
        denominator = pd.to_numeric(
            denominator,
            errors="coerce"
        ).replace(0, np.nan)
    else:
        denominator = pd.to_numeric(
            denominator,
            errors="coerce"
        )

        if pd.isna(denominator) or denominator == 0:
            denominator = np.nan

    numerator = pd.to_numeric(
        numerator,
        errors="coerce"
    )

    return numerator / denominator


def safe_percentage(numerator, denominator):
    """Tính tỷ lệ phần trăm an toàn."""
    return safe_divide(numerator, denominator) * 100


def ensure_numeric(df, columns):
    """Chuyển các cột cần thiết sang kiểu số."""
    for col in columns:
        if col in df.columns:
            df[col] = pd.to_numeric(
                df[col],
                errors="coerce"
            )

    return df


# ============================================================
# 2. XÂY DỰNG BẢNG KIỂM ĐỊNH THEO NGÀY
# ============================================================

def build_daily_validation(
    breadth: pd.DataFrame,
    index_data: pd.DataFrame,
    trend: pd.DataFrame,
    sector: pd.DataFrame
) -> pd.DataFrame:

    if breadth.empty:
        raise ValueError(
            "Không có dữ liệu độ rộng thị trường."
        )

    if index_data.empty:
        raise ValueError(
            "Không có dữ liệu VN-Index."
        )

    breadth = breadth.copy()
    index_data = index_data.copy()
    trend = trend.copy()
    sector = sector.copy()

    # --------------------------------------------------------
    # 2.1. Chuẩn hóa dữ liệu ngày
    # --------------------------------------------------------

    for df in [breadth, index_data, trend, sector]:

        if not df.empty and "trading_date" in df.columns:

            df["trading_date"] = pd.to_datetime(
                df["trading_date"],
                errors="coerce"
            )

    breadth = breadth.dropna(
        subset=["trading_date"]
    )

    index_data = index_data.dropna(
        subset=["trading_date"]
    )

    # --------------------------------------------------------
    # 2.2. Tách dữ liệu HOSE và nhóm ngoài VIC, VHM, VRE
    # --------------------------------------------------------

    hose = breadth[
        breadth["market_scope"] == "HOSE"
    ].copy()

    ex_vingroup = breadth[
        breadth["market_scope"] == "EX_VINGROUP"
    ].copy()

    if hose.empty:
        raise ValueError(
            "Không tìm thấy dữ liệu độ rộng HOSE."
        )

    hose = hose.drop_duplicates(
        "trading_date",
        keep="last"
    )

    ex_vingroup = ex_vingroup.drop_duplicates(
        "trading_date",
        keep="last"
    )

    hose = hose.rename(columns={
        "observed_stocks": "hose_observed_stocks",
        "eligible_stocks": "hose_eligible_stocks",
        "advances": "hose_advances",
        "declines": "hose_declines",
        "unchanged": "hose_unchanged",
        "net_breadth": "hose_net_breadth",
        "advance_ratio_pct": "hose_advance_ratio_pct",
        "breadth_index": "hose_breadth_index",
        "above_ma20": "hose_above_ma20",
        "ma20_eligible": "hose_ma20_eligible",
        "above_ma20_pct": "hose_above_ma20_pct",
        "above_ma50": "hose_above_ma50",
        "ma50_eligible": "hose_ma50_eligible",
        "above_ma50_pct": "hose_above_ma50_pct",
        "turnover": "hose_turnover"
    })

    ex_vingroup = ex_vingroup.rename(columns={
        "eligible_stocks": "ex_eligible_stocks",
        "advances": "ex_advances",
        "declines": "ex_declines",
        "unchanged": "ex_unchanged",
        "net_breadth": "ex_net_breadth",
        "advance_ratio_pct": "ex_advance_ratio_pct",
        "breadth_index": "ex_breadth_index",
        "above_ma20_pct": "ex_above_ma20_pct",
        "above_ma50_pct": "ex_above_ma50_pct",
        "turnover": "ex_turnover"
    })

    hose = hose.merge(
        ex_vingroup,
        on="trading_date",
        how="left",
        suffixes=("_hose", "_ex")
    )

    # --------------------------------------------------------
    # 2.3. Dữ liệu VN-Index
    # --------------------------------------------------------

    if "price_change_percentage" not in index_data.columns:
        raise ValueError(
            "Dữ liệu VN-Index thiếu cột price_change_percentage."
        )

    index_data = ensure_numeric(
        index_data,
        [
            "price_change_percentage",
            "close"
        ]
    )

    # SSI lưu tỷ lệ dưới dạng số thập phân.
    # Ví dụ: 0.003 = 0.3%.
    index_data["vnindex_return_pct"] = (
        index_data["price_change_percentage"] * 100
    )

    if "close" in index_data.columns:
        index_data = index_data.rename(
            columns={"close": "vnindex_close"}
        )
    elif "index_close" in index_data.columns:
        index_data = index_data.rename(
            columns={"index_close": "vnindex_close"}
        )
    else:
        raise ValueError(
            "Không tìm thấy cột giá đóng cửa VN-Index."
        )

    index_data = index_data[
        [
            "trading_date",
            "vnindex_close",
            "vnindex_return_pct"
        ]
    ].drop_duplicates(
        "trading_date",
        keep="last"
    )

    daily = hose.merge(
        index_data,
        on="trading_date",
        how="inner"
    )

    if daily.empty:
        raise ValueError(
            "Không có ngày giao dịch trùng nhau giữa độ rộng và VN-Index."
        )

    # --------------------------------------------------------
    # 2.4. Chuẩn hóa các cột số liệu độ rộng
    # --------------------------------------------------------

    numeric_columns = [
        "hose_observed_stocks",
        "hose_eligible_stocks",
        "hose_advances",
        "hose_declines",
        "hose_unchanged",
        "hose_net_breadth",
        "hose_advance_ratio_pct",
        "hose_breadth_index",
        "hose_ma20_eligible",
        "hose_above_ma20_pct",
        "hose_ma50_eligible",
        "hose_above_ma50_pct",
        "ex_eligible_stocks",
        "ex_net_breadth",
        "ex_breadth_index",
        "ex_above_ma20_pct",
        "ex_above_ma50_pct"
    ]

    daily = ensure_numeric(
        daily,
        numeric_columns
    )

    # --------------------------------------------------------
    # 2.5. So sánh HOSE và nhóm ngoài VIC, VHM, VRE
    # --------------------------------------------------------

    daily["breadth_index_gap"] = (
        daily["hose_breadth_index"]
        - daily["ex_breadth_index"]
    )

    daily["net_breadth_gap"] = (
        daily["hose_net_breadth"]
        - daily["ex_net_breadth"]
    )

    # --------------------------------------------------------
    # 2.6. Phân loại đồng thuận và phân kỳ
    # --------------------------------------------------------

    index_up = daily["vnindex_return_pct"] > 0
    index_down = daily["vnindex_return_pct"] < 0

    breadth_up = daily["hose_net_breadth"] > 0
    breadth_down = daily["hose_net_breadth"] < 0

    conditions = [
        index_up & breadth_down,
        index_down & breadth_up,
        index_up & breadth_up,
        index_down & breadth_down
    ]

    choices = [
        "PHÂN KỲ TIÊU CỰC",
        "PHÂN KỲ TÍCH CỰC",
        "ĐỒNG THUẬN TĂNG",
        "ĐỒNG THUẬN GIẢM"
    ]

    daily["market_confirmation"] = np.select(
        conditions,
        choices,
        default="KHÔNG CÓ PHÂN KỲ RÕ RÀNG"
    )

    # --------------------------------------------------------
    # 2.7. Dữ liệu xu hướng thị trường
    # --------------------------------------------------------

    trend_output_columns = [
        "trend_up_pct",
        "trend_down_pct",
        "trend_sideways_pct",
        "trend_transition_pct",
        "market_trend_strength_pct"
    ]

    for col in trend_output_columns:
        daily[col] = np.nan

    if not trend.empty:

        if "market_scope" in trend.columns:

            trend = trend[
                trend["market_scope"] == "HOSE"
            ].copy()

        if not trend.empty:

            trend = trend.drop_duplicates(
                "trading_date",
                keep="last"
            )

            trend_columns = [
                "trading_date",
                "XU HƯỚNG TĂNG_pct",
                "XU HƯỚNG GIẢM_pct",
                "ĐI NGANG_pct",
                "CHUYỂN TIẾP_pct",
                "trend_strength_pct"
            ]

            trend_columns = [
                col for col in trend_columns
                if col in trend.columns
            ]

            trend = trend[trend_columns].rename(
                columns={
                    "XU HƯỚNG TĂNG_pct": "trend_up_pct",
                    "XU HƯỚNG GIẢM_pct": "trend_down_pct",
                    "ĐI NGANG_pct": "trend_sideways_pct",
                    "CHUYỂN TIẾP_pct": "trend_transition_pct",
                    "trend_strength_pct": "market_trend_strength_pct"
                }
            )

            daily = daily.drop(
                columns=[
                    col for col in trend_output_columns
                    if col in daily.columns
                ]
            )

            daily = daily.merge(
                trend,
                on="trading_date",
                how="left"
            )

    daily["trend_data_available"] = (
        daily["market_trend_strength_pct"].notna()
    )

    # --------------------------------------------------------
    # 2.8. Sức khỏe ngành
    # --------------------------------------------------------

    sector_output_columns = [
        "total_sectors",
        "weak_sector_count",
        "positive_sector_count",
        "neutral_sector_count",
        "insufficient_sector_count",
        "sector_valid_count",
        "weak_sector_pct"
    ]

    for col in sector_output_columns:
        daily[col] = np.nan

    if not sector.empty:

        required_sector_columns = {
            "trading_date",
            "board",
            "icb_code",
            "sector_status"
        }

        missing = required_sector_columns - set(
            sector.columns
        )

        if missing:
            raise ValueError(
                "Dữ liệu ngành thiếu cột: "
                + ", ".join(sorted(missing))
            )

        sector = sector[
            sector["board"] == "HOSE"
        ].copy()

        # Mỗi ngành chỉ được tính một lần trong một phiên.
        sector = sector.drop_duplicates(
            ["trading_date", "icb_code"],
            keep="last"
        )

        sector["is_weak"] = (
            sector["sector_status"] == "TIÊU CỰC"
        )

        sector["is_positive"] = (
            sector["sector_status"] == "TÍCH CỰC"
        )

        sector["is_neutral"] = (
            sector["sector_status"] == "TRUNG TÍNH"
        )

        sector["is_insufficient"] = (
            sector["sector_status"] == "CHƯA ĐỦ DỮ LIỆU"
        )

        sector_summary = sector.groupby(
            "trading_date"
        ).agg(
            total_sectors=("icb_code", "nunique"),
            weak_sector_count=("is_weak", "sum"),
            positive_sector_count=("is_positive", "sum"),
            neutral_sector_count=("is_neutral", "sum"),
            insufficient_sector_count=("is_insufficient", "sum")
        ).reset_index()

        # Chỉ những ngành có trạng thái xác định mới được
        # đưa vào mẫu số tính tỷ lệ tiêu cực.
        sector_summary["sector_valid_count"] = (
            sector_summary["weak_sector_count"]
            + sector_summary["positive_sector_count"]
            + sector_summary["neutral_sector_count"]
        )

        sector_summary["weak_sector_pct"] = safe_percentage(
            sector_summary["weak_sector_count"],
            sector_summary["sector_valid_count"]
        )

        daily = daily.drop(
            columns=[
                col for col in sector_output_columns
                if col in daily.columns
            ]
        )

        daily = daily.merge(
            sector_summary,
            on="trading_date",
            how="left"
        )

    daily["sector_data_available"] = (
        daily["sector_valid_count"].fillna(0) > 0
    )

    # --------------------------------------------------------
    # 2.9. Kiểm tra tính nhất quán dữ liệu độ rộng
    # --------------------------------------------------------

    daily["hose_count_difference"] = (
        daily["hose_advances"]
        + daily["hose_declines"]
        + daily["hose_unchanged"]
        - daily["hose_eligible_stocks"]
    )

    daily["hose_calculated_breadth_index"] = safe_divide(
        daily["hose_net_breadth"],
        daily["hose_eligible_stocks"]
    ) * 100

    daily["breadth_index_difference"] = (
        daily["hose_breadth_index"]
        - daily["hose_calculated_breadth_index"]
    )

    # --------------------------------------------------------
    # 2.10. Xác định phiên hợp lệ và độ sẵn có dữ liệu
    # --------------------------------------------------------

    daily["breadth_valid"] = (
        daily["hose_eligible_stocks"].fillna(0) > 0
    )

    daily["count_consistent"] = (
        daily["hose_count_difference"] == 0
    )

    daily["breadth_index_consistent"] = (
        daily["breadth_index_difference"].abs() <= 0.1
    )

    daily["data_quality_pass"] = (
        daily["breadth_valid"]
        & daily["count_consistent"]
        & daily["breadth_index_consistent"]
    )

    daily["ma20_data_available"] = (
        daily["hose_ma20_eligible"].fillna(0) > 0
    )

    daily["ma50_data_available"] = (
        daily["hose_ma50_eligible"].fillna(0) > 0
    )

    daily = daily.sort_values(
        "trading_date"
    ).reset_index(drop=True)

    return daily


# ============================================================
# 3. TỔNG HỢP KẾT QUẢ KIỂM ĐỊNH
# ============================================================

def build_summary(daily: pd.DataFrame) -> pd.DataFrame:

    if daily.empty:
        return pd.DataFrame()

    valid_daily = daily[
        daily["breadth_valid"].fillna(False)
    ].copy()

    if valid_daily.empty:
        return pd.DataFrame()

    total_days = len(valid_daily)

    divergence_negative = (
        valid_daily["market_confirmation"]
        == "PHÂN KỲ TIÊU CỰC"
    ).sum()

    divergence_positive = (
        valid_daily["market_confirmation"]
        == "PHÂN KỲ TÍCH CỰC"
    ).sum()

    confirmation_up = (
        valid_daily["market_confirmation"]
        == "ĐỒNG THUẬN TĂNG"
    ).sum()

    confirmation_down = (
        valid_daily["market_confirmation"]
        == "ĐỒNG THUẬN GIẢM"
    ).sum()

    quality_pass = valid_daily[
        "data_quality_pass"
    ].fillna(False).sum()

    metrics = []

    def add(group, name, value, unit, description):

        if isinstance(value, np.generic):
            value = value.item()

        metrics.append({
            "metric_group": group,
            "metric_name": name,
            "metric_value": value,
            "unit": unit,
            "description": description
        })

    # --------------------------------------------------------
    # ĐỘ RỘNG HOSE
    # --------------------------------------------------------

    add(
        "ĐỘ RỘNG HOSE",
        "Tổng số phiên có dữ liệu",
        len(daily),
        "phiên",
        "Tổng số phiên có dữ liệu lịch sử."
    )

    add(
        "ĐỘ RỘNG HOSE",
        "Số phiên đủ điều kiện kiểm định",
        total_days,
        "phiên",
        "Số phiên có cổ phiếu đủ điều kiện tính độ rộng."
    )

    add(
        "ĐỘ RỘNG HOSE",
        "Số phiên thiếu dữ liệu độ rộng",
        int((~daily["breadth_valid"].fillna(False)).sum()),
        "phiên",
        "Số phiên không có cổ phiếu đủ điều kiện tính độ rộng."
    )

    add(
        "ĐỘ RỘNG HOSE",
        "Tỷ lệ cổ phiếu tăng trung bình",
        valid_daily["hose_advance_ratio_pct"].mean(),
        "%",
        "Tỷ lệ cổ phiếu tăng giá trung bình."
    )

    add(
        "ĐỘ RỘNG HOSE",
        "Tỷ lệ cổ phiếu trên MA20 trung bình",
        valid_daily["hose_above_ma20_pct"].mean(),
        "%",
        "Tỷ lệ cổ phiếu có giá trên MA20."
    )

    add(
        "ĐỘ RỘNG HOSE",
        "Tỷ lệ cổ phiếu trên MA50 trung bình",
        valid_daily["hose_above_ma50_pct"].mean(),
        "%",
        "Tỷ lệ cổ phiếu có giá trên MA50."
    )

    # --------------------------------------------------------
    # PHÂN KỲ VÀ ĐỒNG THUẬN
    # --------------------------------------------------------

    add(
        "PHÂN KỲ",
        "Số phiên phân kỳ tiêu cực",
        int(divergence_negative),
        "phiên",
        "VN-Index tăng nhưng Net Breadth HOSE âm."
    )

    add(
        "PHÂN KỲ",
        "Tỷ lệ phiên phân kỳ tiêu cực",
        divergence_negative / total_days * 100,
        "%",
        "Tỷ trọng phiên phân kỳ tiêu cực trên số phiên hợp lệ."
    )

    add(
        "PHÂN KỲ",
        "Số phiên phân kỳ tích cực",
        int(divergence_positive),
        "phiên",
        "VN-Index giảm nhưng Net Breadth HOSE dương."
    )

    add(
        "PHÂN KỲ",
        "Tỷ lệ phiên phân kỳ tích cực",
        divergence_positive / total_days * 100,
        "%",
        "Tỷ trọng phiên phân kỳ tích cực trên số phiên hợp lệ."
    )

    add(
        "PHÂN KỲ",
        "Số phiên đồng thuận tăng",
        int(confirmation_up),
        "phiên",
        "VN-Index tăng và Net Breadth HOSE dương."
    )

    add(
        "PHÂN KỲ",
        "Số phiên đồng thuận giảm",
        int(confirmation_down),
        "phiên",
        "VN-Index giảm và Net Breadth HOSE âm."
    )

    # --------------------------------------------------------
    # SO SÁNH PHẠM VI
    # --------------------------------------------------------

    add(
        "SO SÁNH PHẠM VI",
        "Chênh lệch Breadth Index trung bình",
        valid_daily["breadth_index_gap"].mean(),
        "điểm",
        "Chênh lệch giữa HOSE và nhóm ngoài VIC, VHM, VRE."
    )

    add(
        "SO SÁNH PHẠM VI",
        "Chênh lệch Net Breadth trung bình",
        valid_daily["net_breadth_gap"].mean(),
        "mã",
        "Chênh lệch Net Breadth giữa hai phạm vi."
    )

    # --------------------------------------------------------
    # XU HƯỚNG
    # --------------------------------------------------------

    add(
        "XU HƯỚNG",
        "Tỷ lệ phiên có dữ liệu xu hướng",
        valid_daily["trend_data_available"].mean() * 100,
        "%",
        "Tỷ lệ phiên có dữ liệu sức mạnh xu hướng."
    )

    for col, name, description in [
        (
            "trend_up_pct",
            "Tỷ lệ xu hướng tăng trung bình",
            "Tỷ lệ cổ phiếu thuộc trạng thái xu hướng tăng."
        ),
        (
            "trend_down_pct",
            "Tỷ lệ xu hướng giảm trung bình",
            "Tỷ lệ cổ phiếu thuộc trạng thái xu hướng giảm."
        ),
        (
            "market_trend_strength_pct",
            "Sức mạnh xu hướng trung bình",
            "Chỉ tiêu tổng hợp sức mạnh xu hướng thị trường."
        )
    ]:

        add(
            "XU HƯỚNG",
            name,
            valid_daily[col].mean(),
            "%",
            description
        )

    # --------------------------------------------------------
    # SỨC KHỎE NGÀNH
    # --------------------------------------------------------

    sector_valid = valid_daily[
        valid_daily["sector_data_available"].fillna(False)
    ].copy()

    add(
        "SỨC KHỎE NGÀNH",
        "Số phiên có dữ liệu ngành",
        len(sector_valid),
        "phiên",
        "Số phiên có ít nhất một ngành đủ dữ liệu."
    )

    add(
        "SỨC KHỎE NGÀNH",
        "Tỷ lệ phiên có dữ liệu ngành",
        len(sector_valid) / total_days * 100,
        "%",
        "Tỷ lệ phiên có ít nhất một ngành đủ dữ liệu."
    )

    if not sector_valid.empty:

        add(
            "SỨC KHỎE NGÀNH",
            "Số ngành tiêu cực trung bình",
            sector_valid["weak_sector_count"].mean(),
            "ngành",
            "Số ngành có trạng thái TIÊU CỰC."
        )

        add(
            "SỨC KHỎE NGÀNH",
            "Số ngành tích cực trung bình",
            sector_valid["positive_sector_count"].mean(),
            "ngành",
            "Số ngành có trạng thái TÍCH CỰC."
        )

        add(
            "SỨC KHỎE NGÀNH",
            "Số ngành trung tính trung bình",
            sector_valid["neutral_sector_count"].mean(),
            "ngành",
            "Số ngành có trạng thái TRUNG TÍNH."
        )

        total_valid_sectors = (
            sector_valid["sector_valid_count"].sum()
        )

        total_weak_sectors = (
            sector_valid["weak_sector_count"].sum()
        )

        add(
            "SỨC KHỎE NGÀNH",
            "Tỷ lệ ngành tiêu cực",
            safe_percentage(
                total_weak_sectors,
                total_valid_sectors
            ),
            "%",
            "Tỷ trọng ngành TIÊU CỰC trên tổng lượt ngành đủ dữ liệu."
        )

    # --------------------------------------------------------
    # CHẤT LƯỢNG DỮ LIỆU
    # --------------------------------------------------------

    add(
        "CHẤT LƯỢNG DỮ LIỆU",
        "Số phiên đạt kiểm tra dữ liệu",
        int(quality_pass),
        "phiên",
        "Số phiên đạt kiểm tra số lượng cổ phiếu và Breadth Index."
    )

    add(
        "CHẤT LƯỢNG DỮ LIỆU",
        "Tỷ lệ phiên đạt kiểm tra dữ liệu",
        quality_pass / total_days * 100,
        "%",
        "Tỷ lệ phiên hợp lệ vượt qua các phép kiểm tra nhất quán."
    )

    add(
        "CHẤT LƯỢNG DỮ LIỆU",
        "Số phiên có dữ liệu MA20",
        int(valid_daily["ma20_data_available"].sum()),
        "phiên",
        "Số phiên có đủ dữ liệu tính tỷ lệ cổ phiếu trên MA20."
    )

    add(
        "CHẤT LƯỢNG DỮ LIỆU",
        "Số phiên có dữ liệu MA50",
        int(valid_daily["ma50_data_available"].sum()),
        "phiên",
        "Số phiên có đủ dữ liệu tính tỷ lệ cổ phiếu trên MA50."
    )

    result = pd.DataFrame(metrics)

    result.insert(
        0,
        "latest_date",
        daily["trading_date"].max()
    )

    return result


# ============================================================
# 4. TRÍCH XUẤT CÁC PHIÊN PHÂN KỲ
# ============================================================

def build_cases(daily: pd.DataFrame) -> pd.DataFrame:

    if daily.empty:
        return pd.DataFrame()

    cases = daily[
        daily["breadth_valid"].fillna(False)
        & daily["market_confirmation"].isin([
            "PHÂN KỲ TIÊU CỰC",
            "PHÂN KỲ TÍCH CỰC"
        ])
    ].copy()

    if cases.empty:
        return pd.DataFrame()

    cases["case_description"] = np.where(
        cases["market_confirmation"] == "PHÂN KỲ TIÊU CỰC",
        "VN-Index tăng nhưng độ rộng HOSE tiêu cực.",
        "VN-Index giảm nhưng độ rộng HOSE tích cực."
    )

    columns = [
        "trading_date",
        "vnindex_close",
        "vnindex_return_pct",
        "hose_net_breadth",
        "hose_breadth_index",
        "hose_advance_ratio_pct",
        "hose_above_ma20_pct",
        "ex_net_breadth",
        "ex_breadth_index",
        "breadth_index_gap",
        "market_confirmation",
        "case_description"
    ]

    columns = [
        col for col in columns
        if col in cases.columns
    ]

    return cases[columns].sort_values(
        "trading_date"
    ).reset_index(drop=True)
