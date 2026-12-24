from pathlib import Path

import cv2
import imagehash
import numpy as np
from PIL import Image, ImageOps


def _prepare(path: str | Path) -> tuple[Image.Image, np.ndarray] | None:
    try:
        image = Image.open(path).convert("RGB")
        image = ImageOps.contain(image, (256, 256))
        canvas = Image.new("RGB", (256, 256), "white")
        canvas.paste(image, ((256 - image.width) // 2, (256 - image.height) // 2))
        array = np.asarray(canvas)
        return canvas, cv2.cvtColor(array, cv2.COLOR_RGB2HSV)
    except (OSError, ValueError):
        return None


def logo_similarity(origin_path: str | Path | None, candidate_path: str | Path | None) -> tuple[float | None, float | None]:
    if not origin_path or not candidate_path:
        return None, None
    origin = _prepare(origin_path)
    candidate = _prepare(candidate_path)
    if origin is None or candidate is None:
        return None, None

    origin_image, origin_hsv = origin
    candidate_image, candidate_hsv = candidate
    phash_distance = imagehash.phash(origin_image) - imagehash.phash(candidate_image)
    phash_score = max(0.0, 1.0 - phash_distance / 64.0)

    origin_hist = cv2.calcHist([origin_hsv], [0, 1], None, [32, 32], [0, 180, 0, 256])
    candidate_hist = cv2.calcHist([candidate_hsv], [0, 1], None, [32, 32], [0, 180, 0, 256])
    cv2.normalize(origin_hist, origin_hist)
    cv2.normalize(candidate_hist, candidate_hist)
    hsv_score = float(cv2.compareHist(origin_hist, candidate_hist, cv2.HISTCMP_CORREL))
    hsv_score = max(0.0, min(1.0, (hsv_score + 1.0) / 2.0))
    return phash_score, hsv_score
