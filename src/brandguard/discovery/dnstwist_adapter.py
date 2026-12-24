from __future__ import annotations

import os
import io
import contextlib
from typing import Any

from brandguard.core.schemas import DnstwistDomain


class DnstwistAdapter:
    def __init__(self) -> None:
        self._module = None

    def discover(
        self,
        domain: str,
        check_dns: bool = True,
        use_lsh: bool = True,
        use_phash: bool = True,
        threads: int = 20,
    ) -> list[DnstwistDomain]:
        try:
            import dnstwist
        except ImportError as exc:
            raise RuntimeError(
                "dnstwist is not installed. Install the project with dnstwist[full]."
            ) from exc

        self._module = dnstwist
        run = getattr(dnstwist, "run", None)
        if not callable(run):
            raise RuntimeError(
                "The installed dnstwist package does not expose dnstwist.run(). "
                f"Available API symbols: {sorted(name for name in dir(dnstwist) if not name.startswith('_'))}"
            )

        kwargs = self._build_supported_kwargs(domain, check_dns, use_lsh, use_phash, threads)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            raw_results = run(**kwargs)
        if raw_results is None:
            return []
        if isinstance(raw_results, dict):
            raw_results = [raw_results]

        normalized = []
        for raw in raw_results:
            if isinstance(raw, dict):
                normalized.append(self._normalize_result(raw))
        return normalized

    def discover_offline(self, domain: str) -> list[DnstwistDomain]:
        try:
            import dnstwist
        except ImportError as exc:
            raise RuntimeError(
                "dnstwist is not installed. Install the project with dnstwist[full]."
            ) from exc

        fuzzer_type = getattr(dnstwist, "Fuzzer", None)
        if fuzzer_type is None:
            raise RuntimeError(
                "The installed dnstwist package does not expose its local Fuzzer API."
            )

        fuzzer = fuzzer_type(domain)
        fuzzer.generate()
        return [
            self._normalize_result(dict(permutation))
            for permutation in fuzzer.permutations()
        ]

    def _build_supported_kwargs(
        self,
        domain: str,
        check_dns: bool,
        use_lsh: bool,
        use_phash: bool,
        threads: int,
    ) -> dict[str, Any]:
        kwargs: dict[str, Any] = {
            "domain": domain,
            "format": "json",
            "threads": max(1, threads),
        }
        if check_dns:
            kwargs["registered"] = True
        if use_lsh:
            kwargs["lsh"] = "ssdeep"
        if use_phash and os.name == "posix":
            kwargs["phash"] = True
        return kwargs

    def _normalize_result(self, raw: dict[str, Any]) -> DnstwistDomain:
        values = raw
        dns_a = self._as_list(values.get("dns_a"))
        dns_aaaa = self._as_list(values.get("dns_aaaa"))
        dns_ns = self._as_list(values.get("dns_ns"))
        dns_mx = self._as_list(values.get("dns_mx"))
        dns_cname = self._as_list(values.get("dns_cname"))

        score = values.get("ssdeep_score")
        if score is None:
            score = values.get("ssdeep")
        phash_score = values.get("phash_score")
        if phash_score is None:
            phash_score = values.get("phash")

        return DnstwistDomain(
            domain=str(values.get("domain", "")),
            fuzzer=values.get("fuzzer"),
            dns_a=dns_a,
            dns_aaaa=dns_aaaa,
            dns_ns=dns_ns,
            dns_mx=dns_mx,
            dns_cname=dns_cname,
            ssdeep_score=self._as_optional_float(score),
            ssdeep=self._as_optional_text(values.get("ssdeep")),
            tls_score=self._as_optional_float(
                values.get("tlsh") or values.get("tlsx") or values.get("tls_score")
            ),
            tls=self._as_optional_text(values.get("tlsh") or values.get("tlsx") or values.get("tls")),
            phash_score=self._as_optional_float(phash_score),
            phash=self._as_optional_text(values.get("phash")),
            raw=values,
        )

    @staticmethod
    def _as_list(value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, (list, tuple, set)):
            return [str(item) for item in value]
        return [str(value)]

    @staticmethod
    def _as_optional_float(value: Any) -> float | None:
        if value is None:
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _as_optional_text(value: Any) -> str | None:
        if value is None:
            return None
        text = str(value).strip()
        return text or None
