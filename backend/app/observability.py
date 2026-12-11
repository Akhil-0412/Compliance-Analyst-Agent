"""
Optional Langfuse tracing (v4 SDK). A no-op unless LANGFUSE_PUBLIC_KEY and
LANGFUSE_SECRET_KEY are set, so the app never depends on it.

One trace per analysis, with a generation per LLM call (model, prompt, output,
token usage). Inputs are already PII-redacted before they get here.
"""
from __future__ import annotations

import contextvars
import logging
from contextlib import contextmanager
from typing import Any, Iterator

from app.config import env_bool, secret

log = logging.getLogger(__name__)

_current_trace: contextvars.ContextVar[Any] = contextvars.ContextVar("current_trace", default=None)
_client: Any = None
_disabled = False


def _langfuse():
    global _client, _disabled
    if _disabled:
        return None
    if _client is None:
        if not (secret("LANGFUSE_PUBLIC_KEY") and secret("LANGFUSE_SECRET_KEY")) or not env_bool("LANGFUSE_ENABLED", True):
            _disabled = True
            return None
        try:
            from langfuse import get_client

            _client = get_client()
        except Exception as exc:
            log.warning("Langfuse disabled: %s", exc)
            _disabled = True
            return None
    return _client


def enabled() -> bool:
    return _langfuse() is not None


@contextmanager
def trace(name: str, *, session_id: str, input: Any, metadata: dict) -> Iterator[None]:
    """Root observation for one analysis run; LLM generations nest under it."""
    client = _langfuse()
    if client is None:
        yield
        return
    root = None
    try:
        root = client.start_observation(name=name, as_type="agent", input=input, metadata={**metadata, "session_id": session_id})
    except Exception as exc:
        log.debug("Langfuse trace start failed: %s", exc)
    token = _current_trace.set(root)
    try:
        yield
    finally:
        try:
            _current_trace.reset(token)
        except ValueError:  # generator closed from another context (client disconnected)
            pass
        if root is not None:
            try:
                root.end()
            except Exception:
                pass


def record_trace_output(output: Any) -> None:
    root = _current_trace.get()
    if root is not None:
        try:
            root.update(output=output)
        except Exception:
            pass


class _Generation:
    def __init__(self, obs: Any):
        self._obs = obs

    def finish(self, *, output: Any = None, model: str | None = None, usage: dict | None = None, error: str | None = None) -> None:
        if self._obs is None:
            return
        try:
            self._obs.update(
                output=output,
                model=model,
                usage_details=usage,
                level="ERROR" if error else None,
                status_message=error,
            )
            self._obs.end()
        except Exception:
            pass


def generation(name: str, *, model: str, input: Any, metadata: dict | None = None) -> _Generation:
    client = _langfuse()
    if client is None:
        return _Generation(None)
    parent = _current_trace.get() or client
    try:
        return _Generation(parent.start_observation(name=name, as_type="generation", model=model, input=input, metadata=metadata))
    except Exception as exc:
        log.debug("Langfuse generation start failed: %s", exc)
        return _Generation(None)


def flush() -> None:
    client = _langfuse()
    if client is not None:
        try:
            client.flush()
        except Exception:
            pass
