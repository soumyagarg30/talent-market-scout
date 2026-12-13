"""Transient status for the current graph invocation, never a checkpoint field."""

from contextvars import ContextVar

observer = ContextVar("scout_progress", default=None)


def update(**fields):
    run = observer.get()
    if run is not None:
        run.update(fields)
