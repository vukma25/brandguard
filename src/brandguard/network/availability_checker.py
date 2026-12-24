from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urljoin, urlsplit

import httpx

from brandguard.core.schemas import HTTPResult
from brandguard.discovery.domain_normalizer import normalize_domain
from brandguard.network.network_policy import validate_url


def redirect_targets_domain(redirect_url: str | None, domain: str) -> bool:
    if not redirect_url:
        return False
    try:
        parsed = urlsplit(redirect_url)
        hostname = parsed.hostname
        if parsed.scheme not in ("http", "https") or not hostname:
            return False
        normalized_host = normalize_domain(hostname)
        normalized_domain = normalize_domain(domain)
    except ValueError:
        return False
    return (
        normalized_host == normalized_domain
        or normalized_host.endswith(f".{normalized_domain}")
    )


class AvailabilityChecker:
    def __init__(
        self,
        timeout: float = 10.0,
        concurrency: int = 10,
        retries: int = 2,
        max_redirects: int = 5,
        allow_private_network: bool = False,
    ) -> None:
        self.timeout = timeout
        self.concurrency = concurrency
        self.retries = retries
        self.max_redirects = max_redirects
        self.allow_private_network = allow_private_network

    def check(self, domain: str) -> HTTPResult:
        last_error: str | None = None
        try:
            validate_url(f"https://{domain}", self.allow_private_network)
        except ValueError as exc:
            return HTTPResult(domain=domain, status="blocked", error=str(exc))
        for base_url in (f"https://{domain}", f"http://{domain}"):
            try:
                validate_url(base_url, self.allow_private_network)
            except ValueError as exc:
                last_error = str(exc)
                continue

            redirect_url = base_url
            for _ in range(self.max_redirects + 1):
                result = self._request_with_retries(redirect_url)
                if result is not None:
                    response, error = result
                    if error:
                        last_error = error
                        break
                    if response is None:
                        last_error = "no HTTP response"
                        break
                    if response.is_redirect:
                        location = response.headers.get("location")
                        if not location:
                            return HTTPResult(
                                domain=domain,
                                status="available",
                                url=str(response.url),
                                status_code=response.status_code,
                            )
                        redirect_url = urljoin(str(response.url), location)
                        try:
                            validate_url(redirect_url, self.allow_private_network)
                        except ValueError as exc:
                            return HTTPResult(domain=domain, status="blocked", error=str(exc))
                        continue
                    return HTTPResult(
                        domain=domain,
                        status="available",
                        url=str(response.url),
                        status_code=response.status_code,
                        redirect_url=redirect_url if redirect_url != base_url else None,
                    )
            else:
                last_error = "maximum redirect count exceeded"
        return HTTPResult(domain=domain, status="unavailable", error=last_error)

    def _request_with_retries(self, url: str) -> tuple[httpx.Response | None, str | None] | None:
        for attempt in range(self.retries + 1):
            try:
                with httpx.Client(
                    timeout=self.timeout,
                    follow_redirects=False,
                    verify=False,
                ) as client:
                    response = client.get(url)
                    return response, None
            except (httpx.TimeoutException, httpx.NetworkError, httpx.HTTPError) as exc:
                if attempt == self.retries:
                    return None, f"{type(exc).__name__}: {exc}"
                time.sleep(min(0.5 * (attempt + 1), 2.0))
        return None, "request failed"

    def check_many(self, domains: list[str]) -> dict[str, HTTPResult]:
        results: dict[str, HTTPResult] = {}
        with ThreadPoolExecutor(max_workers=self.concurrency) as executor:
            futures = {executor.submit(self.check, domain): domain for domain in domains}
            for future in as_completed(futures):
                domain = futures[future]
                try:
                    results[domain] = future.result()
                except Exception as exc:
                    results[domain] = HTTPResult(
                        domain=domain,
                        status="error",
                        error=f"{type(exc).__name__}: {exc}",
                    )
        return results
