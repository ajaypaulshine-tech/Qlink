"""Every fixed string / number the code needs, in one place.

Code files import from here instead of writing literals, so wording, codes,
names and limits change in ONE file. Grouped in one class per consuming module:

    from src.core.artifacts.constants.default import DB
    raise ServiceUnavailableError(DB.MSG_UNAVAILABLE.format(code=code))

Conventions:
- `MSG_*` / `ERR_*` / `LOG_*`: text for callers, exceptions and log lines; `{placeholders}`
  are filled with `.format(...)`.
- `METER_*`: metering labels (`<label> took 0.012s` in <APP_CODE>_METERING.log).
- Every setting's DEFAULT is in `CONFIG`; the value actually used still comes from
  `.env` / the environment / OCI Vault (`src/core/config`).

This module imports nothing from `src`, so any module can import it without cycles.
"""

from datetime import timedelta
from typing import Final, Literal

# ── Shared ──────────────────────────────────────────────────────────────────


class STATUS:
    """Status words shared by health checks, startup logs and the cognitive clients."""

    OK: Final = "ok"
    ERROR: Final = "error"
    DEGRADED: Final = "degraded"
    CONFIGURED: Final = "configured"
    NOT_CONFIGURED: Final = "not configured"
    DISABLED: Final = "disabled"
    #: `error: TimeoutError` in /health/ready.
    ERROR_WITH_TYPE: Final = "error: {type}"


class USER_CONTEXT:
    """Keys of the optional caller identity dict (`audit.actor`, `Logger`). There is no
    built-in authentication: whatever authenticates a caller fills these in."""

    USER_ID: Final = "user_id"
    EMAIL: Final = "email"


class TEXT:
    """Separators used when building or splitting text."""

    EMPTY: Final = ""
    SPACE: Final = " "
    COMMA: Final = ","
    COMMA_SPACE: Final = ", "
    UNDERSCORE: Final = "_"
    SLASH: Final = "/"
    BACKSLASH: Final = "\\"
    DOT: Final = "."
    DASH: Final = "-"
    QUOTE: Final = "'"
    UTF8: Final = "utf-8"
    ASCII: Final = "ascii"


# ── Core42 (needed by CONFIG defaults) ──────────────────────────────────────


class CORE42:
    """`src/core/lib/cognitive/llm/core42.py` -- models served by Core42.

    Core42 hosts Claude (Anthropic Messages body) and OpenAI models (OpenAI
    chat-completions body) at the same `<base>/chat/completions` URL; the factory
    picks the client from the model name."""

    DEFAULT_BASE_URL: Final = "https://api.core42.ai/v1"
    #: LLM_MODEL values starting with this (case-insensitive) are Claude -> ChatAnthropic;
    #: anything else (gpt-4.1, gpt-4o, o3-mini...) -> ChatOpenAI.
    ANTHROPIC_MODEL_PREFIX: Final = "claude"
    CHAT_PATH: Final = "/chat/completions"
    DEFAULT_MESSAGES_URL: Final = DEFAULT_BASE_URL + CHAT_PATH
    #: The anthropic SDK posts to `.../v1/messages`; the hook replaces paths ending in this.
    MESSAGES_PATH_SUFFIX: Final = "/messages"
    HEADER_API_KEY: Final = "x-api-key"
    HEADER_AUTHORIZATION: Final = "Authorization"
    BEARER: Final = "Bearer {key}"
    ORIGIN: Final = "{scheme}://{netloc}"
    #: Keys of ChatAnthropic's `_client_params`.
    PARAM_BASE_URL: Final = "base_url"
    PARAM_TIMEOUT: Final = "timeout"


# ── Settings ────────────────────────────────────────────────────────────────


class CONFIG:
    """`src/core/config/__init__.py` -- settings file, secret fields and every setting's default."""

    ENV_FILE_NAME: Final = ".env"
    ENV_FILE_ENCODING: Final = TEXT.UTF8
    EXTRA_FIELDS: Final = "ignore"
    #: src/core/config/__init__.py -> project root.
    PROJECT_ROOT_PARENTS: Final = 3
    VALIDATOR_MODE: Final = "before"

    #: Fields resolved through `<APP_CODE>_<VAULT_ENV>_<FIELD>` (vault, then env var).
    #: Add any new secret-valued setting here.
    SECRET_FIELDS: Final[tuple[str, ...]] = (
        "oracle_password",
        "oracle_wallet_password",
        "docintelligence_api_key",
        "google_translate_api_key",
        "jwt_secret",
        "bootstrap_admin_password",
    )
    #: Raw settings input keys read by the secret resolver.
    INPUT_VAULT_ENV: Final = "vault_env"
    INPUT_APP_CODE: Final = "app_code"
    SOURCE_PLAIN_VARIABLE: Final = "{name} (plain variable)"

    METER_RESOLVE_SCOPED_SECRETS: Final = "config.resolve_scoped_secrets"
    METER_GET_SETTINGS: Final = "config.get_settings"

    # ── Defaults: application ───────────────────────────────────────────────
    APP_NAME: Final = "Base Backend"
    APP_CODE: Final = "APP"
    APP_ENV: Final = "local"
    API_PREFIX: Final = "/api/v1"
    CORS_ALLOW_ORIGINS: Final = "*"
    # ── Defaults: server ────────────────────────────────────────────────────
    FASTAPI_HOST: Final = "0.0.0.0"
    FASTAPI_PORT: Final = 8000
    SSL_ENABLED: Final = False
    SSL_KEYFILE: Final = "certs/privkey.pem"
    SSL_CERTFILE: Final = "certs/cert.pem"
    # ── Defaults: logging ───────────────────────────────────────────────────
    LOG_DIR: Final = "logs"
    UPLOAD_DIR: Final = "uploads"
    #: The built frontend; served only when the folder exists (the root Dockerfile puts it there).
    STATIC_DIR: Final = "static"
    ARABIC_FONT_PATH: Final = ""
    LOG_LEVEL: Final = "INFO"
    LOG_RETENTION: Final = "30 days"
    # ── Defaults: Oracle ─────────────────────────────────────────────────────
    ORACLE_USER: Final = "ADMIN"
    ORACLE_POOL_MIN: Final = 1
    ORACLE_POOL_MAX: Final = 5
    # ── Defaults: authentication ────────────────────────────────────────────
    JWT_TTL_MINUTES: Final = 480
    LOGIN_MAX_ATTEMPTS: Final = 10
    LOGIN_WINDOW_SECONDS: Final = 900
    # ── Defaults: Redis / OCI ───────────────────────────────────────────────
    REDIS_URL: Final = "redis://localhost:6379/0"
    OCI_CONFIG_PROFILE: Final = "DEFAULT"
    # ── Defaults: LLM ───────────────────────────────────────────────────────
    LLM_PROVIDER: Final = "core42"
    LLM_BASE_URL: Final = CORE42.DEFAULT_BASE_URL
    LLM_MODEL: Final = "claude-sonnet-4.6"
    LLM_API_KEY_SECRET_NAME: Final = "LLM_API_KEY"
    LLM_API_KEY_COUNT: Final = 1
    LLM_MAX_TOKENS: Final = 8192
    LLM_TIMEOUT_SECONDS: Final = 300
    LLM_MAX_RETRIES: Final = 1
    LLM_STRUCTURED_OUTPUT_METHOD: Final = "function_calling"
    # ── Defaults: embeddings ────────────────────────────────────────────────
    EMBEDDING_ENABLED: Final = True
    EMBEDDING_PROVIDER: Final = "openai"
    EMBEDDING_BASE_URL: Final = CORE42.DEFAULT_BASE_URL
    EMBEDDING_MODEL: Final = "text-embedding-3-large"
    EMBEDDING_API_KEY_SECRET_NAME: Final = "EMBEDDING_API_KEY"
    EMBEDDING_API_KEY_COUNT: Final = 1
    EMBEDDING_BATCH_SIZE: Final = 64
    EMBEDDING_TIMEOUT_SECONDS: Final = 60
    EMBEDDING_MAX_RETRIES: Final = 1
    # ── Defaults: token usage tracking ──────────────────────────────────────
    TOKEN_USAGE_ENABLED: Final = True
    TOKEN_USAGE_PERSIST: Final = True
    # ── Defaults: document intelligence ─────────────────────────────────────
    DOCINTELLIGENCE_ENABLED: Final = True
    DOCINTELLIGENCE_API_VERSION: Final = "2024-11-30"
    DOCINTELLIGENCE_DEFAULT_MODEL: Final = "prebuilt-layout"
    DOCINTELLIGENCE_POLL_INTERVAL_SECONDS: Final = 1.0
    DOCINTELLIGENCE_TIMEOUT_SECONDS: Final = 300


# ── Logging and metering ────────────────────────────────────────────────────


class METERING:
    """`src/core/utils/metering.py` -- the Meter's log lines."""

    #: `logger.bind(type="meter")` routes a record to <APP_CODE>_METERING.log.
    LOG_TYPE_KEY: Final = "type"
    LOG_TYPE: Final = "meter"
    #: Set on an exception once its traceback is logged, so it is logged only once.
    ALREADY_LOGGED_ATTR: Final = "_already_logged"

    MSG_EXPECTED: Final = "{label}: {error}: {exc}"
    MSG_INTERRUPTED: Final = "{label}: interrupted ({error})"
    MSG_FAILED: Final = "{label} failed: {error}: {exc}"
    MSG_HANDLED: Final = "{label} failed (handled): {error}: {exc}"
    LINE: Final = "{label} took {elapsed:.3f}s{suffix}"
    FAILED_SUFFIX: Final = " [FAILED: {error}]"
    NO_SUFFIX: Final = TEXT.EMPTY


class LOG_CONTEXT:
    """`src/core/utils/log_context.py` -- per-request identity on every log line."""

    #: Shown outside a request (startup, shutdown) or before the session resolved.
    UNSET: Final = "-"
    VAR_REQUEST_ID: Final = "request_id"
    VAR_USER_EMAIL: Final = "user_email"


class LOGGING:
    """`src/core/config/logging.py` -- loguru sinks."""

    MAX_LOG_SIZE_BYTES: Final = 100 * 1024 * 1024
    CONSOLE_FORMAT: Final = (
        "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
        "<level>{level: <8}</level> | "
        "<magenta>{extra[request_id]}</magenta> | "
        "<yellow>{extra[user_email]}</yellow> | "
        "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
        "<level>{message}</level>"
    )
    #: Same fields, no colour -- ANSI escapes in a file break grep and log parsers.
    FILE_FORMAT: Final = (
        "{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | {extra[request_id]} | "
        "{extra[user_email]} | {name}:{function}:{line} - {message}"
    )
    #: Keys of a loguru record.
    RECORD_EXTRA: Final = "extra"
    RECORD_TIME: Final = "time"

    APPLICATION_LOG: Final = "{prefix}_APPLICATION.log"
    METERING_LOG: Final = "{prefix}_METERING.log"
    USAGE_LOG: Final = "{prefix}_USAGE.log"
    METERING_LEVEL: Final = "INFO"
    COMPRESSION: Final = "zip"
    #: Stdlib loggers routed into loguru.
    UVICORN_LOGGERS: Final[tuple[str, ...]] = ("uvicorn", "uvicorn.error", "uvicorn.access")
    #: Disabled: RequestContextMiddleware logs one access line per request (with its id).
    UVICORN_ACCESS_LOGGER: Final = "uvicorn.access"
    #: Third-party chatter raised to WARNING.
    QUIET_LOGGERS: Final[tuple[str, ...]] = ("httpx", "httpcore", "oci")

    METER_SETUP: Final = "logging.setup_logging"


class LOGGER:
    """`src/core/utils/logger.py`."""

    MSG_UNHANDLED: Final = "Unhandled error: {exc}"


# ── Errors ──────────────────────────────────────────────────────────────────


class ERRORS:
    """`src/core/exceptions.py` -- error codes and the JSON error body."""

    CODE_BAD_REQUEST: Final = "BAD_REQUEST"
    CODE_NOT_FOUND: Final = "NOT_FOUND"
    CODE_FORBIDDEN: Final = "FORBIDDEN"
    CODE_UNAUTHORIZED: Final = "UNAUTHORIZED"
    CODE_TOO_MANY_REQUESTS: Final = "TOO_MANY_REQUESTS"
    CODE_READ_ONLY_ACCOUNT: Final = "READ_ONLY_ACCOUNT"
    CODE_FEATURE_DISABLED: Final = "FEATURE_DISABLED"
    CODE_DUPLICATE: Final = "DUPLICATE"
    FIELD_FIELDS: Final = "fields"
    FIELD_BODY: Final = "body"
    FIELD_PATH_SEPARATOR: Final = "."
    ERR_LOC: Final = "loc"
    ERR_MSG: Final = "msg"
    ERR_LOC_SKIP: Final = ("body", "query", "path")
    MSG_VALIDATION: Final = "{field}: {message}"
    METER_VALIDATION_HANDLER: Final = "exceptions.validation_error_handler"
    CODE_CONFLICT: Final = "CONFLICT"
    CODE_SERVICE_UNAVAILABLE: Final = "SERVICE_UNAVAILABLE"
    CODE_UPSTREAM_ERROR: Final = "UPSTREAM_ERROR"
    CODE_INTERNAL_ERROR: Final = "INTERNAL_ERROR"
    MSG_INTERNAL_ERROR: Final = "Internal server error"
    LOG_UNHANDLED: Final = "Unhandled error on {method} {path}: {exc}"

    METER_APP_ERROR_HANDLER: Final = "exceptions.app_error_handler"
    METER_UNHANDLED_ERROR_HANDLER: Final = "exceptions.unhandled_error_handler"


# ── Utilities ───────────────────────────────────────────────────────────────


class IDS:
    """`src/core/utils/ids.py` -- prefixed identifiers."""

    FORMAT: Final = "{prefix}-{hex}"
    CORRELATION_PREFIX: Final = "cor"
    LOG_PREFIX: Final = "log"
    COMPANY_PREFIX: Final = "cmp"
    SUB_COMPANY_PREFIX: Final = "sub"
    USER_PREFIX: Final = "usr"
    DEVICE_PREFIX: Final = "dev"
    ALLOCATION_PREFIX: Final = "alc"
    DEPARTMENT_PREFIX: Final = "dep"
    SHIFT_PREFIX: Final = "sft"
    HOLIDAY_PREFIX: Final = "hol"
    EMPLOYEE_PREFIX: Final = "emp"
    PUNCH_PREFIX: Final = "pch"
    MANUAL_PREFIX: Final = "man"
    LEAVE_DAY_PREFIX: Final = "lvd"
    SETTINGS_PREFIX: Final = "set"
    REQUEST_PREFIX: Final = "req"
    ACC_SETTINGS_PREFIX: Final = "ast"
    ACC_SERIES_PREFIX: Final = "ase"
    ACC_ACCOUNT_PREFIX: Final = "acc"
    ACC_CUSTOMER_PREFIX: Final = "cus"
    ACC_VENDOR_PREFIX: Final = "ven"
    ACC_ITEM_PREFIX: Final = "itm"
    ACC_JOB_PREFIX: Final = "job"
    ACC_VEHICLE_PREFIX: Final = "veh"
    ACC_PAY_PROFILE_PREFIX: Final = "pps"
    ACC_PAYROLL_SETTINGS_PREFIX: Final = "pst"
    ACC_PAYROLL_RUN_PREFIX: Final = "pay"
    ACC_PAYROLL_LINE_PREFIX: Final = "pyl"
    ACC_REMINDER_PREFIX: Final = "rem"
    ACC_CURRENCY_PREFIX: Final = "cur"
    ACC_EXCHANGE_RATE_PREFIX: Final = "fxr"
    ACC_FX_REVALUATION_PREFIX: Final = "rev"
    ACC_FX_REVALUATION_LINE_PREFIX: Final = "rvl"
    ACC_ATTACHMENT_PREFIX: Final = "att"
    ACC_ENTRY_PREFIX: Final = "jen"
    ACC_ENTRY_LINE_PREFIX: Final = "jln"
    ACC_MOVEMENT_PREFIX: Final = "mov"
    ACC_QUOTATION_PREFIX: Final = "quo"
    ACC_INVOICE_PREFIX: Final = "inv"
    ACC_DELIVERY_PREFIX: Final = "dln"
    ACC_CREDIT_NOTE_PREFIX: Final = "crn"
    ACC_RECEIPT_PREFIX: Final = "rct"
    ACC_ALLOCATION_PREFIX: Final = "alo"
    ACC_BILL_PREFIX: Final = "bil"
    ACC_PURCHASE_ORDER_PREFIX: Final = "pur"
    ACC_PURCHASE_RETURN_PREFIX: Final = "prt"
    ACC_PAYMENT_PREFIX: Final = "pay"
    ACC_VOUCHER_PREFIX: Final = "vch"
    ACC_ADJUSTMENT_PREFIX: Final = "adj"
    ACC_MATERIAL_ISSUE_PREFIX: Final = "mis"
    ACC_RENUMBER_PREFIX: Final = "ren"
    ACC_RENUMBER_RUN_PREFIX: Final = "rnr"
    ACC_LINE_PREFIX: Final = "lin"


class AUDIT:
    """`src/core/utils/audit.py` -- EBS-style audit columns."""

    SYSTEM_ACTOR: Final = "SYSTEM"
    #: Append to every read's WHERE clause to exclude soft-deleted rows.
    ACTIVE_FILTER: Final = "EFFECTIVE_END_DATE IS NULL"
    #: Append to every UPDATE's SET clause; bind `:actor`.
    UPDATE_AUDIT_SET: Final = "LAST_UPDATED_BY = :actor, LAST_UPDATE_DATE = SYSTIMESTAMP"
    #: Full SET clause for a soft delete; bind `:actor`.
    SOFT_DELETE_SET: Final = "EFFECTIVE_END_DATE = SYSTIMESTAMP, " + UPDATE_AUDIT_SET


# ── HTTP API ────────────────────────────────────────────────────────────────


class API:
    """`src/app/api/**/routes.py` -- prefixes, paths, tags, response keys."""

    HEALTH_PREFIX: Final = "/health"
    HEALTH_TAG: Final = "health"
    LIVENESS_PATH: Final = TEXT.EMPTY
    READY_PATH: Final = "/ready"
    CHECK_DATABASE: Final = "database"
    CHECK_REDIS: Final = "redis"
    METER_HEALTH_DATABASE: Final = "api.health.database"
    METER_HEALTH_READY: Final = "api.health.ready"


class REQUEST_CONTEXT:
    """`src/core/middleware/request_context.py` -- request id + access log."""

    REQUEST_ID_HEADER: Final = b"x-request-id"
    MAX_INBOUND_ID_LEN: Final = 64
    ALLOWED_ID_CHARS: Final = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_."
    ID_DECODE_ERRORS: Final = "strict"
    #: Paths too noisy to log on every hit (load balancer probes).
    QUIET_PATHS: Final = frozenset({API.HEALTH_PREFIX, API.HEALTH_PREFIX + API.READY_PATH})
    #: Status logged when the app raised before sending a response.
    DEFAULT_STATUS: Final = 500

    # ASGI scope / message keys and values.
    SCOPE_TYPE: Final = "type"
    SCOPE_TYPE_HTTP: Final = "http"
    SCOPE_PATH: Final = "path"
    SCOPE_METHOD: Final = "method"
    SCOPE_HEADERS: Final = "headers"
    MESSAGE_TYPE: Final = "type"
    MESSAGE_RESPONSE_START: Final = "http.response.start"
    MESSAGE_STATUS: Final = "status"
    MESSAGE_HEADERS: Final = "headers"

    METER_LABEL: Final = "http {method} {path}"
    ACCESS_LOG: Final = "{method} {path} -> {status} ({elapsed:.3f}s)"


# ── Infrastructure clients ──────────────────────────────────────────────────


class REDIS:
    """`src/core/lib/redis.py` -- app cache."""

    KEY_SEPARATOR: Final = ":"
    SCAN_COUNT: Final = 500

    METER_GET_REDIS: Final = "redis.get_redis"
    METER_PING: Final = "redis.ping"
    METER_CACHE_GET: Final = "redis.cache_get"
    METER_CACHE_SET: Final = "redis.cache_set"
    METER_CACHE_DELETE: Final = "redis.cache_delete"
    METER_CACHE_DELETE_PATTERN: Final = "redis.cache_delete_pattern"
    METER_CLOSE: Final = "redis.close_redis"
    METER_HIT: Final = "redis.hit"
    METER_HITS: Final = "redis.hits"


class SECRETS:
    """`src/core/lib/secrets.py` -- environment-scoped secret names and their sources."""

    SCOPED_NAME: Final = "{app_code}_{vault_env}_{name}"
    NUMBERED_PREFIX: Final = "{base}_"
    NUMBERED_NAME: Final = "{prefix}{number}"

    SOURCE_NONE: Final = "none"
    SOURCE_VAULT: Final = "{name} (OCI Vault)"
    SOURCE_ENVIRONMENT: Final = "{name} (environment)"
    SOURCE_VAULT_NUMBERED: Final = "OCI Vault ({base}_<1..{count}>)"
    SOURCE_ENVIRONMENT_NUMBERED: Final = "environment ({names})"
    PLAIN_VARIABLE: Final = "plain variable"

    LOG_NUMBERING_GAP: Final = "Secrets: no value for {names} -- numbering has a gap"

    METER_ENVIRONMENT_VARIABLES: Final = "secrets.environment_variables"
    METER_RESOLVE_SECRET: Final = "secrets.resolve_secret[{name}]"
    METER_RESOLVE_NUMBERED: Final = "secrets.resolve_numbered_secrets[{name}]"


class VAULT:
    """`src/core/lib/oci_vault.py` -- OCI Vault."""

    # Plain OCI_* variables (read before Settings exists).
    ENV_CONFIG_PATH: Final = "OCI_CONFIG_PATH"
    ENV_CONFIG_PROFILE: Final = "OCI_CONFIG_PROFILE"
    ENV_COMPARTMENT_ID: Final = "OCI_COMPARTMENT_ID"
    ENV_VAULT_ID: Final = "OCI_VAULT_ID"
    DEFAULT_PROFILE: Final = CONFIG.OCI_CONFIG_PROFILE
    # Keys of the OCI config file.
    CONFIG_COMPARTMENT_ID: Final = "compartment_id"
    CONFIG_REGION: Final = "region"

    #: `ocid1.vault.oc1.<region>.<id>`: the region is part 3 and contains a dash.
    OCID_SEPARATOR: Final = "."
    OCID_REGION_INDEX: Final = 3
    OCID_MIN_PARTS: Final = 5
    REGION_MARKER: Final = "-"

    ACTIVE_STATE: Final = "ACTIVE"
    SECRET_ENCODING: Final = TEXT.UTF8
    NUMBERED_NAME: Final = "{prefix}_{number}"

    #: `vault_status()` states, for the startup log.
    STATE_USED: Final = "used"
    STATE_UNAVAILABLE: Final = "unavailable"
    STATE_NOT_USED: Final = "not used"

    LOG_DISABLED: Final = "OCI Vault: OCI_CONFIG_PATH not set -- vault disabled, using environment variables"
    ERR_NO_COMPARTMENT: Final = "no compartment id (set OCI_COMPARTMENT_ID or compartment_id in OCI config)"
    LOG_REGION_OVERRIDE: Final = "OCI Vault: using the vault's region {vault_region} (config: {config_region})"
    LOG_INITIALIZED: Final = "OCI Vault: initialized"
    LOG_SECRETS_LISTED: Final = "OCI Vault: {count} active secret(s) listed"
    LOG_READ_FAILED: Final = "OCI Vault: failed to read secret '{name}'"
    LOG_NOT_FOUND: Final = "OCI Vault: secret '{name}' not found; skipping"

    METER_INITIALIZE: Final = "vault.initialize"
    METER_GET_SECRET: Final = "vault.get_secret_by_name"
    METER_GET_NUMBERED: Final = "vault.get_numbered_secrets"
    METER_GET_SERVICE: Final = "vault.get_vault_service"


class DB:
    """`src/core/lib/db.py` -- Oracle access (python-oracledb, thin mode)."""

    # ── ORA code -> API error ──────────────────────────────────────────────
    #: Codes answered with 409 Conflict, and the message shown to the caller.
    CONFLICTS: Final[dict[str, str]] = {
        "ORA-00001": "A record with the same unique key already exists",
        "ORA-02291": "A referenced record does not exist",
        "ORA-02292": "The record is still referenced by other records",
    }
    #: Codes answered with 400 Bad Request (the data cannot be stored).
    BAD_DATA: Final[dict[str, str]] = {
        "ORA-01400": "A required value is missing",
        "ORA-01407": "A required value is missing",
        "ORA-02290": "A value breaks a check constraint",
        "ORA-12899": "A value is too long for its column",
        "ORA-01438": "A number is larger than its column allows",
        "ORA-01722": "A value is not in the expected format",
        "ORA-01830": "A date value is not in the expected format",
        "ORA-01843": "A date value is not valid",
        "ORA-01861": "A date value is not in the expected format",
        "ORA-01476": "A division by zero",
    }
    #: Codes meaning the database cannot be used right now (503): unreachable, shutting down,
    #: out of sessions, deadlock or serialisation failure.
    UNAVAILABLE: Final[frozenset[str]] = frozenset(
        {
            "DPY-4005",
            "DPY-4011",
            "DPY-4024",
            "DPY-6000",
            "DPY-6005",
            "ORA-00018",
            "ORA-00060",
            "ORA-01012",
            "ORA-01033",
            "ORA-01034",
            "ORA-01089",
            "ORA-03113",
            "ORA-03114",
            "ORA-03135",
            "ORA-08177",
            "ORA-12506",
            "ORA-12514",
            "ORA-12541",
            "ORA-16000",
        }
    )
    DUPLICATE_KEY_CODE: Final = "ORA-00001"

    #: Code used when an error carries none.
    UNKNOWN_CODE: Final = "UNKNOWN"
    #: Attribute of python-oracledb's error object holding the code.
    ERROR_CODE_ATTR: Final = "full_code"
    #: CLOB columns holding JSON, parsed on the way out.
    JSON_COLUMNS: Final = ("ageing_buckets", "config", "punches", "weekly_off", "working_days")
    EMPTY: Final = TEXT.EMPTY

    # ── Messages ({code} / {message} / {sql} are filled in) ──────────────────
    MSG_WITH_CODE: Final = "{message} ({code})"
    MSG_UNAVAILABLE: Final = "Database temporarily unavailable ({code})"
    MSG_NOT_CONFIGURED: Final = "Database is not configured (ORACLE_USER / ORACLE_PASSWORD / ORACLE_DSN)"
    MSG_MISSING_BIND: Final = "SQL uses :{name} but no value was given for it"
    LOG_SQL_FAILED: Final = "SQL failed ({code}): {sql}"

    # ── Binds ───────────────────────────────────────────────────────────────
    #: `:name`, but not `:30` inside a literal.
    NAMED_BIND_PATTERN: Final = r"(?<![:\w]):([A-Za-z_]\w*)"
    BIND_PREFIX: Final = "b_"
    BIND_MARKER: Final = ":{name}"
    GENERATED_ID_BIND: Final = "generated_id"
    #: Run on every new connection: timestamps are written and read in UTC.
    SESSION_SQL: Final = "ALTER SESSION SET TIME_ZONE = '+00:00'"

    # ── Logged SQL preview (text only, never bind values) ───────────────────
    SQL_WHITESPACE_PATTERN: Final = r"\s+"
    SQL_WHITESPACE_REPLACEMENT: Final = TEXT.SPACE
    SQL_PREVIEW_MAX_CHARS: Final = 300

    # ── Timeouts (R10: no retry -- an unreachable DB fails at once with 503) ─
    CONNECT_TIMEOUT_SECONDS: Final = 5
    ACQUIRE_TIMEOUT_SECONDS: Final = 10

    # ── Metering labels ─────────────────────────────────────────────────────
    METER_CREATE_POOL: Final = "db.create_pool"
    METER_CLOSE_POOL: Final = "db.close_pool"
    METER_INIT_SESSION: Final = "db.init_session"
    METER_TRANSACTION: Final = "db.transaction"
    METER_CONNECTION: Final = "db.connection"
    #: One line per statement: `db.fetch_all[orders.list]`, or `db.fetch_all` without a name.
    METER_STATEMENT: Final = "db.{operation}"
    METER_STATEMENT_NAMED: Final = "db.{operation}[{name}]"

    # ── Statement operations (the `{operation}` in the metering label) ─────
    OP_FETCH_ALL: Final = "fetch_all"
    OP_FETCH_ONE: Final = "fetch_one"
    OP_FETCH_VALUE: Final = "fetch_value"
    OP_FETCH_ALL_AS: Final = "fetch_all_as"
    OP_FETCH_ONE_AS: Final = "fetch_one_as"
    OP_EXECUTE: Final = "execute"
    OP_INSERT_UNLESS_DUPLICATE: Final = "insert_unless_duplicate"
    OP_INSERT_RETURNING_ID: Final = "insert_returning_id"
    OP_EXECUTE_MANY: Final = "execute_many[{count}]"

    # ── Statements ──────────────────────────────────────────────────────────
    HEALTH_SQL: Final = "SELECT 1 FROM DUAL"
    HEALTH_NAME: Final = "check_connection"
    #: Shown as the database client in the startup checks.
    CLIENT_NAME: Final = "Oracle"


class DDL:
    """`src/db/oracle/apply_ddl.py` -- runs the numbered DDL scripts."""

    FOLDER: Final = "ddl"
    SCRIPT_GLOB: Final = "[0-9]*.sql"
    DROP_SCRIPT: Final = "dev/drop_all.sql"
    DROP_FLAG: Final = "--drop"
    ENCODING: Final = "utf-8"
    NEWLINE: Final = "\n"
    COMMENT_PREFIX: Final = "--"
    STATEMENT_END_PATTERN: Final = r";[ \t]*$"
    #: Position of the object name in `DROP TABLE <name> ...`.
    NAME_WORD: Final = 2
    LEDGER_TABLE: Final = "APP_SCHEMA_SCRIPT"
    COL_SCRIPT: Final = "script_name"
    SQL_OBJECT_EXISTS: Final = "SELECT COUNT(*) FROM USER_OBJECTS WHERE OBJECT_NAME = :name"
    SQL_APPLIED: Final = "SELECT SCRIPT_NAME FROM APP_SCHEMA_SCRIPT"
    SQL_RECORD: Final = "INSERT INTO APP_SCHEMA_SCRIPT (SCRIPT_NAME) VALUES (:script)"
    LOG_APPLYING: Final = "Applying {script}"
    LOG_APPLIED: Final = "DDL scripts applied: {count}"
    METER_MAIN: Final = "ddl.main"
    METER_APPLY: Final = "ddl.apply"
    METER_DROP: Final = "ddl.drop"


class SPA:
    """`src/core/lib/spa.py` -- the built React app."""

    MOUNT_PATH: Final = "/"
    NAME: Final = "web"
    INDEX: Final = "index.html"
    ASSETS: Final = "assets/"
    SLASH: Final = "/"
    SCOPE_PATH: Final = "path"
    NOT_FOUND: Final = 404
    HEADER_CACHE_CONTROL: Final = "Cache-Control"
    # Hashed file names change on every build, so assets never go stale; the page must always be re-checked.
    CACHE_ASSETS: Final = "public, max-age=31536000, immutable"
    CACHE_PAGE: Final = "no-cache"
    METER_SERVE: Final = "spa.serve"


class TOKEN_USAGE:
    """`src/db/repository/token_usage_repository.py` -- table APP_TOKEN_USAGE (DDL 01)."""

    SQL_INSERT: Final = (
        "INSERT INTO APP_TOKEN_USAGE ("
        "REQUEST_ID, USER_EMAIL, SERVICE, OPERATION, PROVIDER, MODEL, KEY_SLOT, ITEM_COUNT, "
        "INPUT_TOKENS, OUTPUT_TOKENS, TOTAL_TOKENS, CACHE_READ_TOKENS, CACHE_CREATION_TOKENS, "
        "REASONING_TOKENS, CREATED_BY, LAST_UPDATED_BY"
        ") VALUES ("
        ":request_id, :user_email, :service, :operation, :provider, :model, :key_slot, :item_count, "
        ":input_tokens, :output_tokens, :total_tokens, :cache_read_tokens, :cache_creation_tokens, "
        ":reasoning_tokens, :actor, :actor)"
    )
    METER_INSERT_MANY: Final = "token_usage.insert_many"


# ── Cognitive services ──────────────────────────────────────────────────────


class KEYS:
    """`src/core/lib/cognitive/_keys.py` -- rotating API keys."""

    #: Rate limit, quota/auth and transport failures (in both the openai and anthropic
    #: SDKs). A 400 is NOT here -- another key would fail the same way.
    ROTATABLE_ERROR_NAMES: Final[tuple[str, ...]] = (
        "RateLimitError",
        "AuthenticationError",
        "PermissionDeniedError",
        "APIConnectionError",
        "InternalServerError",
    )
    PLAIN_LLM_KEYS: Final = "LLM_API_KEYS"
    PLAIN_EMBEDDING_KEYS: Final = "EMBEDDING_API_KEYS"
    SOURCE_SHARED_LLM_KEYS: Final = "the LLM keys (same base URL)"

    METER_LLM_KEYS: Final = "keys.llm_api_keys"
    METER_EMBEDDING_KEYS: Final = "keys.embedding_api_keys"


class LLM:
    """`src/core/lib/cognitive/llm/factory.py` and `base.py` -- chat models."""

    PROVIDER_CORE42: Final = "core42"
    PROVIDER_OPENAI: Final = "openai"
    PROVIDER_ANTHROPIC: Final = "anthropic"
    PROVIDER_AZURE_OPENAI: Final = "azure_openai"
    PROVIDERS: Final[tuple[str, ...]] = (PROVIDER_CORE42, PROVIDER_OPENAI, PROVIDER_ANTHROPIC, PROVIDER_AZURE_OPENAI)
    ERR_UNKNOWN_PROVIDER: Final = "Unknown LLM_PROVIDER {provider!r}; expected one of {providers}"
    #: Model constructor kwargs moved around by the factory.
    KWARG_MAX_TOKENS: Final = "max_tokens"
    KWARG_EXTRA_BODY: Final = "extra_body"
    #: `with_structured_output(method=...)`.
    KWARG_METHOD: Final = "method"

    #: Options that are BaseLLM attributes (class-level defaults), not extra model kwargs.
    ATTRIBUTES: Final[tuple[str, ...]] = ("provider", "model", "max_tokens", "temperature", "system_prompt")
    ERR_NOT_CONFIGURED: Final = "LLM is not configured (set LLM_API_KEYS or <APP_CODE>_<VAULT_ENV>_LLM_API_KEY_<N>)"
    LOG_KEY_FAILOVER: Final = "LLM: key #{failed} failed; starting with key #{next}"
    REPR: Final = "{cls}(provider={provider!r}, model={model!r})"
    #: Attribute of the LangChain run object passed to `on_error`.
    RUN_ERROR_ATTR: Final = "error"
    PREPARE_RUNNABLE_NAME: Final = "prepare_messages"
    HUMAN_ROLE: Final = "human"

    # Tool loop.
    TOOL_CALL_NAME: Final = "name"
    TOOL_CALL_ID: Final = "id"
    TOOL_ERROR_STATUS: Final = "error"
    TOOL_ERROR_CONTENT: Final = "Error: {exc}"
    ERR_UNKNOWN_TOOL: Final = "Unknown or non-executable tool {name!r}"
    ERR_TOOL_LOOP_LIMIT: Final = "No final answer after {count} model calls"
    MAX_TOOL_ITERATIONS: Final = 8

    # Connection check.
    CHECK_PROMPT: Final = "ping"
    CHECK_MAX_TOKENS: Final = 5

    # Metering: `llm.<Class>.<call>` and `tool.<name>`.
    LABEL: Final = "llm.{cls}"
    METER_BUILD_CHAT_MODEL: Final = "llm.build_chat_model[{provider}]"
    METER_BUILD_CHAT_OPENAI: Final = "llm.build_chat_model.chat_openai"
    METER_BUILD_MODELS: Final = "{label}.build_models"
    METER_KEY_FAILOVER: Final = "{label}.key_failover"
    METER_INVOKE: Final = "{label}.invoke"
    METER_AINVOKE: Final = "{label}.ainvoke"
    METER_STREAM: Final = "{label}.stream"
    METER_ASTREAM: Final = "{label}.astream"
    METER_BATCH: Final = "{label}.batch[{count}]"
    METER_ABATCH: Final = "{label}.abatch[{count}]"
    METER_ARUN_TOOLS: Final = "{label}.arun_tools"
    METER_RUN_TOOLS: Final = "{label}.run_tools"
    METER_CHECK_CONNECTION: Final = "{label}.check_connection"
    METER_TOOL: Final = "tool.{name}"


class EMBEDDINGS:
    """`src/core/lib/cognitive/embeddings.py`."""

    PROVIDER_OPENAI: Final = "openai"
    PROVIDER_AZURE_OPENAI: Final = "azure_openai"
    ERR_UNKNOWN_PROVIDER: Final = "Unknown EMBEDDING_PROVIDER {provider!r}; expected openai | azure_openai"
    ERR_NO_MODELS: Final = "EmbeddingClient needs at least one model"
    ERR_ALL_KEYS_FAILED: Final = "Embeddings: every configured API key failed"
    LOG_ROTATE: Final = "Embeddings: {error}; switching to key #{index}/{count}"
    #: Most providers reject empty strings; blank texts are sent as this.
    BLANK_TEXT: Final = TEXT.SPACE
    NO_MODEL_NAME: Final = TEXT.EMPTY
    CHECK_TEXT: Final = "ping"
    #: OpenAIEmbeddings fields holding the SDK `embeddings` resources (wrapped to record usage).
    CLIENT_ATTR: Final = "client"
    ASYNC_CLIENT_ATTR: Final = "async_client"

    METER_BUILD: Final = "embeddings.build_embeddings"
    METER_FROM_SETTINGS: Final = "embeddings.from_settings"
    METER_EMBED_DOCUMENTS: Final = "embeddings.embed_documents[{count}]"
    METER_EMBED_QUERY: Final = "embeddings.embed_query"
    METER_AEMBED_DOCUMENTS: Final = "embeddings.aembed_documents[{count}]"
    METER_AEMBED_QUERY: Final = "embeddings.aembed_query"
    METER_CHECK_CONNECTION: Final = "embeddings.check_connection"


class USAGE:
    """`src/core/lib/cognitive/usage.py` -- token usage of every LLM and embedding call."""

    SERVICE_LLM: Final = "LLM"
    SERVICE_EMBEDDINGS: Final = "EMBEDDINGS"
    #: Operation recorded for embedding calls made outside `track_usage(operation=...)`.
    OPERATION_EMBEDDINGS: Final = "embeddings"

    # LangChain `AIMessage.usage_metadata` keys.
    USAGE_METADATA_ATTR: Final = "usage_metadata"
    RESPONSE_METADATA_ATTR: Final = "response_metadata"
    MESSAGE_ATTR: Final = "message"
    INPUT_TOKENS: Final = "input_tokens"
    OUTPUT_TOKENS: Final = "output_tokens"
    TOTAL_TOKENS: Final = "total_tokens"
    INPUT_DETAILS: Final = "input_token_details"
    OUTPUT_DETAILS: Final = "output_token_details"
    CACHE_READ: Final = "cache_read"
    CACHE_CREATION: Final = "cache_creation"
    REASONING: Final = "reasoning"
    #: `response_metadata` keys naming the model the provider actually served.
    MODEL_NAME_KEYS: Final[tuple[str, ...]] = ("model_name", "model")

    # OpenAI SDK embeddings response.
    EMBED_USAGE_ATTR: Final = "usage"
    EMBED_PROMPT_TOKENS_ATTR: Final = "prompt_tokens"
    EMBED_TOTAL_TOKENS_ATTR: Final = "total_tokens"
    EMBED_INPUT_KWARG: Final = "input"

    # Context variables.
    VAR_TRACKERS: Final = "usage_trackers"
    VAR_OPERATION: Final = "usage_operation"

    #: `logger.bind(type="usage")` routes a record to <APP_CODE>_USAGE.log.
    LOG_TYPE: Final = "usage"
    LOG_LINE: Final = (
        "{service} {provider}/{model} key#{key_slot} items={item_count} in={input_tokens} "
        "out={output_tokens} total={total_tokens} cache_read={cache_read_tokens} "
        "cache_write={cache_creation_tokens} reasoning={reasoning_tokens} [{operation}]"
    )
    LOG_NOT_REPORTED: Final = "Token usage: {operation} -- the provider returned no usage"
    LOG_PERSIST_ON: Final = "[startup] Token usage: logged and saved to the database"
    LOG_PERSIST_OFF: Final = "[startup] Token usage: logged only (database saving off or Oracle not configured)"
    LOG_DISABLED: Final = "[startup] Token usage: DISABLED (TOKEN_USAGE_ENABLED=false)"
    LOG_QUEUE_FULL: Final = "Token usage: write queue full; one usage record dropped"

    # Background database writer.
    QUEUE_MAX: Final = 10_000
    FLUSH_BATCH_SIZE: Final = 200
    FLUSH_SECONDS: Final = 5.0
    STOP_TIMEOUT_SECONDS: Final = 10.0

    METER_RECORD: Final = "usage.record"
    METER_LLM_END: Final = "usage.on_llm_end"
    METER_EMBED_RESPONSE: Final = "usage.embedding_response"
    METER_WRITER_START: Final = "usage.writer_start"
    METER_WRITER_RUN: Final = "usage.writer_run"
    METER_WRITER_STOP: Final = "usage.writer_stop"
    METER_FLUSH: Final = "usage.flush[{count}]"


#: `analyze(output_format=...)` values (a type: Literal needs the words themselves).
DocIntelligenceOutputFormat = Literal["markdown", "text"]
#: Accounts API value sets (a type: Literal needs the words themselves).
AccountTypeName = Literal["ASSET", "LIABILITY", "EQUITY", "INCOME", "EXPENSE"]
ActiveStateName = Literal["ACTIVE", "INACTIVE"]
ItemKindName = Literal["STOCK", "SERVICE"]
#: The documents files can be attached to, as they appear in the attachment URLs.
AttachKindName = Literal["invoices", "bills", "vouchers"]
#: ACC_REPORTS.LAYOUT_VERTICAL / LAYOUT_HORIZONTAL.
PnlLayoutName = Literal["vertical", "horizontal"]
JobStateName = Literal["OPEN", "CLOSED"]
VehicleStateName = Literal["ACTIVE", "INACTIVE"]
PayMethodName = Literal["BANK", "CASH"]
ReminderChannelName = Literal["WHATSAPP", "PRINT", "OTHER"]


class DOCINTELLIGENCE:
    """`src/core/lib/cognitive/document_intelligence.py` -- Azure AI Document Intelligence REST."""

    HEADER_SUBSCRIPTION_KEY: Final = "Ocp-Apim-Subscription-Key"
    HEADER_OPERATION_LOCATION: Final = "Operation-Location"
    HEADER_RETRY_AFTER: Final = "Retry-After"
    HTTP_TIMEOUT_SECONDS: Final = 60
    HTTP_ACCEPTED: Final = 202
    HTTP_ERROR_MIN: Final = 400
    ERROR_TEXT_LIMIT: Final = 1000
    CHECK_ERROR_TEXT_LIMIT: Final = 500

    ANALYZE_URL: Final = "{endpoint}/documentintelligence/documentModels/{model}:analyze"
    MODELS_URL: Final = "{endpoint}/documentintelligence/documentModels"
    # Query parameters.
    PARAM_API_VERSION: Final = "api-version"
    PARAM_OUTPUT_FORMAT: Final = "outputContentFormat"
    PARAM_PAGES: Final = "pages"
    PARAM_FEATURES: Final = "features"
    PARAM_LOCALE: Final = "locale"
    PARAM_TOP: Final = "top"
    CHECK_TOP: Final = "1"
    FEATURE_SEPARATOR: Final = TEXT.COMMA
    # Request body.
    BODY_BASE64: Final = "base64Source"
    BODY_URL: Final = "urlSource"
    BODY_ENCODING: Final = TEXT.ASCII
    # Poll response.
    POLL_STATUS: Final = "status"
    POLL_SUCCEEDED: Final = "succeeded"
    POLL_FAILED: Final = "failed"
    POLL_RESULT: Final = "analyzeResult"
    POLL_ERROR: Final = "error"
    # analyzeResult keys.
    RESULT_CONTENT: Final = "content"
    RESULT_CONTENT_FORMAT: Final = "contentFormat"
    RESULT_PAGES: Final = "pages"
    RESULT_TABLES: Final = "tables"
    RESULT_KEY_VALUE_PAIRS: Final = "keyValuePairs"
    RESULT_DOCUMENTS: Final = "documents"
    TABLE_ROW_COUNT: Final = "rowCount"
    TABLE_COLUMN_COUNT: Final = "columnCount"
    TABLE_CELLS: Final = "cells"
    CELL_ROW: Final = "rowIndex"
    CELL_COLUMN: Final = "columnIndex"
    CELL_KIND: Final = "kind"
    CELL_KIND_DEFAULT: Final = "content"
    CELL_CONTENT: Final = "content"
    PAIR_KEY: Final = "key"
    PAIR_VALUE: Final = "value"
    PAIR_CONTENT: Final = "content"
    PAIR_CONFIDENCE: Final = "confidence"

    FORMAT_MARKDOWN: Final = "markdown"
    FORMAT_TEXT: Final = "text"
    EMPTY_CONTENT: Final = TEXT.EMPTY

    ERR_DATA_OR_URL: Final = "Pass exactly one of `data` or `url`"
    ERR_ANALYZE_HTTP: Final = "analyze request failed: HTTP {status} {text}"
    ERR_NO_OPERATION_LOCATION: Final = "analyze response had no Operation-Location header"
    ERR_POLL_HTTP: Final = "poll failed: HTTP {status} {text}"
    ERR_ANALYSIS_FAILED: Final = "analysis failed: {error}"
    ERR_ANALYSIS_TIMEOUT: Final = "analysis still '{state}' after {timeout}s"
    ERR_CHECK_HTTP: Final = "HTTP {status} {text}"
    LOG_REACHABLE: Final = "Document Intelligence reachable"

    METER_ANALYZE: Final = "docintelligence.analyze[{model}]"
    METER_CHECK_CONNECTION: Final = "docintelligence.check_connection"
    METER_ACLOSE: Final = "docintelligence.aclose"


class TRANSLATION:
    """`src/core/lib/cognitive/translation.py` -- Google Cloud Translation Basic (v2), API key auth.
    Only the v2 endpoint: general NMT model, no AutoML, custom model or document translation charges."""

    URL: Final = "https://translation.googleapis.com/language/translate/v2"
    #: The key goes in a header, not the URL, so it never appears in an access or httpx log line.
    HEADER_API_KEY: Final = "X-goog-api-key"
    FIELD_Q: Final = "q"
    FIELD_SOURCE: Final = "source"
    FIELD_TARGET: Final = "target"
    FIELD_FORMAT: Final = "format"
    #: Plain text, so "&" or "<" in a name come back as written instead of HTML entities.
    FORMAT_TEXT: Final = "text"
    KEY_DATA: Final = "data"
    KEY_TRANSLATIONS: Final = "translations"
    KEY_TRANSLATED_TEXT: Final = "translatedText"
    #: v2 accepts at most 128 strings per request.
    MAX_SEGMENTS: Final = 128
    HTTP_TIMEOUT_SECONDS: Final = 20
    HTTP_ERROR_MIN: Final = 400
    ERROR_TEXT_LIMIT: Final = 500
    ERR_UPSTREAM: Final = "Google Translate answered {status}: {message}"
    ERR_UNREACHABLE: Final = "Google Translate could not be reached ({error}). Try again, or type the Arabic name."
    METER_TRANSLATE: Final = "cognitive.translate"


class COGNITIVE:
    """`src/core/lib/cognitive/__init__.py` -- which services are configured."""

    SERVICE_LLM: Final = "llm"
    SERVICE_EMBEDDINGS: Final = "embeddings"
    SERVICE_DOCINTELLIGENCE: Final = "document_intelligence"
    SERVICE_TRANSLATION: Final = "translation"
    STATUS_TRANSLATION: Final = "Google Cloud Translation v2"
    STATUS_KEYS: Final = "{provider} / {model}, {count} key(s) from {source}"
    STATUS_DOCINTELLIGENCE: Final = "{endpoint} (api {version})"
    LOG_SINGLE_LLM_KEY: Final = "LLM: only one key configured -- nothing to fall back to when its quota runs out"
    ERR_LLM_NOT_CONFIGURED: Final = "LLM is not configured (set LLM_API_KEYS or <APP_CODE>_<VAULT_ENV>_LLM_API_KEY_1)"
    ERR_EMBEDDINGS_NOT_CONFIGURED: Final = "Embeddings are not configured (set EMBEDDING_API_KEYS)"
    ERR_DOCINTELLIGENCE_NOT_CONFIGURED: Final = (
        "Document intelligence is not configured (set DOCINTELLIGENCE_ENDPOINT / KEY)"
    )
    ERR_EMBEDDINGS_DISABLED: Final = "Embeddings are disabled for this app (EMBEDDING_ENABLED=false)"
    ERR_DOCINTELLIGENCE_DISABLED: Final = (
        "Document intelligence is disabled for this app (DOCINTELLIGENCE_ENABLED=false)"
    )

    METER_INIT_CLIENTS: Final = "cognitive.init_clients"
    METER_CLOSE_CLIENTS: Final = "cognitive.close_clients"
    METER_CONFIGURED_CLIENTS: Final = "cognitive.configured_clients"
    METER_GET_LLM: Final = "cognitive.get_llm"
    METER_GET_EMBEDDER: Final = "cognitive.get_embedder"
    METER_GET_DOCINTELLIGENCE: Final = "cognitive.get_docintelligence"
    METER_GET_TRANSLATOR: Final = "cognitive.get_translator"


# ── Application entry point ─────────────────────────────────────────────────


class APP:
    """`main.py` -- startup checks, middleware, uvicorn."""

    #: Each live startup check gives up after this; they run concurrently.
    STARTUP_CHECK_TIMEOUT_SECONDS: Final = 15

    LOG_STARTUP_BANNER: Final = "[startup] {name} ({code}) APP_ENV={app_env} VAULT_ENV={vault_env}"
    LOG_SETTING_SOURCE: Final = "[startup] {field} from {source}"
    LOG_DATABASE_SKIPPED: Final = "[startup] Oracle: SKIPPED (not configured)"
    LOG_REDIS_FAILED: Final = "[startup] Redis: FAILED -- caching disabled"
    LOG_REDIS_OK: Final = "[startup] Redis: SUCCESS"
    LOG_CLIENT_STATUS: Final = "[startup] {name}: {status}"
    LOG_VAULT_STATE: Final = "[startup] OCI Vault: {state}"
    LOG_VAULT_SECRET: Final = "[startup] OCI Vault secret loaded: {name}"
    LOG_VAULT_NO_MATCH: Final = "[startup] OCI Vault: reachable, but no secret matched <APP_CODE>_<VAULT_ENV>_<NAME>"
    LOG_CHECK_OK: Final = "[startup] {name} connection: SUCCESS"
    LOG_CHECK_TIMEOUT: Final = "[startup] {name} connection: FAILED -- no answer in {seconds}s"
    LOG_CHECK_FAILED: Final = "[startup] {name} connection: FAILED -- {exc}"
    LOG_SHUTDOWN: Final = "[shutdown] complete"
    LOG_SERVING: Final = "[startup] serving {scheme}://{host}:{port}"
    ERR_SSL_FILES_MISSING: Final = "SSL_ENABLED=true but certificate file(s) not found: {files}"

    SCHEME_HTTP: Final = "http"
    SCHEME_HTTPS: Final = "https"
    #: CORS: allow every method / header; the wildcard origin disables credentials.
    CORS_WILDCARD: Final = "*"
    CORS_EXPOSE_HEADERS: Final[tuple[str, ...]] = ("X-Request-ID",)
    #: uvicorn: trust X-Forwarded-* from any proxy (the app sits behind a load balancer).
    FORWARDED_ALLOW_IPS: Final = "*"

    METER_STARTUP_CHECKS: Final = "app.startup_checks"
    METER_LOG_VAULT_SECRETS: Final = "app.log_vault_secrets"
    METER_STARTUP_CHECK: Final = "app.startup_check[{name}]"
    METER_SHUTDOWN: Final = "app.shutdown"
    METER_LIFESPAN: Final = "app.lifespan"
    METER_CREATE_APP: Final = "app.create_app"
    METER_RUN: Final = "app.run"


# ── Query builder (R12) ─────────────────────────────────────────────────────


class QUERY:
    """`src/core/lib/query.py` -- SQL assembled from Pydantic models. Only identifiers that
    belong to the model (or that code passes in) ever reach the text; values are binds."""

    TABLE_PREFIX: Final = "ATT_"
    PUNCH_TABLE: Final = "ATT_PUNCH"
    COMPANY_TABLE: Final = "ATT_COMPANY"
    SUB_COMPANY_TABLE: Final = "ATT_SUB_COMPANY"
    VIEW_SUFFIX: Final = "_V"
    #: CamelCase class name -> snake_case table name (`SubCompany` -> `SUB_COMPANY`).
    CAMEL_BOUNDARY: Final = r"(?<!^)(?=[A-Z])"
    BIND_PREFIX: Final = "q"
    NAME_SEPARATOR: Final = "_"
    SET_BIND_PREFIX: Final = "set_"
    ID_COLUMN: Final = "id"
    LIKE_WILDCARD: Final = "%"
    LIKE_ESCAPE_CHARS: Final = ("\\", "%", "_")
    LIKE_ESCAPE: Final = "\\"

    DEFAULT_PAGE: Final = 1
    DEFAULT_PAGE_SIZE: Final = 10
    MAX_PAGE_SIZE: Final = 200
    DIR_ASC: Final = "asc"
    DIR_DESC: Final = "desc"

    TPL_SELECT: Final = "SELECT {columns} FROM {source}{where}{order}{paging}"
    TPL_COUNT: Final = "SELECT COUNT(*) FROM {source}{where}"
    TPL_EXISTS: Final = "SELECT 1 FROM {source}{where} FETCH FIRST 1 ROWS ONLY"
    TPL_INSERT: Final = "INSERT INTO {table} ({columns}) VALUES ({binds})"
    TPL_UPDATE: Final = "UPDATE {table} SET {assignments}{where}"
    TPL_DELETE: Final = "DELETE FROM {table}{where}"
    TPL_WHERE: Final = " WHERE {conditions}"
    TPL_ORDER: Final = " ORDER BY {terms}"
    TPL_ORDER_TERM: Final = "{column} {direction}"
    TPL_PAGING: Final = " OFFSET {offset} ROWS FETCH NEXT {limit} ROWS ONLY"
    TPL_ASSIGN: Final = "{column} = :{bind}"
    TPL_BIND: Final = ":{bind}"

    TPL_EQ: Final = "{col} = :{bind}"
    TPL_NE: Final = "{col} <> :{bind}"
    TPL_GT: Final = "{col} > :{bind}"
    TPL_GTE: Final = "{col} >= :{bind}"
    TPL_LT: Final = "{col} < :{bind}"
    TPL_LTE: Final = "{col} <= :{bind}"
    TPL_IN: Final = "{col} IN ({binds})"
    #: Oracle allows at most this many values in one IN list.
    IN_LIMIT: Final = 1000
    #: Column names that are Oracle reserved words and must be quoted.
    RESERVED_COLUMNS: Final = ("date", "number")
    TPL_QUOTED: Final = '"{name}"'
    TPL_EQ_CI: Final = "LOWER({col}) = LOWER(:{bind})"
    TPL_IS_NULL: Final = "{col} IS NULL"
    TPL_NOT_NULL: Final = "{col} IS NOT NULL"
    TPL_LIKE: Final = "LOWER({col}) LIKE :{bind} ESCAPE '\\'"
    TPL_ANY_OF: Final = "({parts})"
    SQL_AND: Final = " AND "
    SQL_OR: Final = " OR "
    SQL_NEVER: Final = "1 = 0"
    SQL_ALL_COLUMNS: Final = "*"
    COMMA_SPACE: Final = ", "

    ACTOR_COLUMN_CREATED: Final = "created_by"
    ACTOR_COLUMN_UPDATED: Final = "last_updated_by"
    UPDATE_DATE_ASSIGN: Final = "last_update_date = SYSTIMESTAMP"
    SOFT_DELETE_ASSIGN: Final = "effective_end_date = SYSTIMESTAMP"
    ACTIVE_COLUMN: Final = "effective_end_date"

    MSG_UNKNOWN_COLUMN: Final = "Unknown field: {column}"
    MSG_NOTHING_TO_UPDATE: Final = "Nothing to update"
    ERR_BAD_IDENTIFIER: Final = "Not a SQL identifier: {name}"

    METER_FETCH_ALL: Final = "query.fetch_all[{model}]"
    METER_FETCH_ONE: Final = "query.fetch_one[{model}]"
    METER_PAGE: Final = "query.page[{model}]"
    METER_COUNT: Final = "query.count[{model}]"
    METER_EXISTS: Final = "query.exists[{model}]"
    METER_INSERT: Final = "query.insert[{table}]"
    METER_UPDATE: Final = "query.update[{table}]"
    METER_DELETE: Final = "query.soft_delete[{table}]"


# ── Authentication and tenancy ──────────────────────────────────────────────


class ROLE:
    """The roles. Scope: platform (SUPER_*), one company (ADMIN, ACCOUNTANT), one sub company (HR).

    ACCOUNTANT works only in the Accounts package of their company (see AUTH.ACCOUNTANT_PATHS).
    """

    SUPER_ADMIN: Final = "SUPER_ADMIN"
    SUPER_ADMIN_VIEWER: Final = "SUPER_ADMIN_VIEWER"
    ADMIN: Final = "ADMIN"
    HR: Final = "HR"
    ACCOUNTANT: Final = "ACCOUNTANT"
    PLATFORM: Final = frozenset({SUPER_ADMIN, SUPER_ADMIN_VIEWER})
    #: Roles scoped to one whole company.
    COMPANY_WIDE: Final = frozenset({ADMIN, ACCOUNTANT})
    ALL: Final = frozenset({SUPER_ADMIN, SUPER_ADMIN_VIEWER, ADMIN, HR, ACCOUNTANT})
    READ_METHODS: Final = frozenset({"GET", "HEAD", "OPTIONS"})


class STATE:
    """`status` values shared by companies, sub companies, users, shifts, departments, holidays, employees."""

    ACTIVE: Final = "ACTIVE"
    INACTIVE: Final = "INACTIVE"


class SECURITY:
    """`src/core/lib/security.py` -- password hashing and access tokens."""

    JWT_ALGORITHM: Final = "HS256"
    CLAIM_SUB: Final = "sub"
    CLAIM_JTI: Final = "jti"
    CLAIM_EXP: Final = "exp"
    CLAIM_IAT: Final = "iat"
    REQUIRED_CLAIMS: Final = ("sub", "jti", "exp")
    JTI_PREFIX: Final = "jti"
    MSG_NO_SECRET: Final = "JWT_SECRET is not configured"
    METER_CREATE_TOKEN: Final = "security.create_token"
    METER_DECODE_TOKEN: Final = "security.decode_token"
    METER_VERIFY_PASSWORD: Final = "security.verify_password"
    METER_HASH_PASSWORD: Final = "security.hash_password"
    METER_DEVICE_SECRET: Final = "security.device_secret"
    DEVICE_SECRET_BYTES: Final = 32
    ENCODING: Final = "utf-8"


class AUTH:
    """`src/dependencies/auth.py`, `src/app/api/auth/` -- sign-in, token checks, role checks."""

    BEARER_SCHEME: Final = "bearer"
    MSG_INVALID_CREDENTIALS: Final = "That email and password don't match. Check them and try again."
    MSG_USER_INACTIVE: Final = "Your account is switched off. Ask your administrator to turn it back on."
    MSG_ORG_INACTIVE: Final = "Your company's workspace is paused. Ask your administrator to reactivate it."
    MSG_NOT_AUTHENTICATED: Final = "Authentication required"
    MSG_TOO_MANY_ATTEMPTS: Final = "Too many tries in a row. Take a short break and try again in a few minutes."
    MSG_READ_ONLY: Final = "This account is read-only and cannot make changes."
    MSG_ROLE_NOT_ALLOWED: Final = "You do not have permission to do this"
    #: An Accountant may call only these API paths (after API_PREFIX): sign-in/profile and the Accounts package.
    ACCOUNTANT_PATHS: Final = ("/auth/", "/accounts/")
    #: ...and read these: their company's module subscription (feature gate) and logo.
    ACCOUNTANT_READ_PATHS: Final = ("/platform/companies/", "/branding")
    MSG_ACCOUNTANT_ONLY: Final = "Accountant accounts can use the Accounts section only"
    MSG_WRONG_CURRENT_PASSWORD: Final = "Current password is incorrect"
    MSG_SAME_PASSWORD: Final = "New password must be different from the current one"
    MSG_PASSWORD_TOO_SHORT: Final = "Password must be at least {minimum} characters"
    PASSWORD_MIN_LENGTH: Final = 8
    LOGIN_KEY: Final = "login"
    REVOKED_KEY: Final = "revoked"
    LOG_BOOTSTRAP_CREATED: Final = "[startup] First Super Admin created: {email}"
    LOG_BOOTSTRAP_SKIPPED: Final = "[startup] Super Admin bootstrap: SKIPPED ({reason})"
    BOOTSTRAP_REASON_EXISTS: Final = "a Super Admin already exists"
    BOOTSTRAP_REASON_UNSET: Final = "BOOTSTRAP_ADMIN_EMAIL / BOOTSTRAP_ADMIN_PASSWORD not set"
    BOOTSTRAP_FIRST_NAME: Final = "Super"
    BOOTSTRAP_LAST_NAME: Final = "Admin"
    BOOTSTRAP_USERNAME: Final = "superadmin"
    ACTOR_ANONYMOUS: Final = "ANONYMOUS"
    UNKNOWN_IP: Final = "unknown"

    PREFIX: Final = "/auth"
    TAG: Final = "auth"
    LOGIN_PATH: Final = "/login"
    ME_PATH: Final = "/me"
    LOGOUT_PATH: Final = "/logout"
    CHANGE_PASSWORD_PATH: Final = "/change-password"
    PROFILE_PATH: Final = "/profile"

    SQL_GET_CREDENTIAL: Final = (
        "SELECT ID, PASSWORD_HASH, STATUS FROM ATT_USER WHERE LOWER(EMAIL) = LOWER(:email) "
        "AND EFFECTIVE_END_DATE IS NULL"
    )
    SQL_GET_PASSWORD_HASH: Final = "SELECT PASSWORD_HASH FROM ATT_USER WHERE ID = :id AND EFFECTIVE_END_DATE IS NULL"
    SQL_TOUCH_LAST_LOGIN: Final = "UPDATE ATT_USER SET LAST_LOGIN = SYSTIMESTAMP WHERE ID = :id"
    SQL_SET_PASSWORD: Final = (
        "UPDATE ATT_USER SET PASSWORD_HASH = :hash, LAST_UPDATED_BY = :actor, LAST_UPDATE_DATE = SYSTIMESTAMP "
        "WHERE ID = :id AND EFFECTIVE_END_DATE IS NULL"
    )
    SQL_COUNT_SUPER_ADMINS: Final = "SELECT COUNT(*) FROM ATT_USER WHERE ROLE = :role AND EFFECTIVE_END_DATE IS NULL"
    #: Verified for unknown emails so response time does not reveal whether an account exists.
    DUMMY_PASSWORD: Final = "not-a-real-password"
    ACTIVITY_PASSWORD_TARGET: Final = "Own password"
    ACTIVITY_PASSWORD_DETAILS: Final = "Password changed"

    METER_LOGIN: Final = "auth.login"
    METER_ME: Final = "auth.me"
    METER_LOGOUT: Final = "auth.logout"
    METER_CHANGE_PASSWORD: Final = "auth.change_password"
    METER_PROFILE_GET: Final = "auth.profile_get"
    METER_PROFILE_UPDATE: Final = "auth.profile_update"
    METER_GET_CALLER: Final = "auth.get_caller"
    METER_REQUIRE_ROLES: Final = "auth.require_roles"
    METER_BOOTSTRAP: Final = "auth.bootstrap_super_admin"
    METER_RATE_LIMIT: Final = "auth.login_rate_limit"


class TENANCY:
    """`src/app/api/common/` -- scope rules, module gate, activity log."""

    MSG_NOT_FOUND: Final = "{label} not found"
    MSG_DUPLICATE: Final = '{label} "{value}" is already in use'
    MSG_FEATURE_DISABLED: Final = "{feature} is not enabled for your organisation. Contact your administrator."
    MSG_NO_COMPANY: Final = "Select a company"
    LABEL_FEATURE_FALLBACK: Final = "This feature"
    LABEL_JOIN_OR: Final = " or "
    METER_ASSERT_ANY_FEATURE: Final = "tenancy.assert_any_feature"
    METER_ASSERT_FEATURE: Final = "tenancy.assert_feature"
    METER_FEATURE_ENABLED: Final = "tenancy.feature_enabled"
    METER_ASSERT_UNIQUE: Final = "tenancy.assert_unique"
    METER_RECORD_ACTIVITY: Final = "activity.record"


class ACTION:
    """Activity-log actions (spec 4.7)."""

    CREATED: Final = "CREATED"
    UPDATED: Final = "UPDATED"
    DELETED: Final = "DELETED"
    ACTIVATED: Final = "ACTIVATED"
    DEACTIVATED: Final = "DEACTIVATED"
    ALLOCATED: Final = "ALLOCATED"
    DEALLOCATED: Final = "DEALLOCATED"
    APPROVED: Final = "APPROVED"
    REJECTED: Final = "REJECTED"
    CANCELLED: Final = "CANCELLED"
    ALL: Final = (
        CREATED,
        UPDATED,
        DELETED,
        ACTIVATED,
        DEACTIVATED,
        ALLOCATED,
        DEALLOCATED,
        APPROVED,
        REJECTED,
        CANCELLED,
    )


class MODULE_NAME:
    """Activity-log `module` values (spec 4.7)."""

    COMPANIES: Final = "Companies"
    SUB_COMPANIES: Final = "Sub Companies"
    USERS: Final = "Users"
    DEVICES: Final = "Devices"
    EMPLOYEES: Final = "Employees"
    CONFIGURATION: Final = "Configuration"
    SHIFTS: Final = "Shifts"
    HOLIDAYS: Final = "Holidays"
    ATTENDANCE: Final = "Attendance"
    REQUESTS: Final = "Requests"
    ACCOUNTS: Final = "Accounts"


class MODULES:
    """Product modules and their features (spec 2.4, ACCOUNTS_API 3.2). A feature is on when its
    module is enabled and the feature is not explicitly false."""

    TIME: Final = "time"
    ACCOUNTS: Final = "accounts"
    KEYS: Final = (TIME, ACCOUNTS)
    TIME_ATTENDANCE: Final = "time.attendance"
    TIME_REQUESTS: Final = "time.requests"
    TIME_LEAVES: Final = "time.leaves"
    TIME_REPORTS: Final = "time.reports"
    TIME_DEVICES: Final = "time.devices"
    ACCOUNTS_SALES: Final = "accounts.sales"
    ACCOUNTS_PURCHASES: Final = "accounts.purchases"
    ACCOUNTS_BANKING: Final = "accounts.banking"
    ACCOUNTS_ACCOUNTING: Final = "accounts.accounting"
    ACCOUNTS_INVENTORY: Final = "accounts.inventory"
    ACCOUNTS_REPORTS: Final = "accounts.reports"
    ACCOUNTS_PAYROLL: Final = "accounts.payroll"
    ACCOUNTS_REMINDERS: Final = "accounts.reminders"
    ACCOUNTS_REORDER: Final = "accounts.reorder"
    ACCOUNTS_MULTI_CURRENCY: Final = "accounts.multicurrency"
    FEATURES: Final = {
        TIME: (TIME_ATTENDANCE, TIME_REQUESTS, TIME_LEAVES, TIME_REPORTS, TIME_DEVICES),
        ACCOUNTS: (
            ACCOUNTS_SALES,
            ACCOUNTS_PURCHASES,
            ACCOUNTS_BANKING,
            ACCOUNTS_ACCOUNTING,
            ACCOUNTS_INVENTORY,
            ACCOUNTS_REPORTS,
            ACCOUNTS_PAYROLL,
            ACCOUNTS_REMINDERS,
            ACCOUNTS_REORDER,
            ACCOUNTS_MULTI_CURRENCY,
        ),
    }
    #: Paid add-ons: off until a Super Admin switches them on (other features are on unless switched off).
    OPT_IN: Final = frozenset({ACCOUNTS_PAYROLL, ACCOUNTS_REMINDERS, ACCOUNTS_REORDER, ACCOUNTS_MULTI_CURRENCY})
    #: Employees and departments are organisation data that both modules use (Accounts tags expenses to employees),
    #: so either one being on is enough to manage them.
    ORGANISATION: Final = (TIME, ACCOUNTS)
    #: Display names for the FEATURE_DISABLED message.
    LABELS: Final = {
        TIME: "Time Management",
        ACCOUNTS: "Accounts",
        TIME_ATTENDANCE: "Attendance",
        TIME_REQUESTS: "Requests",
        TIME_LEAVES: "Leaves",
        TIME_REPORTS: "Reports",
        TIME_DEVICES: "Devices",
        ACCOUNTS_SALES: "Sales",
        ACCOUNTS_PURCHASES: "Purchases",
        ACCOUNTS_BANKING: "Banking",
        ACCOUNTS_ACCOUNTING: "Accounting",
        ACCOUNTS_INVENTORY: "Inventory",
        ACCOUNTS_REPORTS: "Reports",
        ACCOUNTS_PAYROLL: "Payroll",
        ACCOUNTS_REMINDERS: "Payment reminders",
        ACCOUNTS_REORDER: "Reorder alerts",
        ACCOUNTS_MULTI_CURRENCY: "Multi-currency",
    }
    #: New companies: Time on (every feature), Accounts off.
    DEFAULT_ENABLED: Final = {TIME: True, ACCOUNTS: False}
    KEY_ENABLED: Final = "enabled"
    KEY_FEATURES: Final = "features"
    KEY_SEPARATOR: Final = "."


# ── ACC_TABLES begin (generated by gen_acc_ddl.py) ──
class ACC_TABLES:
    """Table names of the Accounts models (`src/db/models/accounts.py`)."""

    SETTINGS: Final = "ACC_SETTINGS"
    NUMBER_SERIES: Final = "ACC_NUMBER_SERIES"
    ACCOUNT: Final = "ACC_ACCOUNT"
    CUSTOMER: Final = "ACC_CUSTOMER"
    VENDOR: Final = "ACC_VENDOR"
    ITEM: Final = "ACC_ITEM"
    JOB: Final = "ACC_JOB"
    VEHICLE: Final = "ACC_VEHICLE"
    ATTACHMENT: Final = "ACC_ATTACHMENT"
    PAY_PROFILE: Final = "ACC_PAY_PROFILE"
    PAYROLL_SETTINGS: Final = "ACC_PAYROLL_SETTINGS"
    PAYROLL_RUN: Final = "ACC_PAYROLL_RUN"
    PAYROLL_LINE: Final = "ACC_PAYROLL_LINE"
    REMINDER: Final = "ACC_REMINDER"
    CURRENCY: Final = "ACC_CURRENCY"
    EXCHANGE_RATE: Final = "ACC_EXCHANGE_RATE"
    FX_REVALUATION: Final = "ACC_FX_REVALUATION"
    FX_REVALUATION_LINE: Final = "ACC_FX_REVALUATION_LINE"
    JOURNAL_ENTRY: Final = "ACC_JOURNAL_ENTRY"
    JOURNAL_LINE: Final = "ACC_JOURNAL_LINE"
    STOCK_MOVEMENT: Final = "ACC_STOCK_MOVEMENT"
    QUOTATION: Final = "ACC_QUOTATION"
    QUOTATION_LINE: Final = "ACC_QUOTATION_LINE"
    SALES_INVOICE: Final = "ACC_SALES_INVOICE"
    SALES_INVOICE_LINE: Final = "ACC_SALES_INVOICE_LINE"
    DELIVERY_NOTE: Final = "ACC_DELIVERY_NOTE"
    DELIVERY_NOTE_LINE: Final = "ACC_DELIVERY_NOTE_LINE"
    CREDIT_NOTE: Final = "ACC_CREDIT_NOTE"
    CREDIT_NOTE_LINE: Final = "ACC_CREDIT_NOTE_LINE"
    RECEIPT: Final = "ACC_RECEIPT"
    VENDOR_PAYMENT: Final = "ACC_VENDOR_PAYMENT"
    ALLOCATION: Final = "ACC_ALLOCATION"
    PURCHASE_BILL: Final = "ACC_PURCHASE_BILL"
    PURCHASE_BILL_LINE: Final = "ACC_PURCHASE_BILL_LINE"
    PURCHASE_BILL_EXPENSE: Final = "ACC_PURCHASE_BILL_EXPENSE"
    PURCHASE_RETURN: Final = "ACC_PURCHASE_RETURN"
    PURCHASE_RETURN_LINE: Final = "ACC_PURCHASE_RETURN_LINE"
    PURCHASE_ORDER: Final = "ACC_PURCHASE_ORDER"
    PURCHASE_ORDER_LINE: Final = "ACC_PURCHASE_ORDER_LINE"
    VOUCHER: Final = "ACC_VOUCHER"
    STOCK_ADJUSTMENT: Final = "ACC_STOCK_ADJUSTMENT"
    STOCK_ADJUSTMENT_LINE: Final = "ACC_STOCK_ADJUSTMENT_LINE"
    MATERIAL_ISSUE: Final = "ACC_MATERIAL_ISSUE"
    MATERIAL_ISSUE_LINE: Final = "ACC_MATERIAL_ISSUE_LINE"
    RENUMBER: Final = "ACC_RENUMBER"


# ── ACC_TABLES end ──


class MONEY:
    """`src/core/lib/money.py` -- KWD amounts and quantities (spec 2.4): NUMERIC(18,3), JSON strings."""

    PLACES: Final = 3
    QUANTUM: Final = "0.001"
    ZERO: Final = "0"
    THOUSAND: Final = 1000


class ACCOUNTS:
    """The Accounts package (ACCOUNTS_API): shared by the posting engine, access gate and every feature."""

    PREFIX: Final = "/accounts"
    TAG: Final = "accounts"

    # Permissions (spec 2.2): data-driven, so an ACCOUNTANT role is one more entry.
    PERM_VIEW: Final = "accounts:view"
    PERM_MANAGE: Final = "accounts:manage"
    PERM_VIEW_MARGIN: Final = "accounts:viewMargin"
    PERM_SETUP: Final = "accounts:setup"
    PERMISSIONS: Final = {
        ROLE.ADMIN: frozenset({PERM_VIEW, PERM_MANAGE, PERM_VIEW_MARGIN, PERM_SETUP}),
        ROLE.ACCOUNTANT: frozenset({PERM_VIEW, PERM_MANAGE, PERM_VIEW_MARGIN, PERM_SETUP}),
    }

    # Document types (number series and journal entries)
    QUOTATION: Final = "QUOTATION"
    SALES_INVOICE: Final = "SALES_INVOICE"
    PROFORMA_INVOICE: Final = "PROFORMA_INVOICE"
    DELIVERY_NOTE: Final = "DELIVERY_NOTE"
    SALES_RETURN: Final = "SALES_RETURN"
    PURCHASE_ORDER: Final = "PURCHASE_ORDER"
    PURCHASE_BILL: Final = "PURCHASE_BILL"
    PURCHASE_RETURN: Final = "PURCHASE_RETURN"
    CASH_RECEIPT: Final = "CASH_RECEIPT"
    CASH_PAYMENT: Final = "CASH_PAYMENT"
    BANK_RECEIPT: Final = "BANK_RECEIPT"
    BANK_PAYMENT: Final = "BANK_PAYMENT"
    JOURNAL: Final = "JOURNAL"
    CONTRA: Final = "CONTRA"
    STOCK_ADJUSTMENT: Final = "STOCK_ADJUSTMENT"
    MATERIAL_ISSUE: Final = "MATERIAL_ISSUE"
    OPENING: Final = "OPENING"
    PAYROLL: Final = "PAYROLL"
    FX_REVALUATION: Final = "FX_REVALUATION"
    #: (doc type, label, prefix). Padding 5. Prefixes to be confirmed by Qlink (BRD 5.3).
    DEFAULT_SERIES: Final = (
        (QUOTATION, "Quotations", "QT-"),
        (SALES_INVOICE, "Sales Invoices", "INV-"),
        (PROFORMA_INVOICE, "Proforma Invoices", "PI-"),
        (DELIVERY_NOTE, "Delivery Notes", "DN-"),
        (SALES_RETURN, "Sales Returns / Credit Notes", "SR-"),
        (PURCHASE_ORDER, "Purchase Orders", "PO-"),
        (PURCHASE_BILL, "Purchase Bills", "PB-"),
        (PURCHASE_RETURN, "Purchase Returns / Vendor Credits", "PR-"),
        (CASH_RECEIPT, "Cash Receipts", "CR-"),
        (CASH_PAYMENT, "Cash Payments", "CP-"),
        (BANK_RECEIPT, "Bank Receipts", "BR-"),
        (BANK_PAYMENT, "Bank Payments", "BP-"),
        (JOURNAL, "Journal Vouchers", "JV-"),
        (CONTRA, "Contra Vouchers", "CV-"),
        (STOCK_ADJUSTMENT, "Stock Adjustments", "SA-"),
        (MATERIAL_ISSUE, "Material Issues", "MI-"),
        (OPENING, "Opening Balances", "OB-"),
        (PAYROLL, "Payroll Runs", "PAY-"),
        (FX_REVALUATION, "Exchange Revaluations", "FXR-"),
    )
    DEFAULT_PADDING: Final = 5
    DEFAULT_REMINDER_DAYS_BEFORE: Final = 3
    DEFAULT_REMINDER_REPEAT_DAYS: Final = 7
    DEFAULT_AGEING_BUCKETS: Final = (30, 60, 90)
    DEFAULT_FISCAL_START_MONTH: Final = 1

    # Account types and system accounts (spec 4.1)
    ASSET: Final = "ASSET"
    LIABILITY: Final = "LIABILITY"
    EQUITY: Final = "EQUITY"
    INCOME: Final = "INCOME"
    EXPENSE: Final = "EXPENSE"
    ACCOUNT_TYPES: Final = (ASSET, LIABILITY, EQUITY, INCOME, EXPENSE)
    SYS_CASH: Final = "CASH"
    SYS_RECEIVABLES: Final = "RECEIVABLES"
    SYS_INVENTORY: Final = "INVENTORY"
    SYS_PAYABLES: Final = "PAYABLES"
    SYS_RETAINED_EARNINGS: Final = "RETAINED_EARNINGS"
    SYS_OPENING_EQUITY: Final = "OPENING_EQUITY"
    SYS_SALES: Final = "SALES"
    SYS_SALES_RETURNS: Final = "SALES_RETURNS"
    SYS_SALES_DISCOUNT: Final = "SALES_DISCOUNT"
    SYS_SERVICE_INCOME: Final = "SERVICE_INCOME"
    SYS_COGS: Final = "COGS"
    SYS_PURCHASES_EXPENSE: Final = "PURCHASES_EXPENSE"
    SYS_STOCK_ADJUSTMENT: Final = "STOCK_ADJUSTMENT"
    SYS_SALARIES_EXPENSE: Final = "SALARIES_EXPENSE"
    SYS_SALARIES_PAYABLE: Final = "SALARIES_PAYABLE"
    SYS_PIFSS_PAYABLE: Final = "PIFSS_PAYABLE"
    SYS_PIFSS_EXPENSE: Final = "PIFSS_EXPENSE"
    SYS_INDEMNITY_PROVISION: Final = "INDEMNITY_PROVISION"
    SYS_INDEMNITY_EXPENSE: Final = "INDEMNITY_EXPENSE"
    SYS_EMPLOYEE_ADVANCES: Final = "EMPLOYEE_ADVANCES"
    SYS_FX_REALISED: Final = "FX_REALISED"
    SYS_FX_UNREALISED: Final = "FX_UNREALISED"
    #: Seeded before payroll gave them a system key. Books that still have them at these codes, untagged and of this
    #: type, get the key instead of a second account.
    CLAIM_BY_CODE: Final = {"2130": SYS_SALARIES_PAYABLE, "5210": SYS_SALARIES_EXPENSE}
    #: Accounts that move only through their documents (decision D12).
    CONTROL_ACCOUNTS: Final = (SYS_RECEIVABLES, SYS_PAYABLES, SYS_INVENTORY)
    #: A bill expense line may not post to these (spec 7).
    BILL_FORBIDDEN_ACCOUNTS: Final = (
        SYS_RECEIVABLES, SYS_PAYABLES, SYS_INVENTORY, SYS_OPENING_EQUITY, SYS_RETAINED_EARNINGS,
    )  # fmt: skip
    #: (code, name, type, parent code, system key, flags). Flags: G group, B bank, C cash, T trading.
    CHART: Final = (
        ("1000", "Assets", ASSET, None, None, "G"),
        ("1100", "Current Assets", ASSET, "1000", None, "G"),
        ("1110", "Cash in Hand", ASSET, "1100", SYS_CASH, "C"),
        ("1120", "Bank Accounts", ASSET, "1100", None, "G"),
        ("1130", "Accounts Receivable", ASSET, "1100", SYS_RECEIVABLES, ""),
        ("1140", "Inventory", ASSET, "1100", SYS_INVENTORY, ""),
        ("1150", "Prepaid Expenses", ASSET, "1100", None, ""),
        ("1160", "Employee Advances", ASSET, "1100", SYS_EMPLOYEE_ADVANCES, ""),
        ("1200", "Fixed Assets", ASSET, "1000", None, "G"),
        ("1210", "Furniture & Fixtures", ASSET, "1200", None, ""),
        ("1220", "Vehicles", ASSET, "1200", None, ""),
        ("1230", "Tools & Equipment", ASSET, "1200", None, ""),
        ("2000", "Liabilities", LIABILITY, None, None, "G"),
        ("2100", "Current Liabilities", LIABILITY, "2000", None, "G"),
        ("2110", "Accounts Payable", LIABILITY, "2100", SYS_PAYABLES, ""),
        ("2120", "Accrued Expenses", LIABILITY, "2100", None, ""),
        ("2130", "Salaries Payable", LIABILITY, "2100", SYS_SALARIES_PAYABLE, ""),
        ("2140", "PIFSS Payable", LIABILITY, "2100", SYS_PIFSS_PAYABLE, ""),
        ("2150", "End of Service Indemnity Provision", LIABILITY, "2100", SYS_INDEMNITY_PROVISION, ""),
        ("3000", "Equity", EQUITY, None, None, "G"),
        ("3100", "Owner's Capital", EQUITY, "3000", None, ""),
        ("3200", "Retained Earnings", EQUITY, "3000", SYS_RETAINED_EARNINGS, ""),
        ("3300", "Opening Balance Equity", EQUITY, "3000", SYS_OPENING_EQUITY, ""),
        ("4000", "Income", INCOME, None, None, "G"),
        ("4100", "Sales", INCOME, "4000", SYS_SALES, "T"),
        ("4110", "Sales Returns", INCOME, "4000", SYS_SALES_RETURNS, "T"),
        ("4120", "Sales Discounts", INCOME, "4000", SYS_SALES_DISCOUNT, "T"),
        ("4200", "Installation & Service Income", INCOME, "4000", SYS_SERVICE_INCOME, "T"),
        ("4300", "Other Income", INCOME, "4000", None, ""),
        ("4310", "Exchange Gain / Loss (realised)", INCOME, "4000", SYS_FX_REALISED, ""),
        ("4320", "Exchange Gain / Loss (unrealised)", INCOME, "4000", SYS_FX_UNREALISED, ""),
        ("5000", "Expenses", EXPENSE, None, None, "G"),
        ("5100", "Cost of Goods Sold", EXPENSE, "5000", SYS_COGS, "T"),
        ("5110", "Direct Job Expenses", EXPENSE, "5000", SYS_PURCHASES_EXPENSE, "T"),
        ("5120", "Stock Adjustments", EXPENSE, "5000", SYS_STOCK_ADJUSTMENT, "T"),
        ("5200", "Operating Expenses", EXPENSE, "5000", None, "G"),
        ("5210", "Salaries & Wages", EXPENSE, "5200", SYS_SALARIES_EXPENSE, ""),
        ("5220", "Rent", EXPENSE, "5200", None, ""),
        ("5230", "Utilities", EXPENSE, "5200", None, ""),
        ("5240", "Transport & Fuel", EXPENSE, "5200", None, ""),
        ("5250", "Bank Charges", EXPENSE, "5200", None, ""),
        ("5260", "Office Expenses", EXPENSE, "5200", None, ""),
        ("5270", "Social Security (PIFSS)", EXPENSE, "5200", SYS_PIFSS_EXPENSE, ""),
        ("5280", "End of Service Indemnity", EXPENSE, "5200", SYS_INDEMNITY_EXPENSE, ""),
    )  # fmt: skip
    FLAG_GROUP: Final = "G"
    FLAG_BANK: Final = "B"
    FLAG_CASH: Final = "C"
    FLAG_TRADING: Final = "T"
    #: Group under which new bank accounts are created.
    BANK_GROUP_CODE: Final = "1120"

    # States
    DRAFT: Final = "DRAFT"
    POSTED: Final = "POSTED"
    CANCELLED: Final = "CANCELLED"
    OPEN: Final = "OPEN"
    CLOSED: Final = "CLOSED"
    PAID: Final = "PAID"
    PARTIAL: Final = "PARTIAL"
    UNPAID: Final = "UNPAID"
    OVERDUE: Final = "OVERDUE"
    KIND_STOCK: Final = "STOCK"
    KIND_SERVICE: Final = "SERVICE"
    METHOD_CASH: Final = "CASH"
    METHOD_BANK: Final = "BANK"
    CANCEL_REASON_MIN: Final = 3
    NARRATION_CANCELLED: Final = "Cancelled: {narration}"
    SOURCE_OPENING: Final = "opening"

    # Error codes
    FMT_PLAIN: Final = "f"
    ALLOC_RECEIPT: Final = "RECEIPT"
    ALLOC_CREDIT_NOTE: Final = "CREDIT_NOTE"
    ALLOC_VENDOR_PAYMENT: Final = "VENDOR_PAYMENT"
    ALLOC_PURCHASE_RETURN: Final = "PURCHASE_RETURN"
    DOC_INVOICE: Final = "INVOICE"
    DOC_BILL: Final = "BILL"
    METER_ALLOCATE: Final = "accounts.allocate"
    #: ACC_ALLOCATION.NARRATION is VARCHAR(300).
    ALLOC_NARRATION_MAX: Final = 300
    METER_RELEASE: Final = "accounts.release_allocations"
    METER_FX_SETTLE: Final = "accounts.fx_settle"
    METER_FX_ACCOUNT: Final = "accounts.fx_account"
    FX_SETTLEMENT: Final = "FX_SETTLEMENT"
    NARRATION_FX_SETTLED: Final = "Exchange difference on settling {number} ({code})"
    CODE_PERIOD_LOCKED: Final = "PERIOD_LOCKED"
    CODE_UNBALANCED: Final = "UNBALANCED"
    CODE_INSUFFICIENT_STOCK: Final = "INSUFFICIENT_STOCK"
    CODE_DUPLICATE_CODE: Final = "DUPLICATE_CODE"
    CODE_JOB_CLOSED: Final = "JOB_CLOSED"
    CODE_HAS_PAYMENTS: Final = "HAS_PAYMENTS"
    CODE_RECONCILED: Final = "RECONCILED"
    CODE_OVER_DELIVERY: Final = "OVER_DELIVERY"
    CODE_OVER_RETURN: Final = "OVER_RETURN"

    # Messages (reference wording: the frontend mock)
    MSG_PERIOD_LOCKED: Final = "The books are locked up to {date}. Choose a later date."
    MSG_BAD_DATE: Final = "Enter a valid date"
    MSG_ENTRY_LINES: Final = "A journal entry needs at least two lines"
    MIN_ENTRY_LINES: Final = 2
    MSG_NEGATIVE: Final = "Debit and credit amounts cannot be negative"
    MSG_BOTH_SIDES: Final = "A line cannot have both a debit and a credit"
    MSG_ACCOUNT_NOT_FOUND: Final = "Account not found"
    MSG_ACCOUNT_INACTIVE: Final = "Account {name} is inactive"
    MSG_ACCOUNT_IS_GROUP: Final = '"{name}" is a group; post to one of its accounts'
    MSG_UNBALANCED: Final = "Entry does not balance: debits {debit} vs credits {credit}"
    MSG_NO_SERIES: Final = "No number series configured for {doc_type}"
    MSG_NO_SYSTEM_ACCOUNT: Final = "System account {key} is missing from the chart of accounts"
    MSG_ITEM_NOT_FOUND: Final = "Item not found"
    MSG_ITEM_INACTIVE: Final = "{code} is inactive"
    MSG_NO_STOCK: Final = "Not enough stock of {code} ({name}): {available} {uom} available, {needed} needed"
    MSG_NO_STOCK_REVERSE: Final = "Not enough stock of {code} to reverse this document"
    MSG_NO_LINES: Final = "Add at least one line"
    MSG_LINE_QTY: Final = "Line {n}: quantity must be more than zero"
    MSG_LINE_RATE: Final = "Line {n}: rate cannot be negative"
    MSG_JOB_NOT_FOUND: Final = "Job not found"
    MSG_JOB_CLOSED: Final = "Job {code} is closed"
    MSG_TAG_EMPLOYEE: Final = "{label}: employee not found"
    MSG_TAG_VEHICLE: Final = "{label}: vehicle not found"
    MSG_TAG_VEHICLE_INACTIVE: Final = "{label}: vehicle {code} is inactive"
    MSG_TAG_NOT_EXPENSE: Final = (
        "{label}: {name} is not an expense account, so it cannot be tagged to an employee or vehicle"
    )
    LABEL_EXPENSE: Final = "Expense"
    MSG_NOT_PERMITTED: Final = "You do not have permission to do this"

    # Metering
    METER_NEXT_NUMBER: Final = "accounts.next_number"
    METER_POST: Final = "accounts.post"
    METER_REVERSE: Final = "accounts.reverse"
    METER_EXPENSE_TAGS: Final = "accounts.expense_tags"
    METER_STOCK_IN: Final = "accounts.stock_in"
    METER_STOCK_OUT: Final = "accounts.stock_out"
    METER_STOCK_OUT_AT_COST: Final = "accounts.stock_out_at_cost"
    METER_LOCK_ITEM: Final = "accounts.lock_item"
    METER_SYSTEM_ACCOUNTS: Final = "accounts.system_accounts"
    METER_SETTINGS: Final = "accounts.settings"
    METER_BALANCE: Final = "accounts.party_balance"
    METER_GATE: Final = "accounts.gate"
    METER_SEED: Final = "accounts.seed"
    METER_SEED_SERIES: Final = "accounts.seed.missing_series"
    METER_SEED_ACCOUNTS: Final = "accounts.seed.missing_accounts"
    METER_BUILD_LINES: Final = "accounts.build_lines"
    METER_ASSERT_OPEN: Final = "accounts.assert_open_period"

    # Fixed SQL for the engine (variable queries go through the builder, R12)
    SQL_CUTOVER: Final = (
        "SELECT MIN(ENTRY_DATE) FROM ACC_JOURNAL_ENTRY WHERE COMPANY_ID = :company_id AND DOC_TYPE = :doc_type "
        "AND EFFECTIVE_END_DATE IS NULL"
    )
    METER_CUTOVER: Final = "accounts.cutover_date"
    SQL_LOCK_SERIES: Final = (
        "SELECT ID, PREFIX, NEXT_NUMBER, PADDING FROM ACC_NUMBER_SERIES "
        "WHERE COMPANY_ID = :company_id AND DOC_TYPE = :doc_type AND EFFECTIVE_END_DATE IS NULL FOR UPDATE"
    )
    SQL_LOCK_ITEM: Final = (
        "SELECT * FROM ACC_ITEM WHERE ID = :id AND COMPANY_ID = :company_id AND EFFECTIVE_END_DATE IS NULL FOR UPDATE"
    )
    SQL_BALANCE_CUSTOMER: Final = (
        "SELECT COALESCE(SUM(L.DEBIT - L.CREDIT), 0) FROM ACC_JOURNAL_LINE L "
        "JOIN ACC_JOURNAL_ENTRY E ON E.ID = L.ENTRY_ID "
        "WHERE L.COMPANY_ID = :company_id AND L.ACCOUNT_ID = :account_id AND L.CUSTOMER_ID = :party_id "
        "AND (CAST(:as_of AS DATE) IS NULL OR E.ENTRY_DATE <= CAST(:as_of AS DATE)) AND L.EFFECTIVE_END_DATE IS NULL"
    )
    SQL_BALANCE_VENDOR: Final = (
        "SELECT COALESCE(SUM(L.DEBIT - L.CREDIT), 0) FROM ACC_JOURNAL_LINE L "
        "JOIN ACC_JOURNAL_ENTRY E ON E.ID = L.ENTRY_ID "
        "WHERE L.COMPANY_ID = :company_id AND L.ACCOUNT_ID = :account_id AND L.VENDOR_ID = :party_id "
        "AND (CAST(:as_of AS DATE) IS NULL OR E.ENTRY_DATE <= CAST(:as_of AS DATE)) AND L.EFFECTIVE_END_DATE IS NULL"
    )
    ID_PREFIX: Final = "acc"


class ACC_ATTACH:
    """`src/app/api/accounts/attachments/` -- files kept with invoices, bills and vouchers (receipts, quotes,
    photos). Stored in the database as base64, so a server restart cannot lose them."""

    TAG: Final = "accounts-attachments"
    LIST_PATH: Final = "/attachments/{kind}/{doc_id}"
    ITEM_PATH: Final = "/attachments/{kind}/{doc_id}/{attachment_id}"
    KIND_INVOICE: Final = "invoices"
    KIND_BILL: Final = "bills"
    KIND_VOUCHER: Final = "vouchers"
    #: DOC_TYPE stored on the row, per URL kind.
    DOC_TYPES: Final = {KIND_INVOICE: "SALES_INVOICE", KIND_BILL: "PURCHASE_BILL", KIND_VOUCHER: "VOUCHER"}
    LABELS: Final = {KIND_INVOICE: "Invoice", KIND_BILL: "Bill", KIND_VOUCHER: "Voucher"}
    LABEL_DRAFT: Final = "draft"
    MAX_BYTES: Final = 300 * 1024
    MAX_FILES: Final = 10
    NAME_MAX: Final = 200
    NAME_FALLBACK: Final = "file"
    #: File signatures (magic numbers): a file is accepted by what its bytes are, not by its name.
    PDF_SIGNATURE: Final = b"%PDF-"
    PNG_SIGNATURE: Final = b"\x89PNG\r\n\x1a\n"
    JPEG_SIGNATURE: Final = b"\xff\xd8\xff"
    RIFF_SIGNATURE: Final = b"RIFF"
    WEBP_MARK: Final = b"WEBP"
    WEBP_MARK_AT: Final = slice(8, 12)
    MIME_PDF: Final = "application/pdf"
    MIME_PNG: Final = "image/png"
    MIME_JPEG: Final = "image/jpeg"
    MIME_WEBP: Final = "image/webp"
    #: RFC 6266 / 5987, so names in Arabic or with spaces survive the download.
    DISPOSITION: Final = "inline; filename*=UTF-8''{name}"
    HEADER_DISPOSITION: Final = "Content-Disposition"
    HEADER_CACHE: Final = "Cache-Control"
    CACHE_PRIVATE: Final = "private, max-age=3600"
    MSG_EMPTY: Final = "Choose a file to attach"
    MSG_TOO_BIG: Final = "Each file must be 300 KB or smaller"
    MSG_TYPE: Final = "Attach a PDF, JPG, PNG or WebP file"
    MSG_TOO_MANY: Final = "A document can have at most 10 files"
    MSG_DOC_NOT_FOUND: Final = "{label} not found"
    MSG_NOT_FOUND: Final = "File not found"
    TARGET: Final = "{label} {number}"
    DETAIL_ADDED: Final = "Attached {name}"
    DETAIL_REMOVED: Final = "Removed attachment {name}"
    METER_PARENT: Final = "accounts.attachments.parent"
    METER_DETECT: Final = "accounts.attachments.detect"
    METER_LIST: Final = "accounts.attachments.list"
    METER_ADD: Final = "accounts.attachments.add"
    METER_READ: Final = "accounts.attachments.read"
    METER_REMOVE: Final = "accounts.attachments.remove"


class ACC_SETUP:
    """`src/app/api/accounts/setup/` -- chart, parties, items, jobs, series, settings (ACCOUNTS_API 6, 9)."""

    TAG: Final = "accounts-setup"
    CHART_PATH: Final = "/chart"
    PARAM_AS_OF: Final = "asOf"
    CHART_BALANCES_PATH: Final = "/chart/balances"
    CHART_ITEM_PATH: Final = "/chart/{account_id}"
    CUSTOMERS_PATH: Final = "/customers"
    CUSTOMER_PATH: Final = "/customers/{party_id}"
    VENDORS_PATH: Final = "/vendors"
    VENDOR_PATH: Final = "/vendors/{party_id}"
    ITEMS_PATH: Final = "/items"
    ITEM_PATH: Final = "/items/{item_id}"
    ITEMS_TRANSLATE_PATH: Final = "/items/translate"
    JOBS_PATH: Final = "/jobs"
    JOB_PATH: Final = "/jobs/{job_id}"
    VEHICLES_PATH: Final = "/vehicles"
    VEHICLE_PATH: Final = "/vehicles/{vehicle_id}"
    #: Employees of the books' company, for the employee picker on expenses (Accountants cannot read /employees).
    EMPLOYEES_PATH: Final = "/employees"
    SERIES_PATH: Final = "/series"
    SERIES_ITEM_PATH: Final = "/series/{doc_type}"
    SETTINGS_PATH: Final = "/settings"
    #: The company as printed on documents; Accountants cannot read /companies, so Accounts serves it.
    COMPANY_PATH: Final = "/company"

    #: Print branding. A logo is stored as a data URL (a CLOB); 7M characters holds a 5 MB image in base64.
    LOGO_MAX: Final = 7_000_000
    LOGO_PATTERN: Final = r"^data:image/(png|jpeg|svg\+xml|webp);base64,[A-Za-z0-9+/=]+$"
    PRINT_HEADER_MAX: Final = 500
    PRINT_FOOTER_MAX: Final = 1000
    ACCENT_PATTERN: Final = r"^#[0-9a-fA-F]{6}$"
    #: Fields where an explicit null clears the stored value.
    CLEARABLE: Final = (
        "lock_date", "print_logo", "print_header", "print_footer", "print_accent", "print_bank_account_id"
    )  # fmt: skip
    MSG_PRINT_BANK_NOT_BANK: Final = "Choose a bank account to print on invoices"

    CODE_MAX: Final = 50
    REF_MAX: Final = 100
    ADDRESS_MAX: Final = 500
    UOM_MAX: Final = 20
    PREFIX_MAX: Final = 20
    TERMS_MAX: Final = 365
    MAX_DIGITS: Final = 18
    PLACES: Final = 3
    DEFAULT_UOM: Final = "pcs"
    PADDING_MIN: Final = 1
    PADDING_MAX: Final = 10
    MONTHS: Final = 12
    #: Arabic Unicode block (U+0600 to U+06FF): the Arabic item name must use it (spec 6.2).
    ARABIC_FROM: Final = "\u0600"
    ARABIC_TO: Final = "\u06ff"
    FIELD_NAME_AR: Final = "name_ar"
    MSG_ARABIC: Final = "Arabic name must be written in Arabic script"
    #: Names per translate call: a full item import page in one request, small enough for one LLM answer.
    TRANSLATE_MAX: Final = 100
    TRANSLATE_PROMPT: Final = (
        "You translate product and service names for a trading company in Kuwait into Modern Standard Arabic, "
        "as they would appear on an Arabic invoice. You receive a JSON list of English names. Return the same "
        "number of Arabic names, in the same order. Keep model numbers, codes, sizes, units and Latin brand "
        "names exactly as written. Use the usual trade term rather than a word-for-word translation. Return "
        "only the names, with no notes or transliteration in brackets."
    )
    LANG_EN: Final = "en"
    LANG_AR: Final = "ar"
    MSG_TRANSLATE_INCOMPLETE: Final = "The translation came back incomplete. Try again, or type the Arabic name."
    MSG_BUCKETS: Final = "Ageing buckets must be increasing day counts, e.g. 30, 60, 90"
    KIND_CUSTOMER: Final = "CUSTOMER"
    KIND_VENDOR: Final = "VENDOR"

    MSG_CODE_REQUIRED: Final = "{label} code is required"
    MSG_CODE_USED: Final = '{label} code "{code}" is already in use'
    MSG_NAME_REQUIRED: Final = "{label} name is required"
    MSG_NOT_FOUND: Final = "{label} not found"
    MSG_PARENT_NOT_FOUND: Final = "Parent group not found"
    MSG_PARENT_NOT_GROUP: Final = '"{name}" is not a group'
    MSG_PARENT_TYPE: Final = "A {type} account must sit under a {type} group"
    MSG_PARENT_CYCLE: Final = "An account cannot be moved under itself"
    MSG_SYSTEM_TYPE: Final = "The type of a system account cannot change"
    MSG_GROUP_SWITCH: Final = (
        "This account already has postings or sub-accounts, so it cannot switch between group and ledger"
    )
    MSG_SYSTEM_INACTIVE: Final = "System accounts cannot be deactivated"
    MSG_SYSTEM_DELETE: Final = "System accounts cannot be deleted"
    MSG_HAS_CHILDREN: Final = "Move or delete its sub-accounts first"
    MSG_HAS_POSTINGS: Final = "This account has postings. Deactivate it instead."
    MSG_KIND_CHANGE: Final = "This item has stock movements, so it cannot change between stock and service"
    MSG_PREFIX_USED: Final = 'Prefix "{prefix}" is already used by another series'
    MSG_SERIES_BACKWARDS: Final = "Next number cannot go below {value}; that would reuse existing numbers"
    MSG_CUSTOMER_NOT_FOUND: Final = "Customer not found"
    LABEL_ACCOUNT: Final = "Account"
    LABEL_CUSTOMER: Final = "Customer"
    LABEL_VENDOR: Final = "Vendor"
    LABEL_ITEM: Final = "Item"
    LABEL_JOB: Final = "Job"
    LABEL_VEHICLE: Final = "Vehicle"
    LABEL_EMPLOYEE: Final = "Employee"
    LABEL_SERIES: Final = "Series"
    TARGET_ACCOUNT: Final = "Account {code} {name}"
    TARGET_PARTY: Final = "{label} {code} {name}"
    TARGET_ITEM: Final = "Item {code} {name}"
    TARGET_JOB: Final = "Job {code}"
    TARGET_VEHICLE: Final = "Vehicle {code}"
    TARGET_SERIES: Final = "Number series {label}"
    TARGET_SETTINGS: Final = "Accounts settings"
    DETAIL_SERIES: Final = "{prefix} next {next}"
    NARRATION_OPENING_PARTY: Final = "Opening balance: {name}"
    NARRATION_OPENING_STOCK: Final = "Opening stock: {code}"
    PARTY_NAME_OPENING_STOCK: Final = "Opening stock"
    SOURCE_OPENING: Final = "opening-{id}"

    SQL_BALANCES: Final = (
        "SELECT L.ACCOUNT_ID AS ACCOUNT_ID, SUM(L.DEBIT - L.CREDIT) AS BALANCE FROM ACC_JOURNAL_LINE L "
        "JOIN ACC_JOURNAL_ENTRY E ON E.ID = L.ENTRY_ID WHERE L.COMPANY_ID = :company_id "
        "AND (CAST(:as_of AS DATE) IS NULL OR E.ENTRY_DATE <= CAST(:as_of AS DATE)) "
        "AND L.EFFECTIVE_END_DATE IS NULL GROUP BY L.ACCOUNT_ID"
    )
    SQL_PARTY_BALANCES_CUSTOMER: Final = (
        "SELECT L.CUSTOMER_ID AS PARTY_ID, SUM(L.DEBIT - L.CREDIT) AS BALANCE FROM ACC_JOURNAL_LINE L "
        "WHERE L.COMPANY_ID = :company_id AND L.ACCOUNT_ID = :account_id AND L.CUSTOMER_ID IS NOT NULL "
        "AND L.EFFECTIVE_END_DATE IS NULL GROUP BY L.CUSTOMER_ID"
    )
    SQL_PARTY_BALANCES_VENDOR: Final = (
        "SELECT L.VENDOR_ID AS PARTY_ID, SUM(L.DEBIT - L.CREDIT) AS BALANCE FROM ACC_JOURNAL_LINE L "
        "WHERE L.COMPANY_ID = :company_id AND L.ACCOUNT_ID = :account_id AND L.VENDOR_ID IS NOT NULL "
        "AND L.EFFECTIVE_END_DATE IS NULL GROUP BY L.VENDOR_ID"
    )

    METER_CHART_LIST: Final = "accounts.chart.list"
    METER_CHART_BALANCES: Final = "accounts.chart.balances"
    METER_CHART_CREATE: Final = "accounts.chart.create"
    METER_CHART_UPDATE: Final = "accounts.chart.update"
    METER_CHART_DELETE: Final = "accounts.chart.delete"
    METER_PARTY_LIST: Final = "accounts.party.list"
    METER_PARTY_GET: Final = "accounts.party.get"
    METER_PARTY_CREATE: Final = "accounts.party.create"
    METER_PARTY_UPDATE: Final = "accounts.party.update"
    METER_PARTY_OPENING: Final = "accounts.party.opening"
    METER_ITEM_LIST: Final = "accounts.item.list"
    METER_ITEM_CREATE: Final = "accounts.item.create"
    METER_ITEM_UPDATE: Final = "accounts.item.update"
    METER_ITEM_REORDER: Final = "accounts.item.reorder_values"
    METER_ITEM_TRANSLATE: Final = "accounts.item.translate"
    METER_ITEM_TRANSLATE_LLM: Final = "accounts.item.translate_llm"
    METER_JOB_LIST: Final = "accounts.job.list"
    METER_JOB_SAVE: Final = "accounts.job.save"
    METER_VEHICLE_LIST: Final = "accounts.vehicle.list"
    METER_VEHICLE_SAVE: Final = "accounts.vehicle.save"
    METER_EMPLOYEE_LIST: Final = "accounts.employee.list"
    METER_SERIES_LIST: Final = "accounts.series.list"
    METER_SERIES_UPDATE: Final = "accounts.series.update"
    METER_SETTINGS_GET: Final = "accounts.settings.get"
    METER_COMPANY_GET: Final = "accounts.company.get"
    METER_SETTINGS_UPDATE: Final = "accounts.settings.update"
    METER_UNIQUE: Final = "accounts.unique_code"
    METER_PARENT: Final = "accounts.validate_parent"
    METER_BALANCES_SQL: Final = "accounts.balances_sql"


# ── ACC_SALES begin ──
QuotationSetStatusName = Literal["DRAFT", "SENT", "ACCEPTED", "REJECTED"]
#: ACC_RENUMBER.SERIES: the series an Admin may renumber.
RenumberSeriesName = Literal["JOURNAL", "BANK_PAYMENT", "CASH_PAYMENT", "BANK_RECEIPT", "CASH_RECEIPT"]
PayMethodName = Literal["CASH", "BANK"]


class ACC_SALES:
    """`src/app/api/accounts/sales/` -- quotations, invoices, delivery notes, credit notes, receipts (spec 6.4-6.8)."""

    TAG: Final = "accounts-sales"
    QUOTATIONS_PATH: Final = "/quotations"
    QUOTATION_PATH: Final = "/quotations/{quotation_id}"
    QUOTATION_STATUS_PATH: Final = "/quotations/{quotation_id}/status"
    QUOTATION_CONVERT_PATH: Final = "/quotations/{quotation_id}/convert"
    INVOICES_PATH: Final = "/invoices"
    INVOICE_PATH: Final = "/invoices/{invoice_id}"
    INVOICE_POST_PATH: Final = "/invoices/{invoice_id}/post"
    INVOICE_CANCEL_PATH: Final = "/invoices/{invoice_id}/cancel"
    INVOICE_REMAINING_PATH: Final = "/invoices/{invoice_id}/delivery-remaining"
    OPEN_INVOICES_PATH: Final = "/customers/{customer_id}/open-invoices"
    DELIVERY_NOTES_PATH: Final = "/delivery-notes"
    DELIVERY_NOTE_PATH: Final = "/delivery-notes/{note_id}"
    CREDIT_NOTES_PATH: Final = "/credit-notes"
    CREDIT_NOTE_PATH: Final = "/credit-notes/{note_id}"
    CREDIT_NOTE_CANCEL_PATH: Final = "/credit-notes/{note_id}/cancel"
    RECEIPTS_PATH: Final = "/receipts"
    RECEIPT_PATH: Final = "/receipts/{receipt_id}"
    RECEIPT_CANCEL_PATH: Final = "/receipts/{receipt_id}/cancel"

    # Query string names
    Q_CUSTOMER_ID: Final = "customerId"
    Q_INVOICE_ID: Final = "invoiceId"
    Q_JOB_ID: Final = "jobId"
    Q_FROM: Final = "from"
    Q_TO: Final = "to"
    Q_POST: Final = "post"
    Q_PROFORMA: Final = "proforma"

    REF_MAX: Final = 200
    NOTES_MAX: Final = 1000
    ADDRESS_MAX: Final = 500
    REASON_MAX: Final = 500
    PARTY_TEXT_MAX: Final = 200
    DOC_TITLE_MAX: Final = 300
    PAYMENT_TERMS_MAX: Final = 300
    GENERAL_NOTE_MAX: Final = 2000
    MAX_DIGITS: Final = 18
    PLACES: Final = 3
    QTY_FORMAT: Final = "f"
    QT_CONVERTED: Final = "CONVERTED"
    QT_REJECTED: Final = "REJECTED"
    QT_ACCEPTED: Final = "ACCEPTED"
    DRAFT_INVOICE_NUMBER: Final = "Draft"

    LABEL_QUOTATION: Final = "Quotation"
    LABEL_INVOICE: Final = "Invoice"
    LABEL_DELIVERY: Final = "Delivery note"
    LABEL_CREDIT_NOTE: Final = "Credit note"
    LABEL_RECEIPT: Final = "Receipt"
    MSG_NOT_FOUND: Final = "{label} not found"

    # Messages (reference wording: the frontend mock)
    MSG_CUSTOMER_INACTIVE: Final = "{name} is inactive"
    MSG_VALID_UNTIL: Final = "Valid-until cannot be before the quotation date"
    MSG_DUE_DATE: Final = "Due date cannot be before the invoice date"
    MSG_QT_CONVERTED_EDIT: Final = "A converted quotation cannot be edited"
    MSG_QT_CONVERTED: Final = "This quotation has already been converted"
    MSG_QT_REJECTED: Final = "A rejected quotation cannot be invoiced"
    MSG_INV_EDIT: Final = "Only draft invoices can be edited. Cancel a posted invoice and create a new one."
    MSG_INV_POST: Final = "Only draft invoices can be posted"
    MSG_PROFORMA_POST: Final = "A proforma invoice is not posted. Save it, then convert it to an invoice."
    MSG_INV_DELETE: Final = "Only drafts can be deleted. Cancel a posted invoice instead."
    MSG_INV_CANCEL: Final = "Only posted invoices can be cancelled"
    MSG_HAS_PAYMENTS: Final = "This invoice has payments or credit notes against it. Cancel those first."
    MSG_HAS_CREDIT_NOTES: Final = "Cancel the credit notes linked to this invoice first"
    MSG_REASON: Final = "Give a reason for cancelling"
    MSG_INV_TOTAL: Final = "An invoice total must be more than zero"
    MSG_DISCOUNT_OVER: Final = "The discount cannot be more than the total of the lines"
    MSG_DN_ONLY_POSTED: Final = "Delivery notes can only be made from posted invoices"
    MSG_DN_NO_QTY: Final = "Enter a quantity to deliver for at least one item"
    MSG_DN_NOT_ON_INVOICE: Final = "That item is not on the invoice"
    MSG_DN_OVER: Final = "{code}: only {left} {uom} left to deliver"
    MSG_CN_OTHER_CUSTOMER: Final = "That invoice belongs to another customer"
    MSG_CN_ONLY_POSTED: Final = "Credit notes can only be raised against posted invoices"
    MSG_CN_NOT_ON_INVOICE: Final = "{code} is not on invoice {number}"
    MSG_CN_OVER: Final = "{code}: only {left} {uom} can still be returned on {number}"
    MSG_CN_TOTAL: Final = "A credit note total must be more than zero"
    MSG_CN_CANCEL: Final = "Only posted credit notes can be cancelled"
    MSG_RC_AMOUNT: Final = "Amount must be more than zero"
    MSG_RC_CASH: Final = "Choose a cash account"
    MSG_RC_BANK: Final = "Choose a bank account"
    MSG_RC_OVER_AMOUNT: Final = "Allocated {allocated} is more than the amount received"
    MSG_RC_OTHER_CUSTOMER: Final = "{number} belongs to another customer"
    MSG_RC_NOT_POSTED: Final = "{number} is not a posted invoice"
    MSG_RC_OUTSTANDING: Final = "{number}: only {balance} is outstanding"
    MSG_RC_CANCEL: Final = "Only posted receipts can be cancelled"
    MSG_RECONCILED: Final = "This receipt is reconciled with a bank statement. Un-reconcile it first."

    # Activity log
    TARGET_QUOTATION: Final = "Quotation {number}"
    TARGET_INVOICE: Final = "Invoice {number}"
    TARGET_DRAFT_INVOICE: Final = "Draft sales invoice"
    TARGET_PROFORMA: Final = "Proforma invoice {number}"
    DETAIL_FROM_PROFORMA: Final = "{details}, from proforma {number}"
    #: Payment status shown for an unconverted proforma (also accepted as a list filter).
    PROFORMA_STATUS: Final = "PROFORMA"
    TARGET_DRAFT_FROM: Final = "Draft invoice from {number}"
    TARGET_PROFORMA_FROM: Final = "Proforma invoice {proforma} from {number}"
    TARGET_DELIVERY: Final = "Delivery note {number}"
    TARGET_CREDIT_NOTE: Final = "Credit note {number}"
    TARGET_RECEIPT: Final = "Receipt {number}"
    DETAIL_TOTAL: Final = "{total}"
    DETAIL_PARTY_TOTAL: Final = "{party}, {total}"
    DETAIL_MARKED: Final = "Marked {status}"
    DETAIL_DELIVERY_FOR: Final = "for {number}"

    # Journal and stock
    NARRATION_INVOICE: Final = "Sales invoice to {name}"
    NARRATION_RETURN: Final = "Sales return from {name}"
    NARRATION_RECEIPT: Final = "Receipt from {name}"
    NARRATION_RECEIPT_REF: Final = "Receipt from {name} ({reference})"
    MEMO_COGS: Final = "Cost of goods sold"
    MEMO_DISCOUNT: Final = "Discount"
    MEMO_RESTOCK: Final = "Returned to stock"
    NUMBER_CANCELLED: Final = "{number} (cancelled)"

    # Fixed SQL (variable queries go through the builder, R12)
    SQL_LOCK_INVOICE: Final = (
        "SELECT ID FROM ACC_SALES_INVOICE WHERE ID = :id AND COMPANY_ID = :company_id "
        "AND EFFECTIVE_END_DATE IS NULL FOR UPDATE"
    )
    SQL_LOCK_CREDIT_NOTE: Final = (
        "SELECT ID FROM ACC_CREDIT_NOTE WHERE ID = :id AND COMPANY_ID = :company_id "
        "AND EFFECTIVE_END_DATE IS NULL FOR UPDATE"
    )
    SQL_LOCK_RECEIPT: Final = (
        "SELECT ID FROM ACC_RECEIPT WHERE ID = :id AND COMPANY_ID = :company_id "
        "AND EFFECTIVE_END_DATE IS NULL FOR UPDATE"
    )
    SQL_DELIVERED: Final = (
        "SELECT L.ITEM_ID AS ITEM_ID, SUM(L.QTY) AS QTY FROM ACC_DELIVERY_NOTE_LINE L "
        "JOIN ACC_DELIVERY_NOTE N ON N.ID = L.DELIVERY_NOTE_ID "
        "WHERE N.COMPANY_ID = :company_id AND N.INVOICE_ID = :invoice_id "
        "AND L.EFFECTIVE_END_DATE IS NULL AND N.EFFECTIVE_END_DATE IS NULL GROUP BY L.ITEM_ID"
    )
    SQL_RETURNED: Final = (
        "SELECT L.ITEM_ID AS ITEM_ID, SUM(L.QTY) AS QTY FROM ACC_CREDIT_NOTE_LINE L "
        "JOIN ACC_CREDIT_NOTE N ON N.ID = L.CREDIT_NOTE_ID "
        "WHERE N.COMPANY_ID = :company_id AND N.INVOICE_ID = :invoice_id AND N.STATUS = :status "
        "AND L.EFFECTIVE_END_DATE IS NULL AND N.EFFECTIVE_END_DATE IS NULL GROUP BY L.ITEM_ID"
    )
    SQL_RECONCILED: Final = (
        "SELECT 1 FROM ACC_JOURNAL_LINE L JOIN ACC_JOURNAL_ENTRY E ON E.ID = L.ENTRY_ID "
        "WHERE L.COMPANY_ID = :company_id AND E.SOURCE_ID = :source_id AND L.ACCOUNT_ID = :account_id "
        "AND L.CLEARED_ON IS NOT NULL AND L.EFFECTIVE_END_DATE IS NULL AND E.EFFECTIVE_END_DATE IS NULL "
        "FETCH FIRST 1 ROWS ONLY"
    )

    # Metering
    METER_QT_LIST: Final = "accounts.sales.quotation_list"
    METER_QT_GET: Final = "accounts.sales.quotation_get"
    METER_QT_CREATE: Final = "accounts.sales.quotation_create"
    METER_QT_UPDATE: Final = "accounts.sales.quotation_update"
    METER_QT_STATUS: Final = "accounts.sales.quotation_status"
    METER_QT_CONVERT: Final = "accounts.sales.quotation_convert"
    METER_QT_OUT: Final = "accounts.sales.quotation_out"
    METER_INV_LIST: Final = "accounts.sales.invoice_list"
    METER_INV_GET: Final = "accounts.sales.invoice_get"
    METER_INV_CREATE: Final = "accounts.sales.invoice_create"
    METER_INV_UPDATE: Final = "accounts.sales.invoice_update"
    METER_INV_POST: Final = "accounts.sales.invoice_post"
    METER_INV_DELETE: Final = "accounts.sales.invoice_delete"
    METER_INV_CANCEL: Final = "accounts.sales.invoice_cancel"
    METER_INV_OPEN: Final = "accounts.sales.invoice_open"
    METER_INV_REMAINING: Final = "accounts.sales.invoice_remaining"
    METER_INV_VIEWS: Final = "accounts.sales.invoice_views"
    METER_INV_VALIDATE: Final = "accounts.sales.invoice_validate"
    METER_INV_DRAFT: Final = "accounts.sales.invoice_draft"
    METER_INV_POSTING: Final = "accounts.sales.invoice_posting"
    METER_DN_LIST: Final = "accounts.sales.delivery_list"
    METER_DN_GET: Final = "accounts.sales.delivery_get"
    METER_DN_CREATE: Final = "accounts.sales.delivery_create"
    METER_DN_OUT: Final = "accounts.sales.delivery_out"
    METER_DN_DELIVERED: Final = "accounts.sales.delivery_delivered"
    METER_CN_LIST: Final = "accounts.sales.credit_note_list"
    METER_CN_GET: Final = "accounts.sales.credit_note_get"
    METER_CN_CREATE: Final = "accounts.sales.credit_note_create"
    METER_CN_CANCEL: Final = "accounts.sales.credit_note_cancel"
    METER_CN_OUT: Final = "accounts.sales.credit_note_out"
    METER_CN_RETURNED: Final = "accounts.sales.credit_note_returned"
    METER_RC_LIST: Final = "accounts.sales.receipt_list"
    METER_RC_GET: Final = "accounts.sales.receipt_get"
    METER_RC_CREATE: Final = "accounts.sales.receipt_create"
    METER_RC_CANCEL: Final = "accounts.sales.receipt_cancel"
    METER_RC_OUT: Final = "accounts.sales.receipt_out"
    METER_RC_RESOLVE: Final = "accounts.sales.receipt_resolve"
    METER_RC_RECONCILED: Final = "accounts.sales.receipt_reconciled"
    METER_CUSTOMER: Final = "accounts.sales.customer"
    METER_BUILD_LINES: Final = "accounts.sales.build_lines"
    METER_SAVE_LINES: Final = "accounts.sales.save_lines"
    METER_LOAD_LINES: Final = "accounts.sales.load_lines"
    METER_LOCK: Final = "accounts.sales.lock"
    METER_LOCK_ITEMS: Final = "accounts.sales.lock_items"
    METER_LOG: Final = "accounts.sales.log"


# ── ACC_SALES end ──


# ── ACC_PURCHASES begin ──
class ACC_PURCHASES:
    """`src/app/api/accounts/purchases/` -- bills, purchase returns, vendor payments (ACCOUNTS_API 7)."""

    TAG: Final = "accounts-purchases"
    BILLS_PATH: Final = "/bills"
    BILL_PATH: Final = "/bills/{bill_id}"
    BILL_POST_PATH: Final = "/bills/{bill_id}/post"
    BILL_CANCEL_PATH: Final = "/bills/{bill_id}/cancel"
    OPEN_BILLS_PATH: Final = "/vendors/{vendor_id}/open-bills"
    RETURNS_PATH: Final = "/purchase-returns"
    RETURN_PATH: Final = "/purchase-returns/{return_id}"
    RETURN_CANCEL_PATH: Final = "/purchase-returns/{return_id}/cancel"
    PAYMENTS_PATH: Final = "/vendor-payments"
    PAYMENT_PATH: Final = "/vendor-payments/{payment_id}"
    PAYMENT_CANCEL_PATH: Final = "/vendor-payments/{payment_id}/cancel"
    ORDERS_PATH: Final = "/purchase-orders"
    ORDER_PATH: Final = "/purchase-orders/{order_id}"
    ORDER_STATUS_PATH: Final = "/purchase-orders/{order_id}/status"
    ORDER_CANCEL_PATH: Final = "/purchase-orders/{order_id}/cancel"
    ORDER_CONVERT_PATH: Final = "/purchase-orders/{order_id}/convert"
    ALIAS_FROM: Final = "from"
    ALIAS_TO: Final = "to"
    QUERY_POST: Final = "post"

    REF_MAX: Final = 200
    VENDOR_REF_MAX: Final = 100
    NOTES_MAX: Final = 1000
    DESCRIPTION_MAX: Final = 300
    REASON_MAX: Final = 500
    MAX_DIGITS: Final = 18
    PLACES: Final = 3

    LABEL_BILL: Final = "Bill"
    LABEL_RETURN: Final = "Purchase return"
    LABEL_PAYMENT: Final = "Payment"
    TARGET_BILL: Final = "Bill {number}"
    TARGET_BILL_DRAFT: Final = "Draft purchase bill"
    TARGET_RETURN: Final = "Purchase return {number}"
    TARGET_PAYMENT: Final = "Payment {number}"
    DETAIL_AMOUNT: Final = "{vendor}, {amount} KWD"
    DETAIL_TOTAL: Final = "{amount} KWD"
    NARRATION_BILL: Final = "Purchase bill from {vendor}"
    NARRATION_BILL_REF: Final = "Purchase bill from {vendor} ({ref})"
    NARRATION_RETURN: Final = "Purchase return to {vendor}"
    NARRATION_PAYMENT: Final = "Payment to {vendor}"
    NARRATION_PAYMENT_REF: Final = "Payment to {vendor} ({ref})"
    MEMO_GOODS_RECEIVED: Final = "Goods received"
    MEMO_RETURNED: Final = "Returned to vendor"
    MEMO_PRICE_DIFF: Final = "Return price differs from cost"
    NUMBER_CANCELLED: Final = "{number} (cancelled)"
    NO_NUMBER: Final = "Draft"
    ADDRESS_MAX: Final = 500

    # Purchase orders (no ledger posting; converted into a draft bill)
    PO_SENT: Final = "SENT"
    PO_CONVERTED: Final = "CONVERTED"
    PO_CANCELLED: Final = "CANCELLED"
    LABEL_ORDER: Final = "Purchase order"
    TARGET_ORDER: Final = "Purchase order {number}"
    TARGET_BILL_FROM_ORDER: Final = "Draft bill from purchase order {number}"
    DETAIL_MARKED: Final = "Marked {status}"
    MSG_PO_EXPECTED_BEFORE: Final = "Expected date cannot be before the order date"
    MSG_PO_LOCKED: Final = "This purchase order has been {status} and can no longer be changed"
    METER_PO_LIST: Final = "accounts.purchase_order.list"
    METER_PO_GET: Final = "accounts.purchase_order.get"
    METER_PO_OUT: Final = "accounts.purchase_order.out"
    METER_PO_CREATE: Final = "accounts.purchase_order.create"
    METER_PO_UPDATE: Final = "accounts.purchase_order.update"
    METER_PO_STATUS: Final = "accounts.purchase_order.status"
    METER_PO_CANCEL: Final = "accounts.purchase_order.cancel"
    METER_PO_CONVERT: Final = "accounts.purchase_order.convert"
    METER_PO_CONTENT: Final = "accounts.purchase_order.content"
    METER_DRAFT_BILL: Final = "accounts.bill.insert_draft"

    MSG_VENDOR_INACTIVE: Final = "{name} is inactive"
    MSG_DUE_BEFORE: Final = "Due date cannot be before the bill date"
    MSG_NEED_LINES: Final = "Add at least one item or expense line"
    MSG_EXPENSE_TARGET: Final = 'Expense line {n}: "{name}" cannot take a bill expense'
    MSG_EXPENSE_AMOUNT: Final = "Expense line {n}: amount must be more than zero"
    MSG_EXPENSE_DESCRIPTION: Final = "Expense line {n}: add a description"
    MSG_BILL_TOTAL: Final = "A bill total must be more than zero"
    MSG_BILL_DUPLICATE: Final = "Vendor invoice {ref} from {vendor} is already entered as {number}"
    MSG_BILL_NOT_FOUND: Final = "Bill not found"
    MSG_BILL_EDIT: Final = "Only draft bills can be edited. Cancel a posted bill and enter it again."
    MSG_BILL_POST: Final = "Only draft bills can be posted"
    MSG_BILL_DELETE: Final = "Only drafts can be deleted. Cancel a posted bill instead."
    MSG_BILL_CANCEL: Final = "Only posted bills can be cancelled"
    MSG_BILL_PAID: Final = "This bill has payments or returns against it. Cancel those first."
    MSG_BILL_RETURNS: Final = "Cancel the purchase returns linked to this bill first"
    MSG_REASON: Final = "Give a reason for cancelling"
    MSG_RETURN_NOT_FOUND: Final = "Purchase return not found"
    MSG_RETURN_OTHER_VENDOR: Final = "That bill belongs to another vendor"
    MSG_RETURN_NOT_POSTED: Final = "Returns can only be made against posted bills"
    MSG_RETURN_NOT_ON_BILL: Final = "{code} is not on bill {number}"
    MSG_RETURN_TOO_MUCH: Final = "{code}: only {left} {uom} can still be returned on {number}"
    MSG_RETURN_TOTAL: Final = "A return total must be more than zero"
    MSG_RETURN_CANCEL: Final = "Only posted returns can be cancelled"
    MSG_PAYMENT_NOT_FOUND: Final = "Payment not found"
    MSG_PAYMENT_AMOUNT: Final = "Amount must be more than zero"
    MSG_PAYMENT_CASH: Final = "Choose a cash account"
    MSG_PAYMENT_BANK: Final = "Choose a bank account"
    MSG_PAYMENT_OVER: Final = "Allocated {allocated} KWD is more than the amount paid"
    MSG_PAYMENT_OTHER_VENDOR: Final = "{number} belongs to another vendor"
    MSG_PAYMENT_NOT_POSTED: Final = "{number} is not a posted bill"
    MSG_PAYMENT_OUTSTANDING: Final = "{number}: only {balance} KWD is outstanding"
    MSG_PAYMENT_CANCEL: Final = "Only posted payments can be cancelled"
    MSG_RECONCILED: Final = "This payment is reconciled with a bank statement. Un-reconcile it first."

    METER_LIST_BILLS: Final = "accounts.bill.list"
    METER_GET_BILL: Final = "accounts.bill.get"
    METER_CREATE_BILL: Final = "accounts.bill.create"
    METER_UPDATE_BILL: Final = "accounts.bill.update"
    METER_POST_BILL: Final = "accounts.bill.post"
    METER_DELETE_BILL: Final = "accounts.bill.delete"
    METER_CANCEL_BILL: Final = "accounts.bill.cancel"
    METER_OPEN_BILLS: Final = "accounts.bill.open"
    METER_BILL_FX: Final = "accounts.purchases.bill_fx"
    METER_BILL_CONTENT: Final = "accounts.bill.content"
    METER_BILL_LINES: Final = "accounts.bill.lines"
    METER_BILL_EXPENSES: Final = "accounts.bill.expenses"
    METER_BILL_OUT: Final = "accounts.bill.out"
    METER_BILL_LOAD: Final = "accounts.bill.load"
    METER_BILL_POSTING: Final = "accounts.bill.posting"
    METER_BILL_SAVE: Final = "accounts.bill.save"
    METER_ITEM_LINES: Final = "accounts.purchase.item_lines"
    METER_LIST_RETURNS: Final = "accounts.purchase_return.list"
    METER_GET_RETURN: Final = "accounts.purchase_return.get"
    METER_CREATE_RETURN: Final = "accounts.purchase_return.create"
    METER_CANCEL_RETURN: Final = "accounts.purchase_return.cancel"
    METER_RETURN_OUT: Final = "accounts.purchase_return.out"
    METER_LIST_PAYMENTS: Final = "accounts.vendor_payment.list"
    METER_GET_PAYMENT: Final = "accounts.vendor_payment.get"
    METER_CREATE_PAYMENT: Final = "accounts.vendor_payment.create"
    METER_CANCEL_PAYMENT: Final = "accounts.vendor_payment.cancel"
    METER_PAYMENT_OUT: Final = "accounts.vendor_payment.out"
    METER_ALLOCATIONS: Final = "accounts.vendor_payment.allocations"
    METER_LOG: Final = "accounts.purchases.log"
    METER_VENDOR: Final = "accounts.purchases.vendor"
    METER_ASSERT_CANCEL: Final = "accounts.purchases.assert_cancel"
    METER_LOCK: Final = "accounts.purchases.lock"
    SQL_LOCK_BILL: Final = (
        "SELECT ID FROM ACC_PURCHASE_BILL WHERE ID = :id AND COMPANY_ID = :company_id "
        "AND EFFECTIVE_END_DATE IS NULL FOR UPDATE"
    )
    SQL_LOCK_RETURN: Final = (
        "SELECT ID FROM ACC_PURCHASE_RETURN WHERE ID = :id AND COMPANY_ID = :company_id "
        "AND EFFECTIVE_END_DATE IS NULL FOR UPDATE"
    )
    SQL_LOCK_PAYMENT: Final = (
        "SELECT ID FROM ACC_VENDOR_PAYMENT WHERE ID = :id AND COMPANY_ID = :company_id "
        "AND EFFECTIVE_END_DATE IS NULL FOR UPDATE"
    )


PurchasePayMethodName = Literal["CASH", "BANK"]
#: Statuses a user may set on a purchase order (CONVERTED and CANCELLED come from their own actions).
PurchaseOrderSetStatusName = Literal["DRAFT", "SENT"]


# ── ACC_PURCHASES end ──


# ── ACC_BANKING begin ──
VoucherKindName = Literal["JOURNAL", "CONTRA", "MONEY_IN", "MONEY_OUT"]
MoneyKindName = Literal["MONEY_IN", "MONEY_OUT"]
CreditSourceName = Literal["RECEIPT", "CREDIT_NOTE", "PAYMENT", "PURCHASE_RETURN"]


class ACC_BANKING:
    """`src/app/api/accounts/banking/` -- bank accounts, vouchers, reconciliation (ACCOUNTS_API 8.1 - 8.3)."""

    TAG: Final = "accounts-banking"
    BANK_ACCOUNTS_PATH: Final = "/bank-accounts"
    RECONCILIATION_PATH: Final = "/bank-accounts/{account_id}/reconciliation"
    RECONCILIATION_LINES_PATH: Final = "/bank-accounts/{account_id}/reconciliation/lines"
    VOUCHERS_PATH: Final = "/vouchers"
    VOUCHER_PATH: Final = "/vouchers/{voucher_id}"
    VOUCHER_CANCEL_PATH: Final = "/vouchers/{voucher_id}/cancel"
    VOUCHER_MONEY_PATH: Final = "/vouchers/money"
    VOUCHER_CONTRA_PATH: Final = "/vouchers/contra"
    VOUCHER_JOURNAL_PATH: Final = "/vouchers/journal"
    PARAM_FROM: Final = "from"
    PARAM_TO: Final = "to"
    PARAM_STATEMENT_DATE: Final = "statementDate"
    PARAM_ACCOUNT_ID: Final = "accountId"

    KIND_JOURNAL: Final = "JOURNAL"
    KIND_CONTRA: Final = "CONTRA"
    KIND_MONEY_IN: Final = "MONEY_IN"
    KIND_MONEY_OUT: Final = "MONEY_OUT"
    ACCOUNT_MIN: Final = 2
    NARRATION_MIN: Final = 3
    NARRATION_MAX: Final = 500
    BANK_NAME_MAX: Final = 200
    REF_MAX: Final = 100
    MAX_DIGITS: Final = 18
    PLACES: Final = 3
    LABEL_ACCOUNT: Final = "Account"
    LABEL_OTHER: Final = "Other account"
    LABEL_FROM: Final = "From"
    LABEL_TO: Final = "To"
    LABEL_LINE: Final = "Line {n}"

    TARGET_VOUCHER: Final = "Voucher {number}"
    DETAILS_VOUCHER: Final = "{narration}, {total}"
    TARGET_BANK_ACCOUNT: Final = "Bank account {code} {name}"
    TARGET_RECONCILIATION: Final = "Reconciliation {code} {name}"
    DETAILS_TICKED: Final = "{count} line(s) cleared on {date}"
    DETAILS_UNTICKED: Final = "{count} line(s) un-cleared"
    NARRATION_OPENING: Final = "Opening balance: {name}"
    NARRATION_TRANSFER: Final = "Transfer from {source} to {target}"

    MSG_ACCOUNT_NOT_FOUND: Final = "Account not found"
    MSG_VOUCHER_NOT_FOUND: Final = "Voucher not found"
    MSG_GROUP: Final = '{label}: "{name}" is a group; choose one of its accounts'
    MSG_INACTIVE: Final = '{label}: "{name}" is inactive'
    MSG_DOCUMENT_ONLY: Final = (
        '{label}: "{name}" changes only through invoices, bills, receipts, payments and stock documents'
    )
    MSG_NOT_MONEY: Final = "Choose a cash or bank account"
    MSG_COUNTER_MONEY: Final = "For a move between cash and bank accounts, use a transfer"
    MSG_AMOUNT: Final = "Amount must be more than zero"
    MSG_MONEY_NARRATION: Final = "Describe what the money is for"
    MSG_TRANSFER_KIND: Final = "A transfer is between cash and bank accounts"
    MSG_SAME_ACCOUNT: Final = "Choose two different accounts"
    MSG_JOURNAL_NARRATION: Final = "Add a narration explaining the entry"
    MSG_JOURNAL_LINES: Final = "A journal needs at least two lines"
    MSG_LINE_JOB: Final = "{label}: job not found"
    MSG_LINE_NEGATIVE: Final = "{label}: debit and credit cannot be negative"
    MSG_JOURNAL_UNBALANCED: Final = "Debits {debit} and credits {credit} must be equal"
    MSG_ONLY_POSTED: Final = "Only posted vouchers can be cancelled"
    MSG_REASON: Final = "Give a reason for cancelling"
    MSG_RECONCILED: Final = "This is reconciled with a bank statement. Un-reconcile it first."
    MSG_CODE_USED: Final = 'Account code "{code}" is already in use'
    MSG_NAME_REQUIRED: Final = "Account name is required"
    MSG_BANK_DETAILS: Final = "Bank name and account number are required"
    MSG_BANK_ONLY: Final = "Reconciliation is for bank accounts"
    MSG_NOT_ON_ACCOUNT: Final = "That line is not on this account"
    MSG_AFTER_STATEMENT: Final = "{number} is dated after the statement"

    METER_ACCOUNTS: Final = "accounts.banking.accounts"
    METER_CREATE_ACCOUNT: Final = "accounts.banking.create_account"
    METER_OPENING: Final = "accounts.banking.opening"
    METER_UNIQUE: Final = "accounts.banking.unique_code"
    METER_LIST: Final = "accounts.vouchers.list"
    METER_GET: Final = "accounts.vouchers.get"
    METER_MONEY: Final = "accounts.vouchers.money"
    METER_CONTRA: Final = "accounts.vouchers.contra"
    METER_JOURNAL: Final = "accounts.vouchers.journal"
    METER_CANCEL: Final = "accounts.vouchers.cancel"
    METER_SAVE: Final = "accounts.vouchers.save"
    METER_POSTABLE: Final = "accounts.vouchers.postable"
    METER_VIEWS: Final = "accounts.vouchers.views"
    METER_RECONCILED: Final = "accounts.vouchers.assert_not_reconciled"
    METER_RECON_GET: Final = "accounts.reconciliation.get"
    METER_RECON_SET: Final = "accounts.reconciliation.set_cleared"
    METER_BANK_LINES: Final = "accounts.reconciliation.lines"
    METER_BANK_ACCOUNT_GET: Final = "accounts.reconciliation.account"

    SQL_MONEY_LINES: Final = (
        'SELECT L.ACCOUNT_ID, E.ID AS ENTRY_ID, E.ENTRY_DATE, E."NUMBER", E.DOC_TYPE, E.SOURCE_ID, E.NARRATION, '
        "E.REVERSAL_OF, SUM(L.DEBIT) AS DEBIT, SUM(L.CREDIT) AS CREDIT, MAX(L.CLEARED_ON) AS CLEARED_ON "
        "FROM ACC_JOURNAL_LINE L JOIN ACC_JOURNAL_ENTRY E ON E.ID = L.ENTRY_ID "
        "JOIN ACC_ACCOUNT A ON A.ID = L.ACCOUNT_ID "
        "WHERE L.COMPANY_ID = :company_id AND (A.IS_BANK = 1 OR A.IS_CASH = 1) "
        "AND (:account_id IS NULL OR L.ACCOUNT_ID = :account_id) "
        "AND L.EFFECTIVE_END_DATE IS NULL AND E.EFFECTIVE_END_DATE IS NULL "
        'GROUP BY L.ACCOUNT_ID, E.ID, E.ENTRY_DATE, E."NUMBER", E.DOC_TYPE, E.SOURCE_ID, E.NARRATION, E.REVERSAL_OF '
        'ORDER BY E.ENTRY_DATE, E."NUMBER", E.ID'
    )
    SQL_RECONCILED: Final = (
        "SELECT COUNT(*) FROM ACC_JOURNAL_LINE L JOIN ACC_JOURNAL_ENTRY E ON E.ID = L.ENTRY_ID "
        "WHERE L.COMPANY_ID = :company_id AND E.SOURCE_ID = :source_id AND E.REVERSAL_OF IS NULL "
        "AND L.CLEARED_ON IS NOT NULL AND L.EFFECTIVE_END_DATE IS NULL AND E.EFFECTIVE_END_DATE IS NULL"
    )


class ACC_INVENTORY:
    """`src/app/api/accounts/inventory/` -- stock adjustments (ACCOUNTS_API 8.4)."""

    TAG: Final = "accounts-inventory"
    ADJUSTMENTS_PATH: Final = "/stock-adjustments"
    ADJUSTMENT_PATH: Final = "/stock-adjustments/{adjustment_id}"
    ADJUSTMENT_CANCEL_PATH: Final = "/stock-adjustments/{adjustment_id}/cancel"
    PARAM_ITEM_ID: Final = "itemId"

    REASON_MIN: Final = 3
    REASON_MAX: Final = 500
    NOTES_MAX: Final = 1000
    MAX_DIGITS: Final = 18
    PLACES: Final = 3
    CANCELLED_SUFFIX: Final = "{number} (cancelled)"
    TARGET: Final = "Stock adjustment {number}"
    DETAILS: Final = "{reason}, {total}"
    NARRATION: Final = "Stock adjustment: {reason}"

    MSG_NOT_FOUND: Final = "Stock adjustment not found"
    MSG_REASON: Final = "Give a reason for the adjustment"
    MSG_NO_CHANGE: Final = "Change the quantity of at least one item"
    MSG_DUPLICATE: Final = "Each item can appear only once"
    MSG_SERVICE: Final = "{code} is a service and has no stock"
    MSG_COST_NEGATIVE: Final = "{code}: cost cannot be negative"
    MSG_ONLY_POSTED: Final = "Only posted adjustments can be cancelled"
    MSG_CANCEL_REASON: Final = "Give a reason for cancelling"

    METER_LIST: Final = "accounts.adjustments.list"
    METER_GET: Final = "accounts.adjustments.get"
    METER_CREATE: Final = "accounts.adjustments.create"
    METER_CANCEL: Final = "accounts.adjustments.cancel"
    METER_VIEWS: Final = "accounts.adjustments.views"
    METER_APPLY_LINE: Final = "accounts.adjustments.apply_line"

    # Material issues: stock sent to a job without being billed (accessories, consumables)
    ISSUES_PATH: Final = "/material-issues"
    ISSUE_PATH: Final = "/material-issues/{issue_id}"
    ISSUE_CANCEL_PATH: Final = "/material-issues/{issue_id}/cancel"
    PARAM_JOB_ID: Final = "jobId"
    ISSUED_TO_MAX: Final = 200
    ISSUE_TARGET: Final = "Material issue {number}"
    ISSUE_DETAILS: Final = "{job}, {total}"
    ISSUE_NARRATION: Final = "Material issued to job {job}"
    ISSUE_MEMO: Final = "{code} {name} x {qty}"
    ISSUE_MEMO_CUSTOM: Final = "{name} x {qty}"
    MEMO_MAX: Final = 300
    #: Custom (non-stock) lines on a material issue: typed name and unit.
    CUSTOM_NAME_MAX: Final = 300
    UOM_MAX: Final = 20
    DEFAULT_UOM: Final = "pcs"
    MSG_CUSTOM_NAME: Final = "Line {n}: type what the item is"
    MSG_CUSTOM_COST: Final = "Line {n}: enter the unit cost or the cost to the job"
    MSG_COST_ACCOUNT: Final = "The account to charge custom items from was not found"
    MSG_ISSUE_NOT_FOUND: Final = "Material issue not found"
    MSG_ISSUE_EMPTY: Final = "Add at least one item with a quantity"
    MSG_ISSUE_JOB: Final = "Choose the job the material is for"
    METER_ISSUE_LIST: Final = "accounts.material_issues.list"
    METER_ISSUE_GET: Final = "accounts.material_issues.get"
    METER_ISSUE_CREATE: Final = "accounts.material_issues.create"
    METER_ISSUE_CANCEL: Final = "accounts.material_issues.cancel"
    METER_ISSUE_VIEWS: Final = "accounts.material_issues.views"
    METER_ISSUE_COST_ACCOUNT: Final = "accounts.material_issues.cost_account"


class ACC_CREDITS:
    """`src/app/api/accounts/credits/` -- unused receipts, payments and credits applied later (8.5)."""

    TAG: Final = "accounts-credits"
    CUSTOMER_CREDITS_PATH: Final = "/customers/{party_id}/credits"
    VENDOR_CREDITS_PATH: Final = "/vendors/{party_id}/credits"
    APPLY_PATH: Final = "/credits/apply"

    SOURCE_RECEIPT: Final = "RECEIPT"
    SOURCE_CREDIT_NOTE: Final = "CREDIT_NOTE"
    SOURCE_PAYMENT: Final = "PAYMENT"
    SOURCE_PURCHASE_RETURN: Final = "PURCHASE_RETURN"
    MAX_DIGITS: Final = 18
    PLACES: Final = 3
    CODE_OVER_APPLIED: Final = "OVER_APPLIED"
    TARGET_INVOICE: Final = "Invoice {number}"
    TARGET_BILL: Final = "Bill {number}"
    DETAILS: Final = "{amount} applied from {credit}"
    #: Posting log line when the party's unused credit was applied straight away ("...; 40.000 applied from PR-0003").
    DETAILS_WITH_CREDITS: Final = "{details}; {credits}"
    DETAILS_SEPARATOR: Final = ", "
    SQL_LOCK_ROW: Final = "SELECT ID FROM {table} WHERE ID = :id AND COMPANY_ID = :company_id FOR UPDATE"

    MSG_AMOUNT: Final = "Amount must be more than zero"
    MSG_INVOICE_NOT_FOUND: Final = "Invoice not found"
    MSG_BILL_NOT_FOUND: Final = "Bill not found"
    MSG_CHOOSE_INVOICE: Final = "Choose a posted invoice"
    MSG_CHOOSE_BILL: Final = "Choose a posted bill"
    MSG_NOT_AVAILABLE_CUSTOMER: Final = "That credit is not available for this customer"
    MSG_NOT_AVAILABLE_VENDOR: Final = "That credit is not available for this vendor"
    MSG_UNUSED: Final = "Only {available} of {number} is unused"
    MSG_OUTSTANDING: Final = "{number}: only {balance} is outstanding"

    METER_CUSTOMER: Final = "accounts.credits.customer"
    METER_VENDOR: Final = "accounts.credits.vendor"
    METER_APPLY: Final = "accounts.credits.apply"
    METER_AUTO_APPLY: Final = "accounts.credits.auto_apply"
    METER_AVAILABLE: Final = "accounts.credits.available"
    METER_LOCK: Final = "accounts.credits.lock"


# ── ACC_BANKING end ──


# ── ACC_LEDGER begin ──
#: Accounts report value sets (a type: Literal needs the words themselves).
AgeingSideName = Literal["customers", "vendors"]
AnalysisSideName = Literal["sales", "purchases"]
AnalysisByName = Literal["party", "item"]
ImportKindName = Literal[
    "customers", "vendors", "items", "open-invoices", "open-bills", "account-balances", "closed-invoices", "quotations"
]


class ACC_LEDGER:
    """`src/app/api/accounts/ledger/` -- journal register, trial balance, account and item ledgers (9.2, 9.3)."""

    TAG: Final = "accounts-ledger"
    MSG_PERIOD_ORDER: Final = "The From date must be on or before the To date"
    ENTRIES_PATH: Final = "/ledger/entries"
    TRIAL_BALANCE_PATH: Final = "/ledger/trial-balance"
    ACCOUNT_PATH: Final = "/ledger/account"
    ITEM_LEDGER_PATH: Final = "/items/{item_id}/ledger"
    QUERY_FROM: Final = "from"
    QUERY_TO: Final = "to"
    QUERY_DOC_TYPE: Final = "docType"
    QUERY_ACCOUNT_ID: Final = "accountId"
    QUERY_CUSTOMER_ID: Final = "customerId"
    QUERY_VENDOR_ID: Final = "vendorId"
    BLANK: Final = ""
    LIKE_WRAP: Final = "%{text}%"
    LIKE_ESCAPES: Final = (("\\", "\\\\"), ("%", "\\%"), ("_", "\\_"))
    NARRATION_MEMO: Final = "{narration} · {memo}"
    MSG_CHOOSE_ACCOUNT: Final = "Choose an account, customer or vendor"
    MSG_ITEM_NOT_FOUND: Final = "Item not found"

    SQL_ENTRIES: Final = (
        "SELECT E.ID AS ID, E.ENTRY_DATE AS ENTRY_DATE, E.DOC_TYPE AS DOC_TYPE, E.SOURCE_ID AS SOURCE_ID, "
        'E."NUMBER" AS "NUMBER", E.NARRATION AS NARRATION, E.REVERSAL_OF AS REVERSAL_OF, E.CREATED_BY AS CREATED_BY, '
        "E.CREATION_DATE AS CREATED_AT, L.ACCOUNT_ID AS ACCOUNT_ID, L.DEBIT AS DEBIT, L.CREDIT AS CREDIT, "
        "L.CUSTOMER_ID AS CUSTOMER_ID, L.VENDOR_ID AS VENDOR_ID, L.JOB_ID AS JOB_ID, L.MEMO AS MEMO, "
        "L.CLEARED_ON AS CLEARED_ON "
        "FROM ACC_JOURNAL_ENTRY E JOIN ACC_JOURNAL_LINE L ON L.ENTRY_ID = E.ID AND L.EFFECTIVE_END_DATE IS NULL "
        "WHERE E.COMPANY_ID = :company_id AND E.EFFECTIVE_END_DATE IS NULL "
        "AND (CAST(:date_from AS DATE) IS NULL OR E.ENTRY_DATE >= CAST(:date_from AS DATE)) "
        "AND (CAST(:date_to AS DATE) IS NULL OR E.ENTRY_DATE <= CAST(:date_to AS DATE)) "
        "AND (:doc_type IS NULL OR E.DOC_TYPE = :doc_type) "
        "AND (:search IS NULL OR LOWER(E.\"NUMBER\") LIKE LOWER(:search) ESCAPE '\\' "
        "OR LOWER(E.NARRATION) LIKE LOWER(:search) ESCAPE '\\') "
        "ORDER BY E.ENTRY_DATE DESC, E.CREATION_DATE DESC, E.ID, L.LINE_NO"
    )
    #: Debit minus credit per account. `carry` = balance sheet accounts ignore `date_from` (they carry forward).
    SQL_NET_BY_ACCOUNT: Final = (
        "SELECT L.ACCOUNT_ID AS ACCOUNT_ID, SUM(L.DEBIT - L.CREDIT) AS BALANCE FROM ACC_JOURNAL_LINE L "
        "JOIN ACC_JOURNAL_ENTRY E ON E.ID = L.ENTRY_ID AND E.EFFECTIVE_END_DATE IS NULL "
        "JOIN ACC_ACCOUNT A ON A.ID = L.ACCOUNT_ID "
        "WHERE L.COMPANY_ID = :company_id AND L.EFFECTIVE_END_DATE IS NULL "
        "AND (CAST(:date_to AS DATE) IS NULL OR E.ENTRY_DATE <= CAST(:date_to AS DATE)) "
        "AND (CAST(:date_from AS DATE) IS NULL OR E.ENTRY_DATE >= CAST(:date_from AS DATE) "
        "OR (:carry = 1 AND A.TYPE IN ('ASSET', 'LIABILITY', 'EQUITY'))) "
        "GROUP BY L.ACCOUNT_ID"
    )
    SQL_EARLIER_PROFIT: Final = (
        "SELECT COALESCE(SUM(L.DEBIT - L.CREDIT), 0) FROM ACC_JOURNAL_LINE L "
        "JOIN ACC_JOURNAL_ENTRY E ON E.ID = L.ENTRY_ID AND E.EFFECTIVE_END_DATE IS NULL "
        "JOIN ACC_ACCOUNT A ON A.ID = L.ACCOUNT_ID "
        "WHERE L.COMPANY_ID = :company_id AND L.EFFECTIVE_END_DATE IS NULL "
        "AND A.TYPE IN ('INCOME', 'EXPENSE') AND E.ENTRY_DATE < CAST(:date_from AS DATE)"
    )
    _LEDGER_FILTER: Final = (
        "FROM ACC_JOURNAL_LINE L JOIN ACC_JOURNAL_ENTRY E ON E.ID = L.ENTRY_ID AND E.EFFECTIVE_END_DATE IS NULL "
        "WHERE L.COMPANY_ID = :company_id AND L.EFFECTIVE_END_DATE IS NULL AND L.ACCOUNT_ID = :account_id "
        "AND (:customer_id IS NULL OR L.CUSTOMER_ID = :customer_id) "
        "AND (:vendor_id IS NULL OR L.VENDOR_ID = :vendor_id) "
        "AND (CAST(:date_to AS DATE) IS NULL OR E.ENTRY_DATE <= CAST(:date_to AS DATE)) "
    )
    SQL_LEDGER_OPENING: Final = (
        "SELECT COALESCE(SUM(L.DEBIT - L.CREDIT), 0) " + _LEDGER_FILTER + "AND E.ENTRY_DATE < CAST(:date_from AS DATE)"
    )
    SQL_LEDGER_LINES: Final = (
        'SELECT E.ENTRY_DATE AS ENTRY_DATE, E."NUMBER" AS "NUMBER", E.DOC_TYPE AS DOC_TYPE, E.SOURCE_ID AS SOURCE_ID, '
        "E.NARRATION AS NARRATION, L.MEMO AS MEMO, L.DEBIT AS DEBIT, L.CREDIT AS CREDIT "
        + _LEDGER_FILTER
        + "AND (CAST(:date_from AS DATE) IS NULL OR E.ENTRY_DATE >= CAST(:date_from AS DATE)) "
        "ORDER BY E.ENTRY_DATE, E.CREATION_DATE, E.ID, L.LINE_NO"
    )
    SQL_ITEM_LEDGER: Final = (
        "SELECT M.ID AS ID, M.ITEM_ID AS ITEM_ID, M.MOVE_DATE AS MOVE_DATE, M.DOC_TYPE AS DOC_TYPE, "
        'M.SOURCE_ID AS SOURCE_ID, M."NUMBER" AS "NUMBER", M.QTY AS QTY, M.UNIT_COST AS UNIT_COST, '
        "SUM(M.QTY) OVER (ORDER BY M.MOVE_DATE, M.CREATION_DATE, M.ID) AS BALANCE_QTY, "
        "M.PARTY_NAME AS PARTY_NAME, M.CREATION_DATE AS CREATED_AT FROM ACC_STOCK_MOVEMENT M "
        "WHERE M.COMPANY_ID = :company_id AND M.ITEM_ID = :item_id AND M.EFFECTIVE_END_DATE IS NULL "
        "ORDER BY M.MOVE_DATE, M.CREATION_DATE, M.ID"
    )

    METER_ENTRIES: Final = "accounts.ledger.entries"
    METER_ENTRIES_SQL: Final = "accounts.ledger.entries_sql"
    METER_NET: Final = "accounts.ledger.net"
    METER_NET_SQL: Final = "accounts.ledger.net_sql"
    METER_EARLIER_SQL: Final = "accounts.ledger.earlier_sql"
    METER_TRIAL_BALANCE: Final = "accounts.ledger.trial_balance"
    METER_ACCOUNT: Final = "accounts.ledger.account"
    METER_ACCOUNT_SQL: Final = "accounts.ledger.account_sql"
    METER_ITEM: Final = "accounts.ledger.item"
    METER_ITEM_SQL: Final = "accounts.ledger.item_sql"
    METER_ROUTE_ENTRIES: Final = "accounts.ledger.route_entries"
    METER_ROUTE_TRIAL_BALANCE: Final = "accounts.ledger.route_trial_balance"
    METER_ROUTE_ACCOUNT: Final = "accounts.ledger.route_account"
    METER_ROUTE_ITEM: Final = "accounts.ledger.route_item"


class ACC_PAYROLL:
    """`src/app/api/accounts/payroll/` -- pay set-up, monthly runs from attendance, PIFSS, indemnity, posting."""

    TAG: Final = "accounts-payroll"
    SETTINGS_PATH: Final = "/payroll/settings"
    PROFILES_PATH: Final = "/payroll/profiles"
    PROFILE_PATH: Final = "/payroll/profiles/{employee_id}"
    RUNS_PATH: Final = "/payroll/runs"
    RUN_PATH: Final = "/payroll/runs/{run_id}"
    RUN_RECALCULATE_PATH: Final = "/payroll/runs/{run_id}/recalculate"
    RUN_LINE_PATH: Final = "/payroll/runs/{run_id}/lines/{line_id}"
    RUN_POST_PATH: Final = "/payroll/runs/{run_id}/post"
    RUN_PAY_PATH: Final = "/payroll/runs/{run_id}/pay"
    RUN_CANCEL_PATH: Final = "/payroll/runs/{run_id}/cancel"

    # Statuses
    DRAFT: Final = "DRAFT"
    POSTED: Final = "POSTED"
    PAID: Final = "PAID"
    CANCELLED: Final = "CANCELLED"
    BOOKED: Final = (POSTED, PAID)

    # Defaults of a new company's settings: Kuwait Labour Law 6/2010 and PIFSS. Confirm the PIFSS figures with the
    # company's accountant; they change by decree and are editable in the settings.
    DEFAULT_ABSENCE_DIVISOR: Final = 30
    DEFAULT_OT_DAY_DIVISOR: Final = 26
    DEFAULT_HOURS_PER_DAY: Final = "8"
    DEFAULT_OT_RATE: Final = "1.25"
    DEFAULT_REST_DAY_RATE: Final = "1.5"
    DEFAULT_HOLIDAY_RATE: Final = "2"
    DEFAULT_PIFSS_EMPLOYEE_PCT: Final = "10.5"
    DEFAULT_PIFSS_EMPLOYER_PCT: Final = "11.5"
    DEFAULT_PIFSS_CEILING: Final = "2750"
    # Indemnity, art. 51 for monthly-paid staff: 15 days a year for the first 5 years, 30 after, a day being a
    # month / 26, at most 18 months' pay.
    INDEMNITY_FIRST_YEARS: Final = 5
    INDEMNITY_DAYS_FIRST: Final = 15
    INDEMNITY_DAYS_AFTER: Final = 30
    INDEMNITY_DAY_DIVISOR: Final = 26
    INDEMNITY_CAP_MONTHS: Final = 18
    DAYS_PER_YEAR: Final = 365
    MINUTES_PER_HOUR: Final = 60
    PERCENT: Final = 100
    #: Limits on the settings (a divisor of 0 would divide by zero; rates above 5x are typing mistakes).
    DIVISOR_MAX: Final = 31
    HOURS_MAX: Final = 24
    RATE_MAX: Final = 5
    NOTE_MAX: Final = 300
    RUN_NOTE_MAX: Final = 500
    CIVIL_ID_MAX: Final = 20
    IBAN_MAX: Final = 34
    BANK_NAME_MAX: Final = 100
    MONTH_MAX: Final = 12
    YEAR_MIN: Final = 2000
    YEAR_MAX: Final = 2100

    # Journal
    NARRATION: Final = "Payroll {period:%B %Y}"
    NARRATION_PAID: Final = "Salaries paid for {period:%B %Y}"
    MEMO_SALARY: Final = "Salary {period:%b %Y}"
    MEMO_INDEMNITY: Final = "Indemnity {period:%b %Y}"
    SYSTEM_KEYS: Final = (
        ACCOUNTS.SYS_SALARIES_EXPENSE, ACCOUNTS.SYS_SALARIES_PAYABLE, ACCOUNTS.SYS_PIFSS_PAYABLE,
        ACCOUNTS.SYS_PIFSS_EXPENSE, ACCOUNTS.SYS_INDEMNITY_PROVISION, ACCOUNTS.SYS_INDEMNITY_EXPENSE,
        ACCOUNTS.SYS_EMPLOYEE_ADVANCES,
    )  # fmt: skip

    # Messages
    MSG_RUN_NOT_FOUND: Final = "Payroll run not found"
    MSG_LINE_NOT_FOUND: Final = "Employee is not on this payroll run"
    MSG_EMPLOYEE_NOT_FOUND: Final = "Employee not found"
    MSG_SUB_COMPANY_NOT_FOUND: Final = "Sub company not found"
    MSG_OVERLAP: Final = "Payroll for {period:%B %Y} already exists ({number}). Cancel it first to run it again."
    MSG_NOT_DRAFT: Final = "Only a draft payroll can be changed"
    MSG_NOT_POSTED: Final = "Only a posted payroll can be paid"
    MSG_ALREADY_CANCELLED: Final = "This payroll is already cancelled"
    MSG_NO_EMPLOYEES: Final = "No active employee has a salary set up. Set salaries under Payroll > Employees first."
    MSG_NEGATIVE_NET: Final = "Net pay of {name} is negative ({net} KWD). Lower the deductions first."
    MSG_PAY_ACCOUNT: Final = "Pay from a bank or cash account"
    MSG_PAY_DATE: Final = "Payment date cannot be before the posting date"
    MSG_FUTURE_PERIOD: Final = "Payroll cannot be run for a month that has not started"
    MSG_SETTINGS_RANGE: Final = "{field} must be between {low} and {high}"
    WARN_NO_PROFILE: Final = "{count} active employee(s) have no salary set up and are not on this run: {names}"
    WARN_MONTH_OPEN: Final = "{period:%B %Y} is not over: days after today are paid in full. Recalculate at month end."
    WARN_PAST_INDEMNITY: Final = (
        "Indemnity for service before this first payroll ({amount} KWD) is not booked by payroll. Post it once as a "
        "journal: debit End of Service Indemnity, credit End of Service Indemnity Provision."
    )
    WARN_STARTS_LATER: Final = "{count} employee(s) start after this month and are not on it: {names}"
    NAMES_SHOWN: Final = 5
    NAMES_MORE: Final = ", +{more} more"

    # Activity
    TARGET_RUN: Final = "Payroll {period:%B %Y}"
    TARGET_PROFILE: Final = "Pay set-up {code}"
    TARGET_SETTINGS: Final = "Payroll settings"
    DETAILS_POSTED: Final = "Posted {number}: net {net} KWD, {count} employee(s)"
    DETAILS_PAID: Final = "Paid {net} KWD on {date}"
    DETAILS_CANCELLED: Final = "Cancelled: {reason}"

    # Meters
    METER_SETTINGS_GET: Final = "accounts.payroll.settings_get"
    METER_SETTINGS_SAVE: Final = "accounts.payroll.settings_save"
    METER_PROFILES: Final = "accounts.payroll.profiles"
    METER_PROFILE_SAVE: Final = "accounts.payroll.profile_save"
    METER_RUNS: Final = "accounts.payroll.runs"
    METER_RUN_GET: Final = "accounts.payroll.run_get"
    METER_RUN_CREATE: Final = "accounts.payroll.run_create"
    METER_RUN_RECALCULATE: Final = "accounts.payroll.run_recalculate"
    METER_RUN_LINE: Final = "accounts.payroll.run_line"
    METER_RUN_POST: Final = "accounts.payroll.run_post"
    METER_RUN_PAY: Final = "accounts.payroll.run_pay"
    METER_RUN_CANCEL: Final = "accounts.payroll.run_cancel"
    METER_RUN_DELETE: Final = "accounts.payroll.run_delete"
    METER_BUILD_LINES: Final = "accounts.payroll.build_lines"
    METER_ATTENDANCE: Final = "accounts.payroll.attendance"
    METER_OPENINGS: Final = "accounts.payroll.indemnity_openings"
    METER_ACCOUNTS: Final = "accounts.payroll.accounts"
    METER_EMPLOYEES: Final = "accounts.payroll.employees"
    METER_RUN_LOAD: Final = "accounts.payroll.run_load"
    METER_TOTALS: Final = "accounts.payroll.totals"
    METER_WARNINGS: Final = "accounts.payroll.warnings"
    METER_DETAIL: Final = "accounts.payroll.detail"


class ACC_REMINDERS:
    """`src/app/api/accounts/reminders/` -- who to remind about unpaid invoices, and the reminders given."""

    TAG: Final = "accounts-reminders"
    LIST_PATH: Final = "/reminders"
    SETTINGS_PATH: Final = "/reminders/settings"
    PARAM_AS_OF: Final = "asOf"
    DAYS_MAX: Final = 365
    MESSAGE_MAX: Final = 1000
    NOTE_MAX: Final = 300
    #: {customer} {amount} {invoices} {company} are filled in on the screen, where the company name is known.
    DEFAULT_MESSAGE: Final = (
        "Dear {customer},\n\nThis is a friendly reminder that {amount} KWD is due on the following invoice(s):\n"
        "{invoices}\n\nPlease arrange payment at your earliest convenience. If you have already paid, please ignore "
        "this message.\n\nThank you,\n{company}"
    )
    MSG_CUSTOMER_NOT_FOUND: Final = "Customer not found"
    MSG_NOTHING_DUE: Final = "{name} has nothing due"
    TARGET_REMINDER: Final = "Reminder {code}"
    TARGET_SETTINGS: Final = "Reminder settings"
    DETAILS_SENT: Final = "{channel}: {amount} KWD on {count} invoice(s)"
    METER_LIST: Final = "accounts.reminders.list"
    METER_SETTINGS_GET: Final = "accounts.reminders.settings_get"
    METER_SETTINGS_SAVE: Final = "accounts.reminders.settings_save"
    METER_RECORD: Final = "accounts.reminders.record"
    METER_OPEN_INVOICES: Final = "accounts.reminders.open_invoices"


class ACC_REORDER:
    """`src/app/api/accounts/reorder/` -- stock items at their reorder level and suggested purchase orders."""

    TAG: Final = "accounts-reorder"
    LIST_PATH: Final = "/reorder"
    ORDERS_PATH: Final = "/reorder/purchase-orders"
    #: Without a reorder quantity, order enough to get back to this many times the reorder level.
    REFILL_TIMES: Final = 2
    #: Suggested orders are expected this many days after today.
    EXPECTED_DAYS: Final = 7
    LINES_MAX: Final = 500
    NOTES: Final = "Suggested from low stock on {date:%d %b %Y}"
    MSG_NO_LINES: Final = "Pick at least one item to order"
    MSG_NO_VENDOR: Final = "Choose a vendor for {code}"
    METER_LIST: Final = "accounts.reorder.list"
    METER_ON_ORDER: Final = "accounts.reorder.on_order"
    METER_ORDERS: Final = "accounts.reorder.orders"


class ACC_FX:
    """`src/app/api/accounts/fx/` -- currencies, exchange rates, foreign documents and month-end revaluation."""

    TAG: Final = "accounts-fx"
    BASE: Final = "KWD"
    CURRENCIES_PATH: Final = "/currencies"
    CURRENCY_PATH: Final = "/currencies/{code}"
    RATES_PATH: Final = "/currencies/{code}/rates"
    RATE_ON_PATH: Final = "/currencies/{code}/rate"
    REVALUATIONS_PATH: Final = "/fx-revaluations"
    REVALUATION_PATH: Final = "/fx-revaluations/{revaluation_id}"
    REVALUATION_PREVIEW_PATH: Final = "/fx-revaluations/preview"
    REVALUATION_CANCEL_PATH: Final = "/fx-revaluations/{revaluation_id}/cancel"
    PARAM_DATE: Final = "date"
    CODE_PATTERN: Final = "^[A-Z]{3}$"
    NAME_MAX: Final = 100
    DECIMALS_MAX: Final = 3
    DEFAULT_DECIMALS: Final = 2
    REASON_MIN: Final = 3
    REASON_MAX: Final = 300
    DOC_INVOICE: Final = "SALES_INVOICE"
    DOC_BILL: Final = "PURCHASE_BILL"
    DETAILS_CANCELLED: Final = "Cancelled: {reason}"
    #: NUMBER(18,8): KWD for one unit.
    RATE_DIGITS: Final = 18
    RATE_PLACES: Final = 8
    RATE_QUANTUM: Final = "0.00000001"
    MSG_NOT_FOUND: Final = "Currency {code} is not set up. Add it under Accounting > Currencies."
    MSG_INACTIVE: Final = "Currency {code} is inactive"
    MSG_NO_RATE: Final = "No {code} exchange rate on or before {date:%d %b %Y}. Add one under Accounting > Currencies."
    MSG_BASE: Final = "KWD is the book currency and needs no rate"
    MSG_PAYMENT_CURRENCY: Final = "{number} is in {code}; a {pay} payment can only pay {pay} documents"
    MSG_PARTY_CURRENCY: Final = "{name} deals in {party}; this document is in {doc}"
    MSG_SAME_AS_SOURCE: Final = "A {kind} must be in the currency of the document it comes from ({code})"
    MSG_REVALUED: Final = "{date:%B %Y} is already revalued ({number}). Cancel that first."
    MSG_REVALUATION_NOT_FOUND: Final = "Revaluation not found"
    MSG_NOTHING_TO_REVALUE: Final = "No open foreign-currency invoice or bill on {date:%d %b %Y}"
    MSG_NOT_MONTH_END: Final = "Revalue on the last day of a month"
    NARRATION_REVALUE: Final = "Exchange revaluation at {date:%d %b %Y}"
    NARRATION_REVERSE: Final = "Reversal of exchange revaluation at {date:%d %b %Y}"
    MEMO_REVALUE: Final = "{number} {code} {fx} at {rate}"
    TARGET_CURRENCY: Final = "Currency {code}"
    TARGET_RATE: Final = "Exchange rate {code} {date:%d %b %Y}"
    TARGET_REVALUATION: Final = "Exchange revaluation {date:%B %Y}"
    DETAILS_RATE: Final = "{rate} KWD"
    DETAILS_REVALUED: Final = "{count} document(s), difference {amount} KWD"
    METER_CURRENCIES: Final = "accounts.fx.currencies"
    METER_CURRENCY_SAVE: Final = "accounts.fx.currency_save"
    METER_RATES: Final = "accounts.fx.rates"
    METER_RATE_SAVE: Final = "accounts.fx.rate_save"
    METER_RATE_PUT: Final = "accounts.fx.rate_put"
    METER_RATE_ON: Final = "accounts.fx.rate_on"
    METER_REVALUATIONS: Final = "accounts.fx.revaluations"
    METER_REVALUATION_GET: Final = "accounts.fx.revaluation_get"
    METER_REVALUATION_PREVIEW: Final = "accounts.fx.revaluation_preview"
    METER_REVALUATION_POST: Final = "accounts.fx.revaluation_post"
    METER_REVALUATION_CANCEL: Final = "accounts.fx.revaluation_cancel"
    METER_REVALUATION_WORK: Final = "accounts.fx.revaluation_work_out"
    METER_REVALUATION_OUT: Final = "accounts.fx.revaluation_out"
    METER_OPEN_DOCUMENTS: Final = "accounts.fx.open_documents"
    METER_RESOLVE: Final = "accounts.fx.resolve"
    METER_STORE: Final = "accounts.fx.store"


class ACC_RENUMBER:
    """`src/app/api/accounts/renumber/` -- an Admin renumbers journal vouchers, payments or receipts in date order."""

    TAG: Final = "accounts-renumber"
    PREVIEW_PATH: Final = "/renumber/preview"
    APPLY_PATH: Final = "/renumber"
    HISTORY_PATH: Final = "/renumber/history"
    PARAM_SEARCH: Final = "search"
    #: The series that may be renumbered. Payments and receipts share their series with Banking money out / in,
    #: so those vouchers are renumbered with them and the sequence stays free of duplicates.
    SERIES: Final = ("JOURNAL", "BANK_PAYMENT", "CASH_PAYMENT", "BANK_RECEIPT", "CASH_RECEIPT")
    #: Where a document's row comes from (the SOURCE column of SQL_DOCS); vouchers give their KIND.
    SOURCE_RECEIPT: Final = "RECEIPT"
    SOURCE_VENDOR_PAYMENT: Final = "VENDOR_PAYMENT"
    #: Held for a moment while numbers are swapped, so two documents never share a number mid-run.
    #: "~" plus a 36-character id fits NUMBER VARCHAR(50).
    TEMP_NUMBER: Final = "~{id}"
    HISTORY_LIMIT: Final = 500

    MSG_ADMIN_ONLY: Final = "Only an Admin can renumber documents"
    MSG_LOCKED: Final = "The books are locked up to {lock}; choose a start date after it"
    MSG_START_TOO_LOW: Final = (
        "Start at {minimum} or higher: lower numbers are already used by documents dated before {date}"
    )
    TARGET: Final = "Renumbered {label}"
    DETAIL: Final = "{count} documents dated from {date}: {first} to {last}"

    SQL_DOCS: Final = (
        'SELECT D.ID AS ID, D.SOURCE AS SOURCE, D."NUMBER" AS "NUMBER", D.DOC_DATE AS DOC_DATE, D.STATUS AS STATUS, '
        "D.AMOUNT AS AMOUNT, D.DESCRIPTION AS DESCRIPTION FROM ("
        "SELECT R.ID, 'RECEIPT' AS SOURCE, R.\"NUMBER\", R.DOC_DATE, R.STATUS, R.AMOUNT, C.NAME AS DESCRIPTION, "
        "R.CREATION_DATE, R.COMPANY_ID FROM ACC_RECEIPT R JOIN ACC_CUSTOMER C ON C.ID = R.CUSTOMER_ID "
        "WHERE R.EFFECTIVE_END_DATE IS NULL "
        "UNION ALL SELECT P.ID, 'VENDOR_PAYMENT', P.\"NUMBER\", P.DOC_DATE, P.STATUS, P.AMOUNT, V.NAME, "
        "P.CREATION_DATE, P.COMPANY_ID FROM ACC_VENDOR_PAYMENT P JOIN ACC_VENDOR V ON V.ID = P.VENDOR_ID "
        "WHERE P.EFFECTIVE_END_DATE IS NULL "
        'UNION ALL SELECT X.ID, X.KIND, X."NUMBER", X.DOC_DATE, X.STATUS, X.TOTAL, X.NARRATION, '
        "X.CREATION_DATE, X.COMPANY_ID FROM ACC_VOUCHER X WHERE X.EFFECTIVE_END_DATE IS NULL"
        ") D WHERE D.COMPANY_ID = :company_id AND D.ID IN (SELECT E.SOURCE_ID FROM ACC_JOURNAL_ENTRY E "
        "WHERE E.COMPANY_ID = :company_id AND E.DOC_TYPE = :doc_type AND E.EFFECTIVE_END_DATE IS NULL) "
        "ORDER BY D.DOC_DATE, D.CREATION_DATE, D.ID"
    )

    METER_ROUTE_PREVIEW: Final = "accounts.renumber.route_preview"
    METER_ROUTE_APPLY: Final = "accounts.renumber.route_apply"
    METER_ROUTE_HISTORY: Final = "accounts.renumber.route_history"
    METER_PREVIEW: Final = "accounts.renumber.preview"
    METER_APPLY: Final = "accounts.renumber.apply"
    METER_HISTORY: Final = "accounts.renumber.history"
    METER_PLAN: Final = "accounts.renumber.plan"
    METER_DOCS: Final = "accounts.renumber.docs"
    METER_SET_NUMBER: Final = "accounts.renumber.set_number"
    METER_SERIES: Final = "accounts.renumber.series"


class ACC_REPORTS:
    """`src/app/api/accounts/reports/` -- reports, dashboard, report files (ACCOUNTS_API 10)."""

    TAG: Final = "accounts-reports"
    DASHBOARD_PATH: Final = "/dashboard"
    TRIAL_BALANCE_PATH: Final = "/reports/trial-balance"
    PNL_PATH: Final = "/reports/profit-and-loss"
    BALANCE_SHEET_PATH: Final = "/reports/balance-sheet"
    AGEING_PATH: Final = "/reports/ageing"
    ANALYSIS_PATH: Final = "/reports/analysis"
    STOCK_PATH: Final = "/reports/stock"
    JOBS_PATH: Final = "/reports/job-costing"
    JOB_PATH: Final = "/reports/job-costing/{job_id}"
    ITEM_ACTIVITY_PATH: Final = "/reports/items/{item_id}"
    DAY_BOOK_PATH: Final = "/reports/day-book"
    EXPENSE_TAGS_PATH: Final = "/reports/employee-vehicle-expenses"
    PRINT_PATH: Final = "/print/{doc_type}/{doc_id}"
    KEY_FROM: Final = "from"
    KEY_TO: Final = "to"
    QUERY_AS_OF: Final = "asOf"
    QUERY_FORMAT: Final = "format"
    DUMP_MODE: Final = "json"
    BLANK: Final = ""
    SORT_KEY: Final = "{group}|{code}"
    FORMAT_JSON: Final = "json"
    FORMAT_PDF: Final = "pdf"
    FORMAT_XLSX: Final = "xlsx"
    FORMAT_CSV: Final = "csv"
    EXT_PDF: Final = "pdf"
    EXT_XLSX: Final = "xlsx"
    EXT_CSV: Final = "csv"
    FILE_NAME: Final = "{name}_{date}.{ext}"
    MSG_BAD_FORMAT: Final = "Format must be json, pdf, xlsx or csv"
    SIDE_CUSTOMERS: Final = "customers"
    SIDE_VENDORS: Final = "vendors"
    SIDE_SALES: Final = "sales"
    SIDE_PURCHASES: Final = "purchases"
    BY_PARTY: Final = "party"
    BY_ITEM: Final = "item"
    KEY_REVENUE: Final = "revenue"
    KEY_COST: Final = "cost"
    KEY_OTHER: Final = "other"
    KEY_EXPENSES: Final = "expenses"
    KEY_ASSETS: Final = "assets"
    KEY_LIABILITIES: Final = "liabilities"
    KEY_EQUITY: Final = "equity"
    LABEL_REVENUE: Final = "Revenue"
    LABEL_COST: Final = "Cost of sales"
    LABEL_OTHER: Final = "Other income"
    LABEL_EXPENSES: Final = "Operating expenses"
    LABEL_ASSETS: Final = "Assets"
    LABEL_LIABILITIES: Final = "Liabilities"
    LABEL_EQUITY: Final = "Equity"
    LABEL_BUCKET: Final = "{low}-{high} days"
    LABEL_BUCKET_OVER: Final = "Over {days} days"
    LABEL_TOTAL: Final = "Total"
    LABEL_GROSS: Final = "Gross profit"
    LABEL_NET: Final = "Net profit"
    LABEL_PROFIT_TO_DATE: Final = "Profit to date"
    LABEL_TOTAL_LE: Final = "Total liabilities and equity"
    LABEL_CURRENT: Final = "Current"
    MONTH_NAMES: Final = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
    MONTHS_PER_YEAR: Final = 12
    TREND_MONTHS: Final = 6
    TOP_N: Final = 5
    DUE_SOON_DAYS: Final = 7

    EXPORT_TRIAL_BALANCE: Final = "trial-balance"
    EXPORT_PNL: Final = "profit-and-loss"
    EXPORT_BALANCE_SHEET: Final = "balance-sheet"
    EXPORT_AGEING: Final = "ageing"
    EXPORT_ANALYSIS: Final = "analysis"
    EXPORT_STOCK: Final = "stock"
    EXPORT_JOBS: Final = "job-costing"
    EXPORT_DAY_BOOK: Final = "day-book"
    TITLE_TRIAL_BALANCE: Final = "Trial balance"
    TITLE_PNL: Final = "Profit and loss"
    #: P&L layouts: vertical is the statement form; horizontal is the two-sided (T) account, Dr left, Cr right.
    QUERY_LAYOUT: Final = "layout"
    LAYOUT_VERTICAL: Final = "vertical"
    LAYOUT_HORIZONTAL: Final = "horizontal"
    TITLE_TRADING: Final = "Trading account"
    TITLE_PNL_ACCOUNT: Final = "Profit and loss account"
    HDR_HORIZONTAL: Final = ("Dr  Particulars", "Amount", "Cr  Particulars", "Amount")
    LABEL_TO: Final = "To {name}"
    LABEL_BY: Final = "By {name}"
    LABEL_GROSS_PROFIT_CD: Final = "To Gross profit c/d"
    LABEL_GROSS_LOSS_CD: Final = "By Gross loss c/d"
    LABEL_GROSS_PROFIT_BD: Final = "By Gross profit b/d"
    LABEL_GROSS_LOSS_BD: Final = "To Gross loss b/d"
    LABEL_NET_PROFIT: Final = "To Net profit"
    LABEL_NET_LOSS: Final = "By Net loss"
    TITLE_BALANCE_SHEET: Final = "Balance sheet"
    TITLE_AGEING: Final = "Ageing ({side})"
    TITLE_ANALYSIS: Final = "Analysis ({side})"
    TITLE_STOCK: Final = "Stock"
    TITLE_JOBS: Final = "Job costing"
    TITLE_DAY_BOOK: Final = "Day book"
    HDR_TRIAL_BALANCE: Final = ("Code", "Account", "Debit", "Credit")
    HDR_SECTION: Final = ("Section", "Group", "Code", "Account", "Amount")
    HDR_AGEING_HEAD: Final = ("Code", "Name")
    HDR_AGEING_TAIL: Final = ("Unapplied", "Total", "Last payment")
    HDR_ANALYSIS: Final = ("Name", "Code", "Documents", "Quantity", "Amount", "Cost", "Margin")
    HDR_STOCK: Final = ("Code", "Item", "Unit", "Opening", "Received", "Issued", "Closing", "Average cost", "Value")
    HDR_JOBS: Final = (
        "Code", "Job", "Customer", "Status", "Quoted", "Revenue", "Materials sold", "Accessories issued",
        "Other costs", "Profit",
    )  # fmt: skip
    HDR_DAY_BOOK: Final = ("Date", "Number", "Type", "Narration", "Account", "Debit", "Credit")

    SQL_BALANCES_CUSTOMER: Final = (
        "SELECT L.CUSTOMER_ID AS PARTY_ID, SUM(L.DEBIT - L.CREDIT) AS BALANCE FROM ACC_JOURNAL_LINE L "
        "JOIN ACC_JOURNAL_ENTRY E ON E.ID = L.ENTRY_ID AND E.EFFECTIVE_END_DATE IS NULL "
        "WHERE L.COMPANY_ID = :company_id AND L.ACCOUNT_ID = :account_id AND L.CUSTOMER_ID IS NOT NULL "
        "AND E.ENTRY_DATE <= CAST(:as_of AS DATE) AND L.EFFECTIVE_END_DATE IS NULL GROUP BY L.CUSTOMER_ID"
    )
    SQL_BALANCES_VENDOR: Final = (
        "SELECT L.VENDOR_ID AS PARTY_ID, SUM(L.DEBIT - L.CREDIT) AS BALANCE FROM ACC_JOURNAL_LINE L "
        "JOIN ACC_JOURNAL_ENTRY E ON E.ID = L.ENTRY_ID AND E.EFFECTIVE_END_DATE IS NULL "
        "WHERE L.COMPANY_ID = :company_id AND L.ACCOUNT_ID = :account_id AND L.VENDOR_ID IS NOT NULL "
        "AND E.ENTRY_DATE <= CAST(:as_of AS DATE) AND L.EFFECTIVE_END_DATE IS NULL GROUP BY L.VENDOR_ID"
    )
    SQL_OPEN_INVOICES: Final = (
        'SELECT I.ID AS ID, I.CUSTOMER_ID AS PARTY_ID, C.NAME AS PARTY_NAME, I."NUMBER" AS "NUMBER", '
        "I.DOC_DATE AS DOC_DATE, I.DUE_DATE AS DUE_DATE, I.TOTAL AS TOTAL, I.PAID AS PAID "
        "FROM ACC_SALES_INVOICE I JOIN ACC_CUSTOMER C ON C.ID = I.CUSTOMER_ID "
        "WHERE I.COMPANY_ID = :company_id AND I.STATUS = 'POSTED' AND I.TOTAL > I.PAID "
        'AND I.DOC_DATE <= CAST(:as_of AS DATE) AND I.EFFECTIVE_END_DATE IS NULL ORDER BY I.DUE_DATE, I."NUMBER"'
    )
    SQL_OPEN_BILLS: Final = (
        'SELECT B.ID AS ID, B.VENDOR_ID AS PARTY_ID, V.NAME AS PARTY_NAME, B."NUMBER" AS "NUMBER", '
        "B.DOC_DATE AS DOC_DATE, B.DUE_DATE AS DUE_DATE, B.TOTAL AS TOTAL, B.PAID AS PAID "
        "FROM ACC_PURCHASE_BILL B JOIN ACC_VENDOR V ON V.ID = B.VENDOR_ID "
        "WHERE B.COMPANY_ID = :company_id AND B.STATUS = 'POSTED' AND B.TOTAL > B.PAID "
        'AND B.DOC_DATE <= CAST(:as_of AS DATE) AND B.EFFECTIVE_END_DATE IS NULL ORDER BY B.DUE_DATE, B."NUMBER"'
    )
    SQL_LAST_RECEIPT: Final = (
        "SELECT CUSTOMER_ID AS PARTY_ID, MAX(DOC_DATE) AS LAST_DATE FROM ACC_RECEIPT WHERE COMPANY_ID = :company_id "
        "AND STATUS = 'POSTED' AND DOC_DATE <= CAST(:as_of AS DATE) AND EFFECTIVE_END_DATE IS NULL GROUP BY CUSTOMER_ID"
    )
    SQL_LAST_PAYMENT: Final = (
        "SELECT VENDOR_ID AS PARTY_ID, MAX(DOC_DATE) AS LAST_DATE FROM ACC_VENDOR_PAYMENT "
        "WHERE COMPANY_ID = :company_id AND STATUS = 'POSTED' AND DOC_DATE <= CAST(:as_of AS DATE) "
        "AND EFFECTIVE_END_DATE IS NULL GROUP BY VENDOR_ID"
    )
    SQL_ANALYSIS_SALES_PARTY: Final = (
        "SELECT X.PARTY_ID AS REF_KEY, MAX(P.NAME) AS LABEL, MAX(P.CODE) AS SUB, "
        "SUM(CASE WHEN X.SIGN > 0 THEN 1 ELSE 0 END) AS DOC_COUNT, SUM(X.SIGN * X.AMOUNT) AS AMOUNT, "
        "SUM(X.SIGN * X.COST) AS COST FROM ("
        "SELECT I.CUSTOMER_ID AS PARTY_ID, 1 AS SIGN, I.TOTAL AS AMOUNT, "
        "COALESCE((SELECT SUM(ROUND(L.QTY * COALESCE(L.UNIT_COST, 0), 3)) FROM ACC_SALES_INVOICE_LINE L "
        "WHERE L.SALES_INVOICE_ID = I.ID AND L.EFFECTIVE_END_DATE IS NULL), 0) AS COST "
        "FROM ACC_SALES_INVOICE I WHERE I.COMPANY_ID = :company_id AND I.STATUS = 'POSTED' AND I.IS_OPENING = 0 "
        "AND I.DOC_DATE BETWEEN CAST(:date_from AS DATE) AND CAST(:date_to AS DATE) AND I.EFFECTIVE_END_DATE IS NULL "
        "UNION ALL "
        "SELECT N.CUSTOMER_ID, -1, N.TOTAL, "
        "COALESCE((SELECT SUM(ROUND(L.QTY * COALESCE(L.UNIT_COST, 0), 3)) FROM ACC_CREDIT_NOTE_LINE L "
        "WHERE L.CREDIT_NOTE_ID = N.ID AND L.EFFECTIVE_END_DATE IS NULL), 0) "
        "FROM ACC_CREDIT_NOTE N WHERE N.COMPANY_ID = :company_id AND N.STATUS = 'POSTED' "
        "AND N.DOC_DATE BETWEEN CAST(:date_from AS DATE) AND CAST(:date_to AS DATE) AND N.EFFECTIVE_END_DATE IS NULL"
        ") X JOIN ACC_CUSTOMER P ON P.ID = X.PARTY_ID GROUP BY X.PARTY_ID ORDER BY AMOUNT DESC"
    )
    SQL_ANALYSIS_SALES_ITEM: Final = (
        "SELECT X.ITEM_ID AS REF_KEY, MAX(X.NAME_EN) AS LABEL, MAX(X.ITEM_CODE) AS SUB, "
        "COUNT(DISTINCT CASE WHEN X.SIGN > 0 THEN X.DOC_ID END) AS DOC_COUNT, SUM(X.SIGN * X.QTY) AS QTY, "
        "SUM(X.SIGN * X.AMOUNT) AS AMOUNT, SUM(X.SIGN * ROUND(X.QTY * COALESCE(X.UNIT_COST, 0), 3)) AS COST FROM ("
        "SELECT L.ITEM_ID, L.NAME_EN, L.ITEM_CODE, L.QTY, L.AMOUNT, L.UNIT_COST, I.ID AS DOC_ID, 1 AS SIGN "
        "FROM ACC_SALES_INVOICE_LINE L JOIN ACC_SALES_INVOICE I ON I.ID = L.SALES_INVOICE_ID "
        "WHERE I.COMPANY_ID = :company_id AND I.STATUS = 'POSTED' AND I.IS_OPENING = 0 "
        "AND I.DOC_DATE BETWEEN CAST(:date_from AS DATE) AND CAST(:date_to AS DATE) "
        "AND I.EFFECTIVE_END_DATE IS NULL AND L.EFFECTIVE_END_DATE IS NULL "
        "UNION ALL "
        "SELECT L.ITEM_ID, L.NAME_EN, L.ITEM_CODE, L.QTY, L.AMOUNT, L.UNIT_COST, N.ID, -1 "
        "FROM ACC_CREDIT_NOTE_LINE L JOIN ACC_CREDIT_NOTE N ON N.ID = L.CREDIT_NOTE_ID "
        "WHERE N.COMPANY_ID = :company_id AND N.STATUS = 'POSTED' "
        "AND N.DOC_DATE BETWEEN CAST(:date_from AS DATE) AND CAST(:date_to AS DATE) "
        "AND N.EFFECTIVE_END_DATE IS NULL AND L.EFFECTIVE_END_DATE IS NULL"
        ") X GROUP BY X.ITEM_ID ORDER BY AMOUNT DESC"
    )
    SQL_ANALYSIS_PURCHASES_PARTY: Final = (
        "SELECT X.PARTY_ID AS REF_KEY, MAX(P.NAME) AS LABEL, MAX(P.CODE) AS SUB, "
        "SUM(CASE WHEN X.SIGN > 0 THEN 1 ELSE 0 END) AS DOC_COUNT, SUM(X.SIGN * X.AMOUNT) AS AMOUNT FROM ("
        "SELECT B.VENDOR_ID AS PARTY_ID, 1 AS SIGN, B.TOTAL AS AMOUNT FROM ACC_PURCHASE_BILL B "
        "WHERE B.COMPANY_ID = :company_id AND B.STATUS = 'POSTED' AND B.IS_OPENING = 0 "
        "AND B.DOC_DATE BETWEEN CAST(:date_from AS DATE) AND CAST(:date_to AS DATE) AND B.EFFECTIVE_END_DATE IS NULL "
        "UNION ALL "
        "SELECT R.VENDOR_ID, -1, R.TOTAL FROM ACC_PURCHASE_RETURN R WHERE R.COMPANY_ID = :company_id "
        "AND R.STATUS = 'POSTED' AND R.DOC_DATE BETWEEN CAST(:date_from AS DATE) AND CAST(:date_to AS DATE) "
        "AND R.EFFECTIVE_END_DATE IS NULL"
        ") X JOIN ACC_VENDOR P ON P.ID = X.PARTY_ID GROUP BY X.PARTY_ID ORDER BY AMOUNT DESC"
    )
    SQL_ANALYSIS_PURCHASES_ITEM: Final = (
        "SELECT X.ITEM_ID AS REF_KEY, MAX(X.NAME_EN) AS LABEL, MAX(X.ITEM_CODE) AS SUB, "
        "COUNT(DISTINCT CASE WHEN X.SIGN > 0 THEN X.DOC_ID END) AS DOC_COUNT, SUM(X.SIGN * X.QTY) AS QTY, "
        "SUM(X.SIGN * X.AMOUNT) AS AMOUNT FROM ("
        "SELECT L.ITEM_ID, L.NAME_EN, L.ITEM_CODE, L.QTY, L.AMOUNT, B.ID AS DOC_ID, 1 AS SIGN "
        "FROM ACC_PURCHASE_BILL_LINE L JOIN ACC_PURCHASE_BILL B ON B.ID = L.PURCHASE_BILL_ID "
        "WHERE B.COMPANY_ID = :company_id AND B.STATUS = 'POSTED' AND B.IS_OPENING = 0 "
        "AND B.DOC_DATE BETWEEN CAST(:date_from AS DATE) AND CAST(:date_to AS DATE) "
        "AND B.EFFECTIVE_END_DATE IS NULL AND L.EFFECTIVE_END_DATE IS NULL "
        "UNION ALL "
        "SELECT L.ITEM_ID, L.NAME_EN, L.ITEM_CODE, L.QTY, L.AMOUNT, R.ID, -1 "
        "FROM ACC_PURCHASE_RETURN_LINE L JOIN ACC_PURCHASE_RETURN R ON R.ID = L.PURCHASE_RETURN_ID "
        "WHERE R.COMPANY_ID = :company_id AND R.STATUS = 'POSTED' "
        "AND R.DOC_DATE BETWEEN CAST(:date_from AS DATE) AND CAST(:date_to AS DATE) "
        "AND R.EFFECTIVE_END_DATE IS NULL AND L.EFFECTIVE_END_DATE IS NULL"
        ") X GROUP BY X.ITEM_ID ORDER BY AMOUNT DESC"
    )
    SQL_ANALYSIS: Final = {
        (SIDE_SALES, BY_PARTY): SQL_ANALYSIS_SALES_PARTY,
        (SIDE_SALES, BY_ITEM): SQL_ANALYSIS_SALES_ITEM,
        (SIDE_PURCHASES, BY_PARTY): SQL_ANALYSIS_PURCHASES_PARTY,
        (SIDE_PURCHASES, BY_ITEM): SQL_ANALYSIS_PURCHASES_ITEM,
    }
    SQL_STOCK: Final = (
        "SELECT I.ID AS ID, I.CODE AS CODE, I.NAME_EN AS NAME_EN, I.NAME_AR AS NAME_AR, I.UOM AS UOM, "
        "I.AVG_COST AS AVG_COST, "
        "COALESCE(SUM(CASE WHEN M.MOVE_DATE < CAST(:date_from AS DATE) THEN M.QTY END), 0) AS OPENING, "
        "COALESCE(SUM(CASE WHEN M.MOVE_DATE >= CAST(:date_from AS DATE) AND M.QTY > 0 THEN M.QTY END), 0) AS RECEIVED, "
        "COALESCE(-SUM(CASE WHEN M.MOVE_DATE >= CAST(:date_from AS DATE) AND M.QTY < 0 THEN M.QTY END), 0) AS ISSUED "
        "FROM ACC_ITEM I LEFT JOIN ACC_STOCK_MOVEMENT M ON M.ITEM_ID = I.ID AND M.EFFECTIVE_END_DATE IS NULL "
        "AND M.MOVE_DATE <= CAST(:date_to AS DATE) "
        "WHERE I.COMPANY_ID = :company_id AND I.KIND = 'STOCK' AND I.EFFECTIVE_END_DATE IS NULL "
        "GROUP BY I.ID, I.CODE, I.NAME_EN, I.NAME_AR, I.UOM, I.AVG_COST ORDER BY I.CODE"
    )
    SQL_JOB_COSTING: Final = (
        "SELECT J.ID AS ID, J.CODE AS CODE, J.NAME AS NAME, J.STATUS AS STATUS, MAX(C.NAME) AS CUSTOMER_NAME, "
        "(SELECT COALESCE(SUM(Q.TOTAL), 0) FROM ACC_QUOTATION Q WHERE Q.JOB_ID = J.ID AND Q.STATUS <> 'REJECTED' "
        "AND Q.EFFECTIVE_END_DATE IS NULL) AS QUOTED, "
        "COALESCE(SUM(CASE WHEN A.TYPE = 'INCOME' THEN L.CREDIT - L.DEBIT END), 0) AS REVENUE, "
        "COALESCE(SUM(CASE WHEN A.TYPE = 'EXPENSE' AND A.SYSTEM_KEY = 'COGS' THEN L.DEBIT - L.CREDIT END), 0) "
        "AS MATERIALS, "
        "COALESCE(SUM(CASE WHEN A.TYPE = 'EXPENSE' AND E.DOC_TYPE = 'MATERIAL_ISSUE' "
        "THEN L.DEBIT - L.CREDIT END), 0) AS ISSUED, "
        "COALESCE(SUM(CASE WHEN A.TYPE = 'EXPENSE' AND (A.SYSTEM_KEY IS NULL OR A.SYSTEM_KEY <> 'COGS') "
        "AND E.DOC_TYPE <> 'MATERIAL_ISSUE' THEN L.DEBIT - L.CREDIT END), 0) AS OTHER_COSTS "
        "FROM ACC_JOB J LEFT JOIN ACC_CUSTOMER C ON C.ID = J.CUSTOMER_ID "
        "LEFT JOIN ACC_JOURNAL_LINE L ON L.JOB_ID = J.ID AND L.EFFECTIVE_END_DATE IS NULL "
        "LEFT JOIN ACC_JOURNAL_ENTRY E ON E.ID = L.ENTRY_ID "
        "LEFT JOIN ACC_ACCOUNT A ON A.ID = L.ACCOUNT_ID "
        "WHERE J.COMPANY_ID = :company_id AND J.EFFECTIVE_END_DATE IS NULL "
        "GROUP BY J.ID, J.CODE, J.NAME, J.STATUS ORDER BY J.CODE"
    )
    #: Every revenue and cost line tagged to one job, in the summary's four buckets, so the detail adds up to it.
    SQL_JOB_LINES: Final = (
        'SELECT E.ENTRY_DATE AS "DATE", E."NUMBER" AS "NUMBER", E.DOC_TYPE AS DOC_TYPE, E.SOURCE_ID AS SOURCE_ID, '
        "A.CODE AS ACCOUNT_CODE, A.NAME AS ACCOUNT_NAME, L.MEMO AS MEMO, IT.NAME_EN AS ITEM_NAME, "
        "CASE WHEN A.TYPE = 'INCOME' THEN 'REVENUE' WHEN A.SYSTEM_KEY = 'COGS' THEN 'MATERIALS' "
        "WHEN E.DOC_TYPE = 'MATERIAL_ISSUE' THEN 'ISSUED' ELSE 'OTHER' END AS CATEGORY, "
        "CASE WHEN A.TYPE = 'INCOME' THEN L.CREDIT - L.DEBIT ELSE L.DEBIT - L.CREDIT END AS AMOUNT "
        "FROM ACC_JOURNAL_LINE L JOIN ACC_JOURNAL_ENTRY E ON E.ID = L.ENTRY_ID "
        "JOIN ACC_ACCOUNT A ON A.ID = L.ACCOUNT_ID "
        # Invoice and bill lines carry the item code as their memo; the item's name is shown beside it.
        "LEFT JOIN ACC_ITEM IT ON IT.COMPANY_ID = L.COMPANY_ID AND IT.CODE = L.MEMO AND IT.EFFECTIVE_END_DATE IS NULL "
        "WHERE L.COMPANY_ID = :company_id AND L.JOB_ID = :job_id AND A.TYPE IN ('INCOME', 'EXPENSE') "
        'AND L.EFFECTIVE_END_DATE IS NULL ORDER BY E.ENTRY_DATE, E."NUMBER", L.LINE_NO'
    )
    #: Materials sold to one job, item by item: the stock lines of its posted invoices at the cost they left stock
    #: at, less goods returned to stock on its credit notes. They add up to the job's cost of goods sold.
    SQL_JOB_MATERIALS: Final = (
        'SELECT I.DOC_DATE AS "DATE", I."NUMBER" AS "NUMBER", \'SALES_INVOICE\' AS DOC_TYPE, I.ID AS SOURCE_ID, '
        "L.LINE_NO AS LINE_NO, L.ITEM_ID AS ITEM_ID, L.ITEM_CODE AS ITEM_CODE, L.NAME_EN AS ITEM_NAME, L.UOM AS UOM, "
        "L.QTY AS QTY, L.UNIT_COST AS UNIT_COST, ROUND(L.QTY * L.UNIT_COST, 3) AS AMOUNT "
        "FROM ACC_SALES_INVOICE_LINE L JOIN ACC_SALES_INVOICE I ON I.ID = L.SALES_INVOICE_ID "
        "WHERE I.COMPANY_ID = :company_id AND I.JOB_ID = :job_id AND I.STATUS = 'POSTED' AND L.UNIT_COST IS NOT NULL "
        "AND L.EFFECTIVE_END_DATE IS NULL AND I.EFFECTIVE_END_DATE IS NULL "
        "UNION ALL "
        'SELECT N.DOC_DATE AS "DATE", N."NUMBER" AS "NUMBER", \'SALES_RETURN\' AS DOC_TYPE, N.ID AS SOURCE_ID, '
        "L.LINE_NO AS LINE_NO, L.ITEM_ID AS ITEM_ID, L.ITEM_CODE AS ITEM_CODE, L.NAME_EN AS ITEM_NAME, L.UOM AS UOM, "
        "-L.QTY AS QTY, L.UNIT_COST AS UNIT_COST, -ROUND(L.QTY * L.UNIT_COST, 3) AS AMOUNT "
        "FROM ACC_CREDIT_NOTE_LINE L JOIN ACC_CREDIT_NOTE N ON N.ID = L.CREDIT_NOTE_ID "
        "WHERE N.COMPANY_ID = :company_id AND N.JOB_ID = :job_id AND N.STATUS = 'POSTED' AND N.RESTOCK = 1 "
        "AND L.UNIT_COST IS NOT NULL AND L.EFFECTIVE_END_DATE IS NULL AND N.EFFECTIVE_END_DATE IS NULL "
        "ORDER BY 1, 2, 5"
    )
    #: Documents whose cost of goods the item lines above replace in the job detail.
    MATERIAL_DOC_TYPES: Final = (ACCOUNTS.SALES_INVOICE, ACCOUNTS.SALES_RETURN)
    CATEGORY_MATERIALS: Final = "MATERIALS"
    SOURCE_BILL: Final = "BILL"
    SOURCE_OPENING: Final = "OPENING"
    METER_JOB_MATERIALS: Final = "accounts.reports.job_materials"
    METER_LAST_BILLS: Final = "accounts.reports.job_last_bills"
    SQL_PURCHASES: Final = (
        "SELECT COALESCE(SUM(B.TOTAL), 0) FROM ACC_PURCHASE_BILL B WHERE B.COMPANY_ID = :company_id "
        "AND B.STATUS = 'POSTED' AND B.IS_OPENING = 0 AND B.DOC_DATE BETWEEN CAST(:date_from AS DATE) "
        "AND CAST(:date_to AS DATE) AND B.EFFECTIVE_END_DATE IS NULL"
    )
    SQL_STOCK_VALUE: Final = (
        "SELECT COALESCE(SUM(ROUND(STOCK_QTY * AVG_COST, 3)), 0) FROM ACC_ITEM WHERE COMPANY_ID = :company_id "
        "AND KIND = 'STOCK' AND EFFECTIVE_END_DATE IS NULL"
    )
    SQL_TOP_DEBTORS: Final = (
        "SELECT C.ID AS ID, C.NAME AS NAME, B.BALANCE AS BALANCE FROM ("
        "SELECT L.CUSTOMER_ID AS CID, SUM(L.DEBIT - L.CREDIT) AS BALANCE FROM ACC_JOURNAL_LINE L "
        "WHERE L.COMPANY_ID = :company_id AND L.ACCOUNT_ID = :account_id AND L.CUSTOMER_ID IS NOT NULL "
        "AND L.EFFECTIVE_END_DATE IS NULL GROUP BY L.CUSTOMER_ID HAVING SUM(L.DEBIT - L.CREDIT) > 0) B "
        "JOIN ACC_CUSTOMER C ON C.ID = B.CID ORDER BY B.BALANCE DESC FETCH FIRST :top_n ROWS ONLY"
    )

    METER_PNL: Final = "accounts.reports.profit_and_loss"
    METER_BALANCE_SHEET: Final = "accounts.reports.balance_sheet"
    METER_AGEING: Final = "accounts.reports.ageing"
    METER_AGEING_SQL: Final = "accounts.reports.ageing_sql"
    METER_ANALYSIS: Final = "accounts.reports.analysis"
    METER_ANALYSIS_SQL: Final = "accounts.reports.analysis_sql"
    METER_STOCK: Final = "accounts.reports.stock"
    METER_STOCK_SQL: Final = "accounts.reports.stock_sql"
    METER_JOBS: Final = "accounts.reports.job_costing"
    METER_JOBS_SQL: Final = "accounts.reports.job_costing_sql"
    METER_JOB_DETAIL: Final = "accounts.reports.job_costing_detail"
    METER_JOB_LINES_SQL: Final = "accounts.reports.job_costing_lines_sql"
    METER_ROUTE_JOB_DETAIL: Final = "accounts.reports.route.job_costing_detail"
    METER_EXPENSE_TAGS: Final = "accounts.reports.employee_vehicle_expenses"
    METER_EXPENSE_TAGS_SQL: Final = "accounts.reports.employee_vehicle_expenses_sql"
    METER_ROUTE_EXPENSE_TAGS: Final = "accounts.reports.route.employee_vehicle_expenses"
    #: Every expense line tagged to an employee or a vehicle in the period. A cancelled document's entry and its
    #: reversal are both left out, so a cancelled fuel payment shows nowhere instead of as a plus and a minus.
    SQL_EXPENSE_TAGS: Final = (
        'SELECT E.ENTRY_DATE AS "DATE", E."NUMBER" AS "NUMBER", E.DOC_TYPE AS DOC_TYPE, E.SOURCE_ID AS SOURCE_ID, '
        "A.ID AS ACCOUNT_ID, A.CODE AS ACCOUNT_CODE, A.NAME AS ACCOUNT_NAME, "
        "L.EMPLOYEE_ID AS EMPLOYEE_ID, P.EMPLOYEE_CODE AS EMPLOYEE_CODE, "
        "CASE WHEN P.ID IS NOT NULL THEN TRIM(P.FIRST_NAME || ' ' || P.LAST_NAME) END AS EMPLOYEE_NAME, "
        "L.VEHICLE_ID AS VEHICLE_ID, V.CODE AS VEHICLE_CODE, V.NAME AS VEHICLE_NAME, "
        "COALESCE(L.MEMO, E.NARRATION) AS DETAIL, L.DEBIT - L.CREDIT AS AMOUNT "
        "FROM ACC_JOURNAL_LINE L JOIN ACC_JOURNAL_ENTRY E ON E.ID = L.ENTRY_ID "
        "JOIN ACC_ACCOUNT A ON A.ID = L.ACCOUNT_ID "
        "LEFT JOIN ATT_EMPLOYEE P ON P.ID = L.EMPLOYEE_ID "
        "LEFT JOIN ACC_VEHICLE V ON V.ID = L.VEHICLE_ID "
        "WHERE L.COMPANY_ID = :company_id AND (L.EMPLOYEE_ID IS NOT NULL OR L.VEHICLE_ID IS NOT NULL) "
        "AND A.TYPE = 'EXPENSE' AND E.REVERSAL_OF IS NULL "
        "AND NOT EXISTS (SELECT 1 FROM ACC_JOURNAL_ENTRY R WHERE R.REVERSAL_OF = E.ID "
        "AND R.EFFECTIVE_END_DATE IS NULL) "
        "AND E.ENTRY_DATE BETWEEN CAST(:date_from AS DATE) AND CAST(:date_to AS DATE) "
        'AND L.EFFECTIVE_END_DATE IS NULL ORDER BY E.ENTRY_DATE, E."NUMBER", L.LINE_NO'
    )
    MSG_JOB_NOT_FOUND: Final = "Job not found"
    METER_ITEM_ACTIVITY: Final = "accounts.reports.item_activity"
    METER_ITEM_ACTIVITY_SQL: Final = "accounts.reports.item_activity_sql"
    METER_ROUTE_ITEM_ACTIVITY: Final = "accounts.reports.route.item_activity"
    MSG_ITEM_NOT_FOUND: Final = "Item not found"
    #: One item's purchases: posted bills (+) and purchase returns (-) with the vendor, opening documents excluded.
    SQL_ITEM_PURCHASES: Final = (
        'SELECT X.DOC_DATE AS "DATE", X.DOC_TYPE AS DOC_TYPE, X.DOC_ID AS DOCUMENT_ID, X."NUMBER" AS "NUMBER", '
        "V.ID AS PARTY_ID, V.CODE AS PARTY_CODE, V.NAME AS PARTY_NAME, X.SIGN * X.QTY AS QTY, X.RATE AS RATE, "
        "X.SIGN * X.AMOUNT AS AMOUNT FROM ("
        "SELECT B.DOC_DATE, 'PURCHASE_BILL' AS DOC_TYPE, B.ID AS DOC_ID, B.\"NUMBER\", B.VENDOR_ID, 1 AS SIGN, "
        "L.QTY, L.RATE, L.AMOUNT, B.CREATION_DATE FROM ACC_PURCHASE_BILL_LINE L "
        "JOIN ACC_PURCHASE_BILL B ON B.ID = L.PURCHASE_BILL_ID WHERE B.COMPANY_ID = :company_id "
        "AND L.ITEM_ID = :item_id AND B.STATUS = 'POSTED' AND B.IS_OPENING = 0 "
        "AND B.DOC_DATE BETWEEN CAST(:date_from AS DATE) AND CAST(:date_to AS DATE) "
        "AND B.EFFECTIVE_END_DATE IS NULL AND L.EFFECTIVE_END_DATE IS NULL "
        "UNION ALL "
        "SELECT R.DOC_DATE, 'PURCHASE_RETURN', R.ID, R.\"NUMBER\", R.VENDOR_ID, -1, L.QTY, L.RATE, L.AMOUNT, "
        "R.CREATION_DATE FROM ACC_PURCHASE_RETURN_LINE L JOIN ACC_PURCHASE_RETURN R ON R.ID = L.PURCHASE_RETURN_ID "
        "WHERE R.COMPANY_ID = :company_id AND L.ITEM_ID = :item_id AND R.STATUS = 'POSTED' "
        "AND R.DOC_DATE BETWEEN CAST(:date_from AS DATE) AND CAST(:date_to AS DATE) "
        "AND R.EFFECTIVE_END_DATE IS NULL AND L.EFFECTIVE_END_DATE IS NULL"
        ') X JOIN ACC_VENDOR V ON V.ID = X.VENDOR_ID ORDER BY X.DOC_DATE, X.CREATION_DATE, X."NUMBER"'
    )
    #: One item's sales: posted invoices (+) and credit notes (-) with the customer and the cost of what was sold.
    SQL_ITEM_SALES: Final = (
        'SELECT X.DOC_DATE AS "DATE", X.DOC_TYPE AS DOC_TYPE, X.DOC_ID AS DOCUMENT_ID, X."NUMBER" AS "NUMBER", '
        "C.ID AS PARTY_ID, C.CODE AS PARTY_CODE, C.NAME AS PARTY_NAME, X.SIGN * X.QTY AS QTY, X.RATE AS RATE, "
        "X.SIGN * X.AMOUNT AS AMOUNT, X.SIGN * ROUND(X.QTY * COALESCE(X.UNIT_COST, 0), 3) AS COST FROM ("
        "SELECT I.DOC_DATE, 'SALES_INVOICE' AS DOC_TYPE, I.ID AS DOC_ID, I.\"NUMBER\", I.CUSTOMER_ID, 1 AS SIGN, "
        "L.QTY, L.RATE, L.AMOUNT, L.UNIT_COST, I.CREATION_DATE FROM ACC_SALES_INVOICE_LINE L "
        "JOIN ACC_SALES_INVOICE I ON I.ID = L.SALES_INVOICE_ID WHERE I.COMPANY_ID = :company_id "
        "AND L.ITEM_ID = :item_id AND I.STATUS = 'POSTED' AND I.IS_OPENING = 0 "
        "AND I.DOC_DATE BETWEEN CAST(:date_from AS DATE) AND CAST(:date_to AS DATE) "
        "AND I.EFFECTIVE_END_DATE IS NULL AND L.EFFECTIVE_END_DATE IS NULL "
        "UNION ALL "
        "SELECT N.DOC_DATE, 'SALES_RETURN', N.ID, N.\"NUMBER\", N.CUSTOMER_ID, -1, L.QTY, L.RATE, L.AMOUNT, "
        "L.UNIT_COST, N.CREATION_DATE FROM ACC_CREDIT_NOTE_LINE L JOIN ACC_CREDIT_NOTE N ON N.ID = L.CREDIT_NOTE_ID "
        "WHERE N.COMPANY_ID = :company_id AND L.ITEM_ID = :item_id AND N.STATUS = 'POSTED' "
        "AND N.DOC_DATE BETWEEN CAST(:date_from AS DATE) AND CAST(:date_to AS DATE) "
        "AND N.EFFECTIVE_END_DATE IS NULL AND L.EFFECTIVE_END_DATE IS NULL"
        ') X JOIN ACC_CUSTOMER C ON C.ID = X.CUSTOMER_ID ORDER BY X.DOC_DATE, X.CREATION_DATE, X."NUMBER"'
    )
    METER_DASHBOARD: Final = "accounts.dashboard"
    METER_DASHBOARD_SQL: Final = "accounts.dashboard_sql"
    METER_ROUTE_DASHBOARD: Final = "accounts.reports.route_dashboard"
    METER_ROUTE_TRIAL_BALANCE: Final = "accounts.reports.route_trial_balance"
    METER_ROUTE_PNL: Final = "accounts.reports.route_profit_and_loss"
    METER_ROUTE_BALANCE_SHEET: Final = "accounts.reports.route_balance_sheet"
    METER_ROUTE_AGEING: Final = "accounts.reports.route_ageing"
    METER_ROUTE_ANALYSIS: Final = "accounts.reports.route_analysis"
    METER_ROUTE_STOCK: Final = "accounts.reports.route_stock"
    METER_ROUTE_JOBS: Final = "accounts.reports.route_job_costing"
    METER_ROUTE_DAY_BOOK: Final = "accounts.reports.route_day_book"
    METER_ROUTE_PRINT: Final = "accounts.reports.route_print"


class ACC_PRINT:
    """`src/app/api/accounts/reports/printing.py` -- A4 PDF documents (ACCOUNTS_API 11)."""

    QUOTATION: Final = "quotation"
    INVOICE: Final = "invoice"
    DELIVERY_NOTE: Final = "delivery-note"
    CREDIT_NOTE: Final = "credit-note"
    RECEIPT: Final = "receipt"
    VENDOR_PAYMENT: Final = "vendor-payment"
    BILL: Final = "bill"
    JOURNAL: Final = "journal"
    CONTRA: Final = "contra"
    STOCK_ADJUSTMENT: Final = "stock-adjustment"
    FORMAT_PDF: Final = "pdf"
    BLANK: Final = ""
    COMMA: Final = ", "
    PARTY: Final = "{code} - {name}"
    FILE_NAME: Final = "{number}.pdf"
    MSG_UNKNOWN_TYPE: Final = "Unknown document type"
    MSG_NOT_FOUND: Final = "Document not found"
    MSG_BAD_FORMAT: Final = "Only format=pdf is available for printing"
    TITLE_QUOTATION: Final = "Quotation"
    TITLE_INVOICE: Final = "Sales Invoice"
    TITLE_PROFORMA: Final = "Proforma Invoice"
    TITLE_DELIVERY_NOTE: Final = "Delivery Note"
    TITLE_CREDIT_NOTE: Final = "Credit Note"
    TITLE_RECEIPT: Final = "Receipt"
    TITLE_VENDOR_PAYMENT: Final = "Vendor Payment"
    TITLE_BILL: Final = "Purchase Bill"
    TITLE_JOURNAL: Final = "Journal Voucher"
    TITLE_CONTRA: Final = "Contra Voucher"
    TITLE_ADJUSTMENT: Final = "Stock Adjustment"
    LABEL_CUSTOMER: Final = "Customer"
    LABEL_VENDOR: Final = "Vendor"
    LABEL_DATE: Final = "Date"
    LABEL_DUE: Final = "Due date"
    LABEL_VALID_UNTIL: Final = "Valid until"
    LABEL_REFERENCE: Final = "Reference"
    LABEL_VENDOR_REF: Final = "Vendor invoice"
    LABEL_ADDRESS: Final = "Delivery address"
    LABEL_METHOD: Final = "Method"
    LABEL_REASON: Final = "Reason"
    LABEL_TOTAL: Final = "Total (KWD)"
    COL_NAME_AR: Final = "Arabic name"
    COLS_PRICED: Final = ("Code", "Item", "Arabic name", "Unit", "Qty", "Rate", "Amount")
    COLS_UNPRICED: Final = ("Code", "Item", "Arabic name", "Unit", "Qty")
    COLS_JOURNAL: Final = ("Code", "Account", "Memo", "Debit", "Credit")
    HEADING: Final = "{title} {number}"
    INFO_LINE: Final = "{label}: {value}"
    TOTAL_LINE: Final = "{label}: {amount}"
    STYLE_TITLE: Final = "Title"
    STYLE_HEADING: Final = "Heading2"
    STYLE_BODY: Final = "BodyText"
    CMD_BACKGROUND: Final = "BACKGROUND"
    CMD_TEXTCOLOR: Final = "TEXTCOLOR"
    CMD_FONTSIZE: Final = "FONTSIZE"
    CMD_GRID: Final = "GRID"
    HEADER_COLOR: Final = "#1f3a5f"
    FONT_SIZE: Final = 9
    STYLE_ARABIC: Final = "ArabicCell"
    GRID_WIDTH: Final = 0.5
    MARGIN: Final = 30
    FONT_BOLD: Final = "Helvetica-Bold"
    HALF: Final = 2
    WATERMARK_TEXT: Final = "CANCELLED"
    WATERMARK_SIZE: Final = 90
    WATERMARK_ALPHA: Final = 0.15
    WATERMARK_ANGLE: Final = 45
    METER_BUILD: Final = "accounts.print.build"
    METER_PRINT: Final = "accounts.print.document"


class ACC_MIGRATION:
    """`src/app/api/accounts/migration/` -- legacy data import (ACCOUNTS_API 12)."""

    TAG: Final = "accounts-migration"
    CHECK_PATH: Final = "/import/{kind}/check"
    IMPORT_PATH: Final = "/import/{kind}"
    CUSTOMERS: Final = "customers"
    VENDORS: Final = "vendors"
    ITEMS: Final = "items"
    OPEN_INVOICES: Final = "open-invoices"
    OPEN_BILLS: Final = "open-bills"
    ACCOUNT_BALANCES: Final = "account-balances"
    CLOSED_INVOICES: Final = "closed-invoices"
    QUOTATIONS: Final = "quotations"
    #: Final states an old quotation may arrive in; CONVERTED names the invoice it became.
    QT_STATUSES: Final = ("SENT", "ACCEPTED", "REJECTED", "CONVERTED")
    #: Accounts that come from customers, vendors or items, never from a balance row.
    BLOCKED_KEYS: Final = ("RECEIVABLES", "PAYABLES", "INVENTORY", "OPENING_EQUITY")
    BLANK: Final = ""
    COMMA: Final = ","
    NAME_MIN: Final = 2
    DATE_PATTERN: Final = r"\d{4}-\d{2}-\d{2}"
    EMAIL_PATTERN: Final = r"\S+@\S+\.\S+"
    MONEY: Final = "{amount} KWD"
    PAIR: Final = "{a}|{b}"
    BLANK_CODE: Final = "(blank)"
    LABEL_CUSTOMER: Final = "Customer"
    LABEL_VENDOR: Final = "Vendor"
    BILL_NUMBER: Final = "OB-{number}"
    SOURCE_BALANCES: Final = "opening-import-{id}"
    TARGET: Final = "Data import: {kind}"
    NOTE_INVOICE: Final = "Imported open invoice (old system)"
    NOTE_BILL: Final = "Imported open bill (old system)"
    NOTE_CLOSED_INVOICE: Final = "Imported paid invoice (old system)"
    NOTE_QUOTATION: Final = "Imported quotation (old system)"
    NARRATION_REPLACED: Final = "Opening balance replaced by imported documents: {name}"
    NARRATION_INVOICE: Final = "Opening invoice {number}: {name}"
    NARRATION_BILL: Final = "Opening bill {number}: {name}"
    NARRATION_BALANCES: Final = "Imported account opening balances"
    MSG_NO_ROWS: Final = "The file has no rows"
    MSG_PROBLEMS: Final = "{count} row(s) have problems. Fix them and check again."
    ERR_CODE_REQUIRED: Final = "Code is required"
    ERR_CODE_EXISTS: Final = "Code {code} already exists"
    ERR_CODE_TWICE: Final = "Code appears more than once in the file"
    ERR_NAME: Final = "Name is required"
    ERR_TERMS: Final = "Payment terms must be 0 to 365 days"
    ERR_EMAIL: Final = "Email is not valid"
    ERR_ITEM_EXISTS: Final = "Item {code} already exists"
    ERR_NAME_EN: Final = "English name is required"
    ERR_NAME_AR: Final = "Arabic name is required (Arabic script)"
    ERR_KIND: Final = "Type must be STOCK or SERVICE"
    ERR_PRICES: Final = "Prices must be numbers, zero or more"
    ERR_QTY: Final = "Opening quantity cannot be negative"
    ERR_SERVICE_STOCK: Final = "A service cannot have opening stock"
    ERR_PARTY: Final = "{label} {code} not found; import it first"
    ERR_NUMBER_INVOICE: Final = "Invoice number is required"
    ERR_NUMBER_BILL: Final = "Vendor invoice number is required"
    ERR_INVOICE_EXISTS: Final = "Invoice {number} already exists"
    ERR_BILL_EXISTS: Final = "Bill {number} from this vendor already exists"
    ERR_NUMBER_TWICE: Final = "Number appears more than once in the file"
    ERR_DATE: Final = "Date must be YYYY-MM-DD"
    ERR_DATE_FUTURE: Final = "Date cannot be in the future"
    ERR_DUE: Final = "Due date must be YYYY-MM-DD"
    ERR_DUE_BEFORE: Final = "Due date is before the date"
    ERR_AMOUNT: Final = "Amount must be more than zero"
    ERR_AMOUNT_OVER: Final = "Amount due {due} is more than the item total {total}"
    ERR_LINE_ITEM_MISSING: Final = "This document has more than one row, so every row needs an item_code"
    ERR_DIFFERS: Final = "{field} differs from row {row}, which has the same number: one number is one document"
    ERR_ADDRESS: Final = "Address is longer than {max} characters"
    ERR_REGISTRATION: Final = "Civil ID / CR number is longer than {max} characters"
    ERR_OPENING: Final = "Opening balance must be a number"
    ERR_ITEM_NOT_FOUND: Final = "Item {code} not found; import it first"
    ERR_LINE_QTY: Final = "Quantity must be more than zero"
    ERR_LINE_RATE: Final = "Rate must be a number, zero or more"
    ERR_NUMBER_REPEATED: Final = "Number {number} is already used on row {row}; each document needs its own number"
    ERR_NUMBER_APART: Final = (
        "Number {number} is already used on row {row}, with other documents in between; keep one document's rows "
        "together, or give each document its own number"
    )
    ERR_SERIES: Final = (
        "{number} is in Strata's own {prefix} numbering, which will give it to a new document later; "
        "change it in the file"
    )
    ERR_CLOSED_TOTAL: Final = "Amount {amount} differs from the item total {total}; leave it blank or match it"
    ERR_QT_NUMBER: Final = "Quotation number is required"
    ERR_QT_EXISTS: Final = "Quotation {number} already exists"
    ERR_VALID: Final = "valid_until must be YYYY-MM-DD"
    ERR_VALID_BEFORE: Final = "valid_until is before the date"
    ERR_QT_STATUS: Final = "Status must be SENT, ACCEPTED, REJECTED or CONVERTED"
    ERR_QT_LINE: Final = "Every row needs an item_code: a quotation lists what was offered"
    ERR_QT_INVOICE_NEEDED: Final = "A CONVERTED quotation needs the invoice_number it became"
    ERR_QT_INVOICE_ONLY: Final = "invoice_number is only for CONVERTED quotations"
    ERR_QT_INVOICE: Final = "Invoice {number} not found for this customer; import or post it first"
    ERR_QT_INVOICE_LINKED: Final = "Invoice {number} is already linked to a quotation"
    ERR_QT_INVOICE_TWICE: Final = "Invoice {number} is on more than one quotation in the file"
    ERR_ACCOUNT: Final = "Account {code} not found"
    ERR_GROUP: Final = "{code} is a group"
    ERR_CONTROL: Final = "{code} {name} comes from customers, vendors or items; import those instead"
    ERR_PNL: Final = "Bring over balance sheet accounts only; income and expenses start at zero"
    ERR_ACCOUNT_TWICE: Final = "Account appears more than once in the file"
    ERR_DEBIT_CREDIT: Final = "Debit and credit must be numbers, zero or more"
    ERR_BOTH: Final = "Give a debit or a credit, not both"
    ERR_NEITHER: Final = "Give a debit or a credit"
    NOTE_STOCK_VALUE: Final = "Opening stock value {value}"
    NOTE_REPLACES: Final = "Replaces {code}'s opening balance of {amount}"
    NOTE_OPENING: Final = "Opening balance {amount} posted against Opening Balance Equity"
    NOTE_LINES: Final = "{count} item line(s), total {total}"
    NOTE_PAID_BEFORE: Final = "{paid} was paid in the old system"
    NOTE_CLOSED: Final = "Paid in full in the old system: no amount due and no ledger entry"
    NOTE_QT_LINK: Final = "Linked to invoice {number}"
    NOTE_JOIN: Final = "; "
    #: Spreadsheet row of the first data row (row 1 is the header), so messages match what the user sees.
    FIRST_DATA_ROW: Final = 2
    #: Header columns that later rows of the same document may leave blank or repeat, never change.
    #: A bill's rows are grouped by vendor and number, so its vendor never differs.
    HEADER_FIELDS_INVOICE: Final = (
        ("party_code", "customer_code"),
        ("date", "date"),
        ("due_date", "due_date"),
        ("amount", "amount"),
        ("reference", "reference"),
    )
    HEADER_FIELDS_BILL: Final = (
        ("date", "date"),
        ("due_date", "due_date"),
        ("amount", "amount"),
        ("reference", "reference"),
    )
    HEADER_FIELDS_QUOTATION: Final = (
        ("party_code", "customer_code"),
        ("date", "date"),
        ("due_date", "valid_until"),
        ("status", "status"),
        ("invoice_number", "invoice_number"),
        ("reference", "reference"),
    )
    SUMMARY_DOCS: Final = "{count} documents, {total}"
    SUMMARY_BALANCES: Final = "Debits {debit}, credits {credit}"
    SUMMARY_DIFFERENCE: Final = "; the difference of {diff} goes to Opening Balance Equity"
    SUMMARY_ITEMS: Final = "{count} items, opening stock {value}"
    SUMMARY_COUNT: Final = "{count} {kind}"
    METER_CONTEXT: Final = "accounts.import.context"
    METER_CHECK: Final = "accounts.import.check"
    METER_IMPORT: Final = "accounts.import.run"
    METER_CLEAR_OPENING: Final = "accounts.import.clear_opening"
    METER_APPLY_PARTIES: Final = "accounts.import.apply_parties"
    METER_APPLY_ITEMS: Final = "accounts.import.apply_items"
    METER_APPLY_DOCS: Final = "accounts.import.apply_documents"
    METER_APPLY_BALANCES: Final = "accounts.import.apply_balances"
    METER_APPLY_QUOTATIONS: Final = "accounts.import.apply_quotations"
    METER_ROUTE_CHECK: Final = "accounts.import.route_check"
    METER_ROUTE_IMPORT: Final = "accounts.import.route_import"


# ── ACC_LEDGER end ──


class ARABIC:
    """`src/core/lib/arabic.py` -- Arabic text and font for PDFs."""

    FONT_NAME: Final = "ArabicFont"
    NO_FONT: Final = ""
    #: First existing file wins: Noto Naskh, DejaVu Sans (both Linux, the Docker image installs DejaVu), then
    #: the Windows and macOS system Arial. All of them carry Arabic glyphs and presentation forms.
    FONT_CANDIDATES: Final = (
        "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
    )
    METER_FONT: Final = "arabic.font_name"


class BRANDING:
    """`src/app/api/branding/` -- the signed-in tenant's logo (Configuration > Company, BrandingCard)."""

    PREFIX: Final = "/branding"
    TAG: Final = "branding"
    PATH: Final = ""
    LOGO_PATH: Final = "/logo"
    FORM_FILE: Final = "file"
    #: Stored in the database (a CLOB) and sent with every page load.
    MAX_BYTES: Final = 5 * 1024 * 1024
    #: Where logos used to be written on the server's disk; old files there are deleted on change.
    URL_PREFIX: Final = "/uploads"
    LOGO_DIR: Final = "logos"
    DATA_URL_FORMAT: Final = "data:{mime};base64,{data}"
    #: File signatures (magic numbers): the upload is accepted by what the bytes are, not by the name or content type.
    PNG_SIGNATURE: Final = b"\x89PNG\r\n\x1a\n"
    JPEG_SIGNATURE: Final = b"\xff\xd8\xff"
    MIME_PNG: Final = "image/png"
    MIME_JPEG: Final = "image/jpeg"
    MSG_EMPTY: Final = "Choose a logo file"
    MSG_TOO_BIG: Final = "Logo must be 5 MB or smaller"
    MSG_TYPE: Final = "Logo must be a PNG or JPG image"
    MSG_NO_TENANT: Final = "Only a company Admin or HR user has a logo to manage"
    TARGET: Final = "{name} logo"
    DETAIL_UPLOADED: Final = "Logo uploaded"
    DETAIL_REMOVED: Final = "Logo removed"
    LOG_REMOVE_FAILED: Final = "Could not delete old logo file {path}"
    METER_GET: Final = "branding.get"
    METER_UPLOAD: Final = "branding.upload"
    METER_REMOVE: Final = "branding.remove"
    METER_DETECT: Final = "branding.detect_type"
    METER_DELETE_FILE: Final = "storage.delete_file"
    METER_ROW: Final = "branding.tenant_row"
    METER_COMPANY_LOGO: Final = "branding.company_logo"


# ── COL begin (generated by rules/build_columns.py) ──
class COL:
    """Column / field names, so queries never spell one inline (R02)."""

    ABSENCE_DEDUCTION: Final = "absence_deduction"
    ABSENCE_DIVISOR: Final = "absence_divisor"
    ACCOUNT_CODE: Final = "account_code"
    ACCOUNT_ID: Final = "account_id"
    ACCOUNT_NAME: Final = "account_name"
    ACTION: Final = "action"
    ACTIVE_COMPANIES: Final = "active_companies"
    ADDRESS: Final = "address"
    ADVANCE_RECOVERY: Final = "advance_recovery"
    AGEING_BUCKETS: Final = "ageing_buckets"
    ALLOCATED: Final = "allocated"
    ALLOCATED_AT: Final = "allocated_at"
    ALLOCATED_BY: Final = "allocated_by"
    ALLOW_NEGATIVE_STOCK: Final = "allow_negative_stock"
    AMOUNT: Final = "amount"
    AMOUNT_DUE: Final = "amount_due"
    APPLIED: Final = "applied"
    ATTENTION: Final = "attention"
    AUTO_ABSENT: Final = "auto_absent"
    AVATAR_URL: Final = "avatar_url"
    AVG_COST: Final = "avg_cost"
    BALANCE: Final = "balance"
    BALANCE_QTY: Final = "balance_qty"
    BANK_ACCOUNT_NUMBER: Final = "bank_account_number"
    BANK_NAME: Final = "bank_name"
    BASIC_SALARY: Final = "basic_salary"
    BILL_ID: Final = "bill_id"
    BONUS: Final = "bonus"
    BOOK_BALANCE: Final = "book_balance"
    BREAK_END_TIME: Final = "break_end_time"
    BREAK_START_TIME: Final = "break_start_time"
    CACHE_CREATION_TOKENS: Final = "cache_creation_tokens"
    CACHE_READ_TOKENS: Final = "cache_read_tokens"
    CANCEL_REASON: Final = "cancel_reason"
    CANCELLED_AT: Final = "cancelled_at"
    CASUAL_LEAVE_DAYS: Final = "casual_leave_days"
    CHANNEL: Final = "channel"
    CITY: Final = "city"
    CIVIL_ID: Final = "civil_id"
    CLEARED_ON: Final = "cleared_on"
    CLOSING_RATE: Final = "closing_rate"
    CODE: Final = "code"
    COMPANIES: Final = "companies"
    COMPANY_ID: Final = "company_id"
    COMPANY_NAME: Final = "company_name"
    CONFIG: Final = "config"
    CONTACT: Final = "contact"
    CONTACT_PERSON: Final = "contact_person"
    CONTENT: Final = "content"
    COST: Final = "cost"
    COST_ACCOUNT_ID: Final = "cost_account_id"
    COUNTER_ACCOUNT_ID: Final = "counter_account_id"
    COUNTRY: Final = "country"
    CREATED_AT: Final = "created_at"
    CREATED_BY: Final = "created_by"
    CREATION_DATE: Final = "creation_date"
    CREDIT: Final = "credit"
    CREDIT_NOTE_ID: Final = "credit_note_id"
    CURRENCY_CODE: Final = "currency_code"
    CUSTOMER_ID: Final = "customer_id"
    DATA: Final = "data"
    DATE: Final = "date"
    DATE_OF_BIRTH: Final = "date_of_birth"
    DAYS_IN_MONTH: Final = "days_in_month"
    DEALLOCATED_AT: Final = "deallocated_at"
    DEALLOCATED_BY: Final = "deallocated_by"
    DEALLOCATION_REASON: Final = "deallocation_reason"
    DEBIT: Final = "debit"
    DECIMALS: Final = "decimals"
    DEDUCT_LATE: Final = "deduct_late"
    DELIVERY_ADDRESS: Final = "delivery_address"
    DELIVERY_LEAD_TIME: Final = "delivery_lead_time"
    DELIVERY_NOTE_ID: Final = "delivery_note_id"
    DEPARTMENT: Final = "department"
    DEPARTMENT_ID: Final = "department_id"
    DESCRIPTION: Final = "description"
    DESIGNATION: Final = "designation"
    DETAILS: Final = "details"
    DEVICE_COUNT: Final = "device_count"
    DEVICE_ID: Final = "device_id"
    DEVICE_NAME: Final = "device_name"
    DIFFERENCE: Final = "difference"
    DIRECTION_FIXED: Final = "direction_fixed"
    DISCOUNT: Final = "discount"
    DOC_DATE: Final = "doc_date"
    DOC_ID: Final = "doc_id"
    DOC_NUMBER: Final = "doc_number"
    DOC_TITLE: Final = "doc_title"
    DOC_TYPE: Final = "doc_type"
    DOCUMENT_COUNT: Final = "document_count"
    DOCUMENT_ID: Final = "document_id"
    DOCUMENT_TYPE: Final = "document_type"
    DUE_DATE: Final = "due_date"
    EARLY_OUT_THRESHOLD_MINUTES: Final = "early_out_threshold_minutes"
    EARNED_LEAVE_DAYS: Final = "earned_leave_days"
    EFFECTIVE_END_DATE: Final = "effective_end_date"
    EFFECTIVE_START_DATE: Final = "effective_start_date"
    EMAIL: Final = "email"
    EMPLOYEE_CODE: Final = "employee_code"
    EMPLOYEE_COUNT: Final = "employee_count"
    EMPLOYEE_ID: Final = "employee_id"
    EMPLOYEE_NAME: Final = "employee_name"
    EMPLOYEE_TYPE: Final = "employee_type"
    EMPLOYEES: Final = "employees"
    END_DATE: Final = "end_date"
    END_TIME: Final = "end_time"
    ENTERED_BY: Final = "entered_by"
    ENTRY_DATE: Final = "entry_date"
    ENTRY_ID: Final = "entry_id"
    EST_UNIT_COST: Final = "est_unit_cost"
    EXCHANGE_RATE: Final = "exchange_rate"
    EXPECTED_DATE: Final = "expected_date"
    FILE_NAME: Final = "file_name"
    FIRMWARE_VERSION: Final = "firmware_version"
    FIRST_NAME: Final = "first_name"
    FISCAL_YEAR_START_MONTH: Final = "fiscal_year_start_month"
    FULL_NAME: Final = "full_name"
    FX_ADJUSTMENT: Final = "fx_adjustment"
    FX_AMOUNT: Final = "fx_amount"
    FX_BALANCE: Final = "fx_balance"
    FX_DISCOUNT: Final = "fx_discount"
    FX_GAIN: Final = "fx_gain"
    FX_PAID: Final = "fx_paid"
    FX_RATE: Final = "fx_rate"
    FX_TOTAL: Final = "fx_total"
    GENERAL_NOTE: Final = "general_note"
    GRACE_PERIOD_MINUTES: Final = "grace_period_minutes"
    GROSS_PAY: Final = "gross_pay"
    HOLIDAY_DATE: Final = "holiday_date"
    HOLIDAY_MINUTES: Final = "holiday_minutes"
    HOLIDAY_RATE: Final = "holiday_rate"
    HOURS_PER_DAY: Final = "hours_per_day"
    HOUSING_ALLOWANCE: Final = "housing_allowance"
    HR_COUNT: Final = "hr_count"
    IBAN: Final = "iban"
    ID: Final = "id"
    INDEMNITY_ACCRUAL: Final = "indemnity_accrual"
    INDEMNITY_BALANCE: Final = "indemnity_balance"
    INDEMNITY_ELIGIBLE: Final = "indemnity_eligible"
    INDEMNITY_ON_ALLOWANCES: Final = "indemnity_on_allowances"
    INDEMNITY_OPENING: Final = "indemnity_opening"
    INPUT_TOKENS: Final = "input_tokens"
    INVOICE_COUNT: Final = "invoice_count"
    INVOICE_ID: Final = "invoice_id"
    IP_ADDRESS: Final = "ip_address"
    IS_ACTIVE: Final = "is_active"
    IS_BANK: Final = "is_bank"
    IS_CASH: Final = "is_cash"
    IS_GROUP: Final = "is_group"
    IS_OPENING: Final = "is_opening"
    IS_OVERNIGHT: Final = "is_overnight"
    IS_PROFORMA: Final = "is_proforma"
    IS_TRADING: Final = "is_trading"
    ISSUED_TO: Final = "issued_to"
    ITEM_CODE: Final = "item_code"
    ITEM_COUNT: Final = "item_count"
    ITEM_ID: Final = "item_id"
    JOB_ID: Final = "job_id"
    JOINING_DATE: Final = "joining_date"
    KEY_SLOT: Final = "key_slot"
    KIND: Final = "kind"
    LABEL: Final = "label"
    LAST_DATE: Final = "last_date"
    LAST_LOGIN: Final = "last_login"
    LAST_NAME: Final = "last_name"
    LAST_PUNCH: Final = "last_punch"
    LAST_SEEN: Final = "last_seen"
    LAST_UPDATE_DATE: Final = "last_update_date"
    LAST_UPDATED_BY: Final = "last_updated_by"
    LATE_DEDUCTION: Final = "late_deduction"
    LATE_GRACE_PERIOD_MINUTES: Final = "late_grace_period_minutes"
    LATE_MINUTES: Final = "late_minutes"
    LEAVE_DATE: Final = "leave_date"
    LEAVE_DAYS: Final = "leave_days"
    LEAVE_TYPE: Final = "leave_type"
    LINE_NO: Final = "line_no"
    LOCK_DATE: Final = "lock_date"
    LOG_DATE: Final = "log_date"
    LOGO: Final = "logo"
    LOGO_URL: Final = "logo_url"
    MAC_ADDRESS: Final = "mac_address"
    MARKED_BY: Final = "marked_by"
    MATERIAL_ISSUE_ID: Final = "material_issue_id"
    MEMO: Final = "memo"
    METHOD: Final = "method"
    MIME_TYPE: Final = "mime_type"
    MINIMUM_WORKING_HOURS: Final = "minimum_working_hours"
    MINIMUM_WORKING_HOURS_ENABLED: Final = "minimum_working_hours_enabled"
    MODEL: Final = "model"
    MODEL_NUMBER: Final = "model_number"
    MODULE: Final = "module"
    MONTH: Final = "month"
    MOVE_DATE: Final = "move_date"
    NAME: Final = "name"
    NAME_AR: Final = "name_ar"
    NAME_EN: Final = "name_en"
    NARRATION: Final = "narration"
    NET_PAY: Final = "net_pay"
    NEW_NUMBER: Final = "new_number"
    NEXT_NUMBER: Final = "next_number"
    NOTE: Final = "note"
    NOTES: Final = "notes"
    NUMBER: Final = "number"
    OFFLINE_DEVICES: Final = "offline_devices"
    OLD_NUMBER: Final = "old_number"
    ONLINE_DEVICES: Final = "online_devices"
    OPENING_BALANCE: Final = "opening_balance"
    OPENING_QTY: Final = "opening_qty"
    OPENING_RATE: Final = "opening_rate"
    OPERATION: Final = "operation"
    OT_DAY_DIVISOR: Final = "ot_day_divisor"
    OT_MINUTES: Final = "ot_minutes"
    OT_RATE: Final = "ot_rate"
    OTHER_ALLOWANCE: Final = "other_allowance"
    OTHER_DEDUCTION: Final = "other_deduction"
    OUTPUT_TOKENS: Final = "output_tokens"
    OVERTIME_ENABLED: Final = "overtime_enabled"
    OVERTIME_PAY: Final = "overtime_pay"
    OVERTIME_THRESHOLD_MINUTES: Final = "overtime_threshold_minutes"
    PADDING: Final = "padding"
    PAGE: Final = "page"
    PAGE_SIZE: Final = "page_size"
    PAID: Final = "paid"
    PAID_DATE: Final = "paid_date"
    PARENT_ID: Final = "parent_id"
    PARTY_ID: Final = "party_id"
    PARTY_NAME: Final = "party_name"
    PASSWORD: Final = "password"
    PASSWORD_HASH: Final = "password_hash"
    PAY_ACCOUNT_ID: Final = "pay_account_id"
    PAYMENT_ID: Final = "payment_id"
    PAYMENT_METHOD: Final = "payment_method"
    PAYMENT_TERMS: Final = "payment_terms"
    PAYMENT_TERMS_DAYS: Final = "payment_terms_days"
    PAYMENT_TYPE: Final = "payment_type"
    PERIOD_END: Final = "period_end"
    PERIOD_START: Final = "period_start"
    PHONE: Final = "phone"
    PIFSS_CEILING: Final = "pifss_ceiling"
    PIFSS_COVERED: Final = "pifss_covered"
    PIFSS_EMPLOYEE: Final = "pifss_employee"
    PIFSS_EMPLOYEE_PCT: Final = "pifss_employee_pct"
    PIFSS_EMPLOYER: Final = "pifss_employer"
    PIFSS_EMPLOYER_PCT: Final = "pifss_employer_pct"
    PIFSS_SALARY: Final = "pifss_salary"
    POSTED_AT: Final = "posted_at"
    POSTING_DATE: Final = "posting_date"
    PREFERRED_VENDOR_ID: Final = "preferred_vendor_id"
    PREFIX: Final = "prefix"
    PRINT_ACCENT: Final = "print_accent"
    PRINT_BANK_ACCOUNT_ID: Final = "print_bank_account_id"
    PRINT_FOOTER: Final = "print_footer"
    PRINT_HEADER: Final = "print_header"
    PRINT_LOGO: Final = "print_logo"
    PROFORMA_NUMBER: Final = "proforma_number"
    PROVIDER: Final = "provider"
    PUNCH_TIME: Final = "punch_time"
    PUNCH_TYPE: Final = "punch_type"
    PUNCHES: Final = "punches"
    PUNCHES_LAST7_DAYS: Final = "punches_last7_days"
    PUNCHES_TODAY: Final = "punches_today"
    PURCHASE_BILL_ID: Final = "purchase_bill_id"
    PURCHASE_ORDER_ID: Final = "purchase_order_id"
    PURCHASE_PRICE: Final = "purchase_price"
    PURCHASE_RETURN_ID: Final = "purchase_return_id"
    QTY: Final = "qty"
    QUOTATION_ID: Final = "quotation_id"
    QUOTE_BY: Final = "quote_by"
    RATE: Final = "rate"
    RATE_DATE: Final = "rate_date"
    REASON: Final = "reason"
    REASONING_TOKENS: Final = "reasoning_tokens"
    REFERENCE: Final = "reference"
    REGISTRATION_NO: Final = "registration_no"
    REGISTRATION_NUMBER: Final = "registration_number"
    REMINDER_DAYS_BEFORE: Final = "reminder_days_before"
    REMINDER_MESSAGE: Final = "reminder_message"
    REMINDER_REPEAT_DAYS: Final = "reminder_repeat_days"
    REORDER_LEVEL: Final = "reorder_level"
    REORDER_QTY: Final = "reorder_qty"
    REQUEST_DATE: Final = "request_date"
    REQUEST_ID: Final = "request_id"
    REQUESTED_AT: Final = "requested_at"
    REQUESTED_BY: Final = "requested_by"
    REQUESTED_BY_ID: Final = "requested_by_id"
    REQUESTED_BY_ROLE: Final = "requested_by_role"
    REST_DAY_MINUTES: Final = "rest_day_minutes"
    REST_DAY_RATE: Final = "rest_day_rate"
    RESTOCK: Final = "restock"
    REVALUATION_ID: Final = "revaluation_id"
    REVALUED_BALANCE: Final = "revalued_balance"
    REVERSAL_OF: Final = "reversal_of"
    REVIEW_COMMENT: Final = "review_comment"
    REVIEWED_AT: Final = "reviewed_at"
    REVIEWED_BY: Final = "reviewed_by"
    RFQ_DATE: Final = "rfq_date"
    RFQ_REFERENCE: Final = "rfq_reference"
    ROLE: Final = "role"
    RUN_ID: Final = "run_id"
    SALES_INVOICE_ID: Final = "sales_invoice_id"
    SECRET_HASH: Final = "secret_hash"
    SELLING_PRICE: Final = "selling_price"
    SENT_ON: Final = "sent_on"
    SERIAL_NUMBER: Final = "serial_number"
    SERVICE: Final = "service"
    SERVICE_START_DATE: Final = "service_start_date"
    SHIFT_ID: Final = "shift_id"
    SHIFT_NAME: Final = "shift_name"
    SICK_LEAVE_DAYS: Final = "sick_leave_days"
    SIZE_BYTES: Final = "size_bytes"
    SOURCE: Final = "source"
    SOURCE_ID: Final = "source_id"
    START_DATE: Final = "start_date"
    START_TIME: Final = "start_time"
    STATE: Final = "state"
    STATUS: Final = "status"
    STOCK_ADJUSTMENT_ID: Final = "stock_adjustment_id"
    STOCK_QTY: Final = "stock_qty"
    SUB_COMPANIES: Final = "sub_companies"
    SUB_COMPANY_COUNT: Final = "sub_company_count"
    SUB_COMPANY_ID: Final = "sub_company_id"
    SUB_COMPANY_NAME: Final = "sub_company_name"
    SYSTEM_KEY: Final = "system_key"
    TARGET: Final = "target"
    TARGET_ID: Final = "target_id"
    TIMEZONE: Final = "timezone"
    TOTAL: Final = "total"
    TOTAL_COMPANIES: Final = "total_companies"
    TOTAL_DEDUCTIONS: Final = "total_deductions"
    TOTAL_DEVICES: Final = "total_devices"
    TOTAL_DIFFERENCE: Final = "total_difference"
    TOTAL_EMPLOYEES: Final = "total_employees"
    TOTAL_GROSS: Final = "total_gross"
    TOTAL_INDEMNITY: Final = "total_indemnity"
    TOTAL_NET: Final = "total_net"
    TOTAL_PAGES: Final = "total_pages"
    TOTAL_PIFSS_EMPLOYER: Final = "total_pifss_employer"
    TOTAL_SUB_COMPANIES: Final = "total_sub_companies"
    TOTAL_TOKENS: Final = "total_tokens"
    TOTAL_USERS: Final = "total_users"
    TOTAL_WORK_MINUTES: Final = "total_work_minutes"
    TRANSPORT_ALLOWANCE: Final = "transport_allowance"
    TYPE: Final = "type"
    UNIQUE_EMPLOYEES_TODAY: Final = "unique_employees_today"
    UNIT_COST: Final = "unit_cost"
    UNPAID_DAYS: Final = "unpaid_days"
    UOM: Final = "uom"
    UPDATED_AT: Final = "updated_at"
    USAGE_ID: Final = "usage_id"
    USER_EMAIL: Final = "user_email"
    USER_ID: Final = "user_id"
    USER_NAME: Final = "user_name"
    USER_ROLE: Final = "user_role"
    USERNAME: Final = "username"
    VALID_UNTIL: Final = "valid_until"
    VALUE: Final = "value"
    VEHICLE_ID: Final = "vehicle_id"
    VENDOR_ID: Final = "vendor_id"
    VENDOR_REF: Final = "vendor_ref"
    VERIFY_MODE: Final = "verify_mode"
    WEEKLY_OFF: Final = "weekly_off"
    WORKING_DAYS: Final = "working_days"
    YEAR: Final = "year"


# ── COL end ──


class CHANGES:
    """`src/app/api/common/changes.py` -- activity-log descriptions of an update."""

    TPL_FIELD: Final = "{field}: {old} -> {new}"
    SEPARATOR: Final = "; "
    NO_CHANGES: Final = "No changes"
    EMPTY_VALUE: Final = "(empty)"


class LIMITS:
    """Field length limits shared by request bodies."""

    NAME_MAX: Final = 200
    CODE_MAX: Final = 50
    TEXT_MAX: Final = 500
    PASSWORD_MIN: Final = 8
    MINUTES_MAX: Final = 1440
    HOURS_MAX: Final = 24


class WEEKDAY:
    """Day names used by working days and weekly offs (spec 4.2, 5.4)."""

    MONDAY: Final = "MONDAY"
    TUESDAY: Final = "TUESDAY"
    WEDNESDAY: Final = "WEDNESDAY"
    THURSDAY: Final = "THURSDAY"
    FRIDAY: Final = "FRIDAY"
    SATURDAY: Final = "SATURDAY"
    SUNDAY: Final = "SUNDAY"
    #: In `date.weekday()` order (Monday = 0).
    ORDERED: Final = (MONDAY, TUESDAY, WEDNESDAY, THURSDAY, FRIDAY, SATURDAY, SUNDAY)
    DEFAULT_WORKING: Final = (MONDAY, TUESDAY, WEDNESDAY, THURSDAY, FRIDAY)
    MSG_INVALID: Final = "Working days must be MONDAY to SUNDAY"


class COMPANIES:
    """`src/app/api/companies/` -- companies (spec 4.1)."""

    PREFIX: Final = "/companies"
    TAG: Final = "companies"
    LIST_PATH: Final = ""
    ITEM_PATH: Final = "/{company_id}"
    STATUS_PATH: Final = "/{company_id}/status"
    PROFILE_PATH: Final = "/{company_id}/profile"
    SUB_COMPANIES_PATH: Final = "/{company_id}/sub-companies"
    LABEL: Final = "Company"
    LABEL_CODE: Final = "Company code"
    MODULES_PATH: Final = "/platform/companies/{company_id}/modules"
    SEARCH_COLUMNS: Final = ("name", "code")

    METER_LIST: Final = "companies.list"
    METER_GET: Final = "companies.get"
    METER_CREATE: Final = "companies.create"
    METER_UPDATE: Final = "companies.update"
    METER_SET_STATUS: Final = "companies.set_status"
    METER_UPDATE_PROFILE: Final = "companies.update_profile"
    METER_GET_MODULES: Final = "companies.get_modules"
    METER_SET_MODULES: Final = "companies.set_modules"
    METER_SEED_COMPANY: Final = "companies.seed_company"

    MSG_ONLY_SUPER_ADMIN_MODULES: Final = "Only a Super Admin can change modules"
    MSG_UNKNOWN_MODULE: Final = "Unknown module: {module}"
    MSG_UNKNOWN_FEATURE: Final = "Unknown feature: {feature}"
    ACTIVITY_MODULES_TARGET: Final = "{company}: modules"
    ACTIVITY_MODULE_ON: Final = "{label} on"
    ACTIVITY_MODULE_OFF: Final = "{label} off"
    ACTIVITY_NOTHING: Final = "No change"
    ACTIVITY_SEPARATOR: Final = " · "
    MSG_BAD_STATUS: Final = "Status must be one of: {values}"


class SUB_COMPANIES:
    """`src/app/api/sub_companies/` -- sub companies (spec 4.2)."""

    PREFIX: Final = "/sub-companies"
    TAG: Final = "sub-companies"
    LIST_PATH: Final = ""
    ITEM_PATH: Final = "/{sub_company_id}"
    STATUS_PATH: Final = "/{sub_company_id}/status"
    EMPLOYEES_PATH: Final = "/{sub_company_id}/employees"
    LABEL: Final = "Sub company"
    LABEL_CODE: Final = "Sub company code"
    LABEL_COMPANY: Final = "Company"
    SEARCH_COLUMNS: Final = ("name", "code")

    METER_LIST: Final = "sub_companies.list"
    METER_LIST_FOR_COMPANY: Final = "sub_companies.list_for_company"
    METER_GET: Final = "sub_companies.get"
    METER_CREATE: Final = "sub_companies.create"
    METER_UPDATE: Final = "sub_companies.update"
    METER_SET_STATUS: Final = "sub_companies.set_status"

    MSG_CANNOT_MOVE: Final = "A sub company cannot be moved to another company"
    MSG_BAD_TIMEZONE: Final = "Unknown time zone: {timezone}"
    MSG_COMPANY_INACTIVE: Final = "Select an active company"
    DEFAULT_TIMEZONE: Final = "Asia/Kuwait"


class USERS:
    """`src/app/api/users/` -- Admin and HR accounts (spec 4.3)."""

    PREFIX: Final = "/users"
    TAG: Final = "users"
    LIST_PATH: Final = ""
    ITEM_PATH: Final = "/{user_id}"
    STATUS_PATH: Final = "/{user_id}/status"
    LABEL: Final = "User"
    SEARCH_COLUMNS: Final = ("full_name", "email", "username")
    ACTIVITY_TARGET: Final = "{name} ({role})"

    METER_LIST: Final = "users.list"
    METER_GET: Final = "users.get"
    METER_CREATE: Final = "users.create"
    METER_UPDATE: Final = "users.update"
    METER_SET_STATUS: Final = "users.set_status"
    METER_CAN_MANAGE: Final = "users.can_manage"

    MSG_DUPLICATE_EMAIL: Final = "A user with this email already exists"
    MSG_DUPLICATE_USERNAME: Final = "A user with this username already exists"
    MSG_ONLY_SUPER_ADMIN_VIEWER: Final = "Only a Super Admin can create a read-only Super Admin"
    MSG_ADMIN_HR_ONLY: Final = "Admins can only create HR or Accountant users for their own company"
    MSG_CANNOT_MANAGE: Final = "You cannot change this user"
    MSG_ROLE_NOT_CREATABLE: Final = "Choose Super Admin (Read-only), Admin, HR or Accountant"
    MSG_COMPANY_REQUIRED: Final = "Select a company for this user"
    MSG_SUB_COMPANY_REQUIRED: Final = "Select a sub company for this HR user"
    MSG_SUB_COMPANY_MISMATCH: Final = "The sub company does not belong to the selected company"
    MSG_COMPANY_INACTIVE: Final = "Select an active company"
    CREATABLE_ROLES: Final = frozenset({ROLE.SUPER_ADMIN_VIEWER, ROLE.ADMIN, ROLE.HR, ROLE.ACCOUNTANT})
    #: The users an Admin sees, creates and manages in their company.
    ADMIN_MANAGED_ROLES: Final = (ROLE.HR, ROLE.ACCOUNTANT)
    FULL_NAME: Final = "{first} {last}"
    MSG_CANNOT_DEACTIVATE_SELF: Final = "You cannot deactivate your own account"
    MSG_OWN_PASSWORD: Final = "Change your own password from your profile, with your current password"
    ACTIVITY_PASSWORD_RESET: Final = "Password reset"
    ACTIVITY_OWN_PROFILE: Final = "Own profile"
    METER_PROFILE: Final = "users.profile"
    METER_PROFILE_UPDATE: Final = "users.profile_update"
    ACTIVITY_WITH_PASSWORD: Final = "{details}; password reset"


class ACTIVITY_LOGS:
    """`src/app/api/activity_logs/` -- the audit trail (spec 4.7)."""

    PREFIX: Final = "/activity-logs"
    TAG: Final = "activity-logs"
    LIST_PATH: Final = ""
    SEARCH_COLUMNS: Final = ("user_name", "target", "details", "module")
    ONE_DAY: Final = timedelta(days=1)
    NO_OFFSET: Final = timedelta(0)
    METER_LIST: Final = "activity_logs.list"


class DASHBOARD:
    """`src/app/api/dashboard/` (spec 4.8)."""

    PREFIX: Final = "/dashboard"
    TAG: Final = "dashboard"
    SUPER_ADMIN_PATH: Final = "/super-admin"
    ADMIN_PATH: Final = "/admin"
    HR_PATH: Final = "/hr"
    METER_SUPER_ADMIN: Final = "dashboard.super_admin"
    METER_ADMIN: Final = "dashboard.admin"
    METER_HR: Final = "dashboard.hr"
    SQL_SUPER_ADMIN_TOTALS: Final = (
        "SELECT "
        "(SELECT COUNT(*) FROM ATT_COMPANY WHERE EFFECTIVE_END_DATE IS NULL) AS TOTAL_COMPANIES, "
        "(SELECT COUNT(*) FROM ATT_COMPANY WHERE EFFECTIVE_END_DATE IS NULL AND STATUS = 'ACTIVE') "
        "AS ACTIVE_COMPANIES, "
        "(SELECT COUNT(*) FROM ATT_SUB_COMPANY WHERE EFFECTIVE_END_DATE IS NULL) AS TOTAL_SUB_COMPANIES, "
        "(SELECT COUNT(*) FROM ATT_EMPLOYEE WHERE EFFECTIVE_END_DATE IS NULL) AS TOTAL_EMPLOYEES, "
        "(SELECT COUNT(*) FROM ATT_USER WHERE EFFECTIVE_END_DATE IS NULL) AS TOTAL_USERS, "
        "(SELECT COUNT(*) FROM ATT_DEVICE_V) AS TOTAL_DEVICES, "
        "(SELECT COUNT(*) FROM ATT_DEVICE_V WHERE STATUS = 'ONLINE') AS ONLINE_DEVICES, "
        "(SELECT COUNT(*) FROM ATT_DEVICE_V WHERE STATUS = 'OFFLINE') AS OFFLINE_DEVICES "
        "FROM DUAL"
    )
    SQL_DEVICE_STATUS_COUNTS: Final = (
        "SELECT STATUS AS NAME, CAST(COUNT(*) AS NUMBER(10)) AS VALUE FROM ATT_DEVICE_V GROUP BY STATUS ORDER BY STATUS"
    )
    #: Companies created up to the end of each of the last N months (cumulative).
    SQL_COMPANY_TREND: Final = (
        "SELECT TO_CHAR(M.MONTH_START, 'Mon', 'NLS_DATE_LANGUAGE=ENGLISH') AS MONTH, "
        "CAST((SELECT COUNT(*) FROM ATT_COMPANY C WHERE C.EFFECTIVE_END_DATE IS NULL "
        "AND CAST(C.CREATION_DATE AS DATE) < ADD_MONTHS(M.MONTH_START, 1)) AS NUMBER(10)) AS COMPANIES "
        "FROM (SELECT ADD_MONTHS(TRUNC(CAST(SYSTIMESTAMP AT TIME ZONE 'UTC' AS DATE), 'MM'), 1 - LEVEL) "
        "AS MONTH_START FROM DUAL CONNECT BY LEVEL <= :months) M ORDER BY M.MONTH_START"
    )
    SQL_TOP_COMPANIES: Final = (
        "SELECT ID, NAME, EMPLOYEE_COUNT AS EMPLOYEES, SUB_COMPANY_COUNT AS SUB_COMPANIES FROM ATT_COMPANY_V "
        "ORDER BY EMPLOYEE_COUNT DESC, NAME FETCH FIRST 5 ROWS ONLY"
    )
    SQL_RECENT_ACTIVITY: Final = (
        'SELECT ID, ACTION, MODULE, TARGET, USER_NAME, "DATE" FROM ATT_ACTIVITY_LOG_V '
        'ORDER BY "DATE" DESC FETCH FIRST 6 ROWS ONLY'
    )
    TREND_MONTHS: Final = 6
    DEVICE_STATUS_COLORS: Final = {
        "ONLINE": "#10b981",
        "OFFLINE": "#ef4444",
        "UNALLOCATED": "#94a3b8",
        "MAINTENANCE": "#f59e0b",
    }
    DEFAULT_COLOR: Final = "#94a3b8"


class SETUP:
    """Shared by the Time Management setup features (departments, shifts, holidays, employees, settings)."""

    METER_ASSERT_COMPANY: Final = "setup.assert_company"
    MSG_SELECT_COMPANY: Final = "Select a company"
    MSG_SELECT_SUB_COMPANY: Final = "Select a sub company"
    LABEL_SUB_COMPANY: Final = "Sub company"
    LABEL_COMPANY: Final = "Company"
    ROLES_VIEW: Final = (ROLE.SUPER_ADMIN, ROLE.SUPER_ADMIN_VIEWER, ROLE.ADMIN, ROLE.HR)
    ROLES_MANAGE: Final = (ROLE.ADMIN, ROLE.HR)


class DEPARTMENTS:
    """`src/app/api/departments/` (spec 5.1)."""

    PREFIX: Final = "/departments"
    TAG: Final = "departments"
    LIST_PATH: Final = ""
    ITEM_PATH: Final = "/{department_id}"
    STATUS_PATH: Final = "/{department_id}/status"
    LABEL: Final = "Department"
    METER_LIST: Final = "departments.list"
    METER_GET: Final = "departments.get"
    METER_CREATE: Final = "departments.create"
    METER_UPDATE: Final = "departments.update"
    METER_SET_STATUS: Final = "departments.set_status"
    METER_DELETE: Final = "departments.delete"
    MSG_DUPLICATE: Final = 'A department named "{name}" already exists.'
    MSG_IN_USE: Final = 'Cannot delete "{name}": {count} employees are in it. Move them to another department first.'


class SHIFTS:
    """`src/app/api/shifts/` (spec 5.2)."""

    PREFIX: Final = "/shifts"
    TAG: Final = "shifts"
    LIST_PATH: Final = ""
    ITEM_PATH: Final = "/{shift_id}"
    STATUS_PATH: Final = "/{shift_id}/status"
    LABEL: Final = "Shift"
    TIME_PATTERN: Final = r"^([01]\d|2[0-3]):[0-5]\d$"
    METER_LIST: Final = "shifts.list"
    METER_GET: Final = "shifts.get"
    METER_CREATE: Final = "shifts.create"
    METER_UPDATE: Final = "shifts.update"
    METER_SET_STATUS: Final = "shifts.set_status"
    METER_DELETE: Final = "shifts.delete"
    METER_DERIVE: Final = "shifts.derive"
    METER_ASSERT_UNUSED: Final = "shifts.assert_unused"
    MSG_BREAK_PAIR: Final = "Give both break start and break end, or neither"
    MSG_SAME_TIMES: Final = "Shift start and end must differ"
    MSG_IN_USE_DELETE: Final = (
        'Cannot delete "{name}": {count} active employees are on it. Move them to another shift first.'
    )
    MSG_IN_USE_DEACTIVATE: Final = (
        'Cannot deactivate "{name}": {count} active employees are on it. Move them to another shift first.'
    )
    MSG_DUPLICATE: Final = 'A shift named "{name}" already exists in this sub company.'
    CLOCK_SEPARATOR: Final = ":"
    MINUTES_PER_HOUR: Final = 60
    MINUTES_PER_DAY: Final = 24 * 60
    DETAILS: Final = "{start} - {end}"


class HOLIDAYS:
    """`src/app/api/holidays/` (spec 5.3)."""

    PREFIX: Final = "/holidays"
    TAG: Final = "holidays"
    LIST_PATH: Final = ""
    ITEM_PATH: Final = "/{holiday_id}"
    LABEL: Final = "Holiday"
    METER_LIST: Final = "holidays.list"
    METER_GET: Final = "holidays.get"
    METER_CREATE: Final = "holidays.create"
    METER_UPDATE: Final = "holidays.update"
    METER_DELETE: Final = "holidays.delete"
    METER_ASSERT_FREE: Final = "holidays.assert_free_date"
    MSG_DUPLICATE: Final = "A holiday is already set on {date} for this sub company."
    ACTIVITY_DETAILS: Final = "{date}"


class SETTINGS:
    """`src/app/api/attendance_settings/` (spec 5.5)."""

    PREFIX: Final = "/attendance-settings"
    TAG: Final = "attendance-settings"
    PATH: Final = ""
    LABEL: Final = "Attendance settings"
    METER_GET: Final = "attendance_settings.get"
    METER_PUT: Final = "attendance_settings.put"
    METER_LOAD: Final = "attendance_settings.load"
    DEFAULT_LATE_GRACE: Final = 15
    DEFAULT_EARLY_OUT: Final = 15
    DEFAULT_MINIMUM_HOURS_ENABLED: Final = False
    DEFAULT_OVERTIME_THRESHOLD: Final = 30
    DEFAULT_OVERTIME_ENABLED: Final = True
    DEFAULT_AUTO_ABSENT: Final = False
    DEFAULT_CASUAL_LEAVE_DAYS: Final = 12
    DEFAULT_SICK_LEAVE_DAYS: Final = 10
    DEFAULT_EARNED_LEAVE_DAYS: Final = 15
    MAX_MINUTES: Final = 1440
    #: A yearly leave allowance can never exceed the days in a year.
    MAX_LEAVE_DAYS: Final = 366
    ACTIVITY_TARGET: Final = "Attendance settings"


class EMPLOYEES:
    """`src/app/api/employees/` (spec 5.4)."""

    PREFIX: Final = "/employees"
    TAG: Final = "employees"
    LIST_PATH: Final = ""
    ITEM_PATH: Final = "/{employee_id}"
    STATUS_PATH: Final = "/{employee_id}/status"
    SHIFT_PATH: Final = "/{employee_id}/shift"
    PICKER_PATH: Final = "/sub-companies/{sub_company_id}/employees"
    LABEL: Final = "Employee"
    LABEL_CODE: Final = "Employee code"
    LABEL_EMAIL: Final = "Email"
    SEARCH_COLUMNS: Final = ("full_name", "employee_code", "email")
    TYPE_FULL_TIME: Final = "FULL_TIME"
    TYPE_PART_TIME: Final = "PART_TIME"
    TYPE_CONTRACT: Final = "CONTRACT"
    TYPE_INTERN: Final = "INTERN"
    TYPES: Final = (TYPE_FULL_TIME, TYPE_PART_TIME, TYPE_CONTRACT, TYPE_INTERN)
    METER_LIST: Final = "employees.list"
    METER_LIST_FOR_SUB_COMPANY: Final = "employees.list_for_sub_company"
    METER_GET: Final = "employees.get"
    METER_CREATE: Final = "employees.create"
    METER_UPDATE: Final = "employees.update"
    METER_SET_STATUS: Final = "employees.set_status"
    METER_SET_SHIFT: Final = "employees.set_shift"
    METER_RESOLVE_SHIFT: Final = "employees.resolve_shift"
    METER_DEFAULT_SHIFT: Final = "employees.default_shift"
    #: Without the Time module nobody can create shifts, yet every employee needs one (attendance works from it if
    #: Time is switched on later), so the sub company gets this office-hours shift on its first employee.
    DEFAULT_SHIFT_NAME: Final = "General"
    DEFAULT_SHIFT_START: Final = "09:00"
    DEFAULT_SHIFT_END: Final = "17:00"
    METER_RESOLVE_DEPARTMENT: Final = "employees.resolve_department"
    MSG_BAD_TYPE: Final = "Employee type must be one of: {values}"
    MSG_SELECT_SHIFT: Final = "Select a shift for this employee"
    MSG_SHIFT_NOT_FOUND: Final = "Selected shift not found"
    MSG_SHIFT_MISMATCH: Final = "Shift does not belong to the selected sub company"
    MSG_SHIFT_INACTIVE: Final = "Select an active shift"
    MSG_DEPARTMENT_NOT_FOUND: Final = 'Department "{name}" not found'
    MSG_DUPLICATE_CODE: Final = 'Employee code "{value}" is already in use'
    MSG_DUPLICATE_EMAIL: Final = 'Email "{value}" is already in use'
    ACTIVITY_SHIFT: Final = "Shift: {old} -> {new}"
    ACTIVITY_DEPARTMENT: Final = "Department changed"
    TARGET: Final = "{code} {first} {last}"
    #: Nullable fields a client may clear by sending an explicit null.
    CLEARABLE: Final = frozenset({"phone", "date_of_birth", "address", "designation", "department"})


class ATT:
    """Attendance engine and endpoints (spec 6, 9). Values with a reason are decisions D5-D13 of the spec."""

    # status of a day
    PRESENT: Final = "PRESENT"
    ABSENT: Final = "ABSENT"
    LATE: Final = "LATE"
    EARLY_OUT: Final = "EARLY_OUT"
    INCOMPLETE: Final = "INCOMPLETE"
    HOLIDAY: Final = "HOLIDAY"
    WEEKLY_OFF: Final = "WEEKLY_OFF"
    ON_LEAVE: Final = "ON_LEAVE"
    STATUSES: Final = (PRESENT, ABSENT, LATE, EARLY_OUT, INCOMPLETE, HOLIDAY, WEEKLY_OFF, ON_LEAVE)
    #: "Present" on every screen means attended at all.
    ATTENDED: Final = (PRESENT, LATE, EARLY_OUT)
    # punch direction
    IN: Final = "IN"
    OUT: Final = "OUT"
    # manual entries / leave marks
    SOURCE_MANUAL: Final = "MANUAL"
    SOURCE_REGULARIZATION: Final = "REGULARIZATION"
    SOURCE_MISSING_PUNCH: Final = "MISSING_PUNCH"
    LEAVE_DIRECT: Final = "DIRECT"
    LEAVE_REQUEST: Final = "REQUEST"
    MANUAL_DEVICE_ID: Final = "MANUAL"
    MANUAL_DEVICE_NAME: Final = "Manual Entry"
    # time arithmetic
    MINUTES_PER_HOUR: Final = 60
    MINUTES_PER_DAY: Final = 24 * 60
    SECONDS_PER_MINUTE: Final = 60
    #: D11: punches after midnight up to shift end + this many minutes belong to the shift's start date.
    OVERNIGHT_BUFFER_MINUTES: Final = 4 * 60
    #: D10: taps closer than this (same employee) count once.
    DUPLICATE_TAP_MINUTES: Final = 1
    CLOCK_FORMAT: Final = "%H:%M"
    CLOCK_SEPARATOR: Final = ":"
    KEY_PUNCH_IN: Final = "punchIn"
    KEY_PUNCH_OUT: Final = "punchOut"
    ALTERNATE_EVERY: Final = 2
    DATE_FORMAT: Final = "%Y-%m-%d"
    # routes
    PREFIX: Final = "/attendance"
    TAG: Final = "attendance"
    DAILY_PATH: Final = "/daily"
    MONTHLY_PATH: Final = "/monthly"
    EMPLOYEE_PATH: Final = "/employees/{employee_id}"
    DAY_PATH: Final = "/employees/{employee_id}/days/{day}"
    MANUAL_PATH: Final = "/employees/{employee_id}/days/{day}/manual"
    LEAVE_MARK_PATH: Final = "/employees/{employee_id}/days/{day}/leave-mark"
    LABEL: Final = "Attendance"
    LABEL_DAY: Final = "Attendance record"
    LABEL_MANUAL: Final = "Manual entry"
    METER_DAILY: Final = "attendance.daily"
    METER_MONTHLY: Final = "attendance.monthly"
    METER_EMPLOYEE_MONTH: Final = "attendance.employee_month"
    METER_DAY: Final = "attendance.day"
    METER_BUILD: Final = "attendance.build"
    METER_LOAD: Final = "attendance.load_inputs"
    METER_GET_MANUAL: Final = "attendance.get_manual"
    METER_SAVE_MANUAL: Final = "attendance.save_manual"
    METER_DELETE_MANUAL: Final = "attendance.delete_manual"
    METER_LEAVE_MARK: Final = "attendance.leave_mark"
    METER_LEAVE_UNMARK: Final = "attendance.leave_unmark"
    METER_REGISTER_PUNCH: Final = "attendance.apply_punch"
    # messages
    MSG_FUTURE: Final = "Cannot enter attendance for a future date"
    MSG_BEFORE_JOINING: Final = "Date is before the employee joined"
    MSG_NEED_PUNCH: Final = "At least one punch time is required"
    MSG_MANUAL_EXISTS: Final = (
        "This day already has a manual entry. Open it from the attendance detail page and edit it instead."
    )
    MSG_NO_MANUAL: Final = "No manual entry exists for this day"
    MSG_NO_MANUAL_ENTRY: Final = "Manual entry"
    MSG_BAD_CLOCK: Final = "Punch times must be HH:mm"
    MSG_REASON_SHORT: Final = "Please provide a reason (min 5 characters)"
    MSG_NOT_ABSENT: Final = "Only a day currently marked Absent can be flagged as leave"
    MSG_REQUEST_LEAVE: Final = "This leave came from an approved request and cannot be undone here"
    MSG_NO_LEAVE_MARK: Final = "No leave mark exists for this day"
    MSG_BAD_MONTH: Final = "month must be 1-12"
    REASON_MIN_LENGTH: Final = 5
    MONTH_MIN: Final = 1
    MONTH_MAX: Final = 12
    LAST_DAY_OF_YEAR: Final = 31
    # activity log
    ACTIVITY_TARGET: Final = "{name} ({code}) - {day}"
    ACTIVITY_LEAVE: Final = "{leave_type}: {reason}"
    # dashboards / stats
    TREND_DAYS: Final = 7
    WEEKDAY_SHORT_FORMAT: Final = "%a"
    # engine tie-break in sorted output
    SORT_NOTHING: Final = 0
    PUNCH_LOOKAHEAD_DAYS: Final = 2
    RECORD_ID: Final = "{employee}_{day}"
    MANUAL_ID: Final = "manual-{employee}-{day}-{index}"


class LEAVES:
    """Leave types, quotas and balances (spec 6.4, 7)."""

    CASUAL: Final = "CASUAL"
    SICK: Final = "SICK"
    EARNED: Final = "EARNED"
    UNPAID: Final = "UNPAID"
    TYPES: Final = (CASUAL, SICK, EARNED, UNPAID)
    TYPE_PATTERN: Final = "^(CASUAL|SICK|EARNED|UNPAID)$"
    #: D8: yearly quotas come from the company's attendance settings; the field holding each one. UNPAID has none.
    QUOTA_FIELDS: Final = {CASUAL: COL.CASUAL_LEAVE_DAYS, SICK: COL.SICK_LEAVE_DAYS, EARNED: COL.EARNED_LEAVE_DAYS}
    MAX_SPAN_DAYS: Final = 60


class REQ:
    """`src/app/api/requests/` -- regularization, missing punch and leave requests (spec 7)."""

    PREFIX: Final = "/requests"
    TAG: Final = "requests"
    LIST_PATH: Final = ""
    REVIEW_PATH: Final = "/{request_id}/review"
    CANCEL_PATH: Final = "/{request_id}/cancel"
    BALANCES_PREFIX: Final = "/leave-balances"
    LABEL: Final = "Request"
    LABEL_EMPLOYEE: Final = "Employee"
    SEARCH_COLUMNS: Final = ("employee_name", "employee_code", "reason")
    REGULARIZATION: Final = "REGULARIZATION"
    MISSING_PUNCH: Final = "MISSING_PUNCH"
    LEAVE: Final = "LEAVE"
    TYPES: Final = (REGULARIZATION, MISSING_PUNCH, LEAVE)
    CORRECTIONS: Final = (REGULARIZATION, MISSING_PUNCH)
    PENDING: Final = "PENDING"
    APPROVED: Final = "APPROVED"
    REJECTED: Final = "REJECTED"
    CANCELLED: Final = "CANCELLED"
    DECISIONS: Final = (APPROVED, REJECTED)
    DECISION_PATTERN: Final = "^(APPROVED|REJECTED)$"
    TYPE_LABELS: Final = {REGULARIZATION: "Regularization", MISSING_PUNCH: "Missing punch", LEAVE: "Leave"}
    FEATURE_OF: Final = {
        REGULARIZATION: MODULES.TIME_REQUESTS,
        MISSING_PUNCH: MODULES.TIME_REQUESTS,
        LEAVE: MODULES.TIME_LEAVES,
    }
    METER_LIST: Final = "requests.list"
    METER_CREATE: Final = "requests.create"
    METER_REVIEW: Final = "requests.review"
    METER_CANCEL: Final = "requests.cancel"
    METER_GET: Final = "requests.get"
    METER_VALIDATE_CORRECTION: Final = "requests.validate_correction"
    METER_VALIDATE_LEAVE: Final = "requests.validate_leave"
    METER_APPLY: Final = "requests.apply"
    METER_REVOKE: Final = "requests.revoke"
    METER_BALANCES: Final = "requests.balances"
    METER_WORKING_DAYS: Final = "requests.working_days"
    METER_CHARGED: Final = "requests.charged_by_year"
    MSG_REASON_SHORT: Final = "Reason must be at least 5 characters"
    MSG_BAD_TYPE: Final = "Type must be REGULARIZATION, MISSING_PUNCH or LEAVE"
    MSG_FUTURE: Final = "Cannot correct attendance for a future date"
    MSG_NEED_PUNCH: Final = "Enter at least one punch time"
    MSG_PENDING_EXISTS: Final = "A pending request already exists for this employee and date"
    MSG_NO_MISSING_PUNCH: Final = "This day has no missing punch. Use a regularization request instead."
    MSG_LEAVE_TYPE: Final = "Select a leave type"
    MSG_END_BEFORE_START: Final = "End date cannot be before start date"
    MSG_TOO_LONG: Final = "Leave cannot span more than 60 days"
    MSG_NO_WORKING_DAYS: Final = "Selected dates fall entirely on weekly offs or holidays"
    MSG_OVERLAP: Final = "This overlaps an existing leave request for the employee"
    MSG_WORKED: Final = "The employee has attendance on {dates}. Leave cannot cover days they worked."
    MSG_BALANCE: Final = "Only {left} day(s) of {leave_type} leave remaining for {year}"
    MSG_ONLY_ADMIN_REVIEWS: Final = "Only an Admin can approve or reject requests"
    MSG_ALREADY: Final = "Request is already {status}"
    MSG_COMMENT_REQUIRED: Final = "A comment is required to reject"
    MSG_OWN_ONLY: Final = "You can only withdraw requests you raised"
    MSG_ONLY_PENDING: Final = "Only pending requests can be cancelled"
    COMMENT_MIN_LENGTH: Final = 3
    COMMENT_AUTO: Final = "Auto-approved (raised by Admin)"
    COMMENT_REVOKED: Final = "Leave revoked"
    REASON_APPROVED: Final = "{type} approved: {reason}"
    DATES_SEPARATOR: Final = ", "
    ACTIVITY_TARGET: Final = "{type}: {name} ({code}) - {day}"
    ACTIVITY_DETAILS_LEAVE: Final = "{leave_type}, {days} day(s)"
    ACTIVITY_COMMENT: Final = "{status}: {comment}"
    SORT_NEWEST: Final = "requested_at"


class BALANCES:
    """`src/app/api/leave_balances/` (spec 7.2)."""

    PATH: Final = "/leave-balances"
    TAG: Final = "leave-balances"
    METER_LIST: Final = "leave_balances.list"
    KEY_TOTAL: Final = "total"
    LIST_PATH: Final = ""


class DEVICES:
    """`src/app/api/devices/` (spec 4.4, 4.5) and the gateway below it."""

    PREFIX: Final = "/devices"
    TAG: Final = "devices"
    LIST_PATH: Final = ""
    UNALLOCATED_PATH: Final = "/unallocated"
    ALLOCATIONS_PATH: Final = "/allocations"
    ITEM_PATH: Final = "/{device_id}"
    ALLOCATE_PATH: Final = "/{device_id}/allocate"
    DEALLOCATE_PATH: Final = "/{device_id}/deallocate"
    DEVICE_ALLOCATIONS_PATH: Final = "/{device_id}/allocations"
    STATS_PATH: Final = "/{device_id}/stats"
    PUNCH_LOGS_PATH: Final = "/{device_id}/punch-logs"
    LABEL: Final = "Device"
    ONLINE: Final = "ONLINE"
    OFFLINE: Final = "OFFLINE"
    UNALLOCATED: Final = "UNALLOCATED"
    MAINTENANCE: Final = "MAINTENANCE"
    SETTABLE_STATUSES: Final = (ONLINE, MAINTENANCE)
    SEARCH_COLUMNS: Final = ("device_id", "name", "serial_number")
    LOG_SEARCH_COLUMNS: Final = ("employee_name", "employee_code")
    METER_LIST: Final = "devices.list"
    METER_UNALLOCATED: Final = "devices.unallocated"
    METER_GET: Final = "devices.get"
    METER_CREATE: Final = "devices.create"
    METER_UPDATE: Final = "devices.update"
    METER_ALLOCATE: Final = "devices.allocate"
    METER_DEALLOCATE: Final = "devices.deallocate"
    METER_ALLOCATIONS: Final = "devices.allocations"
    METER_STATS: Final = "devices.stats"
    METER_PUNCH_LOGS: Final = "devices.punch_logs"
    MSG_COMPANY_INACTIVE: Final = "Select an active company"
    MSG_SUB_COMPANY_INACTIVE: Final = "Select an active sub company"
    MSG_SUB_COMPANY_MISMATCH: Final = "The sub company does not belong to the selected company"
    MSG_ALREADY_ALLOCATED: Final = "Device is already allocated to this sub company"
    MSG_NOT_ALLOCATED: Final = "Device is not allocated"
    MSG_BAD_STATUS: Final = "Status can only be set to ONLINE or MAINTENANCE"
    MSG_DUPLICATE: Final = "A device with this {field} already exists"
    REALLOCATED_REASON: Final = "Re-allocated to another sub company"
    ACTIVITY_ALLOCATED: Final = "{company} / {sub}"
    SQL_STATS: Final = (
        "SELECT COUNT(CASE WHEN PUNCH_TIME >= :today_start AND PUNCH_TIME < :tomorrow_start THEN 1 END) "
        "AS PUNCHES_TODAY, "
        "COUNT(CASE WHEN PUNCH_TIME >= :week_start AND PUNCH_TIME < :tomorrow_start THEN 1 END) "
        "AS PUNCHES_LAST7_DAYS, "
        "COUNT(DISTINCT CASE WHEN PUNCH_TIME >= :today_start AND PUNCH_TIME < :tomorrow_start THEN EMPLOYEE_CODE END) "
        "AS UNIQUE_EMPLOYEES_TODAY, "
        "MAX(PUNCH_TIME) AS LAST_PUNCH "
        "FROM ATT_PUNCH WHERE DEVICE_ID = :device_id AND EFFECTIVE_END_DATE IS NULL"
        " AND (:company_id IS NULL OR COMPANY_ID = :company_id)"
    )
    WEEK_DAYS: Final = 6
    SORT_PUNCH_TIME: Final = "punch_time"


class GATEWAY:
    """`src/app/api/device_gateway/` (spec 8): what the biometric devices call. No JWT; device secret instead."""

    PREFIX: Final = "/device-gateway"
    TAG: Final = "device-gateway"
    HEARTBEAT_PATH: Final = "/heartbeat"
    PUNCHES_PATH: Final = "/punches"
    HEADER_SERIAL: Final = "X-Device-Serial"
    HEADER_SECRET: Final = "X-Device-Secret"
    METER_AUTH: Final = "gateway.authenticate"
    METER_HEARTBEAT: Final = "gateway.heartbeat"
    METER_PUNCHES: Final = "gateway.punches"
    METER_STORE: Final = "gateway.store_punch"
    METER_REASSIGN: Final = "gateway.reassign_directions"
    MSG_BAD_DEVICE: Final = "Unknown device or wrong secret"
    ACTOR: Final = "device-gateway"
    SQL_GET_SECRET: Final = (
        "SELECT ID, SECRET_HASH, STATUS, COMPANY_ID, SUB_COMPANY_ID FROM ATT_DEVICE "
        "WHERE LOWER(SERIAL_NUMBER) = LOWER(:serial) AND EFFECTIVE_END_DATE IS NULL"
    )
    SQL_HEARTBEAT: Final = (
        "UPDATE ATT_DEVICE SET LAST_SEEN = SYSTIMESTAMP, IP_ADDRESS = COALESCE(:ip, IP_ADDRESS), "
        "FIRMWARE_VERSION = COALESCE(:firmware, FIRMWARE_VERSION), "
        "STATUS = CASE WHEN STATUS IN ('OFFLINE', 'ONLINE') THEN 'ONLINE' ELSE STATUS END, "
        "LAST_UPDATED_BY = :actor, LAST_UPDATE_DATE = SYSTIMESTAMP WHERE ID = :id"
    )
    SQL_TOUCH_LAST_PUNCH: Final = (
        "UPDATE ATT_DEVICE SET LAST_PUNCH = :moment, LAST_SEEN = SYSTIMESTAMP, "
        "STATUS = CASE WHEN STATUS IN ('OFFLINE', 'ONLINE') THEN 'ONLINE' ELSE STATUS END WHERE ID = :id"
    )
    SQL_DAY_PUNCHES: Final = (
        "SELECT ID, PUNCH_TIME, PUNCH_TYPE FROM ATT_PUNCH WHERE EMPLOYEE_ID = :employee_id "
        "AND PUNCH_TIME >= :lower AND PUNCH_TIME < :upper AND APPLIED = 1 AND EFFECTIVE_END_DATE IS NULL "
        "ORDER BY PUNCH_TIME"
    )
    SQL_SET_DIRECTION: Final = "UPDATE ATT_PUNCH SET PUNCH_TYPE = :kind WHERE ID = :id"
    SQL_INSERT_PUNCH: Final = (
        "INSERT INTO ATT_PUNCH (ID, DEVICE_ID, COMPANY_ID, SUB_COMPANY_ID, EMPLOYEE_CODE, EMPLOYEE_ID, PUNCH_TIME, "
        "PUNCH_TYPE, VERIFY_MODE, APPLIED, DIRECTION_FIXED, CREATED_BY, LAST_UPDATED_BY) "
        "VALUES (:id, :device_id, :company_id, :sub_company_id, :employee_code, :employee_id, :punch_time, "
        ":punch_type, :verify_mode, :applied, :direction_fixed, :actor, :actor)"
    )
    #: Day window (hours before / after the punch's calendar date) re-read when directions are re-assigned.
    DIRECTION_PATTERN: Final = "^(IN|OUT)$"
    MAX_BATCH: Final = 1000
    STATUS_OK: Final = "OK"
    LABEL_EMPLOYEE: Final = "Employee"
    DIRECTION_LOOKBACK_HOURS: Final = 12
    DIRECTION_LOOKAHEAD_HOURS: Final = 36


class DASH:
    """Dashboard keys and palette (spec 4.8). Colours are optional for the frontend; a fixed cycle is returned."""

    PALETTE: Final = ("#6366f1", "#10b981", "#f59e0b", "#ef4444", "#06b6d4", "#8b5cf6", "#ec4899", "#84cc16")
    NO_DEPARTMENT: Final = "Unassigned"
    RECENT_LIMIT: Final = 5
    METER_COMPANY_TREND: Final = "dashboard.company_trend"
    METER_ATTENDANCE: Final = "dashboard.attendance_block"


class REPORTS:
    """`src/app/api/reports/` (spec 10). Layouts are the suggested ones (D12)."""

    PREFIX: Final = "/reports"
    TAG: Final = "reports"
    ATTENDANCE_PATH: Final = "/attendance"
    DAILY: Final = "DAILY"
    MONTHLY: Final = "MONTHLY"
    EMPLOYEE: Final = "EMPLOYEE"
    MULTI_EMPLOYEE: Final = "MULTI_EMPLOYEE"
    TYPES: Final = (DAILY, MONTHLY, EMPLOYEE, MULTI_EMPLOYEE)
    EXCEL: Final = "EXCEL"
    PDF: Final = "PDF"
    CSV: Final = "CSV"
    FORMATS: Final = (EXCEL, PDF, CSV)
    EXTENSIONS: Final = {EXCEL: "xlsx", PDF: "pdf", CSV: "csv"}
    MEDIA_TYPES: Final = {
        EXCEL: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        PDF: "application/pdf",
        CSV: "text/csv; charset=utf-8",
    }
    HEADER_DISPOSITION: Final = "Content-Disposition"
    DISPOSITION: Final = 'attachment; filename="{name}"'
    NAME_DAILY: Final = "daily_attendance_{date}.{ext}"
    NAME_MONTHLY: Final = "monthly_attendance_{year}_{month}.{ext}"
    NAME_OTHER: Final = "attendance_{type}_report_{stamp}.{ext}"
    DATE_COMPACT: Final = "%Y%m%d"
    STAMP_FORMAT: Final = "%Y%m%d_%H%M%S"
    MAX_EMPLOYEES: Final = 100
    MAX_RANGE_DAYS: Final = 92
    METER_GENERATE: Final = "reports.generate"
    METER_COLLECT: Final = "reports.collect"
    METER_RENDER: Final = "reports.render"
    MSG_BAD_TYPE: Final = "Report type must be one of: DAILY, MONTHLY, EMPLOYEE, MULTI_EMPLOYEE"
    MSG_BAD_FORMAT: Final = "Format must be EXCEL, PDF or CSV"
    MSG_NEED: Final = "{field} is required for a {type} report"
    MSG_FUTURE: Final = "A report cannot cover a future date"
    MSG_ONE_EMPLOYEE: Final = "An employee report needs exactly one employee"
    MSG_TOO_MANY: Final = "Select between 1 and 100 employees"
    MSG_RANGE: Final = "The range cannot be longer than 92 days"
    MSG_RANGE_ORDER: Final = "End date cannot be before start date"
    MSG_NO_EMPLOYEES: Final = "No employees found for this report"
    SHEET_TITLE: Final = "Attendance"
    TITLE_DAILY: Final = "Daily attendance, {date:%d %B %Y}"
    TITLE_MONTHLY: Final = "Monthly attendance, {first:%B %Y}"
    TITLE_EMPLOYEE: Final = "{name} ({code})"
    HEADERS_DAILY: Final = (
        "Code", "Name", "Department", "Shift", "First in", "Last out", "Working", "Late (min)", "Early out (min)",
        "Overtime (min)", "Status",
    )  # fmt: skip
    HEADERS_DAYS: Final = (
        "Date", "Shift", "First in", "Last out", "Working", "Break", "Late (min)", "Early out (min)",
        "Overtime (min)", "Status",
    )  # fmt: skip
    HEADERS_MONTHLY: Final = (
        "Code", "Name", "Department", "Present", "Absent", "Late", "Early out", "Leave", "Holiday", "Weekly off",
        "Working (h)", "Overtime (h)",
    )  # fmt: skip
    TOTAL_LABEL: Final = "Total"
    GRID_CODES: Final = {
        "PRESENT": "P",
        "LATE": "L",
        "EARLY_OUT": "E",
        "ABSENT": "A",
        "INCOMPLETE": "I",
        "ON_LEAVE": "V",
        "HOLIDAY": "H",
        "WEEKLY_OFF": "W",
    }
    #: Day statuses as printed in the report files.
    STATUS_LABELS: Final = {
        "PRESENT": "Present",
        "LATE": "Late",
        "EARLY_OUT": "Early out",
        "ABSENT": "Absent",
        "INCOMPLETE": "Missing punch",
        "ON_LEAVE": "On leave",
        "HOLIDAY": "Holiday",
        "WEEKLY_OFF": "Weekly off",
    }
    GRID_KEY: Final = (
        "Key: P present, L late, E early out, A absent, I incomplete (missing punch), V on leave, H holiday, "
        "W weekly off. Present counts every day attended, late and early-out days included."
    )
    CLOCK: Final = "%H:%M"
    HOURS_DECIMALS: Final = 1
    PDF_FONT_SIZE: Final = 7
    #: Tried largest first until a table fits the page width; the last one wraps text when even it is too wide.
    PDF_FONT_SIZES: Final = (8, 7, 6.5, 6, 5.5, 5)
    PDF_FONT: Final = "Helvetica"
    PDF_FONT_BOLD: Final = "Helvetica-Bold"
    PDF_CELL_PAD: Final = 3
    PDF_TITLE_SIZE: Final = 11
    PDF_MARGIN: Final = 18
    PDF_BOTTOM_MARGIN: Final = 30
    PDF_FOOTER_SIZE: Final = 7
    #: Baseline of the footer line, in points from the bottom edge (inside the bottom margin).
    PDF_FOOTER_Y: Final = 14
    PDF_MUTED_COLOR: Final = "#64748b"
    PDF_FOOTER: Final = "Printed {printed}  ·  Page {page}"
    PDF_PRINTED_FORMAT: Final = "%d %b %Y %H:%M"
    PDF_COMPANY_STYLE: Final = "Heading2"
    PDF_CELL_STYLE: Final = "cell"
    PDF_NOTE_STYLE: Final = "Italic"
    PDF_CMD_FONTNAME: Final = "FONTNAME"
    PDF_CMD_VALIGN: Final = "VALIGN"
    PDF_CMD_ALIGN: Final = "ALIGN"
    PDF_CMD_LEFTPADDING: Final = "LEFTPADDING"
    PDF_CMD_RIGHTPADDING: Final = "RIGHTPADDING"
    PDF_VALIGN_MIDDLE: Final = "MIDDLE"
    PDF_ALIGN_RIGHT: Final = "RIGHT"
    PDF_ALIGN_LEFT: Final = "LEFT"
    PDF_HEADER_COLOR: Final = "#334155"
    XLSX_HEADER_FILL: Final = "334155"
    XLSX_HEADER_FONT: Final = "FFFFFF"
    XLSX_COLUMN_PADDING: Final = 2
    XLSX_COLUMN_MAX: Final = 40
    SHEET_NAME_MAX: Final = 31
    CSV_ENCODING: Final = "utf-8-sig"
    FORMULA_STARTS: Final = ("=", "+", "-", "@")
    SHEET_BAD_CHARS: Final = "[]:*?/\\"
    SHEET_INDEXED: Final = "{name} {index}"
    SHEET_SUFFIX_ROOM: Final = 4
    XLSX_FILL: Final = "solid"
    PDF_HEADING_STYLE: Final = "Heading3"
    PDF_GRID_WIDTH: Final = 0.25
    PDF_ESCAPES: Final = (("&", "&amp;"), ("<", "&lt;"), (">", "&gt;"))
    PDF_ALL_CELLS_START: Final = (0, 0)
    PDF_ALL_CELLS_END: Final = (-1, -1)
    PDF_HEADER_ROW_END: Final = (-1, 0)
    PDF_CMD_BACKGROUND: Final = "BACKGROUND"
    PDF_CMD_TEXTCOLOR: Final = "TEXTCOLOR"
    PDF_CMD_FONTSIZE: Final = "FONTSIZE"
    PDF_CMD_GRID: Final = "GRID"
    MONTH_TWO_DIGITS: Final = "{month:02d}"
