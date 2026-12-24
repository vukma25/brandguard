from __future__ import annotations

import json
from typing import Any


def _display(value: Any) -> str:
    if value is None or value == "":
        return "Không có dữ liệu"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, indent=2)
    return str(value)


def build_candidate_narrative(
    candidate: dict,
    origin_domain: str,
    scan_id: int,
) -> str:
    domain = candidate["domain"]
    crawl = candidate.get("crawl", {})
    dns_records = candidate.get("dns_records", {})
    score = candidate.get("risk_score")
    score_display = f"{score:.3f}" if isinstance(score, (int, float)) else "chưa tính được"
    coverage = candidate.get("feature_coverage")
    coverage_display = (
        f"{coverage:.0%}" if isinstance(coverage, (int, float)) else "không rõ"
    )

    if candidate.get("redirected_to_origin"):
        risk_explanation = (
            f"Miền này chuyển hướng về miền thương hiệu ({_display(candidate.get('redirect_url'))}). "
            "BrandGuard bỏ qua so sánh similarity để tránh dương tính giả; "
            "nhãn rủi ro không được xem là kết luận phishing."
        )
    elif score is None:
        risk_explanation = (
            "Không đủ đặc trưng similarity hợp lệ để tính điểm; "
            "UNKNOWN không đồng nghĩa với an toàn hay độc hại."
        )
    else:
        risk_explanation = (
            f"Mức {candidate.get('risk_level', 'UNKNOWN')} với điểm bằng chứng "
            f"{score_display} và độ phủ {coverage_display}. Đây không phải xác suất "
            "phishing đã hiệu chỉnh."
        )

    similarity_values = {
        "HTML": candidate.get("html_similarity"),
        "Văn bản": candidate.get("text_similarity"),
        "Ảnh chụp": candidate.get("visual_similarity"),
        "Logo": candidate.get("logo_similarity"),
    }
    missing = candidate.get("missing_features") or []
    similarity_explanation = (
        "Các điểm similarity biểu thị mức tương đồng giữa hai miền; "
        "giá trị thiếu nghĩa là chưa có dữ liệu để so sánh, không phải điểm 0. "
        f"Đặc trưng thiếu: {_display(missing)}."
    )
    if candidate.get("redirected_to_origin"):
        similarity_explanation = (
            "Không chạy so sánh similarity vì miền này chuyển hướng về miền thương hiệu."
        )

    lines = [
        f"CHI TIẾT ĐIỀU TRA MIỀN: {domain}",
        f"Miền thương hiệu đối chiếu: {origin_domain}",
        f"Lần quét: #{scan_id}",
        "",
        "ĐÁNH GIÁ RỦI RO",
        f"Mức: {candidate.get('risk_level', 'UNKNOWN')} · Điểm: {score_display} · Độ phủ: {coverage_display}",
        risk_explanation,
        "",
        "TƯƠNG ĐỒNG VỚI MIỀN THƯƠNG HIỆU",
        " · ".join(
            f"{name}: {_display(value)}"
            for name, value in similarity_values.items()
        ),
        similarity_explanation,
        "",
        "DNS VÀ KẾT NỐI",
        f"Trạng thái DNS: {_display(candidate.get('dns_status'))}",
        f"IP (A/AAAA): {_display(candidate.get('ip_addresses'))}",
        f"MX: {_display(dns_records.get('MX'))}",
        f"NS: {_display(dns_records.get('NS'))}",
        f"CNAME: {_display(dns_records.get('CNAME'))}",
        (
            "DNS, HTTP và các bản ghi mạng là tín hiệu hỗ trợ; "
            "chúng không trực tiếp cấu thành công thức điểm rủi ro."
        ),
        "",
        "TRANG VÀ NỘI DUNG THU THẬP",
        (
            f"HTTP: {_display(candidate.get('http_status'))} "
            f"({_display(candidate.get('http_code'))}) · "
            f"URL: {_display(candidate.get('http_url'))}"
        ),
        f"Chuyển hướng: {_display(candidate.get('redirect_url'))}",
        (
            f"Crawl: {_display(crawl.get('status'))} · "
            f"Nguồn: {_display(crawl.get('source'))} · "
            f"Fallback từ: {_display(crawl.get('fallback_from'))}"
        ),
        (
            f"Ảnh trích xuất: {len(crawl.get('images') or [])} · "
            f"Liên kết trích xuất: {len(crawl.get('links') or [])}"
        ),
        f"Lỗi liên quan miền này: {_display(candidate.get('network_error') or crawl.get('error'))}",
        "",
        "PHÂN LOẠI THỦ CÔNG",
        (
            "Đã xác nhận malicious/phishing."
            if candidate.get("confirmation_label") == "malicious"
            else "Chưa có nhãn xác nhận thủ công."
        ),
        "",
        "Các trường kỹ thuật chi tiết của riêng miền này được giữ trong phần JSON bên dưới.",
    ]
    return "\n".join(lines) + "\n"


def build_narrative_report(report: dict) -> str:
    scan = report["scan"]
    summary = report["summary"]
    lines = [
        f"BÁO CÁO ĐIỀU TRA BRANDGUARD — LẦN QUÉT #{scan['id']}",
        f"Thương hiệu: {scan['brand_domain']}",
        f"Trạng thái: {scan['status']}",
        f"Thời điểm tạo báo cáo: {report['generated_at']}",
        "",
        (
            f"Tóm tắt: {summary['candidate_count']} candidate, "
            f"{summary['crawled_count']} trang đã crawl; mức rủi ro "
            f"HIGH/CRITICAL: {summary['risk_levels']['HIGH'] + summary['risk_levels']['CRITICAL']}."
        ),
        "Điểm rủi ro là điểm bằng chứng, không phải xác suất phishing đã hiệu chỉnh.",
        "",
        "TÍN HIỆU TRANG GỐC",
        f"Trạng thái crawl: {report.get('origin', {}).get('status', 'missing')}",
    ]

    for candidate in report["candidates"]:
        crawl = candidate.get("crawl", {})
        feature_details = {
            key: candidate.get(key)
            for key in (
                "html_ssdeep",
                "html_tlsh",
                "html_dom_cosine",
                "text_tfidf",
                "text_char_ngram",
                "visual_phash",
                "visual_dhash",
                "logo_phash",
                "logo_hsv",
            )
        }
        artifact_paths = {
            key: crawl.get(key)
            for key in (
                "screenshot_path",
                "firecrawl_screenshot_path",
                "firecrawl_screenshot_url",
                "html_path",
                "cleaned_html_path",
                "markdown_path",
            )
        }
        lines.extend([
            "",
            f"ỨNG VIÊN: {candidate['domain']}",
            f"Risk: {candidate['risk_level']} ({_display(candidate['risk_score'])}); "
            f"độ phủ đặc trưng: {candidate['feature_coverage']:.3f}",
            f"Fuzzer: {_display(candidate.get('fuzzer'))}",
            f"Tín hiệu discovery: {_display(candidate.get('discovery'))}",
            f"DNS: {_display(candidate.get('dns_status'))}",
            f"A / AAAA: {_display(candidate.get('ip_addresses'))}",
            f"MX: {_display(candidate.get('dns_records', {}).get('MX'))}",
            f"NS: {_display(candidate.get('dns_records', {}).get('NS'))}",
            f"CNAME: {_display(candidate.get('dns_records', {}).get('CNAME'))}",
            f"DNS records discovery: {_display(candidate.get('discovery_dns_records'))}",
            f"HTTP: {_display(candidate.get('http_status'))} "
            f"({_display(candidate.get('http_code'))})",
            f"URL: {_display(candidate.get('http_url'))}",
            f"Redirect: {_display(candidate.get('redirect_url'))}",
            (
                "Similarity (HTML/text/visual/logo): "
                f"{_display(candidate.get('html_similarity'))} / "
                f"{_display(candidate.get('text_similarity'))} / "
                f"{_display(candidate.get('visual_similarity'))} / "
                f"{_display(candidate.get('logo_similarity'))}"
            ),
            (
                "Chi tiết HTML/text/visual/logo: "
                f"{_display(feature_details)}"
            ),
            f"Đặc trưng có/thiếu: {_display(candidate.get('available_features'))} / "
            f"{_display(candidate.get('missing_features'))}",
            (
                "Crawl: "
                f"{_display(crawl.get('status'))}; "
                f"provider={_display(crawl.get('source'))}; "
                f"fallback={_display(crawl.get('fallback_from'))}"
            ),
            f"Artifacts: {_display(artifact_paths)}",
            f"Metadata Firecrawl: {_display(crawl.get('metadata'))}",
            f"Ảnh con: {_display(crawl.get('images'))}",
            f"Liên kết: {_display(crawl.get('links'))}",
            f"Kết quả xác nhận: {_display(candidate.get('confirmation_label'))}",
            f"Lỗi mạng/crawl: {_display(candidate.get('network_error') or crawl.get('error'))}",
        ])

    lines.extend([
        "",
        "GIỚI HẠN",
        *(f"- {limitation}" for limitation in report["limitations"]),
    ])
    return "\n".join(lines) + "\n"
