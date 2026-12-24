"""Spreadsheet exports guard against formula injection without failing on text that looks like a formula."""

import io

import pytest
from openpyxl import load_workbook

from src.app.api.reports.render import Section, to_csv, to_xlsx

RISKY = ["=SUM(A1)", "+1", "-12.500", "@cmd"]


def _section() -> Section:
    return Section(title="Test", headers=("Text",), rows=[[cell] for cell in RISKY])


def test_csv_quotes_formula_like_text():
    lines = to_csv([_section()]).decode().splitlines()
    for cell in RISKY:
        assert "'" + cell in lines


@pytest.mark.parametrize("cell", RISKY)
def test_xlsx_stores_formula_like_text_as_text(cell):
    sheet = load_workbook(io.BytesIO(to_xlsx([_section()]))).active
    values = [row[0] for row in sheet.iter_rows(values_only=True)]
    assert "'" + cell in values
