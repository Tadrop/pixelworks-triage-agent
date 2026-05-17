"""RAG retrieval sanity tests."""

from __future__ import annotations

from src.models import RequestType
from src.rag import get_index


def test_search_returns_relevant_tickets():
    idx = get_index()
    hits = idx.search("checkout broken payment 500 error", k=5, request_type=RequestType.URGENT_OUTAGE)
    assert len(hits) >= 2
    assert all(h.request_type == "urgent_outage" for h in hits)
    # Top hit should be at least loosely relevant.
    assert hits[0].similarity > 0.1


def test_search_filtered_by_type():
    idx = get_index()
    hits = idx.search("update the contact page hours", k=5, request_type=RequestType.CONTENT_UPDATE)
    assert hits
    assert all(h.request_type == "content_update" for h in hits)


def test_search_empty_returns_nothing():
    idx = get_index()
    assert idx.search("", k=5) == []
