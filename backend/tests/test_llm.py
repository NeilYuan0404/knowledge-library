"""
OpenAI's answering provider, talking to a stand-in for its API so the tests
stay offline.
"""

import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from app.llm import Answer, LLMFailed, OpenAILLMProvider, Source, Turn

SOURCES = [
    Source(title="Holiday policy", passages=["Full-timers get 25 days a year."]),
    Source(title="Part-time work", passages=["Part-timers get leave pro rata."]),
]
HISTORY = [Turn(question="How much holiday do I get?", answer="25 days a year.")]


def test_openai_answers_from_the_sources_keeping_its_instructions_apart() -> None:
    requests: list[dict[str, Any]] = []

    def reply(request: httpx.Request) -> httpx.Response:
        requests.append(json.loads(request.content))
        return _replying({"answer": "Pro rata.", "cited": [1]})

    answer = _openai(reply).answer("And for part-timers?", SOURCES, HISTORY)

    assert answer == Answer(text="Pro rata.", cited=[1])
    [request] = requests
    assert request["model"] == "gpt-test"
    assert request["store"] is False
    system, user = request["messages"]
    assert system["role"] == "system"
    # Nothing an Employee or a Document wrote reaches the instructions
    assert "part-timers" not in system["content"].lower()
    assert "Holiday policy" not in system["content"]
    assert user["role"] == "user"
    assert json.loads(user["content"]) == {
        "earlier_turns": [
            {"question": "How much holiday do I get?", "answer": "25 days a year."}
        ],
        "sources": [
            {
                "index": 0,
                "title": "Holiday policy",
                "passages": ["Full-timers get 25 days a year."],
            },
            {
                "index": 1,
                "title": "Part-time work",
                "passages": ["Part-timers get leave pro rata."],
            },
        ],
        "question": "And for part-timers?",
    }


def test_openai_compatible_hosts_omit_store() -> None:
    requests: list[dict[str, Any]] = []

    def reply(request: httpx.Request) -> httpx.Response:
        requests.append(json.loads(request.content))
        return _replying({"answer": "25 days.", "cited": [0]})

    client = httpx.Client(
        transport=httpx.MockTransport(reply),
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
    )
    OpenAILLMProvider(
        client, model="compat-test", max_output_tokens=1000, retry_delays=()
    ).answer("How much holiday?", SOURCES, [])

    assert "store" not in requests[0]


def test_openai_refusing_to_answer_gives_no_answer() -> None:
    def refusing(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "role": "assistant",
                            "content": None,
                            "refusal": "I can't help with that.",
                        },
                    }
                ]
            },
        )

    answer = _openai(refusing).answer("And for part-timers?", SOURCES, HISTORY)

    assert answer == Answer(text="", cited=[])


def _unavailable(_request: httpx.Request) -> httpx.Response:
    return httpx.Response(503, json={"error": {"type": "server_error"}})


def _timed_out(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("Timed out", request=request)


def _cut_short(_request: httpx.Request) -> httpx.Response:
    # Out of tokens mid-answer: whatever JSON there is may still parse
    return _replying({"answer": "Pro", "cited": [1]}, finish_reason="length")


def _not_json(_request: httpx.Request) -> httpx.Response:
    response = _replying({})
    data = response.json()
    data["choices"][0]["message"]["content"] = "Pro rata."
    return httpx.Response(200, json=data)


def _wrong_types(_request: httpx.Request) -> httpx.Response:
    return _replying({"answer": ["Pro rata."], "cited": ["1"]})


def _no_choices(_request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={"choices": []})


@pytest.mark.parametrize(
    "reply",
    [_unavailable, _timed_out, _cut_short, _not_json, _wrong_types, _no_choices],
)
def test_openai_failing_in_any_way_gives_no_answer_to_keep(
    reply: Callable[[httpx.Request], httpx.Response],
) -> None:
    with pytest.raises(LLMFailed):
        _openai(reply).answer("And for part-timers?", SOURCES, HISTORY)


def _replying(
    content: dict[str, Any], *, finish_reason: str = "stop"
) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "choices": [
                {
                    "finish_reason": finish_reason,
                    "message": {
                        "role": "assistant",
                        "content": json.dumps(content),
                        "refusal": None,
                    },
                }
            ]
        },
    )


def _openai(reply: Callable[[httpx.Request], httpx.Response]) -> OpenAILLMProvider:
    client = httpx.Client(
        transport=httpx.MockTransport(reply), base_url="https://api.openai.com/v1"
    )
    return OpenAILLMProvider(
        client, model="gpt-test", max_output_tokens=1000, retry_delays=()
    )
