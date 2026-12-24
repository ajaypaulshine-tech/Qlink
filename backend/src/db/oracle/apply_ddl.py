"""Apply the DDL scripts to the configured Oracle database (R11).

    uv run python -m src.db.oracle.apply_ddl          # run the scripts not applied yet, in name order
    uv run python -m src.db.oracle.apply_ddl --drop   # DEV only: drop everything the scripts create

Oracle commits each DDL statement on its own: if a script fails half way, fix the cause and
drop what it created (or `--drop` on a DEV database) before running it again.
"""

import asyncio
import re
import sys
from pathlib import Path

from loguru import logger

from src.core.artifacts.constants.default import DDL
from src.core.lib import db
from src.core.utils.metering import Meter

DDL_DIR = Path(__file__).resolve().parent / DDL.FOLDER


def statements(script: str) -> list[str]:
    """The script's statements, without comment lines and terminating semicolons. Pure helper."""
    lines = [line for line in script.splitlines() if not line.lstrip().startswith(DDL.COMMENT_PREFIX)]
    # R07: technical - split a DDL script on the semicolons that end a line
    parts = re.split(DDL.STATEMENT_END_PATTERN, DDL.NEWLINE.join(lines), flags=re.MULTILINE)
    return [part.strip() for part in parts if part.strip()]


async def _exists(name: str) -> bool:
    return await db.fetch_value(DDL.SQL_OBJECT_EXISTS, dict(name=name), name=DDL.METER_APPLY) > 0


async def apply() -> int:
    """Run every script not recorded yet; returns how many ran."""
    m = Meter(DDL.METER_APPLY)
    try:
        done: set[str] = set()
        if await _exists(DDL.LEDGER_TABLE):
            done = {row[DDL.COL_SCRIPT] for row in await db.fetch_all(DDL.SQL_APPLIED, name=DDL.METER_APPLY)}
        ran = 0
        for script in sorted(DDL_DIR.glob(DDL.SCRIPT_GLOB)):
            if script.name in done:
                continue
            logger.info(DDL.LOG_APPLYING.format(script=script.name))
            for statement in statements(script.read_text(encoding=DDL.ENCODING)):
                await db.execute(statement, name=DDL.METER_APPLY)
            await db.execute(DDL.SQL_RECORD, dict(script=script.name), name=DDL.METER_APPLY)
            ran += 1
        logger.info(DDL.LOG_APPLIED.format(count=ran))
        return ran
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def drop() -> None:
    """Run dev/drop_all.sql, skipping what does not exist."""
    m = Meter(DDL.METER_DROP)
    try:
        for statement in statements((DDL_DIR / DDL.DROP_SCRIPT).read_text(encoding=DDL.ENCODING)):
            if await _exists(statement.split()[DDL.NAME_WORD]):
                await db.execute(statement, name=DDL.METER_DROP)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def main(arguments: list[str]) -> None:
    m = Meter(DDL.METER_MAIN)
    try:
        await (drop() if DDL.DROP_FLAG in arguments else apply())
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        await db.close_pool()
        m.done()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
