# BrandGuard CLI

Tai lieu nay mo ta cach cai dat va su dung cac lenh BrandGuard hien co.

## Cai dat

### Windows

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python -m playwright install chromium
```

Kiem tra:

```powershell
brandguard --help
python -m pytest
```

### Web UI

```powershell
python -m pip install -e ".[web]"
```

## Cau hinh

Cau hinh mac dinh la `config/config.yaml`. Co the truyen cau hinh khac:

```powershell
brandguard scan example.com --config D:\workspace\brandguard\config\config.yaml
```

Cau hinh quan trong:

- `app.output_dir`: thu muc report.
- `app.data_dir`: du lieu snapshot.
- `app.database`: file SQLite.
- `dnstwist.check_dns`: kiem tra DNS trong giai doan discovery.
- `network.*`: timeout, concurrency, retry, cache va private network policy.
- `crawler.mode`: `cloud` hoac `self-hosted`.
- `similarity.*`: bat/tat cac phuong phap HTML, text, visual va logo.
- `risk_scoring.weights`: trong so risk; tong phai bang 1.
- `risk_scoring.thresholds`: cac nguong muc LOW, MEDIUM, HIGH va CRITICAL.
- `optimization.*`: batch size, cache TTL va snapshot retention.

Whitelist o `config/whitelist.yaml`:

```yaml
domains:
  - example.com
  - login.example.com
```

## Bien moi truong Firecrawl

Them vao `.env` o thu muc BrandGuard:

```dotenv
FC_API_KEY=fc-your-key
FC_ENDPOINT=https://api.firecrawl.dev/v2/scrape
```

Mac dinh provider la Firecrawl Cloud. Neu Cloud loi, BrandGuard thu self-hosted mot lan. De chi dung self-hosted:

```powershell
brandguard scan example.com --firecrawl-mode self-hosted
```

## Lenh scan

Quet mot thuong hieu:

```powershell
brandguard scan example.com
```

Dung config va thu muc report rieng:

```powershell
brandguard scan example.com --config config/config.yaml --output ./reports
```

Xuat nhieu dinh dang:

```powershell
brandguard scan example.com --format json,csv,html
```

Chi xuat mot dinh dang:

```powershell
brandguard scan example.com --format json
```

Gioi han candidate sau khi da sinh, deduplicate va whitelist:

```powershell
brandguard scan example.com --max-candidates 20
```

Bo qua cache:

```powershell
brandguard scan example.com --refresh
```

Tiep tuc scan running gan nhat cua cung domain:

```powershell
brandguard scan example.com --resume
```

Chon crawler va Firecrawl mode:

```powershell
brandguard scan example.com --crawler firecrawl --firecrawl-mode cloud
brandguard scan example.com --crawler firecrawl --firecrawl-mode self-hosted
```

Tuy chinh batch va profile:

```powershell
brandguard scan example.com --batch-size 25 --profile
```

## Lenh inspect

Xem scan moi nhat cua mot domain:

```powershell
brandguard inspect example.com
```

Dung config khac:

```powershell
brandguard inspect example.com --config config/config.yaml
```

Lenh hien status, so candidates, so similarity rows, so risk rows va database dang dung.

## Lenh config

Validate file cau hinh:

```powershell
brandguard config validate --path config/config.yaml
```

Nếu file hợp lệ, CLI trả thông báo `Valid configuration`. Nếu file thiếu, sai kiểu hoặc sai khoảng giá trị, CLI trả lỗi và thoát mã 1.

## Lenh evaluate

Danh gia dataset YAML hoac manifest:

```powershell
brandguard evaluate --dataset ./dataset/manifests/local.yaml --threshold 0.5
```

Danh gia website corpus offline:

```powershell
brandguard evaluate --dataset ./dataset/websites/candicators --output ./reports --threshold 0.5
```

Corpus mode khong dung DNS, Firecrawl hay HTTP public. HTML/Javascript va screenshot duoc xu ly local bang Playwright.

Tao fixture local:

```powershell
python scripts/setup_local_dataset.py
```

## Lenh delete-scan

Xoa mot scan theo scan ID:

```powershell
brandguard delete-scan 12 --config config/config.yaml --yes
```

Lenh nay xoa cac database rows lien quan, snapshots va generated reports cua scan.

Khong dung `--yes` de duoc xac nhan:

```powershell
brandguard delete-scan 12
```

Neu scan dang co status `running`, CLI mac dinh tu choi xoa:

```powershell
brandguard delete-scan 12 --force-running --yes
```

Chi dung `--force-running` sau khi da chac chan process scan da dung.

## Lenh web

Mac dinh port 8000:

```powershell
brandguard web --config config/config.yaml
```

Doi port:

```powershell
brandguard web --config config/config.yaml --port 8080
```

Mo:

```text
http://127.0.0.1:8000
```

Web UI chi bind vao `127.0.0.1`. Khong nen expose ra LAN hay Internet neu khong bo sung authentication va network control.

## Local testing voi Docker Compose

Khoi chay hai website local:

```powershell
docker compose up -d
docker compose ps
```

Mac dinh:

- Origin: `http://localhost:8081`
- Candidate: `http://localhost:8082`

Dung cho local dataset va khong mo rong private-network rule cho Internet scan.

Chay Nginx tra ve:

```powershell
Invoke-RestMethod http://localhost:8081/
Invoke-RestMethod http://localhost:8082/
```

Dung lenh:

```powershell
docker compose down
```

## Demo flow nhanh

1. Cai dat va browser:

```powershell
python -m pip install -e ".[dev]"
python -m playwright install chromium
```

2. Validate config:

```powershell
brandguard config validate --path config/config.yaml
```

3. Chay quet:

```powershell
brandguard scan example.com --max-candidates 20 --format json,csv,html
```

4. Kiem tra ket qua moi nhat:

```powershell
brandguard inspect example.com
```

5. Mo Web UI:

```powershell
brandguard web --config config/config.yaml
```

## Bao cao va du lieu dau ra

Sau scan, cac file report thuong duoc luu trong `reports/`:

- `brandguard_scan_<id>.json`
- `brandguard_scan_<id>.csv`
- `brandguard_scan_<id>.html`

Database va snapshot:

- `data/brandguard.db`
- `data/snapshots/<scan-id>/`
- `references/<brand-domain>/scan_<scan-id>/`

Evaluation report:

- `reports/brandguard_evaluation.json`
