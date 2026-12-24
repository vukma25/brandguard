from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, model_validator


class AppConfig(BaseModel):
    name: str = "BrandGuard"
    output_dir: Path = Path("./reports")
    data_dir: Path = Path("./data")
    database: Path = Path("./data/brandguard.db")


class DnstwistConfig(BaseModel):
    use_full_features: bool = True
    use_lsh: bool = True
    use_phash: bool = True
    check_dns: bool = True


class NetworkConfig(BaseModel):
    timeout: float = Field(10.0, gt=0)
    concurrency: int = Field(10, ge=1, le=100)
    max_redirects: int = Field(5, ge=0)
    retries: int = Field(2, ge=0)
    allow_private_network: bool = False
    local_testing_mode: bool = False
    cache_ttl_seconds: int = Field(3600, ge=0)
    dns_timeout: float = Field(5.0, gt=0)


class CrawlerConfig(BaseModel):
    provider: str = "firecrawl"
    mode: str = "cloud"
    base_url: str = "http://localhost:3002"
    api_key_env: str = "FC_API_KEY"
    api_endpoint_env: str = "FC_ENDPOINT"
    timeout: float = Field(45.0, gt=0)
    retries: int = Field(0, ge=0, le=5)
    concurrency: int = Field(3, ge=1, le=20)
    max_redirects: int = Field(5, ge=0)
    max_response_size_mb: int = Field(10, ge=1)
    allow_private_network: bool = False
    local_testing_mode: bool = False
    cache_ttl_seconds: int = Field(3600, ge=0)
    formats: list[str] = Field(
        default_factory=lambda: [
            "markdown",
            "html",
            "rawHtml",
            "links",
            "images",
            "screenshot",
        ]
    )


class HtmlSimilarityConfig(BaseModel):
    use_ssdeep: bool = True
    use_tlsh: bool = True
    use_dom_cosine: bool = True


class TextSimilarityConfig(BaseModel):
    use_tfidf: bool = True
    use_char_ngrams: bool = True


class VisualSimilarityConfig(BaseModel):
    use_phash: bool = True
    use_dhash: bool = False


class LogoSimilarityConfig(BaseModel):
    use_phash: bool = True
    use_hsv: bool = True


class SimilarityConfig(BaseModel):
    html: HtmlSimilarityConfig = Field(default_factory=HtmlSimilarityConfig)
    text: TextSimilarityConfig = Field(default_factory=TextSimilarityConfig)
    visual: VisualSimilarityConfig = Field(default_factory=VisualSimilarityConfig)
    logo: LogoSimilarityConfig = Field(default_factory=LogoSimilarityConfig)


class RiskWeights(BaseModel):
    html: float = Field(0.35, ge=0, le=1)
    text: float = Field(0.28, ge=0, le=1)
    visual: float = Field(0.27, ge=0, le=1)
    logo: float = Field(0.10, ge=0, le=1)

    @model_validator(mode="after")
    def weights_sum_to_one(self) -> "RiskWeights":
        if abs(sum((self.html, self.text, self.visual, self.logo)) - 1.0) > 1e-6:
            raise ValueError("risk scoring weights must sum to 1")
        return self


class RiskThresholds(BaseModel):
    low: float = Field(0.30, ge=0, le=1)
    medium: float = Field(0.50, ge=0, le=1)
    high: float = Field(0.70, ge=0, le=1)
    critical: float = Field(0.85, ge=0, le=1)

    @model_validator(mode="after")
    def ordered_thresholds(self) -> "RiskThresholds":
        values = (self.low, self.medium, self.high, self.critical)
        if tuple(sorted(values)) != values:
            raise ValueError("risk thresholds must be in ascending order")
        return self


class RiskScoringConfig(BaseModel):
    weights: RiskWeights = Field(default_factory=RiskWeights)
    thresholds: RiskThresholds = Field(default_factory=RiskThresholds)


class WhitelistConfig(BaseModel):
    file: Path = Path("./config/whitelist.yaml")


class OptimizationConfig(BaseModel):
    batch_size: int = Field(25, ge=1, le=500)
    cache_cleanup_ttl_seconds: int = Field(86400, ge=60)
    snapshot_retention_days: int = Field(30, ge=1)
    sqlite_wal: bool = True
    profile: bool = False


class BrandGuardConfig(BaseModel):
    app: AppConfig = Field(default_factory=AppConfig)
    dnstwist: DnstwistConfig = Field(default_factory=DnstwistConfig)
    network: NetworkConfig = Field(default_factory=NetworkConfig)
    crawler: CrawlerConfig = Field(default_factory=CrawlerConfig)
    similarity: SimilarityConfig = Field(default_factory=SimilarityConfig)
    risk_scoring: RiskScoringConfig = Field(default_factory=RiskScoringConfig)
    whitelist: WhitelistConfig = Field(default_factory=WhitelistConfig)
    optimization: OptimizationConfig = Field(default_factory=OptimizationConfig)


def load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"Configuration file not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        raise ValueError("Configuration root must be a mapping")
    return data


def load_config(path: Path | None = None) -> BrandGuardConfig:
    if path is None:
        return BrandGuardConfig()
    return BrandGuardConfig.model_validate(load_yaml(path))
