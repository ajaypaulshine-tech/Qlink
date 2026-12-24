"""The ONE place the app talks to Oracle: pool, connections, every query, every DB error.

Nothing else imports `oracledb` or opens a connection. Repositories hold SQL text and
call these functions:

    from src.core.lib import db

    rows  = await db.fetch_all("SELECT ... WHERE USER_ID = :uid", {"uid": uid}, name="orders.list")
    order = await db.fetch_one_as(Order, "SELECT ... WHERE ORDER_ID = :id", {"id": 1})
    total = await db.fetch_value("SELECT COUNT(*) FROM ...")
    count = await db.execute("UPDATE ... SET ... WHERE ...", binds)            # commits
    new_id = await db.insert_returning_id("INSERT ... RETURNING ORDER_ID INTO :generated_id", binds)

    async with db.transaction() as tx:          # several writes, ONE commit (rollback on any error)
        order_id = await tx.insert_returning_id(INSERT_ORDER, order_binds)
        await tx.execute_many(INSERT_LINE, [{"order_id": order_id, **line} for line in lines])

SQL is written with NAMED binds (`:name`). `_prepare()` prefixes each name, so a bind may
be called `:date` or `:number` without clashing with an Oracle reserved word.

Every statement runs through `_run()` and every connection through `_connection()`,
so each has exactly one try/except: one metering line per query (`db.fetch_all[orders.list]
took 0.012s`), the failing SQL logged (text only -- bind VALUES may hold personal data),
and database errors turned into API errors:

    (error codes and messages: src/core/artifacts/constants/default.py, class DB)

    ORA-00001 unique / ORA-02291, 02292 FK  -> ConflictError           409
    ORA-01400 / ORA-12899 / ORA-02290 ...   -> BadRequestError         400
    connection lost / DB down               -> ServiceUnavailableError 503
    anything else (bad SQL, ...)            -> re-raised as is         500, logged with traceback

What Oracle stores differently, and how it looks to the rest of the app:

    column names   lower-cased, so rows validate straight into the snake_case models
    BOOLEAN        NUMBER(1); bool binds are sent as 0 / 1
    JSON / arrays  CLOB; lists and dicts are serialised, `DB.JSON_COLUMNS` are parsed back
    ''             stored as NULL; a model field typed `str` reads it back as ''
    timestamps     TIMESTAMP WITH LOCAL TIME ZONE, session in UTC, returned timezone-aware
"""

import asyncio
import json
import re
from collections.abc import AsyncGenerator, Awaitable, Callable, Sequence
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any, TypeVar

import oracledb
from loguru import logger
from pydantic import BaseModel

from src.core.artifacts.constants.default import DB
from src.core.config import PROJECT_ROOT, get_settings
from src.core.exceptions import BadRequestError, ConflictError, ServiceUnavailableError
from src.core.utils.metering import Meter

ModelT = TypeVar("ModelT", bound=BaseModel)
T = TypeVar("T")
Binds = dict[str, Any] | None

_pool: oracledb.AsyncConnectionPool | None = None
_pool_lock = asyncio.Lock()

#: Raised before any ORA code exists: refused / DNS / timed-out connection, closed connection.
_UNAVAILABLE_EXCEPTIONS = (OSError, TimeoutError, oracledb.InterfaceError)

# ── Database error -> API error ────────────────────────────────────────────

# Error codes, messages and labels: src/core/artifacts/constants/default.py (DB).


def _error_code(exc: BaseException) -> str:
    detail = exc.args[0] if isinstance(exc, oracledb.Error) and exc.args else None
    return getattr(detail, DB.ERROR_CODE_ATTR, None) or DB.UNKNOWN_CODE


def translate_error(exc: BaseException) -> BaseException:
    """The API error for a database error, or `exc` itself when it is a bug (bad SQL,
    missing table...) that should surface as a 500 with its traceback."""
    code = _error_code(exc)
    if code in DB.CONFLICTS:
        return ConflictError(DB.MSG_WITH_CODE.format(message=DB.CONFLICTS[code], code=code))
    if code in DB.BAD_DATA:
        return BadRequestError(DB.MSG_WITH_CODE.format(message=DB.BAD_DATA[code], code=code))
    if code in DB.UNAVAILABLE or isinstance(exc, _UNAVAILABLE_EXCEPTIONS):
        return ServiceUnavailableError(DB.MSG_UNAVAILABLE.format(code=code))
    return exc


def _sql_preview(sql: str) -> str:
    # R07: technical - collapse whitespace in SQL before logging it
    return re.sub(DB.SQL_WHITESPACE_PATTERN, DB.SQL_WHITESPACE_REPLACEMENT, sql).strip()[: DB.SQL_PREVIEW_MAX_CHARS]


def _bind_value(value: Any) -> Any:
    """A Python value as Oracle stores it. Pure helper."""
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, datetime) and value.tzinfo is not None:
        return value.astimezone(UTC).replace(tzinfo=None)  # the session runs in UTC
    if isinstance(value, dict | list):
        return json.dumps(value, default=str)
    return value


def _prepare(sql: str, binds: dict[str, Any] | None) -> tuple[str, dict[str, Any]]:
    """Prefix every `:name` and keep only the values the statement uses."""
    values = binds or {}
    used: dict[str, Any] = {}

    def rename(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in values:
            raise KeyError(DB.MSG_MISSING_BIND.format(name=name))
        used[DB.BIND_PREFIX + name] = _bind_value(values[name])
        return DB.BIND_MARKER.format(name=DB.BIND_PREFIX + name)

    # R07: technical - rewrite :named binds so none collides with a reserved word
    return re.sub(DB.NAMED_BIND_PATTERN, rename, sql), used


def _timestamp_sizes(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Without this a datetime bind is sent as DATE and loses its fraction of a second."""
    return {name: oracledb.DB_TYPE_TIMESTAMP for row in rows for name, v in row.items() if isinstance(v, datetime)}


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC)


def _as_date(value: datetime) -> date:
    return value.date()


def _output_type(cursor: Any, column: Any) -> Any:
    """How a result column is read: exact decimals, plain dates, UTC timestamps, CLOBs as text."""
    size = cursor.arraysize
    if column.type_code is oracledb.DB_TYPE_NUMBER:
        whole = column.scale == 0 and column.precision > 0
        return cursor.var(int if whole else Decimal, arraysize=size)
    if column.type_code is oracledb.DB_TYPE_DATE:
        return cursor.var(oracledb.DB_TYPE_DATE, arraysize=size, outconverter=_as_date)
    if column.type_code in (oracledb.DB_TYPE_TIMESTAMP_LTZ, oracledb.DB_TYPE_TIMESTAMP_TZ):
        return cursor.var(column.type_code, arraysize=size, outconverter=_as_utc)
    if column.type_code is oracledb.DB_TYPE_CLOB:
        return cursor.var(oracledb.DB_TYPE_LONG, arraysize=size)
    return None


def _row(names: list[str], values: Sequence[Any]) -> dict[str, Any]:
    row = dict(zip(names, values, strict=True))
    for name in DB.JSON_COLUMNS:
        if isinstance(row.get(name), str):
            row[name] = json.loads(row[name])
    return row


def _validate(model: type[ModelT], row: dict[str, Any]) -> ModelT:
    """Oracle stores '' as NULL: give a field typed `str` its empty string back."""
    for name, info in model.model_fields.items():
        if info.annotation is str and name in row and row[name] is None:
            row[name] = DB.EMPTY
    return model.model_validate(row)


async def _init_session(conn: oracledb.AsyncConnection, requested_tag: str) -> None:
    """Once per new connection."""
    m = Meter(DB.METER_INIT_SESSION)
    try:
        conn.outputtypehandler = _output_type
        with conn.cursor() as cursor:
            await cursor.execute(DB.SESSION_SQL)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Pool ────────────────────────────────────────────────────────────────────


def connect_args() -> dict[str, Any]:
    """Driver arguments for the configured database (also used by the DDL runner)."""
    settings = get_settings()
    if not settings.database_configured:
        raise ServiceUnavailableError(DB.MSG_NOT_CONFIGURED)
    args: dict[str, Any] = dict(
        user=settings.oracle_user,
        password=settings.oracle_password,
        dsn=settings.oracle_dsn,
        tcp_connect_timeout=DB.CONNECT_TIMEOUT_SECONDS,
    )
    if settings.oracle_wallet_dir:  # mutual TLS (Autonomous Database wallet)
        wallet = str((PROJECT_ROOT / settings.oracle_wallet_dir).resolve())
        args.update(config_dir=wallet, wallet_location=wallet, wallet_password=settings.oracle_wallet_password)
    return args


async def get_pool() -> oracledb.AsyncConnectionPool:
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
            _pool = oracledb.create_pool_async(
                **connect_args(),
                min=settings.oracle_pool_min,
                max=settings.oracle_pool_max,
                session_callback=_init_session,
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
            await _pool.close(force=True)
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
        if isinstance(exc, oracledb.Error):
            logger.opt(depth=1).warning(DB.LOG_SQL_FAILED.format(code=_error_code(exc), sql=_sql_preview(sql)))
        m.error(error)
        raise error from (exc if error is not exc else None)
    finally:
        m.done()


class Session:
    """One connection's statements. Get one from `transaction()`; the module-level
    functions below use a short-lived one per call."""

    def __init__(self, conn: oracledb.AsyncConnection) -> None:
        self._conn = conn

    async def _select(self, sql: str, binds: Binds, limit: int | None = None) -> list[dict[str, Any]]:
        prepared, values = _prepare(sql, binds)
        with self._conn.cursor() as cursor:
            cursor.setinputsizes(**_timestamp_sizes([values]))
            await cursor.execute(prepared, values)
            rows = await (cursor.fetchall() if limit is None else cursor.fetchmany(limit))
            names = [column.name.lower() for column in cursor.description]
            return [_row(names, row) for row in rows]

    async def _write(self, sql: str, binds: Binds) -> int:
        prepared, values = _prepare(sql, binds)
        with self._conn.cursor() as cursor:
            cursor.setinputsizes(**_timestamp_sizes([values]))
            await cursor.execute(prepared, values)
            return cursor.rowcount

    async def fetch_all(self, sql: str, binds: Binds = None, *, name: str | None = None) -> list[dict[str, Any]]:
        async def work(raw: str) -> list[dict[str, Any]]:
            return await self._select(raw, binds)

        return await _run(DB.OP_FETCH_ALL, sql, name, work)

    async def fetch_one(self, sql: str, binds: Binds = None, *, name: str | None = None) -> dict[str, Any] | None:
        async def work(raw: str) -> dict[str, Any] | None:
            rows = await self._select(raw, binds, limit=1)
            return rows[0] if rows else None

        return await _run(DB.OP_FETCH_ONE, sql, name, work)

    async def fetch_value(self, sql: str, binds: Binds = None, *, name: str | None = None) -> Any:
        """First column of the first row (e.g. `SELECT COUNT(*) ...`), or None."""

        async def work(raw: str) -> Any:
            rows = await self._select(raw, binds, limit=1)
            return next(iter(rows[0].values())) if rows else None

        return await _run(DB.OP_FETCH_VALUE, sql, name, work)

    async def fetch_all_as(
        self, model: type[ModelT], sql: str, binds: Binds = None, *, name: str | None = None
    ) -> list[ModelT]:
        async def work(raw: str) -> list[ModelT]:
            return [_validate(model, row) for row in await self._select(raw, binds)]

        return await _run(DB.OP_FETCH_ALL_AS, sql, name or model.__name__, work)

    async def fetch_one_as(
        self, model: type[ModelT], sql: str, binds: Binds = None, *, name: str | None = None
    ) -> ModelT | None:
        async def work(raw: str) -> ModelT | None:
            rows = await self._select(raw, binds, limit=1)
            return _validate(model, rows[0]) if rows else None

        return await _run(DB.OP_FETCH_ONE_AS, sql, name or model.__name__, work)

    async def execute(self, sql: str, binds: Binds = None, *, name: str | None = None) -> int:
        """INSERT / UPDATE / DELETE; returns the affected row count."""

        async def work(raw: str) -> int:
            return await self._write(raw, binds)

        return await _run(DB.OP_EXECUTE, sql, name, work)

    async def insert_unless_duplicate(self, sql: str, binds: Binds = None, *, name: str | None = None) -> bool:
        """INSERT one row; False, and nothing written, when a unique key already holds it."""

        async def work(raw: str) -> bool:
            try:
                await self._write(raw, binds)
            except oracledb.IntegrityError as exc:
                if _error_code(exc) != DB.DUPLICATE_KEY_CODE:
                    raise
                return False
            return True

        return await _run(DB.OP_INSERT_UNLESS_DUPLICATE, sql, name, work)

    async def insert_returning_id(self, sql: str, binds: dict[str, Any], *, name: str | None = None) -> int:
        """`INSERT ... RETURNING <pk> INTO :generated_id` -- returns the new id."""

        async def work(raw: str) -> int:
            with self._conn.cursor() as cursor:
                generated = cursor.var(int)
                prepared, values = _prepare(raw, {**binds, DB.GENERATED_ID_BIND: generated})
                cursor.setinputsizes(**_timestamp_sizes([values]))
                await cursor.execute(prepared, values)
                return generated.getvalue()[0]

        return await _run(DB.OP_INSERT_RETURNING_ID, sql, name, work)

    async def execute_many(self, sql: str, binds: Sequence[dict[str, Any]], *, name: str | None = None) -> int:
        """Batch DML for many bind sets; returns the number of bind sets run."""

        async def work(raw: str) -> int:
            if not binds:
                return 0
            prepared = _prepare(raw, binds[0])[0]
            rows = [_prepare(raw, row)[1] for row in binds]
            with self._conn.cursor() as cursor:
                cursor.setinputsizes(**_timestamp_sizes(rows))
                await cursor.executemany(prepared, rows)
            return len(rows)

        return await _run(DB.OP_EXECUTE_MANY.format(count=len(binds)), sql, name, work)


# ── Connections and transactions ───────────────────────────────────────────


@asynccontextmanager
async def _connection(*, transactional: bool, label: str) -> AsyncGenerator[Session, None]:
    """A pooled connection as a Session. With `transactional`, everything runs in
    one transaction: committed at the end, rolled back on ANY error (incl.
    cancellation). Always released."""
    m = Meter(label)
    try:
        pool = await get_pool()
        # The wait is bounded here: a wallet's connect string carries its own long retry loop (R10).
        conn = await asyncio.wait_for(pool.acquire(), DB.ACQUIRE_TIMEOUT_SECONDS)
        async with conn:  # released on exit; an uncommitted transaction is rolled back
            conn.autocommit = not transactional
            yield Session(conn)
            if transactional:
                await conn.commit()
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
# A single statement is atomic in Oracle (autocommit on), so reads and writes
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


async def insert_unless_duplicate(sql: str, binds: Binds = None, *, name: str | None = None) -> bool:
    async with _connection(transactional=False, label=DB.METER_CONNECTION) as session:
        return await session.insert_unless_duplicate(sql, binds, name=name)


async def execute_many(sql: str, binds: Sequence[dict[str, Any]], *, name: str | None = None) -> int:
    """Several rows, ONE transaction: all inserted or none."""
    async with _connection(transactional=True, label=DB.METER_CONNECTION) as session:
        return await session.execute_many(sql, binds, name=name)


async def check_connection() -> None:
    """Raises if the database cannot answer a trivial query."""
    await fetch_value(DB.HEALTH_SQL, name=DB.HEALTH_NAME)
