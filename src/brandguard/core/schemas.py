from typing import Any
from pydantic import BaseModel, ConfigDict, Field


class DnstwistDomain(BaseModel):
    model_config = ConfigDict(extra="allow")

    domain: str
    fuzzer: str | None = None
    dns_a: list[str] = Field(default_factory=list)
    dns_aaaa: list[str] = Field(default_factory=list)
    dns_ns: list[str] = Field(default_factory=list)
    dns_mx: list[str] = Field(default_factory=list)
    dns_cname: list[str] = Field(default_factory=list)
    ssdeep_score: float | None = None
    ssdeep: str | None = None
    tls_score: float | None = None
    tls: str | None = None
    phash_score: float | None = None
    phash: str | None = None
    raw: dict[str, Any] = Field(default_factory=dict)


class DNSResult(BaseModel):
    domain: str
    status: str
    a: list[str] = Field(default_factory=list)
    aaaa: list[str] = Field(default_factory=list)
    cname: list[str] = Field(default_factory=list)
    ns: list[str] = Field(default_factory=list)
    mx: list[str] = Field(default_factory=list)
    error: str | None = None


class HTTPResult(BaseModel):
    domain: str
    status: str
    url: str | None = None
    status_code: int | None = None
    redirect_url: str | None = None
    error: str | None = None


class CrawlResult(BaseModel):
    domain: str
    url: str
    status: str
    status_code: int | None = None
    markdown: str | None = None
    html: str | None = None
    cleaned_html: str | None = None
    links: list[str] = Field(default_factory=list)
    images: list[str] = Field(default_factory=list)
    screenshot_path: str | None = None
    html_path: str | None = None
    markdown_path: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None


class SimilarityResult(BaseModel):
    domain: str
    html_similarity: float | None = None
    html_ssdeep: float | None = None
    html_tlsh: float | None = None
    html_dom_cosine: float | None = None
    text_similarity: float | None = None
    text_tfidf: float | None = None
    text_char_ngram: float | None = None
    visual_similarity: float | None = None
    visual_phash: float | None = None
    visual_dhash: float | None = None
    logo_similarity: float | None = None
    logo_phash: float | None = None
    logo_hsv: float | None = None
    missing_features: list[str] = Field(default_factory=list)
    evidence: dict[str, Any] = Field(default_factory=dict)


class RiskAssessment(BaseModel):
    domain: str
    risk_score: float | None = None
    feature_coverage: float = 0.0
    risk_level: str = "UNKNOWN"
    available_features: list[str] = Field(default_factory=list)
    missing_features: list[str] = Field(default_factory=list)
    evidence: dict[str, Any] = Field(default_factory=dict)


class DatasetItem(BaseModel):
    domain: str
    origin_domain: str
    label: str
    url: str | None = None
    origin_url: str | None = None
    html_path: str | None = None
    origin_html_path: str | None = None
    screenshot_path: str | None = None
    origin_screenshot_path: str | None = None
    risk_score: float | None = None
    html_similarity: float | None = None
    text_similarity: float | None = None
    visual_similarity: float | None = None
    logo_similarity: float | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
