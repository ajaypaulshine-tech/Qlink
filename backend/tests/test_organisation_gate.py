"""Employees and departments are shared by Time Management and Accounts: either module on is enough."""

from types import SimpleNamespace

import pytest

from src.app.api.common import modules
from src.core.artifacts.constants.default import MODULES
from src.core.exceptions import FeatureDisabledError

CALLER = SimpleNamespace(is_platform=False, company_id="cmp-1")


def _on(monkeypatch, *keys: str) -> None:
    async def feature_enabled(company_id, key):
        return key in keys

    monkeypatch.setattr(modules, "feature_enabled", feature_enabled)


@pytest.mark.parametrize("enabled", [(MODULES.TIME,), (MODULES.ACCOUNTS,), (MODULES.TIME, MODULES.ACCOUNTS)])
async def test_either_module_is_enough(monkeypatch, enabled):
    _on(monkeypatch, *enabled)
    await modules.assert_any_feature(CALLER, MODULES.ORGANISATION)


async def test_neither_module_is_refused(monkeypatch):
    _on(monkeypatch)
    with pytest.raises(FeatureDisabledError, match="Time Management or Accounts is not enabled"):
        await modules.assert_any_feature(CALLER, MODULES.ORGANISATION)
