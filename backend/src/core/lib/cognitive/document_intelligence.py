"""Azure AI Document Intelligence client (REST, no SDK dependency).

Extracts text, tables, key-value pairs and layout from PDFs, images and Office
files using a prebuilt or custom model:

    result = await docintelligence.analyze(pdf_bytes)                         # prebuilt-layout, markdown
    result = await docintelligence.analyze(url="https://.../invoice.pdf", model_id="prebuilt-invoice")
    result.content        # full text (markdown by default -- good input for an LLM or chunker)
    result.tables         # [{"row_count", "column_count", "cells": [...]}]
    result.key_value_pairs
    result.raw            # the full analyzeResult for anything else

Flow: POST `.../documentModels/{model}:analyze` -> 202 + `Operation-Location`
-> poll that URL until `succeeded` / `failed`, honouring `Retry-After`.
Common models: prebuilt-read, prebuilt-layout, prebuilt-invoice,
prebuilt-receipt, prebuilt-idDocument, or your custom model id.
URLs, parameter and field names: `DOCINTELLIGENCE` in `src/core/artifacts/constants/default.py`.
"""

import asyncio
import base64
import time
from typing import Any

import httpx
from loguru import logger
from pydantic import BaseModel, Field

from src.core.artifacts.constants.default import (
    DOCINTELLIGENCE,
    TEXT,
    DocIntelligenceOutputFormat,
)
from src.core.utils.metering import Meter

D = DOCINTELLIGENCE


class DocumentAnalysis(BaseModel):
    model_id: str
    content: str = D.EMPTY_CONTENT
    content_format: str = D.FORMAT_TEXT
    page_count: int = 0
    tables: list[dict[str, Any]] = Field(default_factory=list)
    key_value_pairs: list[dict[str, Any]] = Field(default_factory=list)
    documents: list[dict[str, Any]] = Field(default_factory=list)
    raw: dict[str, Any] = Field(default_factory=dict, repr=False)


class DocumentIntelligenceError(RuntimeError):
    pass


def _retry_delay(header: str | None, default: float) -> float:
    return float(header) if header and header.isdigit() else default


class DocumentIntelligenceClient:
    def __init__(
        self,
        *,
        endpoint: str,
        api_key: str,
        api_version: str,
        default_model: str,
        poll_interval_seconds: float,
        timeout_seconds: int,
    ) -> None:
        self._endpoint = endpoint.rstrip(TEXT.SLASH)
        self._api_version = api_version
        self.default_model = default_model
        self._poll_interval = poll_interval_seconds
        self._timeout = timeout_seconds
        self._http = httpx.AsyncClient(timeout=D.HTTP_TIMEOUT_SECONDS, headers={D.HEADER_SUBSCRIPTION_KEY: api_key})

    async def analyze(
        self,
        data: bytes | None = None,
        *,
        url: str | None = None,
        model_id: str | None = None,
        output_format: DocIntelligenceOutputFormat = D.FORMAT_MARKDOWN,
        pages: str | None = None,
        features: list[str] | None = None,
        locale: str | None = None,
    ) -> DocumentAnalysis:
        """Analyze a document given as raw `data` bytes OR a public `url`.

        `pages` limits the range ("1-3,5"); `features` enables add-ons such as
        "keyValuePairs", "ocrHighResolution", "languages", "barcodes".
        """
        m = Meter(D.METER_ANALYZE.format(model=model_id or self.default_model))
        try:
            if (data is None) == (url is None):
                raise ValueError(D.ERR_DATA_OR_URL)
            model = model_id or self.default_model
            params: dict[str, str] = {D.PARAM_API_VERSION: self._api_version, D.PARAM_OUTPUT_FORMAT: output_format}
            if pages:
                params[D.PARAM_PAGES] = pages
            if features:
                params[D.PARAM_FEATURES] = D.FEATURE_SEPARATOR.join(features)
            if locale:
                params[D.PARAM_LOCALE] = locale
            if data is not None:
                body = {D.BODY_BASE64: base64.b64encode(data).decode(D.BODY_ENCODING)}
            else:
                body = {D.BODY_URL: url}

            response = await self._http.post(
                D.ANALYZE_URL.format(endpoint=self._endpoint, model=model), params=params, json=body
            )
            if response.status_code != D.HTTP_ACCEPTED:
                raise DocumentIntelligenceError(
                    D.ERR_ANALYZE_HTTP.format(status=response.status_code, text=response.text[: D.ERROR_TEXT_LIMIT])
                )
            operation_url = response.headers.get(D.HEADER_OPERATION_LOCATION)
            if not operation_url:
                raise DocumentIntelligenceError(D.ERR_NO_OPERATION_LOCATION)
            result = await self._poll(operation_url, response.headers.get(D.HEADER_RETRY_AFTER))
            return self._to_analysis(model, result)
        except Exception as exc:
            m.error(exc)
            raise
        finally:
            m.done()

    # `_poll` and `_to_analysis` run only inside `analyze`'s try.

    async def _poll(self, operation_url: str, retry_after: str | None) -> dict[str, Any]:
        deadline = time.monotonic() + self._timeout
        delay = _retry_delay(retry_after, self._poll_interval)
        while True:
            await asyncio.sleep(delay)
            response = await self._http.get(operation_url)
            if response.status_code >= D.HTTP_ERROR_MIN:
                raise DocumentIntelligenceError(
                    D.ERR_POLL_HTTP.format(status=response.status_code, text=response.text[: D.ERROR_TEXT_LIMIT])
                )
            body = response.json()
            state = body.get(D.POLL_STATUS)
            if state == D.POLL_SUCCEEDED:
                return body.get(D.POLL_RESULT) or {}
            if state == D.POLL_FAILED:
                raise DocumentIntelligenceError(D.ERR_ANALYSIS_FAILED.format(error=body.get(D.POLL_ERROR)))
            if time.monotonic() > deadline:
                raise DocumentIntelligenceError(D.ERR_ANALYSIS_TIMEOUT.format(state=state, timeout=self._timeout))
            delay = _retry_delay(response.headers.get(D.HEADER_RETRY_AFTER), self._poll_interval)

    @staticmethod
    def _to_analysis(model_id: str, result: dict[str, Any]) -> DocumentAnalysis:
        tables = [
            dict(
                row_count=t.get(D.TABLE_ROW_COUNT),
                column_count=t.get(D.TABLE_COLUMN_COUNT),
                cells=[
                    dict(
                        row=c.get(D.CELL_ROW),
                        column=c.get(D.CELL_COLUMN),
                        kind=c.get(D.CELL_KIND, D.CELL_KIND_DEFAULT),
                        content=c.get(D.CELL_CONTENT, D.EMPTY_CONTENT),
                    )
                    for c in t.get(D.TABLE_CELLS, [])
                ],
            )
            for t in result.get(D.RESULT_TABLES, [])
        ]
        key_value_pairs = [
            dict(
                key=(kv.get(D.PAIR_KEY) or {}).get(D.PAIR_CONTENT, D.EMPTY_CONTENT),
                value=(kv.get(D.PAIR_VALUE) or {}).get(D.PAIR_CONTENT, D.EMPTY_CONTENT),
                confidence=kv.get(D.PAIR_CONFIDENCE),
            )
            for kv in result.get(D.RESULT_KEY_VALUE_PAIRS, [])
        ]
        return DocumentAnalysis(
            model_id=model_id,
            content=result.get(D.RESULT_CONTENT, D.EMPTY_CONTENT),
            content_format=result.get(D.RESULT_CONTENT_FORMAT, D.FORMAT_TEXT),
            page_count=len(result.get(D.RESULT_PAGES, [])),
            tables=tables,
            key_value_pairs=key_value_pairs,
            documents=result.get(D.RESULT_DOCUMENTS, []),
            raw=result,
        )

    async def check_connection(self) -> None:
        """Lists models -- confirms endpoint + key without analysing anything."""
        m = Meter(D.METER_CHECK_CONNECTION)
        try:
            response = await self._http.get(
                D.MODELS_URL.format(endpoint=self._endpoint),
                params={D.PARAM_API_VERSION: self._api_version, D.PARAM_TOP: D.CHECK_TOP},
            )
            if response.status_code >= D.HTTP_ERROR_MIN:
                raise DocumentIntelligenceError(
                    D.ERR_CHECK_HTTP.format(status=response.status_code, text=response.text[: D.CHECK_ERROR_TEXT_LIMIT])
                )
            logger.debug(D.LOG_REACHABLE)
        except Exception as exc:
            m.error(exc)
            raise
        finally:
            m.done()

    async def aclose(self) -> None:
        m = Meter(D.METER_ACLOSE)
        try:
            await self._http.aclose()
        except Exception as exc:
            m.warn(exc)
        finally:
            m.done()
