"""The module / feature gate (spec 2.4): what a company's subscription includes.

    await modules.assert_feature(caller, MODULES.TIME_ATTENDANCE)     # 403 FEATURE_DISABLED when off
    on = await modules.feature_enabled(company_id, MODULES.TIME_LEAVES)

Platform roles are never restricted. A company without a saved subscription gets the
defaults: Time on with every feature, Accounts off.
"""

from typing import Any

from src.core.artifacts.constants.default import COL, MODULES, TENANCY
from src.core.exceptions import FeatureDisabledError
from src.core.lib import query
from src.core.utils.metering import Meter
from src.db.models.company import CompanyModule
from src.dependencies.auth import Caller


def default_config() -> dict[str, Any]:
    """The subscription of a new company."""
    return {
        module: {MODULES.KEY_ENABLED: enabled, MODULES.KEY_FEATURES: {}}
        for module, enabled in MODULES.DEFAULT_ENABLED.items()
    }


def normalise(config: dict[str, Any] | None) -> dict[str, Any]:
    """`config` with every module present and only known feature keys kept."""
    result = default_config()
    for module in MODULES.KEYS:
        given = (config or {}).get(module) or {}
        result[module][MODULES.KEY_ENABLED] = bool(given.get(MODULES.KEY_ENABLED, result[module][MODULES.KEY_ENABLED]))
        features = given.get(MODULES.KEY_FEATURES) or {}
        result[module][MODULES.KEY_FEATURES] = {
            key: bool(features[key]) for key in MODULES.FEATURES[module] if key in features
        }
    return result


def is_on(config: dict[str, Any], key: str) -> bool:
    """A module key (`time`) is on when enabled; a feature key (`time.leaves`) when its module is
    enabled and it is not explicitly false. A paid add-on (`MODULES.OPT_IN`) must be explicitly true."""
    module = key.split(MODULES.KEY_SEPARATOR)[0]
    entry = config.get(module) or {}
    if not entry.get(MODULES.KEY_ENABLED):
        return False
    if key == module:
        return True
    default = key not in MODULES.OPT_IN
    return (entry.get(MODULES.KEY_FEATURES) or {}).get(key, default) is not False


async def load_config(company_id: str, *, tx: query.Runner = None) -> dict[str, Any]:
    row = await query.fetch_one(CompanyModule, [query.eq(COL.COMPANY_ID, company_id)], tx=tx)
    return normalise(row.config if row else None)


async def feature_enabled(company_id: str | None, key: str) -> bool:
    m = Meter(TENANCY.METER_FEATURE_ENABLED)
    try:
        if company_id is None:
            return False
        return is_on(await load_config(company_id), key)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def assert_feature(caller: Caller, key: str, *, company_id: str | None = None) -> None:
    """403 FEATURE_DISABLED unless the caller's company has `key` (module or feature) on."""
    m = Meter(TENANCY.METER_ASSERT_FEATURE)
    try:
        if caller.is_platform:
            return
        if not await feature_enabled(company_id or caller.company_id, key):
            label = MODULES.LABELS.get(key, TENANCY.LABEL_FEATURE_FALLBACK)
            raise FeatureDisabledError(TENANCY.MSG_FEATURE_DISABLED.format(feature=label))
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def assert_any_feature(caller: Caller, keys: tuple[str, ...]) -> None:
    """403 FEATURE_DISABLED unless the caller's company has at least one of `keys` on."""
    m = Meter(TENANCY.METER_ASSERT_ANY_FEATURE)
    try:
        if caller.is_platform:
            return
        for key in keys:
            if await feature_enabled(caller.company_id, key):
                return
        labels = TENANCY.LABEL_JOIN_OR.join(MODULES.LABELS.get(k, TENANCY.LABEL_FEATURE_FALLBACK) for k in keys)
        raise FeatureDisabledError(TENANCY.MSG_FEATURE_DISABLED.format(feature=labels))
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
