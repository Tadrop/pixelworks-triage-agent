"""In-memory TF-IDF index over closed past tickets.

The production design in CLAUDE.md uses Pinecone, but for the portfolio build
we use a TF-IDF + cosine retriever that runs anywhere and produces stable,
auditable results. The interface (``search``) is identical to what a Pinecone
wrapper would expose, so swapping providers later is a one-file change.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from src.config import past_tickets
from src.models import RequestType

logger = logging.getLogger(__name__)


@dataclass
class RAGHit:
    ticket_id: str
    title: str
    description: str
    hours: float
    request_type: str
    similarity: float


class PastTicketIndex:
    """Search past tickets by free-text query, optionally filtered by type.

    The minimum-similarity threshold protects against the "cold start" case
    where there are no comparable tickets — callers can detect that and refuse
    to invent an estimate.
    """

    MIN_SIMILARITY = 0.05  # below this we treat the corpus as having no signal

    def __init__(self, tickets: list[dict]):
        self.tickets = tickets
        self._vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), min_df=1)
        corpus = [self._doc_for(t) for t in tickets]
        self._matrix = self._vectorizer.fit_transform(corpus)

    @staticmethod
    def _doc_for(ticket: dict) -> str:
        return f"{ticket['title']} {ticket['description']} type:{ticket['request_type']}"

    def search(
        self,
        query: str,
        *,
        k: int = 5,
        request_type: RequestType | None = None,
    ) -> list[RAGHit]:
        if not query.strip():
            return []
        q_vec = self._vectorizer.transform([query])
        sims = cosine_similarity(q_vec, self._matrix).ravel()

        if request_type is not None:
            mask = np.array([t["request_type"] == request_type.value for t in self.tickets])
            sims = np.where(mask, sims, -1.0)

        top_idx = np.argsort(sims)[::-1][:k]
        hits: list[RAGHit] = []
        for i in top_idx:
            score = float(sims[i])
            if score < self.MIN_SIMILARITY:
                break
            t = self.tickets[i]
            hits.append(RAGHit(
                ticket_id=t["id"],
                title=t["title"],
                description=t["description"],
                hours=float(t["hours"]),
                request_type=t["request_type"],
                similarity=round(score, 4),
            ))
        logger.info(
            "rag.search query_len=%d k=%d hits=%d filter=%s",
            len(query), k, len(hits), request_type.value if request_type else "none",
        )
        return hits


@lru_cache(maxsize=1)
def get_index() -> PastTicketIndex:
    return PastTicketIndex(past_tickets())
