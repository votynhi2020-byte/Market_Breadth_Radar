
import pandas as pd
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

input_file = BASE_DIR / "data" / "securities_list.csv"
output_file = BASE_DIR / "data" / "stock_candidates.csv"
excluded_file = BASE_DIR / "data" / "excluded_securities.csv"

df = pd.read_csv(input_file, dtype=str)

# Chuẩn hóa dữ liệu
df["symbolNameVi"] = df["symbolNameVi"].fillna("").str.strip()
df["icbCode"] = df["icbCode"].fillna("").str.strip()
df["icbName"] = df["icbName"].fillna("").str.strip()

# Nhận diện nhóm quỹ đầu tư
fund_mask = (
    df["icbCode"].eq("8985")
    | df["symbolNameVi"].str.contains(
        r"quỹ ETF|quỹ đầu tư",
        case=False,
        regex=True,
        na=False
    )
)

# Tách danh sách
excluded = df[fund_mask].copy()
candidates = df[~fund_mask].copy()

# Ghi rõ lý do loại
excluded["exclusion_reason"] = "Quỹ đầu tư / ETF"

# Lưu file
candidates.to_csv(output_file, index=False, encoding="utf-8-sig")
excluded.to_csv(excluded_file, index=False, encoding="utf-8-sig")

print("========== KẾT QUẢ PHÂN LOẠI ==========")
print(f"Tổng số chứng khoán ban đầu: {len(df)}")
print(f"Số mã thuộc nhóm quỹ đầu tư: {len(excluded)}")
print(f"Số mã ứng viên còn lại: {len(candidates)}")

print("\nPhân bổ ứng viên theo sàn:")
print(candidates["board"].value_counts())

print("\nDanh sách mã bị loại:")
print(excluded[["symbol", "symbolNameVi", "icbCode"]].to_string(index=False))

print(f"\nĐã lưu danh sách ứng viên: {output_file}")
print(f"Đã lưu danh sách loại trừ: {excluded_file}")
