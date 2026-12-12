"""Tiny in-memory per-IP rate limiter for public endpoints (single-process pilot).

Replace with a shared store (e.g. Redis) when running more than one API worker.
"""
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

from .config import settings

_hits: dict[str, deque] = defaultdict(deque)


def public_rate_limit(request: Request) -> None:
    key = f"{request.client.host if request.client else 'unknown'}:{request.url.path.split('/')[1]}"
    now = time.monotonic()
    q = _hits[key]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= settings.public_rate_limit_per_minute:
        raise HTTPException(429, "Too many requests. Please wait a minute and try again.")
    q.append(now)


def reset() -> None:
    _hits.clear()
