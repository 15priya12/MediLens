from __future__ import annotations

import math
import re
from collections import Counter
import json

from sqlalchemy.orm import Session

from ..models import Document, SearchIndex


TOKEN_PATTERN = re.compile(r"[a-zA-Z0-9]+")
SEMANTIC_EXPANSIONS = {
    "low": ["decreased", "below", "abnormal"],
    "high": ["elevated", "increased", "above", "abnormal"],
    "critical": ["severe", "urgent", "abnormal"],
    "hgb": ["hemoglobin"],
    "sugar": ["glucose"],
    "kidney": ["creatinine"],
}


def build_search_text(filename: str, ocr_text: str, summary: str, lab_names: list[str]) -> str:
    return "\n".join([filename, summary, " ".join(lab_names), ocr_text])


def search_documents(db: Session, query: str, limit: int = 10) -> list[tuple[Document, float, list[str]]]:
    query_tokens = tokenize(expand_query(query))
    if not query_tokens:
        return []

    indexes = db.query(SearchIndex).join(Document).order_by(Document.created_at.desc()).all()
    scored: list[tuple[Document, float, list[str]]] = []
    for index in indexes:
        score = cosine_score(query_tokens, Counter(json.loads(index.vector_json)))
        if score <= 0:
            continue
        scored.append((index.document, score, highlights_for(index.document, query_tokens)))

    scored.sort(key=lambda item: item[1], reverse=True)
    return scored[:limit]


def create_search_index(document: Document) -> SearchIndex:
    vector = tokenize(expand_query(document.search_text))
    return SearchIndex(vector_json=json.dumps(dict(vector)), model_name="local-keyword-cosine-v1")


def tokenize(text: str) -> Counter[str]:
    return Counter(token.lower() for token in TOKEN_PATTERN.findall(text))


def expand_query(text: str) -> str:
    tokens = TOKEN_PATTERN.findall(text.lower())
    expanded = list(tokens)
    for token in tokens:
        expanded.extend(SEMANTIC_EXPANSIONS.get(token, []))
    return " ".join(expanded)


def cosine_score(query: Counter[str], document: Counter[str]) -> float:
    common = set(query) & set(document)
    numerator = sum(query[token] * document[token] for token in common)
    query_norm = math.sqrt(sum(count * count for count in query.values()))
    document_norm = math.sqrt(sum(count * count for count in document.values()))
    if not query_norm or not document_norm:
        return 0.0
    return round(numerator / (query_norm * document_norm), 4)


def highlights_for(document: Document, query: Counter[str]) -> list[str]:
    query_terms = set(query)
    highlights: list[str] = []
    for line in document.search_text.splitlines():
        tokens = set(tokenize(line))
        if tokens & query_terms:
            highlights.append(line.strip())
        if len(highlights) == 3:
            break
    return highlights
