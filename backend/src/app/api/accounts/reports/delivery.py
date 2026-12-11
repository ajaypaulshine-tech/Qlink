"""Hands a report back as JSON (for the screen) or as a file (pdf, xlsx, csv)."""

import datetime as dt
from typing import Any

from fastapi import Response
from fastapi.responses import JSONResponse

from src.app.api.accounts.reports import export
from src.app.api.reports import render
from src.core.artifacts.constants.default import ACC_REPORTS, REPORTS
from src.core.exceptions import BadRequestError

_EXPORTERS = {
    ACC_REPORTS.EXPORT_TRIAL_BALANCE: export.trial_balance,
    ACC_REPORTS.EXPORT_PNL: export.profit_and_loss,
    ACC_REPORTS.EXPORT_BALANCE_SHEET: export.balance_sheet,
    ACC_REPORTS.EXPORT_AGEING: export.ageing,
    ACC_REPORTS.EXPORT_ANALYSIS: export.analysis,
    ACC_REPORTS.EXPORT_STOCK: export.stock,
    ACC_REPORTS.EXPORT_JOBS: export.job_costing,
    ACC_REPORTS.EXPORT_DAY_BOOK: export.day_book,
}
_FORMATS = {
    ACC_REPORTS.FORMAT_PDF: (REPORTS.PDF, ACC_REPORTS.EXT_PDF, REPORTS.MEDIA_TYPES[REPORTS.PDF]),
    ACC_REPORTS.FORMAT_XLSX: (REPORTS.EXCEL, ACC_REPORTS.EXT_XLSX, REPORTS.MEDIA_TYPES[REPORTS.EXCEL]),
    ACC_REPORTS.FORMAT_CSV: (REPORTS.CSV, ACC_REPORTS.EXT_CSV, REPORTS.MEDIA_TYPES[REPORTS.CSV]),
}


def _json(model: Any) -> Any:
    """The report as JSON-ready data: camelCase names, amounts as three-place strings. Pure."""
    if isinstance(model, list):
        return [_json(item) for item in model]
    return model.model_dump(mode=ACC_REPORTS.DUMP_MODE, by_alias=True)


def deliver(model: Any, fmt: str, name: str, *extra: Any) -> Response:
    """JSON by default; pdf, xlsx or csv as an attachment built from the very same data. Pure."""
    kind = (fmt or ACC_REPORTS.FORMAT_JSON).lower()
    if kind == ACC_REPORTS.FORMAT_JSON:
        return JSONResponse(content=_json(model))
    if kind not in _FORMATS:
        raise BadRequestError(ACC_REPORTS.MSG_BAD_FORMAT)
    render_as, extension, media_type = _FORMATS[kind]
    content = render.render(render_as, _EXPORTERS[name](model, *extra))
    filename = ACC_REPORTS.FILE_NAME.format(name=name, date=dt.date.today().isoformat(), ext=extension)
    return Response(
        content=content, media_type=media_type,
        headers={REPORTS.HEADER_DISPOSITION: REPORTS.DISPOSITION.format(name=filename)},
    )  # fmt: skip
