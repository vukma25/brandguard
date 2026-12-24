from __future__ import annotations

import json
from pathlib import Path

from brandguard.core.schemas import DatasetItem
from brandguard.evaluation.metrics import binary_metrics


CORE_FEATURES = ("html", "text", "visual", "logo")


class Evaluator:
    def __init__(self, threshold: float = 0.5) -> None:
        self.threshold = threshold

    def evaluate(self, items: list[DatasetItem]) -> dict:
        baseline_scores = []
        for item in items:
            score = self._baseline_score(item)
            baseline_scores.append(score)

        labels = [item.label for item in items]
        baseline = binary_metrics(labels, baseline_scores, self.threshold)
        ablations = {}
        for removed in CORE_FEATURES:
            scores = [self._baseline_score(item, removed_feature=removed) for item in items]
            ablations[f"without_{removed}"] = binary_metrics(labels, scores, self.threshold)

        return {
            "dataset_size": len(items),
            "threshold": self.threshold,
            "baseline": baseline,
            "ablation": ablations,
        }

    def write_report(self, report: dict, output: Path) -> Path:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        return output

    @staticmethod
    def _baseline_score(item: DatasetItem, removed_feature: str | None = None) -> float | None:
        if item.risk_score is not None:
            score = float(item.risk_score)
        else:
            features = {
                "html": item.html_similarity,
                "text": item.text_similarity,
                "visual": item.visual_similarity,
                "logo": item.logo_similarity,
            }
            if removed_feature:
                features[removed_feature] = None
            values = [
                float(value)
                for value in features.values()
                if value is not None
            ]
            if not values:
                return None
            score = sum(values) / len(values)

        if removed_feature:
            values = {
                "html": item.html_similarity,
                "text": item.text_similarity,
                "visual": item.visual_similarity,
                "logo": item.logo_similarity,
            }
            values.pop(removed_feature, None)
            available = [float(value) for value in values.values() if value is not None]
            if available:
                score = sum(available) / len(available)
            else:
                return None
        return max(0.0, min(1.0, score))
