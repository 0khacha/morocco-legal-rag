"""The HTTP call shared by every LLM adapter (answers, query rewriting, the judge).

Standard library only. API keys travel in headers, never in the URL, and no error message
holds one. A rate limit (HTTP 429) or an overload (503) may be retried with exponential
backoff within a wait budget; any other failure is reported at once.
"""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

log = logging.getLogger(__name__)

Post = Callable[[str, dict[str, str], dict[str, Any], float], dict[str, Any]]
"""``post(url, headers, body, timeout)`` -> the decoded JSON response."""

FIRST_BACKOFF = 2.0
"""Seconds before the first retry after a rate limit; each next wait doubles."""

USER_AGENT = "morocco-legal-rag"
"""Sent with every request: urllib's default agent is refused by some gateways."""


class ProviderUnavailableError(Exception):
    """The LLM provider gave no usable response (the reason is safe to log: it holds no key)."""

    def __init__(
        self,
        reason: str,
        *,
        rate_limited: bool = False,
        daily_limit: bool = False,
        permanent: bool = False,
    ) -> None:
        """Why there is no response, and whether trying again may help.

        Args:
            reason: Safe to log.
            rate_limited: Refused for now (HTTP 429 per minute, 503): a retry may succeed.
            daily_limit: The daily quota is spent (HTTP 429 per day): no retry before tomorrow.
            permanent: The request cannot succeed as sent (HTTP 400, 401, 402, 403, 404: an
                unknown or retired model, a bad key, no paid plan or budget).
        """
        super().__init__(reason)
        self.rate_limited = rate_limited
        self.daily_limit = daily_limit
        self.permanent = permanent


def _error_body(error: urllib.error.HTTPError) -> str:
    try:
        return error.read().decode("utf-8", errors="replace")
    except OSError:
        return ""


def http_error(code: int, body: str) -> ProviderUnavailableError:
    """The error for an HTTP failure; ``body`` is the error response (read, never logged).

    A 429 is a daily limit when the response names a per-day quota (a quota id such as
    ``...PerDay...``, or a message such as "tokens per day (TPD)" or "requests per day (RPD)"),
    a rate limit otherwise.
    """
    if code == 429:
        if "PerDay" in body or "per day (" in body.lower():
            return ProviderUnavailableError("daily quota exhausted (HTTP 429)", daily_limit=True)
        return ProviderUnavailableError("rate limit (HTTP 429)", rate_limited=True)
    if code == 503:
        return ProviderUnavailableError("overloaded (HTTP 503)", rate_limited=True)
    if code in (400, 401, 402, 403, 404):
        message = _api_message(body)
        return ProviderUnavailableError(
            f"HTTP {code}{f': {message}' if message else ''}", permanent=True
        )
    return ProviderUnavailableError(f"HTTP {code}")


def _api_message(body: str) -> str:
    """The API's error message (it may name the model, never the key), cut short."""
    try:
        data = json.loads(body)
        error = data.get("error")
        # {"error": {"message": ...}} or {"message": ...}, depending on the provider
        message = error["message"] if isinstance(error, dict) else data["message"]
    except (ValueError, KeyError, TypeError, AttributeError):
        return ""
    return str(message)[:200]


def http_post(
    url: str, headers: dict[str, str], body: dict[str, Any], timeout: float
) -> dict[str, Any]:
    """POST JSON with the standard library; errors become :class:`ProviderUnavailableError`."""
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"User-Agent": USER_AGENT, **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        raise http_error(error.code, _error_body(error)) from None
    except TimeoutError:
        raise ProviderUnavailableError(f"timeout after {timeout:g} s") from None
    except urllib.error.URLError as error:
        if isinstance(error.reason, TimeoutError):
            raise ProviderUnavailableError(f"timeout after {timeout:g} s") from None
        raise ProviderUnavailableError(f"network error ({type(error.reason).__name__})") from None
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise ProviderUnavailableError("response is not JSON") from None
    if not isinstance(data, dict):
        raise ProviderUnavailableError("response is not a JSON object")
    return data


@dataclass
class CallStats:
    """HTTP calls made (retries included) and retries after a rate limit."""

    calls: int = 0
    retries: int = 0


def post_with_backoff(
    post: Post,
    url: str,
    headers: dict[str, str],
    body: dict[str, Any],
    *,
    timeout: float,
    rate_limit_wait: float,
    sleep: Callable[[float], None],
    stats: CallStats,
    label: str = "LLM",
) -> dict[str, Any]:
    """One call, retried after a rate limit within ``rate_limit_wait``.

    Args:
        post: The HTTP call (tests pass a fake).
        url: The endpoint.
        headers: Request headers (the key among them).
        body: The request body.
        timeout: Seconds per attempt.
        rate_limit_wait: Seconds to keep retrying in all after a rate limit (0: no retry).
        sleep: Waits between retries (tests pass a fake).
        stats: Counters updated in place.
        label: Names the adapter in log lines.

    Returns:
        The decoded response.

    Raises:
        ProviderUnavailableError: On any failure, once the wait budget is spent.
    """
    waited, delay = 0.0, FIRST_BACKOFF
    while True:
        stats.calls += 1
        try:
            return post(url, headers, body, timeout)
        except ProviderUnavailableError as error:
            pause = min(delay, rate_limit_wait - waited)
            if not error.rate_limited or pause <= 0:
                raise
            stats.retries += 1
            log.warning(
                "%s %s: retry %d in %.0f s (%.0f of %.0f s waited)",
                label,
                error,
                stats.retries,
                pause,
                waited,
                rate_limit_wait,
            )
            sleep(pause)
            waited += pause
            delay *= 2
