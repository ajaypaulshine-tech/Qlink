"""API keys ("subscriptions") for the LLM and embedding models, and the errors
that mean "this key is spent -- try the next one".

Keys are resolved ONCE per process (vault -> numbered env vars -> plain
comma-separated variable, see `core/lib/secrets`). Each key gets its own
LangChain model instance; on a ROTATABLE_ERROR the next key's model is tried,
so one subscription running out of quota degrades to "slightly slower", not "down".
"""

from functools import lru_cache

import anthropic
import openai

from src.core.artifacts.constants.default import KEYS, TEXT
from src.core.config import get_settings
from src.core.lib.secrets import resolve_numbered_secrets
from src.core.utils.metering import Meter

#: Rate limit, quota/auth, and transport failures (names in KEYS.ROTATABLE_ERROR_NAMES).
ROTATABLE_ERRORS: tuple[type[BaseException], ...] = tuple(
    getattr(module, name) for module in (openai, anthropic) for name in KEYS.ROTATABLE_ERROR_NAMES
)


def _resolve(name: str, count: int, plain: str | None, plain_name: str) -> tuple[tuple[str, ...], str]:
    s = get_settings()
    keys, source = resolve_numbered_secrets(
        name,
        app_code=s.app_code,
        vault_env=s.vault_env,
        vault_count=count,
        plain_fallback=plain,
        plain_fallback_name=plain_name,
    )
    return tuple(keys), source


@lru_cache
def llm_api_keys() -> tuple[tuple[str, ...], str]:
    """(keys, where they came from)."""
    m = Meter(KEYS.METER_LLM_KEYS)
    try:
        s = get_settings()
        return _resolve(s.llm_api_key_secret_name, s.llm_api_key_count, s.llm_api_keys, KEYS.PLAIN_LLM_KEYS)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@lru_cache
def embedding_api_keys() -> tuple[tuple[str, ...], str]:
    """(keys, where they came from). Falls back to the LLM keys when the
    embedding endpoint is the same as the LLM's (one subscription for both)."""
    m = Meter(KEYS.METER_EMBEDDING_KEYS)
    try:
        s = get_settings()
        keys, source = _resolve(
            s.embedding_api_key_secret_name, s.embedding_api_key_count, s.embedding_api_keys, KEYS.PLAIN_EMBEDDING_KEYS
        )
        embedding_url = (s.embedding_base_url or TEXT.EMPTY).rstrip(TEXT.SLASH)
        same_endpoint = embedding_url == (s.llm_base_url or TEXT.EMPTY).rstrip(TEXT.SLASH)
        if not keys and same_endpoint:
            llm_keys, _ = llm_api_keys()
            if llm_keys:
                return llm_keys, KEYS.SOURCE_SHARED_LLM_KEYS
        return keys, source
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def reset_keys() -> None:
    llm_api_keys.cache_clear()
    embedding_api_keys.cache_clear()
