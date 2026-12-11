"""OCI Vault access: fetch secrets by NAME.

Used only through `core/lib/secrets`. The vault is optional -- if OCI is not
configured (no OCI_CONFIG_PATH, unreadable config, no compartment) the service
reports `is_available() == False` and every caller falls back to environment
variables, so local development needs no OCI setup at all.

The secret list (name -> OCID) is fetched once and cached for the process;
decoded values are cached too. Restart the app to pick up a rotated secret.
"""

import base64
from typing import Any

from loguru import logger

from src.core.artifacts.constants.default import TEXT, VAULT
from src.core.utils.metering import Meter


def _region_from_ocid(ocid: str | None) -> str | None:
    """`ocid1.vault.oc1.ap-hyderabad-1.xxx` -> `ap-hyderabad-1`; None if it has no region."""
    parts = (ocid or TEXT.EMPTY).split(VAULT.OCID_SEPARATOR)
    if len(parts) >= VAULT.OCID_MIN_PARTS and VAULT.REGION_MARKER in parts[VAULT.OCID_REGION_INDEX]:
        return parts[VAULT.OCID_REGION_INDEX]
    return None


class OCIVaultService:
    def __init__(self) -> None:
        self._vault_client: Any = None
        self._secrets_client: Any = None
        self._compartment_id: str | None = None
        self._vault_id: str | None = None
        self._secret_ids: dict[str, str] | None = None
        self._value_cache: dict[str, str] = {}
        #: Names (never values) of the secrets read from the vault, for the startup log.
        self.loaded_names: list[str] = []
        self._initialize()

    def _initialize(self) -> None:
        # `get_settings()` cannot be used here: this runs WHILE Settings is being
        # built (secret resolution). Read the plain OCI_* values straight from
        # `.env` + the environment instead.
        m = Meter(VAULT.METER_INITIALIZE)
        try:
            from src.core.lib.secrets import environment_variables

            env = environment_variables()
            config_path = env.get(VAULT.ENV_CONFIG_PATH)
            if not config_path:
                logger.info(VAULT.LOG_DISABLED)
                return
            import oci

            config = oci.config.from_file(
                file_location=config_path,
                profile_name=env.get(VAULT.ENV_CONFIG_PROFILE) or VAULT.DEFAULT_PROFILE,
            )
            self._compartment_id = env.get(VAULT.ENV_COMPARTMENT_ID) or config.get(VAULT.CONFIG_COMPARTMENT_ID)
            if not self._compartment_id:
                raise ValueError(VAULT.ERR_NO_COMPARTMENT)
            self._vault_id = env.get(VAULT.ENV_VAULT_ID) or None
            # A vault lives in one region, encoded in its OCID (ocid1.vault.oc1.<region>.<id>).
            # The OCI config's region is the tenancy home region, which can differ: then
            # listing by vault id silently returns nothing. Talk to the vault's region.
            vault_region = _region_from_ocid(self._vault_id)
            config_region = config.get(VAULT.CONFIG_REGION)
            if vault_region and vault_region != config_region:
                logger.info(VAULT.LOG_REGION_OVERRIDE.format(vault_region=vault_region, config_region=config_region))
                config = {**config, VAULT.CONFIG_REGION: vault_region}
            self._vault_client = oci.vault.VaultsClient(config)
            self._secrets_client = oci.secrets.SecretsClient(config)
            logger.info(VAULT.LOG_INITIALIZED)
        except Exception as exc:
            # Not fatal: every caller falls back to environment variables.
            m.warn(exc)
            self._vault_client = None
        finally:
            m.done()

    def is_available(self) -> bool:
        return self._vault_client is not None

    def _load_secret_ids(self) -> dict[str, str]:
        """name -> OCID of every ACTIVE secret, listed once per process.
        Only called inside `get_secret_by_name`'s try."""
        if self._secret_ids is None:
            from oci.pagination import list_call_get_all_results

            kwargs: dict[str, Any] = dict(compartment_id=self._compartment_id)
            if self._vault_id:
                kwargs.update(vault_id=self._vault_id)
            response = list_call_get_all_results(self._vault_client.list_secrets, **kwargs)
            self._secret_ids = {s.secret_name: s.id for s in response.data if s.lifecycle_state == VAULT.ACTIVE_STATE}
            logger.info(VAULT.LOG_SECRETS_LISTED.format(count=len(self._secret_ids)))
        return self._secret_ids

    def get_secret_by_name(self, secret_name: str) -> str | None:
        """Decoded value of the ACTIVE secret `secret_name`, or None."""
        m = Meter(VAULT.METER_GET_SECRET)
        try:
            if not self.is_available():
                return None
            if secret_name in self._value_cache:
                return self._value_cache[secret_name]
            secret_id = self._load_secret_ids().get(secret_name)
            if secret_id is None:
                return None
            bundle = self._secrets_client.get_secret_bundle(secret_id=secret_id)
            value = base64.b64decode(bundle.data.secret_bundle_content.content).decode(VAULT.SECRET_ENCODING)
            self._value_cache[secret_name] = value
            self.loaded_names.append(secret_name)
            return value
        except Exception as exc:
            # The secret NAME is safe to log; the value never is. Caller falls back to env.
            logger.error(VAULT.LOG_READ_FAILED.format(name=secret_name))
            m.warn(exc)
            return None
        finally:
            m.done()

    def get_numbered_secrets(self, name_prefix: str, count: int) -> list[str]:
        """`<name_prefix>_1` .. `<name_prefix>_<count>`, in order; missing ones skipped."""
        m = Meter(VAULT.METER_GET_NUMBERED)
        try:
            values: list[str] = []
            for number in range(1, count + 1):
                name = VAULT.NUMBERED_NAME.format(prefix=name_prefix, number=number)
                value = self.get_secret_by_name(name)
                if value and value.strip():
                    values.append(value.strip())
                else:
                    logger.warning(VAULT.LOG_NOT_FOUND.format(name=name))
            return values
        except Exception as exc:
            m.error(exc)
            raise
        finally:
            m.done()


_instance: OCIVaultService | None = None


def vault_status() -> tuple[str, list[str]]:
    """(VAULT.STATE_USED | STATE_UNAVAILABLE | STATE_NOT_USED, names of secrets read) --
    for the startup log. Does not create the service: when VAULT_ENV is unset the
    vault is never touched."""
    if _instance is None:
        return VAULT.STATE_NOT_USED, []
    state = VAULT.STATE_USED if _instance.is_available() else VAULT.STATE_UNAVAILABLE
    return state, list(_instance.loaded_names)


def get_vault_service() -> OCIVaultService:
    global _instance
    m = Meter(VAULT.METER_GET_SERVICE)
    try:
        if _instance is None:
            _instance = OCIVaultService()
        return _instance
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
