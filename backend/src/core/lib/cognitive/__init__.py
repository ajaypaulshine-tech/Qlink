"""Cognitive services: LLM, embeddings, document intelligence, translation.

    from src.core.lib.cognitive import LLM, Embedder, DocIntelligence       # FastAPI dependencies
    from src.core.lib.cognitive.llm import BaseLLM, tool              # to subclass / build tools

LLM and embeddings are LangChain-based; document intelligence calls the Azure
REST API directly. Each is OPTIONAL: it is available only when its keys or
endpoint are configured. Using one that is not configured raises a 503 with a
clear message, so an app that needs only the LLM never configures the others.
Translation (Google Cloud Translation v2) is optional too: `Translator` gives
the client, or None when GOOGLE_TRANSLATE_API_KEY is unset, so a caller can fall
back to the LLM. `init_cognitive_clients()` runs at startup to resolve keys once and log what
is available.

Every LLM and embedding call records its token usage (`usage.py`): a line in
<APP_CODE>_USAGE.log and a row in APP_TOKEN_USAGE. `track_usage(operation=...)`
labels calls by feature and returns their totals.

`EMBEDDING_ENABLED=false` / `DOCINTELLIGENCE_ENABLED=false` switch a service off for an
app that does not need it, whatever keys are configured: no client is built,
startup and /health/ready skip it, and its dependency returns 503.
"""

from typing import Annotated

from fastapi import Depends
from loguru import logger

from src.core.artifacts.constants.default import COGNITIVE, STATUS
from src.core.config import get_settings
from src.core.exceptions import ServiceUnavailableError
from src.core.lib.cognitive._keys import embedding_api_keys, llm_api_keys, reset_keys
from src.core.lib.cognitive.document_intelligence import (
    DocumentAnalysis,
    DocumentIntelligenceClient,
)
from src.core.lib.cognitive.embeddings import EmbeddingClient
from src.core.lib.cognitive.llm import BaseLLM, clear_model_cache
from src.core.lib.cognitive.translation import TranslationClient
from src.core.lib.cognitive.usage import (
    TokenUsage,
    UsageTotals,
    start_usage_writer,
    stop_usage_writer,
    track_usage,
)
from src.core.utils.metering import Meter

_embedder: EmbeddingClient | None = None
_docintelligence: DocumentIntelligenceClient | None = None
_translator: TranslationClient | None = None


def init_cognitive_clients() -> dict[str, str]:
    """Resolve keys and build the shared clients. Returns {service: status} for the
    startup log -- key COUNTS and sources only, never values."""
    global _embedder, _docintelligence, _translator
    m = Meter(COGNITIVE.METER_INIT_CLIENTS)
    try:
        s = get_settings()
        status: dict[str, str] = {}

        llm_keys, source = llm_api_keys()
        if llm_keys:
            status[COGNITIVE.SERVICE_LLM] = COGNITIVE.STATUS_KEYS.format(
                provider=s.llm_provider, model=s.llm_model, count=len(llm_keys), source=source
            )
            if len(llm_keys) == 1:
                logger.warning(COGNITIVE.LOG_SINGLE_LLM_KEY)
        else:
            status[COGNITIVE.SERVICE_LLM] = STATUS.NOT_CONFIGURED

        emb_keys, source = embedding_api_keys()
        if not s.embedding_enabled:
            status[COGNITIVE.SERVICE_EMBEDDINGS] = STATUS.DISABLED
        elif emb_keys:
            _embedder = EmbeddingClient.from_settings()
            status[COGNITIVE.SERVICE_EMBEDDINGS] = COGNITIVE.STATUS_KEYS.format(
                provider=s.embedding_provider, model=s.embedding_model, count=len(emb_keys), source=source
            )
        else:
            status[COGNITIVE.SERVICE_EMBEDDINGS] = STATUS.NOT_CONFIGURED

        if not s.docintelligence_enabled:
            status[COGNITIVE.SERVICE_DOCINTELLIGENCE] = STATUS.DISABLED
        elif s.docintelligence_endpoint and s.docintelligence_api_key:
            _docintelligence = DocumentIntelligenceClient(
                endpoint=s.docintelligence_endpoint,
                api_key=s.docintelligence_api_key,
                api_version=s.docintelligence_api_version,
                default_model=s.docintelligence_default_model,
                poll_interval_seconds=s.docintelligence_poll_interval_seconds,
                timeout_seconds=s.docintelligence_timeout_seconds,
            )
            status[COGNITIVE.SERVICE_DOCINTELLIGENCE] = COGNITIVE.STATUS_DOCINTELLIGENCE.format(
                endpoint=s.docintelligence_endpoint, version=s.docintelligence_api_version
            )
        else:
            status[COGNITIVE.SERVICE_DOCINTELLIGENCE] = STATUS.NOT_CONFIGURED

        if s.google_translate_api_key:
            _translator = TranslationClient(api_key=s.google_translate_api_key)
            status[COGNITIVE.SERVICE_TRANSLATION] = COGNITIVE.STATUS_TRANSLATION
        else:
            status[COGNITIVE.SERVICE_TRANSLATION] = STATUS.NOT_CONFIGURED

        return status
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def close_cognitive_clients() -> None:
    global _embedder, _docintelligence, _translator
    m = Meter(COGNITIVE.METER_CLOSE_CLIENTS)
    try:
        if _docintelligence is not None:
            await _docintelligence.aclose()
        if _translator is not None:
            await _translator.aclose()
    except Exception as exc:
        m.warn(exc)
    finally:
        _embedder = _docintelligence = _translator = None
        clear_model_cache()
        reset_keys()
        m.done()


def configured_clients() -> dict[str, object | None]:
    """Each service's client (or None) -- every one has `async check_connection()`."""
    m = Meter(COGNITIVE.METER_CONFIGURED_CLIENTS)
    try:
        return {
            COGNITIVE.SERVICE_LLM: BaseLLM() if llm_api_keys()[0] else None,
            COGNITIVE.SERVICE_EMBEDDINGS: _embedder,
            COGNITIVE.SERVICE_DOCINTELLIGENCE: _docintelligence,
        }
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def get_llm() -> BaseLLM:
    m = Meter(COGNITIVE.METER_GET_LLM)
    try:
        if not llm_api_keys()[0]:
            raise ServiceUnavailableError(COGNITIVE.ERR_LLM_NOT_CONFIGURED)
        return BaseLLM()
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def get_embedder() -> EmbeddingClient:
    m = Meter(COGNITIVE.METER_GET_EMBEDDER)
    try:
        if not get_settings().embedding_enabled:
            raise ServiceUnavailableError(COGNITIVE.ERR_EMBEDDINGS_DISABLED)
        if _embedder is None:
            raise ServiceUnavailableError(COGNITIVE.ERR_EMBEDDINGS_NOT_CONFIGURED)
        return _embedder
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def get_docintelligence() -> DocumentIntelligenceClient:
    m = Meter(COGNITIVE.METER_GET_DOCINTELLIGENCE)
    try:
        if not get_settings().docintelligence_enabled:
            raise ServiceUnavailableError(COGNITIVE.ERR_DOCINTELLIGENCE_DISABLED)
        if _docintelligence is None:
            raise ServiceUnavailableError(COGNITIVE.ERR_DOCINTELLIGENCE_NOT_CONFIGURED)
        return _docintelligence
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def get_translator() -> TranslationClient | None:
    """The translation client, or None when it is not configured (callers fall back to the LLM)."""
    m = Meter(COGNITIVE.METER_GET_TRANSLATOR)
    try:
        return _translator
    finally:
        m.done()


LLM = Annotated[BaseLLM, Depends(get_llm)]
Embedder = Annotated[EmbeddingClient, Depends(get_embedder)]
DocIntelligence = Annotated[DocumentIntelligenceClient, Depends(get_docintelligence)]
Translator = Annotated[TranslationClient | None, Depends(get_translator)]

__all__ = [
    "LLM",
    "BaseLLM",
    "DocIntelligence",
    "DocumentAnalysis",
    "Embedder",
    "EmbeddingClient",
    "close_cognitive_clients",
    "configured_clients",
    "get_docintelligence",
    "get_embedder",
    "get_llm",
    "get_translator",
    "Translator",
    "TranslationClient",
    "init_cognitive_clients",
    "TokenUsage",
    "UsageTotals",
    "start_usage_writer",
    "stop_usage_writer",
    "track_usage",
]
