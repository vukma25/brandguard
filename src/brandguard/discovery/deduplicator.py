from collections.abc import Iterable

from brandguard.core.schemas import DnstwistDomain


def deduplicate(candidates: Iterable[DnstwistDomain], brand_domain: str) -> list[DnstwistDomain]:
    seen: set[str] = set()
    result: list[DnstwistDomain] = []
    for candidate in candidates:
        domain = candidate.domain.strip().rstrip(".").lower()
        if not domain or domain == brand_domain.lower() or domain in seen:
            continue
        seen.add(domain)
        candidate.domain = domain
        result.append(candidate)
    return result


def limit_candidates(
    candidates: list[DnstwistDomain],
    max_candidates: int | None,
) -> list[DnstwistDomain]:
    if max_candidates is None:
        return candidates
    if max_candidates < 1:
        raise ValueError("max_candidates must be at least 1")
    return candidates[:max_candidates]
