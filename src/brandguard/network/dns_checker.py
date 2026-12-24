from __future__ import annotations

import dns.exception
import dns.resolver

from brandguard.core.schemas import DNSResult


class DNSChecker:
    def __init__(self, timeout: float = 5.0) -> None:
        self.resolver = dns.resolver.Resolver()
        self.resolver.timeout = timeout
        self.resolver.lifetime = timeout

    def check(self, domain: str) -> DNSResult:
        records: dict[str, list[str]] = {
            "A": [],
            "AAAA": [],
            "CNAME": [],
            "NS": [],
            "MX": [],
        }
        for record_type in records:
            try:
                answers = self.resolver.resolve(domain, record_type, lifetime=self.resolver.lifetime)
                records[record_type] = [str(answer).rstrip(".") for answer in answers]
            except dns.resolver.NXDOMAIN:
                continue
            except (dns.resolver.NoAnswer, dns.resolver.NoNameservers, dns.exception.DNSException):
                continue

        registered = any(records.values())
        return DNSResult(
            domain=domain,
            status="resolved" if registered else "unresolved",
            a=records["A"],
            aaaa=records["AAAA"],
            cname=records["CNAME"],
            ns=records["NS"],
            mx=records["MX"],
        )
