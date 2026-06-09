"""Tests for vector store."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from amars_ai_assistant.storage.vector_store import _activity_to_text

# ChromaDB may fail on some Python/pydantic combinations
try:
    import chromadb
    _chromadb_available = True
except Exception:
    _chromadb_available = False


class TestActivityToText:
    """Tests for activity-to-text conversion."""

    def test_full_activity(self):
        text = _activity_to_text({
            "type": "coding",
            "source": "VS Code",
            "title": "Editing main.py",
            "content": "Added new function",
        })
        assert "[coding]" in text
        assert "(VS Code)" in text
        assert "Editing main.py" in text
        assert "Added new function" in text

    def test_minimal_activity(self):
        text = _activity_to_text({"type": "break"})
        assert text == "[break]"

    def test_empty_activity(self):
        text = _activity_to_text({})
        assert text == ""

    def test_content_truncated(self):
        text = _activity_to_text({"content": "x" * 300})
        assert len(text) < 250


@pytest.mark.skipif(not _chromadb_available, reason="ChromaDB not available")
class TestVectorStore:
    """Tests for the VectorStore class (requires chromadb)."""

    @pytest.fixture
    def store(self, tmp_path):
        from amars_ai_assistant.storage.vector_store import VectorStore
        return VectorStore(tmp_path / "test_chromadb")

    def test_init_creates_dir(self, tmp_path):
        from amars_ai_assistant.storage.vector_store import VectorStore
        path = tmp_path / "new_store"
        store = VectorStore(path)
        assert path.exists()

    def test_add_and_search(self, store):
        activities = [
            {"type": "coding", "source": "VS Code", "title": "Working on main.py", "timestamp": "2024-01-01T10:00:00"},
            {"type": "meeting", "source": "Teams", "title": "Sprint planning call", "timestamp": "2024-01-01T11:00:00"},
            {"type": "documentation", "source": "Confluence", "title": "Writing API docs", "timestamp": "2024-01-01T14:00:00"},
        ]

        added = store.add_activities(activities)
        assert added == 3
        assert store.count == 3

        results = store.search("code programming", n_results=2)
        assert len(results) > 0
        assert "document" in results[0]
        assert "metadata" in results[0]

    def test_add_empty_list(self, store):
        added = store.add_activities([])
        assert added == 0

    def test_add_skips_short_text(self, store):
        activities = [{"type": "", "source": "", "title": "", "content": ""}]
        added = store.add_activities(activities)
        assert added == 0

    def test_upsert_deduplicates(self, store):
        activity = {"type": "coding", "source": "VS Code", "title": "Same task", "timestamp": "2024-01-01T10:00:00"}
        store.add_activities([activity])
        store.add_activities([activity])  # Same activity again
        assert store.count == 1  # Should not duplicate

    def test_count_empty(self, store):
        assert store.count == 0
