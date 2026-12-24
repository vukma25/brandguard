from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from brandguard.network.availability_checker import redirect_targets_domain
from brandguard.storage.models import (
    CrawlResult,
    DatasetLabel,
    Domain,
    NetworkCheck,
    RiskAssessment,
    Scan,
    SimilarityResult,
)


class ReportBuilder:
    def __init__(self, session: Session) -> None:
        self.session = session

    def build(self, scan_id: int) -> dict:
        scan = self.session.get(Scan, scan_id)
        if scan is None:
            raise ValueError(f"Scan not found: {scan_id}")

        domains = self.session.execute(
            select(Domain).where(Domain.scan_id == scan_id)
        ).scalars().all()
        network = {
            row.candidate_domain: row
            for row in self.session.execute(
                select(NetworkCheck).where(NetworkCheck.scan_id == scan_id)
            ).scalars().all()
        }
        similarities = {
            row.candidate_domain: row
            for row in self.session.execute(
                select(SimilarityResult).where(SimilarityResult.scan_id == scan_id)
            ).scalars().all()
        }
        risks = {
            row.candidate_domain: row
            for row in self.session.execute(
                select(RiskAssessment).where(RiskAssessment.scan_id == scan_id)
            ).scalars().all()
        }
        crawls = {
            row.domain: row
            for row in self.session.execute(
                select(CrawlResult).where(CrawlResult.scan_id == scan_id)
            ).scalars().all()
        }
        confirmation_labels = {
            row.domain: row.label
            for row in self.session.execute(
                select(DatasetLabel).where(
                    DatasetLabel.dataset_name == f"web-confirmation-scan-{scan_id}",
                    DatasetLabel.origin_domain == scan.brand_domain,
                )
            ).scalars().all()
        }

        candidates = []
        for domain_row in domains:
            domain = domain_row.candidate_domain
            discovery = json.loads(domain_row.raw_json or "{}")
            if not isinstance(discovery, dict):
                discovery = {}
            network_row = network.get(domain)
            similarity_row = similarities.get(domain)
            risk_row = risks.get(domain)
            crawl_row = crawls.get(domain)
            crawl_metadata = json.loads(crawl_row.metadata_json) if crawl_row else {}
            redirect_url = network_row.redirect_url if network_row else None
            redirected_to_origin = redirect_targets_domain(
                redirect_url,
                scan.brand_domain,
            )
            if redirected_to_origin:
                similarity_row = None

            missing = (
                ["html", "text", "visual", "logo"]
                if redirected_to_origin
                else json.loads(similarity_row.missing_features_json)
                if similarity_row
                else []
            )
            available = (
                []
                if redirected_to_origin
                else json.loads(risk_row.available_features_json)
                if risk_row
                else []
            )
            risk_evidence = (
                {
                    "reason": (
                        "Candidate redirects to the original brand domain; "
                        "similarity comparison was skipped."
                    ),
                    "redirect_url": redirect_url,
                }
                if redirected_to_origin
                else json.loads(risk_row.evidence_json)
                if risk_row
                else {}
            )

            dns_records = (
                json.loads(network_row.dns_records_json)
                if network_row
                else {}
            )
            discovery_dns_records = {
                record_type: self._as_list(
                    discovery.get(f"dns_{record_type.lower()}", [])
                )
                for record_type in ("A", "AAAA", "CNAME", "NS", "MX")
            }
            ip_addresses = list(dict.fromkeys(
                [
                    *dns_records.get("A", []),
                    *dns_records.get("AAAA", []),
                    *discovery_dns_records["A"],
                    *discovery_dns_records["AAAA"],
                ]
            ))
            crawl = self._crawl_report(crawl_row, crawl_metadata, redirected_to_origin)
            candidates.append({
                "domain": domain,
                "fuzzer": domain_row.fuzzer,
                "discovery": discovery,
                "dns_status": network_row.dns_status if network_row else "unknown",
                "dns_records": dns_records,
                "discovery_dns_records": discovery_dns_records,
                "ip_addresses": ip_addresses,
                "http_status": network_row.http_status if network_row else "unknown",
                "http_url": network_row.http_url if network_row else None,
                "http_code": network_row.http_code if network_row else None,
                "redirect_url": network_row.redirect_url if network_row else None,
                "network_error": network_row.error if network_row else None,
                "html_similarity": similarity_row.html_similarity if similarity_row else None,
                "text_similarity": similarity_row.text_similarity if similarity_row else None,
                "visual_similarity": similarity_row.visual_similarity if similarity_row else None,
                "logo_similarity": similarity_row.logo_similarity if similarity_row else None,
                "html_ssdeep": similarity_row.html_ssdeep if similarity_row else None,
                "html_tlsh": similarity_row.html_tlsh if similarity_row else None,
                "html_dom_cosine": similarity_row.html_dom_cosine if similarity_row else None,
                "text_tfidf": similarity_row.text_tfidf if similarity_row else None,
                "text_char_ngram": similarity_row.text_char_ngram if similarity_row else None,
                "visual_phash": similarity_row.visual_phash if similarity_row else None,
                "visual_dhash": similarity_row.visual_dhash if similarity_row else None,
                "logo_phash": similarity_row.logo_phash if similarity_row else None,
                "logo_hsv": similarity_row.logo_hsv if similarity_row else None,
                "risk_score": (
                    None if redirected_to_origin else risk_row.risk_score if risk_row else None
                ),
                "feature_coverage": (
                    0.0 if redirected_to_origin else risk_row.feature_coverage if risk_row else 0.0
                ),
                "risk_level": (
                    "UNKNOWN" if redirected_to_origin else risk_row.risk_level if risk_row else "UNKNOWN"
                ),
                "available_features": available,
                "missing_features": missing,
                "evidence": risk_evidence,
                "crawl": crawl,
                "confirmation_label": confirmation_labels.get(domain),
                "redirected_to_origin": redirected_to_origin,
            })

        levels = {"LOW": 0, "MEDIUM": 0, "HIGH": 0, "CRITICAL": 0, "UNKNOWN": 0}
        for candidate in candidates:
            level = candidate["risk_level"]
            levels[level if level in levels else "UNKNOWN"] += 1

        return {
            "scan": {
                "id": scan.id,
                "brand_domain": scan.brand_domain,
                "status": scan.status,
                "created_at": scan.created_at.isoformat() if scan.created_at else None,
                "updated_at": scan.updated_at.isoformat() if scan.updated_at else None,
            },
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "origin": self._crawl_report(
                crawls.get(scan.brand_domain),
                (
                    json.loads(crawls[scan.brand_domain].metadata_json)
                    if scan.brand_domain in crawls
                    else {}
                ),
                False,
            ),
            "limitations": [
                "Risk scores are evidence scores, not calibrated phishing probabilities.",
                "Missing similarity features are reported explicitly and are not assigned a zero.",
                "DNS, RDAP, TLS, forms, and links are supporting evidence and are not in the core risk formula.",
                "Windows dnstwist pHash is unavailable due to POSIX-only browser cleanup in dnstwist 20250130.",
            ],
            "summary": {
                "candidate_count": len(candidates),
                "risk_levels": levels,
                "crawled_count": sum(
                    1 for candidate in candidates
                    if candidate["crawl"]["status"] == "completed"
                ),
            },
            "candidates": candidates,
            "errors": [
                {
                    "domain": candidate["domain"],
                    "network_error": network.get(candidate["domain"]).error
                    if network.get(candidate["domain"]) else None,
                    "crawl_error": candidate["crawl"]["error"],
                }
                for candidate in candidates
                if (
                    (network.get(candidate["domain"]) and network[candidate["domain"]].error)
                    or candidate["crawl"]["error"]
                )
            ],
        }

    @staticmethod
    def _crawl_report(
        crawl_row: CrawlResult | None,
        metadata: dict,
        redirected_to_origin: bool,
    ) -> dict:
        if redirected_to_origin:
            return {
                "status": "skipped",
                "url": None,
                "source": None,
                "fallback_from": None,
                "skip_reason": (
                    "Redirects to the original brand domain; similarity comparison skipped."
                ),
                "images": [],
                "links": [],
                "status_code": None,
                "html_path": None,
                "cleaned_html_path": None,
                "markdown_path": None,
                "screenshot_path": None,
                "firecrawl_screenshot_url": None,
                "firecrawl_screenshot_path": None,
                "firecrawl_screenshot_error": None,
                "error": None,
                "metadata": {},
            }
        if crawl_row is None:
            return {
                "status": "missing",
                "url": None,
                "source": None,
                "fallback_from": None,
                "images": [],
                "links": [],
                "status_code": None,
                "html_path": None,
                "cleaned_html_path": None,
                "markdown_path": None,
                "screenshot_path": None,
                "firecrawl_screenshot_url": None,
                "firecrawl_screenshot_path": None,
                "firecrawl_screenshot_error": None,
                "error": None,
                "skip_reason": None,
                "metadata": {},
            }
        return {
            "status": crawl_row.status,
            "url": crawl_row.url,
            "source": metadata.get("brandguard_provider"),
            "fallback_from": metadata.get("brandguard_fallback_from"),
            "images": json.loads(crawl_row.images_json),
            "links": json.loads(crawl_row.links_json),
            "status_code": crawl_row.status_code,
            "html_path": crawl_row.html_path,
            "cleaned_html_path": metadata.get("brandguard_cleaned_html_path"),
            "markdown_path": crawl_row.markdown_path,
            "screenshot_path": crawl_row.screenshot_path,
            "firecrawl_screenshot_url": metadata.get(
                "brandguard_firecrawl_screenshot_url"
            ),
            "firecrawl_screenshot_path": metadata.get(
                "brandguard_firecrawl_screenshot_path"
            ),
            "firecrawl_screenshot_error": metadata.get(
                "brandguard_firecrawl_screenshot_error"
            ),
            "error": crawl_row.error,
            "skip_reason": None,
            "metadata": metadata,
        }

    @staticmethod
    def _as_list(value) -> list:
        if value is None:
            return []
        if isinstance(value, list):
            return value
        return [value]
