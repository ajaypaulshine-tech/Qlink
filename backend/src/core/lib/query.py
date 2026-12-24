"""The query builder (R12): SQL text and binds from a Pydantic model plus conditions.

Repositories do not write SQL with variable parts. They describe the query:

    conds = [eq("company_id", scope.company_id), search(("name", "code"), text), eq_if("status", status)]
    page = await query.fetch_page(Company, conds, sort_by="name", sort_dir="asc", page=1, page_size=10)
    one = await query.fetch_one(Company, [eq("id", company_id)])
    await query.insert(Company, dict(id=new_id, name=name, ...), actor=actor)
    await query.update(Company, dict(name=name), [eq("id", company_id)], actor=actor)
    await query.soft_delete(Shift, [eq("id", shift_id)], actor=actor)

- Identifiers (table, view, columns, sort field) come from the model class or are checked
  against its fields; an unknown filter or sort field is a 400. Values are always binds.
- Reads select from the model's view (soft-deleted rows already hidden); writes go to the table.
- `None` in a conditions list is skipped, so optional filters read naturally (`eq_if`).
- Pass `tx=` (a `db.transaction()` session) to run in the caller's transaction.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum, auto
from typing import Any, TypeVar

from src.core.artifacts.constants.default import QUERY, TEXT
from src.core.exceptions import BadRequestError
from src.core.lib import db
from src.core.utils.metering import Meter
from src.db.models._base import Entity, Page

ModelT = TypeVar("ModelT", bound=Entity)
Runner = Any  # `db` (module) or a `db.Session`: both expose the same functions


class Op(Enum):
    EQ = auto()
    NE = auto()
    GT = auto()
    GTE = auto()
    LT = auto()
    LTE = auto()
    IN = auto()
    EQ_CI = auto()
    IS_NULL = auto()
    NOT_NULL = auto()
    SEARCH = auto()


_TEMPLATES = {
    Op.EQ: QUERY.TPL_EQ,
    Op.NE: QUERY.TPL_NE,
    Op.GT: QUERY.TPL_GT,
    Op.GTE: QUERY.TPL_GTE,
    Op.LT: QUERY.TPL_LT,
    Op.LTE: QUERY.TPL_LTE,
    Op.EQ_CI: QUERY.TPL_EQ_CI,
    Op.IS_NULL: QUERY.TPL_IS_NULL,
    Op.NOT_NULL: QUERY.TPL_NOT_NULL,
}


@dataclass(frozen=True)
class Cond:
    column: str | tuple[str, ...]
    op: Op
    value: Any = None


Conds = Sequence[Cond | None]


# ── Condition helpers ───────────────────────────────────────────────────────


def eq(column: str, value: Any) -> Cond:
    return Cond(column, Op.EQ, value)


def eq_if(column: str, value: Any) -> Cond | None:
    """Equality filter that disappears when `value` is None or empty."""
    return None if value is None or value == TEXT.EMPTY else Cond(column, Op.EQ, value)


def ne(column: str, value: Any) -> Cond:
    return Cond(column, Op.NE, value)


def gte_if(column: str, value: Any) -> Cond | None:
    return None if value is None or value == TEXT.EMPTY else Cond(column, Op.GTE, value)


def lte_if(column: str, value: Any) -> Cond | None:
    return None if value is None or value == TEXT.EMPTY else Cond(column, Op.LTE, value)


def lt_if(column: str, value: Any) -> Cond | None:
    return None if value is None or value == TEXT.EMPTY else Cond(column, Op.LT, value)


def gte(column: str, value: Any) -> Cond:
    return Cond(column, Op.GTE, value)


def lte(column: str, value: Any) -> Cond:
    return Cond(column, Op.LTE, value)


def lt(column: str, value: Any) -> Cond:
    return Cond(column, Op.LT, value)


def gt(column: str, value: Any) -> Cond:
    return Cond(column, Op.GT, value)


def in_(column: str, values: Sequence[Any]) -> Cond:
    return Cond(column, Op.IN, list(values))


def eq_ci(column: str, value: Any) -> Cond:
    """Case-insensitive equality; the caller trims the value."""
    return Cond(column, Op.EQ_CI, value)


def is_null(column: str) -> Cond:
    return Cond(column, Op.IS_NULL)


def not_null(column: str) -> Cond:
    return Cond(column, Op.NOT_NULL)


def search(columns: Sequence[str], text: str | None) -> Cond | None:
    """Case-insensitive 'contains' over several text columns (any may match)."""
    cleaned = (text or TEXT.EMPTY).strip()
    return Cond(tuple(columns), Op.SEARCH, cleaned) if cleaned else None


# ── Assembly ────────────────────────────────────────────────────────────────


def _identifier(name: str) -> str:
    if not name.isidentifier():
        raise ValueError(QUERY.ERR_BAD_IDENTIFIER.format(name=name))
    if name.lower() in QUERY.RESERVED_COLUMNS:
        return QUERY.TPL_QUOTED.format(name=name.upper())
    return name


def _any_in(column: str, values: Sequence[Any], binds: dict[str, Any]) -> str:
    """`col IN (:q0, :q1, ...)`, split at Oracle's list limit; no values match nothing."""
    names = []
    for value in values:
        name = QUERY.BIND_PREFIX + str(len(binds))
        binds[name] = value
        names.append(QUERY.TPL_BIND.format(bind=name))
    chunks = [
        QUERY.TPL_IN.format(col=column, binds=QUERY.COMMA_SPACE.join(names[i : i + QUERY.IN_LIMIT]))
        for i in range(0, len(names), QUERY.IN_LIMIT)
    ]
    return QUERY.TPL_ANY_OF.format(parts=QUERY.SQL_OR.join(chunks)) if chunks else QUERY.SQL_NEVER


def _read_column(model: type[Entity], name: str) -> str:
    if name not in model.model_fields:
        raise BadRequestError(QUERY.MSG_UNKNOWN_COLUMN.format(column=name))
    return name


def _like(text: str) -> str:
    for char in QUERY.LIKE_ESCAPE_CHARS:
        text = text.replace(char, QUERY.LIKE_ESCAPE + char)
    return QUERY.LIKE_WILDCARD + text.lower() + QUERY.LIKE_WILDCARD


def _read_where(model: type[Entity], conds: Conds, binds: dict[str, Any]) -> str:
    """WHERE for a read. Views already hide deleted rows; a table read must filter them itself."""
    columns = set(model.model_fields)
    if model.has_view:
        return _where(columns, conds, binds)
    return _where(columns | {QUERY.ACTIVE_COLUMN}, [*conds, is_null(QUERY.ACTIVE_COLUMN)], binds)


def _where(columns: set[str] | None, conds: Conds, binds: dict[str, Any]) -> str:
    """`" WHERE ..."` (or empty) for the conditions; `columns` restricts them to a model's fields."""
    parts: list[str] = []

    def column(name: str) -> str:
        if columns is not None and name not in columns:
            raise BadRequestError(QUERY.MSG_UNKNOWN_COLUMN.format(column=name))
        return _identifier(name)

    for cond in conds:
        if cond is None:
            continue
        if cond.op is Op.SEARCH:
            like = QUERY.BIND_PREFIX + str(len(binds))
            binds[like] = _like(str(cond.value))
            any_of = QUERY.SQL_OR.join(
                QUERY.TPL_LIKE.format(col=column(c), bind=like)
                for c in cond.column  # type: ignore[union-attr]
            )
            parts.append(QUERY.TPL_ANY_OF.format(parts=any_of))
            continue
        if cond.op is Op.IN:
            parts.append(_any_in(column(str(cond.column)), cond.value, binds))
            continue
        template = _TEMPLATES[cond.op]
        if cond.op in (Op.IS_NULL, Op.NOT_NULL):
            parts.append(template.format(col=column(str(cond.column))))
            continue
        bind = QUERY.BIND_PREFIX + str(len(binds))
        binds[bind] = cond.value
        parts.append(template.format(col=column(str(cond.column)), bind=bind))
    return QUERY.TPL_WHERE.format(conditions=QUERY.SQL_AND.join(parts)) if parts else TEXT.EMPTY


def _field_for(model: type[Entity], sort_by: str | None, default: str) -> str:
    """The model field a `sortBy` names: the camelCase alias or the snake_case name."""
    if not sort_by:
        return default
    for name, info in model.model_fields.items():
        if sort_by in (name, info.alias):
            return name
    raise BadRequestError(QUERY.MSG_UNKNOWN_COLUMN.format(column=sort_by))


def _order(terms: Sequence[tuple[str, bool]]) -> str:
    """`" ORDER BY a ASC, b DESC"` from (column, descending) pairs, or empty."""
    if not terms:
        return TEXT.EMPTY
    rendered = QUERY.COMMA_SPACE.join(
        QUERY.TPL_ORDER_TERM.format(
            column=_identifier(column), direction=QUERY.DIR_DESC.upper() if desc else QUERY.DIR_ASC.upper()
        )
        for column, desc in terms
    )
    return QUERY.TPL_ORDER.format(terms=rendered)


# ── Reads ───────────────────────────────────────────────────────────────────


async def fetch_all(
    model: type[ModelT],
    conds: Conds = (),
    *,
    order_by: Sequence[tuple[str, bool]] = (),
    tx: Runner = None,
) -> list[ModelT]:
    """Every matching row. `order_by` is (field, descending) pairs, checked against the model."""
    m = Meter(QUERY.METER_FETCH_ALL.format(model=model.__name__))
    try:
        binds: dict[str, Any] = {}
        where = _read_where(model, conds, binds)
        order = _order([(_read_column(model, f), d) for f, d in order_by])
        sql = QUERY.TPL_SELECT.format(
            columns=QUERY.SQL_ALL_COLUMNS, source=model.source_name(), where=where, order=order, paging=TEXT.EMPTY
        )
        return await (tx or db).fetch_all_as(model, sql, binds, name=model.__name__)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def fetch_one(model: type[ModelT], conds: Conds, *, tx: Runner = None) -> ModelT | None:
    m = Meter(QUERY.METER_FETCH_ONE.format(model=model.__name__))
    try:
        binds: dict[str, Any] = {}
        where = _read_where(model, conds, binds)
        sql = QUERY.TPL_SELECT.format(
            columns=QUERY.SQL_ALL_COLUMNS,
            source=model.source_name(),
            where=where,
            order=TEXT.EMPTY,
            paging=QUERY.TPL_PAGING.format(limit=1, offset=0),
        )
        return await (tx or db).fetch_one_as(model, sql, binds, name=model.__name__)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def fetch_page(
    model: type[ModelT],
    conds: Conds = (),
    *,
    sort_by: str | None = None,
    sort_dir: str | None = None,
    default_sort: str,
    default_desc: bool = False,
    page: int = QUERY.DEFAULT_PAGE,
    page_size: int = QUERY.DEFAULT_PAGE_SIZE,
    tie_breaker: str = QUERY.ID_COLUMN,
    tx: Runner = None,
) -> Page[ModelT]:
    """One page, sorted over the WHOLE filtered set before paging (a stable `id` tie-break)."""
    m = Meter(QUERY.METER_PAGE.format(model=model.__name__))
    try:
        page = max(page, QUERY.DEFAULT_PAGE)
        page_size = min(max(page_size, 1), QUERY.MAX_PAGE_SIZE)
        binds: dict[str, Any] = {}
        where = _read_where(model, conds, binds)
        field = _field_for(model, sort_by, default_sort)
        desc = (sort_dir or (QUERY.DIR_DESC if default_desc else QUERY.DIR_ASC)).lower() == QUERY.DIR_DESC
        terms = [(field, desc)]
        if tie_breaker in model.model_fields and tie_breaker != field:
            terms.append((tie_breaker, False))
        runner = tx or db
        total = int(
            await runner.fetch_value(
                QUERY.TPL_COUNT.format(source=model.source_name(), where=where), binds, name=model.__name__
            )
        )
        sql = QUERY.TPL_SELECT.format(
            columns=QUERY.SQL_ALL_COLUMNS,
            source=model.source_name(),
            where=where,
            order=_order(terms),
            paging=QUERY.TPL_PAGING.format(limit=page_size, offset=(page - 1) * page_size),
        )
        rows = await runner.fetch_all_as(model, sql, binds, name=model.__name__)
        pages = -(-total // page_size)
        return Page[model](data=rows, total=total, page=page, page_size=page_size, total_pages=pages)  # type: ignore[valid-type]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def count(model: type[Entity], conds: Conds = (), *, tx: Runner = None) -> int:
    m = Meter(QUERY.METER_COUNT.format(model=model.__name__))
    try:
        binds: dict[str, Any] = {}
        where = _read_where(model, conds, binds)
        sql = QUERY.TPL_COUNT.format(source=model.source_name(), where=where)
        return int(await (tx or db).fetch_value(sql, binds, name=model.__name__))
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def exists(model: type[Entity], conds: Conds, *, tx: Runner = None) -> bool:
    m = Meter(QUERY.METER_EXISTS.format(model=model.__name__))
    try:
        binds: dict[str, Any] = {}
        where = _read_where(model, conds, binds)
        sql = QUERY.TPL_EXISTS.format(source=model.source_name(), where=where)
        return await (tx or db).fetch_value(sql, binds, name=model.__name__) is not None
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Writes (to the table; audit columns filled in) ──────────────────────────


async def insert(model: type[Entity], values: dict[str, Any], *, actor: str, tx: Runner = None) -> None:
    """INSERT one row. `values` maps column -> value; CREATED_BY / LAST_UPDATED_BY are added."""
    table = model.table_name()
    m = Meter(QUERY.METER_INSERT.format(table=table))
    try:
        row = {**values, QUERY.ACTOR_COLUMN_CREATED: actor, QUERY.ACTOR_COLUMN_UPDATED: actor}
        columns = QUERY.COMMA_SPACE.join(_identifier(c) for c in row)
        binds = QUERY.COMMA_SPACE.join(QUERY.TPL_BIND.format(bind=c) for c in row)
        sql = QUERY.TPL_INSERT.format(table=table, columns=columns, binds=binds)
        await (tx or db).execute(sql, row, name=table)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def update(model: type[Entity], values: dict[str, Any], conds: Conds, *, actor: str, tx: Runner = None) -> int:
    """UPDATE matching active rows; LAST_UPDATED_BY / LAST_UPDATE_DATE are set. Returns the row count."""
    table = model.table_name()
    m = Meter(QUERY.METER_UPDATE.format(table=table))
    try:
        if not values:
            raise BadRequestError(QUERY.MSG_NOTHING_TO_UPDATE)
        binds: dict[str, Any] = {}
        where = _where(None, [*conds, is_null(QUERY.ACTIVE_COLUMN)], binds)
        assignments = [QUERY.TPL_ASSIGN.format(column=_identifier(c), bind=_set_bind(c)) for c in values]
        actor_bind = _set_bind(QUERY.ACTOR_COLUMN_UPDATED)
        assignments.append(QUERY.TPL_ASSIGN.format(column=QUERY.ACTOR_COLUMN_UPDATED, bind=actor_bind))
        assignments.append(QUERY.UPDATE_DATE_ASSIGN)
        binds.update({_set_bind(c): v for c, v in values.items()})
        binds[actor_bind] = actor
        sql = QUERY.TPL_UPDATE.format(table=table, assignments=QUERY.COMMA_SPACE.join(assignments), where=where)
        return await (tx or db).execute(sql, binds, name=table)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def _set_bind(column: str) -> str:
    return QUERY.SET_BIND_PREFIX + column


async def soft_delete(model: type[Entity], conds: Conds, *, actor: str, tx: Runner = None) -> int:
    """Mark matching rows deleted (EFFECTIVE_END_DATE); nothing is ever physically removed."""
    table = model.table_name()
    m = Meter(QUERY.METER_DELETE.format(table=table))
    try:
        binds: dict[str, Any] = {}
        where = _where(None, [*conds, is_null(QUERY.ACTIVE_COLUMN)], binds)
        assignments = [
            QUERY.SOFT_DELETE_ASSIGN,
            QUERY.TPL_ASSIGN.format(column=QUERY.ACTOR_COLUMN_UPDATED, bind=_set_bind(QUERY.ACTOR_COLUMN_UPDATED)),
            QUERY.UPDATE_DATE_ASSIGN,
        ]
        binds[_set_bind(QUERY.ACTOR_COLUMN_UPDATED)] = actor
        sql = QUERY.TPL_UPDATE.format(table=table, assignments=QUERY.COMMA_SPACE.join(assignments), where=where)
        return await (tx or db).execute(sql, binds, name=table)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
