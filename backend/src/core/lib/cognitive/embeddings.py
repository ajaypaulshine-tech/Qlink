"""Embeddings built on LangChain, with key rotation.

`EmbeddingClient` IS a LangChain `Embeddings`, so it plugs straight into any
LangChain vector store / retriever, and can be used directly:

    vectors = await embedder.aembed_documents(["chunk one", "chunk two"])
    vector  = await embedder.aembed_query("what is our leave policy?")

It holds one provider model per API key and moves to the next key on a
rate-limit / quota / transport error (`ROTATABLE_ERRORS`).
"""

from collections.abc import Callable
from typing import Any, Self

from langchain_core.embeddings import Embeddings
from loguru import logger

from src.core.artifacts.constants.default import EMBEDDINGS
from src.core.config import get_settings
from src.core.lib.cognitive._keys import ROTATABLE_ERRORS, embedding_api_keys
from src.core.lib.cognitive.usage import (
    AsyncUsageRecordingEmbeddings,
    UsageRecordingEmbeddings,
)
from src.core.utils.metering import Meter


def _record_usage(model: Embeddings, *, provider: str, model_name: str, key_slot: int) -> Embeddings:
    """Swap the model's SDK clients for wrappers that record each response's token usage."""
    labels = dict(provider=provider, model=model_name, key_slot=key_slot)
    if getattr(model, EMBEDDINGS.CLIENT_ATTR, None) is not None:
        model.client = UsageRecordingEmbeddings(model.client, **labels)  # type: ignore[attr-defined]
    if getattr(model, EMBEDDINGS.ASYNC_CLIENT_ATTR, None) is not None:
        model.async_client = AsyncUsageRecordingEmbeddings(model.async_client, **labels)  # type: ignore[attr-defined]
    return model


def build_embeddings(api_key: str, key_slot: int = 1) -> Embeddings:
    """The ONE place embedding models are constructed (EMBEDDING_PROVIDER).
    `key_slot` (1-based) is recorded with the token usage, never the key."""
    m = Meter(EMBEDDINGS.METER_BUILD)
    try:
        s = get_settings()
        common: dict[str, Any] = dict(
            model=s.embedding_model,
            api_key=api_key,
            chunk_size=s.embedding_batch_size,
            max_retries=s.embedding_max_retries,
            timeout=s.embedding_timeout_seconds,
            # Send raw text: tiktoken pre-tokenisation only suits OpenAI's own models.
            check_embedding_ctx_length=False,
        )
        if s.embedding_dimensions:
            common.update(dimensions=s.embedding_dimensions)

        labels = dict(provider=s.embedding_provider, model_name=s.embedding_model, key_slot=key_slot)
        if s.embedding_provider == EMBEDDINGS.PROVIDER_OPENAI:
            from langchain_openai import OpenAIEmbeddings

            if s.embedding_base_url:
                common.update(base_url=s.embedding_base_url)
            return _record_usage(OpenAIEmbeddings(**common), **labels)

        if s.embedding_provider == EMBEDDINGS.PROVIDER_AZURE_OPENAI:
            from langchain_openai import AzureOpenAIEmbeddings

            model = AzureOpenAIEmbeddings(
                azure_endpoint=s.embedding_base_url,
                api_version=s.embedding_api_version,
                azure_deployment=s.embedding_model,
                **common,
            )
            return _record_usage(model, **labels)

        raise ValueError(EMBEDDINGS.ERR_UNKNOWN_PROVIDER.format(provider=s.embedding_provider))
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def _clean(texts: list[str]) -> list[str]:
    # Most providers reject empty strings.
    return [text if text.strip() else EMBEDDINGS.BLANK_TEXT for text in texts]


#: Returned by `_attempt` when the current key failed with a rotatable error.
_ROTATED = object()


class EmbeddingClient(Embeddings):
    def __init__(self, models: list[Embeddings], model_name: str = EMBEDDINGS.NO_MODEL_NAME) -> None:
        if not models:
            raise ValueError(EMBEDDINGS.ERR_NO_MODELS)
        self._models = models
        self._index = 0
        self.model = model_name

    @classmethod
    def from_settings(cls) -> Self:
        m = Meter(EMBEDDINGS.METER_FROM_SETTINGS)
        try:
            keys, _ = embedding_api_keys()
            models = [build_embeddings(key, key_slot=slot) for slot, key in enumerate(keys, start=1)]
            return cls(models, model_name=get_settings().embedding_model)
        except Exception as exc:
            m.error(exc)
            raise
        finally:
            m.done()

    # ── Key rotation ────────────────────────────────────────────────────────
    # `_attempt` / `_aattempt` hold the one try per key; `_call` / `_acall` only
    # loop over the keys and run inside the public method's try.

    def _rotate(self, exc: BaseException) -> None:
        self._index = (self._index + 1) % len(self._models)
        logger.warning(
            EMBEDDINGS.LOG_ROTATE.format(error=type(exc).__name__, index=self._index + 1, count=len(self._models))
        )

    def _attempt(self, fn: Callable[[Embeddings], Any], errors: list[BaseException]) -> Any:
        try:
            return fn(self._models[self._index])
        except ROTATABLE_ERRORS as exc:
            errors.append(exc)
            self._rotate(exc)
            return _ROTATED

    async def _aattempt(self, fn: Callable[[Embeddings], Any], errors: list[BaseException]) -> Any:
        try:
            return await fn(self._models[self._index])
        except ROTATABLE_ERRORS as exc:
            errors.append(exc)
            self._rotate(exc)
            return _ROTATED

    def _call(self, fn: Callable[[Embeddings], Any]) -> Any:
        errors: list[BaseException] = []
        for _ in range(len(self._models)):
            result = self._attempt(fn, errors)
            if result is not _ROTATED:
                return result
        raise RuntimeError(EMBEDDINGS.ERR_ALL_KEYS_FAILED) from errors[-1]

    async def _acall(self, fn: Callable[[Embeddings], Any]) -> Any:
        errors: list[BaseException] = []
        for _ in range(len(self._models)):
            result = await self._aattempt(fn, errors)
            if result is not _ROTATED:
                return result
        raise RuntimeError(EMBEDDINGS.ERR_ALL_KEYS_FAILED) from errors[-1]

    # ── LangChain Embeddings interface ──────────────────────────────────────

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        m = Meter(EMBEDDINGS.METER_EMBED_DOCUMENTS.format(count=len(texts)))
        try:
            if not texts:
                return []
            cleaned = _clean(texts)
            return self._call(lambda model: model.embed_documents(cleaned))
        except Exception as exc:
            m.error(exc)
            raise
        finally:
            m.done()

    def embed_query(self, text: str) -> list[float]:
        m = Meter(EMBEDDINGS.METER_EMBED_QUERY)
        try:
            cleaned = _clean([text])[0]
            return self._call(lambda model: model.embed_query(cleaned))
        except Exception as exc:
            m.error(exc)
            raise
        finally:
            m.done()

    async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
        m = Meter(EMBEDDINGS.METER_AEMBED_DOCUMENTS.format(count=len(texts)))
        try:
            if not texts:
                return []
            cleaned = _clean(texts)
            return await self._acall(lambda model: model.aembed_documents(cleaned))
        except Exception as exc:
            m.error(exc)
            raise
        finally:
            m.done()

    async def aembed_query(self, text: str) -> list[float]:
        m = Meter(EMBEDDINGS.METER_AEMBED_QUERY)
        try:
            cleaned = _clean([text])[0]
            return await self._acall(lambda model: model.aembed_query(cleaned))
        except Exception as exc:
            m.error(exc)
            raise
        finally:
            m.done()

    async def check_connection(self) -> None:
        m = Meter(EMBEDDINGS.METER_CHECK_CONNECTION)
        try:
            await self.aembed_query(EMBEDDINGS.CHECK_TEXT)
        except Exception as exc:
            m.error(exc)
            raise
        finally:
            m.done()
