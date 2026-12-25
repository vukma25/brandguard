from __future__ import annotations

import json
from pathlib import Path

import yaml

from brandguard.core.schemas import DatasetItem
from brandguard.discovery.domain_normalizer import normalize_domain


class DatasetLoader:
    def load(self, dataset: Path) -> list[DatasetItem]:
        dataset = dataset.resolve()
        if not dataset.exists():
            raise FileNotFoundError(f"Dataset not found: {dataset}")
        if dataset.is_dir():
            manifest = dataset / "manifest.yaml"
            if not manifest.exists():
                manifest = dataset / "manifest.json"
        else:
            manifest = dataset

        if not manifest.exists():
            raise FileNotFoundError(f"Dataset manifest not found: {manifest}")

        if manifest.suffix.lower() in (".yaml", ".yml"):
            data = yaml.safe_load(manifest.read_text(encoding="utf-8")) or {}
        elif manifest.suffix.lower() == ".json":
            data = json.loads(manifest.read_text(encoding="utf-8"))
        else:
            raise ValueError("Dataset manifest must be YAML or JSON")

        if isinstance(data, list):
            records = data
        elif isinstance(data, dict):
            samples = data.get("samples")
            if isinstance(samples, list) and data.get("legitimate_domain"):
                return self._load_website_samples(data, samples, manifest.parent)
            records = data.get("items") or data.get("entries") or []
        else:
            raise ValueError("Dataset manifest must contain a list or an items/entries mapping")

        items: list[DatasetItem] = []
        base = manifest.parent
        for index, record in enumerate(records):
            if not isinstance(record, dict):
                raise ValueError(f"Dataset item {index} must be a mapping")
            origin = normalize_domain(str(record.get("origin_domain") or record.get("origin") or ""))
            domain = normalize_domain(str(record.get("domain") or record.get("candidate") or ""))
            label = self._normalize_label(record.get("label"), domain)

            item = {
                "domain": domain,
                "origin_domain": origin,
                "label": label,
                "url": record.get("url"),
                "origin_url": record.get("origin_url"),
                "risk_score": record.get("risk_score"),
                "html_similarity": record.get("html_similarity"),
                "text_similarity": record.get("text_similarity"),
                "visual_similarity": record.get("visual_similarity"),
                "logo_similarity": record.get("logo_similarity"),
                "metadata": record.get("metadata") or {},
            }
            for key in ("html_path", "origin_html_path", "screenshot_path", "origin_screenshot_path"):
                value = record.get(key)
                if value:
                    resolved = (base / str(value)).resolve()
                    item[key] = str(resolved)
                else:
                    item[key] = None
            items.append(DatasetItem.model_validate(item))
        return items

    def _load_website_samples(
        self,
        manifest_data: dict,
        samples: list,
        candidate_root: Path,
    ) -> list[DatasetItem]:
        origin_domain = normalize_domain(str(manifest_data["legitimate_domain"]))
        origin_html = (candidate_root.parent / "origin" / "index.html").resolve()
        if not origin_html.is_file():
            raise FileNotFoundError(f"Origin HTML not found: {origin_html}")

        items: list[DatasetItem] = []
        resolved_root = candidate_root.resolve()
        metadata_keys = (
            "group",
            "expected_alert",
            "similarity",
            "difficulty",
            "js_rendered",
            "render_delay_ms",
            "render_mode",
            "technique",
            "purpose",
            "changes",
            "plaintext_brand",
        )
        for index, sample in enumerate(samples):
            if not isinstance(sample, dict):
                raise ValueError(f"Website sample {index} must be a mapping")
            source_domain = str(sample.get("domain") or "")
            domain = normalize_domain(source_domain)
            if domain == origin_domain:
                continue
            site_dir = (candidate_root / source_domain).resolve()
            try:
                site_dir.relative_to(resolved_root)
            except ValueError as exc:
                raise ValueError(
                    f"Website sample path escapes candidate dataset: {source_domain}"
                ) from exc
            html_path = site_dir / "index.html"
            if not html_path.is_file():
                raise FileNotFoundError(
                    f"Website sample HTML not found for {domain}: {html_path}"
                )

            expected_alert = sample.get("expected_alert")
            if not isinstance(expected_alert, bool):
                raise ValueError(
                    f"Website sample {domain} must define boolean expected_alert"
                )
            metadata = {
                "dataset_format": "website-samples",
                "dataset_name": manifest_data.get("name"),
                "dnstwist_domain": manifest_data.get("dnstwist_domain"),
                "source_label": sample.get("label"),
                **{
                    key: sample[key]
                    for key in metadata_keys
                    if key in sample
                },
            }
            items.append(DatasetItem.model_validate({
                "domain": domain,
                "origin_domain": origin_domain,
                "label": "suspicious" if expected_alert else "benign",
                "url": f"http://{domain}/",
                "origin_url": manifest_data.get("legitimate_url"),
                "html_path": str(html_path),
                "origin_html_path": str(origin_html),
                "metadata": metadata,
            }))
        if not items:
            raise ValueError("Website dataset manifest contains no samples")
        return items

    @staticmethod
    def _normalize_label(value: object, domain: str) -> str:
        label = str(value or "").strip().lower()
        if label in ("benign", "legitimate", "negative", "hard_negative"):
            return "benign"
        if label in ("suspicious", "malicious", "positive", "phishing"):
            return "suspicious"
        raise ValueError(f"Invalid dataset label for {domain}: {label}")
