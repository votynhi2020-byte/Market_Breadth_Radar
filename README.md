# MARKET BREADTH RADAR VIETNAM
### Hệ thống phân tích độ rộng và sức mạnh thị trường chứng khoán Việt Nam

# HƯỚNG DẪN CÀI ĐẶT VÀ SỬ DỤNG

Tài liệu này hướng dẫn từng bước cách tải mã nguồn, thiết lập môi trường Python, cài đặt thư viện, cấu hình kết nối SSI FastConnect API V3 và khởi chạy ứng dụng Market Breadth Radar Vietnam trên hệ điều hành Windows.

## 1. Giới thiệu dự án

Market Breadth Radar Vietnam là ứng dụng phân tích thị trường chứng khoán được xây dựng bằng Python và Streamlit. Hệ thống sử dụng dữ liệu từ SSI FastConnect API V3 để phân tích độ rộng thị trường, xu hướng giá cổ phiếu, sức khỏe ngành và các tín hiệu phân kỳ giữa VN-Index với độ rộng thị trường.

Ứng dụng hỗ trợ nhà đầu tư đánh giá mức độ tham gia của các cổ phiếu vào diễn biến chung của thị trường, đồng thời so sánh toàn bộ cổ phiếu HOSE với nhóm cổ phiếu ngoài VIC, VHM và VRE.

## 2. Yêu cầu trước khi cài đặt

Trước khi bắt đầu, máy tính cần có:

| Thành phần | Yêu cầu |
|---|---|
| Hệ điều hành | Windows 10 hoặc Windows 11 |
| Python | Python 3.12.x |
| Git | Phiên bản mới nhất |
| Trình soạn thảo mã nguồn | Visual Studio Code (khuyến nghị) |
| Kết nối Internet | Cần thiết để tải mã nguồn và kết nối API |
| Tài khoản API | Thông tin xác thực SSI FastConnect API V3 |

**Các phần mềm cần cài đặt:**

**Bước 1. Cài đặt Python**
Tải phiên bản Python 3.12.x dành cho Windows.
Kiểm tra Python bằng cách mở PowerShell và chạy:

```powershell
python --version
```
Kết quả mong đợi:

```text
Python 3.12.x
```

Nếu máy tính không nhận lệnh `python`, thử:

```powershell
py -3.12 --version
```

## 3. Tải mã nguồn dự án về máy tính

Nếu đây là lần đầu tải dự án về máy, sử dụng lệnh `git clone`:

```powershell
git clone <GITHUB_REPOSITORY_URL>
```

Thay `<GITHUB_REPOSITORY_URL>` bằng địa chỉ GitHub thực tế của dự án.

Nếu máy tính đã có thư mục dự án và muốn lấy phiên bản mã nguồn mới nhất, sử dụng:

```powershell
cd Market_Breadth_Radar
git pull
```

## 4. Mở dự án bằng Visual Studio Code

Sau khi tải mã nguồn thành công, di chuyển vào thư mục dự án:

```powershell
cd Market_Breadth_Radar
```

## 5. Tạo môi trường ảo Python

Môi trường ảo giúp quản lý các thư viện riêng cho dự án, tránh ảnh hưởng đến những chương trình Python khác trên máy tính.

Tại Terminal của Visual Studio Code, chạy:

```powershell
python -m venv .venv
```

Sau khi tạo thành công, thư mục `.venv` sẽ xuất hiện trong thư mục dự án.

Tiếp theo, kích hoạt môi trường ảo:

```powershell
.\.venv\Scripts\Activate.ps1
```

Nếu kích hoạt thành công, tên môi trường `(.venv)` sẽ xuất hiện ở đầu dòng lệnh.

**Trường hợp PowerShell không cho phép chạy tập lệnh:**


## 6. Cài đặt các thư viện cần thiết

Khi môi trường ảo đã được kích hoạt, cập nhật pip:

```powershell
python -m pip install --upgrade pip
```

Chạy lệnh:

```powershell
pip install -r requirements.txt
```

## 7. Cấu hình kết nối SSI FastConnect API V3

Hệ thống sử dụng SSI FastConnect API V3 để lấy dữ liệu chứng khoán. Do đó, người sử dụng cần chuẩn bị thông tin xác thực API hợp lệ theo quyền truy cập được SSI cấp.

Tạo file .env ở thư mục gốc gổm nội dung sau: 
SSI_API_KEY=" API_KEY SSI của bạn"
SSI_API_SECRET= :API_SECRET của bạn"

## 8. Chuẩn bị cơ sở dữ liệu

Dự án sử dụng SQLite để lưu trữ dữ liệu lịch sử và kết quả phân tích.

Cơ sở dữ liệu được lưu tại:

```text
data/market_data.db
```

**Trường hợp đã có cơ sở dữ liệu đi kèm dự án:**

Kiểm tra thư mục `data` và bảo đảm tệp `market_data.db` đã có mặt.

**Trường hợp chưa có cơ sở dữ liệu:**

Cần thực hiện quy trình khởi tạo và thu thập dữ liệu theo các mô-đun của dự án. Chương trình cần kết nối được với SSI API để lấy danh sách chứng khoán và dữ liệu lịch sử trước khi có thể hiển thị đầy đủ các kết quả phân tích.

Không tự tạo một tệp SQLite rỗng rồi xem đó là cơ sở dữ liệu đã sẵn sàng, vì các bảng và dữ liệu cần thiết phải được khởi tạo theo cấu trúc mà chương trình sử dụng.

## 9. Khởi chạy ứng dụng

Sau khi hoàn tất các bước cài đặt, cấu hình API và chuẩn bị cơ sở dữ liệu, bảo đảm Terminal vẫn đang ở thư mục gốc dự án và môi trường ảo đã được kích hoạt.

Chạy lệnh:

```powershell
streamlit run app.py
```

Nếu chương trình khởi chạy thành công, Terminal sẽ hiển thị địa chỉ truy cập ứng dụng, thông thường là:

```text
Local URL: http://localhost:8501
```

Mở trình duyệt và truy cập:

http://localhost:8501

Giao diện Market Breadth Radar Vietnam sẽ được hiển thị trên trình duyệt.

## 10. Cập nhật dữ liệu và sử dụng ứng dụng

Khi ứng dụng được mở, hệ thống thực hiện kiểm tra và cập nhật dữ liệu còn thiếu đến phiên giao dịch gần nhất có sẵn từ SSI theo quy trình được triển khai trong dự án.

Sau khi cập nhật, các mô-đun phân tích được thực hiện để làm mới kết quả hiển thị.

Người sử dụng có thể lựa chọn các khu vực chức năng trên giao diện:

- **Tổng quan:** Theo dõi trạng thái thị trường và các chỉ tiêu chính.
- **Độ rộng thị trường:** Quan sát tương quan giữa số lượng cổ phiếu tăng và giảm.
- **Xu hướng giá:** Đánh giá tỷ lệ cổ phiếu duy trì trên MA20 và MA50.
- **Sức khỏe ngành:** Theo dõi mức độ phân hóa giữa các ngành.
- **Tín hiệu cảnh báo:** Xem các phiên xuất hiện phân kỳ và dấu hiệu suy yếu.
- **Đánh giá thị trường:** Theo dõi kết quả tổng hợp các tín hiệu phân tích.
- **Kiểm định lịch sử:** Xem kết quả đối chiếu và đánh giá các trạng thái thị trường trong quá khứ.
- **Dữ liệu:** Kiểm tra thông tin và tình trạng cập nhật dữ liệu.
- **Hướng dẫn sử dụng:** Tra cứu ý nghĩa các chỉ tiêu và cách đọc kết quả.

## 11. Tắt ứng dụng

Khi muốn dừng chương trình, quay lại cửa sổ PowerShell hoặc Terminal đang chạy Streamlit và nhấn:

```text
Ctrl + C
```

Ứng dụng sẽ dừng hoạt động.

Nếu muốn mở lại ứng dụng ở lần sử dụng tiếp theo, thực hiện:

1. Mở PowerShell.
2. Di chuyển vào thư mục dự án.
3. Kích hoạt môi trường ảo.
4. Chạy lại Streamlit.

Các lệnh tương ứng:

```powershell
cd D:\duong_dan\Market_Breadth_Radar
.\.venv\Scripts\Activate.ps1
streamlit run app.py
```

Thay `D:\duong_dan\Market_Breadth_Radar` bằng đường dẫn thực tế trên máy tính.

## 12. Một số lỗi thường gặp

| Lỗi | Nguyên nhân và cách xử lý |
|---|---|
| `python is not recognized` | Python chưa được thêm vào PATH. Kiểm tra cài đặt hoặc thử `py -3.12`. |
| `git is not recognized` | Git chưa được cài đặt hoặc chưa được thêm vào PATH. |
| `No module named ...` | Thư viện chưa được cài đặt trong môi trường ảo. Chạy lại lệnh cài đặt thư viện. |
| Không kích hoạt được `.venv` | Kiểm tra đường dẫn và Execution Policy của PowerShell. |
| Không kết nối được SSI API | Kiểm tra Internet, thông tin xác thực và quyền truy cập API. |
| Không tìm thấy `market_data.db` | Kiểm tra thư mục `data` và quy trình khởi tạo cơ sở dữ liệu. |
| Không truy cập được giao diện | Kiểm tra Terminal, trạng thái Streamlit và địa chỉ cổng đang sử dụng. |
| Dữ liệu không được cập nhật | Kiểm tra kết nối API, thông tin xác thực và thông báo lỗi trong Terminal. |

## 13. Lưu ý về phạm vi sử dụng

Market Breadth Radar Vietnam là sản phẩm phần mềm phục vụ mục đích học tập, nghiên cứu và hỗ trợ quan sát thị trường chứng khoán. Các kết quả phân tích được xây dựng dựa trên dữ liệu lịch sử và dữ liệu cập nhật từ SSI, không phải công cụ dự báo chắc chắn diễn biến giá hoặc đưa ra quyết định đầu tư tự động.

---

**Tên dự án:** Market Breadth Radar Vietnam  
**Ngôn ngữ lập trình:** Python  
**Nguồn dữ liệu:** SSI FastConnect API V3  
**Giao diện:** Streamlit  
**Cơ sở dữ liệu:** SQLite  
**Lĩnh vực:** Phân tích dữ liệu tài chính và thị trường chứng khoán