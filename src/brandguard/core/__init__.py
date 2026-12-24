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


class BrandGuardConfig(BaseModel):
    app: AppConfig = Field(default_factory=AppConfig)
    dnstwist: DnstwistConfig = Field(default_factory=DnstwistConfig)
    risk_scoring: RiskScoringConfig = Field(default_factory=RiskScoringConfig)
    whitelist: WhitelistConfig = Field(default_factory=WhitelistConfig)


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
