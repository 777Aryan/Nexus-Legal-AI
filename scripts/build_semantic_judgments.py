"""Build the Chroma metadata index using batches of 16 CPU embeddings."""

from contextlib import closing
import sqlite3

import chromadb

from src.api.services.local_onnx import embed_passages
from src.api.services.public_judgments import INDEX_PATH
from src.api.services.semantic_judgments import CHROMA_PATH, COLLECTION_NAME, INDEX_READY


def main():
    with closing(sqlite3.connect(INDEX_PATH.as_uri() + "?mode=ro", uri=True)) as source:
        rows = source.execute(
            "SELECT title, citation, year, category, description, source_url FROM precedents ORDER BY source_url"
        ).fetchall()

    client = chromadb.PersistentClient(path=str(CHROMA_PATH))
    collection = client.get_or_create_collection(
        COLLECTION_NAME, embedding_function=None, configuration={"hnsw": {"space": "cosine"}}
    )
    batch_size = 16
    for offset in range(0, len(rows), batch_size):
        batch = rows[offset:offset + batch_size]
        embedding_inputs = [f"{title}. {description}" for title, _, _, _, description, _ in batch]
        collection.upsert(
            ids=[row[-1] for row in batch],
            embeddings=embed_passages(embedding_inputs),
            documents=[row[4] or "Issue summary unavailable in the dataset." for row in batch],
            metadatas=[
                dict(title=title, citation=citation, year=year, category=category, source_url=url)
                for title, citation, year, category, _, url in batch
            ],
        )
        if offset % 512 == 0:
            print(f"Indexed {min(offset + batch_size, len(rows))}/{len(rows)}", flush=True)
    INDEX_READY.touch()
    print(f"Chroma collection contains {collection.count()} records.", flush=True)


if __name__ == "__main__":
    main()
