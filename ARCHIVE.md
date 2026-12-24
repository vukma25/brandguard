# BrandGuard - Archive Tong Ket

## 1. Muc dich du an

BrandGuard la cong cu Python danh gia rui ro gia mao thuong hieu. No phat hien cac ten mien tuong tu mot thuong hieu, thu thap chung cu tu DNS/HTTP/crawl, so sanh noi dung va hinh anh, sau do tong hop thanh risk assessment va xuat bao cao.

Ket qua cua BrandGuard la diem rui ro va bang chung ho tro phan tich, khong phai ket luan tu dong rang mot website chac chan la phishing.

## 2. Nhung gi da xay dung

### 2.1. Phat hien ten mien

- Tich hop `dnstwist[full]` de sinh cac bien the ten mien.
- Bo dem suffix khong hop le, chuan hoa domain va loai bo trung lap.
- Ho tro whitelist domain va subdomain.
- Ho tro gioi han so candidate bang `--max-candidates`.
- Ho tro tiep tuc scan dang dung bang `--resume`.
- Ho tro bo qua cache bang `--refresh`.

### 2.2. Network pre-check

- Truy van DNS cho A, AAAA, CNAME, NS va MX.
- Kiem tra kha nang truy cap HTTP/HTTPS voi timeout, retry, redirect va concurrency.
- Chan private/loopback address mac dinh.
- Co che ho tro local testing khi quet moi truong cho phep.
- Cache ket qua network theo TTL de giam thoi gian va tai.

### 2.3. Crawler va thu thap chuong cu

- Tich hop Firecrawl Cloud va Firecrawl self-hosted.
- Cloud la provider mac dinh.
- Tu dong fallback sang self-hosted mot lan khi Cloud loi; neu cung loi thi ghi candidate error va bo qua crawl.
- Thu thap Markdown, HTML, raw HTML, links, images va screenshot trong mot request Firecrawl.
- Dung Playwright Chromium de chup screenshot cuc bo va ho tro visual comparison.
- Kiem tra trang goc truoc khi discovery; dung lai neu khong thu duoc du lieu co ich.
- Luu reference cua trang goc va snapshot theo tung scan.
- Nguon crawl direct HTTP khong duoc dung khi ca hai provider Firecrawl loi.

### 2.4. Phan tich similarity

- HTML: ssdeep, TLSH va DOM cosine.
- Text: TF-IDF va char n-grams.
- Visual: perceptual hash va co the bat dhash theo cau hinh.
- Logo: phash va HSV; uu tien anh logo/brand va bo qua anh chung chung.
- Dac trung thieu duoc danh dau rieng; khong thay the gia tri thieu bang so 0.
- Coverage va danh sach feature co san/thieu duoc luu vao ket qua.

### 2.5. Risk scoring

- Tron cac feature kha dung bang trong so cau hinh.
- Renormalize trong so sau khi loai bo feature thieu.
- Mac dinh:
  - HTML: 35%
  - Text: 28%
  - Visual: 27%
  - Logo: 10%
- Muc rui ro:
  - LOW: duoi 0.30
  - MEDIUM: tu 0.30 den duoi 0.50
  - HIGH: tu 0.50 den duoi 0.70
  - CRITICAL: tu 0.70
  - UNKNOWN: khong co feature hop le hoac du lieu khong du de danh gia.
- Khong co redirect ve ten mien thuong hieu thi khong crawl va khong so sanh candidate; ket qua UNKNOWN va ly do duoc ghi lai.

### 2.6. Luu tru

SQLite la kho du lieu chinh voi WAL, foreign key va busy timeout.

Bang du lieu:

- `scans`
- `domains`
- `network_checks`
- `network_cache`
- `crawl_results`
- `similarity_results`
- `risk_assessments`
- `dataset_labels`
- `processing_errors`

Du lieu bo sung duoc luu tai:

- `data/brandguard.db`
- `data/snapshots/<scan-id>/<domain>/`
- `references/<brand-domain>/scan_<scan-id>/`

### 2.7. Bao cao

- Bao cao JSON day du: scan overview, candidate, evidence va limitations.
- Bao cao CSV mot dong cho moi candidate.
- Bao cao HTML co summary, bang candidate, narrative report, screenshots va du lieu JSON mo rong.
- Evaluation report duoc ghi tai `reports/brandguard_evaluation.json`.

### 2.8. Web UI

- FastAPI/Uvicorn dashboard chi bind localhost.
- Khoi chay scan, theo doi tien trinh theo tung phase va provider fallback.
- Xem lich su scan, candidate risk va evidence.
- Xem trang chi tiet tung candidate voi screenshot, logo va nhip nhan.
- Tai CSV, JSON va HTML.
- Cho phep analyst xac nhan nhan phishing cho tung candidate.
- Web UI su dung cung cac CLI, SQLite va pipeline phan tich, khong co nhánh xu ly rieng.

### 2.9. Evaluation va dataset

- Ho tro dataset YAML danh sach item.
- Ho tro website corpus offline voi `manifest.json`.
- Corpus local render HTML/JavaScript va screenshot bang Playwright.
- Khong goi DNS, Firecrawl hay HTTP cong khai trong offline corpus mode.
- Tinh baseline, ablation, dnstwist generation metrics va end-to-end metrics.
- Script `scripts/setup_local_dataset.py` tao fixture local de thu nghiem.

### 2.10. Operational va cleanup

- Validate cau hinh Pydantic.
- Cleanup network cache theo TTL.
- Prune snapshot theo snapshot retention.
- Xoa chinh xac mot scan: database rows, snapshots va generated reports.
- Bao ve scan dang o trang thai `running`; can dung process va dung `--force-running` khi chac chan.
- Batch size va profiling de kiem soat bo nho va thoi gian.

## 3. Cau truc nguon

- `src/brandguard/main.py`: Python module entry point.
- `src/brandguard/cli/commands.py`: cac lenh Typer.
- `src/brandguard/core/`: cau hinh, schema va optimization.
- `src/brandguard/discovery/`: domain normalize, dnstwist, deduplicate va whitelist.
- `src/brandguard/network/`: DNS, HTTP va network policy.
- `src/brandguard/crawler/`: Firecrawl va crawl orchestration.
- `src/brandguard/analysis/`: HTML, text, visual va logo similarity.
- `src/brandguard/scoring/`: risk aggregation.
- `src/brandguard/storage/`: SQLAlchemy models, database va scan cleanup.
- `src/brandguard/reports/`: JSON, CSV, HTML va narrative reports.
- `src/brandguard/evaluation/`: dataset loader, evaluator va website corpus.
- `src/brandguard/web/`: FastAPI API va giao dien dashboard.

## 4. Dependency va packaging

- Python >= 3.11.
- Entry point: `brandguard = brandguard.main:app`.
- Package phat hanh qua editable install.
- Dependency chinh: Typer, Rich, Pydantic, dnstwist, dnspython, HTTPX, SQLAlchemy, Firecrawl client voi Playwright, BeautifulSoup, scikit-learn, OpenCV, Pillow va ImageHash.
- Web extra: FastAPI va Uvicorn.
- Dev extra: pytest va pytest-cov.

## 5. Kiem thu

Workspace co cac nhom unit test cho:

- domain normalization;
- config;
- dnstwist adapter;
- network/DNS/HTTP;
- origin preflight;
- crawl;
- HTML/text/visual/logo analysis;
- risk scoring;
- reports;
- optimization;
- dataset/evaluation;
- website corpus;
- scan cleanup;
- web app.

## 6. Giao dien va cau hinh

- Cau hinh mac dinh: `config/config.yaml`.
- Whitelist: `config/whitelist.yaml`.
- Local test: `docker-compose.yml` chay Nginx cho origin va candidate tren port 8081/8082.
- Biến moi truong:
  - `FC_API_KEY`: Firecrawl Cloud API key.
  - `FC_ENDPOINT`: Firecrawl Cloud endpoint/base URL.
- `.env` chi duoc load cuc bo, khong nen commit secret.

## 7. Gioi han

- Score khong phai xác suat phishing da hieu chinh.
- Ket qua may moc can analyst review.
- Don vi crawl phu thuoc vao Firecrawl va Playwright.
- Local/private network bi chan mac dinh; chi cho phep khi pham vi kiem thu hop le.
- Web UI chi danh cho localhost va khong phai dich vu multi-user san xuat.
- Mot so tinh nang hoac format cua Firecrawl self-hosted co the khac Cloud.
