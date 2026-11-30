
import os
import time
from src.ssi_client import SSIClient

# Tạo thư mục data nếu chưa tồn tại
os.makedirs("data", exist_ok=True)

client = SSIClient()

# Chỉ thu thập hai chỉ số còn thiếu
indexes = ["HNXINDEX", "UPCOMINDEX"]

for index in indexes:

    print("\n" + "=" * 50)
    print(f"BẮT ĐẦU THU THẬP {index}")
    print("=" * 50)

    df = client.get_index_history(
        index=index,
        from_date="2021/10/01",
        to_date="2026/11/20",
        page_size=100
    )

    if df is None or df.empty:
        print(f"Không thu thập được dữ liệu {index}.")
        continue

    # Sắp xếp theo ngày
    df = df.sort_values(
        "tradingDate"
    ).reset_index(drop=True)

    # Lưu CSV riêng cho từng chỉ số
    output_path = f"data/{index.lower()}_history.csv"

    df.to_csv(
        output_path,
        index=False,
        encoding="utf-8-sig"
    )

    print("\n========== KẾT QUẢ ==========")
    print("Chỉ số:", index)
    print("Số phiên:", len(df))
    print("Ngày đầu:", df["tradingDate"].min())
    print("Ngày cuối:", df["tradingDate"].max())
    print("Số ngày trùng:", df.duplicated(
        subset=["symbol", "tradingDate"]
    ).sum())
    print("File:", output_path)

    # Nghỉ giữa hai chỉ số để hạn chế lỗi 429
    time.sleep(5)

print("\nĐÃ HOÀN TẤT THU THẬP CÁC CHỈ SỐ.")
