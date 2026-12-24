from datetime import datetime, timezone
from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from brandguard.storage.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Scan(Base):
    __tablename__ = "scans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    brand_domain: Mapped[str] = mapped_column(String(253), index=True)
    status: Mapped[str] = mapped_column(String(32), default="running")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    domains: Mapped[list["Domain"]] = relationship(back_populates="scan", cascade="all, delete-orphan")


class Domain(Base):
    __tablename__ = "domains"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scan_id: Mapped[int] = mapped_column(ForeignKey("scans.id"), index=True)
    candidate_domain: Mapped[str] = mapped_column(String(253), index=True)
    fuzzer: Mapped[str | None] = mapped_column(String(128), nullable=True)
    raw_json: Mapped[str] = mapped_column(Text)
    scan: Mapped[Scan] = relationship(back_populates="domains")


class NetworkCheck(Base):
    __tablename__ = "network_checks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scan_id: Mapped[int] = mapped_column(ForeignKey("scans.id"), index=True)
    candidate_domain: Mapped[str] = mapped_column(String(253), index=True)
    dns_status: Mapped[str] = mapped_column(String(32), default="unknown")
    dns_records_json: Mapped[str] = mapped_column(Text, default="{}")
    http_status: Mapped[str] = mapped_column(String(32), default="unknown")
    http_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    http_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    redirect_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class NetworkCache(Base):
    __tablename__ = "network_cache"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    domain: Mapped[str] = mapped_column(String(253), unique=True, index=True)
    dns_status: Mapped[str] = mapped_column(String(32), default="unknown")
    dns_records_json: Mapped[str] = mapped_column(Text, default="{}")
    http_status: Mapped[str] = mapped_column(String(32), default="unknown")
    http_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    http_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    redirect_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CrawlResult(Base):
    __tablename__ = "crawl_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scan_id: Mapped[int] = mapped_column(ForeignKey("scans.id"), index=True)
    domain: Mapped[str] = mapped_column(String(253), index=True)
    url: Mapped[str] = mapped_column(String(2048))
    status: Mapped[str] = mapped_column(String(32), default="pending")
    status_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    markdown_path: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    html_path: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    screenshot_path: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    links_json: Mapped[str] = mapped_column(Text, default="[]")
    images_json: Mapped[str] = mapped_column(Text, default="[]")
    metadata_json: Mapped[str] = mapped_column(Text, default="{}")
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SimilarityResult(Base):
    __tablename__ = "similarity_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scan_id: Mapped[int] = mapped_column(ForeignKey("scans.id"), index=True)
    candidate_domain: Mapped[str] = mapped_column(String(253), index=True)
    html_similarity: Mapped[float | None] = mapped_column(Float, nullable=True)
    html_ssdeep: Mapped[float | None] = mapped_column(Float, nullable=True)
    html_tlsh: Mapped[float | None] = mapped_column(Float, nullable=True)
    html_dom_cosine: Mapped[float | None] = mapped_column(Float, nullable=True)
    text_similarity: Mapped[float | None] = mapped_column(Float, nullable=True)
    text_tfidf: Mapped[float | None] = mapped_column(Float, nullable=True)
    text_char_ngram: Mapped[float | None] = mapped_column(Float, nullable=True)
    visual_similarity: Mapped[float | None] = mapped_column(Float, nullable=True)
    visual_phash: Mapped[float | None] = mapped_column(Float, nullable=True)
    visual_dhash: Mapped[float | None] = mapped_column(Float, nullable=True)
    logo_similarity: Mapped[float | None] = mapped_column(Float, nullable=True)
    logo_phash: Mapped[float | None] = mapped_column(Float, nullable=True)
    logo_hsv: Mapped[float | None] = mapped_column(Float, nullable=True)
    missing_features_json: Mapped[str] = mapped_column(Text, default="[]")
    evidence_json: Mapped[str] = mapped_column(Text, default="{}")
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class RiskAssessment(Base):
    __tablename__ = "risk_assessments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scan_id: Mapped[int] = mapped_column(ForeignKey("scans.id"), index=True)
    candidate_domain: Mapped[str] = mapped_column(String(253), index=True)
    risk_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    feature_coverage: Mapped[float] = mapped_column(Float, default=0.0)
    risk_level: Mapped[str] = mapped_column(String(32), default="UNKNOWN")
    available_features_json: Mapped[str] = mapped_column(Text, default="[]")
    missing_features_json: Mapped[str] = mapped_column(Text, default="[]")
    evidence_json: Mapped[str] = mapped_column(Text, default="{}")
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class DatasetLabel(Base):
    __tablename__ = "dataset_labels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_name: Mapped[str] = mapped_column(String(255), index=True)
    domain: Mapped[str] = mapped_column(String(253), index=True)
    origin_domain: Mapped[str] = mapped_column(String(253), index=True)
    label: Mapped[str] = mapped_column(String(32), index=True)
    source_path: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    metadata_json: Mapped[str] = mapped_column(Text, default="{}")
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ProcessingError(Base):
    __tablename__ = "processing_errors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scan_id: Mapped[int] = mapped_column(ForeignKey("scans.id"), index=True)
    domain: Mapped[str | None] = mapped_column(String(253), nullable=True, index=True)
    stage: Mapped[str] = mapped_column(String(64), index=True)
    error_type: Mapped[str] = mapped_column(String(128))
    message: Mapped[str] = mapped_column(Text)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
