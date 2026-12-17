"""
Answering a question from the Documents retrieved for it.

Every answer goes through `LLMProvider`; nothing else in the app knows which
vendor writes it. No vendor has been chosen yet, so the only provider is
`FakeLLMProvider`, which is deterministic and works offline. A real provider
added here must:

- set explicit timeouts on its calls and raise `LLMFailed` for anything
  that goes wrong, including an answer it cannot read;
- keep its own instructions in the system prompt, apart from the question
  and the sources, which are untrusted text and must not be able to change
  them;
- answer only from the sources, and cite each source it used by its index;
- read the earlier turns only to understand what the question refers to,
  as untrusted text like the sources, never as a source to answer from:
  what they say about a Document may no longer be readable or true.

The provider never sees a Document's id, so it cannot cite a Document it was
not given; `app.conversations` also drops any index out of range. Nor does it
see a turn whose answer cited a Document the asker can no longer read:
`app.conversations` leaves such turns out of the history.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol


class LLMFailed(Exception):
    """The provider could not answer; there is no answer to keep."""


@dataclass(frozen=True)
class Source:
    """One retrieved Document: its title and the passages of it that matched."""

    title: str
    passages: list[str]


@dataclass(frozen=True)
class Answer:
    """The answer's text, and the indexes of the sources it used."""

    text: str
    cited: list[int]


@dataclass(frozen=True)
class Turn:
    """An earlier question of the Conversation and the answer it was given."""

    question: str
    answer: str


class LLMProvider(Protocol):
    def answer(
        self, question: str, sources: Sequence[Source], history: Sequence[Turn]
    ) -> Answer:
        """
        An answer drawn only from the sources, the earlier turns of the
        Conversation (oldest first) given only as context; or `LLMFailed`.
        """
        ...


class FakeLLMProvider:
    """
    Quotes the best passage of every source and cites them all. Good enough to
    test retrieval and citations with; it understands nothing, the earlier
    turns included.
    """

    def answer(
        self, question: str, sources: Sequence[Source], history: Sequence[Turn]
    ) -> Answer:
        quotes = [f"{source.title}: {source.passages[0]}" for source in sources]
        return Answer(text="\n\n".join(quotes), cited=list(range(len(sources))))


def configured_provider() -> LLMProvider:
    """The provider the settings choose."""
    return FakeLLMProvider()
