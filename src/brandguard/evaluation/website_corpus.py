from __future__ import annotations

import hashlib
import mimetypes
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from statistics import mean
from tempfile import TemporaryDirectory
from typing import Any
from urllib.parse import unquote, urljoin, urlsplit

from bs4 import BeautifulSoup
from PIL import Image, UnidentifiedImageError
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

from brandguard.analysis.html_similarity import dom_cosine, lsh_similarity
from brandguard.analysis.logo_extractor import LogoExtractor
from brandguard.analysis.logo_similarity import logo_similarity
from brandguard.analysis.text_similarity import extract_text, text_similarity
from brandguard.analysis.visual_similarity import perceptual_similarity
from brandguard.core.config import BrandGuardConfig
from brandguard.core.schemas import DatasetItem, SimilarityResult
from brandguard.discovery.dnstwist_adapter import DnstwistAdapter
from brandguard.evaluation.metrics import binary_metrics
from brandguard.scoring.risk_scorer import RiskScorer


@dataclass
class CapturedSite:
    domain: str
    url: str
    html: str
    screenshot_path: Path | None
    site_root: Path
    render_error: str | None = None


class WebsiteCorpusEvaluator:
    def __init__(self, config: BrandGuardConfig, threshold: float = 0.5) -> None:
        self.config = config
        self.threshold = threshold

    def evaluate(self, items: list[DatasetItem]) -> dict[str, Any]:
        if not items:
            raise ValueError("Website corpus contains no samples")
        origin_domain = items[0].origin_domain
        if any(item.origin_domain != origin_domain for item in items):
            raise ValueError("A website corpus must use one legitimate origin domain")
        items = [
            item
            for item in items
            if _canonical_domain(item.domain) != _canonical_domain(origin_domain)
        ]
        if not items:
            raise ValueError("Website corpus contains no candidate samples")
        dnstwist_domains = {
            _canonical_domain(str(item.metadata.get("dnstwist_domain") or origin_domain))
            for item in items
        }
        if len(dnstwist_domains) != 1:
            raise ValueError("A website corpus must use one dnstwist_domain")
        dnstwist_domain = next(iter(dnstwist_domains))

        origin_html = Path(items[0].origin_html_path or "")
        if not origin_html.is_file():
            raise FileNotFoundError(f"Origin HTML not found: {origin_html}")
        origin_root = origin_html.parent.resolve()

        with TemporaryDirectory(prefix="brandguard-dataset-") as temp_dir:
            captures = self._capture_sites(items, origin_domain, origin_root, Path(temp_dir))
            similarities = {
                item.domain: self._compare(
                    item,
                    captures[_canonical_domain(item.domain)],
                    captures[_canonical_domain(origin_domain)],
                    Path(temp_dir) / "logos",
                )
                for item in items
            }
            return self._build_report(
                items,
                origin_domain,
                dnstwist_domain,
                similarities,
                captures,
            )

    def _capture_sites(
        self,
        items: list[DatasetItem],
        origin_domain: str,
        origin_root: Path,
        work_dir: Path,
    ) -> dict[str, CapturedSite]:
        roots = {_canonical_domain(origin_domain): origin_root}
        for item in items:
            if _canonical_domain(item.domain) == _canonical_domain(origin_domain):
                continue
            if not item.html_path:
                raise FileNotFoundError(f"HTML path missing for {item.domain}")
            site_root = Path(item.html_path).resolve().parent
            roots[_canonical_domain(item.domain)] = site_root

        specs: dict[str, tuple[str, Path, int]] = {
            _canonical_domain(origin_domain): (
                origin_domain,
                origin_root / "index.html",
                0,
            )
        }
        for item in items:
            key = _canonical_domain(item.domain)
            if key == _canonical_domain(origin_domain):
                continue
            if not item.html_path:
                raise FileNotFoundError(f"HTML path missing for {item.domain}")
            delay = item.metadata.get("render_delay_ms", 0)
            try:
                delay_ms = max(0, min(5000, int(delay)))
            except (TypeError, ValueError):
                delay_ms = 0
            specs[key] = (item.domain, Path(item.html_path), delay_ms)

        captures: dict[str, CapturedSite] = {}
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True)
                try:
                    for key, (domain, html_path, delay_ms) in specs.items():
                        site_root = roots[key]
                        captures[key] = self._capture_one(
                            browser,
                            domain,
                            html_path,
                            site_root,
                            roots,
                            origin_root.parent,
                            work_dir,
                            delay_ms,
                        )
                finally:
                    browser.close()
        except PlaywrightError as exc:
            raise RuntimeError(
                f"Could not start the isolated local dataset browser: {exc}"
            ) from exc
        return captures

    def _capture_one(
        self,
        browser,
        domain: str,
        html_path: Path,
        site_root: Path,
        site_roots: dict[str, Path],
        shared_root: Path,
        work_dir: Path,
        delay_ms: int,
    ) -> CapturedSite:
        url = f"http://{_canonical_domain(domain)}/"
        image_name = hashlib.sha256(domain.encode("utf-8")).hexdigest()[:16]
        screenshot_path = work_dir / f"{image_name}.png"
        context = browser.new_context(
            viewport={"width": 1280, "height": 900},
            java_script_enabled=True,
            service_workers="block",
            accept_downloads=False,
        )
        context.route(
            "**/*",
            lambda route: self._serve_local_asset(route, site_roots, shared_root),
        )
        page = context.new_page()
        render_error = None
        rendered_html: str | None = None
        saved_screenshot: Path | None = None
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=10_000)
            if delay_ms:
                page.wait_for_timeout(delay_ms)
            else:
                try:
                    page.wait_for_load_state("networkidle", timeout=500)
                except PlaywrightTimeoutError:
                    pass
            rendered_html = page.content()
            page.screenshot(
                path=str(screenshot_path),
                full_page=False,
                animations="disabled",
                timeout=10_000,
            )
            saved_screenshot = screenshot_path
        except (PlaywrightError, OSError, ValueError) as exc:
            render_error = f"{type(exc).__name__}: {exc}"
        finally:
            context.close()

        if not rendered_html:
            try:
                rendered_html = html_path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                render_error = (
                    f"{render_error}; static HTML read failed: {type(exc).__name__}: {exc}"
                    if render_error
                    else f"{type(exc).__name__}: {exc}"
                )
                rendered_html = ""

        return CapturedSite(
            domain=domain,
            url=url,
            html=rendered_html,
            screenshot_path=saved_screenshot,
            site_root=site_root,
            render_error=render_error,
        )

    @staticmethod
    def _serve_local_asset(route, site_roots: dict[str, Path], shared_root: Path) -> None:
        request = route.request
        if request.method not in ("GET", "HEAD"):
            route.abort()
            return
        try:
            parsed = urlsplit(request.url)
            host = _canonical_domain(parsed.hostname or "")
            site_root = site_roots.get(host)
            if site_root is None:
                route.abort()
                return
            parts = PurePosixPath(unquote(parsed.path).lstrip("/")).parts
            if any(part in ("..", ".") for part in parts):
                route.abort()
                return
            target = site_root.joinpath(*(parts or ("index.html",))).resolve()
            try:
                target.relative_to(site_root.resolve())
            except ValueError:
                route.abort()
                return
            if not target.is_file() and len(parts) == 1:
                shared = (shared_root / parts[0]).resolve()
                if (
                    shared.parent == shared_root.resolve()
                    and shared.suffix.lower() in {".avif", ".gif", ".jpg", ".jpeg", ".png", ".svg", ".webp"}
                    and shared.is_file()
                ):
                    target = shared
            if not target.is_file() or target.stat().st_size > 20 * 1024 * 1024:
                route.fulfill(status=404, body="")
                return
            content_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            route.fulfill(
                status=200,
                body=b"" if request.method == "HEAD" else target.read_bytes(),
                content_type=content_type,
                headers={"Cache-Control": "no-store"},
            )
        except (OSError, ValueError):
            route.abort()

    def _compare(
        self,
        item: DatasetItem,
        candidate: CapturedSite,
        origin: CapturedSite,
        logo_dir: Path,
    ) -> SimilarityResult:
        html_values: list[float] = []
        html_ssdeep = html_tlsh = html_dom = None
        html_config = self.config.similarity.html
        if origin.html and candidate.html:
            if html_config.use_ssdeep or html_config.use_tlsh:
                html_ssdeep, html_tlsh = lsh_similarity(origin.html, candidate.html)
                if not html_config.use_ssdeep:
                    html_ssdeep = None
                if not html_config.use_tlsh:
                    html_tlsh = None
            if html_config.use_dom_cosine:
                html_dom = dom_cosine(origin.html, candidate.html)
        if html_ssdeep is not None:
            html_values.append(html_ssdeep)
        if html_tlsh is not None:
            html_values.append(html_tlsh)
        if html_dom is not None:
            html_values.append(html_dom)
        html_score = mean(html_values) if html_values else None

        origin_text = extract_text(origin.html, None)
        candidate_text = extract_text(candidate.html, None)
        text_config = self.config.similarity.text
        tfidf = char_ngrams = None
        if origin_text and candidate_text and (
            text_config.use_tfidf or text_config.use_char_ngrams
        ):
            tfidf, char_ngrams = text_similarity(origin_text, candidate_text)
            if not text_config.use_tfidf:
                tfidf = None
            if not text_config.use_char_ngrams:
                char_ngrams = None
        text_values = [value for value in (tfidf, char_ngrams) if value is not None]
        text_score = mean(text_values) if text_values else None

        phash = dhash = None
        if origin.screenshot_path and candidate.screenshot_path:
            phash, dhash = perceptual_similarity(
                origin.screenshot_path,
                candidate.screenshot_path,
            )
        visual_config = self.config.similarity.visual
        if not visual_config.use_phash:
            phash = None
        if not visual_config.use_dhash:
            dhash = None
        visual_values = [value for value in (phash, dhash) if value is not None]
        visual_score = mean(visual_values) if visual_values else None

        logo_phash = logo_hsv = None
        logo_config = self.config.similarity.logo
        origin_logo = candidate_logo = None
        if logo_config.use_phash or logo_config.use_hsv:
            logo_dir.mkdir(parents=True, exist_ok=True)
            origin_logo = self._extract_local_logo(
                origin,
                origin_domain=item.origin_domain,
                origin_root=origin.site_root,
                output=logo_dir / "origin.png",
            )
            candidate_logo = self._extract_local_logo(
                candidate,
                origin_domain=item.origin_domain,
                origin_root=origin.site_root,
                output=logo_dir / f"{hashlib.sha256(item.domain.encode()).hexdigest()[:16]}.png",
            )
        if origin_logo and candidate_logo:
            logo_phash, logo_hsv = logo_similarity(origin_logo, candidate_logo)
            if not logo_config.use_phash:
                logo_phash = None
            if not logo_config.use_hsv:
                logo_hsv = None
        logo_values = [value for value in (logo_phash, logo_hsv) if value is not None]
        logo_score = mean(logo_values) if logo_values else None

        features = {
            "html": html_score,
            "text": text_score,
            "visual": visual_score,
            "logo": logo_score,
        }
        missing = [name for name, value in features.items() if value is None]
        return SimilarityResult(
            domain=item.domain,
            html_similarity=html_score,
            html_ssdeep=html_ssdeep,
            html_tlsh=html_tlsh,
            html_dom_cosine=html_dom,
            text_similarity=text_score,
            text_tfidf=tfidf,
            text_char_ngram=char_ngrams,
            visual_similarity=visual_score,
            visual_phash=phash,
            visual_dhash=dhash,
            logo_similarity=logo_score,
            logo_phash=logo_phash,
            logo_hsv=logo_hsv,
            missing_features=missing,
            evidence={
                "origin_domain": item.origin_domain,
                "origin_html_present": bool(origin.html),
                "candidate_html_present": bool(candidate.html),
                "origin_screenshot_present": origin.screenshot_path is not None,
                "candidate_screenshot_present": candidate.screenshot_path is not None,
            },
        )

    @staticmethod
    def _extract_local_logo(
        site: CapturedSite,
        origin_domain: str,
        origin_root: Path,
        output: Path,
    ) -> Path | None:
        if not site.html:
            return None
        soup = BeautifulSoup(site.html, "lxml")
        ranked = sorted(LogoExtractor._rank_candidates(soup), reverse=True)
        allowed_roots = {
            _canonical_domain(site.domain): site.site_root,
            _canonical_domain(origin_domain): origin_root,
        }
        for _, source in ranked:
            absolute = urljoin(site.url, source)
            try:
                parsed = urlsplit(absolute)
                host = _canonical_domain(parsed.hostname or "")
            except ValueError:
                continue
            root = allowed_roots.get(host)
            if parsed.scheme not in ("http", "https") or root is None:
                continue
            parts = PurePosixPath(unquote(parsed.path).lstrip("/")).parts
            if not parts or any(part in ("..", ".") for part in parts):
                continue
            image_path = (root / Path(*parts)).resolve()
            try:
                image_path.relative_to(root.resolve())
            except ValueError:
                continue
            if not image_path.is_file() and len(parts) == 1:
                shared_image = (root.parent / parts[0]).resolve()
                if shared_image.parent == root.parent.resolve():
                    image_path = shared_image
            if not image_path.is_file():
                continue
            try:
                with Image.open(image_path) as image:
                    image.load()
                    if not LogoExtractor._looks_like_logo(image):
                        continue
                    converted = image.convert("RGBA")
                    converted.thumbnail((512, 512))
                    output.parent.mkdir(parents=True, exist_ok=True)
                    converted.save(output, format="PNG")
                    return output
            except (OSError, ValueError, Image.DecompressionBombError, UnidentifiedImageError):
                continue
        return None

    def _build_report(
        self,
        items: list[DatasetItem],
        origin_domain: str,
        dnstwist_domain: str,
        similarities: dict[str, SimilarityResult],
        captures: dict[str, CapturedSite],
    ) -> dict[str, Any]:
        discovered = {
            _canonical_domain(item.domain)
            for item in DnstwistAdapter().discover_offline(dnstwist_domain)
        }
        discovered.discard(_canonical_domain(dnstwist_domain))
        scorer = RiskScorer(
            self.config.risk_scoring.weights,
            self.config.risk_scoring.thresholds,
        )
        assessments = {
            domain: scorer.score(similarity)
            for domain, similarity in similarities.items()
        }
        labels = [item.label for item in items]
        baseline_scores = [
            assessments[item.domain].risk_score
            for item in items
        ]
        ablations: dict[str, dict] = {}
        feature_fields = {
            "html": "html_similarity",
            "text": "text_similarity",
            "visual": "visual_similarity",
            "logo": "logo_similarity",
        }
        for removed_feature, field_name in feature_fields.items():
            scores = [
                scorer.score(
                    similarity.model_copy(update={field_name: None})
                ).risk_score
                for similarity in similarities.values()
            ]
            ablations[f"without_{removed_feature}"] = binary_metrics(
                labels,
                scores,
                self.threshold,
            )

        dnstwist_scores = [
            1.0 if _canonical_domain(item.domain) in discovered else 0.0
            for item in items
        ]
        end_to_end_scores = [
            (
                assessments[item.domain].risk_score
                if _canonical_domain(item.domain) in discovered
                else 0.0
            )
            for item in items
        ]
        sample_results = []
        for item in items:
            key = _canonical_domain(item.domain)
            assessment = assessments[item.domain]
            similarity = similarities[item.domain]
            capture = captures[key]
            sample_results.append({
                "domain": item.domain,
                "group": item.metadata.get("group"),
                "label": item.label,
                "expected_alert": item.metadata.get("expected_alert"),
                "dnstwist_discovered": key in discovered,
                "risk_score": assessment.risk_score,
                "risk_level": assessment.risk_level,
                "feature_coverage": assessment.feature_coverage,
                "features": {
                    "html": similarity.html_similarity,
                    "text": similarity.text_similarity,
                    "visual": similarity.visual_similarity,
                    "logo": similarity.logo_similarity,
                },
                "missing_features": similarity.missing_features,
                "render_error": capture.render_error,
            })

        dataset_domains = {_canonical_domain(item.domain) for item in items}
        return {
            "dataset_name": items[0].metadata.get("dataset_name"),
            "dataset_size": len(items),
            "origin_domain": origin_domain,
            "dnstwist_domain": dnstwist_domain,
            "threshold": self.threshold,
            "execution_mode": "offline-local-files-only",
            "network_access": "disabled; DNS and HTTP requests were not made",
            "dnstwist": {
                "generated_variant_count": len(discovered),
                "dataset_candidates_generated": sum(
                    _canonical_domain(item.domain) in discovered
                    and _canonical_domain(item.domain) != _canonical_domain(dnstwist_domain)
                    for item in items
                ),
                "positive_samples_not_generated": [
                    item.domain
                    for item in items
                    if item.label == "suspicious"
                    and _canonical_domain(item.domain) not in discovered
                ],
                "generated_outside_dataset_count": len(discovered - dataset_domains),
                "metrics": binary_metrics(labels, dnstwist_scores, 0.5),
            },
            "baseline": binary_metrics(labels, baseline_scores, self.threshold),
            "ablation": ablations,
            "end_to_end": binary_metrics(labels, end_to_end_scores, self.threshold),
            "unrendered_count": sum(
                1 for capture in captures.values() if capture.render_error
            ),
            "samples": sample_results,
        }


def _canonical_domain(domain: str) -> str:
    normalized = domain.strip().lower().rstrip(".")
    try:
        return normalized.encode("idna").decode("ascii")
    except UnicodeError:
        return normalized
