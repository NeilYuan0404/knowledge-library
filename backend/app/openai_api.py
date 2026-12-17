"""
Calling OpenAI's API, which both the embedding and the answering provider
use (see docs/adr/0003-openai-for-embeddings-and-answers.md).

One `httpx.Client` per process carries the key and the timeouts. A call that
fails for a while, a timeout, a dropped connection, a rate limit or an error
on OpenAI's side, is tried again after a pause; any other failure, or the
last of those, raises `OpenAIFailed`, which the providers turn into their own
failure. Neither the key nor what was sent is ever put in an error message.
"""

import functools
import random
import time
from collections.abc import Sequence
from typing import Any

import httpx

from app.core.config import settings

# Failures that may pass if the same request is tried again later
RETRIED_STATUSES = frozenset({408, 409, 429, 500, 502, 503, 504})

# How long to wait, at most, before each new try; the wait is random up to it
# so many requests failing together do not all come back together. One try
# again only, since an Employee is waiting on the answer.
RETRY_DELAYS = (2.0,)


class OpenAIFailed(Exception):
    """OpenAI did not give a reply that could be read."""


def client(*, api_key: str, base_url: str, timeout_seconds: float) -> httpx.Client:
    """A client that authenticates to OpenAI and gives up on a slow call."""
    return httpx.Client(
        base_url=base_url,
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=httpx.Timeout(timeout_seconds, connect=10.0),
    )


@functools.cache
def configured_client() -> httpx.Client:
    """The client the settings make, one for the whole process."""
    if settings.OPENAI_API_KEY is None:
        raise ValueError("OPENAI_API_KEY is not set")
    return client(
        api_key=settings.OPENAI_API_KEY.get_secret_value(),
        base_url=settings.OPENAI_BASE_URL,
        timeout_seconds=settings.OPENAI_TIMEOUT_SECONDS,
    )


def post(
    client: httpx.Client,
    path: str,
    body: dict[str, Any],
    *,
    retry_delays: Sequence[float] = RETRY_DELAYS,
) -> Any:
    """The JSON OpenAI replied with, or `OpenAIFailed`."""
    failure = ""
    for attempt, delay in enumerate([0.0, *retry_delays]):
        if attempt:
            time.sleep(random.uniform(0, delay))
        try:
            response = client.post(path, json=body)
        except httpx.TransportError as error:
            failure = f"Could not reach OpenAI: {type(error).__name__}"
            continue
        if response.status_code not in RETRIED_STATUSES:
            return _json(response)
        failure = f"OpenAI replied {response.status_code}{_reason(response)}"
    raise OpenAIFailed(failure)


def _json(response: httpx.Response) -> Any:
    if response.is_error:
        raise OpenAIFailed(f"OpenAI replied {response.status_code}{_reason(response)}")
    try:
        return response.json()
    except ValueError:
        raise OpenAIFailed("OpenAI replied with something other than JSON") from None


def _reason(response: httpx.Response) -> str:
    """OpenAI's code for an error, which names the problem but not the input."""
    try:
        error = response.json()["error"]
        return f" ({error.get('code') or error.get('type')})"
    except ValueError, KeyError, TypeError, AttributeError:
        return ""
