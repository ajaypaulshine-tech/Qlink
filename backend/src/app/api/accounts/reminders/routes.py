"""Payment reminder routes (ACC_REMINDERS). The `accounts.reminders` feature is a paid add-on, off until switched on."""

import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from src.app.api.accounts.access import Books, feature_books
from src.app.api.accounts.reminders import schemas as s
from src.app.api.accounts.reminders import service
from src.core.artifacts.constants.default import ACC_REMINDERS, ACCOUNTS, MODULES
from src.core.utils.metering import Meter

router = APIRouter(prefix=ACCOUNTS.PREFIX, tags=[ACC_REMINDERS.TAG])

ReminderBooks = Annotated[Books, Depends(feature_books(MODULES.ACCOUNTS_REMINDERS))]
ReminderSetup = Annotated[Books, Depends(feature_books(MODULES.ACCOUNTS_REMINDERS, setup=True))]


@router.get(ACC_REMINDERS.LIST_PATH)
async def due_list(
    books: ReminderBooks, as_of: Annotated[dt.date | None, Query(alias=ACC_REMINDERS.PARAM_AS_OF)] = None
) -> s.ReminderList:
    m = Meter(ACC_REMINDERS.METER_LIST)
    try:
        return await service.due_list(books, as_of)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_REMINDERS.LIST_PATH, status_code=status.HTTP_201_CREATED)
async def record(body: s.ReminderIn, books: ReminderBooks) -> s.DueCustomer:
    m = Meter(ACC_REMINDERS.METER_RECORD)
    try:
        return await service.record(books, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_REMINDERS.SETTINGS_PATH)
async def get_settings(books: ReminderBooks) -> s.SettingsOut:
    m = Meter(ACC_REMINDERS.METER_SETTINGS_GET)
    try:
        return await service.get_settings(books)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.put(ACC_REMINDERS.SETTINGS_PATH)
async def save_settings(body: s.SettingsIn, books: ReminderSetup) -> s.SettingsOut:
    m = Meter(ACC_REMINDERS.METER_SETTINGS_SAVE)
    try:
        return await service.save_settings(books, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
