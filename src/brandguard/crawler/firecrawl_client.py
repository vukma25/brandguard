from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit, urlunsplit

import httpx

from brandguard.core.schemas import CrawlResult
from brandguard.crawler.base import CrawlerAdapter
from brandguard.network.network_policy import validate_url

ProgressCallback = Callable[[dict[str, Any]], None]


class FirecrawlClient(CrawlerAdapter):
    REQUIRED_FORMATS = ("markdown", "html", "rawHtml", "links", "images", "screenshot")

    def __init__(
        self,
        mode: str = "cloud",
        base_url: str = "http://localhost:3002",
        api_key_env: str = "FC_API_KEY",
        api_endpoint_env: str = "FC_ENDPOINT",
        timeout: float = 45.0,
        retries: int = 0,
        max_redirects: int = 5,
        max_response_size_mb: int = 10,
        allow_private_network: bool = False,
        formats: list[str] | None = None,
        progress_callback: ProgressCallback | None = None,
    ) -> None:
        self.mode = mode
        self.base_url = base_url.rstrip("/")
        self.api_key_env = api_key_env
        self.api_endpoint_env = api_endpoint_env
        self.api_key = (
            os.getenv(api_key_env)
            or os.getenv("FC_API_KEY")
            or os.getenv("FIRECRAWL_API_KEY")
        )
        self.cloud_api_url = self._normalize_endpoint(
            os.getenv(api_endpoint_env) or "https://api.firecrawl.dev/v2/scrape"
        )
        self.self_hosted_api_url = f"{self.base_url}/v2/scrape"
        self.api_url = (
            self.cloud_api_url if self.mode == "cloud" else self.self_hosted_api_url
        )
        self.timeout = timeout
        self.retries = retries
        self.max_redirects = max_redirects
        self.max_response_bytes = max_response_size_mb * 1024 * 1024
        self.allow_private_network = allow_private_network
        self.formats = list(dict.fromkeys([*self.REQUIRED_FORMATS, *(formats or [])]))
        self.progress_callback = progress_callback

    def scrape(self, domain: str, url: str) -> CrawlResult:
        try:
            validate_url(url, self.allow_private_network)
        except ValueError as exc:
            return CrawlResult(domain=domain, url=url, status="blocked", error=str(exc))

        if self.mode != "cloud":
            self._emit_request_progress(
                domain,
                provider="self-hosted",
                request_state="requesting",
                message="Đang gửi request tới Firecrawl self-hosted",
            )
            result = self._scrape_endpoint(
                self.self_hosted_api_url,
                domain,
                url,
                provider="self-hosted",
            )
            self._emit_result_progress(domain, "self-hosted", result)
            return result

        if self.api_key:
            self._emit_request_progress(
                domain,
                provider="cloud",
                request_state="requesting",
                message="Đang gửi request tới Firecrawl Cloud",
            )
        else:
            self._emit_request_progress(
                domain,
                provider="cloud",
                request_state="skipped",
                message="Bỏ qua Cloud request vì chưa cấu hình API key",
            )
        primary = self._scrape_endpoint(
            self.cloud_api_url,
            domain,
            url,
            provider="cloud",
            api_key=self.api_key,
        )
        self._emit_result_progress(domain, "cloud", primary)
        if primary.status not in ("error", "too_large"):
            return primary

        self._emit_request_progress(
            domain,
            provider="self-hosted",
            request_state="fallback",
            message="Cloud thất bại; bắt đầu fallback sang self-hosted",
            fallback_from="cloud",
            error=primary.error or primary.status,
        )
        self._emit_request_progress(
            domain,
            provider="self-hosted",
            request_state="requesting",
            message="Đang gửi request fallback tới Firecrawl self-hosted",
        )
        fallback = self._scrape_endpoint(
            self.self_hosted_api_url,
            domain,
            url,
            provider="self-hosted",
        )
        self._emit_result_progress(domain, "self-hosted", fallback)
        fallback.metadata["brandguard_fallback_from"] = "cloud"
        fallback.metadata["brandguard_primary_error"] = primary.error or primary.status
        if fallback.status != "completed":
            fallback.error = (
                f"Cloud Firecrawl failed ({primary.error or primary.status}); "
                f"self-hosted fallback failed ({fallback.error or fallback.status})"
            )
        return fallback

    def _emit_request_progress(
        self,
        domain: str,
        provider: str,
        request_state: str,
        message: str,
        **details: Any,
    ) -> None:
        if self.progress_callback is not None:
            self.progress_callback({
                "stage": "crawl",
                "message": message,
                "candidate": domain,
                "provider": provider,
                "request_state": request_state,
                **details,
            })

    def _emit_result_progress(
        self,
        domain: str,
        provider: str,
        result: CrawlResult,
    ) -> None:
        request_state = "completed" if result.status == "completed" else "failed"
        message = (
            f"Firecrawl {provider} hoàn tất cho {domain}"
            if request_state == "completed"
            else f"Firecrawl {provider} thất bại cho {domain}"
        )
        details: dict[str, Any] = {
            "result_status": result.status,
            "status_code": result.status_code,
        }
        if result.error:
            details["error"] = result.error
        self._emit_request_progress(
            domain,
            provider,
            request_state,
            message,
            **details,
        )

    @staticmethod
    def _normalize_endpoint(endpoint: str) -> str:
        parsed = urlsplit(endpoint.strip())
        if (
            parsed.scheme not in ("http", "https")
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError(
                "Firecrawl endpoint must be an HTTP(S) URL without credentials or query parameters"
            )

        path = parsed.path.rstrip("/")
        if not path:
            path = "/v2/scrape"
        elif path.endswith("/v2"):
            path += "/scrape"
        elif not path.endswith("/scrape"):
            path += "/v2/scrape"
        return urlunsplit((parsed.scheme, parsed.netloc, path, "", ""))

    def _scrape_endpoint(
        self,
        api_url: str,
        domain: str,
        url: str,
        provider: str,
        api_key: str | None = None,
    ) -> CrawlResult:
        metadata = {"brandguard_provider": provider}
        if provider == "cloud" and not api_key:
            return CrawlResult(
                domain=domain,
                url=url,
                status="error",
                error=f"Missing API key in environment variable {self.api_key_env}",
                metadata=metadata,
            )

        payload = {
            "url": url,
            "formats": self._formats_for_provider(provider),
            "onlyMainContent": False,
            "waitFor": 0,
            "timeout": int(self.timeout * 1000),
            "maxAge": 3600000,
        }
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        last_error: str | None = None
        for attempt in range(self.retries + 1):
            try:
                with httpx.Client(
                    timeout=self.timeout,
                    follow_redirects=True,
                    max_redirects=self.max_redirects,
                ) as client:
                    response = client.post(api_url, headers=headers, json=payload)
                    if len(response.content) > self.max_response_bytes:
                        return CrawlResult(
                            domain=domain,
                            url=url,
                            status="too_large",
                            error=f"Firecrawl response exceeded {self.max_response_bytes} bytes",
                            metadata=metadata,
                        )
                    if response.status_code >= 400:
                        last_error = f"Firecrawl HTTP {response.status_code}: {response.text[:500]}"
                        if attempt == self.retries:
                            return CrawlResult(
                                domain=domain,
                                url=url,
                                status="error",
                                status_code=response.status_code,
                                error=last_error,
                                metadata=metadata,
                            )
                        time.sleep(min(0.5 * (attempt + 1), 2))
                        continue
                    body = response.json()
            except (httpx.TimeoutException, httpx.NetworkError, httpx.HTTPError, ValueError) as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                if attempt == self.retries:
                    return CrawlResult(
                        domain=domain,
                        url=url,
                        status="error",
                        error=last_error,
                        metadata=metadata,
                    )
                time.sleep(min(0.5 * (attempt + 1), 2))
                continue

            if not isinstance(body, dict) or not body.get("success", True):
                error = body.get("error") if isinstance(body, dict) else "invalid response"
                return CrawlResult(
                    domain=domain,
                    url=url,
                    status="error",
                    error=str(error),
                    metadata=metadata,
                )
            data = body.get("data") or {}
            if not isinstance(data, dict):
                return CrawlResult(
                    domain=domain,
                    url=url,
                    status="error",
                    error="missing data object",
                    metadata=metadata,
                )

            markdown = self._as_optional_text(data.get("markdown"))
            raw_html = self._as_optional_text(data.get("rawHtml"))
            cleaned_html = self._as_optional_text(data.get("html"))
            links = self._extract_list(data.get("links"))
            images = self._extract_list(data.get("images"))
            if not images:
                images = self._extract_image_urls(data.get("imageDetails"))
            firecrawl_screenshot = data.get("screenshot")
            metadata = data.get("metadata")
            if not isinstance(metadata, dict):
                metadata = {}
            metadata["brandguard_provider"] = provider
            if isinstance(firecrawl_screenshot, str):
                metadata["brandguard_firecrawl_screenshot"] = firecrawl_screenshot
            status_code = metadata.get("statusCode")
            return CrawlResult(
                domain=domain,
                url=data.get("url") or url,
                status="completed",
                status_code=status_code if isinstance(status_code, int) else response.status_code,
                markdown=markdown,
                html=raw_html or cleaned_html,
                cleaned_html=cleaned_html if raw_html else None,
                links=links,
                images=images,
                metadata=metadata,
            )
        return CrawlResult(
            domain=domain,
            url=url,
            status="error",
            error=last_error,
            metadata={"brandguard_provider": provider},
        )

    def _formats_for_provider(self, provider: str) -> list[str | dict[str, Any]]:
        formats: list[str | dict[str, Any]] = []
        for item in self.formats:
            if item == "screenshot":
                if provider == "cloud":
                    formats.append({
                        "type": "screenshot",
                        "fullPage": False,
                        "format": "png",
                        "viewport": {"width": 1280, "height": 900},
                    })
            else:
                formats.append(item)
        return formats

    @staticmethod
    def _as_optional_text(value: Any) -> str | None:
        if not isinstance(value, str):
            return None
        return value or None

    @staticmethod
    def _extract_list(value: Any) -> list[str]:
        if isinstance(value, list):
            return [str(item) for item in value if item is not None]
        if isinstance(value, dict):
            links = value.get("links")
            if isinstance(links, list):
                return [str(item) for item in links if item is not None]
        return []

    @staticmethod
    def _extract_image_urls(value: Any) -> list[str]:
        if not isinstance(value, list):
            return []
        result: list[str] = []
        for item in value:
            if isinstance(item, dict):
                url = item.get("url") or item.get("src")
                if url:
                    result.append(str(url))
        return result

