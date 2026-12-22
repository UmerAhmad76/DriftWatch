"""Interactive native setup. No database is dropped or overwritten."""

import argparse
import os
import sys
import threading
import time
import webbrowser
from getpass import getpass
from pathlib import Path
from urllib.parse import quote

import psycopg
import uvicorn
from dotenv import load_dotenv
from psycopg import sql

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
ENV = ROOT / ".env"


def configure():
    print(
        "Enter the connection details for your local PostgreSQL server. Use a dedicated database."
    )
    port = int(input("PostgreSQL port [5432] ").strip() or "5432")
    username = input("PostgreSQL role [postgres] ").strip() or "postgres"
    password = getpass("PostgreSQL password (hidden) ")
    name = input("Database [driftwatch] ").strip() or "driftwatch"
    if name in ("template0", "template1", "postgres") or len(name.encode()) > 63:
        raise SystemExit("Choose a dedicated database name.")
    params = dict(
        host="127.0.0.1", port=port, user=username, password=password, connect_timeout=5
    )
    try:
        with psycopg.connect(dbname=name, **params):
            pass
    except psycopg.OperationalError:
        with psycopg.connect(dbname="postgres", autocommit=True, **params) as admin:
            if admin.execute(
                "SELECT 1 FROM pg_database WHERE datname=%s", (name,)
            ).fetchone():
                raise
            if input(f"Create database {name}? [Y/n] ").lower() not in ("", "y", "yes"):
                raise SystemExit("Database not created.")
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    uri = f"postgresql://{quote(username, safe='')}:{quote(password, safe='')}@127.0.0.1:{port}/{quote(name, safe='')}"
    if input(
        "Save this local connection string in the project .env file? [Y/n] "
    ).lower() in ("", "yes", "y"):
        with ENV.open("x", encoding="utf-8") as f:
            ENV.chmod(0o600)
            f.write("DATABASE_URL=" + uri + "\n")
    os.environ["DATABASE_URL"] = uri


def open_browser(url):
    import httpx

    for _ in range(60):
        time.sleep(0.5)
        try:
            if httpx.get(url + "/api/bootstrap", timeout=1, trust_env=False).is_success:
                webbrowser.open(url)
                return
        except httpx.HTTPError:
            pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--empty", action="store_true", help="Skip the starter data")
    parser.add_argument("--init-only", action="store_true")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--port", type=int, default=8000)
    opts = parser.parse_args()
    load_dotenv(ENV, interpolate=False)
    if not os.getenv("DATABASE_URL") and not os.getenv("DW_TENANT"):
        if ENV.exists():
            raise SystemExit(
                "Set DATABASE_URL in .env or move the existing file before setup."
            )
        configure()
    from backend import engine as e

    e.init()
    if not opts.empty:
        with e.pool.connection() as db:
            if not e.one(db, "SELECT 1 FROM models LIMIT 1"):
                print(
                    "Building eight sandbox models and 112,000 sample predictions. Please wait.",
                    flush=True,
                )
                e.seed(db)
    if opts.init_only:
        e.pool.close()
        return
    if not (ROOT / "frontend/dist/index.html").exists():
        raise SystemExit("Run npm ci and npm run build in frontend first.")
    url = f"http://127.0.0.1:{opts.port}"
    print("DriftWatch is starting at " + url)
    if not opts.no_browser:
        threading.Thread(target=open_browser, args=(url,), daemon=True).start()
    if sys.platform == "win32":
        import asyncio

        server = uvicorn.Server(
            uvicorn.Config("backend.main:app", host="127.0.0.1", port=opts.port)
        )
        asyncio.run(server.serve(), loop_factory=asyncio.SelectorEventLoop)
    else:
        uvicorn.run("backend.main:app", host="127.0.0.1", port=opts.port)


if __name__ == "__main__":
    main()
