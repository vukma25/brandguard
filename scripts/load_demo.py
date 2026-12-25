"""Nạp bộ dữ liệu ngoại tuyến vào cơ sở dữ liệu để xem trên giao diện web.

Script không truy vấn DNS và không tải trang nào qua mạng. HTML và ảnh chụp được
lấy từ tệp cục bộ, điểm số do chính các bộ phân tích của BrandGuard tính ra.

Chạy từ thư mục gốc của dự án:

    python scripts/load_demo.py
    brandguard web --config config/config.yaml
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from brandguard.analysis.logo_extractor import LogoExtractor
from brandguard.analysis.similarity_analyzer import SimilarityAnalyzer
from brandguard.core.config import load_config
from brandguard.discovery.dnstwist_adapter import DnstwistAdapter
from brandguard.evaluation.dataset_loader import DatasetLoader
from brandguard.evaluation.website_corpus import (
    WebsiteCorpusEvaluator,
    _canonical_domain,
)
from brandguard.scoring.risk_scorer import RiskScorer
from brandguard.storage.database import get_session_factory
from brandguard.storage.models import CrawlResult, Domain, Scan


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Nạp dữ liệu demo cho giao diện web")
    parser.add_argument("--config", type=Path, default=Path("config/config.yaml"))
    parser.add_argument(
        "--dataset", type=Path, default=Path("dataset/websites/candicators")
    )
    return parser.parse_args()


def save_site(session, scan_id, name, site, origin, snapshot_dir) -> None:
    """Lưu HTML, ảnh chụp và logo của một trang như sau bước thu thập."""
    site_dir = snapshot_dir / name
    site_dir.mkdir(parents=True, exist_ok=True)
    html_path = site_dir / "page.raw.html"
    html_path.write_text(site.html, encoding="utf-8")

    screenshot_path = None
    if site.screenshot_path:
        screenshot_path = site_dir / "page.png"
        shutil.copy(site.screenshot_path, screenshot_path)

    WebsiteCorpusEvaluator._extract_local_logo(
        site, origin.domain, origin.site_root, snapshot_dir / "logos" / f"{name}.png"
    )
    # Không ghi status_code vì không có yêu cầu HTTP thật nào được gửi đi.
    session.add(CrawlResult(
        scan_id=scan_id,
        domain=name,
        url=site.url,
        status="completed",
        html_path=str(html_path),
        screenshot_path=str(screenshot_path) if screenshot_path else None,
        metadata_json=json.dumps({"source": "offline-dataset"}),
        error=site.render_error,
    ))


def main() -> None:
    args = parse_args()
    config = load_config(args.config)

    # 1. Đọc bộ dữ liệu, chỉ giữ các mẫu có tên miền được dnstwist sinh ra.
    items = DatasetLoader().load(args.dataset)
    if not items:
        sys.exit(f"Không có mẫu nào trong {args.dataset}")
    brand = items[0].origin_domain
    origin_key = _canonical_domain(brand)
    variants = {
        _canonical_domain(variant.domain): variant
        for variant in DnstwistAdapter().discover_offline(brand)
    }
    samples = [i for i in items if _canonical_domain(i.domain) != origin_key]
    selected = [i for i in samples if _canonical_domain(i.domain) in variants]
    if not selected:
        sys.exit("dnstwist không sinh ra tên miền nào có trong bộ dữ liệu")
    names = [_canonical_domain(i.domain) for i in selected]
    print(f"dnstwist sinh ra {len(selected)}/{len(samples)} tên miền của bộ dữ liệu")

    # Mẫu không có logo cục bộ thì coi là thiếu logo, không tìm trên mạng.
    LogoExtractor.extract = lambda *_args, **_kwargs: None

    with TemporaryDirectory(prefix="brandguard-demo-") as temp_dir:
        # 2. Mở các trang cục bộ bằng Chromium để lấy HTML và ảnh chụp.
        print("Đang chụp các trang cục bộ...")
        origin_root = Path(items[0].origin_html_path).resolve().parent
        sites = WebsiteCorpusEvaluator(config)._capture_sites(
            selected, brand, origin_root, Path(temp_dir)
        )

        # 3. Tạo một phiên quét mới, các phiên cũ được giữ nguyên.
        with get_session_factory(config.app.database)() as session:
            scan = Scan(brand_domain=brand, status="running")
            session.add(scan)
            session.commit()
            scan_id = scan.id
            try:
                snapshot_dir = (
                    config.app.data_dir / "snapshots" / str(scan_id)
                ).resolve()
                for name in [origin_key, *names]:
                    save_site(
                        session, scan_id, name, sites[name], sites[origin_key],
                        snapshot_dir,
                    )
                for name in names:
                    session.add(Domain(
                        scan_id=scan_id,
                        candidate_domain=name,
                        fuzzer=variants[name].fuzzer,
                        raw_json=json.dumps({"source": "offline-dataset"}),
                    ))
                session.commit()

                # 4. Phân tích và tính điểm bằng các thành phần của công cụ.
                print("Đang phân tích và tính điểm...")
                similarity = config.similarity
                results = SimilarityAnalyzer(
                    session, scan_id, snapshot_dir,
                    similarity.html, similarity.text,
                    similarity.visual, similarity.logo,
                ).analyze(origin_key, names)
                assessments = RiskScorer(
                    config.risk_scoring.weights,
                    config.risk_scoring.thresholds,
                    session,
                    scan_id,
                ).score_many(results.values())
                scan.status = "completed"
                session.commit()
            except Exception:
                session.rollback()
                scan.status = "failed"
                session.commit()
                raise

    levels = Counter(a.risk_level for a in assessments.values())
    print(f"Đã nạp phiên quét số {scan_id} của {brand}")
    for level in ("CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN"):
        print(f"  {level:<9}{levels[level]}")
    print(f"Mở giao diện: brandguard web --config {args.config}")
    print(f"Xóa phiên này: brandguard delete-scan {scan_id} --config {args.config}")


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")  # Console Windows mặc định không phải UTF-8.
    main()
