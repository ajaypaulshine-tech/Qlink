"""Reports (spec 10): the response is the file itself."""

from fastapi import APIRouter, Depends, Response

from src.app.api.reports import service
from src.app.api.reports.schemas import ReportIn
from src.core.artifacts.constants.default import REPORTS, SETUP
from src.core.utils.metering import Meter
from src.dependencies.auth import CurrentUser, require_roles

router = APIRouter(prefix=REPORTS.PREFIX, tags=[REPORTS.TAG])


@router.post(REPORTS.ATTENDANCE_PATH, dependencies=[Depends(require_roles(*SETUP.ROLES_MANAGE))])
async def attendance_report(body: ReportIn, caller: CurrentUser) -> Response:
    m = Meter(REPORTS.METER_GENERATE)
    try:
        report = await service.generate(caller, body)
        return Response(
            content=report.content,
            media_type=report.media_type,
            headers={REPORTS.HEADER_DISPOSITION: REPORTS.DISPOSITION.format(name=report.filename)},
        )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
