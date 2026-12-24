from pathlib import Path

from PIL import Image, ImageOps
import imagehash


def _open_image(path: str | Path) -> Image.Image | None:
    try:
        image = Image.open(path).convert("RGB")
        return ImageOps.fit(image, (320, 320), method=Image.Resampling.LANCZOS)
    except (OSError, ValueError):
        return None


def perceptual_similarity(origin_path: str | Path | None, candidate_path: str | Path | None) -> tuple[float | None, float | None]:
    if not origin_path or not candidate_path:
        return None, None
    origin = _open_image(origin_path)
    candidate = _open_image(candidate_path)
    if origin is None or candidate is None:
        return None, None

    phash_origin = imagehash.phash(origin)
    phash_candidate = imagehash.phash(candidate)
    phash_distance = phash_origin - phash_candidate
    phash_score = max(0.0, 1.0 - phash_distance / 64.0)

    dhash_origin = imagehash.dhash(origin)
    dhash_candidate = imagehash.dhash(candidate)
    dhash_distance = dhash_origin - dhash_candidate
    dhash_score = max(0.0, 1.0 - dhash_distance / 64.0)
    return phash_score, dhash_score
