"""HTTP client for the API, used by the UI."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import httpx

TIMEOUT_SECONDS = 180.0  # one question at a time: a request may wait behind others


class ApiError(Exception):
    """The API refused or could not be reached; ``status`` 0 means unreachable."""

    def __init__(self, status: int, detail: str, retry_after: int | None = None) -> None:
        """Keep the status, the API's reason and Retry-After when given."""
        super().__init__(f"{status}: {detail}")
        self.status = status
        self.detail = detail
        self.retry_after = retry_after


class ApiClient:
    """Calls /ask, /queue, /laws, /ready and /articles."""

    def __init__(self, base_url: str, transport: httpx.BaseTransport | None = None) -> None:
        """``transport`` replaces the network in tests."""
        self._http = httpx.Client(base_url=base_url, timeout=TIMEOUT_SECONDS, transport=transport)

    def _call(self, method: str, path: str, body: dict[str, Any] | None = None) -> object:
        try:
            response = self._http.request(method, path, json=body)
        except httpx.HTTPError as error:
            raise ApiError(0, str(error)) from error
        if response.status_code >= 400:
            self._raise(response)
        return response.json()

    @staticmethod
    def _raise(response: httpx.Response) -> None:
        """The API's error as an :class:`ApiError`."""
        try:
            detail = str(response.json().get("detail", response.text))
        except ValueError:
            detail = response.text
        retry = response.headers.get("Retry-After")
        raise ApiError(response.status_code, detail, int(retry) if retry else None)

    def ask(self, question: str) -> dict[str, Any]:
        """An answer or a refusal."""
        result = self._call("POST", "/ask", {"question": question})
        assert isinstance(result, dict)
        return result

    def ask_steps(
        self,
        question: str,
        on_step: Callable[[str], None],
        on_found: Callable[[list[dict[str, Any]]], None] | None = None,
    ) -> dict[str, Any]:
        """An answer or a refusal from ``/ask/stream``, calling ``on_step`` at each stage.

        The stages are "searching", "ranking" and "writing"; a cached answer has none.
        When "writing" carries the articles found, ``on_found`` gets them (before the
        answer is written).
        """
        try:
            with self._http.stream("POST", "/ask/stream", json={"question": question}) as response:
                if response.status_code >= 400:
                    response.read()
                    self._raise(response)
                for line in response.iter_lines():
                    if not line:
                        continue
                    item = json.loads(line)
                    if "answer" in item:
                        answer = item["answer"]
                        assert isinstance(answer, dict)
                        return answer
                    if on_found is not None and isinstance(item.get("found"), list):
                        on_found(item["found"])
                    on_step(str(item.get("step", "")))
        except httpx.HTTPError as error:
            raise ApiError(0, str(error)) from error
        raise ApiError(0, "the answer stream ended without an answer")

    def queue(self) -> dict[str, Any]:
        """``{"busy": bool, "waiting": int}``."""
        result = self._call("GET", "/queue")
        assert isinstance(result, dict)
        return result

    def ready(self) -> dict[str, Any]:
        """The API's readiness (``ApiError`` with status 503 while it is starting)."""
        result = self._call("GET", "/ready")
        assert isinstance(result, dict)
        return result

    def laws(self) -> list[dict[str, Any]]:
        """The indexed texts."""
        result = self._call("GET", "/laws")
        assert isinstance(result, list)
        return result

    def article(self, law_id: str, number: str) -> dict[str, Any]:
        """An article in every indexed language."""
        result = self._call("GET", f"/articles/{law_id}/{number}")
        assert isinstance(result, dict)
        return result
