from pathlib import Path

import yaml

from brandguard.discovery.domain_normalizer import normalize_domain


class Whitelist:
    def __init__(self, domains: set[str] | None = None) -> None:
        self.domains = {domain.lower().rstrip(".") for domain in domains or set()}

    @classmethod
    def from_yaml(cls, path: Path) -> "Whitelist":
        if not path.exists():
            raise FileNotFoundError(f"Whitelist file not found: {path}")
        with path.open("r", encoding="utf-8") as handle:
            data = yaml.safe_load(handle) or {}
        if not isinstance(data, dict):
            raise ValueError("Whitelist root must be a mapping")
        domains: set[str] = set()
        for value in data.get("domains", []):
            try:
                domains.add(normalize_domain(str(value)))
            except ValueError:
                continue
        return cls(domains)

    def contains(self, domain: str) -> bool:
        domain = domain.lower().rstrip(".")
        return domain in self.domains or any(
            domain.endswith("." + whitelisted) for whitelisted in self.domains
        )
