# R11 — Every table change is a DDL script

The database schema is defined **only** by the scripts in `src/db/postgres/ddl/`.
Running the numbered scripts, in name order, on an empty database must produce exactly
the schema the code expects. A change made by hand in psql or a GUI, without a script, does not exist.
The local Docker postgres runs them automatically the first time its data volume is empty
(`docker compose --profile local down -v` to start over).

## Files

```
src/db/postgres/ddl/
  01_<prefix>_<table>.sql           CREATE TABLE + constraints + indexes + comments
  02_<prefix>_<table>.sql
  ...
  NN_alter_<prefix>_<table>_<what>.sql   a later change to an existing table
  dev/drop_all.sql                  drops every table, reverse order (DEV only; not run on init)
```

## New table

- One script per table, numbered in FK-safe order (parents first).
- Each table carries the six audit columns:

```sql
CREATED_BY              VARCHAR(255) NOT NULL,
CREATION_DATE           TIMESTAMPTZ DEFAULT now() NOT NULL,
LAST_UPDATED_BY         VARCHAR(255) NOT NULL,
LAST_UPDATE_DATE        TIMESTAMPTZ DEFAULT now() NOT NULL,
EFFECTIVE_START_DATE    TIMESTAMPTZ DEFAULT now() NOT NULL,
EFFECTIVE_END_DATE      TIMESTAMPTZ
```

- Use a `BIGINT GENERATED ALWAYS AS IDENTITY` primary key. Name constraints yourself (`<TABLE>_PK`, `<TABLE>_<COL>_FK`, `<TABLE>_<COLS>_UK`) and add a `COMMENT ON` for the table and each column.
- Register it: add `DROP TABLE IF EXISTS <prefix>_<table>;` to the top of `dev/drop_all.sql` (reverse order). The number in the file name is its place in the run order.

## Changing a table

**Never edit a script that has already run in a shared environment** (DEV / QA / PROD). Add a new numbered script instead:

```sql
-- 07_alter_app_orders_add_priority.sql
ALTER TABLE APP_ORDERS ADD COLUMN PRIORITY VARCHAR(10) DEFAULT 'NORMAL' NOT NULL;
COMMENT ON COLUMN APP_ORDERS.PRIORITY IS 'NORMAL | HIGH';
```

Existing databases need it applied by hand (`psql -f`); fresh ones get it on init. Before anything has been deployed, you may edit the CREATE script directly instead.

## In the same pull request as the DDL

1. The model: `src/db/models/<table>.py` (add, rename or remove the field).
2. The SQL constants: `default.py` (every `SQL_*` that selects or writes the column).
3. The repository functions and schemas affected.
4. Tests.

A pull request that changes a model or SQL without a matching DDL script, or adds DDL without updating the model, is incomplete.

**Checked by:** `rules/check_rules.py` (R11):
- every created table is dropped in `dev/drop_all.sql`
- every table used in SQL in `default.py` is created by a script
