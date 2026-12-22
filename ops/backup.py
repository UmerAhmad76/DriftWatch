"""Native PostgreSQL archive and restore into an empty database."""

import argparse
import os
import shutil
import subprocess
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.conninfo import conninfo_to_dict


def tool(name):
    exe = shutil.which(name)
    if exe:
        return exe
    root = Path(os.getenv("ProgramFiles", "C:/Program Files")) / "PostgreSQL"
    found = sorted(root.glob("*/bin/" + name + ".exe"), reverse=True)
    if not found:
        raise RuntimeError("Add PostgreSQL bin to PATH")
    return str(found[0])


def run(action, path, url):
    params = conninfo_to_dict(url)
    env = os.environ.copy()
    for key, value in params.items():
        env["PG" + ("DATABASE" if key == "dbname" else key.upper())] = value
    if action == "backup":
        with path.open("xb") as out:
            subprocess.run(
                [tool("pg_dump"), "-Fc", "--no-owner", "--no-acl"],
                env=env,
                stdout=out,
                check=True,
            )
        subprocess.run(
            [tool("pg_restore"), "--list", str(path)],
            check=True,
            stdout=subprocess.DEVNULL,
        )
    else:
        with psycopg.connect(url) as db:
            if db.execute("""SELECT 1 FROM pg_class c JOIN pg_namespace n ON c.relnamespace=n.oid
                WHERE n.nspname NOT LIKE 'pg_%' AND n.nspname!='information_schema' LIMIT 1""").fetchone():
                raise RuntimeError("Restore requires an empty database")
        subprocess.run(
            [
                tool("pg_restore"),
                "--single-transaction",
                "--no-owner",
                "--no-acl",
                "--dbname",
                params["dbname"],
                str(path),
            ],
            check=True,
            env=env,
        )


if __name__ == "__main__":
    load_dotenv(interpolate=False)
    if os.getenv("DW_TENANT"):
        os.environ["DATABASE_URL"] = os.environ[
            "DW_" + os.environ["DW_TENANT"].upper() + "_DATABASE_URL"
        ]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["backup", "restore"])
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    run(
        args.action,
        args.path,
        os.environ[
            "DATABASE_URL" if args.action == "backup" else "RESTORE_DATABASE_URL"
        ],
    )
