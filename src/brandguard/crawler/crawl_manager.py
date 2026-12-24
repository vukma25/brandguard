from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Route, TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright
from sqlalchemy import select
from sqlalchemy.orm import Session

from brandguard.core.schemas import CrawlResult
from brandguard.crawler.firecrawl_client import FirecrawlClient
from brandguard.network.network_policy import validate_url
from brandguard.storage.models import CrawlResult as CrawlResultModel

ProgressCallback = Callable[[dict[str, Any]], None]


class CrawlManager:
    def __init__(
        self,
        client: FirecrawlClient,
        session: Session,
        scan_id: int,
        snapshot_dir: Path,
        concurrency: int = 3,
        cache_ttl_seconds: int = 3600,
        refresh: bool = False,
        progress_callback: ProgressCallback | None = None,
        reference_domain: str | None = None,
        reference_dir: Path | None = None,
    ) -> None:
        if (reference_domain is None) != (reference_dir is None):
            raise ValueError("reference_domain and reference_dir must be provided together")
        self.client = client
        self.session = session
        self.scan_id = scan_id
        self.snapshot_dir = snapshot_dir
        self.concurrency = concurrency
        self.cache_ttl_seconds = cache_ttl_seconds
        self.refresh = refresh
        self.progress_callback = progress_callback
        self.reference_domain = reference_domain
        self.reference_dir = reference_dir

    def crawl_many(self, targets: list[tuple[str, str]]) -> dict[str, CrawlResult]:
        results: dict[str, CrawlResult] = {}
        uncached: list[tuple[str, str]] = []

        if not self.refresh:
            now = datetime.now(timezone.utc)
            for domain, url in targets:
                cached = self.session.execute(
                    select(CrawlResultModel)
                    .where(
                        CrawlResultModel.scan_id == self.scan_id,
                        CrawlResultModel.domain == domain,
                    )
                    .order_by(CrawlResultModel.id.desc())
                    .limit(1)
                ).scalar_one_or_none()
                if cached is not None:
                    cached_checked_at = cached.checked_at
                    if cached_checked_at.tzinfo is None:
                        cached_checked_at = cached_checked_at.replace(tzinfo=timezone.utc)
                    age = (now - cached_checked_at).total_seconds()
                    if age <= self.cache_ttl_seconds:
                        results[domain] = CrawlResult(
                            domain=domain,
                            url=url,
                            status=cached.status,
                            status_code=cached.status_code,
                            screenshot_path=cached.screenshot_path,
                            html_path=cached.html_path,
                            markdown_path=cached.markdown_path,
                            links=json.loads(cached.links_json),
                            images=json.loads(cached.images_json),
                            metadata=json.loads(cached.metadata_json),
                            error=cached.error,
                        )
                        continue
                uncached.append((domain, url))
        else:
            uncached = targets

        self._emit_progress(
            "Đang thu thập nội dung và ảnh",
            completed=len(results),
            total=len(targets),
            cache_hits=len(results),
        )
        with ThreadPoolExecutor(max_workers=self.concurrency) as executor:
            futures = {
                executor.submit(self._crawl_one, domain, url): domain
                for domain, url in uncached
            }
            for future in as_completed(futures):
                domain = futures[future]
                try:
                    result = future.result()
                except Exception as exc:
                    result = CrawlResult(
                        domain=domain,
                        url=next(url for target_domain, url in uncached if target_domain == domain),
                        status="error",
                        error=f"{type(exc).__name__}: {exc}",
                    )
                results[domain] = result
                self._store_result(result)
                self._emit_progress(
                    f"Đã xử lý {domain}",
                    candidate=domain,
                    completed=len(results),
                    total=len(targets),
                    crawl_status=result.status,
                )
        return results

    def _crawl_one(self, domain: str, url: str) -> CrawlResult:
        result = self.client.scrape(domain, url)
        if result.status != "completed":
            return result

        if self.reference_domain == domain and self.reference_dir is not None:
            domain_dir = self.reference_dir / f"scan_{self.scan_id}"
        else:
            domain_dir = self.snapshot_dir / self._safe_name(domain)
        domain_dir.mkdir(parents=True, exist_ok=True)
        self._persist_firecrawl_screenshot(result, domain_dir)

        if result.html:
            html_path = domain_dir / "page.raw.html"
            html_path.write_text(result.html, encoding="utf-8")
            result.html_path = str(html_path)
        if result.cleaned_html:
            cleaned_html_path = domain_dir / "page.html"
            cleaned_html_path.write_text(result.cleaned_html, encoding="utf-8")
            result.metadata["brandguard_cleaned_html_path"] = str(cleaned_html_path)
        if result.markdown:
            markdown_path = domain_dir / "page.md"
            markdown_path.write_text(result.markdown, encoding="utf-8")
            result.markdown_path = str(markdown_path)
        screenshot_path = domain_dir / "page.png"
        self._emit_progress(
            "Đang chụp screenshot bằng Playwright",
            candidate=domain,
            provider="playwright",
            request_state="processing",
        )
        try:
            self._capture_screenshot(result.url or url, screenshot_path)
            result.screenshot_path = str(screenshot_path)
            self._emit_progress(
                "Đã chụp screenshot bằng Playwright",
                candidate=domain,
                provider="playwright",
                request_state="completed",
            )
        except (PlaywrightError, OSError, ValueError) as exc:
            screenshot_error = f"Playwright screenshot failed: {type(exc).__name__}: {exc}"
            result.metadata["screenshot_error"] = screenshot_error
            result.error = (
                f"{result.error}; {screenshot_error}"
                if result.error
                else screenshot_error
            )
            self._emit_progress(
                "Chụp screenshot bằng Playwright thất bại",
                candidate=domain,
                provider="playwright",
                request_state="failed",
                error=screenshot_error,
            )

        if self.reference_domain == domain:
            manifest_path = domain_dir / "reference.json"
            result.metadata["brandguard_reference_manifest_path"] = str(manifest_path)
            manifest_path.write_text(
                json.dumps(
                    {
                        "scan_id": self.scan_id,
                        "domain": result.domain,
                        "url": result.url,
                        "status": result.status,
                        "status_code": result.status_code,
                        "html_path": result.html_path,
                        "markdown_path": result.markdown_path,
                        "screenshot_path": result.screenshot_path,
                        "links": result.links,
                        "images": result.images,
                        "metadata": result.metadata,
                        "error": result.error,
                    },
                    ensure_ascii=False,
                    indent=2,
                    default=str,
                ),
                encoding="utf-8",
            )

        return result

    def _emit_progress(self, message: str, **details: Any) -> None:
        if self.progress_callback is not None:
            self.progress_callback({
                "stage": "crawl",
                "message": message,
                **details,
            })

    def _persist_firecrawl_screenshot(self, result: CrawlResult, domain_dir: Path) -> None:
        screenshot = result.metadata.pop("brandguard_firecrawl_screenshot", None)
        if not isinstance(screenshot, str):
            return

        try:
            parsed = urlsplit(screenshot)
            if parsed.scheme in ("http", "https") and parsed.netloc:
                result.metadata["brandguard_firecrawl_screenshot_url"] = screenshot
                return

            extension = ".png"
            encoded = screenshot
            if screenshot.startswith("data:"):
                header, separator, encoded = screenshot.partition(",")
                if not separator or ";base64" not in header:
                    raise ValueError("Firecrawl screenshot data URL is invalid")
                extension = {
                    "data:image/png": ".png",
                    "data:image/jpeg": ".jpg",
                    "data:image/webp": ".webp",
                }.get(header.split(";", 1)[0])
                if extension is None:
                    raise ValueError("Firecrawl screenshot has an unsupported image format")

            content = base64.b64decode(encoded, validate=True)
            if not content:
                raise ValueError("Firecrawl returned an empty screenshot")
            if len(content) > self.client.max_response_bytes:
                raise ValueError("Firecrawl screenshot exceeded the configured response limit")

            screenshot_path = domain_dir / f"firecrawl-screenshot{extension}"
            screenshot_path.write_bytes(content)
            result.metadata["brandguard_firecrawl_screenshot_path"] = str(screenshot_path)
        except (binascii.Error, OSError, ValueError) as exc:
            message = f"Firecrawl screenshot could not be saved: {type(exc).__name__}: {exc}"
            result.metadata["brandguard_firecrawl_screenshot_error"] = message
            result.error = f"{result.error}; {message}" if result.error else message

    def _capture_screenshot(self, url: str, output: Path) -> None:
        allow_private_network = self.client.allow_private_network
        validate_url(url, allow_private_network)
        timeout_ms = max(1000, int(self.client.timeout * 1000))

        def guard_request(route: Route) -> None:
            try:
                validate_url(route.request.url, allow_private_network)
            except ValueError:
                route.abort()
            else:
                route.continue_()

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                headless=True,
                timeout=min(timeout_ms, 10_000),
            )
            try:
                context = browser.new_context(
                    viewport={"width": 1280, "height": 900},
                    device_scale_factor=1,
                    service_workers="block",
                )
                try:
                    page = context.new_page()
                    page.route("**/*", guard_request)
                    page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
                    validate_url(page.url, allow_private_network)
                    try:
                        page.wait_for_load_state(
                            "networkidle",
                            timeout=min(timeout_ms, 1_500),
                        )
                    except PlaywrightTimeoutError:
                        pass
                    try:
                        page.wait_for_function(
                            """() => {
                              const body = document.body?.innerText?.trim() || "";
                              const hasImage = [...document.images].some(
                                image => image.complete && image.naturalWidth > 0
                              );
                              const redirectPlaceholder =
                                /^redirecting(?:\\s+to\\b.*)?[.!…]*$/i.test(body);
                              return !redirectPlaceholder &&
                                (body.length > 0 || hasImage) &&
                                document.readyState !== "loading";
                            }""",
                            timeout=min(timeout_ms, 2_500),
                        )
                    except PlaywrightTimeoutError:
                        pass
                    page_state = page.evaluate(
                        """() => ({
                          body: document.body?.innerText?.trim() || "",
                          hasImage: [...document.images].some(
                            image => image.complete && image.naturalWidth > 0
                          ),
                          url: location.href
                        })"""
                    )
                    validate_url(page_state["url"], allow_private_network)
                    if self._is_redirect_placeholder(page_state["body"]) and not page_state["hasImage"]:
                        raise ValueError(
                            "Page remained on a redirect placeholder; screenshot was not captured"
                        )
                    if not page_state["body"] and not page_state["hasImage"]:
                        raise ValueError(
                            "Page rendered no visible text or images; screenshot was not captured"
                        )
                    page.screenshot(
                        path=str(output),
                        full_page=False,
                        animations="disabled",
                        timeout=timeout_ms,
                    )
                finally:
                    context.close()
            finally:
                browser.close()

    @staticmethod
    def _is_redirect_placeholder(body: str) -> bool:
        return bool(
            re.fullmatch(
                r"redirecting(?:\s+to\b.*)?[.!…]*",
                body.strip(),
                flags=re.IGNORECASE,
            )
        )

    def _store_result(self, result: CrawlResult) -> None:
        model = CrawlResultModel(
            scan_id=self.scan_id,
            domain=result.domain,
            url=result.url,
            status=result.status,
            status_code=result.status_code,
            markdown_path=result.markdown_path,
            html_path=result.html_path,
            screenshot_path=result.screenshot_path,
            links_json=json.dumps(result.links, ensure_ascii=False),
            images_json=json.dumps(result.images, ensure_ascii=False),
            metadata_json=json.dumps(result.metadata, ensure_ascii=False),
            error=result.error,
            checked_at=datetime.now(timezone.utc),
        )
        self.session.add(model)
        self.session.commit()

    @staticmethod
    def _safe_name(domain: str) -> str:
        safe = "".join(char if char.isalnum() or char in ".-_@" else "_" for char in domain)
        digest = hashlib.sha256(domain.encode("utf-8")).hexdigest()[:8]
        return f"{safe}-{digest}"
