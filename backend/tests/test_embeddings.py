"""
The deterministic fake embedding provider that tests, and every environment
until a vendor is chosen, embed with: offline and without API keys.
"""

import math

from app.embeddings import FakeEmbeddingProvider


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
