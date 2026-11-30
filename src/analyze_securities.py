
import pandas as pd
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

file_path = BASE_DIR / "data" / "securities_list.csv"

df = pd.read_csv(file_path, dtype=str)

print("========== TỔNG QUAN ==========")

print("Tổng số bản ghi:", len(df))

print("\n========== PHÂN LOẠI THEO SÀN ==========")

print(df["board"].value_counts(dropna=False))

print("\n========== PHÂN LOẠI THEO STOCK TYPE ==========")

print(df["stockType"].value_counts(dropna=False))

print("\n========== PHÂN LOẠI THEO MÃ CHỨNG KHOÁN ==========")

print(df["symbol"].head(20).to_string(index=False))

print("\n========== CÁC MÃ CÓ TÊN CHỨNG KHOÁN ==========")

print(
    df[
        ["symbol", "symbolNameVi", "board", "icbCode", "icbName", "stockType"]
    ].head(30).to_string(index=False)
)

print("\n========== KIỂM TRA DỮ LIỆU THIẾU ==========")

print(df.isnull().sum())
