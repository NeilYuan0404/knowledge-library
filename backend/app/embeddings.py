"""
Embedding text as vectors, so Document chunks can be found by meaning.

Every embedding goes through `EmbeddingProvider`; nothing else in the app
knows which vendor makes the vectors. `MODEL_PROVIDER` chooses between
`OpenAIEmbeddingProvider` and `FakeEmbeddingProvider`, which is deterministic
and works offline, for development and tests. A provider sets explicit
timeouts on its calls and raises `EmbeddingFailed` for anything that goes
wrong.

A provider's `model` names the space its vectors live in, dimension included:
vectors of two models are never compared, and a Document embedded by another
model than the configured one is indexed again (see `app.indexing`).
"""

import hashlib
import math
import re
from collections.abc import Sequence
from typing import Any, Protocol

import httpx

from app import openai_api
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


# Chunks a request: at most `indexing.MAX_CHUNK_CHARACTERS` each, so a batch
# stays well inside OpenAI's limits on inputs and tokens per request
OPENAI_BATCH_SIZE = 100


class OpenAIEmbeddingProvider:
    """Embeds with one of OpenAI's embedding models, at the given dimension."""

    def __init__(
        self,
        client: httpx.Client,
        *,
        model: str,
        dimensions: int,
        retry_delays: Sequence[float] = openai_api.RETRY_DELAYS,
    ) -> None:
        self.client = client
        self.openai_model = model
        self.dimensions = dimensions
        self.retry_delays = retry_delays

    @property
    def model(self) -> str:
        return f"openai-{self.openai_model}-{self.dimensions}"

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), OPENAI_BATCH_SIZE):
            vectors += self._embed_batch(texts[start : start + OPENAI_BATCH_SIZE])
        return vectors

    def _embed_batch(self, texts: Sequence[str]) -> list[list[float]]:
        body = {
            "model": self.openai_model,
            "input": list(texts),
            "dimensions": self.dimensions,
            "encoding_format": "float",
        }
        try:
            reply = openai_api.post(
                self.client, "/embeddings", body, retry_delays=self.retry_delays
            )
            ordered = _ordered_embeddings(reply["data"], expected=len(texts))
        except openai_api.OpenAIFailed as error:
            raise EmbeddingFailed(str(error)) from error
        except (KeyError, TypeError, ValueError) as error:
            raise EmbeddingFailed("OpenAI's embeddings could not be read") from error
        if len(ordered) != len(texts) or any(
            not isinstance(vector, list) or len(vector) != self.dimensions
            for vector in ordered
        ):
            raise EmbeddingFailed(
                f"Expected {len(texts)} embeddings of {self.dimensions} dimensions"
            )
        return ordered


def _ordered_embeddings(data: Any, *, expected: int) -> list[list[float]]:
    """
    Embeddings in the order of the texts that were sent. OpenAI labels each
    with `index`; some OpenAI-compatible hosts omit it on some or all items
    and keep response order instead (see ADR 0003).
    """
    if data and all(isinstance(item, dict) and "index" in item for item in data):
        vectors = {item["index"]: item["embedding"] for item in data}
        return [vectors[index] for index in range(expected)]
    return [item["embedding"] for item in data]


def configured_provider() -> EmbeddingProvider:
    """The provider the settings choose."""
    if settings.MODEL_PROVIDER == "openai":
        return OpenAIEmbeddingProvider(
            openai_api.configured_client(),
            model=settings.OPENAI_EMBEDDING_MODEL,
            dimensions=settings.EMBEDDING_DIMENSIONS,
        )
    return FakeEmbeddingProvider(dimensions=settings.EMBEDDING_DIMENSIONS)
