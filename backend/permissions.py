"""Workspace capabilities. Unknown roles receive no grants."""

from typing import Literal

from fastapi import HTTPException

Role = Literal["admin", "engineer", "operator", "reviewer", "auditor", "viewer"]
Scope = Literal["predict", "events", "labels"]
producer = {"predict", "events", "labels"}
engineer = producer | {"register", "policy", "simulate", "incident", "review"}
grants = {
    "viewer": set(),
    "auditor": {"audit"},
    "operator": producer | {"incident"},
    "reviewer": {"review"},
    "engineer": engineer,
    "admin": engineer | {"team", "keys", "release", "audit"},
}


def allowed(user, permission):
    return permission in grants.get(user["role"], ())


def require(user, permission):
    if not allowed(user, permission):
        raise HTTPException(403, "Insufficient permissions")
