import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import numpy as np
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb as J
from psycopg_pool import ConnectionPool

from .learning import fingerprint
from .metrics import fit, performance, predict, summarize
from .rollout import guard, shadow
from .tenancy import tenant

pool = ConnectionPool(
    os.environ["DATABASE_URL"],
    name=tenant or "driftwatch",
    min_size=1,
    max_size=10,
    open=False,
    kwargs={"row_factory": dict_row},
)


def init():
    from alembic import command
    from alembic.config import Config

    command.upgrade(Config(str(Path(__file__).parents[1] / "alembic.ini")), "head")
    pool.open(wait=True)


def one(db, sql, *args):
    return db.execute(sql, args).fetchone()


def allrows(db, sql, *args):
    return db.execute(sql, args).fetchall()


def audit(db, action, user="System"):
    db.execute("INSERT INTO audit(actor,action) VALUES (%s,%s)", (user, action))


def model(db, i):
    m = one(db, "SELECT * FROM models WHERE id=%s FOR UPDATE", i)
    if not m:
        raise ValueError("Unknown model")
    return m


def version(db, m):
    return one(
        db,
        "SELECT model,v,weights,reference_rows,baseline FROM versions WHERE model=%s AND v=%s",
        m["id"],
        m["current_v"],
    )


def register(
    db,
    name,
    kind,
    features,
    x,
    y,
    demo=False,
    size=500,
    reference_scores=None,
    algorithm="linear",
    categorical=None,
):
    x, y = np.asarray(x, float), np.asarray(y, float)
    if (
        x.shape != (len(y), len(features))
        or len(y) < 500
        or not np.isfinite(x).all()
        or not np.isfinite(y).all()
    ):
        raise ValueError("Provide 500 or more complete numeric rows")
    if kind == "classification" and set(y) != {0, 1}:
        raise ValueError("Use labels 0 and 1")
    cut = int(0.75 * len(y))
    if not set(categorical or []).issubset(features):
        raise ValueError("Unknown categorical column")
    w = fit(x[:cut], y[:cut], kind, algorithm)
    if kind == "classification" and len(set(y[cut:])) < 2:
        raise ValueError("The final quarter must contain both classes")
    if reference_scores is not None:
        scores = np.asarray(reference_scores)
        if (
            len(scores) != len(y)
            or not np.isfinite(scores).all()
            or (kind == "classification" and ((scores < 0) | (scores > 1)).any())
        ):
            raise ValueError(
                "Provide a valid external prediction for each reference row"
            )
        w["external"] = scores.tolist()
    else:
        scores = predict(w, x)
    base = performance(kind, y[cut:], scores[cut:])
    i = one(
        db,
        "INSERT INTO models(name,kind,features,demo,window_size,algorithm,categorical) VALUES(%s,%s,%s,%s,%s,%s,%s) RETURNING id",
        name,
        kind,
        features,
        demo,
        size,
        algorithm,
        categorical or [],
    )["id"]
    db.execute(
        "INSERT INTO versions(model,v,weights,reference_rows,baseline,dataset,training_data) VALUES(%s,1,%s,%s,%s,%s,%s)",
        (
            i,
            J(w),
            J(x.tolist()),
            J(base),
            fingerprint(x, y),
            J(dict(x=x.tolist(), y=y.tolist(), cut=cut)),
        ),
    )
    return model(db, i)


def ingest(db, m, events, at=None, delay=0):
    ver = version(db, m)
    i = m["id"]
    vals = []
    for r in events:
        if set(r["features"]) != set(m["features"]):
            raise ValueError("Feature names must exactly match the registered schema")
        if ("external" in ver["weights"]) != (r.get("score") is not None):
            raise ValueError(
                "Supply scores for external versions only. Managed versions score each event locally."
            )
        vals.append([r["features"][f] for f in m["features"]])
    x = np.array(vals, float)
    scores = predict(ver["weights"], np.where(np.isnan(x), ver["weights"]["mean"], x))
    at = at or datetime.now(timezone.utc)
    args = []
    for r, v, s, pair in zip(events, vals, scores, shadow(db, m, x)):
        y = r.get("label")
        if y is not None and m["kind"] == "classification" and y not in (0, 1):
            raise ValueError("Expected a binary label")
        if r.get("score") is not None:
            s = r["score"]
        if m["kind"] == "classification" and not 0 <= s <= 1:
            raise ValueError("Use probabilities from zero to one")
        args.append(
            (
                i,
                m["current_v"],
                r["id"],
                J(v),
                float(s),
                None if delay else y,
                at if y is not None and not delay else None,
                y if delay else None,
                at + timedelta(seconds=delay) if delay else None,
                at,
                *pair,
            )
        )
    with db.cursor() as cur:
        cur.executemany(
            """INSERT INTO predictions(model,v,event_id,x,score,label,label_at,pending,due,at,candidate,shadow)
        VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(model,event_id) DO NOTHING""",
            args,
        )
        added = cur.rowcount
    if added:
        scan(db, m)
    return added


def scan(db, m, changed=None, historical=False):
    i, v, n = m["id"], m["current_v"], m["window_size"]
    ver = version(db, m)
    if changed:
        for run in allrows(
            db,
            "SELECT * FROM runs WHERE model=%s AND v=%s AND first_seq<=%s AND last_seq>=%s",
            i,
            v,
            max(changed),
            min(changed),
        ):
            if not any(run["first_seq"] <= s <= run["last_seq"] for s in changed):
                continue
            rows = allrows(
                db,
                "SELECT * FROM predictions WHERE model=%s AND v=%s AND seq BETWEEN %s AND %s ORDER BY seq",
                i,
                v,
                run["first_seq"],
                run["last_seq"],
            )
            save_run(db, m, ver, rows)
    if historical:
        return
    if one(db, "SELECT 1 FROM releases WHERE model=%s", i):
        guard(db, m)
    if changed:
        latest = recent(db, m)
        if latest and max(changed) >= latest[-1]["first_seq"]:
            evaluate(db, m)
    while True:
        prev = (
            one(
                db,
                "SELECT max(last_seq) AS last FROM runs WHERE model=%s AND v=%s",
                i,
                v,
            )["last"]
            or 0
        )
        rows = allrows(
            db,
            "SELECT * FROM predictions WHERE model=%s AND v=%s AND seq>%s ORDER BY seq LIMIT %s",
            i,
            v,
            prev,
            n,
        )
        if len(rows) < n:
            break
        save_run(db, m, ver, rows)
        evaluate(db, m)


def save_run(db, m, ver, rows):
    s = summarize(m, ver, rows)
    db.execute(
        """INSERT INTO runs(model,v,first_seq,last_seq,at,status,stats) VALUES(%s,%s,%s,%s,%s,%s,%s)
    ON CONFLICT(model,v,last_seq) DO UPDATE SET stats=excluded.stats,status=excluded.status""",
        (
            m["id"],
            m["current_v"],
            rows[0]["seq"],
            rows[-1]["seq"],
            rows[-1]["at"],
            s["status"],
            J(s),
        ),
    )


def recent(db, m):
    return allrows(
        db,
        "SELECT * FROM runs WHERE model=%s AND v=%s ORDER BY last_seq DESC LIMIT 2",
        m["id"],
        m["current_v"],
    )


def eligible(runs):
    return len(runs) == 2 and all(
        r["stats"]["degraded"] and not r["stats"]["missing"] for r in runs
    )


def evaluate(db, m):
    runs = recent(db, m)
    if not runs:
        return
    r = runs[0]
    i = m["id"]
    reason = r["stats"]["reason"]
    db.execute(
        "UPDATE alerts SET state='Resolved',note=CASE WHEN note='' THEN 'Signal cleared or changed' ELSE note END WHERE model=%s AND state!='Resolved' AND reason<>%s",
        (i, reason),
    )
    if reason:
        a = one(
            db,
            """INSERT INTO alerts(model,run,severity,reason,at) VALUES(%s,%s,%s,%s,%s)
        ON CONFLICT(model,reason) WHERE state!='Resolved' DO UPDATE SET severity=excluded.severity,run=excluded.run
        RETURNING id,(xmax=0) AS fresh""",
            i,
            r["id"],
            r["status"],
            reason,
            r["at"],
        )
        if a["fresh"] and os.getenv("ALERT_WEBHOOK"):
            db.execute(
                "INSERT INTO outbound(payload) VALUES(%s)",
                (J({"text": f"{m['name']} · {reason} · {r['status']}"}),),
            )
    if one(db, "SELECT 1 FROM releases WHERE model=%s", i):
        return
    if eligible(runs):
        db.execute(
            "UPDATE requests SET state='Stale' WHERE model=%s AND run<>%s AND state IN ('Pending','Queued','Ready')",
            (i, r["id"]),
        )
        db.execute(
            "INSERT INTO requests(model,v,run) VALUES(%s,%s,%s) ON CONFLICT DO NOTHING",
            (i, r["v"], r["id"]),
        )
    else:
        db.execute(
            "UPDATE requests SET state='Stale' WHERE model=%s AND state IN ('Pending','Queued','Ready')",
            (i,),
        )


def train(db, m, q):
    runs = recent(db, m)
    if not eligible(runs) or m["current_v"] != q["v"] or q["run"] != runs[0]["id"]:
        db.execute("UPDATE requests SET state='Stale' WHERE id=%s", (q["id"],))
        evaluate(db, m)
        return
    rows = allrows(
        db,
        "SELECT * FROM predictions WHERE model=%s AND v=%s AND seq BETWEEN %s AND %s AND label IS NOT NULL ORDER BY seq",
        m["id"],
        q["v"],
        runs[1]["first_seq"],
        runs[0]["last_seq"],
    )
    x = np.asarray([r["x"] for r in rows])
    y = np.asarray([r["label"] for r in rows])
    cut = int(len(y) * 0.75)
    if m["kind"] == "classification" and (
        len(set(y[:cut])) != 2 or len(set(y[cut:])) != 2
    ):
        raise ValueError("Insufficient class diversity")
    w = fit(x[:cut], y[:cut], m["kind"], m["algorithm"])
    old = performance(m["kind"], y[cut:], np.array([r["score"] for r in rows[cut:]]))
    new = performance(m["kind"], y[cut:], predict(w, x[cut:]))
    passed = (
        new["F1"] >= old["F1"] + 0.02 if "F1" in old else new["MAE"] < old["MAE"] * 0.98
    )
    v = one(db, "SELECT max(v)+1 AS v FROM versions WHERE model=%s", m["id"])["v"]
    # Keep the original feature reference until an operator reviews a rebaseline.
    ref = version(db, m)["reference_rows"]
    db.execute(
        "INSERT INTO versions(model,v,weights,reference_rows,baseline,dataset,training_data) VALUES(%s,%s,%s,%s,%s,%s,%s)",
        (
            m["id"],
            v,
            J(w),
            J(ref),
            J(new),
            fingerprint(x, y),
            J(dict(x=x.tolist(), y=y.tolist(), cut=cut)),
        ),
    )
    review = dict(champion=old, challenger=new, train=cut, holdout=len(y) - cut)
    db.execute(
        "UPDATE requests SET state=%s,candidate=%s,review=%s WHERE id=%s",
        ("Ready" if passed else "Failed gate", v, J(review), q["id"]),
    )
    audit(db, f"Evaluated {m['name']} v{v} · {'passed' if passed else 'failed'}")
    return review


def activate(db, m, v):
    db.execute("DELETE FROM releases WHERE model=%s", (m["id"],))
    db.execute("UPDATE models SET current_v=%s WHERE id=%s", (v, m["id"]))
    db.execute(
        "UPDATE alerts SET state='Resolved',note='Version changed' WHERE model=%s AND state!='Resolved'",
        (m["id"],),
    )
    db.execute(
        "UPDATE requests SET state='Stale' WHERE model=%s AND state IN ('Pending','Queued','Ready')",
        (m["id"],),
    )


def generate(rng, n, kind, scenario="stable", intensity=1):
    x = rng.normal(size=(n, 4))
    if scenario in ["data", "combined", "gradual"]:
        x[:, 0] += intensity * (np.linspace(0, 1, n) if scenario == "gradual" else 1)
    z = x @ np.array([1.2, -1.4, 0.8, 0.5])
    if scenario in ["concept", "combined"]:
        z = z * (1 - 2 * intensity)
    y = z + rng.normal(0, 0.44, n)
    if kind == "classification":
        y = (y > 0).astype(float)
    if scenario == "missing":
        x[: max(1, int(n * min(intensity / 4, 1))), 2] = np.nan
    return x, y


def simulate(db, m, scenario, intensity=1, delay=0, at=None, rng=None):
    if not m["demo"]:
        raise ValueError("Simulation is limited to sandbox models")
    x, y = generate(
        rng or np.random.default_rng(), m["window_size"], m["kind"], scenario, intensity
    )
    events = [
        dict(
            id=str(uuid4()),
            features={
                k: None if np.isnan(v) else float(v) for k, v in zip(m["features"], row)
            },
            label=float(t),
        )
        for row, t in zip(x, y)
    ]
    return ingest(db, m, events, at, delay)


def seed(db):
    if one(db, "SELECT id FROM models LIMIT 1"):
        return
    rng = np.random.default_rng(174)
    now = datetime.now(timezone.utc)
    for j, name in enumerate(
        [
            "Customer churn",
            "Demand forecast",
            "Fraud detection",
            "Lead scoring",
            "Delivery time",
            "Subscription renewal",
            "Credit risk",
            "Sales forecast",
        ]
    ):
        kind = "regression" if j in (1, 4, 7) else "classification"
        x, y = generate(rng, 2500, kind)
        m = register(
            db, name, kind, ["activity", "tenure", "spend", "frequency"], x, y, True
        )
        for k in range(28):
            change = j == 0 and k >= 26
            drift = 0.06 + 0.23 * (0.5 + 0.5 * np.sin(k * 1.4)) + 0.12 * rng.random()
            if k >= 26:
                drift = 0.42 if j == 1 else 0.035
            simulate(
                db,
                m,
                "combined" if change else "data",
                0.8 if change else drift,
                at=now
                - timedelta(
                    hours=6 * (27 - k),
                    minutes=j + 1 if k >= 26 else 1 + (j * 13 + k * 17) % 96,
                ),
                rng=rng,
            )
