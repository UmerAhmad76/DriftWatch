"""Emit request summaries without raw paths, credentials, queries or payloads."""

import json
import logging
import os
from datetime import datetime, timezone
from time import perf_counter
from uuid import uuid4

from prometheus_client import Counter, Gauge

from .engine import one
from .tenancy import tenant

log = logging.getLogger("driftwatch.access")
requests = Counter("dw_requests", "Completed HTTP requests", ["route", "status"])


def enable():
    if not log.handlers:
        log.addHandler(logging.StreamHandler())
        log.setLevel(logging.INFO)
        log.propagate = False


async def observe(req, call_next):
    start = perf_counter()
    rid = uuid4().hex
    status = 500
    try:
        response = await call_next(req)
        status = response.status_code
        response.headers["X-Request-ID"] = rid
        return response
    finally:
        route = getattr(req.scope.get("route"), "path", "unmatched")
        requests.labels(route, str(status)).inc()
        if os.getenv("DW_JSON_LOGS") == "1":
            enable()
            log.info(
                json.dumps(
                    dict(
                        timestamp=datetime.now(timezone.utc).isoformat(),
                        request_id=rid,
                        tenant=tenant,
                        method=req.method,
                        path=route,
                        status=status,
                        latency_ms=round((perf_counter() - start) * 1000, 2),
                    )
                )
            )


queue_age = Gauge(
    "dw_training_wait_seconds",
    "Seconds since the oldest pending training request was created",
)
labels_overdue = Gauge(
    "dw_labels_overdue_seconds", "Seconds since the oldest delayed label became due"
)
undelivered = Gauge(
    "dw_webhook_failures", "Webhook notifications that exhausted retries"
)


def update_queue_metrics(db):
    row = one(
        db,
        """SELECT
       (SELECT extract(epoch FROM now()-min(at)) FROM requests WHERE state='Queued') AS training,
       (SELECT extract(epoch FROM now()-min(due)) FROM predictions WHERE pending IS NOT NULL AND due<now()) AS labels,
       (SELECT count(*) FROM outbound WHERE NOT sent AND tries>=5) AS failed""",
    )
    queue_age.set(row["training"] or 0)
    labels_overdue.set(row["labels"] or 0)
    undelivered.set(row["failed"])
