"""Use a newly created isolated PostgreSQL schema for each suite."""

import os
import secrets
from uuid import uuid4

import psycopg
import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from psycopg import sql

load_dotenv()
URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not URL, reason="Set TEST_DATABASE_URL to run integration tests"
)
credentials = {"email": "test@local.test", "password": secrets.token_hex(14)}


@pytest.fixture(scope="module")
def client():
    schema = "test_" + uuid4().hex
    with psycopg.connect(URL, autocommit=True) as db:
        db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            os.environ["DW_TENANT"] = ""
            from cryptography.fernet import Fernet

            os.environ["DW_SECRET"] = Fernet.generate_key().decode()
            os.environ.update(
                DATABASE_URL=URL,
                PGOPTIONS="-c search_path=" + schema,
                INLINE_WORKER="0",
                ALERT_WEBHOOK="",
                MLFLOW_TRACKING_URI="",
            )
            import sys

            if sys.platform == "win32":
                import asyncio

                asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
            from backend import engine as e
            from backend.main import app

            with TestClient(app) as c:
                assert c.get("/api/state").status_code == 401
                assert c.post(
                    "/api/setup", json={**credentials, "name": "Test Admin"}
                ).is_success
                assert c.post("/api/login", json=credentials).is_success
                with e.pool.connection() as conn:
                    assert e.one(conn, "SELECT current_schema() AS s")["s"] == schema
                    for j, k in enumerate(
                        ["classification", "regression", "classification"]
                    ):
                        x, y = e.generate(e.np.random.default_rng(j), 1700, k)
                        e.register(
                            conn,
                            "Sandbox " + str(j),
                            k,
                            ["a", "b", "c", "d"],
                            x,
                            y,
                            True,
                            300,
                        )
                yield c
        finally:
            db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def state(c):
    r = c.get("/api/state")
    assert r.status_code == 200, r.text[:200]
    return r.json()


def test_session(client):
    assert not client.get("/api/bootstrap").json()["empty"]
    assert (
        client.post(
            "/api/setup", json={**credentials, "name": "Second Admin"}
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/logout", json={}, headers={"Origin": "https://example.invalid"}
        ).status_code
        == 403
    )
    assert len(state(client)["models"]) == 3


def test_training_release_rollback(client):
    from backend import engine as e
    from backend.worker import tick

    c = client
    assert c.post(
        "/api/models/1/simulate", json={"scenario": "combined", "delay": 100}
    ).is_success
    s = state(c)
    assert s["models"][0]["stats"]["coverage"] == 0 and not s["requests"]
    with e.pool.connection() as db:
        db.execute("UPDATE predictions SET due=now()")
    tick()
    q = state(c)["requests"][0]
    assert q["state"] == "Pending"
    path = "/api/requests/" + str(q["id"]) + "/"
    assert c.post(path + "deploy", json={}).status_code == 422
    assert c.post(path + "approve", json={}).is_success
    assert c.post(path + "approve", json={}).status_code == 422
    tick()
    s = state(c)
    assert s["requests"][0]["state"] == "Ready"
    assert s["models"][0]["current_v"] == 1
    assert c.post("/api/trials/1", json={"traffic": 0}).is_success
    assert c.post("/api/trials/1", json={"traffic": 25}).is_success
    from backend.rollout import route

    key = next(str(j) for j in range(100) if route({"traffic": 25}, str(j)))
    features = {"features": dict(a=1, b=1, c=1, d=1)}
    assert (
        c.post("/api/models/1/predict", json={**features, "routing_key": key}).json()[
            "version"
        ]
        == 2
    )
    assert c.post("/api/models/1/predict", json=features).json()["version"] == 1
    assert c.post(
        "/api/models/1/simulate",
        json={"scenario": "combined", "windows": 1, "delay": 0},
    ).is_success
    assert state(c)["trials"][0]["traffic"] == 25
    assert c.post(path + "deploy", json={}).is_success
    assert state(c)["models"][0]["current_v"] == 2
    assert c.post(
        "/api/models/1/simulate",
        json={"scenario": "combined", "delay": 0, "windows": 1},
    ).is_success
    assert state(c)["models"][0]["stats"]["metrics"]["F1"] > 0.75
    assert c.post("/api/models/1/rollback/1", json={}).is_success
    assert state(c)["models"][0]["current_v"] == 1


def test_missing_blocks(client):
    assert client.post(
        "/api/models/2/simulate", json={"scenario": "missing", "delay": 0}
    ).is_success
    s = state(client)
    assert s["models"][1]["stats"]["missing"] > 0
    assert not any(q["model"] == 2 for q in s["requests"])


def test_ingest_labels_keys(client):
    c = client
    key = c.post("/api/models/3/key", json={}).json()["key"]
    h = {"Authorization": "Bearer " + key}
    path = "/api/models/3/"
    rows = [
        {"id": str(i), "features": dict(a=i / 100, b=1, c=0, d=2)} for i in range(300)
    ]
    assert (
        c.post("/api/models/2/events", headers=h, json={"events": rows}).status_code
        == 403
    )
    assert (
        c.post(path + "events", headers=h, json={"events": rows}).json()["inserted"]
        == 300
    )
    assert (
        c.post(path + "events", headers=h, json={"events": rows}).json()["duplicates"]
        == 300
    )
    assert (
        c.post(
            path + "labels",
            headers=h,
            json={"labels": {str(i): i % 2 for i in range(300)}},
        ).json()["matched"]
        == 300
    )
    assert state(c)["models"][2]["stats"]["coverage"] == 1
    assert (
        c.post(path + "labels", headers=h, json={"labels": {"17": 1}}).json()["matched"]
        == 0
    )
    assert c.post("/api/keys/" + key[:13] + "/revoke", json={}).is_success
    assert c.post(path + "events", headers=h, json={"events": rows}).status_code == 403


def test_register(client):
    c = client
    data = dict(
        name="linear",
        kind="regression",
        features=["time"],
        x=[[j] for j in range(500)],
        y=list(range(500)),
    )
    r = c.post("/api/models", json=data)
    assert r.is_success
    assert c.post("/api/models", json=data).status_code == 409
    path = "/api/models/" + str(r.json()["id"])
    assert c.post(path + "/predict", json={"features": {"time": 52}}).json()[
        "score"
    ] == pytest.approx(52, abs=0.5)
    assert c.post(path + "/simulate", json={"scenario": "stable"}).status_code == 422
    assert (
        c.post(
            path + "/policy", json={"warn": 0.5, "critical": 0.2, "loss": 0.1}
        ).status_code
        == 422
    )


def test_permissions(client):
    c = client
    viewer = {**credentials, "email": "viewer@local.test"}
    assert c.post(
        "/api/users", json={**viewer, "name": "Read only", "role": "viewer"}
    ).is_success
    assert c.post("/api/logout", json={}).is_success
    assert c.get("/api/state").status_code == 401
    assert c.post("/api/login", json=viewer).is_success
    assert state(c)["audit"] == []
    assert c.post("/api/models/1/key", json={}).status_code == 403
    assert (
        c.post("/api/models/1/simulate", json={"scenario": "stable"}).status_code == 403
    )
    assert c.post("/api/login", json=credentials).is_success


def test_external(client):
    x = [[i % 2] for i in range(500)]
    y = [row[0] for row in x]
    r = client.post(
        "/api/models",
        json={
            "name": "External service",
            "kind": "classification",
            "x": x,
            "features": ["signal"],
            "y": y,
            "reference_scores": y,
        },
    )
    assert r.is_success
    path = "/api/models/" + str(r.json()["id"])
    assert (
        client.post(path + "/predict", json={"features": {"signal": 0}}).status_code
        == 422
    )
    batch = [
        {"id": str(i), "features": {"signal": t}, "score": t, "label": t}
        for i, t in enumerate(y)
    ]
    assert client.post(path + "/events", json={"events": batch}).is_success
    result = state(client)["models"][-1]
    assert (
        result["external"]
        and result["stats"]["pred"] == 0
        and result["stats"]["metrics"]["F1"] == 1
    )


def test_validation_redacts_inputs(client):
    bad = "sensitive"
    resp = client.post("/api/login", json={"email": "a@b", "password": bad})
    assert resp.status_code == 422 and bad not in resp.text


def test_regression_stale_and_reject(client):
    c = client
    path = "/api/models/2/simulate"
    for _ in range(2):
        assert c.post(path, json={"scenario": "combined", "delay": 0}).is_success
    qs = [q for q in state(c)["requests"] if q["model"] == 2]
    assert qs[0]["state"] == "Pending" and qs[1]["state"] == "Stale"
    assert c.post(f"/api/requests/{qs[1]['id']}/approve", json={}).status_code == 422
    assert c.post(f"/api/requests/{qs[0]['id']}/reject", json={}).is_success
    assert state(c)["requests"][0]["state"] == "Rejected"


def test_alert_lifecycle_and_hook(client, monkeypatch):
    import httpx

    from backend import engine as e
    from backend.worker import notify

    monkeypatch.setenv("ALERT_WEBHOOK", "https://example.invalid")
    sent = []

    def fake(url, json, timeout):
        sent.append(json)
        return httpx.Response(204)

    monkeypatch.setattr(httpx, "post", fake)
    assert client.post(
        "/api/models/3/simulate", json={"scenario": "missing", "delay": 0}
    ).is_success
    notify()
    notify()
    assert len(sent) == 1 and "Missing features" in sent[0]["text"]
    a = next(
        a for a in state(client)["alerts"] if a["model"] == 3 and a["state"] == "Open"
    )
    path = "/api/alerts/" + str(a["id"])
    for value in ["Acknowledged", "Resolved"]:
        assert client.post(path, json={"state": value, "note": "Verified"}).is_success
    assert client.post(path, json={"state": "Acknowledged"}).status_code == 422
    with e.pool.connection() as db:
        assert (
            e.one(
                db,
                "SELECT * FROM dw_monitoring WHERE model_id=3 ORDER BY time DESC LIMIT 1",
            )["missing_values"]
            > 0
        )


def test_security(client, monkeypatch):
    import pyotp

    from backend import engine as e
    from backend import security as sec

    c = client
    with e.pool.connection() as db:
        db.execute("DELETE FROM limits")
    before = c.cookies["dw_refresh"]
    access = c.cookies["dw"]
    assert c.post("/api/refresh", json={}).is_success
    assert c.cookies["dw_refresh"] != before
    assert c.get("/api/state", headers={"cookie": "dw=" + access}).status_code == 401
    assert (
        c.post(
            "/api/refresh", headers={"cookie": "dw_refresh=" + before}, json={}
        ).status_code
        == 401
    )
    sessions = c.get("/api/sessions").json()
    other = (
        next(row for row in sessions if not row["current"])
        if len(sessions) > 1
        else None
    )
    if other:
        assert c.post(f"/api/sessions/{other['id']}/revoke", json={}).is_success
    assert c.post("/api/sessions/99999/revoke", json={}).status_code == 404
    for name in ["SMTP_USER", "SMTP_HOST"]:
        monkeypatch.delenv(name, raising=False)
    assert c.post("/api/verification", json={}).status_code == 503
    sent = []

    class Mailbox:
        def __init__(self, *a, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def send_message(self, msg):
            sent.append(msg.get_content().strip().splitlines()[-1])

    monkeypatch.setenv("SMTP_HOST", "smtp.example.test")
    monkeypatch.setenv("SMTP_FROM", "test@example.test")
    monkeypatch.setattr(sec.smtplib, "SMTP_SSL", Mailbox)
    assert c.post("/api/verification", json={}).is_success
    assert c.post("/api/verify", json={"token": sent[-1]}).is_success
    assert c.post("/api/verify", json={"token": sent[-1]}).status_code == 422
    assert state(c)["user"]["verified"]
    assert c.post("/api/recovery", json={"email": credentials["email"]}).is_success
    reset = {"token": sent[-1], "password": credentials["password"]}
    assert c.post("/api/reset", json=reset).is_success
    assert c.post("/api/reset", json=reset).status_code == 422
    assert c.get("/api/state").status_code == 401
    assert c.post("/api/login", json=credentials).is_success
    assert c.post("/api/mfa/start", json={"password": "incorrect"}).status_code == 401
    secret = c.post(
        "/api/mfa/start", json={"password": credentials["password"]}
    ).json()["secret"]
    otp = pyotp.TOTP(secret)
    assert c.post("/api/mfa/confirm", json={"code": otp.now()}).is_success
    assert state(c)["user"]["mfa"]
    assert c.post("/api/login", json=credentials).status_code == 401
    with e.pool.connection() as db:
        db.execute(
            "UPDATE users SET otp_step=NULL WHERE email=%s", (credentials["email"],)
        )
    code = otp.now()
    assert c.post("/api/login", json={**credentials, "code": code}).is_success
    assert c.post("/api/login", json={**credentials, "code": code}).status_code == 401
    assert c.post("/api/users/1/toggle", json={}).status_code == 422
    assert c.post("/api/users/2/toggle", json={}).is_success
    assert c.get("/metrics").is_success
    for _ in range(12):
        resp = c.post("/api/login", json={**credentials, "email": "nobody@local.test"})
    assert resp.status_code == 429


def test_concurrent_duplicates(client):
    from concurrent.futures import ThreadPoolExecutor

    data = {"events": [{"features": dict(a=0, b=1, c=2, d=3), "id": "same"}]}

    def ingest(_):
        return client.post("/api/models/1/events", json=data).json()["inserted"]

    with ThreadPoolExecutor(6) as pool:
        assert sum(pool.map(ingest, range(12))) == 1


def test_trial_rollback(client):
    from backend.worker import tick

    c = client
    path = "/api/models/1/simulate"
    assert c.post(path, json={"scenario": "combined", "delay": 0}).is_success
    q = next(
        q for q in state(c)["requests"] if q["state"] == "Pending" and q["model"] == 1
    )
    assert c.post(f"/api/requests/{q['id']}/approve", json={}).is_success
    tick()
    assert c.post("/api/trials/1", json={"traffic": 10}).is_success
    assert c.post(
        path, json={"scenario": "stable", "windows": 1, "delay": 0}
    ).is_success
    assert not state(c)["trials"]
    assert any(q["state"] == "Rolled back" for q in state(c)["requests"])


def test_registry(client, monkeypatch, tmp_path):
    mlflow = pytest.importorskip("mlflow")
    import numpy as np
    import pandas as pd

    from backend import engine as e
    from backend import registry

    old = mlflow.get_tracking_uri()
    monkeypatch.chdir(tmp_path)
    mlflow.set_tracking_uri("sqlite:///" + (tmp_path / "tracking.db").as_posix())
    monkeypatch.setenv("DW_REGISTRY_PREFIX", "test")
    try:
        with e.pool.connection() as db:
            db.execute(
                "UPDATE versions SET retry_at=now()+interval '1 day' WHERE model<>1 OR v<>1"
            )
            w = e.one(db, "SELECT weights FROM versions WHERE model=1 AND v=1")[
                "weights"
            ]
        registry.sync()
        loaded = mlflow.pyfunc.load_model("models:/test-1@champion")
        x = np.ones((2, 4))
        np.testing.assert_allclose(
            loaded.predict(pd.DataFrame(x, columns=list("abcd"))), e.predict(w, x)
        )
        with e.pool.connection() as db:
            db.execute("UPDATE versions SET retry_at=now() WHERE model=1 AND v=2")

        def fail(*a):
            raise RuntimeError("offline")

        monkeypatch.setattr(registry, "publish", fail)
        registry.sync()
        with e.pool.connection() as db:
            assert e.one(
                db,
                "SELECT retry_at>now() AS delayed FROM versions WHERE model=1 AND v=2",
            )["delayed"]
    finally:
        mlflow.set_tracking_uri(old)


def test_training_job_failure(client, monkeypatch):
    from backend import engine as e
    from backend.worker import tick

    def fail(*args):
        raise ValueError("Training rejected")

    with e.pool.connection() as db:
        db.execute(
            "UPDATE requests SET state='Rejected' WHERE model=2 AND state IN ('Pending','Ready','Queued')"
        )
        db.execute("INSERT INTO requests(model,v,state) VALUES(2,1,'Queued')")
    monkeypatch.setattr(e, "train", fail)
    tick()
    row = state(client)["requests"][0]
    assert row["state"] == "Error"
    assert row["review"]["error"] == "Training rejected"


def test_webhook_retry(client, monkeypatch):
    import httpx

    from backend import engine as e
    from backend.worker import notify

    monkeypatch.setenv("ALERT_WEBHOOK", "https://example.invalid")
    with e.pool.connection() as db:
        job = e.one(db, "INSERT INTO outbound(payload) VALUES('{}') RETURNING id")["id"]

    def fail(*args, **kwargs):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(httpx, "post", fail)
    notify()
    with e.pool.connection() as db:
        row = e.one(
            db, "SELECT sent,tries,due>now() AS delayed FROM outbound WHERE id=%s", job
        )
        assert not row["sent"] and row["tries"] == 1 and row["delayed"]
        db.execute("UPDATE outbound SET due=now() WHERE id=%s", (job,))
    monkeypatch.setattr(httpx, "post", lambda *a, **kw: httpx.Response(204))
    notify()
    with e.pool.connection() as db:
        assert e.one(db, "SELECT sent FROM outbound WHERE id=%s", job)["sent"]


def test_limits_and_validation(client):
    assert client.post("/api/logout", content="x").status_code == 415
    assert (
        client.post(
            "/api/logout", headers={"content-length": "16000001"}, json={}
        ).status_code
        == 413
    )
    assert client.post(
        "/api/models/1/policy", json={"warn": 0.2, "critical": 0.3, "loss": 0.12}
    ).is_success
    assert (
        client.post(
            "/api/models/1/predict", json={"features": {"unknown": 0}}
        ).status_code
        == 422
    )
    assert (
        client.post("/api/models/1/labels", json={"labels": {"x": 2}}).status_code
        == 422
    )
    assert client.post("/api/models/999/key", json={}).status_code == 422
    assert client.post("/api/trials/1", json={"traffic": 1}).status_code == 422
    assert client.get("/openapi.json").json()["paths"]["/api/state"]


def test_role_management(client):
    from backend import engine as e

    c = client
    with e.pool.connection() as db:
        db.execute("DELETE FROM limits")
    import httpx

    owner = httpx.Cookies(c.cookies)
    account = {"email": "operator@local.test", "password": secrets.token_hex(16)}
    assert c.post(
        "/api/users", json={**account, "name": "Operations", "role": "operator"}
    ).is_success
    member = next(u for u in state(c)["users"] if u["email"] == account["email"])
    url = f"/api/users/{member['id']}/role"
    assert c.post("/api/users/1/role", json={"role": "viewer"}).status_code == 409
    assert c.post("/api/users/9999/role", json={"role": "viewer"}).status_code == 404
    assert c.post("/api/users/9999/toggle", json={}).status_code == 404
    assert c.post(url, json={"role": "root"}).status_code == 422
    try:
        for role, next_role in [
            ("operator", "reviewer"),
            ("reviewer", "auditor"),
            ("auditor", "viewer"),
        ]:
            c.cookies.clear()
            assert c.post("/api/login", json=account).is_success
            data = state(c)
            assert data["user"]["role"] == role
            assert not data["users"] and not data["keys"]
            assert bool(data["audit"]) == (role == "auditor")
            assert c.post(url, json={"role": "admin"}).status_code == 403
            assert c.post("/api/models/1/key", json={}).status_code == 403
            assert (
                c.post(
                    "/api/models/1/simulate", json={"scenario": "stable"}
                ).status_code
                == 403
            )
            assert c.post("/api/requests/999/deploy", json={}).status_code == 403
            assert c.post("/api/requests/999/approve", json={}).status_code == (
                422 if role == "reviewer" else 403
            )
            r = c.post(
                "/api/models/1/predict", json={"features": dict(a=0, b=1, c=2, d=3)}
            )
            assert r.status_code == (200 if role == "operator" else 403)
            previous = c.cookies["dw"]
            c.cookies.clear()
            c.cookies.update(owner)
            assert c.post(url, json={"role": next_role}).is_success
            assert (
                c.get("/api/state", headers={"cookie": "dw=" + previous}).status_code
                == 401
            )
    finally:
        c.cookies.clear()
        c.cookies.update(owner)


def test_scoped_credential(client):
    from backend import engine as e

    c = client
    base = "/api/models/1/"
    for data in [{"days": 0}, {"days": 366}, {"scopes": []}, {"scopes": ["write"]}]:
        assert c.post(base + "key", json=data).status_code == 422
    issued = c.post(base + "key", json={"scopes": ["predict"], "days": 1}).json()
    key = issued["key"]
    header = {"authorization": "Bearer " + key}
    body = {"features": dict(a=0, b=1, c=2, d=3)}
    assert c.post(base + "predict", headers=header, json=body).is_success
    assert (
        c.post(
            base + "labels", headers=header, json={"labels": {"unknown": 0}}
        ).status_code
        == 403
    )
    assert (
        c.post(
            base + "events",
            headers=header,
            json={"events": [{"id": "forbidden", **body}]},
        ).status_code
        == 403
    )
    assert (
        c.post(
            base + "predict", headers={"authorization": "Basic bad"}, json=body
        ).status_code
        == 403
    )
    keys = state(c)["keys"]
    info = next(k for k in keys if k["prefix"] == key[:13])
    assert info["last_used"] and info["expires"] and info["scopes"] == ["predict"]
    assert key not in str(state(c))
    with e.pool.connection() as db:
        db.execute("UPDATE api_keys SET expires=now() WHERE prefix=%s", (key[:13],))
    assert c.post(base + "predict", headers=header, json=body).status_code == 403
    revoke = "/api/keys/" + key[:13] + "/revoke"
    assert c.post(revoke, json={}).is_success
    assert c.post(revoke, json={}).status_code == 404


def test_stream_recovery(client, monkeypatch):
    import json

    from backend import stream, telemetry

    c = client
    base = "/api/models/1/"
    header = {"content-type": "application/x-ndjson"}

    def upload(body):
        return c.post(base + "stream", headers=header, content=body)

    assert upload(b"{}").status_code == 403
    key = c.post(base + "key", json={"scopes": ["events"]}).json()["key"]
    header["authorization"] = "Bearer " + key
    mixed = dict(id="inline", features=dict(a=1, b=1, c=1, d=1), label=0)
    assert upload(json.dumps(mixed).encode()).status_code == 403
    assert (
        c.post(
            base + "events",
            headers={"authorization": "Bearer " + key},
            json={"events": [mixed]},
        ).status_code
        == 403
    )
    assert upload(b"\n").status_code == 422
    assert upload(b"x" * 65537).status_code == 413
    rows = [
        json.dumps(
            dict(id=f"stream-{j}", features=dict(a=j / 100, b=1, c=2, d=3))
        ).encode()
        for j in range(251)
    ]
    raw = b"\r\n".join(rows)
    broken = upload(b"\n".join(rows[:250]) + b"\nprivate-invalid-data")
    assert broken.status_code == 422 and "private-invalid-data" not in broken.text
    assert broken.json()["detail"]["committed"] == 250
    result = upload(iter([raw[:27], raw[27:]])).json()
    assert result == dict(committed=251, inserted=1, duplicates=250)
    logs = []
    monkeypatch.setenv("DW_JSON_LOGS", "1")
    monkeypatch.setattr(telemetry.log, "info", logs.append)
    response = upload(raw)
    assert response.json()["duplicates"] == 251
    assert json.loads(logs[-1])["request_id"] == response.headers["X-Request-ID"]
    assert key not in str(logs) and "stream-0" not in str(logs)
    monkeypatch.setattr(stream, "MAX_BYTES", 10)
    assert upload(raw).status_code == 413


def test_tenant_guard(client):
    from alembic import command
    from alembic.config import Config

    from backend import engine as e

    with e.pool.connection() as db:
        db.execute("UPDATE workspace_identity SET tenant='other'")
    try:
        with pytest.raises(RuntimeError, match="another DriftWatch tenant"):
            command.upgrade(Config("alembic.ini"), "head")
    finally:
        with e.pool.connection() as db:
            db.execute("UPDATE workspace_identity SET tenant=''")
    command.upgrade(Config("alembic.ini"), "head")


def test_queue_metrics(client):
    from backend import engine as e

    with e.pool.connection() as db:
        job = e.one(
            db, "INSERT INTO outbound(payload,tries) VALUES('{}',5) RETURNING id"
        )["id"]
    result = client.get("/metrics")
    assert "dw_webhook_failures 1.0" in result.text
    assert "dw_labels_overdue_seconds" in result.text
    assert "dw_requests_total" in result.text
    with e.pool.connection() as db:
        db.execute("DELETE FROM outbound WHERE id=%s", (job,))
