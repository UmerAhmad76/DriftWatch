import os
from datetime import datetime, timezone

from sqlalchemy import text

from .accounts import sessions
from .permissions import allowed, grants
from .security import USER, router


async def query(db, sql):
    return [dict(row) for row in (await db.execute(text(sql))).mappings()]


@router.get("/state")
async def state(u=USER):
    """Read the dashboard from a consistent snapshot, including admin-only activity."""
    async with sessions() as db:
        await db.execute(
            text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        )
        return await snapshot(db, u)


async def snapshot(db, u):
    models = await query(
        db,
        """SELECT m.*,b.baseline,(b.weights ? 'external') AS external,r.at,r.stats,coalesce(t.volume,0) AS volume,coalesce(t.waiting,0) AS waiting
    FROM models m JOIN versions b ON b.model=m.id AND b.v=m.current_v
    LEFT JOIN LATERAL (SELECT at,stats FROM runs WHERE model=m.id AND v=m.current_v ORDER BY last_seq DESC LIMIT 1) r ON true
    LEFT JOIN LATERAL (SELECT count(*) volume,count(*) FILTER(WHERE label IS NULL) waiting FROM predictions WHERE model=m.id AND v=m.current_v) t ON true ORDER BY m.id""",
    )
    history = await query(
        db,
        """SELECT model,v,at,status,stats->'data' AS data,stats->'pred' AS pred,stats->'metrics' AS metrics,stats->'coverage' AS coverage,stats->'n' AS n
    FROM runs WHERE at>now()-interval '30 days' ORDER BY at DESC LIMIT 4000""",
    )
    history.reverse()
    return dict(
        user={**u, "permissions": sorted(grants.get(u["role"], ()))},
        models=models,
        trials=await query(db, "SELECT * FROM releases"),
        history=history,
        versions=await query(
            db,
            "SELECT model,v,created,baseline,dataset,registry_version,weights->'params' AS params,weights->'shap' AS shap,weights->'validation_mse' AS validation_mse FROM versions ORDER BY v DESC",
        ),
        alerts=await query(
            db, "SELECT * FROM alerts ORDER BY (state='Resolved'),at DESC LIMIT 500"
        ),
        requests=await query(db, "SELECT * FROM requests ORDER BY id DESC LIMIT 200"),
        users=await query(db, "SELECT id,name,email,role,active FROM users ORDER BY id")
        if allowed(u, "team")
        else [],
        audit=await query(db, "SELECT * FROM audit ORDER BY id DESC LIMIT 200")
        if allowed(u, "audit")
        else [],
        keys=await query(
            db,
            "SELECT model,prefix,created,expires,last_used,scopes FROM api_keys ORDER BY created DESC",
        )
        if allowed(u, "keys")
        else [],
        tracking=bool(os.getenv("MLFLOW_TRACKING_URI")),
        webhook=bool(os.getenv("ALERT_WEBHOOK")),
        now=datetime.now(timezone.utc),
    )
