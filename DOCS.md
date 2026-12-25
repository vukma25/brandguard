# BrandGuard CLI – Hướng dẫn cài đặt và sử dụng

Tài liệu hướng dẫn cài đặt, cấu hình và sử dụng các chức năng của BrandGuard thông qua giao diện dòng lệnh và giao diện Web.

## 1. Cài đặt

### 1.1. Môi trường Windows

Tạo môi trường ảo và cài đặt các thư viện cần thiết:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python -m playwright install chromium
```

Kiểm tra cài đặt:

```powershell
brandguard --help
python -m pytest
```

### 1.2. Cài đặt Web UI

Cài đặt thêm các thư viện phục vụ giao diện Web:

```powershell
python -m pip install -e ".[web]"
```

## 2. Cấu hình

File cấu hình mặc định nằm tại `config/config.yaml`. Có thể chỉ định file cấu hình khác khi thực hiện lệnh:

```powershell
brandguard scan example.com --config D:\workspace\brandguard\config\config.yaml
```

Các nhóm cấu hình chính:

| Nhóm | Chức năng |
|---|---|
| `app` | Thư mục lưu báo cáo, snapshot và database |
| `dnstwist` | Cấu hình sinh và kiểm tra tên miền |
| `network` | Timeout, retry, concurrency, cache và chính sách mạng |
| `crawler` | Lựa chọn Firecrawl Cloud hoặc Self-hosted |
| `similarity` | Bật/tắt các phương pháp phân tích HTML, Text, Visual và Logo |
| `risk_scoring` | Trọng số và ngưỡng phân loại rủi ro |
| `optimization` | Batch size, cache TTL và thời gian lưu snapshot |

### 2.1. Whitelist

Danh sách tên miền hợp lệ được cấu hình trong `config/whitelist.yaml`:

```yaml
domains:
  - example.com
  - login.example.com
```

### 2.2. Cấu hình Firecrawl

Tạo file `.env` tại thư mục dự án và thêm thông tin:

```env
FC_API_KEY=fc-your-key
FC_ENDPOINT=https://api.firecrawl.dev/v2/scrape
```

Mặc định, BrandGuard sử dụng Firecrawl Cloud. Khi dịch vụ Cloud gặp lỗi, hệ thống tự động thử chuyển sang Self-hosted một lần.

Để sử dụng riêng Firecrawl Self-hosted:

```powershell
brandguard scan example.com --firecrawl-mode self-hosted
```

## 3. Các lệnh CLI

### 3.1. Quét tên miền

Quét một thương hiệu:

```powershell
brandguard scan example.com
```

Chỉ định file cấu hình và thư mục báo cáo:

```powershell
brandguard scan example.com --config config/config.yaml --output ./reports
```

Xuất báo cáo nhiều định dạng:

```powershell
brandguard scan example.com --format json,csv,html
```

Chỉ xuất một định dạng:

```powershell
brandguard scan example.com --format json
```

Giới hạn số lượng tên miền cần kiểm tra:

```powershell
brandguard scan example.com --max-candidates 20
```

Bỏ qua cache và thực hiện kiểm tra lại:

```powershell
brandguard scan example.com --refresh
```

Tiếp tục phiên quét đang chạy gần nhất của cùng tên miền:

```powershell
brandguard scan example.com --resume
```

Lựa chọn crawler và chế độ Firecrawl:

```powershell
brandguard scan example.com --crawler firecrawl --firecrawl-mode cloud
brandguard scan example.com --crawler firecrawl --firecrawl-mode self-hosted
```

Điều chỉnh kích thước xử lý và bật theo dõi hiệu năng:

```powershell
brandguard scan example.com --batch-size 25 --profile
```

### 3.2. Kiểm tra kết quả quét

Xem thông tin phiên quét mới nhất của một tên miền:

```powershell
brandguard inspect example.com
```

Sử dụng file cấu hình riêng:

```powershell
brandguard inspect example.com --config config/config.yaml
```

Lệnh hiển thị trạng thái phiên quét, số lượng tên miền được phát hiện, kết quả phân tích tương đồng, đánh giá rủi ro và database đang sử dụng.

### 3.3. Kiểm tra cấu hình

Kiểm tra tính hợp lệ của file cấu hình:

```powershell
brandguard config validate --path config/config.yaml
```

Nếu cấu hình hợp lệ, CLI trả về thông báo `Valid configuration`. Nếu phát hiện lỗi, hệ thống hiển thị thông tin lỗi và kết thúc với mã thoát 1.

### 3.4. Đánh giá thực nghiệm

Chạy đánh giá trên bộ dữ liệu website offline:

```powershell
brandguard evaluate --dataset ./dataset/websites/candicators --threshold 0.5
```

Chỉ định thư mục lưu kết quả:

```powershell
brandguard evaluate --dataset ./dataset/websites/candicators --output ./reports --threshold 0.5
```

Trong chế độ này, BrandGuard sử dụng Playwright để render HTML, JavaScript và chụp ảnh website trực tiếp trên máy cục bộ. Quá trình đánh giá không thực hiện truy vấn DNS, Firecrawl hoặc HTTP ra mạng bên ngoài.

### 3.5. Xóa phiên quét

Xóa dữ liệu của một phiên quét theo ID:

```powershell
brandguard delete-scan 12 --config config/config.yaml --yes
```

Lệnh này xóa các bản ghi database, snapshot và báo cáo được tạo từ phiên quét tương ứng.

Nếu không sử dụng `--yes`, CLI sẽ yêu cầu xác nhận trước khi xóa:

```powershell
brandguard delete-scan 12
```

Đối với phiên quét đang có trạng thái `running`, hệ thống mặc định từ chối thao tác xóa. Có thể sử dụng:

```powershell
brandguard delete-scan 12 --force-running --yes
```

Chỉ sử dụng `--force-running` sau khi đã đảm bảo tiến trình quét tương ứng được dừng hoàn toàn.

### 3.6. Khởi chạy Web UI

Khởi chạy với cổng mặc định:

```powershell
brandguard web --config config/config.yaml
```

Thay đổi cổng:

```powershell
brandguard web --config config/config.yaml --port 8080
```

Sau khi khởi chạy, truy cập:

```text
http://127.0.0.1:8000
```

Web UI mặc định chỉ hoạt động trên `127.0.0.1`. Không nên mở truy cập từ mạng LAN hoặc Internet khi chưa bổ sung cơ chế xác thực và kiểm soát mạng phù hợp.

## 4. Kiểm thử dữ liệu cục bộ

BrandGuard hỗ trợ khởi chạy các website mẫu bằng Docker Compose:

```powershell
docker compose up -d
docker compose ps
```

Các địa chỉ mặc định:

| Thành phần | Địa chỉ |
|---|---|
| Website gốc | http://localhost:8081 |
| Website giả lập | http://localhost:8082 |

Kiểm tra khả năng phản hồi:

```powershell
Invoke-RestMethod http://localhost:8081/
Invoke-RestMethod http://localhost:8082/
```

Dừng các container:

```powershell
docker compose down
```

Các website này phục vụ kiểm thử trên môi trường cục bộ. Không sử dụng cấu hình cho phép truy cập mạng nội bộ rộng hơn khi thực hiện quét Internet thực tế.

## 5. Quy trình chạy nhanh

Thực hiện lần lượt các bước sau để khởi chạy BrandGuard:

**Bước 1. Cài đặt môi trường**

```powershell
python -m pip install -e ".[dev]"
python -m playwright install chromium
```

**Bước 2. Kiểm tra cấu hình**

```powershell
brandguard config validate --path config/config.yaml
```

**Bước 3. Quét tên miền**

```powershell
brandguard scan example.com --max-candidates 20 --format json,csv,html
```

**Bước 4. Kiểm tra kết quả**

```powershell
brandguard inspect example.com
```

**Bước 5. Khởi chạy giao diện Web**

```powershell
brandguard web --config config/config.yaml
```

Truy cập `http://127.0.0.1:8000` để theo dõi và quản lý các phiên quét.

## 6. Dữ liệu đầu ra

Sau khi hoàn thành quá trình quét, BrandGuard lưu các báo cáo trong thư mục `reports/`:

| Tệp | Nội dung |
|---|---|
| `brandguard_scan_<id>.json` | Báo cáo chi tiết và bằng chứng phân tích |
| `brandguard_scan_<id>.csv` | Kết quả dạng bảng |
| `brandguard_scan_<id>.html` | Báo cáo trực quan |

Các dữ liệu khác được lưu tại:

| Đường dẫn | Nội dung |
|---|---|
| `data/brandguard.db` | Cơ sở dữ liệu SQLite |
| `data/snapshots/<scan-id>/` | Snapshot của các tên miền được quét |
| `references/<brand-domain>/scan_<scan-id>/` | Dữ liệu tham chiếu của website gốc |
| `reports/brandguard_evaluation.json` | Kết quả đánh giá thực nghiệm |