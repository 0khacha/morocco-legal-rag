from __future__ import annotations

import pytest

from morocco_legal_rag.api.ratelimit import RateLimiter

pytestmark = pytest.mark.unit


def test_sliding_window_per_client() -> None:
    now = [0.0]
    limiter = RateLimiter(2, window=60.0, clock=lambda: now[0])
    assert limiter.check("a") is None
    assert limiter.check("a") is None
    assert limiter.check("a") == pytest.approx(60.0)  # wait a full window
    assert limiter.check("b") is None  # another client is not affected
    now[0] = 30.0
    assert limiter.check("a") == pytest.approx(30.0)
    now[0] = 60.0
    assert limiter.check("a") is None  # the first hit left the window


def test_zero_means_no_limit() -> None:
    limiter = RateLimiter(0)
    assert all(limiter.check("a") is None for _ in range(100))
