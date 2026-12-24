from __future__ import annotations

from collections import Counter
from html import unescape
import re

from bs4 import BeautifulSoup


def normalize_html(html: str) -> str:
    soup = BeautifulSoup(html or "", "lxml")
    for tag in soup(["script", "style", "noscript", "template"]):
        tag.decompose()
    text = unescape(soup.get_text(" ", strip=True))
    text = re.sub(r"\s+", " ", text)
    tags = " ".join(tag.name for tag in soup.find_all())
    return f"{tags} {text}".strip().lower()


def dom_cosine(origin_html: str, candidate_html: str) -> float | None:
    if not origin_html or not candidate_html:
        return None
    origin_soup = BeautifulSoup(origin_html, "lxml")
    candidate_soup = BeautifulSoup(candidate_html, "lxml")
    origin_tokens = Counter(
        f"{tag.name}:{tag.get('id', '')}:{':'.join(sorted(tag.get('class', [])))}"
        for tag in origin_soup.find_all()
    )
    candidate_tokens = Counter(
        f"{tag.name}:{tag.get('id', '')}:{':'.join(sorted(tag.get('class', [])))}"
        for tag in candidate_soup.find_all()
    )
    if not origin_tokens or not candidate_tokens:
        return None
    terms = set(origin_tokens) | set(candidate_tokens)
    dot = sum(origin_tokens[term] * candidate_tokens[term] for term in terms)
    origin_norm = sum(value * value for value in origin_tokens.values()) ** 0.5
    candidate_norm = sum(value * value for value in candidate_tokens.values()) ** 0.5
    return dot / (origin_norm * candidate_norm) if origin_norm and candidate_norm else None


def lsh_similarity(origin_html: str, candidate_html: str) -> tuple[float | None, float | None]:
    ssdeep_score = None
    tlsh_score = None
    normalized_origin = normalize_html(origin_html)
    normalized_candidate = normalize_html(candidate_html)
    if not normalized_origin or not normalized_candidate:
        return None, None

    try:
        import ppdeep
        origin_hash = ppdeep.hash(normalized_origin.encode("utf-8"))
        candidate_hash = ppdeep.hash(normalized_candidate.encode("utf-8"))
        if origin_hash and candidate_hash:
            ssdeep_score = float(ppdeep.compare(origin_hash, candidate_hash)) / 100.0
    except (ImportError, AttributeError, ValueError):
        ssdeep_score = None

    try:
        import tlsh
        origin_hash = tlsh.hash(normalized_origin.encode("utf-8"))
        candidate_hash = tlsh.hash(normalized_candidate.encode("utf-8"))
        if origin_hash and candidate_hash:
            distance = tlsh.diff(origin_hash, candidate_hash)
            tlsh_score = max(0.0, 100.0 - min(distance, 300) / 3.0) / 100.0
    except (ImportError, AttributeError, ValueError):
        tlsh_score = None
    return ssdeep_score, tlsh_score
