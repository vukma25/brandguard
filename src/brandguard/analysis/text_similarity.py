from __future__ import annotations

from bs4 import BeautifulSoup
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


def extract_text(html: str | None, markdown: str | None) -> str:
    if markdown:
        return " ".join(markdown.split())
    if not html:
        return ""
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "noscript", "template"]):
        tag.decompose()
    return " ".join(soup.stripped_strings)


def text_similarity(origin_text: str, candidate_text: str) -> tuple[float | None, float | None]:
    if not origin_text or not candidate_text:
        return None, None
    tfidf_score = None
    char_score = None
    try:
        vectorizer = TfidfVectorizer()
        matrix = vectorizer.fit_transform([origin_text, candidate_text])
        tfidf_score = min(1.0, float(cosine_similarity(matrix[0], matrix[1])[0][0]))
    except ValueError:
        pass

    try:
        vectorizer = TfidfVectorizer(analyzer="char", ngram_range=(3, 5), min_df=1)
        matrix = vectorizer.fit_transform([origin_text, candidate_text])
        char_score = min(1.0, float(cosine_similarity(matrix[0], matrix[1])[0][0]))
    except ValueError:
        pass
    return tfidf_score, char_score
