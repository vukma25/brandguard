import csv
import json
from pathlib import Path
from typing import Any


def _safe_csv_value(value: Any) -> Any:
    if isinstance(value, str) and value.lstrip(" \t\r\n")[:1] in ("=", "+", "-", "@"):
        return "'" + value
    return value


def write_csv_report(report: dict, output_dir: Path, scan_id: int) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"brandguard_scan_{scan_id}.csv"
    fields = [
        "domain",
        "fuzzer",
        "discovery",
        "dns_status",
        "dns_records",
        "discovery_dns_records",
        "ip_addresses",
        "http_status",
        "http_url",
        "http_code",
        "redirect_url",
        "network_error",
        "redirected_to_origin",
        "crawl_status",
        "crawl_source",
        "crawl_fallback_from",
        "crawl_skip_reason",
        "crawl_images",
        "crawl_links",
        "crawl_metadata",
        "firecrawl_screenshot_url",
        "firecrawl_screenshot_path",
        "firecrawl_screenshot_error",
        "screenshot_path",
        "html_path",
        "cleaned_html_path",
        "markdown_path",
        "html_ssdeep",
        "html_tlsh",
        "html_dom_cosine",
        "html_similarity",
        "text_tfidf",
        "text_char_ngram",
        "text_similarity",
        "visual_phash",
        "visual_dhash",
        "visual_similarity",
        "logo_phash",
        "logo_hsv",
        "logo_similarity",
        "risk_score",
        "feature_coverage",
        "risk_level",
        "available_features",
        "missing_features",
        "evidence",
        "confirmation_label",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for candidate in report["candidates"]:
            row = {field: candidate.get(field) for field in fields}
            for field in (
                "discovery",
                "dns_records",
                "discovery_dns_records",
                "ip_addresses",
                "available_features",
                "missing_features",
                "evidence",
            ):
                row[field] = json.dumps(candidate.get(field), ensure_ascii=False)
            row["crawl_status"] = candidate["crawl"]["status"]
            row["crawl_skip_reason"] = candidate["crawl"].get("skip_reason") or ""
            row["crawl_source"] = candidate["crawl"].get("source")
            row["crawl_fallback_from"] = candidate["crawl"].get("fallback_from")
            row["crawl_images"] = json.dumps(
                candidate["crawl"].get("images", []), ensure_ascii=False
            )
            row["crawl_links"] = json.dumps(
                candidate["crawl"].get("links", []), ensure_ascii=False
            )
            row["crawl_metadata"] = json.dumps(
                candidate["crawl"].get("metadata", {}), ensure_ascii=False
            )
            row["screenshot_path"] = candidate["crawl"].get("screenshot_path")
            row["html_path"] = candidate["crawl"].get("html_path")
            row["cleaned_html_path"] = candidate["crawl"].get("cleaned_html_path")
            row["markdown_path"] = candidate["crawl"].get("markdown_path")
            row["firecrawl_screenshot_url"] = candidate["crawl"].get(
                "firecrawl_screenshot_url"
            )
            row["firecrawl_screenshot_path"] = candidate["crawl"].get(
                "firecrawl_screenshot_path"
            )
            row["firecrawl_screenshot_error"] = candidate["crawl"].get(
                "firecrawl_screenshot_error"
            )
            writer.writerow({
                field: _safe_csv_value(value)
                for field, value in row.items()
            })
    return path
