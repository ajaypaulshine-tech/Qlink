"""Token usage tracking for every LLM and embedding call.

The counts are the ones the PROVIDER reports (never estimated):

- LLM: LangChain's `usage_metadata` on each response, captured by
  `LLMUsageHandler`, which `BaseLLM` attaches to every per-key model. This covers
  invoke / stream / batch / structured output / the tool loop. A key that fails
  and falls back reports nothing; the key that answers is recorded.
- Embeddings: the `usage` of each embeddings API response (one record per
  provider request, i.e. per batch of EMBEDDING_BATCH_SIZE texts).

Each call gives one `TokenUsage` record, which is:

1. logged as one line in `<APP_CODE>_USAGE.log`, with the request id and user;
2. added to every open `track_usage()` block, so a service can read its own totals;
3. queued for `APP_TOKEN_USAGE` (DDL 01) and written in batches by a background
   task, when TOKEN_USAGE_PERSIST is on and the database is configured. The write
   never blocks or fails a request; if the database is down, the records are lost
   but the log lines remain.

Per-feature totals and attribution:

    with track_usage(operation="leave.summarise") as used:
        reply = await llm.ainvoke(text)
        vectors = await embedder.aembed_documents(chunks)
    used.total_tokens, used.calls

Tracking never raises into the LLM / embedding call it measures.
"""

import asyncio
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import asdict, dataclass
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.outputs import LLMResult
from loguru import logger

from src.core.artifacts.constants.default import AUDIT, LOG_CONTEXT, METERING, USAGE
from src.core.config import get_settings
from src.core.utils.log_context import get_request_id, get_user_email
from src.core.utils.metering import Meter
from src.db.repository import token_usage_repository


@dataclass(frozen=True, slots=True)
class TokenUsage:
    """One provider call. `key_slot` is the 1-based number of the API key used, never the key."""

    service: str
    operation: str
    provider: str
    model: str
    key_slot: int
    item_count: int = 1
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    cache_read_tokens: int = 0
    cache_creation_tokens: int = 0
    reasoning_tokens: int = 0


@dataclass(slots=True)
class UsageTotals:
    """Running totals of a `track_usage()` block."""

    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    cache_read_tokens: int = 0
    cache_creation_tokens: int = 0
    reasoning_tokens: int = 0

    def add(self, usage: TokenUsage) -> None:
        self.calls += 1
        self.input_tokens += usage.input_tokens
        self.output_tokens += usage.output_tokens
        self.total_tokens += usage.total_tokens
        self.cache_read_tokens += usage.cache_read_tokens
        self.cache_creation_tokens += usage.cache_creation_tokens
        self.reasoning_tokens += usage.reasoning_tokens


#: Open `track_usage()` blocks in this context (nested blocks all receive each call).
_trackers: ContextVar[tuple[UsageTotals, ...]] = ContextVar(USAGE.VAR_TRACKERS, default=())
#: Operation label from the innermost `track_usage(operation=...)`.
_operation: ContextVar[str | None] = ContextVar(USAGE.VAR_OPERATION, default=None)


@contextmanager
def track_usage(operation: str | None = None) -> Iterator[UsageTotals]:
    """Totals of every LLM / embedding call made inside the block (also in tasks it
    starts). `operation` labels those calls in the log and the table, for cost per feature."""
    totals = UsageTotals()
    trackers_token = _trackers.set((*_trackers.get(), totals))
    operation_token = _operation.set(operation) if operation else None
    try:
        yield totals
    finally:
        if operation_token is not None:
            _operation.reset(operation_token)
        _trackers.reset(trackers_token)


def current_operation(default: str) -> str:
    return _operation.get() or default


def record(usage: TokenUsage) -> None:
    """Log, total and queue one call's usage. Never raises."""
    m = Meter(USAGE.METER_RECORD)
    try:
        if not get_settings().token_usage_enabled:
            return
        for totals in _trackers.get():
            totals.add(usage)
        logger.bind(**{METERING.LOG_TYPE_KEY: USAGE.LOG_TYPE}).info(USAGE.LOG_LINE.format(**asdict(usage)))
        _writer.offer(_row(usage))
    except Exception as exc:
        m.warn(exc)
    finally:
        m.done()


def _row(usage: TokenUsage) -> dict[str, Any]:
    """Bind values for TOKEN_USAGE.SQL_INSERT. Request id and user are read NOW,
    in the caller's context, not later in the writer task."""
    request_id, email = get_request_id(), get_user_email()
    known_email = email if email != LOG_CONTEXT.UNSET else None
    return dict(
        asdict(usage),
        request_id=request_id if request_id != LOG_CONTEXT.UNSET else None,
        user_email=known_email,
        actor=known_email or AUDIT.SYSTEM_ACTOR,
    )


# ── LLM: LangChain callback ─────────────────────────────────────────────────


def _count(details: dict[str, Any] | None, key: str) -> int:
    return int((details or {}).get(key) or 0)


class LLMUsageHandler(BaseCallbackHandler):
    """Records `usage_metadata` when a chat model run ends. `BaseLLM.as_runnable`
    attaches one per API key, so the record knows which key answered."""

    #: Run in the caller's thread / event loop: keeps the request context, and the work is tiny.
    run_inline = True

    def __init__(self, *, operation: str, provider: str, model: str, key_slot: int) -> None:
        self.operation = operation
        self.provider = provider
        self.model = model
        self.key_slot = key_slot

    def on_llm_end(self, response: LLMResult, **kwargs: Any) -> None:
        m = Meter(USAGE.METER_LLM_END)
        try:
            totals = UsageTotals()
            served_model = None
            for generation in (g for batch in response.generations for g in batch):
                message = getattr(generation, USAGE.MESSAGE_ATTR, None)
                meta = getattr(message, USAGE.USAGE_METADATA_ATTR, None)
                if not meta:
                    continue
                details_in, details_out = meta.get(USAGE.INPUT_DETAILS), meta.get(USAGE.OUTPUT_DETAILS)
                totals.calls += 1
                totals.input_tokens += _count(meta, USAGE.INPUT_TOKENS)
                totals.output_tokens += _count(meta, USAGE.OUTPUT_TOKENS)
                totals.total_tokens += _count(meta, USAGE.TOTAL_TOKENS)
                totals.cache_read_tokens += _count(details_in, USAGE.CACHE_READ)
                totals.cache_creation_tokens += _count(details_in, USAGE.CACHE_CREATION)
                totals.reasoning_tokens += _count(details_out, USAGE.REASONING)
                response_meta = getattr(message, USAGE.RESPONSE_METADATA_ATTR, None) or {}
                served_model = served_model or next(
                    (response_meta[k] for k in USAGE.MODEL_NAME_KEYS if response_meta.get(k)), None
                )
            operation = current_operation(self.operation)
            if not totals.calls:
                logger.warning(USAGE.LOG_NOT_REPORTED.format(operation=operation))
                return
            record(
                TokenUsage(
                    service=USAGE.SERVICE_LLM,
                    operation=operation,
                    provider=self.provider,
                    model=served_model or self.model,
                    key_slot=self.key_slot,
                    input_tokens=totals.input_tokens,
                    output_tokens=totals.output_tokens,
                    total_tokens=totals.total_tokens,
                    cache_read_tokens=totals.cache_read_tokens,
                    cache_creation_tokens=totals.cache_creation_tokens,
                    reasoning_tokens=totals.reasoning_tokens,
                )
            )
        except Exception as exc:
            m.warn(exc)
        finally:
            m.done()


# ── Embeddings: wrapper around the OpenAI SDK `embeddings` resource ─────────


def record_embedding_response(
    response: Any, kwargs: dict[str, Any], *, provider: str, model: str, key_slot: int
) -> None:
    """Record the `usage` of one embeddings API response. Never raises."""
    m = Meter(USAGE.METER_EMBED_RESPONSE)
    try:
        usage = getattr(response, USAGE.EMBED_USAGE_ATTR, None)
        operation = current_operation(USAGE.OPERATION_EMBEDDINGS)
        if usage is None:
            logger.warning(USAGE.LOG_NOT_REPORTED.format(operation=operation))
            return
        texts = kwargs.get(USAGE.EMBED_INPUT_KWARG)
        prompt_tokens = int(getattr(usage, USAGE.EMBED_PROMPT_TOKENS_ATTR, 0) or 0)
        record(
            TokenUsage(
                service=USAGE.SERVICE_EMBEDDINGS,
                operation=operation,
                provider=provider,
                model=model,
                key_slot=key_slot,
                item_count=len(texts) if isinstance(texts, list) else 1,
                input_tokens=prompt_tokens,
                total_tokens=int(getattr(usage, USAGE.EMBED_TOTAL_TOKENS_ATTR, 0) or prompt_tokens),
            )
        )
    except Exception as exc:
        m.warn(exc)
    finally:
        m.done()


class UsageRecordingEmbeddings:
    """Stands in for `OpenAIEmbeddings.client` (the SDK's `embeddings` resource):
    calls the real `create`, records the response's `usage`, returns it unchanged.
    LangChain drops `usage`, so this is the only place it can be read."""

    def __init__(self, inner: Any, *, provider: str, model: str, key_slot: int) -> None:
        self._inner = inner
        self._labels = dict(provider=provider, model=model, key_slot=key_slot)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    def create(self, **kwargs: Any) -> Any:
        response = self._inner.create(**kwargs)
        record_embedding_response(response, kwargs, **self._labels)
        return response


class AsyncUsageRecordingEmbeddings(UsageRecordingEmbeddings):
    """Async version, for `OpenAIEmbeddings.async_client`."""

    async def create(self, **kwargs: Any) -> Any:  # type: ignore[override]
        response = await self._inner.create(**kwargs)
        record_embedding_response(response, kwargs, **self._labels)
        return response


# ── Background database writer ──────────────────────────────────────────────

#: Queued by `stop()`: write what is left, then exit.
_STOP = object()


class _UsageWriter:
    """Batches usage rows into APP_TOKEN_USAGE from one background task.

    `offer()` may be called from any thread (sync LLM calls run in worker threads);
    it hands the row to the event loop with `call_soon_threadsafe`."""

    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._queue: asyncio.Queue[Any] | None = None
        self._task: asyncio.Task[None] | None = None

    def start(self) -> None:
        m = Meter(USAGE.METER_WRITER_START)
        try:
            s = get_settings()
            if not s.token_usage_enabled:
                logger.info(USAGE.LOG_DISABLED)
                return
            if not (s.token_usage_persist and s.database_configured):
                logger.info(USAGE.LOG_PERSIST_OFF)
                return
            self._loop = asyncio.get_running_loop()
            self._queue = asyncio.Queue(maxsize=USAGE.QUEUE_MAX)
            self._task = self._loop.create_task(self._run())
            logger.info(USAGE.LOG_PERSIST_ON)
        except Exception as exc:
            m.warn(exc)
        finally:
            m.done()

    def offer(self, row: dict[str, Any]) -> None:
        loop = self._loop
        if loop is not None and not loop.is_closed():
            loop.call_soon_threadsafe(self._put, row)

    def _put(self, item: Any) -> None:
        try:
            if self._queue is not None:
                self._queue.put_nowait(item)
        except asyncio.QueueFull:
            logger.warning(USAGE.LOG_QUEUE_FULL)

    async def _next_batch(self, queue: asyncio.Queue[Any]) -> tuple[list[dict[str, Any]], bool]:
        """Wait for one row, then collect more for up to FLUSH_SECONDS or FLUSH_BATCH_SIZE rows.
        Returns (rows, stop requested)."""
        first = await queue.get()
        if first is _STOP:
            return [], True
        batch, loop = [first], asyncio.get_running_loop()
        deadline = loop.time() + USAGE.FLUSH_SECONDS
        while len(batch) < USAGE.FLUSH_BATCH_SIZE:
            try:
                item = await asyncio.wait_for(queue.get(), max(deadline - loop.time(), 0))
            except TimeoutError:
                break
            if item is _STOP:
                return batch, True
            batch.append(item)
        return batch, False

    async def _flush(self, rows: Sequence[dict[str, Any]]) -> None:
        m = Meter(USAGE.METER_FLUSH.format(count=len(rows)))
        try:
            await token_usage_repository.insert_many(rows)
        except Exception as exc:
            # The rows are lost; their log lines remain. Never take the app down for this.
            m.warn(exc)
        finally:
            m.done()

    async def _run(self) -> None:
        m = Meter(USAGE.METER_WRITER_RUN)
        try:
            queue, stopping = self._queue, False
            while queue is not None and not stopping:
                rows, stopping = await self._next_batch(queue)
                if rows:
                    await self._flush(rows)
        except Exception as exc:
            m.error(exc)
            raise
        finally:
            m.done()

    async def stop(self) -> None:
        """Write the queued rows, then end the task (bounded by STOP_TIMEOUT_SECONDS)."""
        m = Meter(USAGE.METER_WRITER_STOP)
        try:
            if self._task is not None and self._queue is not None:
                # Let rows already handed over by `offer()` (call_soon_threadsafe) reach the
                # queue first, so the stop marker lands behind them.
                await asyncio.sleep(0)
                await self._queue.put(_STOP)
                await asyncio.wait_for(self._task, USAGE.STOP_TIMEOUT_SECONDS)
        except Exception as exc:
            m.warn(exc)
        finally:
            self._loop = self._queue = self._task = None
            m.done()


_writer = _UsageWriter()


def start_usage_writer() -> None:
    """Start the database writer (app startup, inside the event loop)."""
    _writer.start()


async def stop_usage_writer() -> None:
    """Flush and stop the database writer (app shutdown, before the DB pool closes)."""
    await _writer.stop()
