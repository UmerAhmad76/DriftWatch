"""Champion stays active until explicit promotion. Callers hold a model row lock."""

import hashlib

import numpy as np

from .metrics import predict


def rollout(db, i):
    return db.execute(
        """SELECT r.*,v.weights FROM releases r JOIN versions v
        ON r.model=v.model AND r.candidate=v.v WHERE r.model=%s""",
        (i,),
    ).fetchone()


def route(trial, key):
    if not trial or not key:
        return False
    bucket = int.from_bytes(hashlib.sha256(key.encode()).digest()[:4], "big") % 100
    return bucket < trial["traffic"]


def shadow(db, m, x):
    trial = rollout(db, m["id"])
    if not trial:
        return [(None, None)] * len(x)
    w = trial["weights"]
    values = predict(w, np.where(np.isnan(x), w["mean"], x))
    return [(trial["candidate"], float(s)) for s in values]


def guard(db, m):
    # Evaluate paired errors on the most recent labeled production observations.
    row = db.execute(
        """SELECT count(*) AS n,avg(abs(score-label)) AS live,avg(abs(shadow-label)) AS trial
    FROM (SELECT p.score,p.label,p.shadow FROM predictions p JOIN releases r
    ON r.model=p.model AND p.candidate=r.candidate WHERE p.model=%s AND p.v=%s
    AND p.label IS NOT NULL AND p.at>=r.started ORDER BY seq DESC LIMIT %s) AS recent""",
        (m["id"], m["current_v"], m["window_size"]),
    ).fetchone()
    if row["n"] < 80 or row["trial"] <= row["live"] + max(
        0.000001, m["loss"] * (1 if m["kind"] == "classification" else row["live"])
    ):
        return
    db.execute("DELETE FROM releases WHERE model=%s", (m["id"],))
    db.execute(
        "UPDATE requests SET state='Rolled back' WHERE model=%s AND state='Ready'",
        (m["id"],),
    )
    db.execute(
        "INSERT INTO audit(actor,action) VALUES('System',%s)",
        (f"Stopped trial for {m['name']} after {row['n']} labels",),
    )
