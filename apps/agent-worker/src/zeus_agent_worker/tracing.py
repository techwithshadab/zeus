"""Langfuse tracing with PII redaction (architecture §9, §15.7). No-op when disabled."""

from __future__ import annotations

import logging
import re
from contextlib import contextmanager
from typing import Any

from zeus_core.settings import LangfuseSettings

log = logging.getLogger("zeus.tracing")

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE = re.compile(r"(?<!\d)(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}(?!\d)")
_SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_CARD = re.compile(r"\b(?:\d[ -]?){13,16}\b")


def redact(value: Any) -> Any:
    """Mask direct identifiers before anything leaves the process for tracing."""
    if isinstance(value, str):
        for pat, repl in (
            (_EMAIL, "[email]"),
            (_SSN, "[ssn]"),
            (_CARD, "[card]"),
            (_PHONE, "[phone]"),
        ):
            value = pat.sub(repl, value)
        return value
    if isinstance(value, dict):
        return {k: redact(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(v) for v in value]
    return value


class _NoopSpan:
    trace_id: str | None = None

    def update(self, **_: Any) -> None: ...


class _SpanHandle:
    """Wraps a Langfuse observation; update() failures are swallowed (tracing is best-effort)."""

    def __init__(self, obs: Any, trace_id: str | None) -> None:
        self._obs = obs
        self.trace_id = trace_id

    def update(self, **kwargs: Any) -> None:
        try:
            self._obs.update(**kwargs)
        except Exception:  # noqa: BLE001
            log.debug("trace update failed", exc_info=True)


class Tracer:
    """Best-effort Langfuse (SDK v5) tracing. Never lets observability break a turn."""

    def __init__(self, settings: LangfuseSettings, client: Any = None) -> None:
        self._client = client
        if self._client is None and settings.active:
            try:
                from langfuse import Langfuse

                self._client = Langfuse(
                    public_key=settings.langfuse_public_key.get_secret_value(),  # type: ignore[union-attr]
                    secret_key=settings.langfuse_secret_key.get_secret_value(),  # type: ignore[union-attr]
                    host=settings.langfuse_host,
                    mask=lambda *, data, **_: redact(data),
                )
            except Exception:  # noqa: BLE001
                log.warning("Langfuse unavailable; tracing disabled", exc_info=True)
                self._client = None

    @contextmanager
    def span(self, name: str, **attrs: Any):
        cm = None
        if self._client is not None:
            try:
                cm = self._client.start_as_current_observation(
                    name=name, as_type="agent", metadata=attrs or None
                )
                obs = cm.__enter__()
            except Exception:  # noqa: BLE001
                log.warning("could not start trace span; continuing untraced", exc_info=True)
                cm = None
        if cm is None:
            yield _NoopSpan()
            return
        try:
            trace_id = self._client.get_current_trace_id()
        except Exception:  # noqa: BLE001
            trace_id = None
        try:
            yield _SpanHandle(obs, trace_id)
        finally:
            try:
                cm.__exit__(None, None, None)
            except Exception:  # noqa: BLE001
                log.debug("trace span close failed", exc_info=True)

    @property
    def active(self) -> bool:
        return self._client is not None

    def delete_traces(self, trace_ids) -> None:
        """Delete traces by id ("Delete my data", contracts §7) via the Langfuse public API
        (``DELETE /api/public/traces`` with ``traceIds``). Raises on failure so the caller can
        retry; deletion is asynchronous on the Langfuse side."""
        if self._client is None:
            raise RuntimeError("Langfuse is not configured")
        ids = [str(t) for t in trace_ids]
        if ids:
            self._client.api.trace.delete_multiple(trace_ids=ids)

    def flush(self) -> None:
        if self._client is not None:
            try:
                self._client.flush()
            except Exception:  # noqa: BLE001
                log.debug("trace flush failed", exc_info=True)
