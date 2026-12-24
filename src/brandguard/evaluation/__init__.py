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
            label = str(record.get("label") or "").strip().lower()
            if label not in ("benign", "suspicious", "malicious", "legitimate"):
                raise ValueError(f"Invalid dataset label for {domain}: {label}")
            normalized_label = "benign" if label in ("benign", "legitimate") else "suspicious"

            item = {
                "domain": domain,
                "origin_domain": origin,
                "label": normalized_label,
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
