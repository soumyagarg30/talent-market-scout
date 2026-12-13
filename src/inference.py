"""Bound local inference independently of HTTP stream inactivity timeouts."""

from concurrent.futures import Future
from threading import BoundedSemaphore, Thread
from time import monotonic

import httpx

from .progress import observer, update

# Bound abandoned streams too. Only model inference, never job collection,
# runs in these threads. Late results are discarded.
_slots = BoundedSemaphore(8)
_last_failure = 0.0
COOLDOWN = 30


def retry_after():
    return (
        max(0, int(_last_failure + COOLDOWN - monotonic()) + 1) if _last_failure else 0
    )


def bounded(call, seconds, *, chat=True):
    global _last_failure
    run = observer.get()
    if chat and ((run and run.get("model_unavailable")) or retry_after()):
        raise httpx.ReadTimeout("Local model cooling down")
    if not _slots.acquire(blocking=False):
        raise httpx.ReadTimeout("Local inference busy")
    result = Future()

    def worker():
        try:
            result.set_result(call())
        except Exception as exc:
            result.set_exception(exc)
        finally:
            _slots.release()

    try:
        Thread(target=worker, daemon=True, name="scout-inference").start()
    except Exception:
        _slots.release()
        raise
    try:
        return result.result(timeout=seconds)
    except (
        TimeoutError,
        httpx.TimeoutException,
        httpx.ConnectError,
        ConnectionError,
    ) as exc:
        if chat:
            _last_failure = monotonic()
            update(
                model_unavailable=True,
                warning="Ollama stopped responding. Using local fallback checks where possible.",
            )
        raise httpx.ReadTimeout("Local inference unavailable") from exc
