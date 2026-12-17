"""
Embedding text as vectors, so Document chunks can be found by meaning.

Every embedding goes through `EmbeddingProvider`; nothing else in the app
knows which vendor makes the vectors. No vendor has been chosen yet, so the
only provider is `FakeEmbeddingProvider`, which is deterministic and works
offline. A real provider added here must set explicit timeouts on its calls
and raise `EmbeddingFailed` for anything that goes wrong.

A provider's `model` names the space its vectors live in, dimension included:
vectors of two models are never compared, and a Document embedded by another
model than the configured one is indexed again (see `app.indexing`).
"""

import hashlib
import math
import re
from collections.abc import Sequence
from typing import Protocol

from app.core.config import settings


class EmbeddingFailed(Exception):
    """The provider could not embed the texts; nothing was embedded."""


class EmbeddingProvider(Protocol):
    @property
    def model(self) -> str:
        """The model the vectors come from, changing whenever their space does."""
        ...

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """One vector per text, in the same order, or `EmbeddingFailed`."""
        ...


class FakeEmbeddingProvider:
    """
    Hashes each word into one of `dimensions` buckets, so the same text always
    embeds the same and texts sharing words lie close together. Good enough to
    test retrieval with; it knows nothing of meaning.
    """

    def __init__(self, dimensions: int) -> None:
        self.dimensions = dimensions

    @property
    def model(self) -> str:
        return f"fake-{self.dimensions}"

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._embed(text) for text in texts]

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        for word in re.findall(r"\w+", text.lower()):
            digest = hashlib.sha256(word.encode()).digest()
            vector[int.from_bytes(digest[:4]) % self.dimensions] += 1.0
        norm = math.hypot(*vector)
        # A text without words still needs a vector that can be stored
        if norm == 0:
            return [1.0 / math.sqrt(self.dimensions)] * self.dimensions
        return [value / norm for value in vector]


def configured_provider() -> EmbeddingProvider:
    """The provider the settings choose."""
    return FakeEmbeddingProvider(dimensions=settings.EMBEDDING_DIMENSIONS)
