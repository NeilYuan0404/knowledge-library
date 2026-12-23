"""
The embedding providers: the deterministic fake that tests embed with, and
OpenAI's, here talking to a stand-in for its API so the tests stay offline.
"""

import json
import math
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from app.embeddings import (
    EmbeddingFailed,
    FakeEmbeddingProvider,
    OpenAIEmbeddingProvider,
)


def test_the_same_text_always_embeds_the_same_at_the_configured_dimension() -> None:
    first = FakeEmbeddingProvider(dimensions=8).embed(["Holiday policy", "Expenses"])
    again = FakeEmbeddingProvider(dimensions=8).embed(["Holiday policy", "Expenses"])

    assert first == again
    assert [len(vector) for vector in first] == [8, 8]
    assert first[0] != first[1]


def test_texts_sharing_words_embed_closer_than_unrelated_ones() -> None:
    provider = FakeEmbeddingProvider(dimensions=64)
    holiday, holidays_again, unrelated = provider.embed(
        [
            "Request holiday leave from your manager",
            "Holiday leave is requested from a manager",
            "Quarterly revenue grew in Europe",
        ]
    )

    assert _cosine(holiday, holidays_again) > _cosine(holiday, unrelated)


def test_changing_the_dimension_names_another_model() -> None:
    # Vectors of different sizes cannot be compared, so they must not pass
    # for the same model
    assert (
        FakeEmbeddingProvider(dimensions=8).model
        != FakeEmbeddingProvider(dimensions=16).model
    )


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    return dot / (math.hypot(*a) * math.hypot(*b))


def test_openai_returns_one_vector_per_text_in_the_order_given() -> None:
    requests: list[dict[str, Any]] = []

    def reply(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        requests.append(body)
        # OpenAI says which input each vector belongs to; it need not keep order
        return httpx.Response(
            200,
            json={
                "data": [
                    {"index": 1, "embedding": [0.0, 1.0]},
                    {"index": 0, "embedding": [1.0, 0.0]},
                ]
            },
        )

    provider = _openai(reply, model="text-embedding-3-small", dimensions=2)

    assert provider.embed(["Holiday policy", "Expenses"]) == [[1.0, 0.0], [0.0, 1.0]]
    assert requests == [
        {
            "model": "text-embedding-3-small",
            "input": ["Holiday policy", "Expenses"],
            "dimensions": 2,
            "encoding_format": "float",
        }
    ]


def test_openai_compatible_embeddings_without_indexes_keep_input_order() -> None:
    """Gemini's OpenAI-compatible API may omit `index` on some or all items."""

    def reply(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "data": [
                    {"object": "embedding", "embedding": [1.0, 0.0]},
                    {"object": "embedding", "index": 1, "embedding": [0.0, 1.0]},
                ]
            },
        )

    assert _openai(reply, dimensions=2).embed(["a", "b"]) == [[1.0, 0.0], [0.0, 1.0]]


def test_openai_embeds_many_texts_a_batch_at_a_time() -> None:
    batches: list[list[str]] = []

    def reply(request: httpx.Request) -> httpx.Response:
        texts = json.loads(request.content)["input"]
        batches.append(texts)
        return httpx.Response(
            200,
            json={
                "data": [
                    {"index": i, "embedding": [float(text), 0.0]}
                    for i, text in enumerate(texts)
                ]
            },
        )

    texts = [str(n) for n in range(250)]

    vectors = _openai(reply).embed(texts)

    assert [vector[0] for vector in vectors] == [float(n) for n in range(250)]
    assert [len(batch) for batch in batches] == [100, 100, 50]


def _refused(_request: httpx.Request) -> httpx.Response:
    return httpx.Response(401, json={"error": {"message": "Incorrect API key"}})


def _unreachable(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("Connection refused", request=request)


def _timed_out(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("Timed out", request=request)


def _unreadable(_request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, text="<html>Bad gateway</html>")


def _missing_a_vector(_request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={"data": [{"index": 0, "embedding": [1.0, 0.0]}]})


def _wrong_size(_request: httpx.Request) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "data": [
                {"index": 0, "embedding": [1.0, 0.0]},
                {"index": 1, "embedding": [1.0, 0.0, 0.0]},
            ]
        },
    )


@pytest.mark.parametrize(
    "reply",
    [_refused, _unreachable, _timed_out, _unreadable, _missing_a_vector, _wrong_size],
)
def test_openai_failing_in_any_way_embeds_nothing(
    reply: Callable[[httpx.Request], httpx.Response],
) -> None:
    with pytest.raises(EmbeddingFailed):
        _openai(reply).embed(["Holiday policy", "Expenses"])


def test_openai_is_tried_again_when_busy_but_not_when_refusing() -> None:
    attempts: list[int] = []

    def busy_then_fine(_request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        if len(attempts) == 1:
            return httpx.Response(429, json={"error": {"code": "rate_limit_exceeded"}})
        return httpx.Response(
            200, json={"data": [{"index": 0, "embedding": [1.0, 0.0]}]}
        )

    retrying = OpenAIEmbeddingProvider(
        _client(busy_then_fine), model="m", dimensions=2, retry_delays=(0.0,)
    )
    assert retrying.embed(["Holiday policy"]) == [[1.0, 0.0]]
    assert len(attempts) == 2

    refusals: list[int] = []

    def refusing(request: httpx.Request) -> httpx.Response:
        refusals.append(1)
        return _refused(request)

    with pytest.raises(EmbeddingFailed):
        OpenAIEmbeddingProvider(
            _client(refusing), model="m", dimensions=2, retry_delays=(0.0,)
        ).embed(["Holiday policy"])
    assert len(refusals) == 1


def _client(reply: Callable[[httpx.Request], httpx.Response]) -> httpx.Client:
    return httpx.Client(
        transport=httpx.MockTransport(reply), base_url="https://openai.test/v1"
    )


def _openai(
    reply: Callable[[httpx.Request], httpx.Response],
    *,
    model: str = "text-embedding-3-small",
    dimensions: int = 2,
) -> OpenAIEmbeddingProvider:
    return OpenAIEmbeddingProvider(
        _client(reply), model=model, dimensions=dimensions, retry_delays=()
    )
