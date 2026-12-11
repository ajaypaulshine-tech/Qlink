"""Repositories: one `<table>_repository.py` per table, holding its SQL and thin
async functions. They never open connections or cursors and never catch DB
errors -- every statement runs through `src.core.lib.db`, which meters it, logs
the failing SQL and turns PostgreSQL errors into API errors (409 / 400 / 503).

    # src/db/repository/order_repository.py
    from src.core.artifacts.constants.default import AUDIT, ORDERS   # ORDERS: this table's SQL + labels
    from src.core.lib import db
    from src.db.models.order import Order

    async def get_order(order_id: int) -> Order | None:
        return await db.fetch_one_as(Order, ORDERS.SQL_GET, dict(order_id=order_id), name=ORDERS.METER_GET)

    async def create_order(user_id: str, title: str, actor: str) -> int:
        binds = dict(user_id=user_id, title=title, actor=actor)
        return await db.insert_returning_id(ORDERS.SQL_INSERT, binds, name=ORDERS.METER_CREATE)

    async def delete_order(order_id: int, actor: str) -> bool:
        binds = dict(order_id=order_id, actor=actor)
        return await db.execute(ORDERS.SQL_SOFT_DELETE, binds, name=ORDERS.METER_DELETE) > 0

with, in src/core/artifacts/constants/default.py:

    class ORDERS:
        SQL_GET: Final = "SELECT * FROM APP_ORDERS WHERE ORDER_ID = :order_id AND " + AUDIT.ACTIVE_FILTER
        SQL_INSERT: Final = (
            "INSERT INTO APP_ORDERS (USER_ID, TITLE, CREATED_BY, LAST_UPDATED_BY) "
            "VALUES (:user_id, :title, :actor, :actor) RETURNING ORDER_ID INTO :generated_id"
        )
        SQL_SOFT_DELETE: Final = (
            "UPDATE APP_ORDERS SET " + AUDIT.SOFT_DELETE_SET + " WHERE ORDER_ID = :order_id AND " + AUDIT.ACTIVE_FILTER
        )
        METER_GET: Final = "orders.get"
        METER_CREATE: Final = "orders.create"
        METER_DELETE: Final = "orders.delete"

Several writes that must succeed or fail together share one transaction:

    async with db.transaction() as tx:
        order_id = await tx.insert_returning_id(ORDERS.SQL_INSERT, binds, name=ORDERS.METER_CREATE)
        await tx.execute_many(ORDERS.SQL_INSERT_LINE, lines, name=ORDERS.METER_CREATE_LINES)
"""
