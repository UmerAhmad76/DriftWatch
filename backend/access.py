"""Async administration and model-scoped producer authentication."""

import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import DateTime, delete, text
from sqlalchemy.dialects.postgresql import ARRAY, TEXT
from sqlalchemy.orm import Mapped, mapped_column

from . import engine as e
from .accounts import Base, Session, sessions
from .permissions import Role, Scope, require
from .security import DB, USER, current, digest

router = APIRouter(prefix="/api", tags=["Administration"])


class Account(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str]
    role: Mapped[str]
    active: Mapped[bool]


class Credential(Base):
    __tablename__ = "api_keys"
    token: Mapped[str] = mapped_column(primary_key=True)
    prefix: Mapped[str]
    model: Mapped[int]
    scopes: Mapped[list[str]] = mapped_column(ARRAY(TEXT))
    expires: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Role


async def record(db, u, action):
    await db.execute(
        text("INSERT INTO audit(actor,action) VALUES(:actor,:action)"),
        dict(actor=u["email"], action=action),
    )


@router.post("/users/{i}/role")
async def change(i: int, p: Change, u=USER):
    """Change another member's role and immediately invalidate existing sessions."""
    require(u, "team")
    if u["id"] == i:
        raise HTTPException(409, "Cannot change your own role")
    async with sessions.begin() as db:
        await db.execute(text("SELECT pg_advisory_xact_lock(991187)"))
        actor = await db.get(Account, u["id"], with_for_update=True)
        if not actor.active or actor.role != "admin":
            raise HTTPException(403, "Insufficient permissions")
        account = await db.get(Account, i, with_for_update=True)
        if not account:
            raise HTTPException(404, "Account not found")
        if account.role != p.role:
            await record(db, u, f"Account {i} changed from {account.role} to {p.role}")
            account.role = p.role
            await db.execute(delete(Session).where(Session.uid == i))
    return True


class KeyOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scopes: list[Scope] = Field(
        default_factory=lambda: ["predict", "events", "labels"],
        min_length=1,
        max_length=3,
    )
    days: int | None = Field(None, ge=1, le=365)


@router.post("/models/{i}/key")
async def issue(i: int, p: KeyOptions, u=USER):
    """Issue a model key. The plaintext is returned only once."""
    require(u, "keys")
    token = "dw_" + secrets.token_urlsafe(32)
    scopes = sorted(set(p.scopes))
    expires = datetime.now(timezone.utc) + timedelta(days=p.days) if p.days else None
    async with sessions.begin() as db:
        if not await db.scalar(text("SELECT id FROM models WHERE id=:i"), {"i": i}):
            raise ValueError("Unknown model")
        db.add(
            Credential(
                token=digest(token),
                model=i,
                prefix=token[:13],
                scopes=scopes,
                expires=expires,
            )
        )
        await record(db, u, f"Issued {token[:13]} for model {i} ({', '.join(scopes)})")
    return dict(key=token, expires=expires, scopes=scopes)


@router.post("/keys/{prefix}/revoke")
async def revoke(prefix: str, u=USER):
    require(u, "keys")
    async with sessions.begin() as db:
        row = await db.scalar(
            delete(Credential)
            .where(Credential.prefix == prefix)
            .returning(Credential.model)
        )
        if row is None:
            raise HTTPException(404, "Key not found")
        await record(db, u, f"Revoked {prefix} for model {row}")
    return True


def authorize(db, i, header, scope):
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(403, "Invalid key")
    key = e.one(
        db,
        """SELECT prefix,scopes FROM api_keys WHERE token=%s AND model=%s
    AND %s=ANY(scopes) AND (expires IS NULL OR expires>clock_timestamp())""",
        digest(token),
        i,
        scope,
    )
    if not key:
        raise HTTPException(403, "Invalid or insufficient key")
    db.execute(
        """UPDATE api_keys SET last_used=now() WHERE token=%s
       AND (last_used IS NULL OR last_used<now()-interval '1 minute')""",
        (digest(token),),
    )
    return key


def access(i: int, req: Request, db=DB):
    scope = req.scope["route"].path.rsplit("/", 1)[-1]
    if "authorization" in req.headers:
        key = authorize(db, i, req.headers["authorization"], scope)
        actor = key["prefix"]
        req.state.producer_scopes = key["scopes"]
    else:
        u = current(req, db)
        require(u, scope)
        actor = u["email"]
    req.state.actor = actor
    return e.model(db, i)
