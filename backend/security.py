"""Session lifecycle and account verification."""

import hashlib
import os
import secrets
import smtplib
import ssl
import time
from email.message import EmailMessage
from functools import lru_cache
from pathlib import Path

import jwt
import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from cryptography.fernet import Fernet
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from . import engine as e
from .engine import audit, one
from .tenancy import access_cookie, refresh_cookie, tenant

router = APIRouter(prefix="/api", tags=["Account"])
hasher = PasswordHasher()


def connection():
    with e.pool.connection() as db:
        yield db


DB = Depends(connection, scope="function")


@lru_cache
def master():
    if key := os.getenv("DW_SECRET"):
        Fernet(key.encode())
        return key.encode()
    path = Path(__file__).parents[1] / ".dw-secret"
    try:
        with path.open("xb") as f:
            path.chmod(0o600)
            f.write(Fernet.generate_key())
    except FileExistsError:
        pass
    key = path.read_bytes()
    Fernet(key)
    return key


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def limit(db, req, scope):
    hits = one(
        db,
        """INSERT INTO limits VALUES(%s,1,now()+interval '60 seconds')
    ON CONFLICT(bucket) DO UPDATE SET hits=CASE WHEN limits.until_at<=now() THEN 1 ELSE limits.hits+1 END,
    until_at=CASE WHEN limits.until_at<=now() THEN excluded.until_at ELSE limits.until_at END RETURNING hits""",
        scope + ":" + req.client.host,
    )["hits"]
    db.commit()
    if hits > 12:
        raise HTTPException(429, "Try again in one minute")


def issue(req, resp, row, token):
    payload = dict(
        iss="driftwatch/" + tenant,
        sub=str(row["uid"]),
        sid=row["id"],
        gen=row["generation"],
        exp=int(time.time()) + 900,
    )
    options = dict(httponly=True, secure=req.url.scheme == "https", samesite="strict")
    resp.set_cookie(
        access_cookie,
        jwt.encode(payload, master(), algorithm="HS256"),
        max_age=900,
        **options,
    )
    resp.set_cookie(refresh_cookie, token, max_age=43200, **options)
    return True


def current(req: Request, db=DB):
    try:
        p = jwt.decode(
            req.cookies.get(access_cookie, ""),
            master(),
            algorithms=["HS256"],
            issuer="driftwatch/" + tenant,
            options={"require": ["sub", "exp", "sid", "gen"]},
        )
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Sign in required") from None
    u = one(
        db,
        """SELECT u.id,email,name,role,verified,otp IS NOT NULL AS mfa,s.id AS session
    FROM users u JOIN sessions s ON u.id=s.uid WHERE s.id=%s AND u.id=%s AND generation=%s AND expires>now() AND active""",
        p["sid"],
        int(p["sub"]),
        p["gen"],
    )
    if not u:
        raise HTTPException(401, "Sign in required")
    return u


USER = Depends(current)


def verify_otp(db, u, code, field="otp"):
    step = int(time.time()) // 30
    secret = Fernet(master()).decrypt(u[field].encode()).decode()
    if (
        not pyotp.TOTP(secret).verify(code)
        or not db.execute(
            "UPDATE users SET otp_step=%s WHERE id=%s AND (otp_step IS NULL OR otp_step<%s)",
            (step, u["id"], step),
        ).rowcount
    ):
        raise HTTPException(401, "Invalid or reused authenticator code")


def authenticate(p, req, resp, db):
    limit(db, req, "login")
    u = one(
        db, "SELECT * FROM users WHERE email=%s AND active FOR UPDATE", p.email.lower()
    )
    try:
        if not u or not hasher.verify(u["hash"], p.password):
            raise HTTPException(401, "Invalid credentials")
        if u["otp"]:
            verify_otp(db, u, p.code or "")
    except (VerifyMismatchError, HTTPException) as exc:
        audit(db, "Failed sign in", p.email)
        db.commit()
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(401, "Invalid credentials") from None
    token = secrets.token_urlsafe(40)
    db.execute("DELETE FROM sessions WHERE expires<now()")
    row = one(
        db,
        "INSERT INTO sessions(token,uid,expires) VALUES(%s,%s,now()+interval '12 hours') RETURNING *",
        digest(token),
        u["id"],
    )
    audit(db, "Signed in", u["email"])
    return issue(req, resp, row, token)


@router.post("/refresh")
def refresh(req: Request, resp: Response, db=DB):
    token = secrets.token_urlsafe(40)
    row = one(
        db,
        """UPDATE sessions s SET token=%s,generation=generation+1 FROM users u
    WHERE u.id=s.uid AND u.active AND token=%s AND expires>now() RETURNING s.*,u.email""",
        digest(token),
        digest(req.cookies.get(refresh_cookie, "")),
    )
    if not row:
        raise HTTPException(401, "Sign in required")
    audit(db, "Rotated session", row["email"])
    return issue(req, resp, row, token)


@router.post("/logout")
def logout(req: Request, resp: Response, db=DB):
    row = one(
        db,
        "DELETE FROM sessions USING users WHERE uid=users.id AND token=%s RETURNING email",
        digest(req.cookies.get(refresh_cookie, "")),
    )
    if row:
        audit(db, "Signed out", row["email"])
    resp.delete_cookie(access_cookie)
    resp.delete_cookie(refresh_cookie)
    return True


@router.post("/sessions/{sid}/revoke")
def revoke(sid: int, u=USER, db=DB):
    if not db.execute(
        "DELETE FROM sessions WHERE uid=%s AND id=%s", (u["id"], sid)
    ).rowcount:
        raise HTTPException(404, "Session not found")
    audit(db, f"Revoked session {sid}", u["email"])
    return True


class Password(BaseModel):
    password: str = Field(max_length=160)


@router.post("/mfa/start")
def start(p: Password, req: Request, u=USER, db=DB):
    limit(db, req, "mfa")
    user = one(db, "SELECT * FROM users WHERE id=%s FOR UPDATE", u["id"])
    try:
        hasher.verify(user["hash"], p.password)
    except VerifyMismatchError:
        raise HTTPException(401, "Invalid credentials") from None
    if user["otp"]:
        raise HTTPException(409, "Already enabled")
    secret = pyotp.random_base32()
    db.execute(
        "UPDATE users SET pending_otp=%s WHERE id=%s",
        (Fernet(master()).encrypt(secret.encode()).decode(), u["id"]),
    )
    return {"secret": secret}


class Code(BaseModel):
    code: str = Field(pattern=r"^[0-9]{6}$")


@router.post("/mfa/confirm")
def confirm(p: Code, req: Request, u=USER, db=DB):
    limit(db, req, "mfa")
    user = one(db, "SELECT * FROM users WHERE id=%s FOR UPDATE", u["id"])
    if not user["pending_otp"]:
        raise HTTPException(409, "Start enrollment first")
    verify_otp(db, user, p.code, "pending_otp")
    db.execute(
        "UPDATE users SET otp=pending_otp,pending_otp=NULL WHERE id=%s", (u["id"],)
    )
    db.execute("DELETE FROM sessions WHERE uid=%s AND id<>%s", (u["id"], u["session"]))
    audit(db, "Enabled authenticator", u["email"])
    return True


def send(db, u, purpose):
    token = secrets.token_urlsafe(32)
    db.execute(
        """INSERT INTO challenges VALUES(%s,%s,%s,now()+interval '15 minutes')
    ON CONFLICT(uid,purpose) DO UPDATE SET digest=excluded.digest,expires=excluded.expires""",
        (u["id"], purpose, digest(token)),
    )
    msg = EmailMessage()
    msg["To"] = u["email"]
    msg["From"] = os.environ["SMTP_FROM"]
    msg["Subject"] = "DriftWatch " + purpose
    msg.set_content("Your single-use code expires in 15 minutes.\n" + token)
    with smtplib.SMTP_SSL(
        os.environ["SMTP_HOST"],
        int(os.getenv("SMTP_PORT", "465")),
        context=ssl.create_default_context(),
        timeout=8,
    ) as smtp:
        if os.getenv("SMTP_USER"):
            smtp.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        smtp.send_message(msg)
    audit(db, "Sent " + purpose, u["email"])


def mail_ready():
    if not os.getenv("SMTP_HOST") or not os.getenv("SMTP_FROM"):
        raise HTTPException(503, "Email delivery is not configured")


@router.post("/verification")
def verification(req: Request, u=USER, db=DB):
    mail_ready()
    limit(db, req, "email")
    send(db, u, "verification")
    return True


class Token(BaseModel):
    token: str = Field(max_length=80)


@router.post("/verify")
def verify(p: Token, u=USER, db=DB):
    if not db.execute(
        "DELETE FROM challenges WHERE uid=%s AND purpose='verification' AND digest=%s AND expires>now()",
        (u["id"], digest(p.token)),
    ).rowcount:
        raise ValueError("Invalid or expired code")
    db.execute("UPDATE users SET verified=true WHERE id=%s", (u["id"],))
    audit(db, "Verified email", u["email"])
    return True


class Email(BaseModel):
    email: str = Field(max_length=180)


@router.post("/recovery")
def recovery(p: Email, req: Request, db=DB):
    mail_ready()
    limit(db, req, "email")
    u = one(
        db,
        "SELECT id,email FROM users WHERE email=%s AND active AND verified",
        p.email.lower(),
    )
    if u:
        send(db, u, "recovery")
    return True


class Reset(Token):
    password: str = Field(min_length=12, max_length=160)


@router.post("/reset")
def reset(p: Reset, db=DB):
    row = one(
        db,
        "DELETE FROM challenges WHERE purpose='recovery' AND digest=%s AND expires>now() RETURNING uid",
        digest(p.token),
    )
    if not row or len(p.password.strip()) < 12:
        raise ValueError("Invalid code or password")
    user = one(
        db,
        "UPDATE users SET hash=%s,pending_otp=NULL WHERE id=%s RETURNING email",
        hasher.hash(p.password.strip()),
        row["uid"],
    )
    db.execute("DELETE FROM sessions WHERE uid=%s", (row["uid"],))
    audit(db, "Reset password", user["email"])
    return True
