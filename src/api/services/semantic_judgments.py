"""Search the prebuilt Chroma collection of public judgment metadata."""

from functools import lru_cache
import os
import shutil
import tempfile
from pathlib import Path

from src.api.services.local_onnx import embed_passages

CHROMA_PATH = Path(__file__).resolve().parents[3] / "data" / "chroma_public_judgments"
INDEX_READY = CHROMA_PATH / "metadata-index.ready"
COLLECTION_NAME = "supreme_court_metadata_minilm"


@lru_cache(maxsize=1)
def open_collection():
    import chromadb

    path = CHROMA_PATH
    if os.getenv("VERCEL") or os.getenv("NEXUS_VERCEL") == "1":
        path = Path(tempfile.mkdtemp(prefix="nexus-chroma-")) / "index"
        shutil.copytree(CHROMA_PATH, path)
    client = chromadb.PersistentClient(path=str(path))
    return client.get_collection(COLLECTION_NAME, embedding_function=None)


def semantic_search(query: str) -> str:
    collection = open_collection()
    matches = collection.query(query_embeddings=embed_passages([query]), n_results=3)
    entries = ["Semantic matches from the 2022–2025 Supreme Court metadata index:"]
    for meta, document in zip(matches["metadatas"][0], matches["documents"][0]):
        entries.append(
            f"**{meta['title']}** ({meta['citation'] or meta['year']})\n"
            f"Docket category: {meta['category'] or 'Unspecified'}\n"
            f"Issue excerpt: {document[:650]}\n"
            f"[Judgment PDF]({meta['source_url']})"
        )
    return "\n\n".join(entries) if len(entries) > 1 else "No semantic matches found."
