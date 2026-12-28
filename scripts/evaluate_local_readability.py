"""Run a small reproducible readability check on public issue excerpts."""

import csv
from contextlib import closing
from pathlib import Path
import random
import sqlite3
from statistics import mean

import textstat

from src.api.services.local_onnx import t5_generate
from src.api.services.public_judgments import INDEX_PATH


def main():
    with closing(sqlite3.connect(INDEX_PATH.as_uri() + "?mode=ro", uri=True)) as connection:
        candidates = connection.execute(
            """
            SELECT citation, description, source_url FROM precedents
            WHERE year = '2025' AND length(description) > 400
            ORDER BY source_url
            """
        ).fetchall()
    sample = random.Random(42).sample(candidates, 12)
    textstat.set_lang("en_US")
    output_dir = Path(__file__).resolve().parents[3] / "outputs"
    output_path = output_dir / "readability-sample.csv"
    rows = []
    for citation, original, url in sample:
        simplified = t5_generate(original, task="simplify")
        if not simplified:
            raise RuntimeError(f"T5 returned empty output for {citation or url}.")
        rows.append({
            "citation": citation,
            "source_url": url,
            "original_text": original,
            "t5_output": simplified,
            "original_flesch": textstat.flesch_reading_ease(original),
            "t5_flesch": textstat.flesch_reading_ease(simplified),
        })
        print(f"Scored {len(rows)}/{len(sample)}", flush=True)
    with output_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(f"Original mean: {mean(row['original_flesch'] for row in rows):.2f}")
    print(f"T5 mean: {mean(row['t5_flesch'] for row in rows):.2f}")
    print(output_path)


if __name__ == "__main__":
    main()
