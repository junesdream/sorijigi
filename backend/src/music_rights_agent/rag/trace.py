"""A sink for the searches of one run: the eval's retrieved-chunk log.

`capture_searches()` sets a context variable; every `search_policy` call in that context (also in
the worker thread of a tool call, which copies the context) appends its trace. Without a sink
nothing is kept, so the live app pays nothing."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from music_rights_agent.schemas.retrieval import SearchTrace

_sink: ContextVar[list[SearchTrace] | None] = ContextVar("search_sink", default=None)


@contextmanager
def capture_searches(into: list[SearchTrace] | None = None) -> Iterator[list[SearchTrace]]:
    """Collect the traces of the searches made inside the block, in `into` (so they are there
    even when the block raises, e.g. on a timeout) or in a new list."""
    traces = [] if into is None else into
    token = _sink.set(traces)
    try:
        yield traces
    finally:
        _sink.reset(token)


def emit(trace: SearchTrace) -> None:
    sink = _sink.get()
    if sink is not None:
        sink.append(trace)
