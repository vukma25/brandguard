# BrandGuard

BrandGuard là công cụ CLI Python phát hiện và đánh giá các tên miền tương tự thương hiệu.
Dự án kết hợp `dnstwist[full]`, DNS/HTTP pre-check, Firecrawl, phân tích HTML/văn bản/
hình ảnh/logo và SQLite để tạo báo cáo bằng chứng.

BrandGuard tính **mức độ rủi ro giả mạo thương hiệu**. Công cụ không tự động kết luận
một website chắc chắn là phishing; kết quả phải được người quản trị đánh giá cùng
các bằng chứng thu thập được.

## Nội dung

- [Yêu cầu](#yêu-cầu)
- [Cài đặt](#cài-đặt)
- [Cấu hình](#cấu-hình)
- [Sử dụng CLI](#sử-dụng-cli)
- [Web UI](#web-ui)
- [Luồng xử lý](#luồng-xử-lý)
- [Cấu trúc dữ liệu](#cấu-trúc-dữ-liệu)
- [Báo cáo](#báo-cáo)
- [Dataset và evaluation](#dataset-và-evaluation)
- [Kiểm thử](#kiểm-thử)
- [Docker local](#docker-local)
- [Khắc phục sự cố](#khắc-phục-sự-cố)
- [Giới hạn](#giới-hạn)

## Yêu cầu

- Windows, Linux hoặc macOS
- Python 3.11 trở lên
- Pip
- DNS internet access cho domain discovery
- Tùy chọn: Firecrawl Cloud API key
- Tùy chọn: FastAPI/Uvicorn cho giao diện web
- Tùy chọn: Docker và Docker Compose cho local dataset
- Playwright Chromium để chụp screenshot và tính visual similarity
- Tùy chọn: Selenium/Chrome cho chức năng pHash của dnstwist trên POSIX

## Cài đặt

Tại thư mục gốc project:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python -m playwright install chromium
```

Để cài thêm giao diện web:

```powershell
python -m pip install -e ".[web]"
```

Trên Linux/macOS:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python -m playwright install chromium
```

Kiểm tra cài đặt:

```powershell
brandguard --help
python -m pytest
```

Gói `dnstwist[full]` được khóa ở phiên bản `20250130`. Các package tương tác chính
của project gồm Typer, Rich, Pydantic, dnspython, HTTPX, SQLAlchemy, BeautifulSoup,
scikit-learn, OpenCV, Pillow và ImageHash.

## Cấu hình

File mặc định: `config/config.yaml`.

```yaml
app:
  name: BrandGuard
  output_dir: ./reports
  data_dir: ./data
  database: ./data/brandguard.db

dnstwist:
  use_full_features: true
  use_lsh: true
  use_phash: true
  check_dns: true

network:
  timeout: 10
  concurrency: 10
  max_redirects: 5
  retries: 2
  allow_private_network: false
  local_testing_mode: false
  cache_ttl_seconds: 3600
  dns_timeout: 5

crawler:
  provider: firecrawl
  mode: cloud
  base_url: http://localhost:3002
  api_key_env: FC_API_KEY
  api_endpoint_env: FC_ENDPOINT
  timeout: 45
  retries: 0
  concurrency: 3
  max_redirects: 5
  max_response_size_mb: 10
  allow_private_network: false
  local_testing_mode: false
  cache_ttl_seconds: 3600
  formats: [markdown, html, rawHtml, links, images, screenshot]

`crawler.timeout` mặc định là 45 giây cho mỗi request Firecrawl và thao tác Playwright;
retry có thể khiến tổng thời gian một candidate dài hơn. Cài browser Chromium riêng
sau khi cài package Python bằng `python -m playwright install chromium`.

similarity:
  html:
    use_ssdeep: true
    use_tlsh: true
    use_dom_cosine: true
  text:
    use_tfidf: true
    use_char_ngrams: true
  visual:
    use_phash: true
    use_dhash: false
  logo:
    use_phash: true
    use_hsv: true

risk_scoring:
  weights:
    html: 0.35
    text: 0.28
    visual: 0.27
    logo: 0.10
  thresholds:
    low: 0.30
    medium: 0.50
    high: 0.70
    critical: 0.85

optimization:
  batch_size: 25
  cache_cleanup_ttl_seconds: 86400
  snapshot_retention_days: 30
  sqlite_wal: true
  profile: false
```

### Whitelist

File `config/whitelist.yaml` hỗ trợ exact domain và subdomain:

```yaml
domains:
  - example.com
  - login.example.com
```

### Firecrawl Cloud

CLI tự nạp `.env` ở thư mục chạy project. Đặt API key và endpoint trong file này:

```dotenv
FC_API_KEY=fc-your-key
FC_ENDPOINT=https://api.firecrawl.dev/v2/scrape
```

`FC_ENDPOINT` có thể là base URL hoặc endpoint `/v2/scrape`. `.env` đã được ignore,
không commit hoặc in API key ra log. `FIRECRAWL_API_KEY` cũ vẫn được hỗ trợ.
Timeout mặc định là 45 giây; `crawler.retries: 0` nghĩa là mỗi provider chỉ nhận một
lần thử trước khi chuyển sang bước tiếp theo.

Quét mặc định gọi Cloud trước; nếu request Cloud lỗi, BrandGuard thử self-hosted
`crawler.base_url` một lần. Nếu self-hosted cũng lỗi, candidate được ghi nhận lỗi và
được bỏ qua—không tải trực tiếp website. Chế độ `self-hosted` chỉ gọi self-hosted:

Mỗi lần thử provider chỉ gửi **một request scrape** với nhiều format cùng lúc:
Markdown, HTML, raw HTML, links, images và screenshot. Khi Cloud lỗi, fallback
self-hosted tạo thêm đúng một request. Không bật các format LLM như `json`, `summary`
hay `query` mặc định để tránh tính phí không cần thiết. Screenshot format của Firecrawl
chỉ có trên Cloud; self-hosted vẫn dùng Playwright để chụp screenshot.
Ảnh Cloud được lưu cục bộ nếu response là Base64; nếu API trả URL, URL tạm (hết hạn
sau 24 giờ theo Firecrawl) được ghi vào báo cáo. Playwright screenshot vẫn là ảnh dùng
để so sánh visual.

```powershell
brandguard scan example.com --firecrawl-mode cloud
brandguard scan example.com --firecrawl-mode self-hosted
```

### Cài đặt Firecrawl self-hosted

Firecrawl self-hosted là service riêng, không được cài cùng package Python BrandGuard.
`docker-compose.yml` ở thư mục BrandGuard chỉ chạy website nginx để kiểm thử local;
hãy clone và chạy Firecrawl trong một thư mục riêng. Hướng dẫn dưới đây dùng release
`v2.11.162` theo [official Firecrawl self-hosting guide](https://docs.firecrawl.dev/contributing/self-host).

Yêu cầu: Git, Docker Desktop với Docker Compose v2, port `3002` còn trống và đủ tài nguyên
Docker để build/chạy nhiều container. Hướng dẫn Firecrawl không đưa ra mức tài nguyên
host tối thiểu đã được xác nhận.

Trong PowerShell:

```powershell
Set-Location D:\workspace
git clone https://github.com/firecrawl/firecrawl.git
Set-Location .\firecrawl
git checkout v2.11.162

$pgPassword = python -c "import secrets; print(secrets.token_urlsafe(32))"
@"
USE_DB_AUTHENTICATION=false
POSTGRES_USER=postgres
POSTGRES_PASSWORD=$pgPassword
POSTGRES_DB=postgres
PORT=127.0.0.1:3002
"@ | Set-Content -Encoding ascii .env

docker compose up --build -d
docker compose ps --all
```

`.env` ở đây thuộc repository Firecrawl, không phải BrandGuard. Không commit file này.
`USE_DB_AUTHENTICATION=false` chỉ phù hợp cho chạy thử trên máy local; API không có
authentication. Port được bind vào loopback để không mở service ra mạng ngoài.
Không expose API này công khai nếu chưa thiết kế authentication, TLS và network controls.

Kiểm tra API có phản hồi:

```powershell
Invoke-RestMethod http://localhost:3002/
```

Ở release đã kiểm tra, endpoint này trả `{"message":"Firecrawl API"}`. Không phải mọi
phiên bản self-host đều cung cấp `/health/readiness`; dùng scrape smoke test bên dưới
để xác nhận cả pipeline hoạt động.

Kiểm tra một lượt scrape thực sự:

```powershell
$body = @{
  url = "https://example.com"
  formats = @("markdown")
  timeout = 45000
} | ConvertTo-Json

$result = Invoke-RestMethod `
  -Method Post `
  -Uri http://localhost:3002/v2/scrape `
  -ContentType "application/json" `
  -Body $body `
  -TimeoutSec 55

$result.success
$result.data.metadata.statusCode
```

Chỉ xem Firecrawl là sẵn sàng khi request scrape trả `success = true`; API root chỉ xác
nhận service HTTP đang phản hồi, không kiểm tra toàn bộ queue, worker, browser và outbound access.

Sau đó cấu hình BrandGuard tại `config/config.yaml`:

```yaml
crawler:
  provider: firecrawl
  mode: self-hosted
  base_url: http://localhost:3002
```

Chạy BrandGuard với Firecrawl:

```powershell
Set-Location D:\workspace\brandguard
brandguard scan example.com --firecrawl-mode self-hosted --refresh
```

Khi dừng thử nghiệm:

```powershell
Set-Location D:\workspace\firecrawl
docker compose down
```

Theo tài liệu self-hosted hiện hành, một số capability Firecrawl Cloud không có trong
stack mặc định. BrandGuard yêu cầu Firecrawl screenshot khi dùng Cloud; self-host mặc
định không hỗ trợ format đó. Playwright vẫn chụp screenshot cục bộ trong cả hai chế độ
và ảnh này được dùng cho visual similarity. Page actions của Firecrawl vẫn cần
Fire-engine riêng. Xem
[self-hosted feature support](https://docs.firecrawl.dev/contributing/self-host#self-hosted-feature-support)
trước khi dựa vào các capability cụ thể.

### Local testing

Mặc định, BrandGuard chặn private và loopback address. Chỉ bật chế độ local khi
đang quét một môi trường kiểm thử thuộc phạm vi được phép:

```yaml
network:
  local_testing_mode: true

crawler:
  local_testing_mode: true
  allow_private_network: true
```

## Sử dụng CLI

### Quét một thương hiệu

```powershell
brandguard scan example.com
```

Quét với cấu hình tùy chỉnh:

```powershell
brandguard scan example.com --config config/config.yaml
```

Chỉ định thư mục báo cáo:

```powershell
brandguard scan example.com --output ./reports
```

Chọn định dạng báo cáo:

```powershell
brandguard scan example.com --format json,csv,html
```

Giới hạn số candidate được kiểm tra để giảm thời gian quét:

```powershell
brandguard scan example.com --max-candidates 20
```

Giới hạn được áp dụng sau khi tạo biến thể, loại trùng và áp dụng whitelist; chỉ 20
candidate đầu tiên còn lại được đưa qua các bước DNS, HTTP, crawl và phân tích. Mặc định
không giới hạn. dnstwist vẫn tạo danh sách biến thể và thực hiện kiểm tra đăng ký theo
cấu hình; tùy chọn này giảm các bước network/crawl/phân tích tiếp theo, không rút ngắn
thời gian riêng của bước discovery. Tùy chọn được bỏ qua khi dùng `--resume` để giữ
nguyên danh sách candidate đã lưu.

### Crawler

Self-hosted:

```powershell
brandguard scan example.com --crawler firecrawl --firecrawl-mode self-hosted
```

Cloud:

```powershell
brandguard scan example.com --crawler firecrawl --firecrawl-mode cloud
```

### Cache và resume

Bỏ qua network/crawl cache:

```powershell
brandguard scan example.com --refresh
```

Tiếp tục scan đang chạy gần nhất cho cùng thương hiệu:

```powershell
brandguard scan example.com --resume
```

### Batch và profiling

```powershell
brandguard scan example.com --batch-size 25 --profile
```

### Inspect scan

```powershell
brandguard inspect example.com
```

Lệnh này đọc scan mới nhất của domain từ SQLite và hiển thị số lượng candidate,
similarity row, risk row và trạng thái scan.

### Xóa dữ liệu của một scan

Web UI hiển thị scan ID trong lịch sử. Xóa chính xác scan đó cùng các bảng dữ liệu liên
quan, snapshots và reports được tạo theo scan ID:

```powershell
brandguard delete-scan 12 --config config/config.yaml --yes
```

Bỏ `--yes` để được hỏi xác nhận. Network cache chỉ bị xóa nếu không còn scan khác tham
chiếu candidate đó; dataset labels và các scan khác được giữ nguyên. Scan đang được đánh
dấu `running` bị bảo vệ; chỉ dùng `--force-running` sau khi chắc chắn process scan đã dừng.

### Validation cấu hình

```powershell
brandguard config validate --path config/config.yaml
```

### Evaluate dataset

```powershell
brandguard evaluate --dataset ./dataset/manifests/local.yaml --threshold 0.5
```

## Web UI

Cài extra web nếu chưa cài, sau đó chạy từ thư mục project (khuyến nghị):

```powershell
brandguard web --config config/config.yaml
```

Nếu khởi chạy từ thư mục khác, hãy truyền đường dẫn tuyệt đối tới file config; web sẽ
dùng project root chứa whitelist để giải quyết các đường dẫn tương đối trong config.

Mở `http://127.0.0.1:8000`. Dashboard hỗ trợ khởi chạy scan, giới hạn candidate,
chọn Firecrawl Cloud/self-hosted, xem lịch sử và risk score/bằng chứng của từng scan.
Scan được thực thi bằng CLI hiện có và kết quả lấy từ SQLite; không có nhánh xử lý
phân tích riêng cho giao diện. Trong lúc scan, trạng thái cập nhật theo từng giai đoạn,
candidate đang xử lý, provider đang gọi và thời điểm chuyển fallback; khi kết thúc sẽ
hiện rõ hoàn tất hay thất bại. Cloud yêu cầu `FC_API_KEY` (hoặc tên biến tương thích cũ)
trong `.env`. Mỗi candidate có trang chi tiết riêng chỉ hiển thị dữ liệu và giải thích của
miền đang xem, cùng screenshot đối chiếu, logo và ảnh con; tại đó analyst có thể xác nhận
nhãn phishing. Các nút tải CSV, JSON và HTML xuất báo cáo đầy đủ của toàn bộ lần quét.

Mặc định logo similarity chỉ chiếm 10% risk weight vì ảnh logo có thể bị chọn nhầm.
Logo extractor ưu tiên ảnh có dấu hiệu logo/brand và bỏ qua ảnh chung chung như hero,
avatar hay banner. Có thể điều chỉnh lại bốn weights trong `risk_scoring.weights`;
tổng phải bằng 1.

Web server chỉ bind vào `127.0.0.1`, không nhận cấu hình host để mở ra LAN/Internet.
Không dùng web UI này làm dịch vụ multi-user hoặc expose công khai.

## Luồng xử lý

```text
User domain
  -> dnstwist permutations
  -> normalize / deduplicate / whitelist
  -> DNS pre-check
  -> HTTPS/HTTP availability
  -> Firecrawl Cloud -> self-hosted fallback (HTML/Markdown/links/images)
  -> Firecrawl Cloud screenshot + Playwright screenshot snapshot
  -> HTML/text/visual/logo similarity
  -> configurable risk aggregation
  -> SQLite persistence
  -> JSON/CSV/HTML reports
```

Các kết quả DNS, HTTP, crawl và similarity không làm thay đổi khả năng một tên
miền bị kết luận độc hại. Chúng là bằng chứng hỗ trợ cho người quản trị.

### Risk score

Mặc định:

```text
0.30 * HTML + 0.25 * text + 0.25 * visual + 0.20 * logo
```

Thiếu feature:

- không được thay bằng số 0
- coverage được tính riêng
- điểm chỉ được tính trên feature khả dụng
- trọng số khả dụng được renormalize
- không đủ mọi core feature thì risk level là `UNKNOWN`

Risk level mặc định:

| Level | Điều kiện |
|---|---|
| LOW | score < 0.30 |
| MEDIUM | 0.30 <= score < 0.50 |
| HIGH | 0.50 <= score < 0.70 |
| CRITICAL | score >= 0.70 |

Các ngưỡng chỉ là giá trị khởi tạo. Chúng không phải xác suất phishing đã hiệu chỉnh.

Nếu candidate HTTP redirect đến domain thương hiệu gốc hoặc subdomain của nó, BrandGuard
bỏ qua crawl và so sánh để không lấy chính nội dung trang gốc làm bằng chứng similarity.
Kết quả được đặt `UNKNOWN` (không kết luận là an toàn), các similarity để trống và đích
redirect cùng lý do bỏ qua được ghi trong báo cáo.

## Cấu trúc dữ liệu

SQLite mặc định: `data/brandguard.db`.

Bảng chính:

- `scans`
- `domains`
- `dns_records` hoặc dữ liệu DNS trong `network_checks`
- `network_checks`
- `network_cache`
- `crawl_results`
- `similarity_results`
- `risk_assessments`
- `dataset_labels`
- `processing_errors`

Raw HTML, Markdown, links và images được lấy từ Firecrawl; Cloud còn trả screenshot trong
cùng request scrape. Nếu cả Cloud lẫn self-hosted đều lỗi thì candidate được bỏ qua,
không dùng direct HTTP. Playwright vẫn chụp screenshot cục bộ để so sánh visual. Các
snapshot được lưu trên filesystem. Mỗi scan thu thập trang gốc trước bước discovery;
nếu không lấy được nội dung, metadata, links, ảnh hoặc screenshot hữu ích thì scan dừng
và không sinh biến thể. Dữ liệu tham chiếu của trang gốc được lưu tại
`references/<domain>/scan_<id>/` và chính các file này được dùng làm nguồn so sánh:

```text
data/
  brandguard.db
  snapshots/
    <scan-id>/
      <domain>/
        page.raw.html
        page.md
        page.png
references/
  <brand-domain>/
    scan_<scan-id>/
      page.raw.html
      page.md
      page.png
      reference.json
```

SQLite chạy với foreign key, WAL và busy timeout.

## Báo cáo

Sau scan, report được lưu trong `reports/`:

```text
reports/
  brandguard_scan_<id>.json
  brandguard_scan_<id>.csv
  brandguard_scan_<id>.html
  brandguard_evaluation.json
```

JSON chứa toàn bộ scan overview, candidate data, evidence và limitations.

CSV chứa một dòng cho mỗi candidate cùng:

- domain và fuzzer
- A, AAAA, MX, NS, CNAME, IP, DNS/HTTP status và redirect
- similarity score chi tiết
- risk score
- coverage
- risk level
- crawl metadata, ảnh/liên kết, artifacts và confirmation label
- missing features

HTML chứa summary, bảng candidate, báo cáo tường thuật và toàn bộ dữ liệu JSON trong
phần mở rộng để tra cứu đầy đủ các trường của report.

HTML chứa candidate summary, risk level summary, visual placeholder/screenshot,
processing errors và limitations.

## Dataset và evaluation

### Đánh giá website corpus offline

Corpus dạng website-samples gồm `manifest.json` trong thư mục `candicators/`, mỗi
candidate có thư mục riêng chứa `index.html`, và trang chuẩn ở thư mục `origin/`
ngang hàng với `candicators/`. Manifest cần có `legitimate_domain` và danh sách
`samples` với `domain`, `label`, `expected_alert`. Ví dụ corpus hiện có:

```powershell
brandguard evaluate --dataset .\dataset\websites\candicators --output .\reports
```

Chế độ này render HTML/JavaScript và ảnh chụp bằng Playwright, rồi tính đặc trưng
HTML, text, visual và logo của BrandGuard. Request của trình duyệt chỉ được phục vụ
từ file trong corpus; DNS, Firecrawl và HTTP công khai không được gọi. dnstwist chỉ
sinh biến thể cục bộ, không chạy scanner/DNS. Mặc định dnstwist dùng
`legitimate_domain`; nếu tên miền dùng để sinh biến thể khác tên miền giả lập trong
corpus, khai báo thêm `dnstwist_domain` ở root manifest. Vì thế không dùng
`brandguard scan` để đánh giá corpus `.local`.

Báo cáo JSON gồm metric BrandGuard (`baseline`, ablation), metric độ phủ biến thể
dnstwist và metric end-to-end (candidate phải được dnstwist sinh và vượt ngưỡng
rủi ro). dnstwist chỉ đánh giá khả năng sinh tên miền, không tự phân biệt phishing
với hard-negative. Các website cần JavaScript có thể cấu hình `render_delay_ms`
trong manifest; Chromium cần được cài bằng `python -m playwright install chromium`.

Tạo fixture local:

```powershell
python scripts/setup_local_dataset.py
```

Manifest mặc định được tạo tại:

```text
dataset/manifests/local.yaml
```

Schema ví dụ:

```yaml
items:
  - origin_domain: example.com
    domain: exarnple.com
    label: suspicious
    risk_score: 0.72
    html_similarity: 0.95
    text_similarity: 0.90

  - origin_domain: example.com
    domain: login.example.com
    label: benign
    risk_score: 0.12
    html_similarity: 0.10
    text_similarity: 0.05
```

Relative HTML/screenshot paths được giải quyết từ thư mục chứa manifest.

Chạy evaluation:

```powershell
brandguard evaluate \
  --dataset ./dataset/manifests/local.yaml \
  --threshold 0.5 \
  --output ./reports
```

Evaluation outputs:

- baseline metrics
- confusion matrix
- accuracy
- precision
- recall
- F1
- ROC-AUC
- ablation không từng HTML, text, visual và logo

Kết quả được lưu tại `reports/brandguard_evaluation.json` và label được lưu
trong bảng `dataset_labels`.

## Kiểm thử

Chạy toàn bộ test:

```powershell
python -m pytest
```

Chạy một test file:

```powershell
python -m pytest tests/unit/test_risk_phase5.py
```

Kiểm tra syntax:

```powershell
python -m compileall -q src tests scripts
```

Kiểm tra CLI:

```powershell
brandguard --help
brandguard scan --help
brandguard evaluate --help
brandguard config validate --path config/config.yaml
```

Kiểm tra SQLite:

```powershell
python -c "import sqlite3; c=sqlite3.connect('data/brandguard.db'); print(c.execute('pragma integrity_check').fetchone()[0])"
```

Test suite hiện tại kiểm tra:

- domain normalization
- dnstwist result adapter
- cấu hình và ngưỡng rủi ro
- deduplicate và whitelist
- DNS/HTTP policy
- Firecrawl/fallback behavior
- HTML/text/visual analysis
- risk missing-feature handling
- JSON/CSV/HTML report generation
- dataset loader và metrics
- cache cleanup và snapshot pruning

## Docker local

Khởi động hai website nginx:

```powershell
docker compose up -d
```

Website:

- Origin: `http://localhost:8081`
- Candidate: `http://localhost:8082`

Tạo fixture trước:

```powershell
python scripts/setup_local_dataset.py
docker compose up -d
```

Dừng môi trường:

```powershell
docker compose down
```

Chế độ local chỉ được dùng trong môi trường kiểm thử được phép. Không trỏ
BrandGuard scan sang hệ thống nội bộ không có quyền.

## API dnstwist

Phiên bản đang tích hợp là `dnstwist 20250130`.

- Python API thực tế là `dnstwist.run(**kwargs)`.
- Adapter truyền `domain`, `format=json` và `threads`.
- Dnstwist trả `ssdeep`, `tlsh`, `phash` khi điều kiện so sánh được đáp ứng.
- Adapter không giả định JSON chứa raw HTML hoặc screenshot binary.
- HTML/raw HTML/Markdown/images được Firecrawl trả về; Cloud screenshot được lưu thêm,
  còn screenshot Playwright được dùng riêng cho visual comparison.

Trên Windows, dnstwist 20250130 có pHash browser cleanup dùng API POSIX
(`os.waitpid`/`WNOHANG`). BrandGuard bỏ dnstwist pHash trên Windows thay vì
cho quá trình quét crash. SSDeep/TLSH và các phân tích nội bộ vẫn hoạt động.

## Khắc phục sự cố

### dnstwist không được tìm thấy

```powershell
python -m pip install -e ".[dev]"
python -c "import dnstwist; print(dnstwist.__version__)"
```

### Firecrawl self-hosted không phản hồi

Kiểm tra service tại `base_url` trong `config/config.yaml`:

```powershell
curl.exe -X POST http://localhost:3002/v2/scrape `
  -H "Content-Type: application/json" `
  -d '{"url":"https://example.com","formats":["markdown"]}'
```

Scrape endpoint nhận `POST`; gọi `GET` trực tiếp có thể trả `405 Method Not Allowed`.
Firecrawl failure không làm dừng toàn bộ pipeline; BrandGuard ghi trạng thái lỗi
và thử self-hosted khi Cloud lỗi. Nếu self-hosted cũng lỗi, crawl candidate được đánh dấu
lỗi; BrandGuard không tải trực tiếp website để thay thế Firecrawl.

### Cloud API bị thiếu key

```dotenv
FC_API_KEY=fc-your-key
FC_ENDPOINT=https://api.firecrawl.dev/v2/scrape
```

Lưu các biến vào `.env` (không ghi đè file `.env` hiện có), rồi chạy:

```powershell
brandguard scan example.com --firecrawl-mode cloud
```

### Private/loopback bị chặn

Chỉ bật local testing trong môi trường được kiểm soát:

```yaml
network:
  local_testing_mode: true
  allow_private_network: true
crawler:
  local_testing_mode: true
  allow_private_network: true
```

### Scan kết thúc nhưng thiếu dữ liệu

Kiểm tra:

```powershell
brandguard inspect example.com
```

Sau đó đọc `missing_features`, `processing_errors`, crawl result và snapshot
trong `data/brandguard.db` cùng `data/snapshots/`.

### Cache cũ

```powershell
brandguard scan example.com --refresh
```

Để thay TTL cache:

```yaml
optimization:
  cache_cleanup_ttl_seconds: 86400
```

## Giới hạn

- Kết quả không phải xác suất phishing đã hiệu chỉnh.
- Không coi domain giống nhau là bằng chứng độc hại.
- Không đưa DNS, RDAP, TLS, form hoặc link vào công thức risk cốt lõi.
- Missing feature được phân biệt rõ với similarity thấp.
- Firecrawl Cloud phụ thuộc API key, credit và network.
- pHash của dnstwist có giới hạn browser trên Windows.
- Logo extraction sử dụng ảnh được tìm trong HTML; không phải nhận diện thương hiệu
  bằng model chuyên dụng.
- Dataset thực tế cần được xây dựng và calibrate trước khi dùng ngưỡng production.

## Tóm tắt trạng thái implement

BrandGuard đã có:

- CLI ổn định cho scan, inspect, evaluate và config validation
- dnstwist full adapter
- whitelist/deduplication/DNS/HTTP filtering
- Firecrawl Cloud/self-hosted và direct fallback
- HTML/text/visual/logo similarity
- configurable risk scoring
- JSON/CSV/HTML reporting
- SQLite persistence và resume
- dataset labels, metrics và ablation
- cache cleanup, snapshot pruning và batch processing
