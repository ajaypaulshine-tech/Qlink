"""The ONE place the app talks to PostgreSQL: pool, connections, every query, every DB error.

Nothing else imports `asyncpg` or opens a connection. Repositories hold SQL text and
call these functions:

    from src.core.lib import db

    rows  = await db.fetch_all("SELECT ... WHERE USER_ID = :uid", {"uid": uid}, name="orders.list")
    order = await db.fetch_one_as(Order, "SELECT ... WHERE ORDER_ID = :id", {"id": 1})
    total = await db.fetch_value("SELECT COUNT(*) FROM ...")
    count = await db.execute("UPDATE ... SET ... WHERE ...", binds)            # commits
    new_id = await db.insert_returning_id("INSERT ... RETURNING ORDER_ID", binds)

    async with db.transaction() as tx:          # several writes, ONE commit (rollback on any error)
        order_id = await tx.insert_returning_id(INSERT_ORDER, order_binds)
        await tx.execute_many(INSERT_LINE, [{"order_id": order_id, **line} for line in lines])

SQL is written with NAMED binds (`:name`); `_prepare()` turns them into the `$1, $2 ...`
positional form asyncpg wants, so repositories never deal with driver syntax.

Every statement runs through `_run()` and every connection through `_connection()`,
so each has exactly one try/except: one metering line per query (`db.fetch_all[orders.list]
took 0.012s`), the failing SQL logged (text only -- bind VALUES may hold personal data),
and database errors turned into API errors:

    (SQLSTATEs and messages: src/core/artifacts/constants/default.py, class DB)

    23505 unique key / 23503 FK     -> ConflictError        409
    23502 / 22001 / 22P02 ...       -> BadRequestError      400
    connection lost / DB down       -> ServiceUnavailableError 503
    anything else (bad SQL, ...)    -> re-raised as is      500, logged with traceback

Rows come back as dicts keyed by column name (PostgreSQL folds unquoted names to lower
case), so they validate straight into a Pydantic model whose fields are the snake_case
column names. Always use bind variables (`:name`), never f-strings, for values.
"""

import asyncio
import json
import re
from collections.abc import AsyncGenerator, Awaitable, Callable, Sequence
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import Any, TypeVar

import asyncpg
from loguru import logger
from pydantic import BaseModel

from src.core.artifacts.constants.default import DB
from src.core.config import get_settings
from src.core.exceptions import BadRequestError, ConflictError, ServiceUnavailableError
from src.core.utils.metering import Meter

ModelT = TypeVar("ModelT", bound=BaseModel)
T = TypeVar("T")
Binds = dict[str, Any] | None

_pool: asyncpg.Pool | None = None
_pool_lock = asyncio.Lock()

#: Raised before any SQLSTATE exists: refused / DNS / timed-out connection, closed connection.
_UNAVAILABLE_EXCEPTIONS = (OSError, TimeoutError, asyncpg.InterfaceError)

# ── Database error -> API error ────────────────────────────────────────────

# SQLSTATEs, messages and labels: src/core/artifacts/constants/default.py (DB).


def _error_code(exc: BaseException) -> str:
    return getattr(exc, DB.ERROR_CODE_ATTR, None) or DB.UNKNOWN_CODE


def translate_error(exc: BaseException) -> BaseException:
    """The API error for a database error, or `exc` itself when it is a bug (bad SQL,
    missing table...) that should surface as a 500 with its traceback."""
    code = _error_code(exc)
    if code in DB.CONFLICTS:
        return ConflictError(DB.MSG_WITH_CODE.format(message=DB.CONFLICTS[code], code=code))
    if code in DB.BAD_DATA:
        return BadRequestError(DB.MSG_WITH_CODE.format(message=DB.BAD_DATA[code], code=code))
    if (
        code.startswith(DB.UNAVAILABLE_CLASS_PREFIXES)
        or code in DB.UNAVAILABLE
        or isinstance(exc, _UNAVAILABLE_EXCEPTIONS)
    ):
        return ServiceUnavailableError(DB.MSG_UNAVAILABLE.format(code=code))
    return exc


def _sql_preview(sql: str) -> str:
    # R07: technical - collapse whitespace in SQL before logging it
    return re.sub(DB.SQL_WHITESPACE_PATTERN, DB.SQL_WHITESPACE_REPLACEMENT, sql).strip()[: DB.SQL_PREVIEW_MAX_CHARS]


def _prepare(sql: str, binds: dict[str, Any] | None) -> tuple[str, list[Any]]:
    """`:name` binds -> `$1, $2 ...` plus the ordered values. A name used twice
    reuses its number; `::casts` and `:digits` inside literals are left alone."""
    values = binds or {}
    order: dict[str, int] = {}

    def number(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in values:
            raise KeyError(DB.MSG_MISSING_BIND.format(name=name))
        return DB.POSITIONAL_BIND.format(index=order.setdefault(name, len(order) + 1))

    # R07: technical - rewrite :named binds to $n for asyncpg
    prepared = re.sub(DB.NAMED_BIND_PATTERN, number, sql)
    return prepared, [values[name] for name in order]


async def _init_connection(conn: asyncpg.Connection) -> None:
    """Per-connection setup: JSON / JSONB columns come back as Python objects, not text."""
    for kind in DB.JSON_TYPES:
        await conn.set_type_codec(
            kind, encoder=lambda value: json.dumps(value, default=str), decoder=json.loads, schema=DB.JSON_SCHEMA
        )


# ── Pool ────────────────────────────────────────────────────────────────────


async def get_pool() -> asyncpg.Pool:
    """One pool per process, created on first use."""
    global _pool
    if _pool is not None:
        return _pool
    async with _pool_lock:
        if _pool is not None:
            return _pool
        m = Meter(DB.METER_CREATE_POOL)
        try:
            settings = get_settings()
            if not settings.database_configured:
                raise ServiceUnavailableError(DB.MSG_NOT_CONFIGURED)
            _pool = await asyncpg.create_pool(
                host=settings.postgres_host,
                port=settings.postgres_port,
                database=settings.postgres_db,
                user=settings.postgres_user,
                password=settings.postgres_password,
                init=_init_connection,
                min_size=settings.postgres_pool_min,
                max_size=settings.postgres_pool_max,
                timeout=DB.CONNECT_TIMEOUT_SECONDS,  # no retry: an unreachable DB fails at once (R10)
            )
            return _pool
        except Exception as exc:
            error = translate_error(exc)
            m.error(error)
            raise error from (exc if error is not exc else None)
        finally:
            m.done()


async def close_pool() -> None:
    global _pool
    m = Meter(DB.METER_CLOSE_POOL)
    try:
        if _pool is not None:
            await _pool.close()
    except Exception as exc:
        m.warn(exc)
    finally:
        _pool = None
        m.done()


# ── Running one statement ──────────────────────────────────────────────────


async def _run(
    operation: str,
    sql: str,
    name: str | None,
    work: Callable[[str], Awaitable[T]],
) -> T:
    """Every SQL statement in the app executes here (`work` receives the prepared SQL)."""
    label = DB.METER_STATEMENT_NAMED if name else DB.METER_STATEMENT
    m = Meter(label.format(operation=operation, name=name))
    try:
        return await work(sql)
    except Exception as exc:
        error = translate_error(exc)
        if isinstance(exc, asyncpg.PostgresError):
            logger.opt(depth=1).warning(DB.LOG_SQL_FAILED.format(code=_error_code(exc), sql=_sql_preview(sql)))
        m.error(error)
        raise error from (exc if error is not exc else None)
    finally:
        m.done()


def _affected(status: str) -> int:
    """Row count from the command tag asyncpg returns (`UPDATE 3`, `INSERT 0 1`)."""
    tail = status.rsplit(DB.TEXT_SPACE, 1)[-1]
    return int(tail) if tail.isdigit() else 0


class Session:
    """One connection's statements. Get one from `transaction()`; the module-level
    functions below use a short-lived one per call."""

    def __init__(self, conn: asyncpg.Connection) -> None:
        self._conn = conn

    async def fetch_all(self, sql: str, binds: Binds = None, *, name: str | None = None) -> list[dict[str, Any]]:
        async def work(raw: str) -> list[dict[str, Any]]:
            prepared, args = _prepare(raw, binds)
            return [dict(row) for row in await self._conn.fetch(prepared, *args)]

        return await _run(DB.OP_FETCH_ALL, sql, name, work)

    async def fetch_one(self, sql: str, binds: Binds = None, *, name: str | None = None) -> dict[str, Any] | None:
        async def work(raw: str) -> dict[str, Any] | None:
            prepared, args = _prepare(raw, binds)
            row = await self._conn.fetchrow(prepared, *args)
            return dict(row) if row is not None else None

        return await _run(DB.OP_FETCH_ONE, sql, name, work)

    async def fetch_value(self, sql: str, binds: Binds = None, *, name: str | None = None) -> Any:
        """First column of the first row (e.g. `SELECT COUNT(*) ...`), or None."""

        async def work(raw: str) -> Any:
            prepared, args = _prepare(raw, binds)
            return await self._conn.fetchval(prepared, *args)

        return await _run(DB.OP_FETCH_VALUE, sql, name, work)

    async def fetch_all_as(
        self, model: type[ModelT], sql: str, binds: Binds = None, *, name: str | None = None
    ) -> list[ModelT]:
        async def work(raw: str) -> list[ModelT]:
            prepared, args = _prepare(raw, binds)
            return [model.model_validate(dict(row)) for row in await self._conn.fetch(prepared, *args)]

        return await _run(DB.OP_FETCH_ALL_AS, sql, name or model.__name__, work)

    async def fetch_one_as(
        self, model: type[ModelT], sql: str, binds: Binds = None, *, name: str | None = None
    ) -> ModelT | None:
        async def work(raw: str) -> ModelT | None:
            prepared, args = _prepare(raw, binds)
            row = await self._conn.fetchrow(prepared, *args)
            return model.model_validate(dict(row)) if row is not None else None

        return await _run(DB.OP_FETCH_ONE_AS, sql, name or model.__name__, work)

    async def execute(self, sql: str, binds: Binds = None, *, name: str | None = None) -> int:
        """INSERT / UPDATE / DELETE; returns the affected row count."""

        async def work(raw: str) -> int:
            prepared, args = _prepare(raw, binds)
            return _affected(await self._conn.execute(prepared, *args))

        return await _run(DB.OP_EXECUTE, sql, name, work)

    async def insert_returning_id(self, sql: str, binds: dict[str, Any], *, name: str | None = None) -> int:
        """`INSERT ... RETURNING <pk>` -- returns the new id."""

        async def work(raw: str) -> int:
            prepared, args = _prepare(raw, binds)
            return int(await self._conn.fetchval(prepared, *args))

        return await _run(DB.OP_INSERT_RETURNING_ID, sql, name, work)

    async def execute_many(self, sql: str, binds: Sequence[dict[str, Any]], *, name: str | None = None) -> int:
        """Batch DML for many bind sets; returns the number of bind sets run."""

        async def work(raw: str) -> int:
            if not binds:
                return 0
            prepared, _ = _prepare(raw, binds[0])
            # Same SQL, same names: every row's values in the first row's order.
            names = _bind_order(raw)
            await self._conn.executemany(prepared, [tuple(row[n] for n in names) for row in binds])
            return len(binds)

        return await _run(DB.OP_EXECUTE_MANY.format(count=len(binds)), sql, name, work)


def _bind_order(sql: str) -> list[str]:
    """Bind names in the `$n` order `_prepare` gives them."""
    order: dict[str, int] = {}
    # R07: technical - first-seen order of :named binds
    for match in re.finditer(DB.NAMED_BIND_PATTERN, sql):
        order.setdefault(match.group(1), len(order) + 1)
    return list(order)


# ── Connections and transactions ───────────────────────────────────────────


@asynccontextmanager
async def _connection(*, transactional: bool, label: str) -> AsyncGenerator[Session, None]:
    """A pooled connection as a Session. With `transactional`, everything runs in
    one transaction: committed at the end, rolled back on ANY error (incl.
    cancellation). Always released."""
    m = Meter(label)
    try:
        pool = await get_pool()
        async with pool.acquire(timeout=DB.ACQUIRE_TIMEOUT_SECONDS) as conn:
            if transactional:
                async with conn.transaction():
                    yield Session(conn)
            else:
                yield Session(conn)
    except BaseException as exc:
        error = translate_error(exc)
        m.error(error)
        if error is exc:
            raise
        raise error from exc
    finally:
        m.done()


def transaction() -> AbstractAsyncContextManager[Session]:
    """`async with db.transaction() as tx:` -- every statement on one connection,
    committed together at the end, all rolled back if anything raises."""
    return _connection(transactional=True, label=DB.METER_TRANSACTION)


# ── One-statement shortcuts (own connection; each statement commits on its own) ──
# A single statement is atomic in PostgreSQL (autocommit), so reads and writes
# alike need no explicit transaction here.


async def fetch_all(sql: str, binds: Binds = None, *, name: str | None = None) -> list[dict[str, Any]]:
    async with _connection(transactional=False, label=DB.METER_CONNECTION) as session:
        return await session.fetch_all(sql, binds, name=name)


async def fetch_one(sql: str, binds: Binds = None, *, name: str | None = None) -> dict[str, Any] | None:
    async with _connection(transactional=False, label=DB.METER_CONNECTION) as session:
        return await session.fetch_one(sql, binds, name=name)


async def fetch_value(sql: str, binds: Binds = None, *, name: str | None = None) -> Any:
    async with _connection(transactional=False, label=DB.METER_CONNECTION) as session:
        return await session.fetch_value(sql, binds, name=name)


async def fetch_all_as(model: type[ModelT], sql: str, binds: Binds = None, *, name: str | None = None) -> list[ModelT]:
    async with _connection(transactional=False, label=DB.METER_CONNECTION) as session:
        return await session.fetch_all_as(model, sql, binds, name=name)


async def fetch_one_as(model: type[ModelT], sql: str, binds: Binds = None, *, name: str | None = None) -> ModelT | None:
    async with _connection(transactional=False, label=DB.METER_CONNECTION) as session:
        return await session.fetch_one_as(model, sql, binds, name=name)


async def execute(sql: str, binds: Binds = None, *, name: str | None = None) -> int:
    async with _connection(transactional=False, label=DB.METER_CONNECTION) as session:
        return await session.execute(sql, binds, name=name)


async def insert_returning_id(sql: str, binds: dict[str, Any], *, name: str | None = None) -> int:
    async with _connection(transactional=False, label=DB.METER_CONNECTION) as session:
        return await session.insert_returning_id(sql, binds, name=name)


async def execute_many(sql: str, binds: Sequence[dict[str, Any]], *, name: str | None = None) -> int:
    """Several rows, ONE transaction: all inserted or none."""
    async with _connection(transactional=True, label=DB.METER_CONNECTION) as session:
        return await session.execute_many(sql, binds, name=name)


async def check_connection() -> None:
    """Raises if the database cannot answer `SELECT 1`."""
    await fetch_value(DB.HEALTH_SQL, name=DB.HEALTH_NAME)
