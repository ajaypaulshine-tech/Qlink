"""Environment-scoped secret lookup: OCI Vault first, environment second.

Naming convention (identical for a vault secret and an environment variable):

    <APP_CODE>_<VAULT_ENV>_<NAME>         APP_DEV_POSTGRES_PASSWORD
    <APP_CODE>_<VAULT_ENV>_<NAME>_<N>     APP_DEV_LLM_API_KEY_1, ..._2   (rotating keys)

Only the running VAULT_ENV's names are ever read, so a PROD key sitting in the
same vault or `.env` can never be picked up by a DEV process.

Every function returns `(value, source)` where `source` describes WHERE the
value came from -- for the startup log. Values are never logged.
"""

import os
from collections.abc import Mapping

from dotenv import dotenv_values
from loguru import logger

from src.core.artifacts.constants.default import SECRETS, TEXT
from src.core.config import ENV_FILE
from src.core.utils.metering import Meter


def environment_variables() -> dict[str, str]:
    """`.env` overridden by the real environment -- same precedence as Settings.

    Needed for numbered names (`..._1`, `..._2`) that Settings cannot declare
    up front.
    """
    m = Meter(SECRETS.METER_ENVIRONMENT_VARIABLES)
    try:
        values = {k: v for k, v in dotenv_values(ENV_FILE).items() if v is not None}
        values.update(os.environ)
        return values
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def scoped_name(name: str, *, app_code: str, vault_env: str) -> str:
    return SECRETS.SCOPED_NAME.format(
        app_code=app_code.strip().upper(), vault_env=vault_env.strip().upper(), name=name.strip().upper()
    )


def _vault():
    # Lazy: the `oci` SDK is slow to import and only needed when VAULT_ENV is set.
    from src.core.lib.oci_vault import get_vault_service

    vault = get_vault_service()
    return vault if vault.is_available() else None


def resolve_secret(
    name: str,
    *,
    app_code: str,
    vault_env: str | None,
    env: Mapping[str, str] | None = None,
) -> tuple[str | None, str]:
    """One secret: vault `<APP>_<ENV>_<NAME>`, then env var of that name.

    Returns `(None, SECRETS.SOURCE_NONE)` when neither has a non-blank value; the
    caller then keeps its plain-variable fallback.
    """
    m = Meter(SECRETS.METER_RESOLVE_SECRET.format(name=name))
    try:
        if not vault_env:
            return None, SECRETS.SOURCE_NONE
        full = scoped_name(name, app_code=app_code, vault_env=vault_env)
        vault = _vault()
        if vault is not None:
            value = vault.get_secret_by_name(full)
            if value and value.strip():
                return value.strip(), SECRETS.SOURCE_VAULT.format(name=full)
        value = (env if env is not None else environment_variables()).get(full)
        if value and value.strip():
            return value.strip(), SECRETS.SOURCE_ENVIRONMENT.format(name=full)
        return None, SECRETS.SOURCE_NONE
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def _numbered_env_values(env: Mapping[str, str], prefix: str) -> tuple[list[str], list[str]]:
    """Values of `<prefix><N>` variables in numeric order, plus their names.

    A gap in the numbering (1 and 3 but no 2) is warned about but every value
    found is still used.
    """
    found: dict[int, str] = {}
    for var, value in env.items():
        suffix = var[len(prefix) :] if var.startswith(prefix) else TEXT.EMPTY
        if suffix.isascii() and suffix.isdecimal() and value.strip():
            found[int(suffix)] = value.strip()
    numbers = sorted(found)
    if numbers:
        gaps = [
            SECRETS.NUMBERED_NAME.format(prefix=prefix, number=n) for n in range(1, numbers[-1] + 1) if n not in found
        ]
        if gaps:
            logger.warning(SECRETS.LOG_NUMBERING_GAP.format(names=TEXT.COMMA_SPACE.join(gaps)))
    return [found[n] for n in numbers], [SECRETS.NUMBERED_NAME.format(prefix=prefix, number=n) for n in numbers]


def resolve_numbered_secrets(
    name: str,
    *,
    app_code: str,
    vault_env: str | None,
    vault_count: int,
    plain_fallback: str | None = None,
    plain_fallback_name: str = SECRETS.PLAIN_VARIABLE,
) -> tuple[list[str], str]:
    """Rotating keys ("subscriptions") for one service, in preference order:

    1. OCI Vault secrets `<APP>_<ENV>_<NAME>_1 .. _<vault_count>`
    2. env vars `<APP>_<ENV>_<NAME>_<N>` (any N, no count needed)
    3. `plain_fallback`: one comma-separated variable (local dev)
    """
    m = Meter(SECRETS.METER_RESOLVE_NUMBERED.format(name=name))
    try:
        if vault_env:
            base = scoped_name(name, app_code=app_code, vault_env=vault_env)
            vault = _vault()
            if vault is not None:
                keys = vault.get_numbered_secrets(base, vault_count)
                if keys:
                    return keys, SECRETS.SOURCE_VAULT_NUMBERED.format(base=base, count=len(keys))
            keys, names = _numbered_env_values(environment_variables(), SECRETS.NUMBERED_PREFIX.format(base=base))
            if keys:
                return keys, SECRETS.SOURCE_ENVIRONMENT_NUMBERED.format(names=TEXT.COMMA_SPACE.join(names))
        keys = [k.strip() for k in (plain_fallback or TEXT.EMPTY).split(TEXT.COMMA) if k.strip()]
        if keys:
            return keys, SECRETS.SOURCE_ENVIRONMENT_NUMBERED.format(names=plain_fallback_name)
        return [], SECRETS.SOURCE_NONE
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
