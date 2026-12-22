import os
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, Histogram, generate_latest
from psycopg.errors import UniqueViolation
from pydantic import Field

from . import engine as e
from .access import access
from .access import router as access_router
from .accounts import engine as async_engine
from .contracts import Event, Input, Name, Number
from .dashboard import router
from .engine import allrows, audit, one
from .permissions import Role, require
from .rollout import rollout, route
from .security import DB, USER, authenticate, hasher
from .stream import router as stream_router
from .stream import stream_path
from .telemetry import observe, update_queue_metrics
from .worker import loop

latency = Histogram("dw_http_seconds", "API response time", ["method"])


@asynccontextmanager
async def lifespan(app):
    e.init()
    stop = threading.Event()
    thread = threading.Thread(target=loop, args=(stop,), daemon=True)
    if os.getenv("INLINE_WORKER", "1") == "1":
        thread.start()
    yield
    stop.set()
    if thread.is_alive():
        thread.join(8)
    await async_engine.dispose()
    e.pool.close()


app = FastAPI(title="DriftWatch", version="1.0", lifespan=lifespan)
app.include_router(router)
app.include_router(access_router)
app.include_router(stream_router)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)


@app.middleware("http")
async def secure(req: Request, call_next):
    if req.method not in ("GET", "HEAD"):
        streaming = stream_path.fullmatch(req.url.path)
        expected = "application/x-ndjson" if streaming else "application/json"
        if req.headers.get("content-type", "").split(";")[0].lower() != expected:
            return JSONResponse({"detail": "Send " + expected}, 415)
        if req.headers.get("origin") not in (None, str(req.base_url).rstrip("/")):
            return JSONResponse({"detail": "Cross-origin request blocked"}, 403)
        n = req.headers.get("content-length", "")
        if (not streaming or n) and (
            not n.isdigit() or len(n) > 10 or int(n) > 16000000
        ):
            return JSONResponse({"detail": "Body length required, maximum 16 MB"}, 413)
    with latency.labels(req.method).time():
        resp = await call_next(req)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    if req.url.path.startswith("/api"):
        resp.headers["Cache-Control"] = "no-store"
    return resp


app.middleware("http")(observe)


@app.exception_handler(RequestValidationError)
async def validation_error(req, exc):
    # Do not echo passwords, keys or full batches in validation responses.
    item = exc.errors()[0]
    return JSONResponse(
        {"detail": ".".join(map(str, item["loc"][1:])) + " " + item["msg"]}, 422
    )


@app.exception_handler(ValueError)
async def value_error(req, exc):
    return JSONResponse({"detail": str(exc)}, 422)


@app.exception_handler(UniqueViolation)
async def conflict(req, exc):
    return JSONResponse({"detail": "This record already exists"}, 409)


class Login(Input):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+$", max_length=180)
    password: str = Field(min_length=12, max_length=160)


class Account(Login):
    name: str = Field(min_length=2, max_length=60)
    role: Role = "admin"


def add_user(db, p):
    db.execute(
        "INSERT INTO users(email,name,hash,role) VALUES(%s,%s,%s,%s)",
        (p.email.lower(), p.name, hasher.hash(p.password), p.role),
    )


@app.get("/api/bootstrap")
def bootstrap(db=DB):
    return {"empty": not one(db, "SELECT id FROM users LIMIT 1")}


@app.post("/api/setup")
def setup(p: Account, db=DB):
    db.execute("SELECT pg_advisory_xact_lock(991187)")
    if not bootstrap(db)["empty"] or p.role != "admin":
        raise HTTPException(409, "Already configured")
    add_user(db, p)
    audit(db, "Created administrator", p.email)
    return True


class SignIn(Login):
    code: str | None = Field(None, pattern=r"^[0-9]{6}$")


@app.post("/api/login")
def login(p: SignIn, req: Request, resp: Response, db=DB):
    return authenticate(p, req, resp, db)


@app.post("/api/users")
def invite(p: Account, u=USER, db=DB):
    require(u, "team")
    add_user(db, p)
    audit(db, "Added " + p.email, u["email"])
    return True


@app.post("/api/users/{i}/toggle")
def toggle(i: int, u=USER, db=DB):
    require(u, "team")
    if i == u["id"]:
        raise ValueError("Cannot disable your own account")
    if not db.execute("UPDATE users SET active=NOT active WHERE id=%s", (i,)).rowcount:
        raise HTTPException(404, "Account not found")
    db.execute("DELETE FROM sessions WHERE uid=%s", (i,))
    audit(db, f"Toggled account {i}", u["email"])
    return True


class Registration(Input):
    algorithm: Literal["linear", "forest", "lightgbm", "xgboost"] = "linear"
    categorical: list[Name] = Field(default_factory=list, max_length=50)
    name: str = Field(min_length=2, max_length=64)
    kind: Literal["classification", "regression"]
    features: list[Name] = Field(min_length=1, max_length=50)
    x: list[list[Number]] = Field(min_length=500, max_length=20000)
    y: list[Number] = Field(min_length=500, max_length=20000)
    reference_scores: list[Number] | None = None
    size: int = Field(default=500, ge=100, le=5000)


@app.post("/api/models")
def register(p: Registration, u=USER, db=DB):
    require(u, "register")
    if len(set(p.features)) != len(p.features):
        raise ValueError("Duplicate columns")
    m = e.register(db, **p.model_dump())
    audit(db, "Registered " + m["name"], u["email"])
    return m


class Policy(Input):
    warn: float = Field(gt=0, lt=10)
    critical: float = Field(gt=0, le=10)
    loss: float = Field(gt=0, le=1)


@app.post("/api/models/{i}/policy")
def policy(i: int, p: Policy, u=USER, db=DB):
    require(u, "policy")
    if p.warn >= p.critical:
        raise ValueError("Warning must be below critical")
    if not db.execute(
        "UPDATE models SET warn=%s,critical=%s,loss=%s WHERE id=%s",
        (p.warn, p.critical, p.loss, i),
    ).rowcount:
        raise HTTPException(404, "Model not found")
    audit(db, f"Updated policy for model {i}", u["email"])
    return True


class Simulation(Input):
    scenario: Literal["stable", "combined", "data", "concept", "gradual", "missing"]
    intensity: float = Field(default=1, ge=0, le=2)
    delay: int = Field(default=10, ge=0, le=300)
    windows: int = Field(default=2, ge=1, le=5)


@app.post("/api/models/{i}/simulate")
def simulate(i: int, p: Simulation, u=USER, db=DB):
    require(u, "simulate")
    m = e.model(db, i)
    for _ in range(p.windows):
        e.simulate(db, m, p.scenario, p.intensity, p.delay)
    audit(db, f"{m['name']} · simulated {p.scenario}", u["email"])
    return True


class Batch(Input):
    events: list[Event] = Field(min_length=1, max_length=5000)


@app.post("/api/models/{i}/events")
def events(i: int, p: Batch, req: Request, m=Depends(access), db=DB):
    if "labels" not in getattr(req.state, "producer_scopes", ["labels"]) and any(
        row.label is not None for row in p.events
    ):
        raise HTTPException(403, "Inline outcomes require labels permission")
    added = e.ingest(db, m, p.model_dump()["events"])
    audit(db, f"Model {i}: {added} events inserted of {len(p.events)}", req.state.actor)
    return dict(
        inserted=added, duplicates=len(p.events) - added, version=m["current_v"]
    )


class Labels(Input):
    labels: dict[str, Number] = Field(min_length=1, max_length=5000)


@app.post("/api/models/{i}/labels")
def labels(i: int, p: Labels, req: Request, m=Depends(access), db=DB):
    if m["kind"] == "classification" and not set(p.labels.values()) <= {0, 1}:
        raise ValueError("Use binary labels")
    changed = allrows(
        db,
        """UPDATE predictions p SET label=l.value::float,label_at=now(),pending=NULL
    FROM jsonb_each_text(%s) l WHERE p.model=%s AND p.event_id=l.key AND p.label IS NULL RETURNING p.seq,p.v""",
        e.J(p.labels),
        i,
    )
    for v in {r["v"] for r in changed}:
        e.scan(
            db,
            {**m, "current_v": v},
            [r["seq"] for r in changed if r["v"] == v],
            historical=v != m["current_v"],
        )
    audit(db, f"Model {i}: matched {len(changed)} labels", req.state.actor)
    return {"matched": len(changed)}


class Features(Input):
    routing_key: str | None = Field(None, min_length=1, max_length=128)
    features: dict[Name, Number]


@app.post("/api/models/{i}/predict")
def predict(i: int, p: Features, m=Depends(access), db=DB):
    live = e.version(db, m)
    if "external" in live["weights"]:
        raise ValueError("Predictions are supplied by your external service")
    if set(p.features) != set(m["features"]):
        raise ValueError("Wrong feature schema")
    trial = rollout(db, i)
    use_trial = route(trial, p.routing_key)
    weights = trial["weights"] if use_trial else live["weights"]
    return dict(
        version=trial["candidate"] if use_trial else m["current_v"],
        score=float(
            e.predict(weights, e.np.array([p.features[k] for k in m["features"]]))
        ),
    )


class Trial(Input):
    traffic: int = Field(ge=0, le=50)


@app.post("/api/trials/{i}")
def trial(i: int, p: Trial, u=USER, db=DB):
    """Start shadow mode at zero percent, or route keyed predictions to a canary."""
    require(u, "release")
    m = e.model(db, i)
    q = one(
        db,
        "SELECT * FROM requests WHERE model=%s AND state='Ready' AND v=%s",
        i,
        m["current_v"],
    )
    if not q or "external" in e.version(db, m)["weights"]:
        raise ValueError("Requires a ready managed candidate")
    db.execute(
        """INSERT INTO releases(model,candidate,traffic) VALUES(%s,%s,%s)
        ON CONFLICT(model) DO UPDATE SET traffic=excluded.traffic""",
        (i, q["candidate"], p.traffic),
    )
    audit(db, f"Model {i} trial at {p.traffic}%", u["email"])
    return True


class Incident(Input):
    state: Literal["Acknowledged", "Resolved"]
    note: str = Field(default="", max_length=400)


@app.post("/api/alerts/{i}")
def incident(i: int, p: Incident, u=USER, db=DB):
    require(u, "incident")
    if not db.execute(
        "UPDATE alerts SET state=%s,note=%s WHERE id=%s AND state!='Resolved'",
        (p.state, p.note, i),
    ).rowcount:
        raise ValueError("Incident closed")
    audit(db, f"{p.state} alert {i}", u["email"])
    return True


@app.post("/api/requests/{i}/{action}")
def decision(i: int, action: Literal["approve", "reject", "deploy"], u=USER, db=DB):
    require(u, "release" if action == "deploy" else "review")
    ref = one(db, "SELECT model FROM requests WHERE id=%s", i)
    if not ref:
        raise ValueError("Unknown request")
    m = e.model(db, ref["model"])
    q = one(db, "SELECT * FROM requests WHERE id=%s FOR UPDATE", i)
    if q["who"] == u["id"]:
        raise HTTPException(403, "Requires another reviewer")
    if q["state"] not in ["Pending", "Ready"] or q["v"] != m["current_v"]:
        raise ValueError("Decision already made")
    runs = e.recent(db, m)
    if (
        action != "reject"
        and not rollout(db, m["id"])
        and (not e.eligible(runs) or runs[0]["id"] != q["run"])
    ):
        raise ValueError("Evidence changed, refresh")
    if action == "reject" and rollout(db, m["id"]):
        require(u, "release")
    if action == "reject":
        db.execute("DELETE FROM releases WHERE model=%s", (m["id"],))
        s = "Rejected"
    elif action == "approve" and q["state"] == "Pending":
        s = "Queued"
    elif action == "deploy" and q["state"] == "Ready":
        s = "Deployed"
        e.activate(db, m, q["candidate"])
    else:
        raise ValueError("Invalid transition")
    db.execute("UPDATE requests SET state=%s,reviewer=%s WHERE id=%s", (s, u["id"], i))
    audit(db, f"{s} request {i} · {m['name']}", u["email"])
    return True


@app.post("/api/models/{i}/rollback/{v}")
def rollback(i: int, v: int, u=USER, db=DB):
    require(u, "release")
    m = e.model(db, i)
    if v >= m["current_v"] or (
        v != 1
        and not one(
            db,
            "SELECT id FROM requests WHERE model=%s AND candidate=%s AND state='Deployed'",
            i,
            v,
        )
    ):
        raise ValueError("Only earlier released versions are eligible")
    e.activate(db, m, v)
    audit(db, f"Rolled back {m['name']} to v{v}", u["email"])
    return True


@app.get("/metrics", include_in_schema=False)
def metrics(db=DB):
    update_queue_metrics(db)
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


dist = Path(__file__).parents[1] / "frontend/dist"
if dist.exists():
    app.mount("/", StaticFiles(directory=dist, html=True))
