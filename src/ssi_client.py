
import requests
import json
import pandas as pd
import time
from config.settings import SSI_API_KEY, SSI_API_SECRET


class SSIClient:

    BASE_URL = "https://api.ssi.com.vn/api/v3"

    def __init__(self):
        self.access_token = None
        self.refresh_token = None

    # 1. Xác thực và lấy Access Token
    def get_access_token(self):

        url = f"{self.BASE_URL}/auth/token"

        payload = {
            "apiKey": SSI_API_KEY,
            "apiSecret": SSI_API_SECRET
        }

        try:
            response = requests.post(
                url,
                json=payload,
                timeout=30
            )

            response.raise_for_status()
            result = response.json()

            self.access_token = result.get("accessToken")
            self.refresh_token = result.get("refreshToken")

            if not self.access_token:
                print("Không tìm thấy Access Token.")
                print("Phản hồi SSI:", result)
                return None

            print("Xác thực SSI V3 thành công!")
            return self.access_token

        except requests.exceptions.RequestException as error:
            print("Lỗi xác thực SSI:", error)
            return None


    def get_index_list(self):
        """Lấy danh sách chỉ số từ SSI API V3."""
        if not self.access_token:
            if not self.get_access_token():
                return None

        url = f"{self.BASE_URL}/data/indexList"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.access_token}"
        }

        try:
            response = requests.get(
                url,
                headers=headers,
                timeout=30
            )
            response.raise_for_status()

            result = response.json()
            print("Lấy danh sách chỉ số thành công!")
            return result

        except requests.exceptions.RequestException as error:
            print("Lỗi lấy danh sách chỉ số:", error)
            if error.response is not None:
                print("Chi tiết:", error.response.text)
            return None


    
    def get_index_history(
        self,
        index,
        from_date,
        to_date,
        page_size=100
    ):
        """Lấy lịch sử chỉ số theo từng quý để hạn chế lỗi phân trang."""

        from datetime import datetime, timedelta
        import time

        if not self.access_token:
            if not self.get_access_token():
                return None

        url = f"{self.BASE_URL}/data/securitiesSummary"

        start = datetime.strptime(from_date, "%Y/%m/%d").date()
        end = datetime.strptime(to_date, "%Y/%m/%d").date()

        all_data = []
        current = start

        while current <= end:

            # Xác định ngày cuối quý
            quarter = (current.month - 1) // 3
            end_month = quarter * 3 + 3

            if end_month == 12:
                next_quarter = datetime(
                    current.year + 1, 1, 1
                ).date()
            else:
                next_quarter = datetime(
                    current.year, end_month + 1, 1
                ).date()

            chunk_end = min(
                next_quarter - timedelta(days=1),
                end
            )

            print(
                f"\nĐang lấy {index}: "
                f"{current} đến {chunk_end}"
            )

            page_index = 1

            while True:
                params = {
                    "index": index,
                    "from": current.strftime("%Y/%m/%d"),
                    "to": chunk_end.strftime("%Y/%m/%d"),
                    "pageIndex": page_index,
                    "pageSize": page_size
                }

                success = False

                for attempt in range(5):

                    headers = {
                        "Content-Type": "application/json",
                        "Authorization": f"Bearer {self.access_token}"
                    }

                    response = requests.get(
                        url,
                        headers=headers,
                        params=params,
                        timeout=30
                    )

                    if response.status_code == 401:
                        self.access_token = None

                        if not self.get_access_token():
                            return None

                        continue

                    if response.status_code == 429:
                        wait_time = min(
                            5 * (2 ** attempt),
                            60
                        )

                        print(
                            f"SSI giới hạn truy cập. "
                            f"Chờ {wait_time} giây..."
                        )

                        time.sleep(wait_time)
                        continue

                    response.raise_for_status()

                    result = response.json()
                    data = result.get("data", [])

                    print(
                        f"Trang {page_index}: "
                        f"{len(data)} dòng | "
                        f"pagesCount={result.get('pagesCount')}"
                    )

                    success = True
                    break

                if not success:
                    print(
                        f"Lỗi tại khoảng {current} "
                        f"đến {chunk_end}"
                    )
                    return None

                if not data:
                    break

                all_data.extend(data)

                if page_index >= result.get("pagesCount", 1):
                    break

                page_index += 1
                time.sleep(1.5)

            current = next_quarter
            time.sleep(1.5)

        if not all_data:
            print(f"{index}: Không có dữ liệu.")
            return None

        df = pd.DataFrame(all_data)

        df["tradingDate"] = pd.to_datetime(
            df["tradingDate"],
            format="%Y/%m/%d",
            errors="coerce"
        )

        before = len(df)

        df = df.drop_duplicates(
            subset=["symbol", "tradingDate"]
        )

        df = df.sort_values(
            "tradingDate"
        ).reset_index(drop=True)

        print("\n========== KẾT QUẢ THU THẬP ==========")
        print("Tổng dòng tải về:", before)
        print("Số phiên duy nhất:", len(df))
        print("Số dòng trùng:", before - len(df))
        print("Từ ngày:", df["tradingDate"].min())
        print("Đến ngày:", df["tradingDate"].max())

        return df

    def get_index_summary(
        self,
        board=None,
        index=None,
        trading_date=None
    ):
        """
        Lấy thông tin tổng hợp chỉ số hoặc độ rộng thị trường
        từ SSI FastConnect API V3.
        """

        if bool(board) == bool(index):
            raise ValueError(
                "Chỉ được truyền một trong hai: board hoặc index."
            )

        if not getattr(self, "access_token", None):
            raise RuntimeError(
                "Chưa có access token. Hãy xác thực SSI API trước."
            )

        params = {}

        if board:
            params["board"] = board.upper()

        if index:
            params["index"] = index.upper()

        if trading_date:
            if hasattr(trading_date, "strftime"):
                trading_date = trading_date.strftime("%Y/%m/%d")

            params["tradingDate"] = trading_date

        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json"
        }

        url = f"{self.BASE_URL}/data/indexSummary"

        response = requests.get(
            url,
            headers=headers,
            params=params,
            timeout=30
        )

        if response.status_code != 200:
            raise RuntimeError(
                f"SSI API lỗi {response.status_code}: "
                f"{response.text[:500]}"
            )

        result = response.json()

        if isinstance(result, dict):
            data = result.get("data", [])
        else:
            data = result

        if not data:
            return pd.DataFrame()

        return pd.DataFrame(data)

    def get_ohlc(
        self,
        symbol,
        from_date,
        to_date,
        timeframe="1d",
        page_size=100
    ):
        """
        Lấy dữ liệu OHLC từ SSI API V3.

        - Tự xác thực nếu chưa có token.
        - Tự cấp lại token khi gặp lỗi 401.
        - Tự chờ và thử lại khi gặp lỗi 429.
        - Thử lại khi gặp lỗi mạng hoặc máy chủ.
        """

        if not self.access_token:
            if not self.get_access_token():
                return None

        url = f"{self.BASE_URL}/data/ohlc"

        all_data = []
        page_index = 1

        MAX_RETRIES = 5

        while True:

            params = {
                "symbol": symbol,
                "from": f"{from_date} 00:00:00",
                "to": f"{to_date} 23:59:59",
                "timeFrame": timeframe,
                "pageIndex": page_index,
                "pageSize": page_size
            }

            success = False
            auth_refreshed = False

            for attempt in range(MAX_RETRIES):

                headers = {
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self.access_token}"
                }

                try:
                    response = requests.get(
                        url,
                        headers=headers,
                        params=params,
                        timeout=30
                    )

                    # ============================================
                    # 1. TOKEN HẾT HẠN
                    # ============================================

                    if response.status_code == 401:

                        if auth_refreshed:
                            raise RuntimeError(
                                f"{symbol}: SSI tiếp tục trả lỗi 401 "
                                "sau khi xác thực lại."
                            )

                        print(
                            f"{symbol}: Token hết hạn. "
                            "Đang xác thực lại..."
                        )

                        self.access_token = None

                        if not self.get_access_token():
                            raise RuntimeError(
                                f"{symbol}: Không thể cấp Access Token mới."
                            )

                        auth_refreshed = True
                        continue

                    # ============================================
                    # 2. SSI GIỚI HẠN TRUY CẬP - HTTP 429
                    # ============================================

                    if response.status_code == 429:

                        retry_after = response.headers.get("Retry-After")

                        if retry_after:
                            try:
                                wait_time = float(retry_after)
                            except (ValueError, TypeError):
                                wait_time = 2 ** (attempt + 1)
                        else:
                            wait_time = 2 ** (attempt + 1)

                        wait_time = min(wait_time, 60)

                        print(
                            f"{symbol}: SSI giới hạn truy cập. "
                            f"Chờ {wait_time:.0f} giây "
                            f"(lần thử {attempt + 1}/{MAX_RETRIES})..."
                        )

                        time.sleep(wait_time)
                        continue

                    # ============================================
                    # 3. LỖI MÁY CHỦ TẠM THỜI
                    # ============================================

                    if response.status_code in (500, 502, 503, 504):

                        wait_time = min(
                            2 ** (attempt + 1),
                            30
                        )

                        print(
                            f"{symbol}: SSI lỗi máy chủ "
                            f"{response.status_code}. "
                            f"Thử lại sau {wait_time} giây..."
                        )

                        time.sleep(wait_time)
                        continue

                    response.raise_for_status()

                    result = response.json()
                    data = result.get("data", [])

                    if not isinstance(data, list):
                        raise RuntimeError(
                            f"{symbol}: Dữ liệu SSI trả về không hợp lệ."
                        )

                    all_data.extend(data)

                    print(
                        f"{symbol} - Trang {page_index}: "
                        f"{len(data)} bản ghi"
                    )

                    success = True
                    break

                except requests.exceptions.RequestException as error:

                    if attempt == MAX_RETRIES - 1:
                        print(
                            f"{symbol}: Không thể tải dữ liệu "
                            f"sau {MAX_RETRIES} lần thử: {error}"
                        )
                        return None

                    wait_time = min(
                        2 ** (attempt + 1),
                        30
                    )

                    print(
                        f"{symbol}: Lỗi kết nối. "
                        f"Thử lại sau {wait_time} giây..."
                    )

                    time.sleep(wait_time)

            if not success:
                print(
                    f"{symbol}: Không thể tải trang {page_index}."
                )
                return None

            # ================================================
            # 4. KIỂM TRA PHÂN TRANG
            # ================================================

            if not data:
                break

            pages_count = result.get("pagesCount")

            if pages_count is not None:
                if page_index >= int(pages_count):
                    break
            elif len(data) < page_size:
                break

            page_index += 1

        # ================================================
        # 5. CHUYỂN SANG DATAFRAME
        # ================================================

        if not all_data:
            print(f"{symbol}: Không có dữ liệu mới.")
            return None

        df = pd.DataFrame(all_data)

        if "symbol" not in df.columns or "tradingDate" not in df.columns:
            raise RuntimeError(
                f"{symbol}: SSI thiếu cột symbol hoặc tradingDate."
            )

        df = df.drop_duplicates(
            subset=["symbol", "tradingDate"]
        )

        return df

    # 2. Lấy danh sách chứng khoán theo sàn
    def get_securities(self, board):

        if not self.access_token:
            print("Chưa có Access Token. Đang xác thực...")

            if not self.get_access_token():
                return None

        allowed_boards = ["HOSE", "HNX", "UPCOM"]

        board = board.upper()

        if board not in allowed_boards:
            print("Sàn không hợp lệ:", board)
            return None

        url = f"{self.BASE_URL}/data/securitiesByBoard"

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.access_token}"
        }

        params = {
            "board": board
        }

        try:
            response = requests.get(
                url,
                headers=headers,
                params=params,
                timeout=30
            )

            response.raise_for_status()

            result = response.json()

            if not isinstance(result, list):
                print("Định dạng dữ liệu SSI không như mong đợi:")
                print(json.dumps(
                    result,
                    ensure_ascii=False,
                    indent=4
                ))
                return None

            print(f"Lấy dữ liệu {board} thành công!")
            print(f"Tổng số mã nhận được: {len(result)}")

            return result

        except requests.exceptions.RequestException as error:
            print("Lỗi lấy danh sách chứng khoán:", error)

            if error.response is not None:
                print("Chi tiết:", error.response.text)

            return None



if __name__ == "__main__":

    client = SSIClient()

    # Danh sách các sàn cần lấy dữ liệu
    boards = ["HOSE", "HNX", "UPCOM"]

    all_securities = []

    # Lấy dữ liệu từng sàn
    for board in boards:

        securities = client.get_securities(board)

        if securities:
            all_securities.extend(securities)

    print("\n========== TỔNG HỢP THỊ TRƯỜNG ==========")

    print("Tổng số bản ghi:", len(all_securities))

    # Thống kê số lượng theo sàn
    for board in boards:

        count = sum(
            1 for stock in all_securities
            if stock.get("board") == board
        )

        print(f"{board}: {count} mã")

    # Chuyển dữ liệu thành DataFrame
    import pandas as pd

    df = pd.DataFrame(all_securities)

    # Kiểm tra dữ liệu
    print("\n========== 10 MÃ ĐẦU TIÊN ==========")

    print(
        df[
            ["symbol", "symbolNameVi", "board", "icbCode", "icbName"]
        ].head(10).to_string(index=False)
    )

    # Kiểm tra mã trùng
    print("\nSố mã trùng:", df["symbol"].duplicated().sum())

    # Lưu danh sách chứng khoán
    from pathlib import Path

    output_dir = Path("data")
    output_dir.mkdir(exist_ok=True)

    output_file = output_dir / "securities_list.csv"

    df.to_csv(
        output_file,
        index=False,
        encoding="utf-8-sig"
    )

    print("\nĐã lưu danh sách tại:", output_file)
    