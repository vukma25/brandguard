from __future__ import annotations

import re
from io import BytesIO
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup, Tag
from PIL import Image, UnidentifiedImageError

from brandguard.network.network_policy import validate_url


class LogoExtractor:
    def __init__(
        self,
        timeout: float = 10.0,
        max_bytes: int = 10 * 1024 * 1024,
    ) -> None:
        self.timeout = timeout
        self.max_bytes = max_bytes

    def extract(self, page_url: str, html: str | None, output: Path) -> Path | None:
        if not html:
            return None

        soup = BeautifulSoup(html, "lxml")
        ranked_candidates = sorted(self._rank_candidates(soup), reverse=True)
        for _, source in ranked_candidates:
            try:
                absolute = urljoin(page_url, source)
                parsed = urlsplit(absolute)
            except ValueError:
                continue
            if (
                parsed.scheme not in ("http", "https")
                or not parsed.hostname
                or parsed.username
                or parsed.password
            ):
                continue
            try:
                with httpx.Client(timeout=self.timeout, follow_redirects=False) as client:
                    response = self._get_image_response(client, absolute)
                    if len(response.content) > self.max_bytes:
                        continue
                    with Image.open(BytesIO(response.content)) as source_image:
                        source_image.load()
                        if not self._looks_like_logo(source_image):
                            continue
                        image = source_image.convert("RGBA")
                        image.thumbnail((512, 512))
                        output.parent.mkdir(parents=True, exist_ok=True)
                        image.save(output, format="PNG")
                        return output
            except (
                httpx.HTTPError,
                Image.DecompressionBombError,
                OSError,
                ValueError,
                UnidentifiedImageError,
            ):
                continue
        return None

    @staticmethod
    def _get_image_response(
        client: httpx.Client,
        url: str,
        max_redirects: int = 5,
    ) -> httpx.Response:
        for _ in range(max_redirects + 1):
            validate_url(url, allow_private_network=False)
            response = client.get(url)
            if not response.is_redirect:
                response.raise_for_status()
                return response
            location = response.headers.get("location")
            if not location:
                response.raise_for_status()
                raise ValueError("Image redirect response has no Location header")
            url = urljoin(str(response.url), location)
        raise ValueError("Image exceeded the redirect limit")

    @classmethod
    def _rank_candidates(cls, soup: BeautifulSoup) -> list[tuple[int, str]]:
        candidates: dict[str, int] = {}
        for image in soup.find_all("img"):
            if not isinstance(image, Tag):
                continue
            attributes = " ".join(
                str(value)
                for key, value in image.attrs.items()
                if key in (
                    "alt", "aria-label", "class", "data-testid", "id",
                    "data-src", "data-lazy-src", "data-original", "itemprop",
                    "src", "srcset", "title",
                )
            ).lower()
            ancestor_attributes = " ".join(
                f"{ancestor.name} "
                + " ".join(str(value) for value in ancestor.attrs.values())
                for ancestor in image.parents
                if isinstance(ancestor, Tag) and ancestor.name in ("header", "nav")
            ).lower()
            hints = f"{attributes} {ancestor_attributes}"
            score = cls._hint_score(hints)
            source = (
                image.get("src")
                or image.get("data-src")
                or image.get("data-lazy-src")
                or image.get("data-original")
            )
            if source:
                cls._add_candidate(candidates, str(source), score)
            srcset = image.get("srcset") or image.get("data-srcset")
            if srcset:
                for candidate in cls._srcset_sources(str(srcset)):
                    cls._add_candidate(candidates, candidate, score)

        return [(score, source) for source, score in candidates.items() if score >= 4]

    @staticmethod
    def _hint_score(hints: str) -> int:
        tokens = set(re.findall(r"[a-z0-9]+", hints))
        score = 0
        if "logo" in tokens:
            score += 10
        if {"brand", "wordmark"} & tokens:
            score += 6
        if {"header", "nav", "navbar", "navigation"} & tokens:
            score += 2
        if {"icon", "favicon"} & tokens:
            score += 1
        if {
            "avatar", "banner", "carousel", "cover", "hero",
            "product", "profile", "slider", "thumbnail",
        } & tokens:
            score -= 8
        return score

    @staticmethod
    def _add_candidate(candidates: dict[str, int], source: str, score: int) -> None:
        source = source.strip()
        if source and score > candidates.get(source, 0):
            candidates[source] = score

    @staticmethod
    def _srcset_sources(srcset: str) -> list[str]:
        return [
            item.split()[0]
            for item in srcset.split(",")
            if item.split()
        ]

    @staticmethod
    def _looks_like_logo(image: Image.Image) -> bool:
        width, height = image.size
        if width < 24 or height < 12 or width * height > 40_000_000:
            return False
        aspect_ratio = width / height
        return 0.25 <= aspect_ratio <= 10
