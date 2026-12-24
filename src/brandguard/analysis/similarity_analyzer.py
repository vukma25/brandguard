from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from brandguard.analysis.html_similarity import dom_cosine, lsh_similarity
from brandguard.analysis.logo_extractor import LogoExtractor
from brandguard.analysis.logo_similarity import logo_similarity
from brandguard.analysis.text_similarity import extract_text, text_similarity
from brandguard.analysis.visual_similarity import perceptual_similarity
from brandguard.core.schemas import SimilarityResult
from brandguard.storage.models import CrawlResult as CrawlResultModel
from brandguard.storage.models import SimilarityResult as SimilarityResultModel


class SimilarityAnalyzer:
    def __init__(
        self,
        session: Session,
        scan_id: int,
        snapshot_dir: Path,
        html_config,
        text_config,
        visual_config,
        logo_config,
        batch_size: int = 25,
    ) -> None:
        self.session = session
        self.scan_id = scan_id
        self.snapshot_dir = snapshot_dir
        self.html_config = html_config
        self.text_config = text_config
        self.visual_config = visual_config
        self.logo_config = logo_config
        self.batch_size = batch_size

    def analyze(
        self,
        origin_domain: str,
        candidate_domains: list[str],
        redirected_to_origin: dict[str, str] | None = None,
    ) -> dict[str, SimilarityResult]:
        origin = self._crawl_row(origin_domain)
        results: dict[str, SimilarityResult] = {}
        origin_html = self._read(origin.html_path) if origin and origin.html_path else None
        origin_markdown = self._read(origin.markdown_path) if origin and origin.markdown_path else None
        origin_text = extract_text(origin_html, origin_markdown)
        redirected_to_origin = redirected_to_origin or {}

        for batch_start in range(0, len(candidate_domains), self.batch_size):
            batch = candidate_domains[batch_start:batch_start + self.batch_size]
            for domain in batch:
                redirect_url = redirected_to_origin.get(domain)
                if redirect_url:
                    result = SimilarityResult(
                        domain=domain,
                        missing_features=["html", "text", "visual", "logo"],
                        evidence={
                            "origin_domain": origin_domain,
                            "redirected_to_origin": True,
                            "redirect_url": redirect_url,
                            "reason": (
                                "Candidate redirects to the original brand domain; "
                                "similarity comparison was skipped."
                            ),
                        },
                    )
                    results[domain] = result
                    self._store_result(result)
                    continue

                candidate = self._crawl_row(domain)
                candidate_html = self._read(candidate.html_path) if candidate and candidate.html_path else None
                candidate_markdown = self._read(candidate.markdown_path) if candidate and candidate.markdown_path else None
                candidate_text = extract_text(candidate_html, candidate_markdown)

                missing: list[str] = []
                ssdeep_score = tlsh_score = dom_score = None
                if origin_html and candidate_html:
                    if self.html_config.use_ssdeep or self.html_config.use_tlsh:
                        ssdeep_score, tlsh_score = lsh_similarity(origin_html, candidate_html)
                    if self.html_config.use_dom_cosine:
                        dom_score = dom_cosine(origin_html, candidate_html)
                else:
                    missing.append("html")

                html_values = [
                    value for value in (ssdeep_score, tlsh_score, dom_score)
                    if value is not None
                ]
                html_similarity = sum(html_values) / len(html_values) if html_values else None
                if html_similarity is None:
                    missing.append("html")

                tfidf_score = char_score = None
                if origin_text and candidate_text:
                    if self.text_config.use_tfidf or self.text_config.use_char_ngrams:
                        tfidf_score, char_score = text_similarity(origin_text, candidate_text)
                else:
                    missing.append("text")

                text_values = [
                    value for value in (tfidf_score, char_score)
                    if value is not None
                ]
                text_similarity_score = sum(text_values) / len(text_values) if text_values else None
                if text_similarity_score is None:
                    missing.append("text")

                origin_screenshot = origin.screenshot_path if origin else None
                candidate_screenshot = candidate.screenshot_path if candidate else None
                phash_score = dhash_score = None
                if origin_screenshot and candidate_screenshot:
                    phash_score, dhash_score = perceptual_similarity(origin_screenshot, candidate_screenshot)
                else:
                    missing.append("visual")
                visual_values = [
                    value for value in (phash_score, dhash_score)
                    if value is not None
                ]
                visual_similarity_score = sum(visual_values) / len(visual_values) if visual_values else None
                if visual_similarity_score is None:
                    missing.append("visual")

                logo_dir = self.snapshot_dir / "logos"
                origin_logo = logo_dir / f"{self._safe_name(origin_domain)}.png"
                candidate_logo = logo_dir / f"{self._safe_name(domain)}.png"
                extractor = LogoExtractor()
                if origin and origin.url and not origin_logo.exists():
                    extractor.extract(origin.url, origin_html, origin_logo)
                if candidate and candidate.url and not candidate_logo.exists():
                    extractor.extract(candidate.url, candidate_html, candidate_logo)

                logo_phash = logo_hsv = None
                if origin_logo.exists() and candidate_logo.exists():
                    logo_phash, logo_hsv = logo_similarity(origin_logo, candidate_logo)
                else:
                    missing.append("logo")
                logo_values = [
                    value for value in (logo_phash, logo_hsv)
                    if value is not None
                ]
                logo_similarity_score = sum(logo_values) / len(logo_values) if logo_values else None
                if logo_similarity_score is None:
                    missing.append("logo")

                missing = list(dict.fromkeys(missing))
                result = SimilarityResult(
                    domain=domain,
                    html_similarity=html_similarity,
                    html_ssdeep=ssdeep_score,
                    html_tlsh=tlsh_score,
                    html_dom_cosine=dom_score,
                    text_similarity=text_similarity_score,
                    text_tfidf=tfidf_score,
                    text_char_ngram=char_score,
                    visual_similarity=visual_similarity_score,
                    visual_phash=phash_score,
                    visual_dhash=dhash_score,
                    logo_similarity=logo_similarity_score,
                    logo_phash=logo_phash,
                    logo_hsv=logo_hsv,
                    missing_features=missing,
                    evidence={
                        "origin_domain": origin_domain,
                        "origin_html_present": bool(origin_html),
                        "candidate_html_present": bool(candidate_html),
                        "origin_screenshot_present": bool(origin_screenshot),
                        "candidate_screenshot_present": bool(candidate_screenshot),
                    },
                )
                results[domain] = result
                self._store_result(result)
            self.session.commit()
        return results

    def _crawl_row(self, domain: str) -> CrawlResultModel | None:
        return self.session.execute(
            select(CrawlResultModel)
            .where(
                CrawlResultModel.scan_id == self.scan_id,
                CrawlResultModel.domain == domain,
                CrawlResultModel.status == "completed",
            )
            .order_by(CrawlResultModel.id.desc())
            .limit(1)
        ).scalar_one_or_none()

    def _store_result(self, result: SimilarityResult) -> None:
        self.session.add(SimilarityResultModel(
            scan_id=self.scan_id,
            candidate_domain=result.domain,
            html_similarity=result.html_similarity,
            html_ssdeep=result.html_ssdeep,
            html_tlsh=result.html_tlsh,
            html_dom_cosine=result.html_dom_cosine,
            text_similarity=result.text_similarity,
            text_tfidf=result.text_tfidf,
            text_char_ngram=result.text_char_ngram,
            visual_similarity=result.visual_similarity,
            visual_phash=result.visual_phash,
            visual_dhash=result.visual_dhash,
            logo_similarity=result.logo_similarity,
            logo_phash=result.logo_phash,
            logo_hsv=result.logo_hsv,
            missing_features_json=json.dumps(result.missing_features),
            evidence_json=json.dumps(result.evidence, ensure_ascii=False),
            checked_at=datetime.now(timezone.utc),
        ))

    @staticmethod
    def _read(path: str | None) -> str | None:
        if not path:
            return None
        try:
            value = Path(path).read_text(encoding="utf-8")
            return value or None
        except (OSError, UnicodeDecodeError):
            return None

    @staticmethod
    def _safe_name(domain: str) -> str:
        return "".join(char if char.isalnum() or char in ".-_@" else "_" for char in domain)
