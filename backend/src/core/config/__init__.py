"""Application settings -- the ONE place configuration is read.

Values come from (highest precedence first) the real environment, then the
project-root `.env`. Every field maps to the upper-cased env var of the same
name (`oracle_dsn` <- ORACLE_DSN). Every field's DEFAULT is in `CONFIG`
(`src/core/artifacts/constants/default.py`).

Secrets (see `CONFIG.SECRET_FIELDS`) get one extra step when `VAULT_ENV` is set:
they are looked up by an environment-scoped NAME, first as an OCI Vault
secret, then as an environment variable of that same name:

    <APP_CODE>_<VAULT_ENV>_<FIELD>        e.g. APP_DEV_ORACLE_PASSWORD

so DEV / QA / PROD values can sit side by side in one vault (or one .env)
and a process only ever reads its own environment's. If neither exists the
plain variable (ORACLE_PASSWORD) is used, which is what local dev runs on.
API keys that rotate (LLM, embeddings) are numbered -- see `core/lib/secrets`.
"""

from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from src.core.artifacts.constants.default import CONFIG, TEXT
from src.core.utils.metering import Meter

PROJECT_ROOT = Path(__file__).resolve().parents[CONFIG.PROJECT_ROOT_PARENTS]
ENV_FILE = PROJECT_ROOT / CONFIG.ENV_FILE_NAME

#: Filled when `Settings` is built: for each secret field, the NAME and source it
#: was read from. Printed at startup; never holds a value.
SETTING_SOURCES: dict[str, str] = {}


def _split(value: str) -> list[str]:
    return [item.strip() for item in value.split(TEXT.COMMA) if item.strip()]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE, env_file_encoding=CONFIG.ENV_FILE_ENCODING, extra=CONFIG.EXTRA_FIELDS
    )

    # ── Application ──────────────────────────────────────────────────────────
    app_name: str = CONFIG.APP_NAME
    #: Short code for this application. Prefixes secret names
    #: (<APP_CODE>_<VAULT_ENV>_<NAME>), log file names (<APP_CODE>_APPLICATION.log) and Redis keys.
    app_code: str = CONFIG.APP_CODE
    #: Deployment environment (local, development, qa, prod). Namespaces Redis keys.
    app_env: str = CONFIG.APP_ENV
    #: Environment segment in secret names: DEV, QA or PROD. Unset = no vault /
    #: scoped-name lookups, plain variables only (typical for local dev).
    vault_env: str | None = None
    api_prefix: str = CONFIG.API_PREFIX
    cors_allow_origins: str = CONFIG.CORS_ALLOW_ORIGINS

    # ── Server (used by `python -m src.main`) ────────────────────────────────────
    fastapi_host: str = CONFIG.FASTAPI_HOST
    fastapi_port: int = CONFIG.FASTAPI_PORT
    ssl_enabled: bool = CONFIG.SSL_ENABLED
    ssl_keyfile: str = CONFIG.SSL_KEYFILE
    ssl_certfile: str = CONFIG.SSL_CERTFILE

    # ── Logging ──────────────────────────────────────────────────────────────
    log_dir: str = CONFIG.LOG_DIR
    #: Where uploaded files (logos) are stored; served read-only under /uploads.
    upload_dir: str = CONFIG.UPLOAD_DIR
    #: Folder of the built frontend, relative to the backend folder.
    static_dir: str = CONFIG.STATIC_DIR
    #: TTF with Arabic glyphs for PDFs; empty = look in the usual system locations (src/core/lib/arabic.py).
    arabic_font_path: str = CONFIG.ARABIC_FONT_PATH
    log_level: str = CONFIG.LOG_LEVEL
    log_retention: str = CONFIG.LOG_RETENTION

    # ── Oracle (python-oracledb thin pool; see docker-compose.yml for the wallet mount) ──
    oracle_user: str = CONFIG.ORACLE_USER
    oracle_password: str | None = None
    #: A tnsnames.ora alias (e.g. <db>_tp) from the wallet, or host:port/service_name.
    oracle_dsn: str | None = None
    #: Folder of the unzipped wallet, absolute or relative to the backend folder. Empty = no wallet.
    oracle_wallet_dir: str | None = None
    oracle_wallet_password: str | None = None
    oracle_pool_min: int = CONFIG.ORACLE_POOL_MIN
    oracle_pool_max: int = CONFIG.ORACLE_POOL_MAX

    # ── Authentication (JWT) ─────────────────────────────────────────────────
    #: Signing key for access tokens. Required in every shared environment.
    jwt_secret: str | None = None
    jwt_ttl_minutes: int = CONFIG.JWT_TTL_MINUTES
    #: Failed sign-ins allowed per email + IP in the window, then 429.
    login_max_attempts: int = CONFIG.LOGIN_MAX_ATTEMPTS
    login_window_seconds: int = CONFIG.LOGIN_WINDOW_SECONDS
    #: First Super Admin, created at startup when none exists (see `main.py`).
    bootstrap_admin_email: str | None = None
    bootstrap_admin_password: str | None = None

    # ── Redis (app cache) ────────────────────────────────────────────────────
    redis_url: str = CONFIG.REDIS_URL

    # ── OCI (Vault) ──────────────────────────────────────────────────────────
    oci_config_path: str | None = None
    oci_config_profile: str = CONFIG.OCI_CONFIG_PROFILE
    oci_vault_id: str | None = None
    oci_compartment_id: str | None = None

    # ── LLM (LangChain chat model) ───────────────────────────────────────────
    #: Which LangChain integration builds the model:
    #:   core42        ChatAnthropic    -- Claude on Core42 (LLM_MODEL claude-*: Anthropic body)
    #:                 ChatOpenAI       -- OpenAI models on Core42 (any other LLM_MODEL, e.g. gpt-4.1)
    #:   openai        ChatOpenAI       -- OpenAI or any OpenAI-compatible API
    #:   anthropic     ChatAnthropic    -- Anthropic Messages API
    #:   azure_openai  AzureChatOpenAI  -- Azure OpenAI (LLM_MODEL = deployment name)
    llm_provider: str = CONFIG.LLM_PROVIDER
    llm_base_url: str | None = CONFIG.LLM_BASE_URL
    llm_model: str = CONFIG.LLM_MODEL
    #: Azure OpenAI only.
    llm_api_version: str | None = None
    #: Base name of the numbered key secrets: <APP_CODE>_<VAULT_ENV>_<NAME>_<N>.
    llm_api_key_secret_name: str = CONFIG.LLM_API_KEY_SECRET_NAME
    #: How many numbered vault secrets <APP_CODE>_<VAULT_ENV>_<NAME>_<N> to try.
    llm_api_key_count: int = CONFIG.LLM_API_KEY_COUNT
    #: Local fallback: comma-separated keys, used when no numbered key is found.
    llm_api_keys: str | None = None
    llm_max_tokens: int = CONFIG.LLM_MAX_TOKENS
    llm_temperature: float | None = None
    llm_timeout_seconds: int = CONFIG.LLM_TIMEOUT_SECONDS
    #: Retries on the SAME key before falling back to the next key.
    llm_max_retries: int = CONFIG.LLM_MAX_RETRIES
    #: How `with_structured_output` gets structured data: function_calling (works on
    #: every provider and OpenAI-compatible gateway) | json_schema | json_mode.
    llm_structured_output_method: str = CONFIG.LLM_STRUCTURED_OUTPUT_METHOD

    # ── Embeddings (LangChain embeddings) ────────────────────────────────────
    #: false = this app does not use embeddings: no client is built, no startup or
    #: /health/ready check runs, and the `Embedder` dependency returns 503.
    embedding_enabled: bool = CONFIG.EMBEDDING_ENABLED
    #: openai (OpenAI-compatible, incl. Core42) | azure_openai
    embedding_provider: str = CONFIG.EMBEDDING_PROVIDER
    embedding_api_version: str | None = None
    embedding_base_url: str | None = CONFIG.EMBEDDING_BASE_URL
    embedding_model: str = CONFIG.EMBEDDING_MODEL
    embedding_api_key_secret_name: str = CONFIG.EMBEDDING_API_KEY_SECRET_NAME
    embedding_api_key_count: int = CONFIG.EMBEDDING_API_KEY_COUNT
    embedding_api_keys: str | None = None
    #: Ask the model for shorter vectors (text-embedding-3-* only). Unset = model default.
    embedding_dimensions: int | None = None
    embedding_batch_size: int = CONFIG.EMBEDDING_BATCH_SIZE
    embedding_timeout_seconds: int = CONFIG.EMBEDDING_TIMEOUT_SECONDS
    embedding_max_retries: int = CONFIG.EMBEDDING_MAX_RETRIES
    # Token usage: one log line per LLM / embedding call; also saved to APP_TOKEN_USAGE
    # when TOKEN_USAGE_PERSIST is on and the database is configured.
    token_usage_enabled: bool = CONFIG.TOKEN_USAGE_ENABLED
    token_usage_persist: bool = CONFIG.TOKEN_USAGE_PERSIST

    # ── Document intelligence (Azure AI Document Intelligence REST) ─────────
    #: false = this app does not use document intelligence (same effect as embedding_enabled).
    docintelligence_enabled: bool = CONFIG.DOCINTELLIGENCE_ENABLED
    docintelligence_endpoint: str | None = None
    docintelligence_api_key: str | None = None
    docintelligence_api_version: str = CONFIG.DOCINTELLIGENCE_API_VERSION
    docintelligence_default_model: str = CONFIG.DOCINTELLIGENCE_DEFAULT_MODEL
    docintelligence_poll_interval_seconds: float = CONFIG.DOCINTELLIGENCE_POLL_INTERVAL_SECONDS
    docintelligence_timeout_seconds: int = CONFIG.DOCINTELLIGENCE_TIMEOUT_SECONDS

    # ── Translation (Google Cloud Translation Basic v2) ──────────────────────
    #: Unset = no machine translation; Arabic item names fall back to the LLM.
    google_translate_api_key: str | None = None

    @property
    def cors_origins(self) -> list[str]:
        return _split(self.cors_allow_origins)

    @property
    def database_configured(self) -> bool:
        return bool(self.oracle_user and self.oracle_password and self.oracle_dsn)

    @model_validator(mode=CONFIG.VALIDATOR_MODE)
    @classmethod
    def _resolve_scoped_secrets(cls, data: Any) -> Any:
        """Fill `CONFIG.SECRET_FIELDS` from <APP_CODE>_<VAULT_ENV>_<FIELD> (vault, then env)."""
        m = Meter(CONFIG.METER_RESOLVE_SCOPED_SECRETS)
        try:
            if not isinstance(data, dict):
                return data
            # A value pasted into a console often carries spaces, which are illegal in an HTTP header.
            data = {k: v.strip() if k in CONFIG.SECRET_FIELDS and isinstance(v, str) else v for k, v in data.items()}
            SETTING_SOURCES.update(
                {field: CONFIG.SOURCE_PLAIN_VARIABLE.format(name=field.upper()) for field in CONFIG.SECRET_FIELDS}
            )
            vault_env = str(data.get(CONFIG.INPUT_VAULT_ENV) or TEXT.EMPTY).strip()
            if not vault_env:
                return data

            app_code = str(data.get(CONFIG.INPUT_APP_CODE) or CONFIG.APP_CODE)
            # Imported lazily: the secrets module reads ENV_FILE from this module.
            from src.core.lib.secrets import resolve_secret

            data = dict(data)
            for field in CONFIG.SECRET_FIELDS:
                value, source = resolve_secret(field.upper(), app_code=app_code, vault_env=vault_env)
                if value:
                    data[field] = value
                    SETTING_SOURCES[field] = source
            return data
        except Exception as exc:
            m.error(exc)
            raise
        finally:
            m.done()


@lru_cache
def get_settings() -> Settings:
    m = Meter(CONFIG.METER_GET_SETTINGS)
    try:
        return Settings()
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
