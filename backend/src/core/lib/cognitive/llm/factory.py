"""The ONE place LangChain chat models are constructed.

`LLM_PROVIDER` picks the integration; everything else comes from settings or
from the `BaseLLM` subclass asking for the model. To support another provider
(Bedrock, Vertex, Ollama...), add its name to `LLM` in
`src/core/artifacts/constants/default.py` and a branch here -- nothing else changes.

`core42` serves both Claude and OpenAI models: an LLM_MODEL starting with
`claude` gets `Core42ChatAnthropic`, anything else (gpt-4.1...) gets `ChatOpenAI`.
"""

from typing import Any

from langchain_core.language_models import BaseChatModel

from src.core.artifacts.constants.default import CORE42, LLM
from src.core.utils.metering import Meter


def build_chat_model(
    *,
    provider: str,
    api_key: str,
    model: str,
    base_url: str | None,
    api_version: str | None,
    max_tokens: int | None,
    temperature: float | None,
    timeout_seconds: int,
    max_retries: int,
    **model_kwargs: Any,
) -> BaseChatModel:
    m = Meter(LLM.METER_BUILD_CHAT_MODEL.format(provider=provider))
    try:
        common: dict[str, Any] = dict(api_key=api_key, timeout=timeout_seconds, max_retries=max_retries, **model_kwargs)
        if max_tokens is not None:
            common.update(max_tokens=max_tokens)
        if temperature is not None:
            common.update(temperature=temperature)

        if provider == LLM.PROVIDER_CORE42:
            # Core42 serves Claude with an Anthropic body and OpenAI models (gpt-4.1...)
            # with an OpenAI body, both at <base>/chat/completions with a Bearer key.
            if model.lower().startswith(CORE42.ANTHROPIC_MODEL_PREFIX):
                from src.core.lib.cognitive.llm.core42 import (
                    Core42ChatAnthropic,
                    core42_kwargs,
                )

                return Core42ChatAnthropic(model=model, **core42_kwargs(base_url), **common)
            return _chat_openai(model=model, base_url=base_url or CORE42.DEFAULT_BASE_URL, common=common)

        if provider == LLM.PROVIDER_OPENAI:
            return _chat_openai(model=model, base_url=base_url, common=common)

        if provider == LLM.PROVIDER_ANTHROPIC:
            from langchain_anthropic import ChatAnthropic

            if base_url:
                common.update(base_url=base_url)
            return ChatAnthropic(model=model, **common)

        if provider == LLM.PROVIDER_AZURE_OPENAI:
            from langchain_openai import AzureChatOpenAI

            return AzureChatOpenAI(
                azure_endpoint=base_url,
                api_version=api_version,
                azure_deployment=model,
                stream_usage=True,  # token usage on streamed replies too
                **common,
            )

        raise ValueError(LLM.ERR_UNKNOWN_PROVIDER.format(provider=provider, providers=LLM.PROVIDERS))
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def _chat_openai(*, model: str, base_url: str | None, common: dict[str, Any]) -> BaseChatModel:
    """ChatOpenAI for OpenAI itself or an OpenAI-compatible endpoint (incl. Core42)."""
    m = Meter(LLM.METER_BUILD_CHAT_OPENAI)
    try:
        from langchain_openai import ChatOpenAI

        kwargs = dict(common)
        if base_url:
            kwargs.update(base_url=base_url)
            # langchain-openai sends `max_completion_tokens` (OpenAI's newer name).
            # OpenAI-compatible gateways such as Core42 require the classic
            # `max_tokens`, so send that one instead.
            if LLM.KWARG_MAX_TOKENS in kwargs:
                extra_body = {**kwargs.get(LLM.KWARG_EXTRA_BODY, {})}
                extra_body[LLM.KWARG_MAX_TOKENS] = kwargs.pop(LLM.KWARG_MAX_TOKENS)
                kwargs.update(extra_body=extra_body)
        return ChatOpenAI(model=model, stream_usage=True, **kwargs)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
