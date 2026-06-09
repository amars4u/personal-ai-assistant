"""Vector store — ChromaDB-based semantic search over activities."""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class VectorStore:
    """Embeds and indexes activities for semantic search using ChromaDB."""

    COLLECTION_NAME = "activities"

    def __init__(self, persist_dir: str | Path) -> None:
        self.persist_dir = Path(persist_dir)
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self._client = None
        self._collection = None

    def _get_collection(self):
        if self._collection is None:
            import chromadb

            self._client = chromadb.PersistentClient(path=str(self.persist_dir))
            self._collection = self._client.get_or_create_collection(
                name=self.COLLECTION_NAME,
                metadata={"hnsw:space": "cosine"},
            )
        return self._collection

    def add_activities(self, activities: list[dict[str, Any]]) -> int:
        """Add activities to the vector store. Returns count added."""
        collection = self._get_collection()

        documents: list[str] = []
        metadatas: list[dict] = []
        ids: list[str] = []

        for a in activities:
            doc = _activity_to_text(a)
            if not doc or len(doc) < 5:
                continue

            # Deterministic ID based on timestamp + source + title
            raw_id = f"{a.get('timestamp', '')}-{a.get('source', '')}-{a.get('title', '')}"
            doc_id = hashlib.sha256(raw_id.encode()).hexdigest()[:16]

            documents.append(doc)
            metadatas.append({
                "type": a.get("type", "unknown"),
                "source": a.get("source", "unknown"),
                "timestamp": a.get("timestamp", ""),
            })
            ids.append(doc_id)

        if not documents:
            return 0

        # ChromaDB handles duplicates via upsert
        collection.upsert(documents=documents, metadatas=metadatas, ids=ids)
        logger.info("Upserted %d activities into vector store", len(documents))
        return len(documents)

    def search(self, query: str, n_results: int = 10) -> list[dict[str, Any]]:
        """Semantic search over stored activities.

        Returns a list of dicts with 'document', 'metadata', 'distance'.
        """
        collection = self._get_collection()

        results = collection.query(query_texts=[query], n_results=n_results)

        hits: list[dict[str, Any]] = []
        if results and results["documents"]:
            for i, doc in enumerate(results["documents"][0]):
                hits.append({
                    "document": doc,
                    "metadata": results["metadatas"][0][i] if results["metadatas"] else {},
                    "distance": results["distances"][0][i] if results["distances"] else 0.0,
                })

        return hits

    @property
    def count(self) -> int:
        """Number of documents in the store."""
        try:
            return self._get_collection().count()
        except Exception:
            return 0


def _activity_to_text(activity: dict[str, Any]) -> str:
    """Convert an activity dict to a searchable text representation."""
    parts = []
    if activity.get("type"):
        parts.append(f"[{activity['type']}]")
    if activity.get("source"):
        parts.append(f"({activity['source']})")
    if activity.get("title"):
        parts.append(activity["title"])
    if activity.get("content"):
        parts.append(f": {str(activity['content'])[:200]}")
    return " ".join(parts)
