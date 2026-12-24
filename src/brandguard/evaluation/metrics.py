from __future__ import annotations

import math
from typing import Iterable


def binary_metrics(
    labels: Iterable[str],
    scores: Iterable[float | None],
    threshold: float = 0.5,
) -> dict:
    label_list = list(labels)
    score_list = list(scores)
    if len(label_list) != len(score_list):
        raise ValueError("Labels and scores must have the same length")
    pairs = [
        (label, score)
        for label, score in zip(label_list, score_list)
        if score is not None and math.isfinite(float(score))
    ]
    if not pairs:
        return {
            "count": 0,
            "accuracy": None,
            "precision": None,
            "recall": None,
            "f1": None,
            "roc_auc": None,
            "confusion_matrix": {"tp": 0, "tn": 0, "fp": 0, "fn": 0},
        }

    tp = tn = fp = fn = 0
    for label, score in pairs:
        predicted = float(score) >= threshold
        actual = label.lower() in ("suspicious", "malicious", "phishing", "positive")
        if predicted and actual:
            tp += 1
        elif not predicted and not actual:
            tn += 1
        elif predicted:
            fp += 1
        else:
            fn += 1

    accuracy = (tp + tn) / len(pairs)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0

    return {
        "count": len(pairs),
        "accuracy": accuracy,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "roc_auc": roc_auc(pairs),
        "confusion_matrix": {"tp": tp, "tn": tn, "fp": fp, "fn": fn},
    }


def roc_auc(pairs: list[tuple[str, float]]) -> float | None:
    positives = [float(score) for label, score in pairs if label.lower() in ("suspicious", "malicious", "phishing", "positive")]
    negatives = [float(score) for label, score in pairs if label.lower() in ("benign", "legitimate", "negative")]
    if not positives or not negatives:
        return None
    wins = 0.0
    for positive in positives:
        for negative in negatives:
            if positive > negative:
                wins += 1
            elif positive == negative:
                wins += 0.5
    return wins / (len(positives) * len(negatives))
