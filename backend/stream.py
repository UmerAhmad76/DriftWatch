"""NDJSON ingestion with bounded buffers and independent transaction checkpoints."""

import re

from fastapi import APIRouter, HTTPException, Request
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from . import engine as e
from .access import authorize
from .contracts import Event

router = APIRouter(tags=["Ingestion"])
stream_path = re.compile(r"/api/models/[0-9]+/stream")
MAX_BYTES = 16_000_000
MAX_LINE = 65_536
CHUNK = 250


def checkpoint(i, header, rows):
    with e.pool.connection() as db:
        key = authorize(db, i, header, "events")
        prefix = key["prefix"]
        if "labels" not in key["scopes"] and any(
            row.get("label") is not None for row in rows
        ):
            raise HTTPException(403, "Inline outcomes require labels permission")
        if not rows:
            return 0
        model = e.model(db, i)
        added = e.ingest(db, model, rows)
        e.audit(db, f"Stream model {i}: {added} inserted of {len(rows)}", prefix)
        return added


async def records(request):
    pending = bytearray()
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > MAX_BYTES:
            raise HTTPException(413, "Stream exceeds 16 MB")
        start = 0
        while start < len(chunk):
            end = chunk.find(b"\n", start)
            stop = len(chunk) if end < 0 else end
            if len(pending) + stop - start > MAX_LINE:
                raise HTTPException(413, "Record exceeds 64 KiB")
            pending.extend(chunk[start:stop])
            if end >= 0:
                if pending.strip():
                    yield bytes(pending)
                pending.clear()
            start = stop + 1
    if pending.strip():
        yield bytes(pending)


@router.post(
    "/api/models/{i}/stream",
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/x-ndjson": {
                    "schema": {
                        "type": "string",
                        "description": "One event per line. Use stable event IDs for replay.",
                    }
                }
            },
        }
    },
)
async def stream(i: int, request: Request):
    """Use a bearer key with events scope. Every 250 events commit independently.
    On failure replay the same IDs. Completed checkpoints are retained.
    """
    header = request.headers.get("authorization", "")
    await run_in_threadpool(checkpoint, i, header, [])
    batch = []
    committed = inserted = 0
    try:
        async for line in records(request):
            batch.append(Event.model_validate_json(line).model_dump())
            if len(batch) == CHUNK:
                inserted += await run_in_threadpool(checkpoint, i, header, batch)
                committed += len(batch)
                batch = []
        if batch:
            inserted += await run_in_threadpool(checkpoint, i, header, batch)
            committed += len(batch)
        if not committed:
            raise ValueError("Empty stream")
    except (ValueError, HTTPException) as exc:
        status = exc.status_code if isinstance(exc, HTTPException) else 422
        message = (
            exc.detail
            if isinstance(exc, HTTPException)
            else "Invalid event"
            if isinstance(exc, ValidationError)
            else str(exc)
        )
        raise HTTPException(
            status, dict(message=message, committed=committed, inserted=inserted)
        ) from None
    return dict(committed=committed, inserted=inserted, duplicates=committed - inserted)
