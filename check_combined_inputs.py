
import pandas as pd
from pathlib import Path

files = [
    "data/sector_ranking_latest.csv",
    "data/divergence_alerts.csv"
]

for file in files:
    print("\n" + "=" * 70)
    print("FILE:", file)
    print("=" * 70)

    path = Path(file)

    if not path.exists():
        print("KHONG TIM THAY FILE!")
        continue

    df = pd.read_csv(path)

    print("\nSO DONG:", len(df))

    print("\nCAC COT:")
    print(df.columns.tolist())

    print("\n5 DONG CUOI:")
    print(df.tail(5).to_string(index=False))

    print("\nTHONG KE CAC GIA TRI TRANG THAI:")

    for col in [
        "sector_signal",
        "sector_status",
        "trend_status",
        "signal_name",
        "signal_category"
    ]:
        if col in df.columns:
            print(f"\n{col}:")
            print(df[col].value_counts(dropna=False).to_string())
