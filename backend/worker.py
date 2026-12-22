"""PostgreSQL-backed job loop, safe to run beside the API or independently."""

import logging
import os
import threading

from . import engine as e

log = logging.getLogger("driftwatch")


def tick():
    with e.pool.connection() as db:
        for row in e.allrows(
            db,
            "SELECT id AS model FROM models WHERE id IN (SELECT model FROM predictions WHERE pending IS NOT NULL AND due<=now()) ORDER BY id LIMIT 16 FOR UPDATE SKIP LOCKED",
        ):
            m = e.model(db, row["model"])
            changed = e.allrows(
                db,
                "UPDATE predictions SET label=pending,pending=NULL,label_at=now() WHERE model=%s AND due<=now() AND pending IS NOT NULL RETURNING seq,v",
                m["id"],
            )
            for v in {r["v"] for r in changed}:
                e.scan(
                    db,
                    {**m, "current_v": v},
                    [r["seq"] for r in changed if r["v"] == v],
                    historical=v != m["current_v"],
                )
    with e.pool.connection() as db:
        m = e.one(
            db,
            "SELECT m.* FROM models m JOIN requests q ON m.id=q.model WHERE q.state='Queued' ORDER BY q.id LIMIT 1 FOR UPDATE OF m SKIP LOCKED",
        )
        if not m:
            return
        q = e.one(
            db, "SELECT * FROM requests WHERE model=%s AND state='Queued'", m["id"]
        )
        if not q:
            return
        try:
            with db.transaction():
                e.train(db, m, q)
        except Exception as exc:
            log.exception("Training error")
            db.execute(
                "UPDATE requests SET state='Error',review=%s WHERE id=%s",
                (
                    e.J(
                        {
                            "error": str(exc)
                            if isinstance(exc, ValueError)
                            else "Check worker logs"
                        }
                    ),
                    q["id"],
                ),
            )
            return


def notify():
    if not os.getenv("ALERT_WEBHOOK"):
        return
    import httpx

    with e.pool.connection() as db:
        job = e.one(
            db,
            "SELECT * FROM outbound WHERE NOT sent AND tries<5 AND due<=now() ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED",
        )
        if job:
            sent = False
            try:
                sent = httpx.post(
                    os.environ["ALERT_WEBHOOK"], json=job["payload"], timeout=4
                ).is_success
            except httpx.HTTPError:
                log.warning("Webhook delivery failed")
            db.execute(
                "UPDATE outbound SET sent=%s,tries=tries+1,due=now()+interval '1 minute' WHERE id=%s",
                (sent, job["id"]),
            )


def loop(stop):
    while not stop.wait(2):
        try:
            tick()
            notify()
            if os.getenv("MLFLOW_TRACKING_URI"):
                from .registry import sync

                sync()
        except Exception:
            log.exception("Job loop failed")


if __name__ == "__main__":
    e.init()
    loop(threading.Event())
