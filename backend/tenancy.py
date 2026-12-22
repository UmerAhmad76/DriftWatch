"""Bind a process to one database and credential namespace before opening any pools."""

import os
import re
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parents[1] / ".env", interpolate=False)
tenant = os.getenv("DW_TENANT", "")
if tenant:
    if not re.fullmatch("[a-z][a-z0-9_]{0,30}", tenant):
        raise RuntimeError("Invalid DW_TENANT")
    prefix = "DW_" + tenant.upper() + "_"
    for name in ("DATABASE_URL", "SECRET"):
        if not os.getenv(prefix + name):
            raise RuntimeError(f"Missing {prefix + name}")
    os.environ["DATABASE_URL"] = os.environ[prefix + "DATABASE_URL"]
    os.environ["DW_SECRET"] = os.environ[prefix + "SECRET"]
    os.environ["DW_REGISTRY_PREFIX"] = "driftwatch-" + tenant
    for key in (
        "ALERT_WEBHOOK",
        "MLFLOW_TRACKING_URI",
        "SMTP_HOST",
        "SMTP_FROM",
        "SMTP_USER",
        "SMTP_PASSWORD",
        "SMTP_PORT",
    ):
        os.environ.pop(key, None)
        if os.getenv(prefix + key):
            os.environ[key] = os.environ[prefix + key]

access_cookie = "dw" + ("_" + tenant if tenant else "")
refresh_cookie = access_cookie + "_refresh"
