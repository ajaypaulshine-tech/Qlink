"""Stock adjustments (ACCOUNTS_API 8.4) and material issues to jobs."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from src.app.api.accounts.access import Books, feature_books
from src.app.api.accounts.inventory import issue_service, service
from src.app.api.accounts.inventory import schemas as s
from src.core.artifacts.constants.default import ACC_INVENTORY, ACCOUNTS, MODULES
from src.core.utils.metering import Meter

router = APIRouter(prefix=ACCOUNTS.PREFIX, tags=[ACC_INVENTORY.TAG])

Inventory = Annotated[Books, Depends(feature_books(MODULES.ACCOUNTS_INVENTORY))]


@router.get(ACC_INVENTORY.ADJUSTMENTS_PATH)
async def list_adjustments(
    books: Inventory, item_id: Annotated[str | None, Query(alias=ACC_INVENTORY.PARAM_ITEM_ID)] = None
) -> list[s.AdjustmentOut]:
    m = Meter(ACC_INVENTORY.METER_LIST)
    try:
        return await service.list_adjustments(books, item_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_INVENTORY.ADJUSTMENT_PATH)
async def get_adjustment(adjustment_id: str, books: Inventory) -> s.AdjustmentOut:
    m = Meter(ACC_INVENTORY.METER_GET)
    try:
        return await service.get_adjustment(books, adjustment_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_INVENTORY.ADJUSTMENTS_PATH, status_code=status.HTTP_201_CREATED)
async def create_adjustment(body: s.AdjustmentIn, books: Inventory) -> s.AdjustmentOut:
    m = Meter(ACC_INVENTORY.METER_CREATE)
    try:
        return await service.create_adjustment(books, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_INVENTORY.ADJUSTMENT_CANCEL_PATH)
async def cancel_adjustment(adjustment_id: str, body: s.CancelIn, books: Inventory) -> s.AdjustmentOut:
    m = Meter(ACC_INVENTORY.METER_CANCEL)
    try:
        return await service.cancel_adjustment(books, adjustment_id, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_INVENTORY.ISSUES_PATH)
async def list_issues(
    books: Inventory, job_id: Annotated[str | None, Query(alias=ACC_INVENTORY.PARAM_JOB_ID)] = None
) -> list[s.IssueOut]:
    m = Meter(ACC_INVENTORY.METER_ISSUE_LIST)
    try:
        return await issue_service.list_issues(books, job_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_INVENTORY.ISSUE_PATH)
async def get_issue(issue_id: str, books: Inventory) -> s.IssueOut:
    m = Meter(ACC_INVENTORY.METER_ISSUE_GET)
    try:
        return await issue_service.get_issue(books, issue_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_INVENTORY.ISSUES_PATH, status_code=status.HTTP_201_CREATED)
async def create_issue(body: s.IssueIn, books: Inventory) -> s.IssueOut:
    m = Meter(ACC_INVENTORY.METER_ISSUE_CREATE)
    try:
        return await issue_service.create_issue(books, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_INVENTORY.ISSUE_CANCEL_PATH)
async def cancel_issue(issue_id: str, body: s.CancelIn, books: Inventory) -> s.IssueOut:
    m = Meter(ACC_INVENTORY.METER_ISSUE_CANCEL)
    try:
        return await issue_service.cancel_issue(books, issue_id, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
