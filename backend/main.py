"""FastAPI application: startup checks, middleware, routers -- and the entry point.

    uv run python main.py       # local
    python main.py              # container (Dockerfile CMD)

Startup never crashes on an unreachable dependency -- each check logs
SUCCESS / FAILED / SKIPPED (the database and the cognitive clients are checked
concurrently, each bounded to APP.STARTUP_CHECK_TIMEOUT_SECONDS) so the app still
serves `/health` and the log says exactly what is wrong. `/health/ready` reports
the live state for probes.
"""

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv

from src.core.config import ENV_FILE
from src.core.lib import db

# Before anything reads os.environ (anything that reads os.environ directly).
load_dotenv(ENV_FILE)

import uvicorn  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from loguru import logger  # noqa: E402

from src.app.api.auth.service import bootstrap_super_admin  # noqa: E402
from src.app.api.health.routes import router as health_router  # noqa: E402
from src.app.api.router import api_router  # noqa: E402
from src.core.artifacts.constants.default import APP, BRANDING, DB, LOG_CONTEXT, SPA, TEXT, VAULT  # noqa: E402
from src.core.config import PROJECT_ROOT, SETTING_SOURCES, get_settings  # noqa: E402
from src.core.config.logging import setup_logging  # noqa: E402
from src.core.exceptions import register_exception_handlers  # noqa: E402
from src.core.lib import redis, storage  # noqa: E402
from src.core.lib.cognitive import (  # noqa: E402
    close_cognitive_clients,
    configured_clients,
    init_cognitive_clients,
    start_usage_writer,
    stop_usage_writer,
)
from src.core.lib.oci_vault import vault_status  # noqa: E402
from src.core.lib.spa import SpaFiles  # noqa: E402
from src.core.middleware.request_context import RequestContextMiddleware  # noqa: E402
from src.core.utils.metering import Meter  # noqa: E402


async def _startup_checks() -> None:
    m = Meter(APP.METER_STARTUP_CHECKS)
    try:
        settings = get_settings()
        logger.info(
            APP.LOG_STARTUP_BANNER.format(
                name=settings.app_name,
                code=settings.app_code,
                app_env=settings.app_env,
                vault_env=settings.vault_env or LOG_CONTEXT.UNSET,
            )
        )
        for field, source in SETTING_SOURCES.items():
            logger.info(APP.LOG_SETTING_SOURCE.format(field=field, source=source))

        if not settings.database_configured:
            logger.warning(APP.LOG_DATABASE_SKIPPED)
        if not await redis.ping():
            logger.error(APP.LOG_REDIS_FAILED)
        else:
            logger.info(APP.LOG_REDIS_OK)

        for name, status in init_cognitive_clients().items():
            logger.info(APP.LOG_CLIENT_STATUS.format(name=name, status=status))
        start_usage_writer()
        await bootstrap_super_admin()
        # After the clients: their API keys are read from the vault in init_cognitive_clients().
        _log_vault_secrets()
        clients: dict[str, object | None] = {DB.CLIENT_NAME: db if settings.database_configured else None}
        clients.update(configured_clients())
        await asyncio.gather(*(_check_client(name, client) for name, client in clients.items() if client is not None))
    except Exception as exc:
        # Startup checks report problems; they never stop the app from serving /health.
        m.error(exc)
    finally:
        m.done()


def _log_vault_secrets() -> None:
    """Which secrets came from OCI Vault -- NAMES only, never values."""
    m = Meter(APP.METER_LOG_VAULT_SECRETS)
    try:
        state, names = vault_status()
        logger.info(APP.LOG_VAULT_STATE.format(state=state))
        for name in names:
            logger.info(APP.LOG_VAULT_SECRET.format(name=name))
        if state == VAULT.STATE_USED and not names:
            logger.warning(APP.LOG_VAULT_NO_MATCH)
    except Exception as exc:
        m.warn(exc)
    finally:
        m.done()


async def _check_client(name: str, client: object) -> None:
    """Bounded live check: an unreachable provider must not hold up startup for
    the full request timeout (LLM_TIMEOUT_SECONDS can be minutes). The checks run
    concurrently, so total startup delay is at most one timeout."""
    m = Meter(APP.METER_STARTUP_CHECK.format(name=name))
    try:
        await asyncio.wait_for(client.check_connection(), APP.STARTUP_CHECK_TIMEOUT_SECONDS)  # type: ignore[attr-defined]
        logger.info(APP.LOG_CHECK_OK.format(name=name))
    except TimeoutError as exc:
        logger.error(APP.LOG_CHECK_TIMEOUT.format(name=name, seconds=APP.STARTUP_CHECK_TIMEOUT_SECONDS))
        m.warn(exc)
    except Exception as exc:
        logger.error(APP.LOG_CHECK_FAILED.format(name=name, exc=exc))
        m.warn(exc)
    finally:
        m.done()


async def _shutdown() -> None:
    m = Meter(APP.METER_SHUTDOWN)
    try:
        await close_cognitive_clients()
        await stop_usage_writer()  # writes the queued usage rows; needs the pool, so first
        await db.close_pool()
        await redis.close_redis()
        logger.info(APP.LOG_SHUTDOWN)
    except Exception as exc:
        m.error(exc)
    finally:
        m.done()


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    m = Meter(APP.METER_LIFESPAN)  # the metering line is the process uptime
    try:
        await _startup_checks()
        yield
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        await _shutdown()
        m.done()


def create_app() -> FastAPI:
    m = Meter(APP.METER_CREATE_APP)
    try:
        settings = get_settings()
        app = FastAPI(title=settings.app_name, lifespan=lifespan)

        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            # Browsers reject credentials with a wildcard origin.
            allow_credentials=settings.cors_origins != [APP.CORS_WILDCARD],
            allow_methods=[APP.CORS_WILDCARD],
            allow_headers=[APP.CORS_WILDCARD],
            expose_headers=list(APP.CORS_EXPOSE_HEADERS),
        )
        # Added LAST so it is OUTERMOST: every log line, including CORS/auth ones, has the id.
        app.add_middleware(RequestContextMiddleware)

        register_exception_handlers(app)
        app.include_router(health_router)
        # Uploaded logos: public, read-only, random file names (src/core/lib/storage.py).
        app.mount(BRANDING.URL_PREFIX, StaticFiles(directory=storage.upload_root()), name=BRANDING.TAG)
        app.include_router(api_router, prefix=settings.api_prefix)
        static = PROJECT_ROOT / settings.static_dir
        if static.is_dir():  # mounted last: every route above wins over it
            app.mount(SPA.MOUNT_PATH, SpaFiles(str(static), settings.api_prefix), name=SPA.NAME)
        return app
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


app = create_app()


def run() -> None:
    """Start uvicorn with the FASTAPI_* / SSL_* settings."""
    m = Meter(APP.METER_RUN)
    try:
        settings = get_settings()
        kwargs: dict[str, object] = dict(
            host=settings.fastapi_host,
            port=settings.fastapi_port,
            proxy_headers=True,
            forwarded_allow_ips=APP.FORWARDED_ALLOW_IPS,
            log_config=None,  # loguru owns logging (core/config/logging.py)
            access_log=False,  # RequestContextMiddleware logs one line per request, with its id
        )
        if settings.ssl_enabled:
            missing = [f for f in (settings.ssl_keyfile, settings.ssl_certfile) if not Path(f).is_file()]
            if missing:
                raise FileNotFoundError(APP.ERR_SSL_FILES_MISSING.format(files=TEXT.COMMA_SPACE.join(missing)))
            kwargs.update(ssl_keyfile=settings.ssl_keyfile, ssl_certfile=settings.ssl_certfile)
        scheme = APP.SCHEME_HTTPS if settings.ssl_enabled else APP.SCHEME_HTTP
        logger.info(APP.LOG_SERVING.format(scheme=scheme, host=settings.fastapi_host, port=settings.fastapi_port))
        # The app object, not "src.main:app": avoids importing this module a second time.
        uvicorn.run(app, **kwargs)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


if __name__ == "__main__":
    run()
