from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Iterable

from sqlalchemy.orm import Session

from brandguard.core.schemas import RiskAssessment, SimilarityResult
from brandguard.storage.models import RiskAssessment as RiskAssessmentModel


class RiskScorer:
    def __init__(
        self,
        weights,
        thresholds,
        session: Session | None = None,
        scan_id: int | None = None,
    ) -> None:
        self.weights = {
            "html": float(weights.html),
            "text": float(weights.text),
            "visual": float(weights.visual),
            "logo": float(weights.logo),
        }
        self.thresholds = thresholds
        self.session = session
        self.scan_id = scan_id

    def score(self, similarity: SimilarityResult) -> RiskAssessment:
        values = {
            "html": similarity.html_similarity,
            "text": similarity.text_similarity,
            "visual": similarity.visual_similarity,
            "logo": similarity.logo_similarity,
        }
        available = [
            feature
            for feature, value in values.items()
            if value is not None and 0.0 <= float(value) <= 1.0
        ]
        missing = [feature for feature in self.weights if feature not in available]

        if not available:
            assessment = RiskAssessment(
                domain=similarity.domain,
                risk_score=None,
                feature_coverage=0.0,
                risk_level="UNKNOWN",
                available_features=[],
                missing_features=missing,
                evidence={"reason": "No valid core similarity features were available"},
            )
        else:
            available_weight = sum(self.weights[feature] for feature in available)
            risk_score = sum(
                self.weights[feature] * float(values[feature])
                for feature in available
            ) / available_weight
            feature_coverage = available_weight / sum(self.weights.values())
            assessment = RiskAssessment(
                domain=similarity.domain,
                risk_score=max(0.0, min(1.0, risk_score)),
                feature_coverage=max(0.0, min(1.0, feature_coverage)),
                risk_level=self.level(risk_score),
                available_features=available,
                missing_features=missing,
                evidence={
                    "html": similarity.html_similarity,
                    "text": similarity.text_similarity,
                    "visual": similarity.visual_similarity,
                    "logo": similarity.logo_similarity,
                    "missing_features": missing,
                },
            )

        if self.session is not None and self.scan_id is not None:
            self._store(assessment)
        return assessment

    def score_many(self, similarities: Iterable[SimilarityResult]) -> dict[str, RiskAssessment]:
        items = list(similarities)
        results = {}
        for start in range(0, len(items), 25):
            batch = items[start:start + 25]
            for similarity in batch:
                assessment = self.score(similarity)
                results[similarity.domain] = assessment
            if self.session is not None:
                self.session.commit()
        return results

    def level(self, score: float) -> str:
        if score < float(self.thresholds.low):
            return "LOW"
        if score < float(self.thresholds.medium):
            return "MEDIUM"
        if score < float(self.thresholds.high):
            return "HIGH"
        return "CRITICAL"

    def _store(self, assessment: RiskAssessment) -> None:
        model = RiskAssessmentModel(
            scan_id=self.scan_id,
            candidate_domain=assessment.domain,
            risk_score=assessment.risk_score,
            feature_coverage=assessment.feature_coverage,
            risk_level=assessment.risk_level,
            available_features_json=json.dumps(assessment.available_features),
            missing_features_json=json.dumps(assessment.missing_features),
            evidence_json=json.dumps(assessment.evidence, ensure_ascii=False),
            checked_at=datetime.now(timezone.utc),
        )
        self.session.add(model)
