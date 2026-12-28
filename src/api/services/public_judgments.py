"""Local Supreme Court metadata search and lightweight case classification."""

import re
import sqlite3
from functools import lru_cache
from pathlib import Path

import joblib

DATA_DIR = Path(__file__).resolve().parents[3] / "data" / "public_judgments"
INDEX_PATH = DATA_DIR / "precedents.sqlite3"
MODEL_PATH = DATA_DIR / "case_type.joblib"
STOP_WORDS = frozenset(
    "a an and are about case cases court find for from in india indian is me of on or "
    "please precedent precedents search show supreme the to was were with".split()
)


def normalize_description(text: str) -> str:
    """Drop explicit docket labels to train and predict from issue text."""
    return re.sub(
        r"\b(?:civil|criminal)\s+(?:appeals?|petitions?|jurisdiction)\b",
        " ",
        text,
        flags=re.IGNORECASE,
    )


def search_public_judgments(query: str) -> str:
    words = re.findall(r"[^\W_]+", query.lower(), flags=re.UNICODE)
    terms = list(dict.fromkeys(word for word in words if word not in STOP_WORDS))[:24]
    if not terms:
        return "Enter a legal topic, case title, or citation to search the local index."

    match = " OR ".join(f'"{term}"' for term in terms)
    if re.fullmatch(r"\s*\d{4}\s*INSC\s*\d+\s*", query, flags=re.IGNORECASE):
        citation = " ".join(re.findall(r"\d+|INSC", query.upper()))
        match = f'citation : "{citation}"'

    with sqlite3.connect(INDEX_PATH.as_uri() + "?mode=ro", uri=True) as connection:
        rows = connection.execute(
            """
            SELECT title, citation, year, category, description, source_url
            FROM precedents WHERE precedents MATCH ?
            ORDER BY bm25(precedents, 4, 8, 0, 0, 1, 0) LIMIT 3
            """,
            (match,),
        ).fetchall()

    if not rows:
        return "No matches found in the local 2022–2025 Supreme Court metadata index."
    results = ["Matches from the local 2022–2025 Supreme Court metadata index:"]
    for title, citation, year, category, description, url in rows:
        excerpt = description[:600] or "Issue summary unavailable in the dataset."
        results.append(
            f"**{title}** ({citation or year})\n"
            f"Docket category: {category or 'Unspecified'}\n"
            f"Issue excerpt: {excerpt}\n"
            f"[Judgment PDF]({url})"
        )
    return "\n\n".join(results)


@lru_cache(maxsize=1)
def load_text_classifier():
    return joblib.load(MODEL_PATH)


def classify_description(text: str) -> str:
    return str(load_text_classifier().predict([normalize_description(text)])[0])
