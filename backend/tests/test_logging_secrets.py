"""Tracebacks in the logs never show variable values, which would include passwords (R06)."""

from loguru import logger

from src.core.config.logging import setup_logging


def test_tracebacks_hide_variable_values(capsys):
    setup_logging()
    hidden = "".join(["not-", "for-", "logs"])
    try:
        _fail(hidden)
    except ValueError:
        logger.exception("boom")
    written = capsys.readouterr().err
    assert "ValueError" in written
    assert hidden not in written


def _fail(value: str) -> None:
    raise ValueError(len(value))
