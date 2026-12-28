"""Build local search and a CPU classifier from downloaded Dattam Labs metadata."""

from collections import Counter
from html import unescape
import re
import sqlite3

import duckdb
import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score
from sklearn.pipeline import make_pipeline

from src.api.services.public_judgments import (
    DATA_DIR,
    INDEX_PATH,
    MODEL_PATH,
    normalize_description,
)

BUCKET = "https://indian-supreme-court-judgments.s3.amazonaws.com"
CATEGORY = re.compile(
    r"Case No\s*:</span>\s*<font[^>]*>\s*(CIVIL|CRIMINAL)\b", re.IGNORECASE
)
ISSUE = re.compile(
    r"Issue for Consideration\s*(.*?)(?:<br\s*/?>\s*<strong class=['\"]caseDetailsTD|$)",
    re.IGNORECASE | re.DOTALL,
)


def clean_text(html):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", html)).split())


def main():
    with duckdb.connect(config={"threads": 1}) as connection:
        rows = connection.execute(
            """
            SELECT title, case_id, description, raw_html, path, year
            FROM read_parquet(?, union_by_name=true)
            ORDER BY year, path
            """,
            (str(DATA_DIR / "metadata-*.parquet"),),
        ).fetchall()

    records = {}
    for title, citation, description, raw_html, path, year in rows:
        if not title or not path or not year:
            continue
        if not re.fullmatch(r"\d{4}(?:_\d+)+", path):
            continue
        raw_html = raw_html or ""
        category = CATEGORY.search(raw_html)
        issue = ISSUE.search(raw_html)
        description = clean_text(description or (issue[1] if issue else ""))[:3500]
        url = f"{BUCKET}/data/pdf/year={year}/english/{path}_EN.pdf"
        records.setdefault(
            (year, path),
            (title, citation or "", year, category[1].title() if category else "", description, url),
        )

    train = {}
    held_out = {}
    for _, _, year, category, description, _ in records.values():
        text = normalize_description(description)
        if category and len(text) >= 100:
            target = held_out if year == "2025" else train
            target.setdefault(text, category)
    held_out = {text: label for text, label in held_out.items() if text not in train}

    model = make_pipeline(
        TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=15000),
        LogisticRegression(class_weight="balanced"),
    )
    model.fit(list(train), list(train.values()))
    score = balanced_accuracy_score(list(held_out.values()), model.predict(list(held_out)))
    print(f"Training labels: {dict(Counter(train.values()))}")
    print(f"2025 held-out labels: {dict(Counter(held_out.values()))}")
    print(f"2025 held-out balanced accuracy: {score:.1%}")

    temporary_index = INDEX_PATH.with_suffix(".tmp")
    temporary_index.unlink(missing_ok=True)
    with sqlite3.connect(temporary_index) as connection:
        connection.execute(
            """
            CREATE VIRTUAL TABLE precedents USING fts5(
                title, citation, year UNINDEXED, category UNINDEXED,
                description, source_url UNINDEXED, tokenize='porter unicode61'
            )
            """
        )
        connection.executemany("INSERT INTO precedents VALUES (?, ?, ?, ?, ?, ?)", records.values())
    temporary_index.replace(INDEX_PATH)

    temporary_model = MODEL_PATH.with_suffix(".tmp")
    joblib.dump(model, temporary_model, compress=3)
    temporary_model.replace(MODEL_PATH)
    print(f"Indexed {len(records)} court records.")


if __name__ == "__main__":
    main()
