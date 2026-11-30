
import pandas as pd
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
file_path = BASE_DIR / "data" / "stock_candidates.csv"

df = pd.read_csv(file_path, dtype=str).fillna("")

print("========== THỐNG KÊ MÃ ỨNG VIÊN ==========")
print("Tổng số mã:", len(df))

# Kiểm tra cấu trúc mã chứng khoán và tên
print("\n========== MÃ CÓ TÊN ĐÁNG NGHI VẤN ==========")

keywords = [
    "chứng quyền",
    "trái phiếu",
    "quyền mua",
    "chứng chỉ quỹ",
    "chứng chỉ lưu ký",
    "ETF",
    "warrant",
    "bond"
]

pattern = "|".join(keywords)

mask = df["symbolNameVi"].str.contains(
    pattern,
    case=False,
    regex=True,
    na=False
)

suspects = df.loc[
    mask,
    ["symbol", "symbolNameVi", "board", "icbCode", "icbName"]
]

print("Số mã cần kiểm tra:", len(suspects))
print(suspects.to_string(index=False))

# Kiểm tra các mã có dạng thường gặp của chứng quyền
cw_mask = df["symbol"].str.match(r"^[A-Z]{2,5}\d{2,}$", na=False)

print("\n========== MÃ CÓ CẤU TRÚC CẦN ĐỐI CHIẾU ==========")
print("Số mã khớp mẫu:", cw_mask.sum())
print(
    df.loc[cw_mask, ["symbol", "symbolNameVi", "board"]]
    .head(50)
    .to_string(index=False)
)
