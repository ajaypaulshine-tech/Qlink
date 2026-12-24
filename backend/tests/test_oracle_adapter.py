"""The Oracle-specific behaviour of db.py, the query builder and the DDL runner (no database needed)."""

import datetime as dt

from pydantic import BaseModel

from src.core.lib import db, query
from src.db.oracle import apply_ddl


def test_binds_are_prefixed_and_converted():
    moment = dt.datetime(2026, 1, 2, 3, 0, tzinfo=dt.timezone(dt.timedelta(hours=3)))
    sql, values = db._prepare(
        "SELECT 1 FROM T WHERE D = :date AND E = :date AND F = :flag AND G = :at",
        dict(date=None, flag=True, at=moment, unused=1),
    )
    assert sql == "SELECT 1 FROM T WHERE D = :b_date AND E = :b_date AND F = :b_flag AND G = :b_at"
    assert values == dict(b_date=None, b_flag=1, b_at=dt.datetime(2026, 1, 2, 0, 0))


def test_lists_are_stored_as_json_and_read_back():
    assert db._prepare("X = :days", dict(days=["MONDAY"]))[1] == dict(b_days='["MONDAY"]')
    assert db._row(["weekly_off", "name"], ['["SUNDAY"]', "[not json"]) == dict(weekly_off=["SUNDAY"], name="[not json")


def test_null_reads_as_empty_string_only_for_str_fields():
    class Row(BaseModel):
        department: str
        note: str | None

    row = db._validate(Row, dict(department=None, note=None))
    assert (row.department, row.note) == ("", None)


def test_in_lists_and_reserved_columns():
    binds: dict = {}
    where = query._where(None, [query.in_("number", ["a", "b"]), query.in_("id", [])], binds)
    assert where == ' WHERE ("NUMBER" IN (:q0, :q1)) AND 1 = 0'
    assert binds == dict(q0="a", q1="b")


def test_ddl_statements_split_on_line_ending_semicolons():
    script = "-- note;\nCREATE TABLE A (\n  B NUMBER\n);\nCOMMENT ON TABLE A IS 'x; y';\n"
    assert apply_ddl.statements(script) == ["CREATE TABLE A (\n  B NUMBER\n)", "COMMENT ON TABLE A IS 'x; y'"]
