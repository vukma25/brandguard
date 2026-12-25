# BrandGuard

Hệ thống kết hợp `dnstwist`, `Firecrawl`, `Playwright` và các phương pháp phân tích tương đồng để xác định những tên miền có dấu hiệu mạo danh thương hiệu. Kết quả được tổng hợp thành điểm rủi ro kèm bằng chứng, hỗ trợ người phân tích trong quá trình xác minh và điều tra.

## Tính năng chính

- **Domain Discovery:** Tự động tạo và lọc các biến thể tên miền bằng dnstwist, hỗ trợ whitelist và loại bỏ tên miền trùng lặp.
- **Network Inspection:** Kiểm tra DNS, HTTP/HTTPS, trạng thái phản hồi và chuỗi chuyển hướng.
- **Website Crawling:** Thu thập HTML, Markdown, hình ảnh, liên kết và screenshot thông qua Firecrawl Cloud hoặc Self-hosted.
- **Similarity Analysis:** Phân tích độ tương đồng về cấu trúc HTML, nội dung văn bản, giao diện và logo.
- **Risk Assessment:** Tổng hợp các đặc trưng theo trọng số cấu hình, phân loại mức độ rủi ro và cung cấp bằng chứng giải thích.
- **Data Management:** Lưu trữ lịch sử quét, snapshot và kết quả phân tích bằng SQLite.
- **Reporting:** Xuất báo cáo JSON, CSV và HTML.
- **Web Dashboard:** Quản lý phiên quét, theo dõi tiến trình, xem kết quả và xác nhận nhãn phishing.
- **Evaluation:** Đánh giá hiệu quả trên website corpus offline, hỗ trợ baseline và ablation testing.


## Phân tích và đánh giá rủi ro

BrandGuard kết hợp bốn nhóm đặc trưng chính:

| Nhóm đặc trưng | Phương pháp |
|---|---|
| HTML | ssdeep, TLSH, DOM Cosine Similarity |
| Text | TF-IDF, Character N-grams |
| Visual | Perceptual Hash |
| Logo | pHash, HSV |

Điểm rủi ro được tổng hợp theo bộ trọng số mặc định:

| Nhóm | Trọng số |
|---|---:|
| HTML | 35% |
| Text | 28% |
| Visual | 27% |
| Logo | 10% |

Kết quả được phân thành bốn mức:

- `LOW`: Rủi ro thấp.
- `MEDIUM`: Rủi ro trung bình.
- `HIGH`: Rủi ro cao.
- `CRITICAL`: Rủi ro nghiêm trọng.
- `UNKNOWN`: Không đủ dữ liệu để đánh giá.

Các trọng số và ngưỡng phân loại có thể tùy chỉnh thông qua file cấu hình.

## Giao diện

BrandGuard hỗ trợ hai phương thức sử dụng:

- **CLI:** Thực hiện quét, kiểm tra kết quả, đánh giá dataset và quản lý dữ liệu.
- **Web UI:** Theo dõi phiên quét, duyệt danh sách tên miền, xem bằng chứng phân tích và tải báo cáo.

## Cài đặt nhanh

Yêu cầu Python 3.11 trở lên.

```powershell
git clone <repository-url>
cd BrandGuard

python -m venv .venv
.venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
python -m pip install -e ".[dev,web]"
python -m playwright install chromium
```

Kiểm tra cài đặt:

```powershell
brandguard --help
python -m pytest
```

## Khởi chạy

Quét một thương hiệu:

```powershell
brandguard scan example.com
```

Khởi chạy giao diện Web:

```powershell
brandguard web
```

Truy cập:

```text
http://127.0.0.1:8000
```

Để xem hướng dẫn cấu hình, các tùy chọn CLI và quy trình vận hành chi tiết, tham khảo [DOCS.md](DOCS.md).

## Dữ liệu đầu ra

BrandGuard lưu trữ dữ liệu và kết quả theo từng phiên quét:

```text
reports/
├── brandguard_scan_<id>.json
├── brandguard_scan_<id>.csv
├── brandguard_scan_<id>.html
└── brandguard_evaluation.json

data/
├── brandguard.db
└── snapshots/

references/
└── <brand-domain>/
    └── scan_<scan-id>/
```

## Giới hạn

- Điểm rủi ro không đại diện cho xác suất một website là phishing.
- Độ tương đồng cao không đồng nghĩa với việc website chắc chắn độc hại.
- Kết quả phụ thuộc vào chất lượng dữ liệu thu thập và các đặc trưng có thể trích xuất.
- Các ngưỡng phân loại mặc định cần được đánh giá và hiệu chỉnh trước khi áp dụng trong môi trường thực tế.

## Tài liệu

- [DOCS.md](DOCS.md) – Hướng dẫn cài đặt, cấu hình và sử dụng.
- [ARCHIVE.md](ARCHIVE.md) – Tài liệu kỹ thuật và thông tin phát triển dự án.
- [Firecrawl API Keys](https://www.firecrawl.dev/app/api-keys) – Đăng ký và lấy API Key.
- [Firecrawl Documentation](https://docs.firecrawl.dev/) – Tài liệu API chính thức.