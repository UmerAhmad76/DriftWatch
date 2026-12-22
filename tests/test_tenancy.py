import os
import runpy

import pytest


def test_isolation(monkeypatch):
    monkeypatch.setenv("DW_TENANT", "testisolated")
    monkeypatch.setenv("ALERT_WEBHOOK", "old")
    monkeypatch.setenv("DW_TESTISOLATED_DATABASE_URL", "postgresql://localhost/tenant")
    monkeypatch.delenv("DW_TESTISOLATED_SECRET", raising=False)
    with pytest.raises(RuntimeError):
        runpy.run_path("backend/tenancy.py")
    for k in [
        "DATABASE_URL",
        "DW_SECRET",
        "DW_REGISTRY_PREFIX",
        "MLFLOW_TRACKING_URI",
        "SMTP_HOST",
        "SMTP_FROM",
        "SMTP_USER",
        "SMTP_PASSWORD",
        "SMTP_PORT",
    ]:
        monkeypatch.setenv(k, "old")
    monkeypatch.setenv("DW_TESTISOLATED_SECRET", "new")
    values = runpy.run_path("backend/tenancy.py")
    assert values["access_cookie"] == "dw_testisolated"
    assert os.environ["DATABASE_URL"].endswith("/tenant")
    assert os.environ["DW_SECRET"] == "new"
    assert "ALERT_WEBHOOK" not in os.environ
