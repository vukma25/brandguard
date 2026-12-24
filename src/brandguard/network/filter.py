from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed

from brandguard.core.schemas import DNSResult
from brandguard.network.dns_checker import DNSChecker


def run_dns_precheck(
    domains: list[str],
    timeout: float = 5.0,
    concurrency: int = 10,
) -> dict[str, DNSResult]:
    checker = DNSChecker(timeout=timeout)
    results: dict[str, DNSResult] = {}
    with ThreadPoolExecutor(max_workers=concurrency) as executor:
        futures = {executor.submit(checker.check, domain): domain for domain in domains}
        for future in as_completed(futures):
            domain = futures[future]
            try:
                results[domain] = future.result()
            except Exception as exc:
                results[domain] = DNSResult(
                    domain=domain,
                    status="error",
                    error=f"{type(exc).__name__}: {exc}",
                )
    return results
