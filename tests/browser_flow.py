"""Run against a freshly seeded, disposable instance only. Creates its first admin and promotes one test model."""

import os
import secrets
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter

import httpx
from playwright.sync_api import sync_playwright


def exercise_producer(page, url):
    """Exercise real chunked requests and replay against an isolated external model."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from sdk import DriftWatch

    x = [[i % 2] for i in range(500)]
    y = [r[0] for r in x]
    model = page.request.post(
        url + "/api/models",
        data={
            "name": "Production stream test",
            "features": ["signal"],
            "kind": "classification",
            "x": x,
            "y": y,
            "reference_scores": y,
        },
    )
    assert model.ok
    i = model.json()["id"]
    issued = page.request.post(
        f"{url}/api/models/{i}/key", data={"scopes": ["events", "labels"], "days": 1}
    )
    assert issued.ok
    token = issued.json()["key"]

    def push(shard):
        with DriftWatch(i, token, url) as producer:
            return producer.stream(
                dict(
                    id=f"{shard}-{j}",
                    features={"signal": j % 2},
                    score=j % 2,
                    label=j % 2,
                )
                for j in range(500)
            )

    start = perf_counter()
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(push, list(range(8)) * 2))
    elapsed = perf_counter() - start
    assert sum(r["inserted"] for r in results) == 4000
    assert sum(r["duplicates"] for r in results) == 4000
    state = page.request.get(url + "/api/state").json()
    row = next(m for m in state["models"] if m["id"] == i)
    assert row["volume"] == 4000 and row["stats"]["metrics"]["F1"] == 1
    assert page.request.post(f"{url}/api/keys/{token[:13]}/revoke", data={}).ok
    try:
        push(9)
    except httpx.HTTPStatusError as exc:
        assert exc.response.status_code == 403
    else:
        raise AssertionError("Revoked stream key accepted")
    print(
        f"Stream test passed in {elapsed:.2f}s with 4000 new events and 4000 duplicate retries",
        flush=True,
    )


def run():
    url = os.environ["DW_DISPOSABLE_URL"]
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.getenv("DW_CHROMIUM"))
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.on("dialog", lambda d: d.accept())
        page.set_default_timeout(18000)
        page.goto(url)
        assert page.request.get(url + "/api/bootstrap").json()["empty"], (
            "Requires fresh database"
        )
        page.locator("[name=name]").fill("Demo Admin")
        page.locator("[name=email]").fill("demo@example.test")
        page.locator("[name=password]").fill(secrets.token_urlsafe(24))
        page.locator("form button").click()
        page.locator(".kpis").wait_for()
        page.evaluate("document.fonts.ready")
        if os.getenv("DW_QA_CAPTURE"):
            page.screenshot(path=os.environ["DW_QA_CAPTURE"])
        assert "112,000" in page.locator(".kpis").inner_text()
        for w in [1440, 390]:
            page.set_viewport_size({"width": w, "height": 950})
            for r in [
                "Overview",
                "Models",
                "Details/1",
                "Data drift",
                "Performance",
                "Data quality",
                "Alerts",
                "Retraining",
                "Simulation lab",
                "Reports",
                "Integrations",
                "Team",
                "Audit log",
                "Settings",
                "Account",
            ]:
                page.evaluate("(r)=>location.hash=r", r)
                page.wait_for_timeout(160)
                assert page.locator("h1").inner_text() == (
                    "Customer churn" if r == "Details/1" else r
                )
                assert page.evaluate(
                    "document.documentElement.scrollWidth<=innerWidth"
                ), (r, w)
            page.get_by_title("Toggle theme").click()
        page.set_viewport_size({"width": 1440, "height": 980})
        page.evaluate("location.hash='Retraining'")
        page.get_by_text("Approve training", exact=True).first.click()
        page.get_by_text("Deploy candidate", exact=True).first.click()
        page.get_by_text("Deployed", exact=True).first.wait_for()
        page.evaluate("location.hash='Simulation lab/1'")
        page.locator("[name=delay]").fill("1")
        page.get_by_text("Run simulation", exact=True).click()
        page.get_by_text("Simulation recorded.", exact=False).wait_for()
        page.wait_for_timeout(3800)
        result = page.request.get(url + "/api/state").json()["models"][0]
        print(
            "After deployment",
            result["current_v"],
            result["stats"]["metrics"],
            flush=True,
        )
        assert result["current_v"] == 2 and result["stats"]["metrics"]["F1"] > 0.75
        page.evaluate("location.hash='Models'")
        page.get_by_text("Add model", exact=True).click()
        form = page.get_by_role("dialog")
        form.locator("[name=name]").fill("Sample CSV")
        form.locator("[name=csv]").set_input_files(Path("examples/reference.csv"))
        form.get_by_role("button", name="Add model").click()
        page.get_by_role("heading", name="Sample CSV").wait_for()
        page.evaluate("location.hash='Reports'")
        with page.expect_download() as info:
            page.get_by_text("Export CSV").click()
        assert "data_psi" in info.value.path().read_text()
        with page.expect_download() as pdf:
            page.get_by_text("Export PDF").click()
        assert pdf.value.path().read_bytes().startswith(b"%PDF")
        page.evaluate("location.hash='Account'")
        page.get_by_text("This device").wait_for()
        page.evaluate("location.hash='Integrations/1'")
        page.locator("[name=scope]").select_option("predict")
        page.get_by_text("Create key", exact=True).click()
        page.get_by_text("Unused", exact=True).wait_for()
        page.get_by_text("Revoke", exact=True).click()
        page.get_by_text("Unused", exact=True).wait_for(state="hidden")
        exercise_producer(page, url)
        assert not errors, errors
        browser.close()
        print("Browser checks passed")


if __name__ == "__main__":
    run()
