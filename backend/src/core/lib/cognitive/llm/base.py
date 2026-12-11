"""`BaseLLM` -- the super class for every LLM use in the app, built on LangChain.

Client creation and client calling live here, in one place. Use it directly:

    llm = BaseLLM()
    reply = await llm.ainvoke("Summarise: ...")              # AIMessage; reply.content
    async for chunk in llm.astream("Tell me a story"): ...   # AIMessageChunk

or subclass it so a service *is* an LLM with its own defaults:

    class LeaveAssistant(BaseLLM):
        system_prompt = "You help employees with leave questions."
        temperature = 0

        async def answer(self, question: str) -> str:
            return (await self.ainvoke(question)).content

The full API mirrors LangChain's Runnable interface:

    invoke / ainvoke / stream / astream / batch / abatch
    bind_tools([...], tool_choice=...)         -> a copy with tools bound
    with_structured_output(Model)              -> a copy whose calls return Model instances
    with_params(temperature=0, model=...)      -> a copy with different settings
    arun_tools(input) / run_tools(input)       -> executes the tool-call loop to a final answer
    as_runnable()                              -> plain Runnable for LCEL: `prompt | llm.as_runnable()`

`bind_tools`, `with_structured_output` and `with_params` never modify the
instance -- they return a configured copy -- so instances can be shared.

Under the hood: one LangChain chat model per API key (built by `factory`,
cached per configuration for connection reuse), chained with
`with_fallbacks` so a rate-limited / exhausted key falls through to the next.
In async code (every FastAPI route) use the `a*` methods; the sync ones block
the thread and are for scripts and worker threads.
"""

import copy
import threading
from collections.abc import AsyncIterator, Callable, Iterator, Sequence
from typing import Any, Self

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, SystemMessage, ToolMessage, convert_to_messages
from langchain_core.prompt_values import PromptValue
from langchain_core.runnables import Runnable, RunnableConfig, RunnableLambda
from langchain_core.tools import BaseTool
from langchain_core.tools import tool as make_tool
from loguru import logger

from src.core.artifacts.constants.default import LLM, TEXT
from src.core.config import get_settings
from src.core.exceptions import ServiceUnavailableError
from src.core.lib.cognitive._keys import ROTATABLE_ERRORS, llm_api_keys
from src.core.lib.cognitive.llm.factory import build_chat_model
from src.core.lib.cognitive.usage import LLMUsageHandler
from src.core.utils.metering import Meter

#: Built chat models per configuration -- shared by every BaseLLM instance and
#: subclass with the same settings, so HTTP connections are reused.
_MODEL_CACHE: dict[tuple, list[BaseChatModel]] = {}
_MODEL_CACHE_LOCK = threading.Lock()
#: Per configuration: which key to try first (moves on after a key fails).
_START_INDEX: dict[tuple, int] = {}


class ToolLoopLimitError(RuntimeError):
    pass


def clear_model_cache() -> None:
    with _MODEL_CACHE_LOCK:
        _MODEL_CACHE.clear()
        _START_INDEX.clear()


class BaseLLM:
    # Class-level defaults; None = take it from settings (LLM_*).
    provider: str | None = None
    model: str | None = None
    max_tokens: int | None = None
    temperature: float | None = None
    system_prompt: str | None = None

    def __init__(
        self,
        *,
        provider: str | None = None,
        model: str | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
        system_prompt: str | None = None,
        **model_kwargs: Any,
    ) -> None:
        settings = get_settings()
        given = dict(
            provider=provider,
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
            system_prompt=system_prompt,
        )
        for name, value in given.items():
            if value is not None:
                setattr(self, name, value)
        # Fill whatever neither the subclass nor the caller set.
        self.provider = self.provider or settings.llm_provider
        self.model = self.model or settings.llm_model
        if self.max_tokens is None:
            self.max_tokens = settings.llm_max_tokens
        if self.temperature is None:
            self.temperature = settings.llm_temperature
        #: Extra kwargs passed to the LangChain model constructor (top_p, model_kwargs...).
        self.model_kwargs: dict[str, Any] = model_kwargs
        #: Applied to each per-key chat model: bind_tools / with_structured_output.
        self._binder: Callable[[BaseChatModel], Runnable] | None = None
        self._tools: dict[str, BaseTool] = {}

    def __repr__(self) -> str:
        return LLM.REPR.format(cls=type(self).__name__, provider=self.provider, model=self.model)

    # ── Client creation (one place) ─────────────────────────────────────────

    def _cache_key(self) -> tuple:
        return (
            self.provider,
            self.model,
            self.max_tokens,
            self.temperature,
            tuple(sorted((k, repr(v)) for k, v in self.model_kwargs.items())),
        )

    def _chat_models(self) -> list[BaseChatModel]:
        """One LangChain chat model per API key, in rotation order."""
        key = self._cache_key()
        if key in _MODEL_CACHE:
            return _MODEL_CACHE[key]
        m = Meter(LLM.METER_BUILD_MODELS.format(label=self._label))
        try:
            with _MODEL_CACHE_LOCK:
                if key not in _MODEL_CACHE:
                    api_keys, _ = llm_api_keys()
                    if not api_keys:
                        raise ServiceUnavailableError(LLM.ERR_NOT_CONFIGURED)
                    s = get_settings()
                    _MODEL_CACHE[key] = [
                        build_chat_model(
                            provider=self.provider,
                            api_key=api_key,
                            model=self.model,
                            base_url=s.llm_base_url,
                            api_version=s.llm_api_version,
                            max_tokens=self.max_tokens,
                            temperature=self.temperature,
                            timeout_seconds=s.llm_timeout_seconds,
                            max_retries=s.llm_max_retries,
                            **self.model_kwargs,
                        )
                        for api_key in api_keys
                    ]
                return _MODEL_CACHE[key]
        except Exception as exc:
            m.error(exc)
            raise
        finally:
            m.done()

    @property
    def chat_model(self) -> BaseChatModel:
        """The first (primary) LangChain model, for APIs that need a raw BaseChatModel."""
        return self._chat_models()[0]

    def _demote_on_error(self, key: tuple, index: int, count: int) -> Callable[[Any], None]:
        """Listener: when key #index fails with a rotatable error, make the next key
        the starting point for later calls, so an exhausted key is not retried first
        on every request."""

        def on_error(run: Any) -> None:
            m = Meter(LLM.METER_KEY_FAILOVER.format(label=self._label))
            try:
                error = getattr(run, LLM.RUN_ERROR_ATTR, None) or TEXT.EMPTY
                if any(cls.__name__ in str(error) for cls in ROTATABLE_ERRORS):
                    with _MODEL_CACHE_LOCK:
                        if _START_INDEX.get(key, 0) == index:
                            _START_INDEX[key] = (index + 1) % count
                            logger.warning(LLM.LOG_KEY_FAILOVER.format(failed=index + 1, next=(index + 1) % count + 1))
            except Exception as exc:
                m.error(exc)
                raise
            finally:
                m.done()

        return on_error

    def as_runnable(self) -> Runnable:
        """The configured LangChain Runnable: system prompt -> model (+tools /
        structured output) with key fallbacks. Usable in any LCEL chain."""
        models = self._chat_models()
        key, count = self._cache_key(), len(models)
        start = _START_INDEX.get(key, 0) % count
        order = [(start + offset) % count for offset in range(count)]
        runnables: list[Runnable] = []
        for index in order:
            runnable: Runnable = self._binder(models[index]) if self._binder else models[index]
            # Token usage of whichever key answers (see core/lib/cognitive/usage.py).
            handler = LLMUsageHandler(
                operation=self._label, provider=self.provider, model=self.model, key_slot=index + 1
            )
            runnable = runnable.with_config(callbacks=[handler])
            if count > 1:
                runnable = runnable.with_listeners(on_error=self._demote_on_error(key, index, count))
            runnables.append(runnable)
        primary, *fallbacks = runnables
        if fallbacks:
            primary = primary.with_fallbacks(fallbacks, exceptions_to_handle=ROTATABLE_ERRORS)
        return RunnableLambda(self._prepare, name=LLM.PREPARE_RUNNABLE_NAME) | primary

    # ── Input handling ──────────────────────────────────────────────────────

    def _prepare(self, value: Any) -> list[BaseMessage]:
        """str / (role, content) tuples / dicts / messages / PromptValue -> messages,
        with `system_prompt` prepended unless the input already has a system message."""
        if isinstance(value, PromptValue):
            messages = value.to_messages()
        elif isinstance(value, str):
            messages = convert_to_messages([(LLM.HUMAN_ROLE, value)])
        else:
            messages = convert_to_messages(value)
        if self.system_prompt and not any(isinstance(m, SystemMessage) for m in messages):
            messages = [SystemMessage(self.system_prompt), *messages]
        return messages

    # ── Configured copies ───────────────────────────────────────────────────

    def _copy(self) -> Self:
        clone = copy.copy(self)
        clone.model_kwargs = dict(self.model_kwargs)
        clone._tools = dict(self._tools)
        return clone

    def with_params(self, **params: Any) -> Self:
        """A copy with other settings, e.g. `llm.with_params(temperature=0, max_tokens=500)`.
        Bound tools / structured output carry over."""
        clone = self._copy()
        for name, value in params.items():
            if name in LLM.ATTRIBUTES:
                setattr(clone, name, value)
            else:
                clone.model_kwargs[name] = value
        return clone

    def bind_tools(
        self,
        tools: Sequence[Any],
        *,
        tool_choice: str | None = None,
        **kwargs: Any,
    ) -> Self:
        """A copy that offers `tools` on every call (replaces earlier bindings).

        `tools`: `@tool` functions (`from src.core.lib.cognitive.llm import tool`),
        plain functions, Pydantic models or tool-spec dicts -- anything LangChain's
        `bind_tools` accepts. `tool_choice`: "auto", "any", "none" or a tool name.
        Functions and `@tool`s are also executable by `arun_tools`.
        """
        clone = self._copy()
        tools = list(tools)
        clone._tools = {}
        for t in tools:
            if isinstance(t, BaseTool):
                clone._tools[t.name] = t
            elif callable(t) and not isinstance(t, type):
                converted = make_tool(t)
                clone._tools[converted.name] = converted
        clone._binder = lambda model: model.bind_tools(tools, tool_choice=tool_choice, **kwargs)
        return clone

    def with_structured_output(self, schema: Any, *, include_raw: bool = False, **kwargs: Any) -> Self:
        """A copy whose invoke/ainvoke return `schema` instances (Pydantic model ->
        instance, TypedDict / JSON-schema dict -> dict). With `include_raw=True`
        the result is {"raw": AIMessage, "parsed": ..., "parsing_error": ...}.
        Replaces any bound tools. `method` defaults to LLM_STRUCTURED_OUTPUT_METHOD."""
        kwargs.setdefault(LLM.KWARG_METHOD, get_settings().llm_structured_output_method)
        clone = self._copy()
        clone._tools = {}
        clone._binder = lambda model: model.with_structured_output(schema, include_raw=include_raw, **kwargs)
        return clone

    # ── Calls ───────────────────────────────────────────────────────────────

    @property
    def _label(self) -> str:
        return LLM.LABEL.format(cls=type(self).__name__)

    def invoke(self, input: Any, config: RunnableConfig | None = None, **kwargs: Any) -> Any:
        m = Meter(LLM.METER_INVOKE.format(label=self._label))
        try:
            return self.as_runnable().invoke(input, config, **kwargs)
        except Exception as exc:
            m.error(exc)
            raise
        finally:
            m.done()

    async def ainvoke(self, input: Any, config: RunnableConfig | None = None, **kwargs: Any) -> Any:
        m = Meter(LLM.METER_AINVOKE.format(label=self._label))
        try:
            return await self.as_runnable().ainvoke(input, config, **kwargs)
        except Exception as exc:
            m.error(exc)
            raise
        finally:
            m.done()

    def stream(self, input: Any, config: RunnableConfig | None = None, **kwargs: Any) -> Iterator[Any]:
        """The metering line covers the whole stream, first chunk to last."""
        m = Meter(LLM.METER_STREAM.format(label=self._label))
        try:
            yield from self.as_runnable().stream(input, config, **kwargs)
        except Exception as exc:
            m.error(exc)
            raise
        finally:
            m.done()

    async def astream(self, input: Any, config: RunnableConfig | None = None, **kwargs: Any) -> AsyncIterator[Any]:
        """The metering line covers the whole stream, first chunk to last."""
        m = Meter(LLM.METER_ASTREAM.format(label=self._label))
        try:
            async for chunk in self.as_runnable().astream(input, config, **kwargs):
                yield chunk
        except Exception as exc:
            m.error(exc)
            raise
        finally:
            m.done()

    def batch(self, inputs: list[Any], config: RunnableConfig | None = None, **kwargs: Any) -> list[Any]:
        m = Meter(LLM.METER_BATCH.format(label=self._label, count=len(inputs)))
        try:
            return self.as_runnable().batch(inputs, config, **kwargs)
        except Exception as exc:
            m.error(exc)
            raise
        finally:
            m.done()

    async def abatch(self, inputs: list[Any], config: RunnableConfig | None = None, **kwargs: Any) -> list[Any]:
        m = Meter(LLM.METER_ABATCH.format(label=self._label, count=len(inputs)))
        try:
            return await self.as_runnable().abatch(inputs, config, **kwargs)
        except Exception as exc:
            m.error(exc)
            raise
        finally:
            m.done()

    # ── Tool loop ───────────────────────────────────────────────────────────

    async def _arun_tool(self, call: dict[str, Any], config: RunnableConfig | None) -> ToolMessage:
        """Run one tool call. A failing tool becomes an error ToolMessage for the
        model instead of aborting the loop, so the model can recover or explain."""
        name = call[LLM.TOOL_CALL_NAME]
        m = Meter(LLM.METER_TOOL.format(name=name))
        try:
            tool = self._tools.get(name)
            if tool is None:
                raise LookupError(LLM.ERR_UNKNOWN_TOOL.format(name=name))
            return await tool.ainvoke(call, config)
        except Exception as exc:
            m.warn(exc)
            return ToolMessage(
                content=LLM.TOOL_ERROR_CONTENT.format(exc=exc),
                tool_call_id=call[LLM.TOOL_CALL_ID],
                name=name,
                status=LLM.TOOL_ERROR_STATUS,
            )
        finally:
            m.done()

    def _run_tool(self, call: dict[str, Any], config: RunnableConfig | None) -> ToolMessage:
        """Sync version of `_arun_tool`."""
        name = call[LLM.TOOL_CALL_NAME]
        m = Meter(LLM.METER_TOOL.format(name=name))
        try:
            tool = self._tools.get(name)
            if tool is None:
                raise LookupError(LLM.ERR_UNKNOWN_TOOL.format(name=name))
            return tool.invoke(call, config)
        except Exception as exc:
            m.warn(exc)
            return ToolMessage(
                content=LLM.TOOL_ERROR_CONTENT.format(exc=exc),
                tool_call_id=call[LLM.TOOL_CALL_ID],
                name=name,
                status=LLM.TOOL_ERROR_STATUS,
            )
        finally:
            m.done()

    async def arun_tools(
        self, input: Any, config: RunnableConfig | None = None, *, max_iterations: int = LLM.MAX_TOOL_ITERATIONS
    ) -> AIMessage:
        """Call the model, run every tool it asks for, feed results back, repeat
        until it answers without tool calls. Returns that final AIMessage."""
        m = Meter(LLM.METER_ARUN_TOOLS.format(label=self._label))
        try:
            messages = self._prepare(input)
            for _ in range(max_iterations):
                reply: AIMessage = await self.ainvoke(messages, config)
                if not reply.tool_calls:
                    return reply
                messages.append(reply)
                for call in reply.tool_calls:
                    messages.append(await self._arun_tool(call, config))
            raise ToolLoopLimitError(LLM.ERR_TOOL_LOOP_LIMIT.format(count=max_iterations))
        except Exception as exc:
            m.error(exc)
            raise
        finally:
            m.done()

    def run_tools(
        self, input: Any, config: RunnableConfig | None = None, *, max_iterations: int = LLM.MAX_TOOL_ITERATIONS
    ) -> AIMessage:
        """Sync version of `arun_tools`."""
        m = Meter(LLM.METER_RUN_TOOLS.format(label=self._label))
        try:
            messages = self._prepare(input)
            for _ in range(max_iterations):
                reply: AIMessage = self.invoke(messages, config)
                if not reply.tool_calls:
                    return reply
                messages.append(reply)
                for call in reply.tool_calls:
                    messages.append(self._run_tool(call, config))
            raise ToolLoopLimitError(LLM.ERR_TOOL_LOOP_LIMIT.format(count=max_iterations))
        except Exception as exc:
            m.error(exc)
            raise
        finally:
            m.done()

    async def check_connection(self) -> None:
        """Cheap live call: confirms the provider and at least one key work."""
        m = Meter(LLM.METER_CHECK_CONNECTION.format(label=self._label))
        try:
            await self.with_params(max_tokens=LLM.CHECK_MAX_TOKENS).ainvoke(LLM.CHECK_PROMPT)
        except Exception as exc:
            m.error(exc)
            raise
        finally:
            m.done()
