"""Deprecated: the shared HTTP call moved to :mod:`morocco_legal_rag.llm.http`.

Kept so imports of the former names (``GeminiUnavailableError``, ``ENDPOINT``...) still work.
"""

from __future__ import annotations

from morocco_legal_rag.llm.gemini import ENDPOINT
from morocco_legal_rag.llm.http import (
    FIRST_BACKOFF,
    CallStats,
    Post,
    ProviderUnavailableError,
    http_error,
    http_post,
)

GeminiUnavailableError = ProviderUnavailableError
"""The former name of :class:`~morocco_legal_rag.llm.http.ProviderUnavailableError`."""

__all__ = [
    "ENDPOINT",
    "FIRST_BACKOFF",
    "CallStats",
    "GeminiUnavailableError",
    "Post",
    "ProviderUnavailableError",
    "http_error",
    "http_post",
]
